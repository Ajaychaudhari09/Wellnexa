import {expect, test} from '@playwright/test';

test.skip(process.env.WELLNEXA_QA_HOSTED !== '1', 'Requires a production-configured frontend with synthetic network fixtures.');

for (const attested of [true, false]) {
  test(`hosted startup ${attested ? 'reuses the normal-mode session result' : 'keeps the mode fallback for older backends'}`, async ({page}) => {
    let statusCalls = 0;
    await page.route(/\/api\/auth\/me(?:\?startup=1)?$/, route => route.fulfill({
      status:attested ? 200 : 401, json:attested ? {signed_out:true} : {detail:'Sign in to continue.'},
      headers:{'x-wellnexa-refresh':'none', ...(attested ? {'x-wellnexa-workspace-mode':'normal'} : {})}
    }));
    await page.route('**/api/status', route => {
      statusCalls++;
      return route.fulfill({status:200, headers:{'access-control-allow-origin':'*'},
        json:{ok:true, demo:!attested, email_verification_required:true}});
    });
    await page.goto('/workspace');
    if (attested) {
      await expect(page.getByRole('button',{name:'Sign in',exact:true})).toBeEnabled();
      expect(statusCalls).toBe(0);
    } else {
      await expect(page.getByRole('heading',{name:'Sign-in is temporarily unavailable'})).toBeVisible();
      expect(statusCalls).toBe(1);
    }
  });
}

test('a slow verified session does not wait for a redundant status request', async ({page}) => {
  let releaseSession!: () => void;
  const resumeSession = new Promise<void>(resolve => { releaseSession = resolve; });
  let sessionRequests = 0;
  let statusRequests = 0;
  await page.route(/\/api\/auth\/me\?startup=1$/, async route => {
    sessionRequests++;
    await resumeSession;
    await route.fulfill({status: 200, json: {signed_out: true}, headers: {
      'x-wellnexa-workspace-mode': 'normal', 'x-wellnexa-refresh': 'none',
    }});
  });
  await page.route('**/api/status', route => {
    statusRequests++;
    return route.fulfill({status: 503, headers: {'access-control-allow-origin':'*'}});
  });
  await page.goto('/workspace');
  await expect.poll(() => sessionRequests).toBe(1);
  await expect(page.getByRole('heading', {name: 'Sign in', exact: true})).toBeVisible();
  await page.waitForTimeout(1400); // Exceeds the old 1100 ms fallback timer.
  releaseSession();
  await expect(page.getByRole('button', {name: 'Sign in', exact: true})).toBeEnabled();
  expect(statusRequests).toBe(0);
});
