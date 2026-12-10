import {expect, test} from '@playwright/test';

test('sign-in and sign-up are visible in the static HTML without JavaScript', async ({browser,baseURL}) => {
  const context = await browser.newContext({javaScriptEnabled:false, viewport:{width:1366,height:900},baseURL});
  try {
    const page = await context.newPage();
    await page.goto('/workspace');
    await expect(page.getByRole('heading',{name:'Sign in',exact:true})).toBeVisible();
    await expect(page.getByRole('button',{name:'Sign in',exact:true})).toBeDisabled();
    await page.goto('/register');
    await expect(page.getByRole('heading',{name:'Create your account',exact:true})).toBeVisible();
    await expect(page.getByRole('button',{name:'Create account',exact:true})).toBeDisabled();
  } finally { await context.close(); }
});

test('a wide touchscreen uses readable navigation instead of showing the desktop sidebar', async ({browser,baseURL}) => {
  const context = await browser.newContext({viewport:{width:980,height:1300},hasTouch:true,baseURL});
  try {
    const page = await context.newPage();
    await page.goto('/workspace');
    await page.getByRole('button',{name:'Patient demo',exact:true}).click();
    await expect(page.getByRole('heading',{name:/Hello, Ananya/})).toBeVisible();
    await expect(page.locator('.sidebar')).toBeHidden();
    const navigation = page.getByRole('navigation',{name:'Mobile navigation'});
    await expect(navigation).toBeVisible();
    await navigation.getByRole('button',{name:'More',exact:true}).click();
    await expect(page.getByRole('dialog',{name:'All sections',exact:true})).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  } finally { await context.close(); }
});

test('desktop patient overview keeps the sidebar and lays out real summaries without overflow', async ({page}) => {
  await page.setViewportSize({width:1366,height:900});
  await page.goto('/workspace');
  await page.getByRole('button',{name:'Patient demo',exact:true}).click();
  await expect(page.getByRole('heading',{name:/Hello, Ananya/})).toBeVisible();
  await expect(page.locator('.sidebar')).toBeVisible();
  await expect(page.getByRole('navigation',{name:'Mobile navigation'})).toBeHidden();
  await expect(page.getByRole('heading',{name:'Nutrition today',exact:true})).toBeVisible();
  const cardWidths = await page.locator('.dashboard-grid > .card').evaluateAll(cards =>
    cards.map(card => card.getBoundingClientRect().width));
  expect(cardWidths.length).toBeGreaterThanOrEqual(2);
  expect(Math.abs(cardWidths[0] - cardWidths[1])).toBeLessThan(2);
  if (cardWidths.length % 2 === 1) expect(cardWidths.at(-1)!).toBeGreaterThan(1.9 * cardWidths[0]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test('Nexa avoids the 30-second full workspace refresh but rechecks on return to Overview', async ({page}) => {
  await page.clock.install();
  let workspaceReads = 0;
  page.on('request', req => {
    if (new URL(req.url()).pathname === '/api/health/workspace' && req.method() === 'GET') workspaceReads++;
  });
  await page.goto('/workspace');
  await page.getByRole('button',{name:'Patient demo',exact:true}).click();
  await expect(page.getByRole('heading',{name:/Hello, Ananya/})).toBeVisible();
  const nav = page.getByRole('navigation',{name:'Workspace sections'});
  await nav.getByRole('button',{name:'Nexa assistant',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Nexa AI health assistant'})).toBeVisible();
  const before = workspaceReads;
  await page.clock.runFor(31_000);
  expect(workspaceReads).toBe(before);
  const refresh = page.waitForRequest(req => new URL(req.url()).pathname === '/api/health/workspace' && req.method() === 'GET');
  await nav.getByRole('button',{name:'Overview',exact:true}).click();
  await refresh;
  await expect(page.getByRole('heading',{name:/Hello, Ananya/})).toBeVisible();
});
