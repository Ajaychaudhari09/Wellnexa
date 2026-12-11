import { expect, test } from '@playwright/test';
const sections = [
  [/^Overview$/, /^Hello, Ananya/], [/^Health records$/, /^Health records$/], [/^Medicines$/, /^Medicines$/],
  [/^Doctors & visits$/, /^Doctors & visits$/], [/^Reminders/, /^Reminders$/],
  [/^Food & nutrition$/, /^Nutrition$/], [/^Fitness & lifestyle$/, /^Fitness & lifestyle$/],
  [/^Mental wellness$/, /^Mental wellness$/], [/^Health trends$/, /^Health trends$/],
  [/^Nexa assistant$/, /^Nexa AI health assistant$/], [/^Profile & settings$/, /^Profile & settings$/],
];
for (const width of [320, 890, 1366]) {
  test('all eleven patient pages fit at ' + width, async ({page}) => {
    await page.setViewportSize({width, height: 860});
    const errors: string[] = [];
    page.on('pageerror', err => errors.push(err.message));
    await page.goto('/workspace');
    await page.getByRole('button',{name:'Patient demo',exact:true}).click();
    const more = page.getByRole('navigation',{name:'Mobile navigation'}).getByRole('button',{name:'More'});
    const nav = width < 680 ? page.getByRole('navigation',{name:'All workspace sections'}) : page.getByRole('navigation',{name:'Workspace sections'});
    for (const [label, title] of sections) {
      if (width < 680) await more.click();
      await nav.getByRole('button',{name:label}).click();
      await expect(page.getByRole('heading',{name:title,level:1})).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), label.toString()).toBe(true);
    }
    expect(errors).toEqual([]);
  });
}
