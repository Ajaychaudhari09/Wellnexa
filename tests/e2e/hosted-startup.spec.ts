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
