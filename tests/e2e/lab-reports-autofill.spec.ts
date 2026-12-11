import { expect, test } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { randomUUID } from 'node:crypto';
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
    "Test | Units | Observed value | Reference interval\\nHemoglobin | g/dL | 13.6 | 12.0 to 15.5\\n"
    "Platelets 240 K/uL (150-450)\\n"
)
write_pdf("urinalysis.pdf", "URINALYSIS\\nTest | Result\\nUrine glucose | Negative\\nProtein: Trace\\n")
with fitz.open() as pdf:
    pdf.new_page().insert_text((50, 60), "X-RAY CHEST\\nFindings: Lungs are clear.")
    pdf.new_page().insert_text((50, 60),
        "CLINICAL BIOCHEMISTRY REPORT\\nCollection date: 2026-12-02\\n"
        "Investigation | Unit of measure | Reported value | Reference range\\n"
        "Ferritin | ng/mL | 42 | 20-100")
    pdf.save(f"{out_dir}/mixed.pdf")
with fitz.open() as pdf:
    p = pdf.new_page()
    p.insert_text((50, 60), "THYROID PROFILE\\nCollection date: 2026-12-01\\nTSH 4.6 mIU/L (0.4-4.0)\\n")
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
    await page.getByLabel('Password', { exact: true }).fill('Qa9!' + randomUUID());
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
          { name: 'TSH', value: '4.6', unit: 'mIU/L', low: '0.4', high: '4' },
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
      await expect(reviewDialog.getByRole('region', { name: 'Confirmed report summary' })).toBeVisible();
      await reviewDialog.getByRole('button', { name: 'Close' }).first().click();

      // Verify updated Lab results card displays the saved test immediately
      await expect(page.getByText(c.visibleResult, { exact: true }).first()).toBeVisible();
    }

    // Verify Overview / Dashboard reflects saved lab values & survives reload
    await page.getByRole('navigation', { name: 'Workspace sections' }).getByRole('button', { name: 'Overview', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Hello, Lab.' })).toBeVisible();
    const overview = page.locator('section').filter({ has: page.getByRole('heading', { name: 'Lab results at a glance' }) }).last();
    await expect(overview.getByText(/confirmed results on/)).toBeVisible();
    await expect(overview.getByText(/5 within the printed range · 2 outside · 1 without/)).toBeVisible();
    await expect(overview.getByText('TSH', { exact: true })).toBeVisible();
    await expect(overview.getByText('Above range', { exact: true })).toBeVisible();
    await page.reload();
    await expect(overview.getByText(/5 within the printed range · 2 outside · 1 without/)).toBeVisible();
    await page.getByRole('navigation', { name: 'Workspace sections' }).getByRole('button', { name: 'Health records', exact: true }).click();
    await expect(page.getByText('Creatinine', { exact: true }).first()).toBeVisible();
    await expect(page.getByText('25-OH Vitamin D', { exact: true }).first()).toBeVisible();
    await expect(page.getByText('Platelets', { exact: true }).first()).toBeVisible();
    await expect(page.getByText('TSH', { exact: true }).first()).toBeVisible();
    await page.getByRole('button', { name: 'Upload report', exact: true }).click();
    let dialog = page.getByRole('dialog', { name: 'Upload a medical report' });
    await dialog.locator('input[type="file"]').setInputFiles(path.join(tmpDir, 'urinalysis.pdf'));
    await dialog.getByRole('button', { name: 'Upload for review', exact: true }).click();
    dialog = page.getByRole('dialog', { name: 'Review urinalysis.pdf' });
    await expect(dialog.getByLabel('Findings / Impression (editable)')).toHaveValue(/Urine glucose: Negative\nProtein: Trace/);
    await expect(dialog.getByLabel('Result value')).toHaveCount(0);
    await dialog.getByRole('button', { name: 'Confirm and save private note' }).click();
    await expect(dialog.getByText('Reviewed note saved.', { exact: true })).toBeVisible();

    await dialog.getByRole('button', { name: 'Close' }).first().click();
    await page.getByRole('button', { name: 'Upload report', exact: true }).click();
    dialog = page.getByRole('dialog', { name: 'Upload a medical report' });
    await dialog.locator('input[type="file"]').setInputFiles(path.join(tmpDir, 'mixed.pdf'));
    await dialog.getByRole('button', { name: 'Upload for review', exact: true }).click();
    dialog = page.getByRole('dialog', { name: 'Review mixed.pdf' });
    await expect(dialog.getByText('Mixed report types', { exact: true })).toBeVisible({ timeout: 25_000 });
    await expect(dialog.locator('input[value="Ferritin"]')).toBeVisible();
    await expect(dialog.getByLabel('Verified notes')).toHaveValue(/Lungs are clear/);
    await dialog.getByRole('button', { name: 'Confirm and save selected results', exact: true }).click();
    await expect(dialog.getByText(/results? linked to your lab records/i)).toBeVisible();
    await dialog.getByRole('button', { name: 'Close' }).first().click();
    await page.getByRole('navigation', { name: 'Workspace sections' }).getByRole('button', { name: 'Overview', exact: true }).click();
    await expect(overview.getByText('1 within the printed range · 0 outside · 0 without a comparable printed range', { exact: true })).toBeVisible();


  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});
