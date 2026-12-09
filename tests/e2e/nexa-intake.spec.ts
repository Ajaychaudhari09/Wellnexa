import {expect, test} from '@playwright/test';

test('ordinary Nexa chat never opens the optional 18+ dialog and can link to intake', async ({page,baseURL}) => {
  const origin = new URL(baseURL!).origin;
  const cors = {'access-control-allow-origin':origin, 'access-control-allow-credentials':'true'};
  await page.route('**/api/education/ml-status', route => route.request().method() === 'OPTIONS'
    ? route.continue() : route.fulfill({status:200,headers:cors,json:{
      gemini_consent_version:'public-wellness-v1', gemini_choice:null, chat_threads:true,
    }}));
  await page.goto('/workspace');
  await page.getByRole('button',{name:'Patient demo',exact:true}).click();
  await page.getByRole('navigation',{name:'Workspace sections'}).getByRole('button',{name:'Nexa assistant',exact:true}).click();
  const question = page.getByRole('textbox',{name:'Your question'});
  for (const text of ['How can I sleep better?', 'Where can I upload a report?']) {
    await question.fill(text);
    const result = page.waitForResponse(r => new URL(r.url()).pathname === '/api/education/chat' && r.request().method() === 'POST');
    await page.getByRole('button',{name:'Send',exact:true}).click();
    const response = await result;
    expect(response.ok()).toBe(true);
    expect(response.request().postDataJSON()).not.toHaveProperty('gemini_consent');
    await expect(page.getByRole('dialog',{name:'Use optional Gemini?'})).toBeHidden();
  }
  await page.getByRole('button',{name:'Set up optional Gemini',exact:true}).click();
  await expect(page.getByRole('dialog',{name:'Use optional Gemini?'})).toBeVisible();
  await page.keyboard.press('Escape');
  await page.getByRole('link',{name:'Open Health records',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Health intake',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Scan a food label',exact:true}).click();
  await expect(page.getByRole('dialog',{name:'Scan a nutrition label',exact:true})).toBeVisible();
});
