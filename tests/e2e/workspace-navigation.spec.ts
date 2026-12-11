import { expect, test } from '@playwright/test';

const workspacePath = '/api/health/workspace';
const workspace = (url: string) => new URL(url).pathname === workspacePath;

test('patient navigation coalesces recent reads but mutations and time-sensitive pages refresh', async ({ page }) => {
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.clock.install();
  let initial = true;
  let release!: () => void;
  const firstRead = new Promise<void>(done => {release = done;});
  await page.route('**/api/health/workspace', async route => {
    if (initial) {initial = false;await firstRead;}
    await route.continue();
  });
  let reads = 0;
  page.on('request', request => {if (request.method() === 'GET' && workspace(request.url())) reads++;});

  await page.goto('/workspace');
  await page.getByRole('button',{name:'Patient demo',exact:true}).click();
  try {
    await expect(page.getByRole('status').filter({hasText:'Loading your health workspace'})).toBeVisible();
    await expect(page.locator('.workspace-wait .health-loading-body')).toHaveCSS('animation-name', 'none');
  } finally {release();}
  await expect(page.getByRole('heading',{name:/Hello, Ananya/})).toBeVisible();
  const nav = page.getByRole('navigation',{name:'Workspace sections'});
  const start = reads;
  for (const [link, heading] of [
    ['Fitness & lifestyle','Fitness & lifestyle'],
    ['Mental wellness','Mental wellness'],
    ['Health trends','Health trends'],
    ['Food & nutrition','Nutrition'],
  ]) {
    await nav.getByRole('button',{name:link,exact:true}).click();
    await expect(page.getByRole('heading',{name:heading,exact:true})).toBeVisible();
  }
  expect(reads - start).toBe(0);

  await page.getByRole('button',{name:'Log food',exact:true}).first().click();
  const form = page.getByRole('dialog',{name:'Log food',exact:true});
  await form.getByLabel('Food from catalog').fill('Banana');
  await form.getByLabel('Quantity (g)').fill('71');
  const refreshed = page.waitForResponse(response => workspace(response.url()) && response.ok());
  await form.getByRole('button',{name:'Save food entry',exact:true}).click();
  const data = await (await refreshed).json();
  expect(data.rows).toEqual(expect.arrayContaining([expect.objectContaining({kind:'food',food:'Banana',grams:71})]));
  await expect(page.getByRole('status').filter({hasText:/Logged Banana/})).toBeVisible();

  const beforeRecent = reads;
  for (const link of ['Medicines', 'Health records']) {
    await nav.getByRole('button',{name:link,exact:true}).click();
    await expect(page.getByRole('heading',{name:link,exact:true})).toBeVisible();
  }
  expect(reads).toBe(beforeRecent);

  for (const link of ['Doctors & visits', 'Reminders']) {
    const freshRead = page.waitForResponse(response => workspace(response.url()) && response.ok());
    await nav.getByRole('button',{name:link,exact:link !== 'Reminders'}).click();
    await freshRead;
  }
  await page.clock.runFor(5_100);
  const afterWindow = page.waitForResponse(response => workspace(response.url()) && response.ok());
  await nav.getByRole('button',{name:'Health records',exact:true}).click();
  await afterWindow;
});

test('role switches and same-account re-login wait for their own fresh workspace', async ({ page }) => {
  let hold: Promise<void> | null = null;
  const pauseWorkspace = () => {
    let release!: () => void;
    hold = new Promise<void>(done => {release = done;});
    return () => {hold = null;release();};
  };
  await page.route('**/api/health/workspace', async route => {
    if (hold) await hold;
    // The browser can cancel the old owner's request during the switch.
    await route.continue().catch(() => {});
  });
  await page.goto('/workspace');
  const patient = page.getByRole('button',{name:'Patient demo',exact:true});
  await patient.click();
  const heading = page.getByRole('heading',{name:/Hello, Ananya/});
  await expect(heading).toBeVisible();

  const account = page.getByRole('button',{name:/Account menu/});
  const releaseOld = pauseWorkspace();
  try {
    const oldRead = page.waitForRequest(request => workspace(request.url()));
    await page.getByRole('navigation',{name:'Workspace sections'}).getByRole('button',{name:/Reminders/}).click();
    await oldRead;
    await account.click();
    await page.getByRole('button',{name:'Open doctor demo',exact:true}).click();
    await expect(page.getByRole('heading',{name:/Welcome, Dr/})).toBeVisible();
    await expect(heading).toHaveCount(0);
  } finally {releaseOld();}

  const assertFresh = async (login: () => Promise<void>) => {
    const release = pauseWorkspace();
    try {
      await login();
      await expect(page.getByRole('status').filter({hasText:'Loading your health workspace'})).toBeVisible();
      await expect(heading).toHaveCount(0);
    } finally {release();}
    await expect(heading).toBeVisible();
  };
  await assertFresh(async () => {
    await account.click();
    await page.getByRole('button',{name:'Open patient demo',exact:true}).click();
  });
  await account.click();
  await page.getByRole('button',{name:'Sign out',exact:true}).click();
  await assertFresh(() => patient.click());
});
