import { expect, test } from '@playwright/test';

test('patient input receives and clears its own message before blur', async ({page}) => {
  await page.goto('/register');
  await expect(page.getByRole('heading',{name:'Create your account',exact:true})).toBeVisible();
  const name=page.getByLabel('Full name');
  const email=page.getByLabel('Email address');
  const password=page.getByLabel('Password',{exact:true});
  await name.focus();
  await name.press('Tab');
  await expect(name).not.toHaveAttribute('aria-invalid','true');
  await expect(name).toHaveCSS('background-color','rgb(255, 255, 255)');
  await name.fill('12345');
  await expect(name).toBeFocused();
  await expect(name).toHaveCSS('border-top-color','rgb(165, 42, 67)');
  await expect(name).toHaveCSS('background-color','rgb(255, 241, 243)');
  await expect(page.getByText('Enter a name with at least one letter.',{exact:true})).toBeVisible();
  await name.fill('આશા પટેલ');
  await expect(name).toHaveCSS('border-top-color','rgb(40, 96, 76)');
  await expect(name).toHaveCSS('background-color','rgb(255, 255, 255)');
  await expect(name).not.toHaveAttribute('aria-invalid','true');
  await email.fill('asha@-example.com');
  await expect(email).toHaveAttribute('aria-invalid','true');
  await expect(page.getByText('Enter an email address such as name@example.com.',{exact:true})).toBeVisible();
  await email.fill('asha+test@example.com');
  await expect(email).not.toHaveAttribute('aria-invalid','true');
  const checklist = page.getByRole('list', {name:'Password checklist'});
  await expect(checklist).toHaveCount(0);
  await password.focus();
  await expect(checklist.locator('[data-met="true"]')).toHaveCount(0);
  await password.fill('short');
  await expect(checklist.locator('[data-met="true"]')).toHaveCount(2);
  await password.fill('Example-River-42!');
  await expect(checklist.locator('[data-met="true"]')).toHaveCount(6);
  await expect(checklist.locator('[data-met="true"]').first()).toHaveCSS('color','rgb(40, 96, 76)');
  await password.fill('short');
  await expect(password).toBeFocused();
  await expect(page.getByText('Use at least 10 characters.',{exact:true})).toBeVisible();
  await password.fill('password1234');
  await expect(page.getByText('Choose a less common password.',{exact:true})).toBeVisible();
  await password.fill('aaaaaaaaaa');
  await expect(page.getByText('Use at least 5 different characters, not repeated characters.',{exact:true})).toBeVisible();
  await password.fill('Example-Stone-River-28');
  await expect(password).not.toHaveAttribute('aria-invalid','true');
  await expect(page.getByText('Use at least 5 different characters, not repeated characters.',{exact:true})).toHaveCount(0);
  await password.press('Tab');
  await expect(checklist).toHaveCount(0);
  await expect(password).not.toHaveAttribute('data-auth-format-valid','true');
  await password.fill('');
  await expect(checklist.locator('[data-met="true"]')).toHaveCount(0);
});

test('doctor registration provides separate council and certificate-number guidance', async ({page}) => {
  await page.setViewportSize({width:320,height:750});
  await page.goto('/workspace?mode=register');
  await page.getByRole('button',{name:'Doctor',exact:true}).click();
  const council=page.getByLabel('Issuing State Medical Council');
  const reg=page.getByLabel('Professional registration number');
  await council.fill('123');
  await expect(council).toBeFocused();
  await expect(page.getByText('Enter the issuing council name as printed on your certificate.',{exact:true})).toBeVisible();
  await council.fill('Gujarat Medical Council');
  await expect(council).not.toHaveAttribute('aria-invalid','true');
  await reg.fill('ABC');
  await expect(reg).toHaveCSS('background-color','rgb(255, 241, 243)');
  await expect(reg).toHaveAttribute('aria-invalid','true');
  await expect(page.getByText(/Use the letters, digits, spaces and separators shown/)).toBeVisible();
  await reg.fill('123456');
  await expect(reg).not.toHaveAttribute('aria-invalid','true');
  await reg.fill('ABC/12345');
  await expect(reg).not.toHaveAttribute('aria-invalid','true');
  await expect(page.getByText('Medical certificate format examples',{exact:true})).toBeVisible();
  for (const sample of ['MMC/2019/048215','DMC-84219','2021/05/12345']) {
    await expect(page.getByText(sample,{exact:true})).toBeVisible();
    await reg.fill(sample);
    await expect(reg).not.toHaveAttribute('aria-invalid','true');
  }
  await expect(reg).toHaveAttribute('data-auth-format-valid','true');
  await reg.press('Tab');
  await expect(reg).not.toHaveAttribute('data-auth-format-valid','true');
  await page.getByLabel('Password',{exact:true}).fill('Example-River-42!');
  await expect(page.getByRole('list',{name:'Password checklist'}).locator('[data-met="true"]')).toHaveCount(6);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test('sign-in validates format but does not enforce signup password strength', async ({page}) => {
  await page.goto('/workspace');
  const email=page.getByLabel('Email address');
  const password=page.getByLabel('Password',{exact:true});
  await email.fill('qa@example');
  await expect(email).toHaveCSS('background-color','rgb(255, 241, 243)');
  await expect(email).toHaveAttribute('aria-invalid','true');
  await email.fill('qa@example.invalid');
  await expect(email).not.toHaveAttribute('aria-invalid','true');
  await password.fill('x');
  await expect(password).not.toHaveAttribute('aria-invalid','true');
  await expect(page.getByText('Use at least 10 characters.',{exact:true})).toHaveCount(0);
});


test('direct registration stays open for an existing session and returning keeps it signed in', async ({page}) => {
  await page.goto('/workspace');
  await page.getByRole('button',{name:'Patient demo',exact:true}).click();
  await expect(page.getByRole('button',{name:/Account menu/})).toBeVisible();
  for (const path of ['/register','/workspace?mode=register']) {
    let healthReads = 0;
    const track = (request: {url():string}) => {
      if (request.url().endsWith('/api/health/workspace')) healthReads++;
    };
    page.on('request', track);
    await page.goto(path);
    await expect(page.getByRole('heading',{name:'Create your account',exact:true})).toBeVisible();
    await expect(page.getByText(/Your current session stays signed in/)).toBeVisible();
    await expect(page.getByRole('button',{name:/Account menu/})).toHaveCount(0);
    expect(healthReads).toBe(0);
    page.off('request', track);
    await page.getByRole('link',{name:'Back to my workspace',exact:true}).click();
    await expect(page.getByRole('button',{name:/Account menu/})).toBeVisible();
  }
});
