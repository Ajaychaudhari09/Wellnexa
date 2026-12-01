import { test, expect } from '@playwright/test';

test.describe('WellNexa E2E safety and portal flows', () => {
  test('demo patient portal loads dashboard, conditions, medicines, and mark-area feedback', async ({ page }) => {
    await page.goto('/');
    await page.getByRole('button', { name: /patient/i }).first().click();

    await expect(page.getByRole('heading', { name: /health/i })).toBeVisible();

    // Verify Mark area feedback tool opens, selects a section, and displays privacy notice
    await page.getByRole('button', { name: /mark area/i }).click();
    await page.getByRole('button', { name: /use section/i }).click();
    await expect(page.getByText(/does not contain a screenshot or medical records/i)).toBeVisible();
    await page.getByRole('button', { name: /cancel/i }).click();

    // Verify Medicines page shows pharmacy ordering links
    await page.getByRole('link', { name: /medicines/i }).click();
    await expect(page.getByText(/buy medicines online/i)).toBeVisible();
    await expect(page.getByRole('link', { name: /netmeds/i }).first()).toBeVisible();
    await expect(page.getByRole('link', { name: /truemeds/i }).first()).toBeVisible();
    await expect(page.getByRole('link', { name: /apollo pharmacy/i }).first()).toBeVisible();

    // Verify Settings -> Data & privacy shows consent preferences
    await page.getByRole('link', { name: /settings/i }).click();
    await page.getByRole('button', { name: /data & privacy/i }).click();
    await expect(page.getByText(/privacy & consent preferences/i)).toBeVisible();
  });
});
