import AxeBuilder from '@axe-core/playwright';
import {expect, test, type Page} from '@playwright/test';

async function checkAccessibility(page: Page) {
  const {violations} = await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze();
  expect(violations.map(v => v.id + ' ' + v.nodes.map(node => node.target.join(' ')).join(', '))).toEqual([]);
}

test('landing, sign-in, and authenticated dashboard meet the automated rules checked', async ({page}) => {
  await page.goto('/');
  await expect(page.getByRole('heading', {level:1})).toHaveCount(1);
  await checkAccessibility(page);

  await page.goto('/workspace');
  await expect(page.getByRole('button', {name:'Patient demo',exact:true})).toBeVisible();
  await checkAccessibility(page);

  await page.getByRole('button', {name:'Patient demo',exact:true}).click();
  await expect(page.getByRole('heading', {name:/Hello, Ananya/})).toBeVisible();
  await checkAccessibility(page);
});

test('keyboard focus returns to the fitness trigger and the note is announced as a description', async ({page}) => {
  await page.goto('/workspace');
  await page.getByRole('button', {name:'Patient demo',exact:true}).click();
  await page.getByRole('navigation', {name:'Workspace sections'}).getByRole('button',{name:'Fitness & lifestyle'}).click();
  const trigger=page.getByRole('button',{name:'Log activity',exact:true});
  await trigger.focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('dialog',{name:'Log fitness or lifestyle metric'})).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(trigger).toBeFocused();

  await page.getByRole('navigation', {name:'Workspace sections'}).getByRole('button',{name:/^Reminders/}).click();
  await page.getByRole('button',{name:'New reminder',exact:true}).click();
  const date=page.getByLabel('First date and time',{exact:true});
  await expect(date).toHaveAccessibleName('First date and time');
  await expect(date).toHaveAccessibleDescription(/device time zone/);
  await checkAccessibility(page);
});
