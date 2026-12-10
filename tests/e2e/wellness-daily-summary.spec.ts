import {randomUUID} from 'node:crypto';
import {expect, test, type Page} from '@playwright/test';

async function register(page: Page) {
  await page.goto('/workspace?mode=register');
  await page.getByLabel('Full name').fill('Synthetic Wellness');
  await page.getByLabel('Email address').fill(randomUUID() + '@example.invalid');
  await page.getByLabel('Password',{exact:true}).fill('Qa9!' + randomUUID());
  await page.getByRole('button',{name:'Create account',exact:true}).click();
  await expect(page.getByRole('heading',{name:/Hello, Synthetic/})).toBeVisible();
  if (await page.getByRole('dialog').count()) await page.getByRole('button',{name:'Close dialog',exact:true}).click();
}

test('private check-in reflects saved values; guided options do not make up activity', async ({page}) => {
  await page.setViewportSize({width:390,height:844});
  await register(page);
  await page.goto('/workspace#wellness');
  await expect(page.getByRole('heading',{name:'Mental wellness',exact:true})).toBeVisible();
  await expect(page.getByText('No check-ins in the last 7 days.',{exact:false})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Mood over 30 days'})).toHaveCount(0);
  await page.getByRole('button',{name:'Find one small next step'}).click();
  const practice = page.getByRole('dialog',{name:'One small next step'});
  await expect(practice.getByRole('listitem')).toHaveCount(3);
  await expect(practice.getByText('Nothing in this exercise is saved.')).toBeVisible();
  await practice.getByRole('button',{name:'Done',exact:true}).click();
  await expect(page.getByText('No check-ins in the last 7 days.',{exact:false})).toBeVisible();

  await page.getByRole('button',{name:'Check in now',exact:true}).click();
  const checkin = page.getByRole('dialog',{name:'How are you feeling?'});
  await expect(checkin.getByLabel('Mood',{exact:true})).toHaveValue('');
  await checkin.getByLabel('Mood',{exact:true}).selectOption('4');
  await checkin.getByLabel('Stress',{exact:true}).selectOption('2');
  await checkin.getByRole('button',{name:'Save check-in'}).click();
  await expect(page.getByText('1 of 7',{exact:true})).toBeVisible();
  await page.reload();
  await expect(page.getByText('4 / 5',{exact:true})).toBeVisible();
  await expect(page.getByText('2 / 5',{exact:true})).toBeVisible();
  await expect(page.getByRole('img',{name:/^Mood check-ins during the past 30 days.*: 4$/})).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test('fitness summary uses logged values and defers optional APIs until their panel opens', async ({page}) => {
  await register(page);
  const reads: string[] = [];
  page.on('request',request => {
    const path=new URL(request.url()).pathname;
    if (request.method() === 'GET' && ['/api/health/analytics/trends', '/api/health/sync/status'].includes(path)) reads.push(path);
  });
  await page.getByRole('navigation',{name:'Workspace sections'}).getByRole('button',{name:'Fitness & lifestyle',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Your last 7 days'})).toBeVisible();
  await expect(page.getByText('Nothing recorded for this metric',{exact:false})).toBeVisible();
  expect(reads).toEqual([]);

  await page.getByRole('button',{name:'Log steps',exact:true}).click();
  const activity = page.getByRole('dialog',{name:'Log fitness or lifestyle metric'});
  await activity.getByLabel('Amount (steps)',{exact:true}).fill('800');
  await activity.getByRole('button',{name:'Save activity'}).click();
  const summary=page.locator('section.card',{has:page.getByRole('heading',{name:'Your last 7 days'})});
  await expect(summary.getByText('800 steps',{exact:true})).toBeVisible();
  await expect(summary.getByText('Daily average · 1 of 7 days logged',{exact:true})).toBeVisible();
  await expect(page.getByRole('img',{name:/^Daily steps.*: 800$/})).toBeVisible();
  expect(reads).toEqual([]);

  await page.getByText('Statistical trend signals',{exact:true}).click();
  await expect(page.getByText('7-day average: 800 steps (1 logged day)',{exact:false})).toBeVisible();
  await page.getByText('Android Health Connect sync',{exact:true}).click();
  await expect(page.getByText('No active Android device.',{exact:false})).toBeVisible();
  expect(reads).toEqual(['/api/health/analytics/trends','/api/health/sync/status']);
});
