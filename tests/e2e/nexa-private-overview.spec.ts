import { expect, test } from '@playwright/test';
import { randomUUID } from 'node:crypto';

test('Nexa explicitly opts into the overview and clears the record option after replying', async ({page}) => {
  await page.goto('/workspace?mode=register');
  await page.getByLabel('Full name').fill('Private Context QA');
  await page.getByLabel('Email address').fill(`nexa-browser-${randomUUID()}@example.invalid`);
  await page.getByLabel('Password', {exact: true}).fill('Qa9!' + randomUUID());
  await page.getByRole('button', {name:'Create account', exact:true}).click();
  await expect(page.getByRole('heading', {name: 'Hello, Private.'})).toBeVisible();
  const apiOrigin = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';
  const consent = await page.request.put(apiOrigin + '/api/health/consent', {
    headers: {'X-WellNexa-Request':'1', origin: new URL(page.url()).origin},
    data: {allow_ai_analysis:true, allow_doctor_sharing:false},
  });
  expect(consent.ok()).toBe(true);
  const setup = page.locator('dialog[open]');
  if (await setup.count()) await setup.getByRole('button', {name: 'Close dialog'}).click();
  await page.getByRole('navigation', {name:'Workspace sections'}).getByRole('button', {name:'Nexa assistant', exact:true}).click();
  const toggle = page.getByRole('checkbox', {name:'Use saved records'});
  await expect(toggle).not.toBeChecked();
  await page.getByRole('button', {name:'Summarize my saved health', exact:true}).click();
  await expect(toggle).toBeChecked();
  await expect(page.getByRole('textbox', {name:'Your question'})).toHaveValue('Summarize my saved health overview');
  await page.getByRole('button', {name:'Send', exact:true}).click();
  await expect(page.getByRole('log', {name:'Conversation'}).getByText('From your saved records')).toBeVisible();
  await expect(page.getByText(/saved documents: 0 prescription/i)).toBeVisible();
  await expect(toggle).not.toBeChecked();
});
