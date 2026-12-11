import {expect, test} from '@playwright/test';
import {execFileSync} from 'node:child_process';
import {randomUUID} from 'node:crypto';

test('partial packaged label prefills exact fields and saves only the confirmed amount', async ({page}) => {
  const png = execFileSync(process.env.WELLNEXA_PYTHON || 'python', ['-c', `
import fitz, sys
with fitz.open() as document:
    sheet = document.new_page()
    sheet.insert_text((50, 55), "\\n".join([
        "Product name: Synthetic juice", "Nutrition facts per 100 mL",
        "Energy 35 kcal", "Carbohydrate 8 g", "Sodium 12 mg",
    ]), fontsize=18)
    sys.stdout.buffer.write(sheet.get_pixmap(matrix=fitz.Matrix(3, 3)).tobytes("png"))
`]);
  await page.goto('/workspace?mode=register');
  await page.getByLabel('Full name').fill('Synthetic Label QA');
  await page.getByLabel('Email address').fill(randomUUID() + '@example.invalid');
  await page.getByLabel('Password',{exact:true}).fill('Qa9!' + randomUUID());
  await page.getByRole('button',{name:'Create account',exact:true}).click();
  await expect(page.getByRole('heading',{name:/Hello, Synthetic/})).toBeVisible();
  const verify = page.getByRole('dialog');
  if (await verify.count()) await verify.getByRole('button',{name:'Close dialog',exact:true}).click();

  await page.getByRole('navigation',{name:'Workspace sections'}).getByRole('button',{name:'Food & nutrition',exact:true}).click();
  await page.getByRole('button',{name:'Scan nutrition label',exact:true}).click();
  const dialog = page.getByRole('dialog',{name:'Scan a nutrition label'});
  await dialog.getByLabel('Upload nutrition-label photo').setInputFiles({name:'synthetic.png',mimeType:'image/png',buffer:png});
  await expect(dialog.getByLabel('Packaged food name')).toHaveValue('Synthetic juice',{timeout:25_000});
  await expect(dialog.getByLabel('Energy (kcal)')).toHaveValue('35');
  await expect(dialog.getByLabel('Carbohydrates (g)')).toHaveValue('8');
  await expect(dialog.getByLabel('Sodium (mg)')).toHaveValue('12');
  await expect(dialog.getByLabel('Protein (g)')).toHaveValue('');
  await expect(dialog.getByLabel('Fat (g)',{exact:true})).toHaveValue('');
  await expect(dialog.getByLabel('Amount eaten (mL)')).toHaveValue('');
  await expect(page.getByText('No foods were logged for this date.')).toBeVisible();

  await dialog.getByLabel('Amount eaten (mL)').fill('125');
  await dialog.getByLabel('Meal').selectOption('Snack');
  await dialog.getByRole('button',{name:'Confirm & log label values'}).click();
  await expect(page.getByRole('dialog')).toBeHidden();
  await expect(page.getByText('Logged Synthetic juice',{exact:false})).toBeVisible();
  await page.reload();
  await expect(page.getByText('Synthetic juice',{exact:true})).toBeVisible();
  const daily = page.locator('section.card',{has:page.getByRole('heading',{name:'Daily totals'})});
  await expect(daily.getByText('43.8',{exact:true})).toBeVisible();
  await expect(daily.getByText('Unknown',{exact:true})).toHaveCount(2);
});
