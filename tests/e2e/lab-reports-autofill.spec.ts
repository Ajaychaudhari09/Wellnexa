import { expect, test } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

function makeSyntheticReports(dir: string) {
  const py = fs.existsSync('.venv/Scripts/python.exe') ? '.venv/Scripts/python.exe' : 'python';
  const script = `
import sys, fitz
out_dir = sys.argv[1]
def write_pdf(name, text):
    with fitz.open() as pdf:
        p = pdf.new_page()
        p.insert_text((50, 60), text)
        pdf.save(f"{out_dir}/{name}")

write_pdf("kidney-report.pdf",
    "KIDNEY FUNCTION TEST\\nCollection date: 2026-12-01\\n"
    "Serum Creatinine 1.1 mg/dL (0.7-1.3)\\n"
    "eGFR 82 mL/min/1.73m2\\n"
    "BUN 14 mg/dL (7-20)\\n"
)
write_pdf("bone-report.pdf",
    "BONE PROFILE\\nCollection date: 2026-12-01\\n"
    "25-OH Vitamin D 28.5 ng/mL (30-100)\\n"
    "Calcium 9.4 mg/dL (8.5-10.5)\\n"
)
write_pdf("blood-report.pdf",
    "COMPLETE BLOOD COUNT\\nCollection date: 2026-12-01\\n"
    "Hemoglobin 13.6 g/dL (12.0-15.5)\\n"
    "Platelets 240 K/uL (150-450)\\n"
)
with fitz.open() as pdf:
    p = pdf.new_page()
    p.insert_text((50, 60), "THYROID PROFILE\\nCollection date: 2026-12-01\\nTSH 2.4 mIU/L (0.4-4.0)\\n")
    p.get_pixmap(matrix=fitz.Matrix(3, 3)).save(f"{out_dir}/thyroid-scan.png")
`;
  execFileSync(py, ['-c', script, dir], { stdio: 'inherit' });
}

test('uploading kidney, bone, blood PDFs and scanned thyroid PNG autofills Lab fields, saves, and updates Lab results & Overview', async ({ page }) => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'wn-reports-'));
  makeSyntheticReports(tmpDir);

  try {
    await page.goto('/workspace?mode=register');
    const unique = `labqa_${Date.now()}@demo.example`;
    await page.getByLabel('Full name').fill('Lab QA Patient');
    await page.getByLabel('Email address').fill(unique);
    await page.getByLabel('Password', { exact: true }).fill('Magnolia-lantern-2049!');
    await page.getByRole('button', { name: 'Create account', exact: true }).click();
    await expect(page.getByRole('heading', { name: /Hello, Lab\./ })).toBeVisible({ timeout: 15_000 });
    const verifyDialog = page.locator('dialog[open]');
    if (await verifyDialog.count()) {
      await verifyDialog.getByRole('button', { name: /Close|Later|Skip/i }).first().click();
    }

    // Navigate to Health records
    await page.getByRole('navigation', { name: 'Workspace sections' }).getByRole('button', { name: 'Health records', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Health records', exact: true })).toBeVisible();

    const cases = [
      {
        file: 'kidney-report.pdf',
        typeLabel: 'Kidney function test',
        expectedInputs: [
          { name: 'Creatinine', value: '1.1', unit: 'mg/dL', low: '0.7', high: '1.3' },
          { name: 'eGFR', value: '82', unit: 'mL/min/1.73m2' },
          { name: 'BUN', value: '14', unit: 'mg/dL', low: '7', high: '20' },
        ],
        visibleResult: 'Creatinine',
      },
      {
        file: 'bone-report.pdf',
        typeLabel: 'Bone & mineral panel',
        expectedInputs: [
          { name: '25-OH Vitamin D', value: '28.5', unit: 'ng/mL', low: '30', high: '100' },
          { name: 'Calcium', value: '9.4', unit: 'mg/dL', low: '8.5', high: '10.5' },
        ],
        visibleResult: '25-OH Vitamin D',
      },
      {
        file: 'blood-report.pdf',
        typeLabel: 'Complete blood count',
        expectedInputs: [
          { name: 'Hemoglobin', value: '13.6', unit: 'g/dL', low: '12', high: '15.5' },
          { name: 'Platelets', value: '240', unit: 'K/uL', low: '150', high: '450' },
        ],
        visibleResult: 'Platelets',
      },
      {
        file: 'thyroid-scan.png',
        typeLabel: 'Thyroid test',
        expectedInputs: [
          { name: 'TSH', value: '2.4', unit: 'mIU/L', low: '0.4', high: '4' },
        ],
        visibleResult: 'TSH',
      },
    ];

    for (const c of cases) {
      await page.getByRole('button', { name: 'Upload report', exact: true }).click();
      const uploadDialog = page.getByRole('dialog', { name: 'Upload a medical report' });
      await expect(uploadDialog).toBeVisible();
      await uploadDialog.locator('input[type="file"]').setInputFiles(path.join(tmpDir, c.file));
      await uploadDialog.getByRole('button', { name: 'Upload for review', exact: true }).click();
      await expect(uploadDialog.getByRole('button', { name: 'Open document review', exact: true })).toBeVisible({ timeout: 15_000 });
      await uploadDialog.getByRole('button', { name: 'Open document review', exact: true }).click();

      const reviewDialog = page.getByRole('dialog', { name: `Review ${c.file}` });
      await expect(reviewDialog).toBeVisible();
      await expect(reviewDialog.getByText(c.typeLabel, { exact: true })).toBeVisible({ timeout: 25_000 });

      // Verify autofilled form fields inside the review dialog
      for (const exp of c.expectedInputs) {
        await expect(reviewDialog.locator(`input[value="${exp.name}"]`).first()).toBeVisible();
        await expect(reviewDialog.locator(`input[value="${exp.value}"]`).first()).toBeVisible();
        await expect(reviewDialog.locator(`input[value="${exp.unit}"]`).first()).toBeVisible();
      }

      // Confirm and save extracted rows into Lab results
      await reviewDialog.getByRole('button', { name: 'Confirm and save selected results', exact: true }).click();
      await expect(reviewDialog.getByText(/results? linked to your lab records/i)).toBeVisible({ timeout: 15_000 });
      await reviewDialog.getByRole('button', { name: 'Close' }).first().click();

      // Verify updated Lab results card displays the saved test immediately
      await expect(page.getByText(c.visibleResult, { exact: true }).first()).toBeVisible();
    }

    // Verify Overview / Dashboard reflects saved lab values & survives reload
    await page.getByRole('navigation', { name: 'Workspace sections' }).getByRole('button', { name: 'Overview', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Hello, Lab.' })).toBeVisible();
    await page.reload();
    await page.getByRole('navigation', { name: 'Workspace sections' }).getByRole('button', { name: 'Health records', exact: true }).click();
    await expect(page.getByText('Creatinine', { exact: true }).first()).toBeVisible();
    await expect(page.getByText('25-OH Vitamin D', { exact: true }).first()).toBeVisible();
    await expect(page.getByText('Platelets', { exact: true }).first()).toBeVisible();
    await expect(page.getByText('TSH', { exact: true }).first()).toBeVisible();
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});
