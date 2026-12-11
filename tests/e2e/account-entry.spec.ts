import {randomUUID} from 'node:crypto';
import {expect, test} from '@playwright/test';

test('landing signup saves a synthetic account and sign-out returns to password sign-in', async ({page}) => {
  await page.goto('/');
  await page.getByRole('link',{name:'Create account',exact:true}).first().click();
  await expect(page.getByRole('heading',{name:'Create your account',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Doctor',exact:true}).click();
  await expect(page.getByLabel('Issuing State Medical Council')).toBeVisible();
  await page.getByRole('button',{name:'Patient',exact:true}).click();
  await expect(page.getByLabel('Issuing State Medical Council')).toHaveCount(0);
  const email = 'browser-qa-' + randomUUID() + '@example.invalid';
  const password = 'Synthetic-test-phrase-17785!';
  await page.getByLabel('Full name').fill('Synthetic Account Check');
  await page.getByLabel('Email address').fill(email);
  await page.getByLabel('Password',{exact:true}).fill(password);
  const registration = page.waitForResponse(r => new URL(r.url()).pathname==='/api/auth/register' && r.request().method()==='POST');
  await page.getByRole('button',{name:'Create account',exact:true}).click();
  expect((await registration).status()).toBe(201);
  await expect(page).not.toHaveURL(/mode=register/);
  await expect(page.getByRole('heading',{name:/Hello, Synthetic/})).toBeVisible();
  await page.getByRole('dialog').getByRole('button',{name:'Close dialog',exact:true}).click();
  await page.getByRole('button',{name:/Account menu/}).click();
  await page.getByRole('button',{name:'Sign out',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Sign in',exact:true})).toBeVisible();
  await page.getByLabel('Email address').fill(email);
  await page.getByLabel('Password',{exact:true}).fill(password);
  const signin = page.waitForResponse(r => new URL(r.url()).pathname==='/api/auth/login' && r.request().method()==='POST');
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  expect((await signin).status()).toBe(200);
  await expect(page.getByRole('heading',{name:/Hello, Synthetic/})).toBeVisible();
});

test('clinician signup explains field corrections and keeps a well-formed application pending', async ({page}) => {
  await page.goto('/workspace?mode=register');
  await page.getByRole('button',{name:'Doctor',exact:true}).click();
  const council=page.getByLabel('Issuing State Medical Council');
  const number=page.getByLabel('Professional registration number');
  await page.getByLabel('Full name').fill('Synthetic Doctor Check');
  await page.getByLabel('Email address').fill('doctor-browser-' + randomUUID() + '@example.invalid');
  await page.getByLabel('Password',{exact:true}).fill('Synthetic-test-phrase-17785!');
  await council.fill('123');
  await number.fill('No digits');
  await page.getByRole('button',{name:'Create account',exact:true}).click();
  await expect(council).toHaveAttribute('aria-invalid','true');
  await expect(number).toHaveAttribute('aria-invalid','true');
  await expect(page.getByText('Enter the issuing council name as printed on your certificate.')).toBeVisible();
  await council.fill('Gujarat Medical Council');
  await number.fill('ABC/123456789-A');
  await expect(number).not.toHaveAttribute('aria-invalid','true');
  const request = page.waitForResponse(r => new URL(r.url()).pathname==='/api/auth/register' && r.request().method()==='POST');
  await page.getByRole('button',{name:'Create account',exact:true}).click();
  const result=await request;
  expect(result.status()).toBe(201);
  expect((await result.json()).verified).toBe(false);
});

test('startup checks the existing session while the backend readiness check is waiting', async ({page}) => {
  await page.setViewportSize({width:390,height:844});
  let release!: () => void;
  const hold = new Promise<void>(done => {release = done;});
  await page.route('**/api/status', async route => {
    await hold;
    await route.continue().catch(() => {});
  });
  let refreshes = 0;
  page.on('request', request => { if (new URL(request.url()).pathname === '/api/auth/refresh') refreshes++; });
  const identity = page.waitForRequest(request => new URL(request.url()).pathname === '/api/auth/me');
  const status = page.waitForRequest(request => new URL(request.url()).pathname === '/api/status');
  await page.goto('/workspace');
  try {
    expect((await identity).method()).toBe('GET');
    const statusRequest = await status;
    expect(statusRequest.method()).toBe('GET');
    expect(statusRequest.headers()['x-wellnexa-request']).toBeUndefined();
    await expect(page.getByRole('status').filter({hasText:'Connecting to WellNexa'})).toBeVisible();
    await expect(page.getByRole('heading',{name:'Sign in',exact:true})).toBeVisible();
    const submit = page.getByRole('button', {name:'Sign in', exact:true});
    await expect(submit).toBeDisabled();
    await page.getByLabel('Email address').fill('synthetic-warmup@example.invalid');
    await page.getByLabel('Password',{exact:true}).fill('synthetic-warmup-only');
    await expect(submit).toBeDisabled();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  } finally {release();}
  await expect(page.getByRole('heading',{name:'Sign in',exact:true})).toBeVisible();
  await expect(page.getByRole('button',{name:'Sign in',exact:true})).toBeEnabled();
  await expect(page.getByLabel('Email address')).toHaveValue('synthetic-warmup@example.invalid');
  expect(refreshes).toBe(0);
});
