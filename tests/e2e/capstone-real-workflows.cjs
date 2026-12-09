/* Standalone real-browser acceptance. Use only with a fresh, isolated WellNexa DEMO=1.
   Requires: Playwright Chromium, pdftotext, and the running local demo app.
   Optional: override URLs, synthetic fixtures, Playwright module, or Chromium path
   using WELLNEXA_WEB_URL, WELLNEXA_API_URL, WELLNEXA_QA_FIXTURES,
   WELLNEXA_PLAYWRIGHT, and WELLNEXA_CHROMIUM_EXECUTABLE.
   Reads API state after UI writes; no fallback fixtures for app responses. */
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {chromium} = require(process.env.WELLNEXA_PLAYWRIGHT || 'playwright');
const web = new URL(process.env.WELLNEXA_WEB_URL || 'http://127.0.0.1:3000');
const api = new URL(process.env.WELLNEXA_API_URL || 'http://127.0.0.1:8000');
for (const origin of [web, api]) assert(['127.0.0.1', '[::1]'].includes(origin.hostname), 'Refusing a non-loopback app');
const file = name => path.join(process.env.WELLNEXA_QA_FIXTURES || path.join(__dirname,'fixtures'), name);
const medications = 'QA Training Tablet';
const food = 'QA Oat Biscuits';
const privateJournal = 'QA synthetic reflection that must stay private.';
const approvedReason = 'QA separately approved booking';
const declinedReason = 'QA separately declined booking';
const recurringTitle = 'QA daily exercise reminder';
const clinicalNote = 'QA clinician reviewed the shared synthetic value.';
const utcLocal = minutes => new Date(Date.now() + minutes * 60_000).toISOString().slice(0, 16);
const button = (scope, name) => scope.getByRole('button', {name, exact: typeof name === 'string'});
const dialog = (page,name) => page.getByRole('dialog', {name});
const row = (scope, name) => scope.locator('.data-row').filter({hasText:name});
const shown = async item => item.waitFor({state:'visible'});
const hidden = async item => item.waitFor({state:'hidden'});
const save = async (modal,label) => { await button(modal,label).click(); await hidden(modal); };
const field = (scope,name) => scope.locator(`[name="${name}"]`);
const card = (scope,name) => scope.locator('.card').filter({has:scope.getByRole('heading',{name,exact:true})});
const go = async (page,name) => button(page.getByRole('navigation',{name:'Workspace sections'}),name).click();
const close = async modal => button(modal,/^close(?: dialog)?$/i).last().click();
const read = async (page, resource, expected=200) => {
  const response = await page.request.get(new URL('/api' + resource,api).href, {
    headers:{'X-WellNexa-Request':'1'}
  });
  assert.equal(response.status(),expected,`${resource} ${response.status()} ${await response.text()}`);
  return response.json();
};
const workspace = page => read(page,'/health/workspace');
const afterReload = async (page, marker) => {
  await page.reload();
  await shown(page.getByRole('heading',{name:marker,exact:typeof marker==='string'}));
};
const check = async (name, fn) => { await fn(); console.log('PASS ' + name); };
const clip = text => text.replace(/\s+/g,' ').trim();

(async () => {
  const bundlePath = process.env.WELLNEXA_CHROMIUM_BUNDLE;
  const bundle = bundlePath ? require(bundlePath).default || require(bundlePath) : null;
  const browser = await chromium.launch(bundle ? {headless:true,executablePath:await bundle.executablePath(),
    args:bundle.args.filter(a=>!a.includes('single-process'))} : {headless:true,
      ...(process.env.WELLNEXA_CHROMIUM_EXECUTABLE ? {executablePath:process.env.WELLNEXA_CHROMIUM_EXECUTABLE} : {})});
  let p,d,stage;
  const step = async (name,fn) => {stage=name;return check(name,fn);};
  const downloads = await fs.mkdtemp(path.join(os.tmpdir(),'wellnexa-qa-downloads-'));
  try {
    const [patient,doctor] = await Promise.all([browser.newContext({acceptDownloads:true,viewport:{width:1440,height:900},timezoneId:'UTC'}),
      browser.newContext({viewport:{width:1280,height:860},timezoneId:'UTC'})]);
    for (const context of [patient, doctor]) await context.route('**/*', route => {
      const url=new URL(route.request().url()); return ['http:','https:'].includes(url.protocol) && ![web.origin,api.origin].includes(url.origin) ? route.abort(): route.continue();
    });
    p=await patient.newPage(); d=await doctor.newPage();
    for(const page of [p,d]) page.setDefaultTimeout(12000);
    const pageUrl = new URL('/workspace',web).href;
    assert.equal((await read(p,'/status')).demo,true,'Refusing a non-demo backend');
    await p.goto(pageUrl);
    await button(p,'Patient demo').click();
    await shown(p.getByRole('heading',{name:/Hello, Ananya/}));
    let today, originalMacros, hbID, reportID, approved, declined, prescriptionID, medicineID, nutritionDisplay;
    const me = await read(p,'/auth/me');
    const initial = await workspace(p);
    assert(!initial.rows.some(r=>r.name===medications||r.food===food) && !initial.appointments.some(r=>r.reason===approvedReason),
      'Start with a fresh disposable demo database, not one used by an earlier run.');
    const uiConsent = async (analysis,sharing) => {
      await go(p,'Profile & settings');
      await button(p,'Data & privacy').click();
      await p.getByLabel('Allow AI analysis over saved records',{exact:true}).setChecked(analysis);
      await p.getByLabel('Allow doctor sharing',{exact:true}).setChecked(sharing);
      await button(p,'Save preferences').click();
      await shown(p.getByText('Preferences saved.',{exact:true}));
    };
    await step('Profile edits persisted across reload and calculated BMI',async()=>{
      await go(p,'Profile & settings'); await button(p,'Edit health profile').click();
      const edit=dialog(p,'Edit health profile');
      for (const [name,value] of Object.entries({birth:'1996-03-14',height:'172',weight:'68.5',timezone:'UTC',health_goals:'QA consistent synthetic activity'}))
        await field(edit,name).fill(value);
      await save(edit,'Save changes');
      await afterReload(p,'Profile & settings');
      await shown(p.getByText('QA consistent synthetic activity',{exact:true}));
      const ws=await workspace(p); today=ws.today; originalMacros=ws.nutrition;
      assert.equal(ws.profile.height,172);assert.equal(ws.profile.weight,68.5);assert.equal(ws.profile.timezone,'UTC');assert.equal(ws.indicators.bmi,23.2);
    });
    await step('Real blood OCR editable override, no draft write, persisted confirmed results and timeline',async()=>{
      await go(p,'Health records');await button(p,'Upload report').click();
      await p.getByLabel('Document file').setInputFiles(file('synthetic-lab-review.png'));
      await button(p,'Upload for review').click();
      await button(p,'Open document review').click();
      await p.getByRole('heading',{name:'Review extracted lab results'}).waitFor({timeout:45_000});
      assert(!(await workspace(p)).rows.some(r=>r.kind==='lab'&&/Creatinine$/i.test(r.name)));
      const h=p.locator('.document-candidates details').filter({hasText:'Scanned: Hemoglobin'});
      assert.equal(await h.locator('input[name$=":value"]').inputValue(),'13.2');
      await h.locator('input[name$=":value"]').fill('13.1');
      await field(p,'sharedDay').fill(today);
      await button(p,'Confirm and save selected results').click();
      await shown(p.getByText('2 results linked to your lab records.',{exact:true}));
      await button(p.getByRole('dialog'),/^close(?: dialog)?$/i).last().click();
      await afterReload(p,'Health records');
      await shown(p.getByText(/13\.1 g\/dL/).first());
      await button(p,'Timeline').click();
      await shown(p.getByText('Serum Creatinine',{exact:true}).first());
      const labs=(await workspace(p)).rows.filter(r=>r.kind==='lab'&&r.document);
      assert.deepEqual(labs.map(r=>[r.name,r.value,r.unit]).sort(),[['Hemoglobin',13.1,'g/dL'],['Serum Creatinine',0.82,'mg/dL']]);
      hbID=labs.find(r=>r.name==='Hemoglobin').id; reportID=labs[0].document;
    });
    await step('Real bone X-ray OCR saves a private edited narrative, not numeric lab values',async()=>{
      await button(p,'Upload report').click();
      await p.getByLabel('Document file').setInputFiles(file('synthetic-xray-note.png'));
      await button(p,'Upload for review').click(); await button(p,'Open document review').click();
      const findings=p.getByRole('textbox',{name:/Findings \/ Impression/});
      await findings.waitFor({timeout:45_000});
      const prefill=await findings.inputValue(); assert.match(prefill,/Alignment preserved/);
      await findings.fill(prefill+'\nQA reviewed X-ray note.');await button(p,'Confirm and save private note').click();
      await shown(p.getByText('Reviewed note saved.',{exact:true}));
      const source=(await read(p,'/health/documents')).find(r=>r.name==='synthetic-xray-note.png');
      assert.match((await read(p,'/health/documents/'+source.id)).review_note,/QA reviewed X-ray note/);
      assert(!(await workspace(p)).rows.some(r=>r.kind==='lab'&&r.document===source.id));
      await button(p.getByRole('dialog'),/^close(?: dialog)?$/i).last().click();
    });
    await step('Doctor alerts, pending status, early date rejection, approve, decline and clinician-issued prescription',async()=>{
      await go(p,'Doctors & visits'); await shown(p.getByText('Available doctors',{exact:true}));
      const doctorSearch=p.getByRole('searchbox',{name:'Find a doctor'});
      await shown(doctorSearch);
      await doctorSearch.fill('eye care');
      await shown(row(p,'Dr. Ishita Desai').first());
      await hidden(row(p,'Dr. Arjun Mehta').filter({hasText:'General medicine'}).first());
      await doctorSearch.fill('no-such-synthetic-specialty');
      await shown(p.getByText('No doctors match that search.',{exact:true}));
      await button(p,'Clear search').click();
      await shown(row(p,'Dr. Arjun Mehta').filter({hasText:'General medicine'}).first());
      const request=async(minutes,reason)=>{
        await button(p,'Book appointment').first().click();
        const visit=dialog(p,'Book an appointment');
        assert.equal(await field(visit,'doctor').locator('option').count(),11,
          'Expected ten demo clinicians plus the unselected placeholder');
        await field(visit,'doctor').selectOption({label:'Dr. Arjun Mehta (demo, manual)'});
        const id=await field(visit,'doctor').inputValue();
        const {slots}=await read(p,'/doctors/'+id+'/slots');
        const target=slots.find(t=>t*1000>=Date.now()+minutes*60000);
        assert(Number.isFinite(target));
        const selectedDate=new Date(target*1000).toISOString().slice(0,10);
        await field(visit,'bookingDate').selectOption(selectedDate);
        await field(visit,'slot').selectOption(String(target));
        await field(visit,'reason').fill(reason);
        await save(visit,'Request appointment');
        const latest=(await read(p,'/appointments')).find(r=>r.reason===reason);
        assert.equal(latest.status,'requested');
        assert(!(await workspace(p)).reminders.some(r=>r.id==='visit.'+latest.id));
        return latest;
      };
      approved=await request(0,approvedReason); declined=await request(165,declinedReason);
      await d.goto(pageUrl);await button(d,'Doctor demo').click();
      await shown(d.getByText(/\d+ appointment requests awaiting your decision/));
      await button(d,'Review requests').click();
      await button(row(d,approvedReason).first(),'Approve').click();
      await shown(button(row(d,approvedReason).first(),'Issue prescription'));
      await button(row(d,declinedReason).first(),'Decline').click();
      await shown(row(d,declinedReason).first().getByText('Declined',{exact:true}));
      const booked=await read(p,'/appointments');
      assert.equal(booked.find(r=>r.id===approved.id).status,'approved');
      assert.equal(booked.find(r=>r.id===declined.id).status,'declined');
      await button(row(d,approvedReason).first(),'Issue prescription').click();
      const prescribe=dialog(d,/Prescription for/);
      for(const [k,v] of Object.entries({name0:medications,dose0:'1 tablet',frequency0:'Daily',duration0:'2 days',instructions:'QA dummy prescription'}))
        await field(prescribe,k).fill(v);
      await save(prescribe,'Issue prescription');
      await go(d,'Prescriptions'); await shown(d.getByText(medications,{exact:true}));
      const rx=(await workspace(p)).rows.find(x=>x.kind==='prescription'&&x.medicines.some(y=>y.name===medications));
      assert(rx.clinician);prescriptionID=rx.id;
    });
    await step('Prescription → medicine schedule → taken dose → stock, adherence, dose history and refill',async()=>{
      await go(p,'Medicines'); await button(p,'Prescriptions & pharmacies').click();
      const prescribed=row(p,medications);
      await shown(prescribed.getByText(/Clinician-issued/).first());
      console.log('PASS new prescription appears on visiting Medicines without reloading');
      await button(prescribed,'View').click();
      await button(dialog(p,'Prescription details'),'Create schedule').click();
      const schedule=dialog(p,'Add medicine schedule');
      assert.equal(await field(schedule,'name').inputValue(),medications);
      assert.equal(await field(schedule,'dose').inputValue(),'1 tablet');
      await field(schedule,'first').fill('00:00');
      await field(schedule,'start').fill(today);
      const draftEnd=new Date(today+'T00:00:00Z');draftEnd.setUTCDate(draftEnd.getUTCDate()+1);
      assert.equal(await field(schedule,'end').inputValue(),draftEnd.toISOString().slice(0,10));
      await field(schedule,'quantity').fill('2'); await field(schedule,'threshold').fill('1');
      await save(schedule,'Save schedule');
      await button(p,'Today’s doses').click();
      const dose=p.locator('.dose-row').filter({hasText:medications});
      await button(dose,'Mark taken').click();
      await shown(dose.locator('.pill').getByText('Taken',{exact:true}));
      await afterReload(p,'Medicines');
      await shown(dose.locator('.pill').getByText('Taken',{exact:true}));
      const ws=await workspace(p);const med=ws.rows.find(r=>r.kind==='medicine'&&r.name===medications);
      medicineID=med.id;assert.equal(med.prescription,prescriptionID);assert.equal(med.quantity,1);
      assert(ws.adherence['7'].taken>=1);
      assert(ws.reminders.some(r=>r.category==='refill'&&r.title.includes(medications)));
      await button(p,'Medicine schedules').click();await button(row(p,medications),'History').click();
      await shown(dialog(p,/Dose history/).getByText(/taken/i)); await close(dialog(p,/Dose history/));
    });
    await step('Barcode fallback preserves editable name; real label OCR saves confirmed portion and updates Overview',async()=>{
      // Only the external Open Food Facts lookup result is simulated; OCR and writes use the real API.
      const catalogLookup = new URL('/api/health/foods/barcode', api).href;
      await p.route(catalogLookup, request => request.fulfill({json:{
        food:food+' (catalog)', barcode:'5901234123457', source_url:'https://world.openfoodfacts.org/product/5901234123457',
        basis:null, nutrients:{}, preview_token:null
      },headers:{'Access-Control-Allow-Origin':web.origin,'Access-Control-Allow-Credentials':'true','Access-Control-Allow-Methods':'POST, OPTIONS','Access-Control-Allow-Headers':'Content-Type, X-WellNexa-Request'}}));
      await go(p,'Food & nutrition'); await button(p,'Scan barcode').click();
      await p.getByLabel('Barcode digits').fill('5901234123457');
      await button(p,'Find product').click();
      await shown(p.getByRole('heading',{name:food+' (catalog)'}));
      await p.unroute(catalogLookup);
      await button(p,'Scan the printed nutrition label instead').click();
      await p.getByLabel('Upload nutrition-label photo').setInputFiles(file('synthetic-food-label.png'));
      await shown(button(p,'Confirm & log label values'));
      const foodName = p.getByLabel('Packaged food name');
      const amount = p.getByRole('spinbutton',{name:/^Amount eaten/});
      assert.equal(await foodName.inputValue(),food+' (catalog)');
      assert.equal(await amount.inputValue(),'');
      assert(!(await workspace(p)).rows.some(r=>r.kind==='food'&&r.food.startsWith(food)));
      await foodName.fill(food); await amount.fill('25');
      await button(p,'Confirm & log label values').click();
      await shown(p.getByText(food,{exact:true}));
      await button(p,'See today in Overview').click();
      await shown(p.getByRole('heading',{name:/Hello, Ananya/}));
      await go(p,'Food & nutrition'); await afterReload(p,'Nutrition');
      await shown(p.getByText(food,{exact:true}));
      const ws=await workspace(p);const logged=ws.rows.find(r=>r.kind==='food'&&r.food===food);
      assert.equal(logged.amount,25);assert.equal(logged.unit,"g");assert.equal(logged.nutrients.kcal,50);assert.equal(logged.nutrients.protein,2.5);
      assert.equal(Number((ws.nutrition.kcal - originalMacros.kcal).toFixed(1)),50);
      assert.equal(ws.nutrition.kcal,ws.nutrition_by_day[today].kcal);
      nutritionDisplay=await card(p,'Daily totals').locator('.chart-value strong').innerText();
    });
    await step('All five fitness controls, goals, trends and profile-linked weight persisted',async()=>{
      await go(p,'Fitness & lifestyle');
      const inputs=[['steps','1279'],['exercise','23'],['sleep','6.25'],['water','0.8'],['weight','69.2']];
      for (const [k,value] of inputs){
        await button(p,'Log '+k).click(); const form=dialog(p,'Log fitness or lifestyle metric');
        await field(form,'value').fill(value);
        if(k==='exercise') await field(form,'detail').fill('QA synthetic exercise');
        await save(form,'Save activity');
      }
      await button(p,'Edit goals').click();const goals=dialog(p,'Edit fitness goals');
      await field(goals,'steps').fill('6400');await save(goals,'Save changes');
      await afterReload(p,'Fitness & lifestyle');
      const ws=await workspace(p);assert.equal(ws.profile.goals.steps,6400);assert.equal(ws.profile.weight,69.2);
      for(const [metric,value] of inputs) assert(ws.rows.some(r=>r.kind==='fitness'&&r.metric===metric&&r.value===Number(value)),metric);
      const trends=await read(p,'/health/analytics/trends');assert(trends.metrics.steps.count>0);
    });
    await step('Mental wellness mood/stress and private journal persisted, reflection can stop',async()=>{
      await go(p,'Mental wellness');await button(p,'Log mood').click();
      const mood=dialog(p,'How are you feeling?');
      await field(mood,'mood').selectOption('5');await field(mood,'stress').selectOption('1');await save(mood,'Save check-in');
      await button(p,'Journal').click();await button(p,'Write entry').click();
      const journal=dialog(p,'Write a journal entry');
      await field(journal,'body').fill(privateJournal);await field(journal,'tags').fill('qa, synthetic');
      await save(journal,'Save entry');
      await afterReload(p,'Mental wellness'); await button(p,'Journal').click(); await shown(p.getByText(privateJournal,{exact:true}));
      const ws=await workspace(p);assert(ws.rows.some(r=>r.kind==='mood'&&r.day===today&&r.mood===5&&r.stress===1));
      assert((await read(p,'/health/journal')).some(r=>r.body===privateJournal&&r.tags.includes('qa')));
      await read(d,'/health/journal',403);
      await button(p,'Mood & stress').click();await button(p,'Take a short pause').click();
      await save(dialog(p,'Grounding pause'),'Stop exercise');
    });
    await step('Automatic appointment/reminder priorities and recurring create/stop persisted',async()=>{
      await go(p,/^Reminders/); await afterReload(p,'Reminders');
      const visit=row(p,'Appointment with Dr. Arjun Mehta').first();await shown(visit.getByText('High priority',{exact:true}));
      let ws=await workspace(p);assert(ws.reminders.some(r=>r.id==='visit.'+approved.id&&r.priority==='high'));
      assert(!ws.reminders.some(r=>r.id==='visit.'+declined.id));
      await button(p,'New reminder').click(); const reminder=dialog(p,'New reminder');
      await field(reminder,'title').fill(recurringTitle);await field(reminder,'category').selectOption('exercise');
      await field(reminder,'repeat').selectOption('daily');await field(reminder,'when').fill(utcLocal(39));
      await save(reminder,'Create reminder');await afterReload(p,'Reminders');await shown(p.getByText(recurringTitle,{exact:true}).first());
      ws=await workspace(p);assert(ws.reminders.some(r=>r.title===recurringTitle&&r.priority==='high'&&r.repeat==='daily'));
      await button(p,'Stop repeating').click();await save(dialog(p,'Stop this repeating reminder?'),'Stop repeating');
      await afterReload(p,'Reminders');assert(!(await workspace(p)).reminders.some(r=>r.title===recurringTitle));
    });
    await step('Explicit sharing allows only labs in Doctor portal, note syncs, revoke cuts access',async()=>{
      await uiConsent(true,true);
      await go(p,'Doctors & visits');await button(p,'Record sharing').click();
      await button(p,'Share records').click();const grant=dialog(p,'Share selected records');
      await field(grant,'doctor').selectOption({label:'Dr. Arjun Mehta (demo, manual)'});
      await grant.getByLabel('Lab results',{exact:true}).check();
      await save(grant,'Grant access');
      await go(d,'Shared patients');
      await button(d,'Open records').click();await shown(d.getByText('Hemoglobin',{exact:true}).first());
      const shared=await read(d,'/doctor/patients/'+me.id);
      assert.deepEqual(Object.keys(shared).sort(),['labs','notes']);assert(shared.labs.some(r=>r.id===hbID));
      await button(row(d,'Hemoglobin').first(),'Add note').click();
      const note=dialog(d,'Add a clinical note');await field(note,'body').fill(clinicalNote);await save(note,'Share note with patient');
      await afterReload(d,'Shared patients'); await button(d,'Open records').click();await shown(d.getByText(clinicalNote,{exact:true}));
      await go(p,'Health records');await button(p,'Clinical notes').click();
      await shown(p.getByText(clinicalNote,{exact:false}).first());
      await go(p,'Doctors & visits');await button(p,'Record sharing').click();
      await button(p,'Revoke').click();await save(dialog(p,/Revoke/),/Revoke/);
      await read(d,'/doctor/patients/'+me.id,404);
    });
    await step('Nexa opt-in connects confirmed OCR, food, fitness and wellness without exposing journal text',async()=>{
      await go(p,'Nexa assistant');await p.getByLabel('Use saved records',{exact:true}).check();
      await button(p,'Summarize my latest confirmed OCR report').click();await button(p,'Send').click();
      let transcript=p.getByRole('log',{name:'Conversation'});
      await shown(transcript.getByText(/Confirmed OCR measurements dated/));
      assert.match(await transcript.innerText(),/13\.1 g\/dL/);
      assert(!/QA reviewed X-ray note/.test(await transcript.innerText()));
      const thread=(await read(p,'/education/chat')).find(r=>r.question==='Summarize my latest confirmed OCR report.');
      assert(thread.record_based);assert.equal(thread.sources[0].record,reportID);
      const summary = 'What did I eat today, and what are my logged steps, mood and stress today?';
      await p.getByLabel('Use saved records',{exact:true}).check();
      await p.getByRole('textbox',{name:'Your question'}).fill(summary);
      await button(p,'Send').click();
      await shown(transcript.getByText(/Saved food log for/).filter({hasText:food}));
      const saved = await workspace(p);
      const steps = saved.rows.filter(r=>r.kind==='fitness'&&r.metric==='steps'&&r.day===today)
        .reduce((total,r)=>total+r.value,0);
      assert((await transcript.innerText()).includes(`Steps: ${steps} steps`));
      const checkIns = saved.rows.filter(r=>r.kind==='mood'&&r.day===today);
      const average = key => +(checkIns.reduce((total,r)=>total+r[key],0)/checkIns.length).toFixed(2);
      const answer = await transcript.innerText();
      assert(answer.includes(`Average mood: ${average('mood')}/5`));
      assert(answer.includes(`average stress: ${average('stress')}/5`));
      assert(!answer.includes(privateJournal));
      const daily = (await read(p,'/education/chat')).find(r=>r.question===summary);
      assert(daily?.record_based);
      assert.deepEqual(daily.sources.map(source=>source.title).sort(),
        ['Your saved Fitness logs','Your saved nutrition log','Your wellness check-ins'].sort());
      await afterReload(p,'Nexa AI health assistant');transcript=p.getByRole('log',{name:'Conversation'});
      await shown(transcript.getByText(/Confirmed OCR measurements dated/));
    });
    await step('JSON and PDF downloads contain selected persisted tables, omit private journal/raw OCR',async()=>{
      await go(p,'Profile & settings');await button(p,'Data & privacy').click();
      for (const kind of ['JSON','PDF']) {
        const [download]=await Promise.all([p.waitForEvent('download'),button(p,'Export '+kind).click()]);
        assert.match(download.suggestedFilename(),new RegExp('\\.'+kind.toLowerCase()+'$'));
        const target=path.join(downloads,'health.'+kind.toLowerCase());await download.saveAs(target);
        if(kind==='JSON') {
          const raw=await fs.readFile(target,'utf8'); const data=JSON.parse(raw);
          assert.equal(data.schema_version,1);assert(data.tables.lab_results.rows.some(x=>x.name==='Hemoglobin'&&x.value===13.1));
          assert(data.tables.nutrition.rows.some(x=>x.food===food&&x.kcal===50));
          assert(data.tables.prescriptions.rows.some(x=>x.name===medications));assert(data.tables.appointments.rows.some(x=>x.status==='approved'));
          for(const excluded of [privateJournal,clinicalNote,'QA reviewed X-ray note.',me.id]) assert(!raw.includes(excluded),excluded);
        } else {
          const raw=await fs.readFile(target); assert.equal(raw.subarray(0,5).toString(),'%PDF-');
          const extracted=clip(execFileSync('pdftotext',[target,'-'],{encoding:'utf8'}));
          for(const included of ['WellNexa health summary','Hemoglobin','13.1',food,medications])assert(extracted.includes(included),included);
          for(const excluded of [privateJournal,clinicalNote,'QA reviewed X-ray note.',me.id]) assert(!extracted.includes(excluded),excluded);
        }
      }
    });
    await step('Dashboard aggregates saved medication, nutrition, fitness, mood and upcoming booked visit after reload',async()=>{
      await go(p,'Overview');await afterReload(p,/Hello, Ananya/);
      const ws=await workspace(p);
      assert(ws.doses.some(x=>x.medicine===medicineID&&x.status==='taken'));
      assert.match(await card(p,'Upcoming appointment').innerText(),new RegExp(approvedReason));
      assert.equal(await card(p,'Nutrition today').locator('.chart-value strong').innerText(),nutritionDisplay);
      assert.equal(nutritionDisplay,ws.nutrition.kcal.toLocaleString('en-IN',{maximumFractionDigits:1}));
      console.log('PASS exact matching Food Log/Dashboard displayed calorie total: '+nutritionDisplay);
      const steps=ws.rows.filter(x=>x.metric==='steps'&&x.day===today).reduce((sum,x)=>sum+x.value,0);
      assert.match(await p.locator('.stat').filter({hasText:'Steps today'}).innerText(),new RegExp(steps.toLocaleString('en-US')));
      assert.match(await card(p,'Wellness check-in').innerText(),/Mood 5 \/ 5/);
    });
    console.log('PASS browser scenario: all 10 patient modules, separate Doctor portal, and private exports');
  } catch (err) {
    console.error('FAILED STAGE:',stage,err);
    for(const [label,page] of [['Patient',p],['Doctor',d]]) if(page) {
      console.error(label+' screen:',clip(await page.locator('body').innerText()).slice(-3500));
    }
    process.exitCode=1;
  } finally {
    await browser.close();
    await fs.rm(downloads,{recursive:true,force:true});
  }
})().catch(err=>{console.error(err);process.exitCode=1;});
