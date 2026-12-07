import {expect, test} from '@playwright/test';

test('nutrition, exercise, and wellness schedule reminders in the same patient account', async ({page}) => {
  await page.goto('/workspace');
  await page.getByRole('button',{name:'Patient demo',exact:true}).click();
  await expect(page.getByRole('heading',{name:/Hello, Ananya/})).toBeVisible();
  const nav=page.getByRole('navigation',{name:'Workspace sections'});
  const start=await page.evaluate(() => {
    const dt=new Date(Date.now()+20*60_000);
    return new Date(dt.getTime()-dt.getTimezoneOffset()*60_000).toISOString().slice(0,16);
  });
  for (const [module,button,category,title] of [
    ['Food & nutrition','Set meal reminder','food','Meal reminder'],
    ['Fitness & lifestyle','Set exercise reminder','exercise','Exercise reminder'],
    ['Mental wellness','Set check-in reminder','wellness','Wellness check-in']
  ]) {
    await nav.getByRole('button',{name:module,exact:true}).click();
    await page.getByRole('button',{name:button,exact:true}).click();
    const modal=page.getByRole('dialog',{name:'New reminder',exact:true});
    await expect(modal.getByLabel('Category',{exact:true})).toHaveValue(category);
    await expect(modal.getByLabel('Title',{exact:true})).toHaveValue(title);
    await modal.getByLabel('Repeat',{exact:true}).selectOption('daily');
    await modal.getByLabel('First date and time',{exact:true}).fill(start);
    await modal.getByRole('button',{name:'Create reminder',exact:true}).click();
    await expect(modal).toBeHidden();
  }
  await page.reload();
  const schedules=page.locator('section.card').filter({has:page.getByRole('heading',{name:'Repeating schedules',exact:true})});
  for (const title of ['Meal reminder','Exercise reminder','Wellness check-in']) {
    await expect(schedules.getByText(title,{exact:true})).toBeVisible();
    const row=schedules.locator('.data-row').filter({hasText:title});
    await row.getByRole('button',{name:'Stop repeating',exact:true}).click();
    await page.getByRole('dialog',{name:'Stop this repeating reminder?'}).getByRole('button',{name:'Stop repeating',exact:true}).click();
    await expect(schedules.getByText(title,{exact:true})).toHaveCount(0);
  }
});
