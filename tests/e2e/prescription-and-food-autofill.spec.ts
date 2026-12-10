import { expect, test } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

function makeSyntheticFixtures(dir: string) {
  const py = fs.existsSync('.venv/Scripts/python.exe') ? '.venv/Scripts/python.exe' : 'python';
  const script = `
import sys, fitz
out_dir = sys.argv[1]

with fitz.open() as pdf:
    p = pdf.new_page()
    p.insert_text((50, 60),
        "PRESCRIPTION\\n"
        "1. Tab. Amoxicillin 500 mg - 1 tablet twice daily at 08:00 and 20:00 for 7 days\\n"
        "2. Cap. Omeprazole 20 mg - 1 capsule once daily at 07:30 for 14 days\\n"
    )
    pdf.save(f"{out_dir}/rx-digital.pdf")

with fitz.open() as pdf:
    p = pdf.new_page()
    p.insert_text((50, 60),
        "PRESCRIPTION\\n"
        "Rx: Tab. Azithromycin 500 mg - 1 tablet once daily for 5 days\\n"
    )
    p.get_pixmap(matrix=fitz.Matrix(3, 3)).save(f"{out_dir}/rx-scan.png")

with fitz.open() as pdf:
    p = pdf.new_page()
    p.insert_text((50, 60),
        "Nutrition facts per 100 g\\n"
        "Energy 240 kcal\\n"
        "Protein 9 g\\n"
        "Carbohydrate 22 g\\n"
        "Total fat 12 g\\n"
        "Dietary fiber 4 g\\n"
        "Sodium 150 mg\\n"
    )
    p.get_pixmap(matrix=fitz.Matrix(3, 3)).save(f"{out_dir}/food-label.png")
`;
  execFileSync(py, ['-c', script, dir], { stdio: 'inherit' });
}

test('prescription OCR autofills prescription & schedule fields and nutrition label OCR autofills Food Log & Overview', async ({ page }) => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'wn-rxfood-'));
  makeSyntheticFixtures(tmpDir);

  try {
    await page.goto('/workspace?mode=register');
    const unique = `rxfood_${Date.now()}@demo.example`;
    await page.getByLabel('Full name').fill('Rx Food QA');
    await page.getByLabel('Email address').fill(unique);
    await page.getByLabel('Password', { exact: true }).fill('Magnolia-lantern-2049!');
    await page.getByRole('button', { name: 'Create account', exact: true }).click();
    await expect(page.getByRole('heading', { name: /Hello, Rx\./ })).toBeVisible({ timeout: 15_000 });
    const verifyDialog = page.locator('dialog[open]');
    if (await verifyDialog.count()) {
      await verifyDialog.getByRole('button', { name: /Close|Later|Skip/i }).first().click();
    }

    // 1. Medicines -> Prescriptions & pharmacies -> Upload digital prescription PDF
    await page.getByRole('navigation', { name: 'Workspace sections' }).getByRole('button', { name: 'Medicines', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Medicines', exact: true })).toBeVisible();
    await page.getByRole('button', { name: 'Prescriptions & pharmacies', exact: true }).click();
    await page.getByRole('button', { name: 'Upload prescription', exact: true }).click();

    let dialog = page.getByRole('dialog', { name: 'Upload a prescription' });
    await expect(dialog).toBeVisible();
    await dialog.locator('input[type="file"]').setInputFiles(path.join(tmpDir, 'rx-digital.pdf'));
    await dialog.getByRole('button', { name: 'Upload for review', exact: true }).click();
    await expect(dialog.getByRole('button', { name: 'Open document review', exact: true })).toBeVisible({ timeout: 15_000 });
    await dialog.getByRole('button', { name: 'Open document review', exact: true }).click();

    dialog = page.getByRole('dialog', { name: 'Review rx-digital.pdf' });
    await expect(dialog).toBeVisible();
    await expect(dialog.getByText('Medicine: Amoxicillin')).toBeVisible({ timeout: 20_000 });
    await expect(dialog.getByText('Medicine: Omeprazole')).toBeVisible();

    await expect(dialog.getByLabel('Medicine name').first()).toHaveValue('Amoxicillin');
    await expect(dialog.getByLabel('Dose to take').first()).toHaveValue('1 tablet');
    await expect(dialog.getByLabel('Frequency').first()).toHaveValue('twice daily at 08:00 and 20:00');
    await expect(dialog.getByLabel('Duration').first()).toHaveValue('7 days');
    await expect(dialog.getByLabel('Prescription instructions (including strength and form)').first()).toContainText('500 mg');

    await dialog.getByRole('button', { name: 'Confirm prescription', exact: true }).first().click();
    await expect(dialog.getByText('Confirmed prescription. A reminder schedule is saved separately.')).toBeVisible({ timeout: 10_000 });
    await dialog.getByRole('button', { name: 'Review reminder schedule', exact: true }).click();

    // Schedule dialog opens prefilled from prescription
    dialog = page.locator('dialog[open]');
    await expect(dialog.getByRole('heading', { name: 'Add medicine schedule' })).toBeVisible();
    await expect(dialog.getByLabel('Medicine name')).toHaveValue('Amoxicillin');
    await expect(dialog.getByLabel('Dose as prescribed')).toHaveValue('1 tablet');
    await expect(dialog.getByLabel('Frequency from prescription')).toHaveValue('twice daily at 08:00 and 20:00');
    await expect(dialog.getByLabel('First reminder time')).toHaveValue('08:00');
    await expect(dialog.getByLabel('Reminder time 2', { exact: true })).toHaveValue('20:00');
    await expect(dialog.getByLabel('Stock used per dose')).toHaveValue('1');
    await expect(dialog.getByLabel('Stock unit')).toHaveValue('tablet');

    const today = new Date().toISOString().slice(0, 10);
    await dialog.getByLabel('Start date').fill(today);
    await expect(dialog.getByLabel('End date')).not.toHaveValue('');
    await dialog.getByRole('button', { name: 'Save schedule', exact: true }).click();
    await expect(page.getByText('Amoxicillin')).toBeVisible({ timeout: 10_000 });

    // 2. Upload scanned prescription PNG (real Tesseract OCR, no explicit clock time -> blank time field)
    await page.getByRole('button', { name: 'Prescriptions & pharmacies', exact: true }).click();
    await page.getByRole('button', { name: 'Upload prescription', exact: true }).click();
    dialog = page.getByRole('dialog', { name: 'Upload a prescription' });
    await expect(dialog).toBeVisible();
    await dialog.locator('input[type="file"]').setInputFiles(path.join(tmpDir, 'rx-scan.png'));
    await dialog.getByRole('button', { name: 'Upload for review', exact: true }).click();
    await expect(dialog.getByRole('button', { name: 'Open document review', exact: true })).toBeVisible({ timeout: 15_000 });
    await dialog.getByRole('button', { name: 'Open document review', exact: true }).click();

    dialog = page.getByRole('dialog', { name: 'Review rx-scan.png' });
    await expect(dialog).toBeVisible();
    await expect(dialog.getByText('Medicine: Azithromycin')).toBeVisible({ timeout: 25_000 });
    await expect(dialog.getByLabel('Medicine name').first()).toHaveValue('Azithromycin');
    await expect(dialog.getByLabel('Dose to take').first()).toHaveValue('1 tablet');
    await expect(dialog.getByLabel('Frequency').first()).toHaveValue('once daily');
    await expect(dialog.getByLabel('Duration').first()).toHaveValue('5 days');

    await dialog.getByRole('button', { name: 'Confirm prescription', exact: true }).first().click();
    await expect(dialog.getByText('Confirmed prescription. A reminder schedule is saved separately.')).toBeVisible({ timeout: 10_000 });
    await dialog.getByRole('button', { name: 'Review reminder schedule', exact: true }).click();

    dialog = page.locator('dialog[open]');
    await expect(dialog.getByLabel('First reminder time')).toHaveValue('');
    await dialog.getByLabel('First reminder time').fill('09:00');
    await dialog.getByLabel('Start date').fill(today);
    await dialog.getByRole('button', { name: 'Save schedule', exact: true }).click();
    await expect(page.getByText('Azithromycin')).toBeVisible({ timeout: 10_000 });

    // 3. Nutrition -> Scan nutrition label (real Tesseract OCR) -> editable autofill -> Food log & Overview
    await page.getByRole('navigation', { name: 'Workspace sections' }).getByRole('button', { name: 'Food & nutrition', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Nutrition', exact: true })).toBeVisible();
    await page.getByRole('button', { name: 'Scan nutrition label', exact: true }).click();

    dialog = page.locator('dialog[open]');
    await expect(dialog.getByRole('heading', { name: 'Scan a nutrition label' })).toBeVisible();
    await dialog.getByLabel('Upload nutrition-label photo').setInputFiles(path.join(tmpDir, 'food-label.png'));

    await expect(dialog.getByLabel('Packaged food name')).toBeVisible({ timeout: 25_000 });
    await expect(dialog.getByLabel('Energy (kcal)')).toHaveValue('240');
    await expect(dialog.getByLabel('Protein (g)')).toHaveValue('9');
    await expect(dialog.getByLabel('Carbohydrates (g)')).toHaveValue('22');
    await expect(dialog.getByLabel('Fat (g)', { exact: true })).toHaveValue('12');
    await expect(dialog.getByLabel('Fiber (g)')).toHaveValue('4');
    await expect(dialog.getByLabel('Sodium (mg)')).toHaveValue('150');
    await expect(dialog.getByLabel('Sugars (g)')).toHaveValue('');
    await expect(dialog.getByLabel('Salt (g)')).toHaveValue('');

    await dialog.getByLabel('Packaged food name').fill('Synthetic Oat Bar');
    await dialog.getByLabel('Amount eaten (g)').fill('50');
    await dialog.getByLabel('Meal').selectOption('Snack');
    await dialog.getByRole('button', { name: 'Confirm & log label values', exact: true }).click();

    await expect(page.getByText(/Logged Synthetic Oat Bar/)).toBeVisible({ timeout: 10_000 });
    await expect(page.getByText('Synthetic Oat Bar', { exact: true })).toBeVisible();
    await expect(page.getByText('120').first()).toBeVisible();

    await page.getByRole('button', { name: 'See today in Overview', exact: true }).click();
    await expect(page.getByText(/120\s*kcal/i).first()).toBeVisible({ timeout: 10_000 });

    // 4. Reload persistence check across Medicines and Nutrition
    await page.reload();
    const afterVerify = page.locator('dialog[open]');
    if (await afterVerify.count()) {
      await afterVerify.getByRole('button', { name: /Close|Later|Skip/i }).first().click();
    }
    await expect(page.getByText(/120\s*kcal/i).first()).toBeVisible({ timeout: 15_000 });

    await page.getByRole('navigation', { name: 'Workspace sections' }).getByRole('button', { name: 'Medicines', exact: true }).click();
    await page.getByRole('button', { name: 'Medicine schedules', exact: true }).click();
    await expect(page.getByText('Amoxicillin')).toBeVisible({ timeout: 10_000 });
    await expect(page.getByText('Azithromycin')).toBeVisible();
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});
