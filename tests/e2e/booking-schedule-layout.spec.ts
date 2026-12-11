import {expect, test, type Locator} from '@playwright/test';

test('appointment calendar stays usable at 320px and shares date/time controls with rescheduling', async ({page}) => {
  test.skip(process.env.WELLNEXA_QA_CLASSROOM_SCHEDULE !== '1', 'Requires an isolated classroom with seeded clinician slots and visits.');
  await page.setViewportSize({width: 320, height: 740});
  await page.goto('/workspace');
  await page.getByRole('button', {name:'Patient demo', exact:true}).click();
  await page.getByRole('button', {name:'Open navigation', exact:true}).click();
  await page.getByRole('navigation', {name:'All workspace sections'}).getByRole('button',{name:'Doctors & visits'}).click();
  await page.getByRole('button', {name:'Book appointment',exact:true}).first().click();
  const booking = page.getByRole('dialog', {name:'Book an appointment'});
  await booking.getByLabel('Doctor', {exact:true}).selectOption({label:'Dr. Arjun Mehta (demo, manual)'});

  async function verifySchedule(dialog: Locator) {
    const dates = dialog.getByRole('group', {name:'Quick calendar dates'}).getByRole('button');
    const time = dialog.getByLabel('Available time', {exact:true});
    await expect(dates.first()).toBeVisible();
    await expect(time).toBeDisabled();
    await dates.first().click();
    await expect(dates.first()).toHaveAttribute('aria-pressed', 'true');
    const times = dialog.getByRole('group', {name:'Quick time slots'}).getByRole('button');
    await times.first().focus();
    await times.first().press('Space');
    await expect(times.first()).toHaveAttribute('aria-pressed', 'true');
    await expect(time).not.toHaveValue('');
    for (const controls of [dates, times]) {
      for (const bounds of await controls.evaluateAll(elements => elements.map(element => {
        const {width, height, left, right} = element.getBoundingClientRect();
        return {width, height, left, right};
      }))) {
        expect(bounds.width).toBeGreaterThanOrEqual(44);
        expect(bounds.height).toBeGreaterThanOrEqual(44);
        expect(bounds.left).toBeGreaterThanOrEqual(0);
        expect(bounds.right).toBeLessThanOrEqual(320);
      }
    }
    await expect.poll(() => dialog.evaluate(element => element.scrollWidth - element.clientWidth)).toBeLessThanOrEqual(1);
  }

  await verifySchedule(booking);
  await booking.getByRole('button', {name:'Close dialog', exact:true}).click();
  await page.getByRole('button', {name:'Reschedule', exact:true}).first().click();
  await verifySchedule(page.getByRole('dialog', {name:'Reschedule appointment'}));
});
