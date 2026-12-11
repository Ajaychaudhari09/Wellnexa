import {expect, test} from '@playwright/test';

test('adult BMI calculator responds without modifying the saved profile', async ({page}) => {
  await page.goto('/workspace');
  await page.getByRole('button', {name:'Patient demo', exact:true}).click();
  await page.getByRole('navigation', {name:'Workspace sections'}).getByRole('button', {name:'Profile & settings', exact:true}).click();
  const saved = page.getByRole('heading', {name:'Health measurements'}).locator('..');
  await expect(saved).toBeVisible();
  const profileBefore = await saved.innerText();
  const ageCheck = page.getByRole('checkbox', {name:'I am 18 or older'});
  if (await ageCheck.count()) await ageCheck.check();
  await page.getByLabel('Calculator height (cm)').fill('159');
  await page.getByLabel('Calculator weight (kg)').fill('57.3');
  await expect(page.locator('output')).toContainText('BMI 22.7');
  await page.getByLabel('Calculator weight (kg)').fill('');
  await expect(page.locator('output')).toContainText('Enter height');
  await expect(saved).toHaveText(profileBefore.replace(/\s+/g, ' ').trim());
});
