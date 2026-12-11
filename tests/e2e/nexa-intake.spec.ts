import {expect, test} from '@playwright/test';

test('ordinary Nexa chat never opens the optional 18+ dialog and can link to intake', async ({page,baseURL}) => {
  const origin = new URL(baseURL!).origin;
  const cors = {'access-control-allow-origin':origin, 'access-control-allow-credentials':'true'};
  let savedChoice: string | null = null;
  await page.route('**/api/education/gemini-choice', route => {
    if (route.request().method() !== 'PUT') return route.continue();
    savedChoice = route.request().postDataJSON().choice;
    return route.fulfill({status:200, headers:cors, json:{choice:savedChoice}});
  });
  await page.route('**/api/education/ml-status', route => route.request().method() === 'OPTIONS'
    ? route.continue() : route.fulfill({status:200,headers:cors,json:{
      gemini_consent_version:'public-wellness-v1', gemini_choice:savedChoice, chat_threads:true,
    }}));
  await page.goto('/workspace');
  await page.getByRole('button',{name:'Patient demo',exact:true}).click();
  await page.getByRole('navigation',{name:'Workspace sections'}).getByRole('button',{name:'Nexa assistant',exact:true}).click();
  const question = page.getByRole('textbox',{name:'Your question'});
  for (const text of ['How can I sleep better?', 'Where can I upload a report?', 'What does OCR confidence mean?', 'What does 250 g of rice cost at ₹80 per kg?', 'How does WellNexa work?']) {
    await question.fill(text);
    const result = page.waitForResponse(r => new URL(r.url()).pathname === '/api/education/chat' && r.request().method() === 'POST');
    await page.getByRole('button',{name:'Send',exact:true}).click();
    const response = await result;
    expect(response.ok()).toBe(true);
    expect(response.request().postDataJSON()).not.toHaveProperty('gemini_consent');
    await expect(page.getByRole('dialog',{name:'Use optional Gemini?'})).toBeHidden();
  }
  const settings = page.getByRole('complementary',{name:'Nexa provider settings'});
  await expect(settings.getByRole('button',{name:'I’m 18+ and opt in'})).toBeHidden();
  await settings.getByText('Optional Gemini · Off',{exact:true}).click();
  await settings.getByRole('button',{name:'I’m 18+ and opt in'}).click();
  await expect(settings.getByText('Optional Gemini · On',{exact:true})).toBeVisible();
  await page.reload();
  await expect(settings.getByText('Optional Gemini · On',{exact:true})).toBeVisible();
  await expect(settings.getByRole('button',{name:'I’m 18+ and opt in'})).toBeHidden();
  await expect(page.getByRole('dialog',{name:'Use optional Gemini?'})).toHaveCount(0);
  await expect(page.getByText(/OCR confidence estimates how clearly/)).toBeVisible();
  await expect(page.getByText(/₹20.00.*not a live store price/)).toBeVisible();
  await expect(page.getByText(/Mood & stress for a check-in/)).toBeVisible();
  await page.getByRole('link',{name:'Open Health records',exact:true}).first().click();
  await expect(page.getByRole('heading',{name:'Health intake',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Scan a food label',exact:true}).click();
  await expect(page.getByRole('dialog',{name:'Scan a nutrition label',exact:true})).toBeVisible();
});
