import { expect, test } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import {execFileSync} from 'node:child_process';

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


test('Nexa finds a reviewed note without including its text and opens the owner-only report', async ({page}) => {
  await page.goto('/workspace?mode=register');
  await page.getByLabel('Full name').fill('Narrative Context QA');
  await page.getByLabel('Email address').fill(`nexa-note-${randomUUID()}@example.invalid`);
  await page.getByLabel('Password', {exact:true}).fill('Qa9!' + randomUUID());
  await page.getByRole('button', {name:'Create account',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Hello, Narrative.'})).toBeVisible();
  const apiOrigin = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';
  const pref = await page.request.put(apiOrigin+'/api/health/consent', {
    headers:{'X-WellNexa-Request':'1', origin: new URL(page.url()).origin},
    data:{allow_ai_analysis:true, allow_doctor_sharing:false},
  });
  expect(pref.ok()).toBe(true);
  const setup = page.locator('dialog[open]');
  if (await setup.count()) await setup.getByRole('button',{name:'Close dialog'}).click();
  const nav = page.getByRole('navigation',{name:'Workspace sections'});
  await nav.getByRole('button',{name:'Health records',exact:true}).click();
  await page.getByRole('button',{name:'Upload report',exact:true}).click();
  const pdf = execFileSync('python',['-c',
    'import fitz,sys; d=fitz.open(); p=d.new_page(); p.insert_text((60,60), "X-RAY CHEST\\nFindings: Sample observation."); sys.stdout.buffer.write(d.tobytes())']);
  const upload = page.getByRole('dialog',{name:'Upload a medical report'});
  await upload.getByLabel('Document file').setInputFiles({name:'synthetic-xray.pdf',mimeType:'application/pdf',buffer:pdf});
  await upload.getByRole('button',{name:'Upload for review'}).click();
  let review = page.getByRole('dialog',{name:'Review synthetic-xray.pdf'});
  const note = 'Synthetic private teacher demo note.';
  await review.getByLabel('Findings / Impression (editable)').fill(note);
  await review.getByRole('button',{name:'Confirm and save private note'}).click();
  await expect(review.getByText('Reviewed note saved.')).toBeVisible();
  await review.getByRole('button',{name:'Close dialog'}).click();
  await nav.getByRole('button',{name:'Nexa assistant',exact:true}).click();
  await page.getByRole('checkbox',{name:'Use saved records'}).check();
  await page.getByRole('textbox',{name:'Your question'}).fill('Summarize my latest uploaded report');
  await page.getByRole('button',{name:'Send',exact:true}).click();
  const transcript = page.getByRole('log',{name:'Conversation'});
  const open = transcript.getByRole('button',{name:/Open your reviewed X-ray/i});
  await expect(open).toBeVisible();
  await expect(transcript.getByText(note,{exact:false})).toHaveCount(0);
  await open.click();
  review = page.getByRole('dialog',{name:'Review synthetic-xray.pdf'});
  await expect(review.getByLabel('Findings / Impression (editable)')).toHaveValue(note);
});
