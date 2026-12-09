import {expect, test} from '@playwright/test';

test('Nexa links reviewed evidence and keeps follow-ups in the same chat', async ({page}) => {
  await page.goto('/workspace');
  await page.getByRole('button', {name:'Patient demo', exact:true}).click();
  await page.getByRole('navigation', {name:'Workspace sections'}).getByRole('button', {name:'Nexa assistant', exact:true}).click();
  await page.getByRole('button', {name:'New chat', exact:true}).click();
  const conversation = page.getByRole('log', {name:'Conversation'});
  const question = page.getByRole('textbox', {name:'Your question'});
  const send = async (text: string) => {
    await question.fill(text);
    await page.getByRole('button', {name:'Send', exact:true}).click();
    await expect(question).toHaveValue('');
  };
  await send('How can I sleep better?');
  await expect(conversation.getByRole('link', {name:/About sleep/})).toHaveCount(1);
  await send('Tell me more');
  await expect(conversation.getByRole('link', {name:/About sleep/})).toHaveCount(2);
  await page.getByRole('button', {name:'New chat', exact:true}).click();
  await send('Tell me more');
  await expect(conversation.getByText(/don.t have a reviewed source/)).toBeVisible();
  await expect(conversation.getByRole('link', {name:/About sleep/})).toHaveCount(0);
});
