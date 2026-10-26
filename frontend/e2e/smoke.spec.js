import { test, expect } from '@playwright/test';

test('landing page loads', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'A clearer picture of your health starts here.' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Log in', exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'Get started' }).click();
  await expect(page).toHaveURL(/\/register$/, { timeout: 15000 });
  await expect(page.getByRole('heading', { name: 'Create your account.' })).toBeVisible();
});

test('an unconfigured service worker URL does not crash the dev server', async ({ page }) => {
  const response = await page.request.get('/sw.js');
  expect(response.status()).toBe(404);
});

test('notifications can be marked as read individually and in bulk', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('wellnexa_token', 'playwright-test-token'));
  const notifications = [
    { id: 'notice-1', title: 'Test reminder one', body: 'First test notification', created_at: new Date().toISOString(), is_read: false, action_url: null },
    { id: 'notice-2', title: 'Test reminder two', body: 'Second test notification', created_at: new Date().toISOString(), is_read: false, action_url: null },
  ];

  await page.route('**/api/v1/notifications**', async route => {
    const request = route.request();
    const pathname = new URL(request.url()).pathname;
    if (request.method() === 'GET' && pathname === '/api/v1/notifications') {
      await route.fulfill({ json: { success: true, data: notifications } });
      return;
    }
    if (request.method() === 'POST' && pathname.endsWith('/mark-all-read')) {
      notifications.forEach(item => { item.is_read = true; });
      await route.fulfill({ json: { success: true, data: { updated_count: notifications.length } } });
      return;
    }
    const match = pathname.match(/\/notifications\/([^/]+)\/read$/);
    if (request.method() === 'POST' && match) {
      const item = notifications.find(row => row.id === match[1]);
      item.is_read = true;
      await route.fulfill({ json: { success: true, data: item } });
      return;
    }
    await route.fulfill({ status: 404, json: { message: 'Unexpected test request' } });
  });

  await page.goto('/notifications');
  const first = page.locator('article').filter({ hasText: 'Test reminder one' });
  await expect(page.getByText('2 unread')).toBeVisible();
  await first.getByRole('button', { name: 'Mark as read' }).click();
  await expect(first.getByText('Read')).toBeVisible();
  await expect(page.getByText('1 unread')).toBeVisible();
  await page.getByRole('button', { name: 'Mark all as read' }).click();
  await expect(page.getByText('0 unread')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Mark all as read' })).toBeDisabled();
});

test('signed-in shell exposes all modules and opens mobile navigation', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addInitScript(() => localStorage.setItem('wellnexa_token', 'playwright-test-token'));
  await page.route('**/api/v1/dashboard/home', route => route.fulfill({ json: { success: true, data: { greeting: 'Good morning' } } }));
  await page.goto('/dashboard');
  await expect(page.getByRole('heading', { name: 'Explore your health space' })).toBeVisible();
  await page.getByRole('button', { name: /toggle navigation/i }).click();
  await expect(page.getByRole('navigation', { name: 'Health modules' })).toBeVisible();
  const navigation = page.getByRole('navigation', { name: 'Health modules' });
  await expect(navigation.getByRole('link', { name: 'Privacy & sharing' })).toBeVisible();
  await expect(navigation.getByRole('link', { name: 'Health metrics' })).toBeVisible();
});

test('health metrics form submits a measurement to the API', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('wellnexa_token', 'playwright-test-token'));
  let submitted = false;
  await page.route('**/api/v1/metrics**', async route => {
    if (route.request().method() === 'POST') { submitted = true; await route.fulfill({ json: { success: true, data: [] } }); return; }
    await route.fulfill({ json: { success: true, data: [] } });
  });
  await page.goto('/health');
  await page.getByLabel('Value').fill('68');
  await page.getByRole('button', { name: 'Save measurement' }).click();
  await expect.poll(() => submitted).toBe(true);
  await expect(page.getByText('Measurement saved.')).toBeVisible();
});
