import { test, expect } from '@playwright/test';

test('local feedback preview excludes screenshots, pharmacy links are external, and privacy controls are reachable', async ({page}) => {
  await page.goto('/workspace');
  await page.getByRole('button', {name:'Patient demo', exact:true}).click();
  await expect(page.getByRole('heading', {name:/Hello, Ananya/})).toBeVisible();
  const nav = page.getByRole('navigation', {name:'Workspace sections'});

  await page.getByRole('button', {name:'Mark area', exact:true}).click();
  await page.getByRole('button', {name:'Use section', exact:true}).click();
  await expect(page.getByText(/does not contain a screenshot or medical records/i)).toBeVisible();
  await page.getByRole('button', {name:'Close dialog', exact:true}).click();

  await nav.getByRole('button', {name:'Medicines', exact:true}).click();
  await page.getByRole('button', {name:'Prescriptions & pharmacies',exact:true}).click();
  await expect(page.getByRole('heading', {name:'External pharmacies',exact:true})).toBeVisible();
  for (const [name, url] of [
    ['Netmeds', 'https://www.netmeds.com/'], ['Truemeds', 'https://www.truemeds.in/'], ['Apollo Pharmacy', 'https://www.apollopharmacy.in/'],
  ]) {
    const link = page.getByRole('link', {name, exact:true});
    await expect(link).toHaveAttribute('href',url);
    await expect(link).toHaveAttribute('rel',/noreferrer/);
  }

  await nav.getByRole('button', {name:'Profile & settings',exact:true}).click();
  await page.getByRole('button', {name:'Data & privacy',exact:true}).click();
  await expect(page.getByRole('heading', {name:'Privacy & consent preferences'})).toBeVisible();
});
