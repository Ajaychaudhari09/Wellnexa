'use client';
import { HealthLoading } from './health-loading';
import React, { useEffect, useRef, useState } from 'react';
import { Activity, Bell, CalendarDays, Check, ChevronRight, ClipboardList, Clock3, Droplets, FileText, Footprints, Heart, Moon, Pill as PillIcon, ScanLine, Sparkles, Stethoscope, UploadCloud, Utensils, X } from 'lucide-react';
import { Add, after, Alert, api, AppointmentRow, Card, Chart, Confirm, count, day, DialogForm, downloadBlob, Empty, Field, Form, LinkButton, Modal, number, PageHead, Pill, Progress, readOriginalDocument, Row, State, title, units, useLoad, when } from './ui';
import { prescriptionInput, PrescriptionFields } from './care';
import { CatalogNameField } from './catalog-name-field';
import { WorkspaceSearch } from './workspace-search';
import { writtenDurationEnd, writtenReminderDraft, writtenStockUnits } from './prescription-draft.mjs';

export function metricValue(items: any[], metric: string, d: string) {
  const values = items.filter(item => item.metric === metric && item.day === d);
  if (!values.length) return null;
  if (metric === 'steps') {
    const synced = values.filter(item => item.source === 'health_connect')
      .sort((a, b) => (b.synced_at ?? b.created) - (a.synced_at ?? a.created));
    if (synced.length) return synced[0].value;
  }
  return metric === 'weight' ? values[0].value : values.reduce((sum, item) => sum + item.value, 0);
}
export const series = (today: string, n: number) => Array.from({length: n}, (_, i) => after(today, i - n + 1));
export const labels = (days: string[], long = false) => days.map(d => new Date(d + 'T12:00:00').toLocaleDateString('en-GB', long ? {day:'numeric'} : {weekday:'short'}));

function DoseRow({ item, d, run }: any) {
  const path = '/health/medicines/' + item.medicine + '/dose';
  const [busy, setBusy] = useState(false);
  const sending = useRef(false);
  async function set(status: string) {
    if (sending.current || item.recordable === false) return;
    sending.current = true; setBusy(true);
    try { await run(path, 'POST', {day:d, time:item.time, status}, 'Dose updated'); }
    finally { sending.current = false; setBusy(false); }
  }
  return <div className="dose-row"><div className={'dose-icon ' + (item.status === 'taken' ? 'complete' : '')}>{item.status === 'taken' ? <Check size={18}/> : <PillIcon size={18}/>}</div>
    <div className="row-label"><strong>{item.name}</strong><small>{item.time.slice(0,5)} · {item.dose}</small></div>
    <div className="dose-actions">
      {item.recordable === false ? <Pill value="Upcoming"/> : <>
      {item.status !== 'taken' && <button className="button small secondary" disabled={busy} onClick={() => void set('taken')}>Mark taken</button>}
      <details className="dose-menu"><summary aria-label={'Dose options for ' + item.name}>•••</summary><div>
        {['taken','skipped','missed'].map(s => <button type="button" key={s} disabled={busy} onClick={e => { (e.currentTarget.closest('details') as HTMLDetailsElement).open = false; void set(s); }}>{title(s)}</button>)}
      </div></details>{item.status && <Pill value={item.status}/>}</>}
    </div>
  </div>;
}

function LabOverview({ results, go }: {results: any[]; go: (page: string) => void}) {
  const latest = results.reduce((date, row) => row.day > date ? row.day : date, '');
  if (!latest) return null;
  const rows = results.filter(row => row.day === latest);
  const withRange = rows.filter(row => Number.isFinite(row.low) && Number.isFinite(row.high) && row.low < row.high);
  const outside = withRange.filter(row => row.value < row.low || row.value > row.high);
  return <Card title="Lab results at a glance"
    note={rows.length + (rows.length === 1 ? ' confirmed result' : ' confirmed results') + ' on ' + day(latest)}
    action={<LinkButton onClick={() => go('records')}>View lab results</LinkButton>}>
    <p>{withRange.length - outside.length} within the printed range · {outside.length} outside · {rows.length - withRange.length} without a comparable printed range</p>
    {outside.slice(0, 3).map(row => <Row key={row.id} Icon={Activity} title={row.name}
      note={row.value + ' ' + row.unit + ' · printed range ' + row.low + '–' + row.high}>
      <Pill value={row.value < row.low ? 'Below range' : 'Above range'}/>
    </Row>)}
    {outside.length > 3 && <p className="muted">See lab results for the other {outside.length - 3}.</p>}
    <p className="muted">This compares your saved results with their printed ranges. It isn’t a health score or diagnosis.</p>
  </Card>;
}

export function Dashboard({ info, user, go, run }: any) {
  const name = user.name.trim().split(' ')[0];
  const active = info.appointments.filter((a: any) => a.when * 1000 > Date.now() && ['requested', 'approved', 'scheduled'].includes(a.status));
  const next = active[0];
  const due = info.reminders.filter((r: any) => r.due);
  const rows = info.rows;
  const fitness = rows.filter((r: any) => r.kind === 'fitness');
  const today = info.today;
  const days = series(today, 7);
  const goals = info.profile.goals || {};
  const stepSeries = days.map(d => metricValue(fitness,'steps',d));
  const hasActivity = stepSeries.some(value => value !== null);
  const hasFood = rows.some((row: any) => row.kind === 'food' && row.day === today);
  const steps = metricValue(fitness, 'steps', today);
  const water = metricValue(fitness, 'water', today);
  const sleep = metricValue(fitness, 'sleep', today);
  const mood = rows.find((r: any) => r.kind === 'mood' && r.day === today);
  const vitals = rows.filter((r: any) => r.kind === 'vital').slice(0,3);
  const labResults = rows.filter((r: any) => r.kind === 'lab' && r.document && r.day);
  const taken = info.doses.filter((r: any) => r.status === 'taken').length;
  const macros = info.nutrition;
  const calTarget = info.indicators.calorie_target;
  const stats = [
    {label:'Medicine doses', value:taken + '/' + info.doses.length, detail:'Taken today', icon:PillIcon, destination:'medicines'},
    {label:'Steps today', value:steps === null ? '—' : count(steps), detail: goals.steps ? 'of ' + count(goals.steps) + ' step goal' : 'Daily movement', icon:Footprints, destination:'fitness'},
    {label:'Water intake', value:water === null ? '—' : count(water) + ' L', detail:goals.water ? 'of ' + goals.water + ' L goal' : 'Logged today', icon:Droplets, destination:'fitness'},
    {label:'Sleep logged', value:sleep === null ? '—' : count(sleep) + ' hr', detail:goals.sleep ? 'of ' + goals.sleep + ' hr goal' : 'Logged today', icon:Moon, destination:'fitness'}
  ].filter((_, index) => [info.doses.length > 0, steps !== null, water !== null, sleep !== null][index]);
  const hasDetails = hasActivity || next || info.doses.length > 0 || hasFood || vitals.length > 0 || labResults.length > 0 || mood;
  return <div className="dashboard">
    <PageHead title={'Hello, ' + name + '.'}>
      <span className="date-chip"><CalendarDays size={17} aria-hidden="true"/>{day(today)}</span>
      {due.length > 0 && <button type="button" className="button secondary" onClick={() => go('reminders')}><Bell size={16} aria-hidden="true"/>{due.length} due {due.length === 1 ? 'reminder' : 'reminders'}</button>}
    </PageHead>
    <section className="dashboard-shortcuts" aria-labelledby="dashboard-shortcuts-title">
      <h2 id="dashboard-shortcuts-title">Quick actions</h2>
      <WorkspaceSearch go={go}/>
      <div className="dashboard-shortcut-grid">
        {[
          ['records', 'Reports & results', 'Upload or review a report', FileText],
          ['medicines', 'Today’s medicines', 'Check or log a dose', PillIcon],
          ['nutrition', 'Food log', 'Record a meal', Utensils],
          ['care', 'Book a visit', 'Find an available doctor', CalendarDays],
        ].map(([page, label, hint, Icon]: any) => <button type="button" key={page} onClick={() => go(page)}>
          <span className="shortcut-icon"><Icon size={19} aria-hidden="true"/></span><span><strong>{label}</strong><small>{hint}</small></span><ChevronRight size={15} aria-hidden="true"/>
        </button>)}
      </div>
    </section>
    {stats.length > 0 && <>
      <div className="section-heading"><h2>Today at a glance</h2></div>
      <div className="stats">{stats.map(item => <button type="button" key={item.label} className="stat" onClick={() => go(item.destination)}>
        <span className="stat-icon"><item.icon size={19} aria-hidden="true"/></span><span className="stat-name">{item.label}</span>
        <strong>{item.value}</strong><small>{item.detail}</small>
      </button>)}</div>
    </>}
    {!hasDetails && <section className="dashboard-start" aria-label="Getting started">
      <strong>No health activity yet</strong>
      <p>Use a quick action above to add your first record. Your activity will appear here as you go.</p>
    </section>}
    {hasDetails && <div className="grid dashboard-grid">
      {labResults.length > 0 && <LabOverview results={labResults} go={go}/>}
      {hasActivity && <Card title="Activity overview" note="Your steps over the last 7 days" action={<LinkButton onClick={() => go('fitness')}>View activity</LinkButton>}>
        {steps !== null && <div className="chart-value"><strong>{count(steps)}</strong><span>steps today</span></div>}
        <Chart points={stepSeries} labels={labels(days)} legend="Total steps logged each day"/>
      </Card>}
      {next && <Card title="Upcoming appointment" action={<LinkButton onClick={() => go('care')}>View all</LinkButton>}>
        <div className="next-appointment">
          <div className="doctor-avatar"><Stethoscope size={26}/></div><div><h3>{next.doctor_name || next.external || 'Clinician'}</h3><span>{next.reason || 'Medical appointment'}</span></div>
          <div className="next-time"><Clock3 size={17}/>{when(next.when, info.profile.timezone)}</div>
          <Pill value={next.status}/>
        </div>
      </Card>}
      {info.doses.length > 0 && <Card title="Today’s medicines">
        {info.doses.slice(0,4).map((item: any) => <DoseRow key={item.medicine + item.time} item={item} d={today} run={run}/>)}
      </Card>}
      {hasFood && <Card title="Nutrition today">
        <div className="chart-value"><strong>{macros.kcal === null ? 'Unknown' : count(macros.kcal)}</strong><span>kcal {calTarget ? 'of ' + count(calTarget) : 'logged'}</span></div>
        {calTarget && macros.kcal !== null && <Progress value={macros.kcal} max={calTarget} label="Calories toward target"/>}
        <div className="macros compact">{[['protein','Protein'],['carbs','Carbs'],['fat','Fat']].map(([key,label]) => <div key={key}><strong>{macros[key] === null ? 'Unknown' : count(macros[key]) + ' g'}</strong><small>{label}</small></div>)}</div>
      </Card>}
      {vitals.length > 0 && <Card title="Latest vital readings">
        {vitals.map((item: any) => <Row key={item.id} title={title(item.metric)} note={day(item.day)}><strong>{item.value} {units[item.metric]}</strong></Row>)}
      </Card>}
      {mood && <Card title="Wellness check-in" action={<LinkButton onClick={() => go('wellness')}>Wellness</LinkButton>}>
        <Row Icon={Heart} title={'Mood ' + mood.mood + ' / 5'} note={'Stress ' + mood.stress + ' / 5 · Today'}/>
      </Card>}
    </div>}
  </div>;
}

function MedicineFields({ initial = {}, today }: any) {
  const linked = Boolean(initial.prescription);
  const draftTimes = linked ? writtenReminderDraft(initial.frequency) : [''];
  const [extraTimes, setExtraTimes] = useState<number[]>(() => draftTimes.slice(1).map((_, i) => i + 1));
  const nextTime = useRef(draftTimes.length);
  const [start, setStart] = useState(linked ? '' : today);
  const [manualEnd, setManualEnd] = useState<string | null>(null);
  const [quantity, setQuantity] = useState('');
  const stock = linked ? writtenStockUnits(initial.dose) : null;
  const suggestedEnd = writtenDurationEnd(start, initial.duration);
  const end = manualEnd ?? suggestedEnd ?? '';
  const stockRequired = quantity !== '';
  return <>
    {linked && <Alert>Draft from a saved prescription. Confirm the start date and check every reminder time before saving.
      {initial.duration && <> Written duration: {initial.duration}.</>}</Alert>}
    <div className="form-grid">
      <CatalogNameField kind="medicine" label="Medicine name" name="name" defaultValue={initial.name || ''} required maxLength={200}/>
      <Field label="Dose as prescribed" name="dose" defaultValue={initial.dose || ''} required maxLength={200}/>
      <Field label="Frequency from prescription" name="frequency" defaultValue={initial.frequency || ''} required maxLength={200}/>
      <Field label="First reminder time" name="first" type="time" step={60} defaultValue={draftTimes[0]} required/>
      <Field label="Start date" name="start" type="date" value={start} onChange={(e: React.ChangeEvent<HTMLInputElement>) => setStart(e.target.value)} required/>
      <Field label="End date" name="end" type="date" min={start || undefined} value={end}
        onChange={(e: React.ChangeEvent<HTMLInputElement>) => setManualEnd(e.target.value)} required
        hint={suggestedEnd && manualEnd === null ? 'Prefilled from the written duration; review or edit it.' : undefined}/>
      {suggestedEnd && manualEnd !== null && manualEnd !== suggestedEnd && <button className="button secondary small" type="button"
        onClick={() => setManualEnd(null)}>Use written duration</button>}
      <Field label="Quantity remaining" name="quantity" type="number" min="0" max="100000" value={quantity}
        onChange={(e: React.ChangeEvent<HTMLInputElement>) => setQuantity(e.target.value)} hint="Optional. Leave blank if you don’t track stock."/>
      <Field label="Refill alert at (units)" name="threshold" type="number" defaultValue="5" min="0" max="10000" required/>
      <Field label="Stock used per dose" name="dosage_quantity" type="number" step="any" min="0.1" max="100"
        defaultValue={stock?.quantity ?? (linked ? undefined : 1)} required={stockRequired}
        hint={linked && !stock ? 'Required only when tracking stock. Do not enter the medicine strength.' : undefined}/>
      <Field label="Stock unit" name="dosage_unit" defaultValue={stock?.unit ?? (linked ? undefined : 'unit')} required={stockRequired} maxLength={200}/>
    </div>
    {extraTimes.map((id, index) => <div key={id} className="form-grid">
      <Field label={`Reminder time ${index + 2}`} name={`reminder_${id}`} type="time" step={60} defaultValue={draftTimes[id] || ''} required/>
      <button className="button secondary small" type="button"
        aria-label={`Remove reminder time ${index + 2}`}
        onClick={() => setExtraTimes(times => times.filter(time => time !== id))}>Remove</button>
    </div>)}
    {extraTimes.length < 11 && <div>
      <button className="button secondary small" type="button" onClick={() => {
        const id = nextTime.current++;
        setExtraTimes(times => [...times, id]);
      }}>Add another reminder time</button>
    </div>}
  </>;
}

const PHARMACIES = [
  {name: 'Netmeds', url: 'https://www.netmeds.com/'},
  {name: 'Truemeds', url: 'https://www.truemeds.in/'},
  {name: 'Apollo Pharmacy', url: 'https://www.apollopharmacy.in/'},
  {name: 'Tata 1mg', url: 'https://www.1mg.com/'},
  {name: 'PharmEasy', url: 'https://pharmeasy.in/'},
];

// Refresh the list while extraction is running, even if the review dialog was closed.
function useDocumentList(enabled: boolean, version: number) {
  const [revision, setRevision] = useState(0);
  const state = useLoad(enabled ? '/health/documents' : null, version + revision, true, true);
  useEffect(() => { setRevision(0); }, [enabled, version]);
  useEffect(() => {
    if (!enabled || state.error || revision >= 6 ||
        !state.data?.some((item: any) => ['queued', 'running'].includes(item.status))) return;
    const id = setTimeout(() => { if (!document.hidden) setRevision(n => n + 1); }, 10000);
    const wake = () => { if (!document.hidden) { clearTimeout(id); setRevision(n => n + 1); } };
    document.addEventListener('visibilitychange', wake);
    return () => { clearTimeout(id); document.removeEventListener('visibilitychange', wake); };
  }, [enabled, revision, state.data, state.error]);
  return { ...state, reload: () => setRevision(n => n >= 6 ? 0 : n + 1) };
}

export function Medicines({ info, change, run, version, withDocumentAccess, initial }: any) {
  const [tab, setTab] = useState(initial === 'prescriptions' ? 'prescriptions' : 'today');
  const [modal, setModal] = useState('');
  const [target, setTarget] = useState<any>(null);
  const docs = useDocumentList(tab === 'prescriptions', version);
  const medicines = info.rows.filter((r: any) => r.kind === 'medicine');
  const prescriptions = info.rows.filter((r: any) => r.kind === 'prescription');
  const close = () => setModal('');
  const historyState = useLoad(modal === 'history' && target ? '/health/medicines/' + target.id + '/history' : null, version);
  const isToday = (m: any) => m.status !== 'stopped' && m.start <= info.today && m.end >= info.today;
  const openSchedule = (prescription: string, medicine: any) => {
    setTarget({...medicine, prescription}); setModal('medicine');
  };
  const log = (values: any) => {
    const times = [values.first, ...Object.entries(values)
      .filter(([key]) => key.startsWith('reminder_')).map(([, value]) => value)];
    if (times.some(time => typeof time !== 'string' || !/^(?:[01][0-9]|2[0-3]):[0-5][0-9]$/.test(time))) {
      throw new Error('Choose an hour and minute for each reminder, for example 22:00.');
    }
    if (new Set(times).size !== times.length) throw new Error('Each reminder needs a different time.');
    if (values.end < values.start) throw new Error('End date must be on or after the start date.');
    return api('/health/medicines', 'POST', {
      name:values.name, dose:values.dose, frequency:values.frequency, start:values.start, end:values.end,
      times, quantity:number(values.quantity), threshold:Number(values.threshold),
      dosage_quantity:number(values.dosage_quantity), dosage_unit:values.dosage_unit.trim() || null,
      prescription:target?.prescription || null
    });
  };
  return <>
    <PageHead title="Medicines" description="Track doses, refills and the prescriptions you receive.">
      {tab === 'prescriptions' ? <><button className="button secondary" onClick={() => withDocumentAccess(() => setModal('upload'))}><UploadCloud size={17}/>Upload prescription</button><Add onClick={() => setModal('rx')}>Add prescription</Add></> :
        <Add onClick={() => { setTarget(null); setModal('medicine'); }}>Add medicine</Add>}
    </PageHead>
    <div className="tabs">{[['today','Today’s doses'],['list','Medicine schedules'],['prescriptions','Prescriptions & pharmacies']].map(([key,text]) => <button key={key} className={tab === key ? 'selected' : ''} aria-pressed={tab === key} onClick={() => setTab(key)}>{text}</button>)}</div>
    {info.profile.allergies?.length > 0 && <Alert>Recorded allergies: {info.profile.allergies.join(', ')}. WellNexa checks exact name matches.</Alert>}
    {tab === 'today' && <div className="grid columns">
      <Card title={day(info.today)}>{info.doses.length ? info.doses.map((d: any) => <DoseRow key={d.medicine + d.time} item={d} d={info.today} run={run}/>) :
        <Empty Icon={PillIcon} action={<button className="button secondary" onClick={() => { setTarget(null);setModal('medicine');}}>Add a medicine</button>}>No doses are scheduled for today.</Empty>}</Card>
      <Card title="Adherence" note="Based on scheduled doses and the statuses you logged.">
        {[7,30].map(days => { const a = info.adherence[days]; return <div key={days} className="goal-item"><div><span>Last {days} days</span><strong>{a.percent === null ? '—' : a.percent + '%'}</strong></div><Progress value={a.taken} max={a.scheduled} label={'Adherence for ' + days + ' days'}/><small>{a.taken} of {a.scheduled} scheduled doses logged as taken</small></div>; })}
        <button className="button secondary" onClick={() => setModal('dose')} disabled={!medicines.length}>Log a past dose</button>
      </Card>

    </div>}
    {tab === 'list' && <><Card title="Active schedules">
      {medicines.filter(isToday).length ? medicines.filter(isToday).map((item: any) => <MedicineRow key={item.id} item={item} setTarget={setTarget} setModal={setModal} change={change}/>) :
        <Empty Icon={PillIcon}>No active schedules.</Empty>}</Card>
      <Card title="Upcoming and finished schedules">
        {medicines.filter((m: any) => !isToday(m)).length ? medicines.filter((m: any) => !isToday(m)).map((item: any) => <MedicineRow key={item.id} item={item} setTarget={setTarget} setModal={setModal} change={change}/>) : <Empty>No other schedules.</Empty>}
      </Card></>}
    {tab === 'prescriptions' && <div className="grid columns">
      <Card title="Your prescriptions" note="Clinician-issued prescriptions appear here when they are issued.">
        {prescriptions.length ? prescriptions.map((item: any) => <Row key={item.id} Icon={ClipboardList} title={item.medicines.map((d: any) => d.name).join(', ')}
          note={(item.clinician ? 'Clinician-issued · ' + item.author : item.document ? 'From an upload · patient-confirmed' : 'Patient-entered') + ' · ' + when(item.created, info.profile.timezone)}>{item.clinician && <Pill value="Clinician-issued"/>}
          <button className="button small secondary" onClick={() => {setTarget(item);setModal('view');}}>View</button>
          {!item.clinician && <button className="button small secondary" onClick={() => {setTarget(item);setModal('remove');}}>Delete</button>}
        </Row>) : <Empty Icon={ClipboardList}>You have no saved prescriptions.</Empty>}
      </Card>
      <Card action={<LinkButton onClick={docs.reload}>Refresh scans</LinkButton>} title="Uploaded prescriptions"><State state={docs}>{(items: any[]) => <DocumentsList items={items.filter(item => item.type === 'prescription')} onOpen={(item: any) => { setTarget(item); setModal('document'); }} onDelete={(item: any) => {setTarget(item);setModal('remove');}}/>}</State></Card>
      <Card title="External pharmacies" note="Search on the pharmacy’s site. WellNexa does not send medicine details, upload prescriptions, or manage orders.">
        <div className="action-row top-gap">
          {PHARMACIES.map(ph => <a key={ph.name} className="button secondary small" href={ph.url} target="_blank" rel="noopener noreferrer">{ph.name}</a>)}
        </div>
      </Card>
    </div>}
    {modal === 'medicine' && <DialogForm title="Add medicine schedule" close={close} label="Save schedule" onSave={log} onDone={() => {setTab('list'); change();}}>
      <MedicineFields initial={target || {}} today={info.today}/></DialogForm>}
    {modal === 'stock' && <DialogForm title={'Refill stock for ' + target.name} close={close} label="Update stock" onDone={change}
      onSave={(values: any) => api('/health/medicines/' + target.id + '/stock','PATCH',{
        quantity:Number(values.quantity), dosage_quantity:Number(values.dosage_quantity), dosage_unit:values.dosage_unit,
      })}>
      <Field label="New quantity remaining" name="quantity" type="number" defaultValue={target.quantity ?? ''} min="0" max="100000" required/>
      <Field label="Stock used per dose" name="dosage_quantity" type="number" defaultValue={target.dosage_quantity ?? ''} min="0.1" max="100" step="any" required/>
      <Field label="Stock unit" name="dosage_unit" defaultValue={target.dosage_unit ?? ''} maxLength={200} required/>
    </DialogForm>}
    {modal === 'dose' && <DoseDialog medicines={medicines} today={info.today} close={close} change={change}/>}
    {modal === 'remove' && <Confirm title="Delete this record?" close={close} label="Delete record" onDone={change}
      onSave={() => api('/health/record/' + target.id,'DELETE')}>This permanently removes the record and any associated extraction or dose history.</Confirm>}
    {modal === 'rx' && <DialogForm title="Add a prescription" close={close} label="Save prescription" onDone={change}
      onSave={(values: any) => api('/health/prescriptions','POST',prescriptionInput(values))}><PrescriptionFields/></DialogForm>}
    {modal === 'upload' && <UploadDialog category="prescription" close={close} onUploaded={(document: any) => { setTarget(document); setModal('document'); change(); }}/>}
    {modal === 'document' && <DocumentReview doc={target} today={info.today} close={close} change={change} onSchedule={openSchedule}/>}
    {modal === 'history' && target && <Modal title={'Dose history · ' + target.name} close={close}>
      <State state={historyState}>{(events: any[]) => events.length ? events.map((ev: any) =>
        <Row key={ev.id} Icon={Clock3} title={day(ev.day) + ' · ' + ev.time.slice(0,5)} note={(ev.previous ? ev.previous + ' → ' : '') + ev.status + ' · ' + when(ev.changed, info.profile.timezone)}/>)
        : <Empty Icon={Clock3}>No dose events logged yet.</Empty>}</State>
    </Modal>}
    {modal === 'view' && <Modal title="Prescription details" close={close}>
      <p className="muted">By {target.author} · {when(target.created, info.profile.timezone)}</p>
      {target.medicines.map((d: any, i: number) => <Row key={i} Icon={PillIcon} title={d.name} note={[d.dose,d.frequency,d.duration].filter(Boolean).join(' · ')}>
        <button className="button small secondary" onClick={() => openSchedule(target.id, d)}>Create schedule</button>
      </Row>)}{target.instructions && <p>{target.instructions}</p>}
    </Modal>}
  </>;
}

function DoseDialog({ medicines, today, close, change }: any) {
  const [selected, setSelected] = useState(medicines[0]?.id);
  const med = medicines.find((m: any) => m.id === selected);
  return <DialogForm title="Log a scheduled dose" close={close} label="Log dose" onDone={change}
    onSave={(v: any) => api('/health/medicines/' + selected + '/dose','POST',{day:v.day,time:v.time,status:v.status})}>
    <Field label="Medicine" name="medicine" value={selected} onChange={(e: any) => setSelected(e.target.value)} options={medicines.map((m: any) => [m.id,m.name])}/>
    <Field label="Dose date" type="date" name="day" min={med.start} max={med.end < today ? med.end : today} defaultValue={med.end < today ? med.end : today} required key={selected}/>
    <Field label="Scheduled time" name="time" options={med.times.map((t: string) => [t,t.slice(0,5)])} key={selected + 'time'}/>
    <Field label="Status" name="status" options={['taken','skipped','missed']}/>
  </DialogForm>;
}

function MedicineRow({ item, setTarget, setModal, change }: any) {
  const alert = item.status !== 'stopped' && item.quantity !== null && item.quantity <= item.threshold;
  return <Row Icon={PillIcon} title={item.name} note={[item.dose,item.frequency, item.times.map((t: string) => t.slice(0,5)).join(', '),
    day(item.start) + ' — ' + day(item.end), item.quantity !== null ? item.quantity + ' ' + (item.dosage_unit || 'units') + ' left' : ''].filter(Boolean).join(' · ')}>
    {item.status === 'stopped' && <Pill value="Stopped"/>}
    {item.allergy && <Pill value="Allergy match"/>}
    {alert && <Pill value="refill"/>}
    <button className="button secondary small" onClick={() => {setTarget(item);setModal('history');}}>History</button>
    <button className="button secondary small" onClick={() => {setTarget(item);setModal('stock');}}>Update stock</button>
    <button className="button secondary small" onClick={async () => {
      await api('/health/medicines/' + item.id, 'PATCH', {status: item.status === 'stopped' ? 'active' : 'stopped'});
      change();
    }}>{item.status === 'stopped' ? 'Resume' : 'Stop'}</button>
    <button className="button secondary small" onClick={() => {setTarget(item);setModal('remove');}}>Delete</button>
  </Row>;
}

export function LabFields({ candidate = {}, today, requireDate = false, prefix = '', sharedDate = false }: any) {
  return <div className="form-grid">
    <CatalogNameField kind="lab" label="Test name" name={prefix + 'name'} defaultValue={candidate.name || ''} required maxLength={200}/>
    <Field label="Result value" name={prefix + 'value'} type="number" step="any" defaultValue={candidate.value ?? ''} required/>
    <Field label="Unit" name={prefix + 'unit'} defaultValue={candidate.unit || ''} placeholder="g/dL" required maxLength={200}/>
    <Field label="Result date" name={prefix + 'day'} type="date" defaultValue={candidate.day || (requireDate ? undefined : today)} max={today} required={!sharedDate} hint={sharedDate ? 'Leave blank to use the shared date.' : undefined}/>
    <Field label="Printed range, lower" name={prefix + 'low'} type="number" step="any" defaultValue={candidate.low ?? ''}/>
    <Field label="Printed range, upper" name={prefix + 'high'} type="number" step="any" defaultValue={candidate.high ?? ''}/>
  </div>;
}

function labInput(v: any, document?: string) {
  return {...v, value:Number(v.value), low:number(v.low), high:number(v.high), ...(document ? {document} : {})};
}

// Keep scanned values editable. Saving links the selected rows to this source document in one request.
function SavedLabReportSummary({ candidates }: {candidates: any[]}) {
  const results = candidates.filter(row => row.status === 'confirmed' && row.confirmed)
    .map(row => ({ id: row.candidate_id, ...row.confirmed }));
  if (!results.length) return null;
  const status = (row: any) => !Number.isFinite(row.low) || !Number.isFinite(row.high) || row.low >= row.high
    ? 'Range not recorded' : row.value < row.low ? 'Below printed range' : row.value > row.high ? 'Above printed range' : 'Within printed range';
  const rank = (row: any) => ['Above printed range', 'Below printed range', 'Within printed range', 'Range not recorded'].indexOf(status(row));
  return <section className="document-candidates" aria-label="Confirmed report summary">
    <h3>Report summary</h3>
    <p className="muted">This compares the values you confirmed with ranges printed on this report. It isn’t a diagnosis.</p>
    <div className="action-row">
      {['Within printed range','Above printed range','Below printed range','Range not recorded'].map(label =>
        <Pill key={label} value={results.filter(row => status(row) === label).length + ' ' + label.toLowerCase()}/>)}
    </div>
    <details className="extracted"><summary>See confirmed values and units</summary>
      {[...results].sort((a,b) => rank(a) - rank(b)).map(row =>
        <Row key={row.id} title={row.name} note={row.value + ' ' + row.unit + ' · ' + day(row.day)}>
          <span>{status(row)}{Number.isFinite(row.low) && Number.isFinite(row.high) ? ' (' + row.low + '–' + row.high + ')' : ''}</span>
        </Row>)}
    </details>
  </section>;
}

function LabBatchReview({ item, today, onSaved }: any) {
  const [excluded, setExcluded] = useState<Set<string>>(() => new Set());
  const [savedIds, setSavedIds] = useState<Set<string>>(() => new Set());
  const [savedCount, setSavedCount] = useState(0);
  const attempt = useRef<{ content: string; key: string } | null>(null);
  const candidates = (item.candidates || []).filter((row: any) => row.kind === 'lab' || !row.kind);
  const pending = candidates.filter((row: any) => row.status !== 'confirmed' && !savedIds.has(row.candidate_id));
  const confirmed = candidates.length - pending.length;
  if (!candidates.length) return null;

  return <section className="document-candidates" aria-label="Extracted lab results">
    <h3>Review extracted lab results</h3>
    <p className="muted">Compare the selected test names, values, units, and dates with your original. Saving adds them to Lab results and your health timeline.</p>
    {savedCount > 0 && <p role="status">{savedCount} {savedCount === 1 ? 'result linked' : 'results linked'} to your lab records.</p>}
    {confirmed > 0 && <p className="muted">{confirmed} {confirmed === 1 ? 'result already saved' : 'results already saved'}. They won’t be saved again.</p>}
    {pending.length > 0 && <Form label="Confirm and save selected results" onSave={async (v: any) => {
      const selection = pending.filter((row: any) => !excluded.has(row.candidate_id));
      if (!selection.length) throw new Error('Select at least one result to save.');
      const items = selection.map((row: any) => {
        const id = row.candidate_id;
        const fields = Object.fromEntries(['name','value','unit','day','low','high'].map(key => [key, v[id + ':' + key]]));
        fields.day = fields.day || v.sharedDay;
        if (!fields.day) throw new Error('Enter the collection date for ' + row.name + ' or use the shared date.');
        if (!fields.name?.trim() || !fields.unit?.trim() || !fields.value?.trim()) throw new Error('Check the name, value and unit for ' + row.name + '.');
        return {candidate_id: id, lab: labInput(fields)};
      });
      const content = JSON.stringify(items);
      if (attempt.current?.content !== content) attempt.current = {content, key: crypto.randomUUID()};
      const response = await api('/health/documents/' + item.id + '/confirm', 'POST', {idempotency_key: attempt.current.key, items});
      const ids: string[] = response.items.filter((saved: any) => saved.linked_record_id).map((saved: any) => saved.candidate_id);
      setSavedIds(prior => new Set([...prior, ...ids]));
      setSavedCount(ids.length);
      onSaved();
    }}>
      <Field label="Collection date for rows with no date" name="sharedDay" type="date" max={today}
        hint="Optional if every selected result already has its own date."/>
      {pending.map((row: any) => {
        const id = row.candidate_id;
        const include = !excluded.has(id);
        return <details key={id} open>
          <summary>Scanned: {row.name} · {row.value} {row.unit}{row.day ? '' : ' · check date'}{!include ? ' · not selected' : ''}</summary>
          <label><input type="checkbox" checked={include} onChange={e => {
            const checked = e.currentTarget.checked;
            setExcluded(prior => { const next = new Set(prior); if (checked) next.delete(id); else next.add(id); return next; });
          }}/> Include {row.name}</label>
          {row.possible_ocr_character_correction && <p className="muted">OCR may have confused the letter O with zero. Verify this value against the original.</p>}
          {row.source_page > 0 && <p className="muted">Page {row.source_page}{row.source_text ? <>: <q>{row.source_text}</q></> : ''}</p>}
          <fieldset disabled={!include}>
            <LabFields candidate={row} today={today} requireDate sharedDate prefix={id + ':'}/>
          </fieldset>
        </details>;
      })}
    </Form>}
  </section>;
}

function UploadDialog({ category, close, onUploaded }: any) {
  const [filename, setFilename] = useState('');
  const [drop, setDrop] = useState<File | null>(null);
  const [uploaded, setUploaded] = useState<any>(null);
  async function upload(_: any, form: FormData) {
    if (drop) form.set('file', drop);
    form.set('category', category);
    const file = form.get('file');
    if (!(file instanceof File) || !file.size) throw new Error('Choose a file to upload.');
    if (file.size > 10 * 1024 * 1024) throw new Error('Choose a file of 10 MB or less.');
    if (!/\.(?:pdf|jpe?g|png|webp)$/i.test(file.name) &&
        !['application/pdf','image/jpeg','image/png','image/webp'].includes(file.type)) {
      throw new Error('Choose a PDF, JPG, PNG or WEBP file.');
    }
    try {
      const result = await api('/health/documents', 'POST', form);
      onUploaded({id: result.id, name: file.name, type: category});
    } catch (error) {
      const existing = (error as {existingDocumentId?: string}).existingDocumentId;
      if (!existing) throw error;
      const document = await api('/health/documents/' + existing);
      setUploaded(document);
    }
  }
  return <Modal title={category === 'report' ? 'Upload a medical report' : 'Upload a prescription'} close={close}>
    {uploaded ? <div className="stack">
      <p role="status">This file was already uploaded. Open it instead of creating a duplicate.</p>
      <button type="button" className="button primary" onClick={() => onUploaded(uploaded)}>Open document review</button>
    </div> : <Form onSave={upload} label="Upload for review">
      <div className="drop-zone" onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); const file = e.dataTransfer.files[0]; if (file) { setDrop(file); setFilename(file.name); } }}>
        <UploadCloud size={30}/><strong>{filename || 'Drop a file here or choose one'}</strong>
        <Field label="Document file" name="file" type="file" accept=".pdf,.jpg,.jpeg,.png,.webp,application/pdf,image/png,image/jpeg,image/webp" onChange={(e: any) => { setDrop(null); setFilename(e.target.files[0]?.name || ''); }}/>
        <small>PDF, JPG, PNG or WEBP · 10 MB and 20 pages maximum</small>
      </div>
      <p className="muted">Use a clear, upright scan with all edges visible. You’ll check the extracted details before saving anything to your health records.</p>
    </Form>}
  </Modal>;
}

function documentStage(status: string) {
  const stages: Record<string,string> = {queued:'Waiting to scan',running:'Reading document',needs_review:'Ready to review',
    partially_confirmed:'Partly saved',confirmed:'Saved',failed:'Could not read'};
  return stages[status] || title(status);
}

function DocumentsList({ items, onOpen, onDelete }: any) {
  return items.length ? items.map((item: any) => <Row key={item.id} Icon={FileText} title={item.name} note={when(item.created)}>
    <Pill value={documentStage(item.status)}/><button className="button small secondary" onClick={() => onOpen(item)}>{item.status === 'confirmed' ? 'View' : 'Open review'}</button>
    <button className="button small secondary" onClick={() => onDelete(item)}>Delete</button>
  </Row>) : <Empty Icon={ScanLine}>You haven’t uploaded any files here.</Empty>;
}

const REPORT_LABELS: Record<string, string> = {
  DEXA: 'Bone density (DEXA)', BONE_XRAY: 'Bone X-ray', XRAY: 'X-ray', MRI: 'MRI',
  CT: 'CT scan', ECG: 'ECG report', ECHOCARDIOGRAM: 'Echocardiogram', PATHOLOGY: 'Pathology / biopsy report', DISCHARGE_SUMMARY: 'Discharge summary', ULTRASOUND: 'Ultrasound', IMAGING: 'Imaging report', EYE_EXAM: 'Eye exam',
  BLOOD_LAB: 'Blood / laboratory test', URINALYSIS: 'Urinalysis', CBC: 'Complete blood count',
  LIPID_PROFILE: 'Lipid profile', BLOOD_GLUCOSE: 'Blood glucose', THYROID: 'Thyroid test',
  KIDNEY_PANEL: 'Kidney function test', LIVER_PANEL: 'Liver function test', BONE_PROFILE: 'Bone & mineral panel',
  MIXED_LAB: 'Mixed laboratory tests', MIXED_REPORT: 'Mixed report types', UNKNOWN: 'Unclassified report',
};

function sourceNoteDraft(item: any) {
  const sections = (item.report_sections || []).map((part: any) =>
    part.label + ' (page ' + part.source_page + ')\n' + part.text);
  if (!sections.length && item.eye_findings?.length) {
    const readings = item.eye_findings.map((f: any) =>
      'Page ' + f.source_page + ' · ' + [f.laterality + ':', f.label, f.value, f.unit].filter(Boolean).join(' '));
    sections.push('Findings — extracted eye measurements\n' + readings.join('\n'));
  }
  if (!sections.length) return '';
  let result = '';
  for (const section of sections) {
    const next = [result, section].filter(Boolean).join('\n\n');
    if (next.length > 3800) break;
    result = next;
  }
  return result;
}

function DocumentReview({ doc, today, close, change, onSchedule }: any) {
  const [revision, setRevision] = useState(0);
  const [added, setAdded] = useState<any>({});
  const [preview, setPreview] = useState(false);
  const [originalUrl, setOriginalUrl] = useState('');
  const [previewError, setPreviewError] = useState('');
  const [actionError, setActionError] = useState('');
  const [actionPending, setActionPending] = useState(false);
  const [noteSaved, setNoteSaved] = useState(false);
  const [manualLabSaved, setManualLabSaved] = useState(0);
  const [noteDraft, setNoteDraft] = useState<string | null>(null);
  const manualDraft = useRef<{ payload: string; key: string } | null>(null);
  const state = useLoad('/health/documents/' + doc.id, revision, true, true);
  const media = state.data?.media;
  useEffect(() => {
    setOriginalUrl(''); setPreviewError('');
    if (!preview || !media) return;
    const controller = new AbortController();
    let url = '';
    readOriginalDocument(doc.id, media, controller.signal).then(blob => {
      if (!controller.signal.aborted) {
        url = URL.createObjectURL(blob);
        setOriginalUrl(url);
      }
    }).catch(error => { if (!controller.signal.aborted) setPreviewError(error.message); });
    return () => { controller.abort(); if (url) URL.revokeObjectURL(url); };
  }, [preview, doc.id, media]);
  async function documentAction(action: () => Promise<void>) {
    setActionPending(true); setActionError('');
    try { await action(); }
    catch (error) { setActionError((error as Error).message); }
    finally { setActionPending(false); }
  }
  useEffect(() => {
    if (state.error || !['queued', 'running'].includes(state.data?.status)) return;
    const id = setTimeout(() => setRevision(n => n + 1), revision < 2 ? 900 : 2500);
    return () => clearTimeout(id);
  }, [state.data, state.error, revision]);
  const isLab = (state.data?.type || doc.type) === 'report';
  const narrative = state.data?.report_review_mode === 'narrative';
  const qualitative = state.data?.report_sections?.some((section: any) => section.label === 'Reported qualitative results');
  const manualLabFallback = isLab && narrative && state.data?.report_type === 'UNKNOWN'
    && ['needs_review', 'confirmed'].includes(state.data?.status);
  const eyeReport = state.data?.report_type === 'EYE_EXAM';
  const reportMedicines = isLab ? (state.data?.candidates || []).filter((row: any) => row.kind === 'prescription') : [];
  const hasFindings = Boolean(state.data?.report_sections?.length || state.data?.eye_findings?.length);
  const medicineReview = !isLab || reportMedicines.length > 0;
  const preparedNote = (narrative || hasFindings) && state.data ? sourceNoteDraft(state.data) : '';
  const visibleNote = noteDraft ?? state.data?.review_note ?? preparedNote;
  return <Modal title={'Review ' + (state.data?.name || doc.name)} close={close} size="wide">
    {state.error && <><Alert danger>{state.error}</Alert><button type="button" className="button secondary small" onClick={() => setRevision(n => n + 1)}>Refresh document</button></>}
    <State state={{...state, error: ''}}>{(item: any) => item && <>
      <div className="action-row">
        <Pill value={narrative && (item.review_note || noteSaved) ? 'Private note saved' : documentStage(item.status)}/>
        {item.report_type && <Pill value={REPORT_LABELS[item.report_type] ?? 'Medical report'}/>}
        <button className="button small secondary" onClick={() => setPreview(v => !v)}>{preview ? 'Hide original' : 'Preview original'}</button>
        <button className="button small secondary" disabled={actionPending} onClick={() => documentAction(async () => {
          const extension = ({'application/pdf':'pdf','image/jpeg':'jpg','image/png':'png','image/webp':'webp'} as Record<string,string>)[item.media];
          downloadBlob(await readOriginalDocument(item.id, item.media), 'wellnexa-document.' + extension);
        })}>Download original</button>
        {(['failed', 'needs_review'].includes(item.status) || (narrative && item.status === 'confirmed')) && <button className="button small secondary" disabled={actionPending} onClick={() => documentAction(async () => {
          await api('/health/documents/' + item.id + '/retry', 'POST', {});
          setRevision(n => n + 1);
          change();
        })}>{item.status === 'failed' ? 'Retry extraction' : 'Re-scan original'}</button>}
      </div>
      {actionError && <Alert danger>{actionError}</Alert>}
      {preview && <div className="top-gap">
        {previewError ? <Alert danger>{previewError}</Alert> : !originalUrl ? <HealthLoading message="Loading original…"/> :
          item.media === 'application/pdf'
            ? <a className="button secondary" href={originalUrl} target="_blank" rel="noopener noreferrer">Open original PDF in a new tab</a>
            : <img alt={'Original ' + item.name} src={originalUrl} style={{maxWidth: '100%', maxHeight: '320px'}}/>}
      </div>}
      {['queued','running'].includes(item.status) && <HealthLoading message="Extraction runs in the background. You can close this window and reopen the file later."/>}
      {['needs_review','partially_confirmed','confirmed'].includes(item.status) && <section className="top-gap" aria-label="Save destination">
        <strong>{reportMedicines.length > 0 ? 'Review separately: ' : item.status === 'confirmed' ? 'Saved in: ' : 'After you confirm: '}
          {reportMedicines.length > 0 ? 'Private report review and Medicines' : narrative ? 'Private report note and Timeline' : isLab ? 'Lab results and Timeline' : 'Medicines → Prescriptions'}</strong>
        <p className="muted">{reportMedicines.length > 0 ? 'Review the eye findings and medicine rows separately. Only confirmed prescriptions go into Medicines.' : narrative ? 'Findings stay attached to this report. They do not become lab values.'
          : isLab ? 'Each value, unit, date, and reference range goes into its own lab field.'
          : 'You can review a separate medicine schedule after saving the prescription.'}</p>
      </section>}
      {['needs_review','partially_confirmed'].includes(item.status) && <p className="muted">Compare extracted values, units, dates and doses with the original. Only confirmed fields are saved.</p>}
      {item.status === 'failed' && <p className="muted">Retry extraction, or close this dialog and use {isLab ? 'Add lab result' : 'Add prescription'} to record the details yourself.</p>}
      {item.error && <Alert danger>{item.error}</Alert>}
      {item.warnings?.map((warning: string) => <Alert key={warning}>{warning}</Alert>)}
      {manualLabFallback && <details className="document-candidates">
        <summary>Enter a lab result from this report</summary>
        <p className="muted">The scan read text but didn’t find a reliable test, number and unit together. If the original shows an actual lab result, copy its printed fields here. Saved results appear in Lab results and Overview; the original and any private note are kept.</p>
        <Form key={manualLabSaved} label="Save linked lab result" onSave={async (v: any) => {
          await api('/health/labs', 'POST', labInput(v, item.id));
          setManualLabSaved(count => count + 1);
          change();
        }}>
          <LabFields today={today} requireDate/>
        </Form>
        {manualLabSaved > 0 && <p role="status">Lab result saved and linked to this report.</p>}
      </details>}
      {isLab && !narrative && <SavedLabReportSummary candidates={(item.candidates || []).filter((row: any) => row.kind !== 'prescription')}/>}
      {isLab && !narrative && !['queued','running','failed'].includes(item.status) && <LabBatchReview key={item.id} item={{...item, candidates: (item.candidates || []).filter((row: any) => row.kind !== 'prescription')}} today={today}
        onSaved={() => { setRevision(n => n + 1); change(); }}/>}
      {!!item.eye_findings?.length && <div className="document-candidates">
        <h3>Eye measurements to check</h3>
        <p className="muted">These are values read from the scan, not verified results. Check the eye, measurement and unit yourself. These don’t become lab results or a diagnosis.</p>
        {item.eye_findings.map((finding: any, index: number) => <details key={index}>
          <summary>{finding.laterality} · {finding.label}: {finding.value}{finding.unit ? ' ' + finding.unit : ' (unit not read)'}</summary>
          <p>Page {finding.source_page}: {finding.source_header && <><q>{finding.source_header}</q><br/></>}<q>{finding.source_text}</q></p>
        </details>)}
      </div>}
      {!['queued','running'].includes(item.status) && <details className="extracted" open={narrative || hasFindings || !item.candidates?.length || undefined}>
        <summary>{qualitative ? 'Review qualitative results' : eyeReport ? 'Review eye findings' : narrative || hasFindings ? 'Review findings and impression' : 'Private reviewed document note'}</summary>
        <p className="muted">Compare the draft with the original and correct any OCR mistakes. This stays with your private report. It doesn’t add a lab result, diagnose a condition, or create a reminder.</p>
        <Form label={narrative ? 'Confirm and save private note' : 'Save reviewed note'} onSave={async (v: any) => {
          await api('/health/documents/' + item.id + '/review-note', 'PATCH', {note: v.note});
          setNoteSaved(Boolean(v.note?.trim()));
          setRevision(n => n + 1);
          change();
        }}>
          {(narrative || hasFindings) && preparedNote && Boolean(item.review_note || noteDraft) && <button type="button" className="button secondary small" onClick={() => {
            const current = visibleNote.trim();
            if (current.includes(preparedNote)) return;
            const next = [current, preparedNote].filter(Boolean).join('\n\n');
            if (next.length <= 4000) { setNoteDraft(next); setNoteSaved(false); }
            else setActionError('The full draft won’t fit. Shorten your note or copy the relevant text from the original.');
          }}>Append scanned findings to note</button>}
          {!narrative && item.eye_findings?.length > 0 && <button type="button" className="button secondary small" onClick={() => {
            const findings = item.eye_findings.map((f: any) => [f.laterality + ':', f.label, f.value, f.unit].filter(Boolean).join(' ')).join('\n');
            const current = noteDraft ?? item.review_note ?? '';
            const newDraft = [current.trim(), ...findings.split('\n').filter((line: string) => !current.split('\n').includes(line))].filter(Boolean).join('\n');
            if (newDraft.length <= 4000) { setNoteDraft(newDraft); setNoteSaved(false); }
          }}>Copy extracted eye measurements into draft</button>}
          <Field label={narrative ? 'Findings / Impression (editable)' : 'Verified notes'} name="note" area rows={narrative ? 9 : 5} maxLength={4000} value={visibleNote} onChange={(event: React.ChangeEvent<HTMLTextAreaElement>) => {
            setNoteDraft(event.target.value); setNoteSaved(false);
          }}/>
          {noteSaved && <p role="status">Reviewed note saved.</p>}
        </Form>
      </details>}
      {(medicineReview || !narrative) && !['queued','running','failed'].includes(item.status) && <div className="document-candidates">
        <h3>{medicineReview ? 'Prescription medicines' : 'Lab results'}</h3>
        {reportMedicines.length > 0 && <>
          <p className="muted">Unclear or missing fields say “Not read”. Compare with the original before you save.</p>
          <div className="ocr-review-table"><table>
            <caption>Eye-drop rows read from the report</caption>
            <thead><tr>{['Medicine', 'Dose', 'Frequency', 'Duration', 'Eye'].map(label => <th key={label} scope="col">{label}</th>)}</tr></thead>
            <tbody>{reportMedicines.map((row: any) => <tr key={row.candidate_id}>
              {['name', 'dose', 'frequency', 'duration', 'laterality'].map(key => <td key={key}>{row[key] || 'Not read'}</td>)}
            </tr>)}</tbody>
          </table></div>
        </>}
        {(reportMedicines.length > 0 ? reportMedicines : [...(!isLab ? item.candidates || [] : []), {}]).map((candidate: any, i: number) => {
        const saved = added[i] || (candidate.status === 'confirmed' ? {outcome: 'confirmed', linked_record_id: candidate.linked_record_id} : null);
        const medication = saved?.medication || candidate.confirmed?.medicines?.[0];
        return <details key={candidate.candidate_id || i} open={Boolean(candidate.candidate_id || saved) || undefined}>
          <summary>{candidate.name ? (!medicineReview ? 'Result: ' : 'Medicine: ') + candidate.name : (!medicineReview ? 'Enter a lab result manually' : 'Enter a prescription manually')}{saved ? ' · Saved' : ''}</summary>
          {candidate.source_page > 0 && <p className="muted">Page {candidate.source_page}{candidate.source_text ? <>: <q>{candidate.source_text}</q></> : ''}. Compare with the original before confirming.</p>}
          {saved ? <>
            <p className="muted">{!medicineReview ? 'Confirmed lab result.' : 'Confirmed prescription. A reminder schedule is saved separately.'}</p>
            {medicineReview && onSchedule && saved.linked_record_id && medication && <button type="button" className="button small secondary"
              onClick={() => onSchedule(saved.linked_record_id, medication)}>Review reminder schedule</button>}
          </> : <Form onSave={async (v: any) => {
            const payload = !medicineReview
              ? {candidate_id: candidate.candidate_id || null, lab: labInput(v)}
              : {candidate_id: candidate.candidate_id || null, prescription: prescriptionInput(v)};
            const fingerprint = JSON.stringify(payload);
            if (!candidate.candidate_id && manualDraft.current?.payload !== fingerprint) {
              manualDraft.current = {payload: fingerprint, key: crypto.randomUUID()};
            }
            const key = candidate.candidate_id ? 'confirm-' + item.id + '-' + candidate.candidate_id : manualDraft.current!.key;
            const res = await api('/health/documents/' + item.id + '/confirm', 'POST', {idempotency_key: key, items: [payload]});
            const outcome = res.items?.[0] || {outcome: 'confirmed'};
            setAdded((current: any) => ({...current, [i]: {...outcome, medication:payload.prescription?.medicines[0]}}));
            setRevision(n => n + 1);
            change();
          }} label={!medicineReview ? 'Confirm lab result' : 'Confirm prescription'}>
            {!medicineReview ? <LabFields candidate={candidate} today={today} requireDate/> :
              <>
                <p className="muted">The product strength and the dose taken are separate. Leave the medicine unconfirmed if the original doesn’t clearly specify the schedule; you can save a private note instead.</p>
                <div className="form-grid"><CatalogNameField kind="medicine" label="Medicine name" name="name0"
                  defaultValue={candidate.name || ''} required maxLength={200}/>
                  {[['dose','Dose to take'],['frequency','Frequency'],['duration','Duration']].map(([key,label]) => <Field key={key} label={label} name={key + '0'} defaultValue={key === 'dose' && !candidate.source_text ? '' : candidate[key] || ''} required={key !== 'duration'} hint={key === 'duration' ? 'Leave blank if no duration is printed.' : undefined} maxLength={200}/>)}</div>
                <Field label="Prescription instructions (including strength and form)" name="instructions" area defaultValue={[
                  candidate.strength && 'Printed strength or pack size: ' + candidate.strength,
                  candidate.form && 'Printed dosage form: ' + candidate.form,
                  candidate.laterality && 'Printed eye: ' + candidate.laterality,
                ].filter(Boolean).join('\n')}/>
              </>}
          </Form>}
        </details>;
      })}</div>}
      {!!item.pages?.length && <section aria-label="Extracted text">
        <h3>Extracted text by page</h3>
        {item.pages.map((p: any, i: number) => <details key={i} className="extracted">
          <summary>Page {i + 1} · {p.mode}{p.confidence != null ? ' · ' + p.confidence + '% text-reading confidence' : ''}</summary>
          <pre>{p.text || 'No readable text on this page.'}</pre>
        </details>)}
      </section>}
    </>}</State>
  </Modal>;
}

function dateInProfileZone(instant: Date, timezone: string) {
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: timezone, year: 'numeric', month: '2-digit', day: '2-digit',
  }).formatToParts(instant);
  const value = (name: string) => parts.find(part => part.type === name)?.value;
  return `${value('year')}-${value('month')}-${value('day')}`;
}

export function Records({ info, change, version, withDocumentAccess, go, initial }: any) {
  const [tab, setTab] = useState('labs');
  const docs = useDocumentList(tab === 'labs' || tab === 'timeline', version);
  const reportId = typeof initial === 'string' && /^[a-f0-9]{32}$/.test(initial) ? initial : '';
  const [modal, setModal] = useState(reportId ? 'review' : '');
  const [target, setTarget] = useState<any>(reportId ? {id: reportId, type: 'report', name: 'saved report'} : null);
  const [filter, setFilter] = useState('all');
  const explanation = useLoad(modal === 'explain' ? '/education/lab/' + target.id : null, version);
  const labs = info.rows.filter((item: any) => item.kind === 'lab').sort((a: any,b: any) => b.day.localeCompare(a.day));
  const readings = info.rows.filter((item: any) => item.kind === 'vital').sort((a: any,b: any) => b.day.localeCompare(a.day));
  const conditions = info.rows.filter((item: any) => item.kind === 'condition');
  const notes = info.rows.filter((item: any) => item.kind === 'note');
  const timeline = [...info.rows.map((r: any) => ({...r, sort:r.day ? Date.parse(r.day)/1000 : r.created})),
    ...info.appointments.map((r: any) => ({...r, kind:'appointment', sort:r.when})), ...(docs.data || []).map((r: any) => ({...r, sort:r.reviewed_at || r.created}))]
    .filter(item => filter === 'all' || item.kind === filter).sort((a,b) => b.sort-a.sort);
  const close = () => setModal('');
  return <>
    <PageHead title="Health records" description="Store reports, review results and see your health history in one place.">
      <button className="button secondary" onClick={() => setModal(tab === 'vitals' ? 'vital' : tab === 'conditions' ? 'condition' : 'lab')}><PlusSmall/>{tab === 'vitals' ? 'Log vital' : tab === 'conditions' ? 'Add condition' : 'Add lab result'}</button>
      {tab !== 'labs' && <Add onClick={() => withDocumentAccess(() => setModal('upload'))}>Upload report</Add>}
    </PageHead>
    <div className="tabs">{[['labs','Reports & results'],['vitals','Vitals'],['conditions','Conditions'],['timeline','Timeline'],['notes','Clinical notes']].map(([key,label]) => <button key={key} className={tab === key ? 'selected' : ''} aria-pressed={tab===key} onClick={() => setTab(key)}>{label}</button>)}</div>
    {tab === 'labs' && <Card title="Health intake" note="Start with a scan, then check its preview and where it will be saved.">
      <div className="action-row">
        <button type="button" className="button primary small" onClick={() => withDocumentAccess(() => setModal('upload'))}>Upload report</button>
        <button type="button" className="button secondary small" onClick={() => go('medicines','prescriptions')}>Scan a prescription</button>
        <button type="button" className="button secondary small" onClick={() => go('nutrition','food-label')}>Scan a food label</button>
      </div>
    </Card>}
    {tab === 'labs' && <div className="records-stack">
      <Card title="Confirmed lab results">{labs.length ? labs.map((item: any) => <Row Icon={Activity} key={item.id} title={item.name} note={item.value + ' ' + item.unit + ' · ' + day(item.day)}>
        <Pill value={item.range_status}/><button className="button secondary small" onClick={() => {setTarget(item);setModal('explain');}}>Details</button>
        <button className="button secondary small" onClick={() => {setTarget(item);setModal('delete');}}>Delete</button>
      </Row>) : <Empty Icon={Activity} action={<button className="button secondary" onClick={() => setModal('lab')}>Add result</button>}>Confirmed lab results will appear here.</Empty>}</Card>
      <Card title="Uploaded medical reports" note="Open a report to see its saved private note and verified results." action={<LinkButton onClick={docs.reload}>Refresh scans</LinkButton>}>
        <State state={docs}>{(items: any[]) => <DocumentsList items={items.filter(item => item.type === 'report')} onOpen={(item: any) => {setTarget(item);setModal('review');}} onDelete={(item: any) => {setTarget(item);setModal('delete');}}/>}</State>
      </Card>
    </div>}
    {tab === 'vitals' && <Card title="Vital readings" note="Track blood pressure, blood glucose and resting pulse.">
      {readings.length ? readings.map((item: any) => <Row key={item.id} title={title(item.metric)} note={(item.measured_at ? when(Date.parse(item.measured_at)/1000, info.profile.timezone) : day(item.day)) + (item.detail ? ' · ' + item.detail : '')}>
        <strong>{item.value} {units[item.metric]}</strong><button className="button small secondary" onClick={() => {setTarget(item);setModal('delete');}}>Delete</button>
      </Row>) : <Empty Icon={Activity} action={<button className="button secondary" onClick={() => setModal('vital')}>Log a reading</button>}>Your vital readings will appear here.</Empty>}
    </Card>}
    {tab === 'timeline' && <Card title="Health timeline" action={<Field label="Filter events" options={['all','lab','vital','condition','document','medicine','mood','food','fitness','appointment','prescription','reminder','note']} value={filter} onChange={(e: any) => setFilter(e.target.value)}/>}>
      {timeline.length ? timeline.map(item => <Row key={item.id} Icon={Clock3} title={item.name || item.title || item.metric && title(item.metric) || item.food || item.doctor_name || item.external || title(item.kind)}
        note={(item.kind === 'document' && item.reviewed_at ? 'Reviewed private report' : title(item.kind)) + ' · ' + (item.day ? day(item.day) : when(item.sort,info.profile.timezone))}>
          {item.kind === 'document' && <button type="button" className="button small secondary"
            onClick={() => { setTarget(item); setModal('review'); }}>{item.type === 'report' ? 'Review report' : 'Review prescription'}</button>}
        </Row>) : <Empty Icon={Clock3}>There are no events for this selection.</Empty>}
    </Card>}
    {tab === 'conditions' && <Card title="Medical conditions" note="Track active, resolved, or remission conditions.">
      {conditions.length ? conditions.map((item: any) => <Row key={item.id} Icon={ClipboardList} title={item.name}
        note={[item.status, item.diagnosed_date ? day(item.diagnosed_date) : '', item.notes].filter(Boolean).join(' · ')}>
        <Pill value={item.status}/>
        <button className="button small secondary" onClick={() => {setTarget(item);setModal('condition-status');}}>Change status</button>
        <button className="button small secondary" onClick={() => {setTarget(item);setModal('delete');}}>Delete</button>
      </Row>) : <Empty Icon={ClipboardList} action={<button className="button secondary" onClick={() => setModal('condition')}>Add condition</button>}>No medical conditions recorded.</Empty>}
    </Card>}
    {tab === 'notes' && <Card title="Clinical notes" note="Notes written by doctors from records you shared.">
      {notes.length ? notes.map((item: any) => <Row key={item.id} Icon={ClipboardList} title={item.author + ' · ' + title(item.category)} note={item.body + ' · ' + when(item.created,info.profile.timezone)}/>) :
        <Empty Icon={ClipboardList}>No clinical notes have been shared with you.</Empty>}</Card>}
    {modal === 'lab' && <DialogForm title="Record a lab result" close={close} label="Save result" onDone={change} onSave={(v: any) => api('/health/labs','POST',labInput(v))}>
      <LabFields today={info.today}/></DialogForm>}
    {modal === 'vital' && <DialogForm title="Log a vital reading" close={close} label="Save reading" onDone={change}
      onSave={(v: any) => {
        const measured = v.measured_at ? new Date(v.measured_at) : null;
        if (measured && Number.isNaN(measured.getTime())) throw new Error('Enter a valid reading time.');
        const day = measured ? dateInProfileZone(measured, info.profile.timezone || 'Asia/Kolkata') : v.day;
        return api('/health/metrics','POST',{metric:v.metric,value:Number(v.value),day,measured_at:measured?.toISOString() ?? null,detail:v.detail});
      }}>
      <Field label="Metric" name="metric" options={ [['systolic','Systolic pressure (mmHg)'],['diastolic','Diastolic pressure (mmHg)'],['glucose','Blood glucose (mg/dL)'],['pulse','Resting pulse (bpm)']]}/>
      <div className="form-grid"><Field label="Value" name="value" type="number" step="any" min=".01" required/>
      <Field label="Measurement date" name="day" type="date" defaultValue={info.today} max={info.today} required/></div>
      <Field label="Exact reading time (optional)" name="measured_at" type="datetime-local" hint="Use your device’s local time. The saved date is calculated in your profile time zone."/><Field label="Notes" name="detail" area/>
    </DialogForm>}
    {modal === 'condition-status' && <DialogForm title="Update condition status" close={close} label="Save status" onDone={change}
      onSave={(v: any) => api('/health/conditions/' + target.id, 'PATCH', {status: v.status})}>
      <Field label="Status" name="status" options={['active','remission','resolved']} defaultValue={target.status}/>
    </DialogForm>}
    {modal === 'condition' && <DialogForm title="Add medical condition" close={close} label="Save condition" onDone={change}
      onSave={(v: any) => api('/health/conditions', 'POST', {...v, diagnosed_date: v.diagnosed_date || null})}>
      <Field label="Condition name" name="name" required maxLength={200}/>
      <div className="form-grid">
        <Field label="Diagnosed date" name="diagnosed_date" type="date" max={info.today}/>
        <Field label="Status" name="status" options={['active', 'remission', 'resolved']} defaultValue="active"/>
      </div>
      <Field label="Notes" name="notes" area maxLength={4000}/>
    </DialogForm>}
    {modal === 'upload' && <UploadDialog category="report" close={close} onUploaded={(document: any) => { setTarget(document); setModal('review'); change(); }}/>}
    {modal === 'review' && <DocumentReview doc={target} today={info.today} close={close} change={change}/>}
    {modal === 'delete' && <Confirm title="Delete this health record?" close={close} label="Delete record" onDone={change} onSave={() => api('/health/record/' + target.id,'DELETE')}>The record and any linked extracted results will be permanently deleted.</Confirm>}
    {modal === 'explain' && <Modal title={target.name} close={close}>
      <div className="result-overview"><strong>{target.value} {target.unit}</strong><Pill value={target.range_status}/></div>
      <p className="muted">{day(target.day)}{target.range_source ? ' · ' + target.range_low + '–' + target.range_high + ' ' + target.unit + ' · ' + target.range_source : ''}</p>
      <State state={explanation}>{(answer: any) => <div className="explanation"><span className="ai-badge"><Sparkles size={15}/>AI-generated</span><p>{answer.answer}</p><small>{answer.disclaimer}</small></div>}</State>
      <h3>Saved results trend</h3>{(() => {const group = labs.filter((i: any) => i.name.toLowerCase() === target.name.toLowerCase() && i.unit.toLowerCase() === target.unit.toLowerCase()).reverse();
        return <Chart height={135} style="line" points={group.map((i: any) => i.value)} labels={group.map((i: any) => day(i.day).slice(0,6))} legend={'Confirmed results in ' + target.unit}/>;})()}
    </Modal>}
  </>;
}

function PlusSmall() { return <span aria-hidden="true">+</span>; }
