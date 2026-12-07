import { expect, test } from '@playwright/test';

const patientSections = [
  'Overview', 'Health records', 'Medicines', 'Doctors & visits', 'Reminders',
  'Food & nutrition', 'Fitness & lifestyle', 'Mental wellness', 'Health trends',
  'Nexa assistant', 'Profile & settings',
];

test.describe('Mobile workspace drawer', () => {
  test.use({ viewport: { width: 320, height: 600 }, isMobile: true, hasTouch: true, reducedMotion: 'reduce' });

  test('patient can find every section and dismiss the drawer', async ({ page }) => {
    await page.goto('/workspace');
    await page.getByRole('button', { name: 'Patient demo', exact: true }).tap();
    await expect(page.getByRole('heading', { name: /Hello, Ananya/ })).toBeVisible();

    const more = page.getByRole('navigation', { name: 'Mobile navigation' }).getByRole('button', { name: 'More' });
    const drawer = page.getByRole('dialog', { name: 'All sections' });
    await more.tap();
    const sections = drawer.getByRole('navigation', { name: 'All workspace sections' });
    await expect(sections.getByRole('button')).toHaveCount(patientSections.length);
    for (const [index, label] of patientSections.entries()) {
      await expect(sections.getByRole('button').nth(index).locator('span')).toHaveText(label);
    }
    await expect(sections.getByRole('button', { name: 'Overview' })).toHaveAttribute('aria-current', 'page');
    await expect(drawer.getByRole('button', { name: 'Close navigation' })).toBeFocused();
    await page.keyboard.press('Escape');
    await expect(drawer).toBeHidden();
    await expect(more).toBeFocused();

    await more.tap();
    await sections.getByRole('button', { name: 'Fitness & lifestyle' }).tap();
    await expect(page.getByRole('heading', { name: 'Fitness & lifestyle', exact: true })).toBeVisible();
    await expect(drawer).toBeHidden();
    await expect(more).toHaveClass(/selected/);

    const hamburger = page.getByRole('button', { name: 'Open navigation' });
    await hamburger.tap();
    await expect(drawer).toBeVisible();
    await page.touchscreen.tap(312, 30);
    await expect(drawer).toBeHidden();
    await expect(hamburger).toBeFocused();
  });

  test('clinicians can reach all five sections from More', async ({ page }) => {
    await page.goto('/workspace');
    await page.getByRole('button', { name: 'Doctor demo', exact: true }).tap();
    await page.getByRole('navigation', { name: 'Mobile navigation' }).getByRole('button', { name: 'More' }).tap();
    const drawer = page.getByRole('dialog', { name: 'All sections' });
    await expect(drawer.getByRole('navigation').getByRole('button')).toHaveCount(5);
    await drawer.getByRole('button', { name: 'Professional profile' }).tap();
    await expect(page.getByRole('heading', { name: 'Professional profile', exact: true }).first()).toBeVisible();
    await expect(drawer).toBeHidden();
  });
});
