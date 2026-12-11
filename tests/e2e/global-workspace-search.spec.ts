import { randomUUID } from 'node:crypto';
import { expect, test } from '@playwright/test';

test('mobile search uses the project dialog and finds another module without posting data', async ({page}) => {
  await page.setViewportSize({width:320,height:720});
  await page.goto('/workspace?mode=register');
  await page.getByLabel('Full name').fill('Search QA Patient');
  await page.getByLabel('Email address').fill(randomUUID() + '@example.invalid');
  await page.getByLabel('Password',{exact:true}).fill('Qa9!' + randomUUID());
  await page.getByRole('button',{name:'Create account',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Hello, Search.'})).toBeVisible();
  if (await page.locator('dialog[open]').count()) await page.getByRole('button',{name:'Close dialog'}).click();
  const open = page.getByRole('button',{name:'Search WellNexa',exact:true});
  await open.click();
  const dialog = page.getByRole('dialog',{name:'Search WellNexa'});
  const input = dialog.getByRole('combobox',{name:'Find a WellNexa tool'});
  await input.fill('barcode');
  await expect(dialog.getByRole('option',{name:'Food & nutrition'})).toBeVisible();
  await input.press('ArrowDown');
  await input.press('Enter');
  await expect(dialog).toHaveCount(0);
  await expect(page.getByRole('heading',{name:'Nutrition',exact:true})).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await open.click();
  await input.fill('journal');
  await dialog.getByRole('option',{name:'Mental wellness'}).click();
  await expect(page.getByRole('heading',{name:'Mental wellness',exact:true})).toBeVisible();
});

test('invalid shared form shows a styled inline error and keeps focus on the missing input', async ({page}) => {
  await page.goto('/workspace');
  await page.getByRole('button',{name:'Patient demo',exact:true}).click();
  await page.getByRole('navigation',{name:'Workspace sections'}).getByRole('button',{name:'Fitness & lifestyle',exact:true}).click();
  await page.getByRole('button',{name:'Log steps',exact:true}).click();
  const dialog = page.getByRole('dialog',{name:'Log fitness or lifestyle metric'});
  await dialog.getByRole('button',{name:'Save activity',exact:true}).click();
  await expect(dialog.locator('.alert.danger')).toContainText('Amount (steps)');
  await expect(dialog.getByLabel('Amount (steps)',{exact:true})).toBeFocused();
  await dialog.getByLabel('Amount (steps)',{exact:true}).fill('25');
  await expect(dialog.locator('.alert.danger')).toHaveCount(0);
});
