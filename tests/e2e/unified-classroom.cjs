// Run against a fresh loopback classroom only. Do not run against production.
const assert=require('node:assert/strict');
const {randomBytes}=require('node:crypto');
const {chromium}=require('playwright');
const origin=new URL(process.env.WELLNEXA_CLASSROOM_TEST_URL||'http://127.0.0.1:18840');
assert.equal(origin.protocol,'http:');
assert.equal(origin.hostname,'127.0.0.1');
assert(!origin.username&&!origin.password&&!origin.search&&!origin.hash&&origin.pathname==='/');
const code=process.env.WELLNEXA_DEMO_ACCESS_CODE;
assert(code,'Set the synthetic classroom code');
const alias='qa-'+randomBytes(5).toString('hex'), password='Classroom-test-7493!';

(async()=>{
 const browser=await chromium.launch(process.env.WELLNEXA_QA_CHROMIUM
   ? {executablePath:process.env.WELLNEXA_QA_CHROMIUM} : {});
 const contexts = await Promise.all([0,1,2].map(() => browser.newContext({timezoneId:'UTC'})));
 try{
  const [patient, doctor, outsider]=await Promise.all(contexts.map(ctx=>ctx.newPage()));
  for(const p of [patient,doctor,outsider]) p.setDefaultTimeout(14000);
  async function unlock(p) {
   await p.goto(new URL('/workspace',origin).href);
   await p.getByLabel('Demo access code').fill(code);
   await p.getByRole('button',{name:'Open classroom workspace'}).click();
   await p.getByRole('heading',{name:'WellNexa college demo',exact:true}).waitFor();
  }
  const post=(p,path,data)=>p.request.post(new URL('/api'+path,origin).href,{data,headers:{Origin:origin.origin,'X-WellNexa-Request':'1'}});
  const get=async(p,path)=>{const r=await p.request.get(new URL('/api'+path,origin).href); assert(r.ok(),path+' '+r.status());return r.json()};
  const nav=(p,name)=>p.getByRole('navigation',{name:'Workspace sections'}).getByRole('button',{name,exact:typeof name==='string'});
  const anonymous=await post(patient,'/auth/register',{});
  assert.equal(anonymous.status(),401);
  await Promise.all([unlock(patient),unlock(doctor),unlock(outsider)]);
  for(const data of [
    {name:'Synthetic',role:'doctor',email:'fake-doctor@example.invalid',registration:'TEST',password},
    {name:'Synthetic',role:'patient',email:'not-a-classroom-account@example.com',password},
  ]) assert.equal((await post(patient,'/auth/register',data)).status(),422);
  await patient.getByRole('button',{name:'Create demo patient',exact:true}).click();
  await patient.getByLabel('Classroom alias').fill(alias);
  await patient.getByLabel('Classroom password').fill(password);
  await patient.getByRole('button',{name:'Create patient account',exact:true}).click();
  await patient.getByRole('heading',{name:/Hello, Demo/}).waitFor();
  const account=await get(patient,'/auth/me');
  assert.equal(account.role,'patient');
  assert.equal(account.email,alias+'@example.invalid');
  assert.deepEqual((await get(patient,'/health/workspace')).rows,[]);
  await doctor.getByLabel('Demo doctor profile',{exact:true}).selectOption('ishita-desai');
  await doctor.getByRole('button',{name:'Doctor demo',exact:true}).click();
  await doctor.getByRole('heading',{name:/Welcome, Dr[.] Ishita Desai/i}).first().waitFor();
  await outsider.getByRole('button',{name:'Patient demo',exact:true}).click();
  await outsider.getByRole('heading',{name:/Hello, Ananya/}).waitFor();
  assert.notEqual(account.id,(await get(outsider,'/auth/me')).id);
  assert.equal((await get(patient,'/doctors')).length,10);
  await nav(patient,'Doctors & visits').click();
  await patient.getByRole('heading',{name:'Available doctors',exact:true}).waitFor();
  await patient.getByRole('button',{name:'Book appointment',exact:true}).first().click();
  const form=patient.getByRole('dialog',{name:'Book an appointment'});
  await form.locator('select[name=doctor]').selectOption({label:'Dr. Ishita Desai (demo, manual)'});
  await form.getByLabel('Available date',{exact:true}).selectOption({index:1});
  await form.getByLabel('Available time',{exact:true}).selectOption({index:1});
  const reason='Synthetic scheduling '+alias;
  await form.locator('[name=reason]').fill(reason);
  const booked=patient.waitForResponse(r=>new URL(r.url()).pathname==='/api/appointments'&&r.request().method()==='POST');
  await form.getByRole('button',{name:'Request appointment',exact:true}).click();
  const response=await booked; assert.equal(response.status(),201);
  const id=(await response.json()).id;
  assert((await get(patient,'/appointments')).some(x=>x.id===id&&x.status==='requested'));
  assert(!(await get(patient,'/health/workspace')).reminders.some(x=>x.id==='visit.'+id));
  assert(!(await get(outsider,'/appointments')).some(x=>x.id===id));
  const foreign=await outsider.request.patch(new URL('/api/appointments/'+id,origin).href,
    {headers:{Origin:origin.origin,'X-WellNexa-Request':'1'},data:{status:'cancelled'}});
  assert.equal(foreign.status(),404);
  await doctor.getByRole('button',{name:'Review requests',exact:true}).waitFor({timeout:25_000});
  await doctor.getByRole('button',{name:'Review requests',exact:true}).click();
  await doctor.locator('.data-row').filter({hasText:reason}).getByRole('button',{name:'Approve',exact:true}).click();
  await nav(patient,/^Reminders/).click();
  const reminder=patient.locator('.data-row').filter({hasText:'Appointment with Dr. Ishita Desai'}).first();
  await reminder.getByText('High priority',{exact:true}).waitFor();
  assert((await get(patient,'/health/workspace')).reminders.some(x=>x.id==='visit.'+id&&x.priority==='high'));
  await patient.getByRole('button',{name:/Account menu/}).click();
  await patient.getByRole('button',{name:'Sign out',exact:true}).click();
  await patient.getByRole('button',{name:'Sign in as demo patient',exact:true}).click();
  await patient.getByLabel('Classroom alias').fill(alias);
  await patient.getByLabel('Classroom password').fill(password);
  await patient.getByRole('button',{name:'Sign in',exact:true}).click();
  await patient.getByRole('heading',{name:/Hello, Demo/}).waitFor();
  assert.equal((await get(patient,'/auth/me')).id,account.id);
  const prior=(await get(patient,'/appointments')).find(x=>x.id===id);
  assert.equal(prior.status,'approved');
  await nav(patient,'Doctors & visits').click();
  await patient.locator('.data-row').filter({hasText:reason}).getByRole('button',{name:'Reschedule',exact:true}).click();
  const move=patient.getByRole('dialog',{name:'Reschedule appointment'});
  await move.getByLabel('Available date',{exact:true}).selectOption({index:1});
  const times=move.getByLabel('Available time',{exact:true});
  assert.equal(await times.locator('option[value="'+prior.when+'"]').count(),0,'Current slot is not a new time');
  await times.selectOption({index:1});
  const newTime=Number(await times.inputValue());
  assert.notEqual(newTime,prior.when);
  const moving=patient.waitForResponse(r=>new URL(r.url()).pathname==='/api/appointments/'+id+'/time'&&r.request().method()==='PATCH');
  await move.getByRole('button',{name:'Save new time',exact:true}).click();
  assert.equal((await moving).status(),200);
  assert((await get(patient,'/appointments')).some(x=>x.id===id&&x.when===newTime&&x.status==='requested'));
  assert(!(await get(patient,'/health/workspace')).reminders.some(x=>x.id==='visit.'+id));
  const decision=doctor.locator('.data-row').filter({hasText:reason}).getByRole('button',{name:'Approve',exact:true});
  await decision.waitFor({timeout:25_000});
  await decision.click();
  await nav(patient,/^Reminders/).click();
  await patient.locator('.data-row').filter({hasText:'Appointment with Dr. Ishita Desai'}).first().getByText('High priority',{exact:true}).waitFor();
  assert((await get(patient,'/health/workspace')).reminders.some(x=>x.id==='visit.'+id&&x.appointment_at===newTime));
  console.log('PASS: one classroom, owner isolation, requests and approvals, and rescheduling replaces the in-app reminder');
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
