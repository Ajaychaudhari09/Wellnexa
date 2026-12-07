'use client';
import React, { useEffect, useState } from 'react';
import { EmailVerification } from './account';
import { Bell, CalendarDays, ClipboardPlus, Clock3, FileText, HeartHandshake, LockKeyhole, Pill as PillIcon, ShieldCheck, Stethoscope, UserRound } from 'lucide-react';
import { Add, Alert, api, AppointmentRow, Card, Confirm, DialogForm, Field, Empty, Form, Modal, PageHead, Pill, Row, State, day, title, useLoad, when } from './ui';

const categories = [['profile', 'Health profile'], ['labs', 'Lab results'], ['medicines', 'Medicine list'],
  ['vitals', 'Vital readings'], ['fitness', 'Fitness logs'], ['nutrition', 'Nutrition logs']];
const placeholder = ['', 'Select a verified doctor'];

export function PrescriptionFields() {
  const [lines, setLines] = useState(1);
  return <><div className="prescription-fields">{Array.from({length: lines}, (_, i) => <fieldset key={i}>
    <legend>Medicine {i + 1}</legend><div className="form-grid">
      <Field label="Medicine name" name={'name' + i} required maxLength={200}/>
      <Field label="Dose as written" name={'dose' + i} required maxLength={200}/>
      <Field label="Frequency" name={'frequency' + i} required maxLength={200}/>
      <Field label="Duration" name={'duration' + i} required maxLength={200}/>
    </div></fieldset>)}</div>
    {lines < 24 && <button type="button" className="button secondary" onClick={() => setLines(lines + 1)}>Add another medicine</button>}
    <Field label="Additional instructions" name="instructions" area/></>;
}

export function prescriptionInput(values: any, document?: string) {
  const medicines = [];
  for (let i = 0; values['name' + i]; i++) {
    medicines.push({name: values['name' + i], dose: values['dose' + i], frequency: values['frequency' + i], duration: values['duration' + i]});
  }
  return {medicines, instructions: values.instructions || '', ...(document ? {document} : {})};
}

function dateTime(value: string) {
  const date = new Date(value);
  if (!Number.isFinite(date.getTime()) || date.getTime() <= Date.now()) throw new Error('Choose a future date and time.');
  return date.toISOString();
}

function useClock(active: boolean, interval: number) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    if (!active) return;
    const tick = () => { if (!document.hidden) setNow(Date.now()); };
    tick();
    const timer = setInterval(tick, interval);
    document.addEventListener('visibilitychange', tick);
    return () => {clearInterval(timer); document.removeEventListener('visibilitychange', tick);};
  }, [active, interval]);
  return now;
}

function nextMinute(now: number) {
  const value = new Date(Math.floor(now / 60000) * 60000 + 60000);
  return new Date(value.getTime() - value.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

const reminderPresets: Record<string, {title: string, category: string}> = {
  food: {title:'Meal reminder', category:'food'},
  exercise: {title:'Exercise reminder', category:'exercise'},
  wellness: {title:'Wellness check-in', category:'wellness'},
};

export function PatientCare({ info, change, run, version, initial, reminderOnly = false }: any) {
  const initialPreset = reminderOnly && Object.hasOwn(reminderPresets, initial) ? reminderPresets[initial] : null;
  const [preset, setPreset] = useState(initialPreset);
  const [tab, setTab] = useState(!reminderOnly && initial || 'appointments');
  const [modal, setModal] = useState(initialPreset ? 'reminder' : '');
  const openReminder = () => {setPreset(null);setModal('reminder');};
  const [target, setTarget] = useState<any>(null);
  const [outside, setOutside] = useState(false);
  const [selectedDoctor, setSelectedDoctor] = useState('');
  const section = reminderOnly ? 'reminders' : tab;
  const clock = useClock(modal === 'book' || modal === 'reminder' || modal === 'reschedule', 15000);
  const [directoryVersion, retryDirectory] = useState(0);
  const doctors = useLoad(section !== 'reminders' ? '/doctors' : null, version + directoryVersion, true);
  const grants = useLoad(section === 'sharing' ? '/grants' : null, version, true);
  const access = useLoad(section === 'sharing' ? '/access' : null, version, true);
  const [preferencesRetry, retryPreferences] = useState(0);
  const reminderPreferences = useLoad(section === 'reminders' ? '/health/reminder-preferences' : null, version + preferencesRetry, true, true);
  const tz = info.profile.timezone;
  const schedules = (info.rows || []).filter((item: any) => item.kind === "reminder" && ["daily", "weekly"].includes(item.repeat));
  const close = () => setModal('');
  const directory = doctors.error ? [] : (doctors.data || []);
  const shareDirectory = directory.filter((d: any) => d.demo_booking !== 'automatic');
  const hasDoctors = directory.length > 0;
  const showsDemo = directory.some((d: any) => d.demo_booking);
  const doctorLabel = (d: any) => d.demo_booking === 'automatic' ? d.name + ' (auto-confirm)' :
    d.demo_booking === 'manual' ? d.name + ' (demo, manual)' : d.name;
  const opts = [showsDemo ? ['', 'Select a doctor'] : placeholder, ...directory.map((d: any) => [d.id, doctorLabel(d)])];
  const shareOpts = [placeholder, ...shareDirectory.map((d: any) => [d.id, doctorLabel(d)])];
  const book = () => { setSelectedDoctor(''); setOutside(!hasDoctors); setModal('book'); };
  const externalBooking = outside || !hasDoctors;
  const appointmentAction = hasDoctors ? 'Request appointment' : 'Log external appointment';
  return <>
    <PageHead title={reminderOnly ? 'Reminders' : 'Doctors & visits'} description={reminderOnly ? 'Manage reminders for the things you want to stay on top of.' : 'Book appointments, connect with doctors and manage what you share.'}>
      {section === 'appointments' && <Add onClick={book}>{appointmentAction}</Add>}
      {section === 'sharing' && shareDirectory.length > 0 && <Add onClick={() => setModal('share')}>Share records</Add>}
      {section === 'reminders' && <Add onClick={openReminder}>New reminder</Add>}
    </PageHead>
    {!reminderOnly && <div className="tabs" aria-label="Care sections">{[['appointments','Appointments'], ['sharing','Record sharing']].map(([key,label]) => <button key={key} className={tab === key ? 'selected' : ''} onClick={() => setTab(key)} aria-pressed={tab === key}>{label}</button>)}</div>}
    {section === 'appointments' && <div className="grid columns">
      <Card title="Your appointments" note="Clinicians confirm requests before appointment reminders start. External visits are personal logs, not bookings.">
        {info.appointments.length ? info.appointments.map((item: any) => <AppointmentRow key={item.id} item={item} tz={tz}>
          {item.demo_booking && <Pill value="Demo only"/>}
          {['requested','approved','scheduled'].includes(item.status) && <>
            {item.when * 1000 > clock && <button className="button small secondary" onClick={() => { setTarget(item); setModal('reschedule'); }}>Reschedule</button>}
            <button className="button small secondary" onClick={() => { setTarget(item); setModal('cancel'); }}>Cancel</button>
          </>}
          {item.status === 'scheduled' && item.when * 1000 < Date.now() && <button className="button small secondary" onClick={() => run('/appointments/' + item.id, 'PATCH', {status:'completed'}, 'Appointment completed')}>Mark complete</button>}
        </AppointmentRow>) : <Empty Icon={CalendarDays} action={<button className="button secondary" onClick={book}>{appointmentAction}</button>}>You don’t have any appointments yet.</Empty>}
      </Card>
      <Card title={showsDemo ? "Booking directory" : "Verified doctors"} note={showsDemo ? "Demo doctors are simulated and cannot provide care." : "Available for appointment requests and record sharing."}>
        {doctors.error && <button type="button" className="button secondary small" onClick={() => retryDirectory(n => n + 1)}>Retry doctor list</button>}
        <State state={doctors}>{(rows: any[]) => rows.length ? rows.map(d => <Row key={d.id} Icon={Stethoscope} title={d.name}
          note={d.demo_booking === 'automatic' ? "Demo only · automatically confirms test bookings" :
            d.demo_booking === 'manual' ? "Demo only · use Doctor demo to confirm" : "Registered clinician"}>
          <Pill value={d.demo_booking ? "Demo only" : "Verified"}/></Row>) : <Empty Icon={Stethoscope}>No verified doctors yet. You can still log an external appointment.</Empty>}</State>
      </Card>
    </div>}
    {section === 'sharing' && <div className="grid columns">
      <Card title="Sharing permissions" note="Only the categories you select are shared.">
        <State state={grants}>{(rows: any[]) => rows.length ? rows.map(item => {
          const status = item.revoked ? 'revoked' : item.expires < Date.now()/1000 ? 'expired' : 'active';
          return <Row key={item.id} Icon={HeartHandshake} title={item.name} note={title(item.category) + ' · Until ' + when(item.expires, tz)}>
            <Pill value={status}/>{status === 'active' && <button className="button small secondary" onClick={() => { setTarget(item); setModal('revoke'); }}>Revoke</button>}
          </Row>;
        }) : <Empty Icon={LockKeyhole} action={shareDirectory.length ? <button className="button secondary" onClick={() => setModal('share')}>Grant access</button> : undefined}>Your records are private. No sharing permissions have been granted.</Empty>}</State>
        {!shareDirectory.length && (doctors.pending ? <p role="status">Loading verified doctors…</p> :
          doctors.error ? <Alert danger>Could not load verified doctors. Try again before sharing.</Alert> :
          <p className="muted">You can grant access when a verified doctor is available.</p>)}
      </Card>
      <Card title="Record access history" note="See who viewed or updated information connected to your care.">
        <State state={access}>{(rows: any[]) => rows.length ? rows.map((item, i) => <Row key={i} Icon={ShieldCheck} title={item.name || 'Former user'} note={title(item.action) + ' · ' + title(item.category) + ' · ' + when(item.time, tz)}/>) : <Empty Icon={ShieldCheck}>No clinician access has been recorded.</Empty>}</State>
      </Card>
    </div>}
    {section === 'reminders' && <>
      <Card title="Where you see reminders" note="In-app reminders are automatic. Turn on email once and future eligible reminders are sent automatically. Emails don’t include health details.">
        {reminderPreferences.error && <button type="button" className="button small secondary" onClick={() => retryPreferences(n => n + 1)}>Reload email settings</button>}
        <State state={reminderPreferences}>{(p: any) => <>
          <Row Icon={Bell} title={p.email_enabled ? 'Email reminders on' : 'Email reminders off'}
            note={!p.email_verified ? 'Verify your email in Settings → Security first.' :
              !p.email_available ? 'Email scheduling is unavailable on this server.' :
              'Optional appointment email within 24 hours; medicine, food and exercise email when due. Timing and inbox delivery are not guaranteed.'}>
            <button type="button" className="button small secondary" disabled={!p.email_enabled && (!p.email_verified || !p.email_available)}
              onClick={() => run('/health/reminder-preferences', 'PUT', {email_enabled: !p.email_enabled},
                p.email_enabled ? 'Reminder emails turned off' : 'Reminder emails turned on')}>
              {p.email_enabled ? 'Turn off email' : 'Turn on email'}
            </button>
          </Row>
        </>}</State>
      </Card>
      <Card title="Your reminders" note="Timing only, not a medical severity rating. High: due or within 1 hour. Moderate: within 24 hours. Low: more than 24 hours.">
      {info.reminders.length ? info.reminders.map((item: any) => <Row key={item.id} Icon={Bell} title={item.title}
        note={item.appointment_at ? 'Visit: ' + when(item.appointment_at, tz) + ' · Reminder: ' + when(item.when, tz) :
          title(item.category) + ' · ' + when(item.when, tz) + (item.repeat ? ' · ' + title(item.repeat) : '')}>
        <Pill value={(item.priority === 'medium' ? 'Moderate' : title(item.priority || 'low')) + ' priority'}/>
        <Pill value={item.due ? 'Due' : item.snoozed ? 'Snoozed' : 'Upcoming'}/>
        {(item.can_snooze ?? (item.due && !item.snoozed)) && <button className="button small secondary" onClick={() => run('/health/reminders/' + item.id, 'POST', {action:'snooze'}, 'Snoozed for 15 minutes')}>Snooze 15 min</button>}
        <button className="button small secondary" onClick={() => run('/health/reminders/' + item.id, 'POST', {action:'dismiss'}, 'Reminder dismissed')}>Dismiss</button>
      </Row>) : <Empty Icon={Bell} action={<button className="button secondary" onClick={openReminder}>Add a reminder</button>}>You’re all caught up.</Empty>}
    </Card>
      {schedules.length > 0 && <Card title="Repeating schedules" note="Dismissing an occurrence skips only that date. Stop a schedule to remove all its future reminders.">
        {schedules.map((item: any) => <Row key={item.id} Icon={Clock3} title={item.title}
          note={title(item.repeat) + ' · ' + new Intl.DateTimeFormat('en', {timeStyle:'short', timeZone:item.timezone}).format(item.when * 1000) + ' · ' + item.timezone}>
          <button type="button" className="button small secondary" onClick={() => {setTarget(item);setModal('stop-reminder');}}>Stop repeating</button>
        </Row>)}
      </Card>}
    </>}
    {modal === 'stop-reminder' && <Confirm title="Stop this repeating reminder?" close={close} label="Stop repeating" onDone={change}
      onSave={() => api('/health/record/' + target.id, 'DELETE')}>Future alerts for this schedule will be removed.</Confirm>}
    {modal === 'book' && <DialogForm title={externalBooking ? "Log an external appointment" : "Request an appointment"} close={close} label={externalBooking ? 'Save appointment' : 'Request appointment'} onDone={change}
      onSave={(values: any) => api('/appointments', 'POST', {doctor: externalBooking ? null : values.doctor, external: externalBooking ? values.external : null, when: dateTime(values.when), reason: values.reason})}>
      {hasDoctors ? <Field label="Appointment type" name="type" value={outside ? 'outside' : 'platform'} onChange={(e: any) => setOutside(e.target.value === 'outside')} options={ [['platform',showsDemo ? 'WellNexa booking (including demo)' : 'Verified WellNexa doctor'],['outside','External appointment']]}/> :
        <p className="muted">You can log an external visit. {doctors.pending ? 'Verified doctors are loading.' : doctors.error ? 'The verified doctor list is unavailable.' : 'No verified doctors are available yet.'}</p>}
      {externalBooking && <p className="muted">This is a personal log. It does not contact or book the clinic.</p>}
      {externalBooking ? <Field label="Clinician or clinic name" name="external" required maxLength={200}/> : <Field label="Doctor" name="doctor" options={opts} value={selectedDoctor}
        onChange={(e: any) => setSelectedDoctor(e.target.value)} required/>}
      {!externalBooking && directory.find((d: any) => d.id === selectedDoctor)?.demo_booking === 'automatic' &&
        <p className="muted">This is a simulation, not medical care. It confirms automatically so you can test reminders.</p>}
      <Field label="Date and time" name="when" type="datetime-local" min={nextMinute(clock)} required hint="Choose a future time in your device time zone."/>
      <Field label="Reason for visit" name="reason" area/>
    </DialogForm>}
    {modal === 'share' && <DialogForm title="Share selected records" close={close} label="Grant access" onDone={change}
      onSave={(_: any, form: FormData) => {
        const selected = form.getAll('category');
        if (selected.length === 0) throw new Error('Choose at least one record category to share.');
        return api('/grants', 'POST', {doctor: form.get('doctor'), categories: selected, days: Number(form.get('days'))});
      }}>
      <Field label="Verified doctor" name="doctor" options={shareOpts} required/>
      <fieldset><legend>Allow access to</legend><div className="check-grid">{categories.map(([key,label]) => <label className="check" key={key}><input type="checkbox" name="category" value={key}/>{label}</label>)}</div></fieldset>
      <Field label="Access duration (days)" type="number" name="days" defaultValue="14" min="1" max="90" required/>
    </DialogForm>}
    {modal === 'reminder' && <DialogForm title="New reminder" close={close} label="Create reminder" onDone={change}
      onSave={(values: any) => {
        const at = dateTime(values.when);
        const local = new Date(at);
        const displayed = new Date(local.getTime() - local.getTimezoneOffset() * 60000).toISOString().slice(0,16);
        if (displayed !== values.when) throw new Error('That local time does not exist. Pick another time.');
        return api('/health/reminders', 'POST', {...values, when: at,
          timezone: Intl.DateTimeFormat().resolvedOptions().timeZone});
      }}>
      <Field label="Title" name="title" defaultValue={preset?.title} maxLength={200} required/>
      <Field label="Category" name="category" defaultValue={preset?.category} options={['checkup','lab','vaccination','wellness','appointment','refill','medicine','food','exercise']}/>
      <Field label="Repeat" name="repeat" options={[['once','Once'],['daily','Every day'],['weekly','Every week']]}/>
      <Field label="First date and time" name="when" type="datetime-local" min={nextMinute(clock)} required hint="Uses your device time zone. Repeating reminders stay at the same local time in that zone."/>
    </DialogForm>}
    {modal === 'reschedule' && <DialogForm title="Reschedule appointment" close={close} label="Save new time" onDone={change}
      onSave={(values: any) => api('/appointments/' + target.id + '/time', 'PATCH', {when: dateTime(values.when)})}>
      {target.doctor && <p className="muted">{target.demo_booking === 'automatic' ?
        'This test visit automatically confirms the new time.' :
        'Your doctor must confirm the new time before appointment reminders resume.'}</p>}
      <Field label="New date and time" name="when" type="datetime-local" min={nextMinute(clock)}
        defaultValue={nextMinute(target.when * 1000 - 60000)} required/>
    </DialogForm>}
    {modal === 'cancel' && <Confirm title="Cancel appointment?" close={close} onDone={change} label="Cancel appointment"
      onSave={() => api('/appointments/' + target.id, 'PATCH', {status:'cancelled'})}>This will mark the appointment as cancelled.</Confirm>}
    {modal === 'revoke' && <Confirm title="Revoke access?" close={close} onDone={change} label="Revoke access"
      onSave={() => api('/grants/' + target.id, 'DELETE')}>The doctor will lose access to this record category immediately.</Confirm>}
  </>;
}

function sharedSummary(item: any) {
  switch (item.kind) {
    case 'profile': return [item.birth && 'DOB ' + day(item.birth), item.height && item.height + ' cm', item.weight && item.weight + ' kg', item.allergies?.length && 'Allergies: ' + item.allergies.join(', '), item.lifestyle, item.health_goals].filter(Boolean).join(' · ');
    case 'lab': return item.value + ' ' + item.unit + ' · ' + day(item.day) + (item.low !== null ? ' · Printed range ' + item.low + '–' + item.high : '');
    case 'medicine': return item.dose + ' · ' + item.frequency + ' · ' + day(item.start) + ' to ' + day(item.end);
    case 'nutrition':
    case 'food': return (item.barcode ? item.amount + ' ' + item.unit : item.grams + ' g') + ' · ' + item.meal + ' · ' + day(item.day);
    default: return item.value + ' · ' + day(item.day);
  }
}

export function DoctorPortal({ page, go, user, change, run, version }: any) {
  const clock = useClock(Boolean(user.verified), 15000);
  const notices = useLoad(user.verified ? '/doctor/appointment-notices' : null, clock + version, true, true);
  const pendingCount = notices.error ? null : (notices.data?.pending ?? null);
  const queueStamp = notices.error ? null : notices.data?.queue_revision;
  const [queueRevision, setQueueRevision] = useState(0);
  useEffect(() => {
    if (queueStamp) setQueueRevision(n => n + 1);
  }, [queueStamp]);
  const professional = useLoad(page === 'profile' ? '/doctor/profile' : null, version);
  const visits = useLoad(user.verified && (page === 'overview' || page === 'appointments') ? '/appointments' : null,
    `${version}:${queueRevision}:${page}`, true, true);
  const shared = useLoad(user.verified && (page === 'patients' || page === 'overview') ? '/doctor/patients' : null, version);
  const prescriptions = useLoad(user.verified && page === 'prescriptions' ? '/doctor/prescriptions' : null, version);
  const [active, setActive] = useState<string | null>(null);
  const records = useLoad(user.verified && active && page === 'patients' ? '/doctor/patients/' + active : null, version);
  const [modal, setModal] = useState('');
  const [target, setTarget] = useState<any>(null);
  const notice = pendingCount > 0 && <Alert><strong>{pendingCount} appointment {pendingCount === 1 ? 'request' : 'requests'} awaiting your decision</strong>
    {page !== 'appointments' && <p><button type="button" className="button secondary small" onClick={() => go('appointments')}>Review requests</button></p>}
  </Alert>;
  const decideButtons = (item: any) => item.status === 'requested' && <>
    <button type="button" className="button primary small" disabled={item.when * 1000 <= clock}
      title={item.when * 1000 <= clock ? 'This appointment time has passed. Decline it and request a new booking.' : undefined}
      onClick={() => run('/appointments/' + item.id, 'PATCH', {status:'approved'}, 'Appointment approved')}>
      {item.when * 1000 <= clock ? 'Time passed' : 'Approve'}
    </button>
    <button type="button" className="button secondary small"
      onClick={() => run('/appointments/' + item.id, 'PATCH', {status:'declined'}, 'Appointment declined')}>Decline</button>
  </>;
  if (page === 'profile') return <><PageHead title="Professional profile" description="Your clinician account and verification status."/>{notice}<Card title={user.name}>
    <Row Icon={UserRound} title={user.email} note="Account email"/><Row Icon={ShieldCheck} title="Clinical verification"><Pill value={user.verified ? 'verified' : 'pending'}/></Row>
    <State state={professional}>{(data: any) => <Row Icon={ClipboardPlus} title="Professional registration" note={data.registration || "No number on file"}/>}</State>
    <Row Icon={LockKeyhole} title="Authenticator" note="Two-factor authentication is enabled."/>
    <Row Icon={ClipboardPlus} title="Application reference" note={user.id}/>
  </Card><EmailVerification email={user.email} verified={user.email_verified} onVerified={change}/></>;
  if (!user.verified) return <><PageHead title="Verification pending" description="A reviewer will check your council registration and identity."/><EmailVerification email={user.email} verified={user.email_verified} onVerified={change}/>
    <Card title="Application reference" note="Share this reference only with WellNexa’s reviewer."><code>{user.id}</code>
      <div className="top-gap"><button className="button secondary" onClick={change}>Refresh status</button></div></Card></>;
  return <>
    {notice}
    {page === 'overview' && <><PageHead title={'Welcome, ' + user.name} description="Review appointment requests and manage patient care."/>
      <div className="grid columns"><Card title="Appointment requests" action={<button className="button secondary small" onClick={() => go('appointments')}>See appointments</button>}>
        <State state={visits}>{(items: any[]) => {
          const requests = items.filter(i => i.status === 'requested' && i.when * 1000 > clock);
          return requests.length ? requests.map(item => <AppointmentRow item={item} role="doctor" key={item.id}>{decideButtons(item)}</AppointmentRow>) : <Empty Icon={CalendarDays}>No appointments awaiting review.</Empty>;
        }}</State></Card><Card title="Patients sharing records" action={<button className="button secondary small" onClick={() => go('patients')}>Open patients</button>}>
        <State state={shared}>{(items: any[]) => items.length ? items.map(item => <Row key={item.id} Icon={UserRound} title={item.name} note={item.categories.map(title).join(', ')}/>) :
          <Empty Icon={UserRound}>Patients appear here when they grant access.</Empty>}</State></Card></div></>}
    {page === 'appointments' && <><PageHead title="Appointments" description="Approve requests, complete visits and issue prescriptions."/>
      <Card title="Appointment queue"><State state={visits}>{(items: any[]) => items.length ?
        [...items].sort((a, b) => Number(b.status === 'requested' && b.when * 1000 > clock) -
          Number(a.status === 'requested' && a.when * 1000 > clock) || a.when - b.when)
          .map(item => <AppointmentRow item={item} role="doctor" key={item.id}>
        {decideButtons(item)}
        {['approved','completed'].includes(item.status) && <button className="button primary small" onClick={() => { setTarget(item); setModal('prescribe'); }}>Issue prescription</button>}
        {item.status === 'approved' && <>{item.when * 1000 <= Date.now() && <button className="button secondary small" onClick={() => run('/appointments/' + item.id, 'PATCH', {status:'completed'}, 'Appointment completed')}>Complete</button>}<button className="button secondary small" onClick={() => { setTarget(item); setModal('cancel'); }}>Cancel</button></>}
      </AppointmentRow>) : <Empty Icon={CalendarDays}>You don’t have any appointments yet.</Empty>}</State></Card></>}
    {page === 'patients' && <><PageHead title="Shared patients" description="View records patients have explicitly shared with you."/>
      <div className="grid columns doctor-records"><Card title="Patients">
        <State state={shared}>{(items: any[]) => items.length ? items.map(item => <Row key={item.id} Icon={UserRound} title={item.name} note={item.categories.map(title).join(', ')}>
          <button className={'button small ' + (active === item.id ? 'primary' : 'secondary')} onClick={() => setActive(item.id)}>Open records</button></Row>) : <Empty Icon={UserRound}>No patients have shared records yet.</Empty>}</State>
      </Card><Card title="Shared records">
        {!active ? <Empty Icon={LockKeyhole}>Select a patient to view available records.</Empty> : <State state={records}>{(record: any) => <>
          {Object.entries(record).filter(([key]) => key !== 'notes').map(([key,value]: any) => <div key={key} className="subsection">
            <h3>{categories.find(c => c[0] === key)?.[1] || title(key)}</h3>
            {value.length ? value.map((item: any) => <Row key={item.id} Icon={FileText} title={item.name || item.metric || item.food || 'Health profile'} note={sharedSummary(item)}>
              <button className="button secondary small" onClick={() => { setTarget({category: key, record: item.id}); setModal('note'); }}>Add note</button>
            </Row>) : <p className="muted">No records in this category.</p>}
          </div>)}
          {record.notes.length > 0 && <div className="subsection"><h3>Your notes</h3>{record.notes.map((item: any) => <Row Icon={ClipboardPlus} key={item.id} title={title(item.category)} note={item.body}/>)}</div>}
        </>}</State>}
      </Card></div></>}
    {page === 'prescriptions' && <><PageHead title="Issued prescriptions" description="Review the prescriptions you authored through WellNexa."/>
      <Card title="Prescriptions"><State state={prescriptions}>{(items: any[]) => items.length ? items.map(item => <Row Icon={PillIcon} key={item.id} title={item.medicines.map((d: any) => d.name).join(', ')}
        note={item.patient_name + " · " + when(item.created) + (item.instructions ? ' · ' + item.instructions : '')}><button className="button secondary small" onClick={() => {setTarget(item);setModal('view');}}>View details</button></Row>) :
        <Empty Icon={PillIcon} action={<button className="button secondary" onClick={() => go('appointments')}>Open appointments</button>}>You haven’t issued any prescriptions.</Empty>}</State></Card></>}
    {modal === 'prescribe' && <DialogForm title={'Prescription for ' + target.patient_name} close={() => setModal('')} label="Issue prescription" onDone={change}
      onSave={(values: any) => api('/appointments/' + target.id + '/prescriptions', 'POST', prescriptionInput(values))}>
      <PrescriptionFields/>
    </DialogForm>}
    {modal === 'note' && <DialogForm title="Add a clinical note" close={() => setModal('')} label="Share note with patient" onDone={change}
      onSave={(values: any) => api('/doctor/patients/' + active + '/notes', 'POST', {...target, ...values})}>
      <Field label="Clinical note" name="body" area required/>
    </DialogForm>}
    {modal === 'cancel' && <Confirm title="Cancel this visit?" label="Cancel appointment" close={() => setModal('')} onDone={change}
      onSave={() => api('/appointments/' + target.id, 'PATCH', {status:'cancelled'})}>The patient will see the updated status in their portal.</Confirm>}
    {modal === 'view' && <Modal title="Issued prescription" close={() => setModal('')}>
      {target.medicines.map((m: any, i: number) => <Row key={i} Icon={PillIcon} title={m.name} note={[m.dose,m.frequency,m.duration].join(' · ')}/>)}
      {target.instructions && <p>{target.instructions}</p>}
    </Modal>}
  </>;
}

export function AdminPortal({ page, change, run, version }: any) {
  const users = useLoad(page === 'verifications' || page === 'users' ? '/admin/users' : null, version);
  const activity = useLoad(page === 'users' ? '/admin/account-activity' : null, version);
  const audit = useLoad(page === 'audit' ? '/admin/audit' : null, version);
  const knowledge = useLoad(page === 'knowledge' ? '/admin/knowledge' : null, version);
  const [modal, setModal] = useState('');
  const [target, setTarget] = useState<any>(null);
  const heading: any = {verifications:['Doctor verifications','Review registration credentials before granting clinical access.'],
    users:['User management','Manage eligible account roles and review verification status.'],
    audit:['Audit log','Review system activity without reading patient health content.'],
    knowledge:['Knowledge sources','Curate the reviewed material used by the health assistant.']};
  return <><PageHead title={heading[page][0]} description={heading[page][1]}>{page === 'knowledge' && <Add onClick={() => setModal('source')}>Add source</Add>}</PageHead>
    {page === 'users' && <Card title="Account activity"
      note="Rolling 7-day activity. Sign-ins exclude signup sessions, refreshes, and demo shortcuts.">
      <State state={activity}>{(counts: {current_accounts:number; registrations:number; sign_ins:number; signed_in_users:number}) => <>
        <Row Icon={UserRound} title="Current accounts" note={counts.current_accounts.toLocaleString()}/>
        <Row Icon={ClipboardPlus} title="Registrations in the last 7 days" note={counts.registrations.toLocaleString()}/>
        <Row Icon={LockKeyhole} title="Successful sign-ins in the last 7 days" note={counts.sign_ins.toLocaleString()}/>
        <Row Icon={Clock3} title="Distinct accounts that signed in" note={counts.signed_in_users.toLocaleString()}/>
      </>}</State></Card>}
    {['users','verifications'].includes(page) && <Card title={page === 'verifications' ? 'Verification queue' : 'Accounts'}>
      <State state={users}>{(items: any[]) => {
        const shown = page === 'verifications' ? items.filter(item => item.role === 'doctor' && !item.verified) : items;
        return shown.length ? shown.map(item => <Row key={item.id} Icon={UserRound} title={item.name} note={item.email + (item.registration ? ' · ' + item.registration : '')}>
          <Pill value={item.role === 'doctor' ? (item.verified ? 'verified' : 'pending') : item.role}/>
          {item.role === 'doctor' && !item.verified && <button className="button primary small" onClick={() => { setTarget(item); setModal('approve'); }}>Verify doctor</button>}
          {page === 'users' && item.role !== 'doctor' && <button className="button secondary small" onClick={() => { setTarget(item); setModal('role'); }}>Change role</button>}
        </Row>) : <Empty Icon={ShieldCheck}>There are no pending registrations.</Empty>;
      }}</State></Card>}
    {page === 'audit' && <Card title="Recent activity"><State state={audit}>{(items: any[]) => items.length ? items.map(item => <Row key={item.id} Icon={Clock3}
      title={title(item.action) + ' · ' + title(item.category)} note={when(item.time) + ' · Actor ' + (item.actor || 'anonymous') + (item.subject && item.subject !== item.actor ? ' · Subject ' + item.subject : '')}/>) :
      <Empty Icon={Clock3}>No activity recorded yet.</Empty>}</State></Card>}
    {page === 'knowledge' && <Card title="Reviewed sources"><State state={knowledge}>{(items: any[]) => items.length ? items.map(item => <Row key={item.id} Icon={FileText}
      title={<a href={item.url} target="_blank" rel="noreferrer">{item.title}</a>} note={item.publisher + ' · Approved by ' + item.approver}>
      <button className="button secondary small" onClick={() => {setTarget(item);setModal('remove');}}>Remove</button></Row>) : <Empty Icon={FileText}>No sources have been added.</Empty>}</State></Card>}
    {modal === 'source' && <DialogForm title="Add reviewed source" label="Approve source" close={() => setModal('')} onDone={change} onSave={(values: any) => api('/admin/knowledge','POST',values)}>
      <Field label="Title" name="title" required maxLength={200}/><Field label="Publisher" name="publisher" required maxLength={200}/>
      <Field label="Source URL" name="url" type="url" required/><Field label="Licence or permission" name="license" required maxLength={200}/>
      <Field label="Reviewed summary" name="summary" area minLength={30} required/><p className="muted">Use a reputable public health source, and confirm this summary accurately reflects it.</p>
    </DialogForm>}
    {modal === 'approve' && <Confirm title={'Verify ' + target.name + '?'} label="Verify doctor" close={() => setModal('')} onDone={change}
      onSave={() => api('/admin/users/' + target.id + '/approve','POST')}>Confirm that you checked the clinician’s registration with the relevant authority.</Confirm>}
    {modal === 'role' && <DialogForm title={'Change role for ' + target.name} label="Change role" close={() => setModal('')} onDone={change}
      onSave={(values: any) => api('/admin/users/' + target.id + '/role','PATCH',values)}><Field label="Role" name="role" options={['patient','admin']} defaultValue={target.role}/></DialogForm>}
    {modal === 'remove' && <Confirm title="Remove knowledge source?" label="Remove source" close={() => setModal('')} onDone={change}
      onSave={() => api('/admin/knowledge/' + target.id,'DELETE')}>The assistant will no longer retrieve this source for new questions.</Confirm>}
  </>;
}
