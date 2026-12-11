import {expect, test} from '@playwright/test';

for (const fixture of [
  {label:'desktop', viewport:{width:1440,height:900}, motion:'no-preference' as const},
  {label:'mobile with reduced motion', viewport:{width:320,height:720}, motion:'reduce' as const},
]) {
  test('loading mascot on ' + fixture.label + ' follows the real pending request', async ({page}, info) => {
    await page.setViewportSize(fixture.viewport);
    await page.emulateMedia({reducedMotion:fixture.motion});
    let release!: () => void;
    const blocked = new Promise<void>(done => {release = done;});
    await page.route('**/api/health/workspace', async route => {
      if (route.request().method() === 'GET') await blocked;
      await route.continue();
    });

    await page.goto('/workspace');
    await page.getByRole('button',{name:'Patient demo',exact:true}).click();
    try {
      const status = page.getByRole('status').filter({hasText:'Loading your health workspace'});
      await expect(status).toBeVisible();
      await expect(status.locator('svg')).toHaveAttribute('aria-hidden','true');
      await expect(status.locator('.health-loading-body')).toHaveCSS('animation-name',
        fixture.motion === 'reduce' ? 'none' : 'health-loader-bob');
      await expect(status.locator('.pulse-arm')).toHaveCSS('animation-name',
        fixture.motion === 'reduce' ? 'none' : 'pulse-wave');
      await expect(status.locator('.pulse-eyes')).toHaveCSS('animation-name',
        fixture.motion === 'reduce' ? 'none' : 'pulse-blink');
      await expect(status.locator('.health-loading-dots i').first()).toHaveCSS('animation-name',
        fixture.motion === 'reduce' ? 'none' : 'health-loader-dot');
      const gaze = status.locator('.health-loading-hover i');
      if (fixture.motion === 'no-preference') {
        await gaze.first().hover();
        await expect(status.locator('.pulse-eyes')).toHaveCSS('translate', '-2px');
        await gaze.last().hover();
        await expect(status.locator('.pulse-eyes')).toHaveCSS('translate', '2px');
      } else {
        await expect(gaze.first()).toBeHidden();
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      await page.screenshot({path:info.outputPath('mascot.png'), animations:'allow'});
    } finally {release();}
    await expect(page.getByRole('heading',{name:/Hello, Ananya/})).toBeVisible();
    await expect(page.getByRole('status').filter({hasText:'Loading your health workspace'})).toHaveCount(0);
  });
}
