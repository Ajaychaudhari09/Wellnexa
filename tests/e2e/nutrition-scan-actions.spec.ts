import {expect, test} from '@playwright/test';

test('all nutrition scanners are easy to reach from either tab on mobile', async ({page}) => {
  await page.setViewportSize({width: 390, height: 844});
  await page.goto('/workspace');
  await page.getByRole('button', {name: 'Patient demo', exact: true}).click();
  await page.getByRole('navigation', {name: 'Mobile navigation'}).getByRole('button', {name: 'More', exact: true}).click();
  await page.getByRole('navigation', {name: 'All workspace sections'}).getByRole('button', {name: 'Food & nutrition', exact: true}).click();
  const routes = [
    ['Scan barcode', 'Scan packaged food'],
    ['Scan nutrition label', 'Scan a nutrition label'],
    ['Scan food photo', 'Scan a food photo'],
  ];
  for (const tab of ['Food log', 'Meal plan & groceries']) {
    await page.getByRole('button', {name: tab, exact: true}).click();
    for (const [action, title] of routes) {
      const scan = page.getByRole('button', {name: action, exact: true});
      await expect(scan).toBeInViewport();
      await scan.click();
      const dialog = page.getByRole('dialog', {name: title});
      await expect(dialog).toBeVisible();
      await dialog.getByRole('button', {name: 'Close dialog', exact: true}).click();
    }
    await expect(page.getByRole('button', {name: tab, exact: true})).toHaveAttribute('aria-pressed', 'true');
  }
});
