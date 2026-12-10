import { randomUUID } from 'node:crypto';
import { expect, test } from '@playwright/test';

test('routine booking shows clinic slots and keeps emergency help separate', async ({page}) => {
  test.skip(process.env.WELLNEXA_QA_BOOKING_HOURS !== '1', 'Requires a synthetic service with virtual doctors enabled');
  await page.goto('/');
  await expect(page.getByRole('link', {name:'call 112', exact:true})).toHaveAttribute('href','tel:112');
  await page.goto('/workspace?mode=register');
  await page.getByLabel('Full name').fill('Booking Hours QA');
  await page.getByLabel('Email address').fill(`booking-${randomUUID()}@example.invalid`);
  await page.getByLabel('Password', {exact:true}).fill('Qa9!' + randomUUID());
  await page.getByRole('button', {name:'Create account', exact:true}).click();
  await expect(page.getByRole('heading', {name:'Hello, Booking.'})).toBeVisible();
  const setup = page.locator('dialog[open]');
  if (await setup.count()) await setup.getByRole('button', {name:'Close dialog'}).click();
  await page.getByRole('navigation', {name:'Workspace sections'}).getByRole('button', {name:'Doctors & visits'}).click();
  const emergency = page.getByRole('region', {name:'Emergency help'});
  await expect(emergency.getByRole('link', {name:'112', exact:true})).toHaveAttribute('href','tel:112');
  await expect(emergency.getByText(/WellNexa doesn.t provide emergency care/)).toBeVisible();
  await page.getByRole('button', {name:'See times', exact:true}).first().click();
  const modal = page.getByRole('dialog', {name:'Book an appointment'});
  await modal.getByRole('group', {name:'Quick calendar dates'}).getByRole('button').first().click();
  const time = modal.getByLabel('Available time');
  const options = await time.locator('option[value]:not([value=""])').evaluateAll(elements =>
    elements.map(element => Number((element as HTMLOptionElement).value)));
  expect(options.length).toBeGreaterThan(0);
  const clinic = new Intl.DateTimeFormat('en-GB', {timeZone:'Asia/Kolkata',weekday:'short',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
  for (const option of options) {
    const [, weekday, hour, minute] = clinic.format(option * 1000).match(/(\w{3}).*?(\d{2}):(\d{2})/) || [];
    expect(weekday).not.toBe('Sun');
    expect(Number(hour)).toBeGreaterThanOrEqual(9);
    expect(Number(hour)).toBeLessThan(17);
    expect(['00','30']).toContain(minute);
  }
  await time.selectOption(String(options[0]));
  await modal.getByRole('checkbox', {name:/I understand this is a simulation/}).check();
  await modal.getByRole('button', {name:'Book simulated visit', exact:true}).click();
  await expect(page.getByText('Simulation only', {exact:true}).first()).toBeVisible();
});
