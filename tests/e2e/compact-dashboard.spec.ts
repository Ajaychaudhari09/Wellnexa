import {randomUUID} from 'node:crypto';
import {expect, test} from '@playwright/test';

test('new patient sees one compact starting point instead of several empty dashboard widgets', async ({page}) => {
  await page.setViewportSize({width:390,height:844});
  await page.goto('/workspace?mode=register');
  await page.getByLabel('Full name').fill('Synthetic Overview');
  await page.getByLabel('Email address').fill(randomUUID() + '@example.invalid');
  await page.getByLabel('Password',{exact:true}).fill('Synthetic-overview-321!');
  await page.getByRole('button',{name:'Create account',exact:true}).click();
  await expect(page.getByRole('heading',{name:/Hello, Synthetic/})).toBeVisible();
  if (await page.getByRole('dialog').count()) await page.getByRole('button',{name:'Close dialog',exact:true}).click();
  await expect(page.getByText('No health activity yet', {exact:true})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Activity overview'})).toHaveCount(0);
  await expect(page.getByRole('heading',{name:'Nutrition today'})).toHaveCount(0);
  await expect(page.getByRole('button',{name:/Book a visit/})).toHaveCount(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole('button',{name:/Book a visit/}).click();
  await expect(page.getByRole('heading',{name:'Available doctors',exact:true})).toBeVisible();
});
