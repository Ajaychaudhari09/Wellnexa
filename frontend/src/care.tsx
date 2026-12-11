'use client';
import { HealthLoading } from './health-loading';
import React, { useEffect, useState } from 'react';
import { EmailVerification } from './account';
import { CatalogNameField } from './catalog-name-field';
import { Bell, CalendarDays, ClipboardPlus, Clock3, FileText, HeartHandshake, LockKeyhole, Pill as PillIcon, ShieldCheck, Stethoscope, UserRound } from 'lucide-react';
import { Add, Alert, api, AppointmentRow, Card, Confirm, DialogForm, Field, Empty, Form, Modal, PageHead, Pill, Row, State, day, title, useLoad, when } from './ui';

const categories = [['profile', 'Health profile'], ['labs', 'Lab results'], ['medicines', 'Medicine list'],
  ['vitals', 'Vital readings'], ['fitness', 'Fitness logs'], ['nutrition', 'Nutrition logs']];
const placeholder = ['', 'Select a verified doctor'];

export function PrescriptionFields() {
  const [lines, setLines] = useState(1);
  return <><div className="prescription-fields">{Array.from({length: lines}, (_, i) => <fieldset key={i}>
    <legend>Medicine {i + 1}</legend><div className="form-grid">
      <CatalogNameField kind="medicine" label="Medicine name" name={'name' + i} required maxLength={200}/>
      <Field label="Dose as written" name={'dose' + i} required maxLength={200}/>
      <Field label="Frequency" name={'frequency' + i} required maxLength={200}/>
      <Field label="Duration (if written)" name={'duration' + i} maxLength={200}/>
    </div></fieldset>)}</div>
    {lines < 24 && <button type="button" className="button secondary" onClick={() => setLines(lines + 1)}>Add another medicine</button>}
    <Field label="Additional instructions" name="instructions" area/></>;
}

export function prescriptionInput(values: any, document?: string) {
  const medicines = [];
  for (let i = 0; values['name' + i]; i++) {
    medicines.push({name: values['name' + i], dose: values['dose' + i], frequency: values['frequency' + i], duration: values['duration' + i] || ''});
  }
  return {medicines, instructions: values.instructions || '', ...(document ? {document} : {})};
}

function dateTime(value: string, futureOnly = true) {
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) throw new Error('Choose a valid date and time.');
  if (futureOnly && date.getTime() <= Date.now()) throw new Error('Choose a future date and time.');
  const wall = new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0,16);
  if (wall !== value) throw new Error('That local time does not exist. Pick another time.');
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

function localMinute(value: Date) {
  return new Date(value.getTime() - value.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

function nextMinute(now: number) {
  return localMinute(new Date(Math.floor(now / 60000) * 60000 + 60000));
}

function SlotPicker({ doctor, visit, version, tz }: {doctor: string; visit?: string; version: number; tz?: string}) {
  const clock = useClock(true, 15000);
  const [date, setDate] = useState('');
  const [slotValue, setSlotValue] = useState('');
  const [retry, setRetry] = useState(0);
  const slots = useLoad(doctor ? '/doctors/' + encodeURIComponent(doctor) + '/slots' +
    (visit ? '?reschedule_id=' + encodeURIComponent(visit) : '') : null, version + retry, false, true);
  if (!doctor) return null;
  const zone = tz || Intl.DateTimeFormat().resolvedOptions().timeZone;
  const formatDay = new Intl.DateTimeFormat('sv-SE', {year:'numeric', month:'2-digit', day:'2-digit', timeZone:zone});
  const formatChip = new Intl.DateTimeFormat('en-IN', {weekday:'short', day:'numeric', month:'short', timeZone:zone});
  const formatTime = new Intl.DateTimeFormat('en-IN', {hour:'numeric', minute:'2-digit', timeZone:zone, timeZoneName:'shortOffset'});
  const formatShortTime = new Intl.DateTimeFormat('en-IN', {hour:'numeric', minute:'2-digit', timeZone:zone});
  return <>
    {slots.error && <button type="button" className="button secondary small" onClick={() => setRetry(n => n + 1)}>Reload available times</button>}
    <State state={slots}>{({slots: values}: {slots: number[]}) => {
      const grouped = new Map<string,number[]>();
      for (const slot of values.filter(slot => slot * 1000 > clock)) {
        const key = formatDay.format(slot * 1000);
        grouped.set(key, [...(grouped.get(key) || []), slot]);
      }
      const selected = grouped.has(date) ? date : '';
      const daySlots = grouped.get(selected) || [];
      const activeSlot = daySlots.some(s => String(s) === slotValue) ? slotValue : '';
      if (!grouped.size) return <p role="status">{visit ? 'This doctor has no other open times right now.' : 'This doctor has no open times. Choose another doctor or check back later.'}</p>;
      return <fieldset className="booking-schedule">
        <legend>Appointment time</legend>
        <div className="booking-schedule-step">
          <Field label="Available date" name="bookingDate" value={selected} required
            onChange={(event: React.ChangeEvent<HTMLSelectElement>) => { setDate(event.target.value); setSlotValue(''); }}
            options={ [['', 'Choose a date'], ...Array.from(grouped.keys()).map(key => [key, day(key)])]}/>
          <div className="calendar-strip" role="group" aria-label="Quick calendar dates">
            {Array.from(grouped.keys()).slice(0, 7).map(key => {
              const label = formatChip.format(grouped.get(key)![0] * 1000);
              return <button key={key} type="button" className={'calendar-day' + (selected === key ? ' selected' : '')}
                aria-pressed={selected === key} onClick={() => { setDate(key); setSlotValue(''); }}>{label}</button>;
            })}
          </div>
        </div>
        <div className="booking-schedule-step">
          <Field key={selected} label="Available time" name="slot" value={activeSlot} required disabled={!selected}
            onChange={(event: React.ChangeEvent<HTMLSelectElement>) => setSlotValue(event.target.value)}
            hint={'30-minute visit · ' + zone} options={ [['', 'Choose a time'], ...daySlots.map(slot =>
              [String(slot), formatTime.format(slot * 1000)])]}/>
          {daySlots.length > 0 && <div className="slot-pills" role="group" aria-label="Quick time slots">
            {daySlots.slice(0, 12).map(slot => {
              const str = String(slot);
              return <button key={str} type="button" className={'slot-pill' + (activeSlot === str ? ' selected' : '')}
                aria-pressed={activeSlot === str} onClick={() => setSlotValue(str)}>{formatShortTime.format(slot * 1000)}</button>;
            })}
          </div>}
        </div>
      </fieldset>;
    }}</State>
  </>;
}

function bookingTime(value: string) {
  if (!/^\d+$/.test(value || '') || Number(value) * 1000 <= Date.now()) throw new Error('Choose an available date and time.');
  return new Date(Number(value) * 1000).toISOString();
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
  const [reminderRepeat, setReminderRepeat] = useState('once');
  const openReminder = () => {setPreset(null);setReminderRepeat('once');setModal('reminder');};
  const [target, setTarget] = useState<any>(null);
  const [selectedDoctor, setSelectedDoctor] = useState('');
  const section = reminderOnly ? 'reminders' : tab;
  const clock = useClock(section === 'appointments' || modal === 'reminder', 15000);
  const [directoryVersion, retryDirectory] = useState(0);
  const [doctorQuery, setDoctorQuery] = useState('');
  const doctors = useLoad(section !== 'reminders' ? '/doctors' : null, `${version}:${directoryVersion}`, true, true);
  const grants = useLoad(section === 'sharing' ? '/grants' : null, version, true);
  const access = useLoad(section === 'sharing' ? '/access' : null, version, true);
  const [preferencesRetry, retryPreferences] = useState(0);
  const reminderPreferences = useLoad(section === 'reminders' ? '/health/reminder-preferences' : null, version + preferencesRetry, true, true);
  const tz = info.profile.timezone;
  const schedules = (info.rows || []).filter((item: any) => item.kind === "reminder" && ["daily", "weekly"].includes(item.repeat));
  const close = () => setModal('');
  const directory = doctors.error ? [] : (doctors.data || []);
  const shareDirectory = directory.filter((d: any) => !['automatic', 'simulation'].includes(d.demo_booking));
  const bookableDoctors = directory.filter((d: any) => d.next_available);
  const hasDoctors = bookableDoctors.length > 0;
  const search = doctorQuery.trim().toLowerCase();
  const visibleDoctors = search ? directory.filter((d: any) =>
    [d.name, d.specialty].some(value => String(value || '').toLowerCase().includes(search))) : directory;
  const showsDemo = directory.some((d: any) => d.demo_booking);
  const doctorLabel = (d: any) => d.demo_booking === 'simulation' ? d.name + ' (simulated, no care)' :
    d.demo_booking === 'automatic' ? d.name + ' (auto-confirm)' :
    d.demo_booking === 'manual' ? d.name + ' (demo, manual)' : d.name;
  const opts = [showsDemo ? ['', 'Select a doctor'] : placeholder, ...bookableDoctors.map((d: any) => [d.id, doctorLabel(d)])];
  const shareOpts = [placeholder, ...shareDirectory.map((d: any) => [d.id, doctorLabel(d)])];
  const book = (id = '') => { if (!id && !bookableDoctors.some((d: any) => d.next_available * 1000 > Date.now())) retryDirectory(n => n + 1); setSelectedDoctor(id); setModal('book'); };
  const externalBooking = modal === 'outside';
  const simulatedBooking = !externalBooking && directory.find((d: any) => d.id === selectedDoctor)?.demo_booking === 'simulation';
  const simulatedReschedule = target?.demo_booking === 'simulation';
  const appointmentAction = 'Book appointment';
  return <>
    <PageHead title={reminderOnly ? 'Reminders' : 'Doctors & visits'} description={reminderOnly ? 'Manage reminders for the things you want to stay on top of.' : 'Book appointments, connect with doctors and manage what you share.'}>
      {section === 'appointments' && <><button type="button" className="button secondary" onClick={() => setModal('outside')}>Log outside visit</button><Add onClick={() => book()}>{appointmentAction}</Add></>}
      {section === 'sharing' && shareDirectory.length > 0 && <Add onClick={() => setModal('share')}>Share records</Add>}
      {section === 'reminders' && <Add onClick={openReminder}>New reminder</Add>}
    </PageHead>
    {!reminderOnly && <div className="tabs" aria-label="Care sections">{[['appointments','Appointments'], ['sharing','Record sharing']].map(([key,label]) => <button key={key} className={tab === key ? 'selected' : ''} onClick={() => setTab(key)} aria-pressed={tab === key}>{label}</button>)}</div>}
    {section === 'appointments' && <section className="alert" aria-label="Emergency help">
      <ShieldCheck size={18} aria-hidden="true"/><div><strong>Emergency help is available 24/7</strong>
        <p>In India, call <a href="tel:112">112</a> for emergency services. Don’t wait for a booking. WellNexa doesn’t provide emergency care.</p>
      </div></section>}
    {section === 'appointments' && <div className="grid columns">
      <Card title="Your appointments" note="Clinicians confirm requests before appointment reminders start. External visits are personal logs, not bookings.">
        {info.appointments.length ? info.appointments.map((item: any) => <AppointmentRow key={item.id} item={item} tz={tz}>
          {item.demo_booking && <Pill value={item.demo_booking === 'simulation' ? "Simulation only" : "Demo only"}/>}
          {item.status === 'requested' && item.when * 1000 > clock && <span className="muted">Awaiting doctor confirmation</span>}
          {item.status === 'requested' && item.when * 1000 <= clock && <span className="muted">Request expired</span>}
          {['requested','approved','scheduled'].includes(item.status) && <>
            {item.when * 1000 > clock && <button className="button small secondary" onClick={() => { setTarget(item); setModal('reschedule'); }}>Reschedule</button>}
            <button className="button small secondary" onClick={() => { setTarget(item); setModal('cancel'); }}>Cancel</button>
          </>}
          {item.status === 'scheduled' && item.when * 1000 < Date.now() && <button className="button small secondary" onClick={() => run('/appointments/' + item.id, 'PATCH', {status:'completed'}, 'Appointment completed')}>Mark complete</button>}
        </AppointmentRow>) : <Empty Icon={CalendarDays} action={<button className="button secondary" onClick={() => book()}>{appointmentAction}</button>}>You don’t have any appointments yet.</Empty>}
      </Card>
      <Card title="Available doctors" note={showsDemo ? "Demo clinic hours: Monday–Saturday, 9 am–5 pm India time. Simulated doctors cannot provide care." : "Only verified doctors can publish booking availability."}>
        {!!directory.length && <Field label="Find a doctor" type="search" value={doctorQuery}
          placeholder="Name or specialty" maxLength={100}
          onChange={(event: React.ChangeEvent<HTMLInputElement>) => setDoctorQuery(event.target.value)}/>}
        {doctors.error && <button type="button" className="button secondary small" onClick={() => retryDirectory(n => n + 1)}>Retry doctor list</button>}
        <State state={doctors}>{() => visibleDoctors.length ? visibleDoctors.map((d: any) => <Row key={d.id} Icon={Stethoscope} title={d.name}
          note={d.demo_booking === 'simulation' ? d.specialty + " · Simulation only; no medical care" :
            d.demo_booking === 'automatic' ? "Demo only · automatically confirms test bookings" :
            d.demo_booking === 'manual' ? [d.specialty, "Demo only · choose this profile to confirm"].filter(Boolean).join(" · ") : "Verified clinician"}>
          {d.next_available ? <button type="button" className="button secondary small" onClick={() => book(d.id)}>See times</button> : <Pill value="No open times"/>}</Row>)
          : search ? <Empty Icon={Stethoscope} action={<button type="button" className="button secondary small" onClick={() => setDoctorQuery('')}>Clear search</button>}>No doctors match that search.</Empty>
          : <Empty Icon={Stethoscope}>No verified doctors are listed yet. Logging an outside visit does not book it.</Empty>}</State>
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
        {!shareDirectory.length && (doctors.pending ? <HealthLoading message="Loading verified doctors…"/> :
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
    {(modal === 'book' || externalBooking) && <DialogForm title={externalBooking ? "Log an outside visit" : "Book an appointment"} close={close}
      label={externalBooking ? 'Save personal reminder' : simulatedBooking ? 'Book simulated visit' : 'Request appointment'} onDone={change}
      onSave={async (values: any) => {
        try {
          return await api('/appointments', 'POST', {doctor: externalBooking ? null : values.doctor,
            external: externalBooking ? values.external : null,
            when: externalBooking ? dateTime(values.when) : bookingTime(values.slot),
            reason: simulatedBooking ? '' : values.reason,
            ...(simulatedBooking ? {simulation_acknowledged: values.simulationAcknowledged === 'yes'} : {})});
        } catch (error) {
          retryDirectory(n => n + 1);
          throw error;
        }
      }}>
      {externalBooking ? <>
        <p className="muted">This does not contact or book a clinic. Use it for a visit you arranged elsewhere.</p>
        <Field label="Clinician or clinic name" name="external" required maxLength={200}/>
        <Field label="Date and time" name="when" type="datetime-local" min={nextMinute(clock)} required hint="Uses your device time zone."/>
      </> : <>
        {!hasDoctors && (doctors.pending ? <HealthLoading message="Loading doctor availability…"/> : <p role="status">{doctors.error ? 'The doctor list could not load.' : 'No doctors have open slots right now.'}</p>)}
        {bookableDoctors.length > 0 && <div className="doctor-picker-grid" role="group" aria-label="Quick doctor selection">
          {bookableDoctors.map((d: any) => {
            const active = selectedDoctor === d.id;
            const initials = d.name.replace(/^Dr\.\s*/i, '').split(/\s+/).slice(0, 2).map((p: string) => p[0]).join('').toUpperCase();
            return <button key={d.id} type="button" className={'doctor-picker-card' + (active ? ' selected' : '')}
              aria-pressed={active} onClick={() => setSelectedDoctor(d.id)}>
              <span className="doctor-picker-avatar" aria-hidden="true">{initials}</span>
              <span className="doctor-picker-info">
                <strong>{d.name}</strong>
                <small>{[d.specialty || 'Clinician', d.demo_booking === 'simulation' ? 'Simulation' : d.demo_booking === 'automatic' ? 'Auto-confirm' : d.demo_booking === 'manual' ? 'Manual approval' : 'Verified'].join(' · ')}</small>
              </span>
            </button>;
          })}
        </div>}
        <Field label="Doctor" name="doctor" options={opts} value={selectedDoctor}
          onChange={(e: any) => setSelectedDoctor(e.target.value)} required/>
        <SlotPicker key={selectedDoctor} doctor={selectedDoctor} version={version + directoryVersion} tz={tz}/>
        {simulatedBooking ? <>
          <Alert>This is a test booking. It confirms automatically, but no clinician is contacted and no medical care is booked. Do not enter health information.</Alert>
          <label className="check"><input type="checkbox" name="simulationAcknowledged" value="yes" required/>I understand this is a simulation only.</label>
        </> : selectedDoctor && <p className="muted">{directory.find((d: any) => d.id === selectedDoctor)?.demo_booking === 'automatic' ?
          'This test visit confirms automatically.' : 'Your doctor must approve the request.'}</p>}
      </>}
      {!simulatedBooking && <Field label="Reason for visit" name="reason" area/>}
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
        const at = dateTime(values.when, values.repeat === 'once');
        return api('/health/reminders', 'POST', {...values, when: at,
          timezone: Intl.DateTimeFormat().resolvedOptions().timeZone});
      }}>
      <Field label="Title" name="title" defaultValue={preset?.title} maxLength={200} required/>
      <Field label="Category" name="category" defaultValue={preset?.category} options={['checkup','lab','vaccination','wellness','appointment','refill','medicine','food','exercise']}/>
      <Field label="Repeat" name="repeat" value={reminderRepeat} onChange={(e: any) => setReminderRepeat(e.target.value)}
        options={[['once','Once'],['daily','Every day'],['weekly','Every week']]}/>
      <Field label="First date and time" name="when" type="datetime-local"
        min={reminderRepeat === 'once' ? nextMinute(clock) : localMinute(new Date(clock)).slice(0, 10) + 'T00:00'} required
        hint={reminderRepeat === 'once' ? 'Choose a future time in your device time zone.' :
          'Uses your device time zone. If today’s time has passed, your reminder starts at the next occurrence.'}/>
    </DialogForm>}
    {modal === 'reschedule' && <DialogForm title="Reschedule appointment" close={close} label="Save new time" onDone={change}
      onSave={async (values: any) => {
        try {
          return await api('/appointments/' + target.id + '/time', 'PATCH', {when: target.doctor || simulatedReschedule ? bookingTime(values.slot) : dateTime(values.when)});
        } catch (error) {
          retryDirectory(n => n + 1);
          throw error;
        }
      }}>
      {(target.doctor || simulatedReschedule) && <p className="muted">{simulatedReschedule || target.demo_booking === 'automatic' ?
        'This test visit automatically confirms the new time.' :
        'Your doctor must confirm the new time before appointment reminders resume.'}</p>}
      {target.doctor || simulatedReschedule ? <SlotPicker doctor={target.doctor || target.simulation_profile} visit={target.id} version={version + directoryVersion} tz={tz}/> :
        <Field label="New date and time" name="when" type="datetime-local" min={nextMinute(clock)}
          defaultValue={nextMinute(target.when * 1000 - 60000)} required/>}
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
  const availability = useLoad(user.verified && page === 'appointments' ? '/doctor/availability' : null, version, true);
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
      <Card title="Booking availability" note="Publish 30-minute slots patients can request. Removing a slot does not cancel existing visits.">
        <State state={availability}>{(data: any) => data.simulated ? <p className="muted">Classroom clinic hours: Monday–Saturday, 9 am–5 pm India time.</p> : <>
          <Form label="Publish time" onDone={change} onSave={(v: any) => api('/doctor/availability', 'POST', {when: dateTime(v.when)})}>
            <Field label="Open slot starts" name="when" type="datetime-local" min={nextMinute(clock)} required hint={'Your device time zone: ' + Intl.DateTimeFormat().resolvedOptions().timeZone + '. Publish up to 30 days ahead.'}/>
          </Form>
          {data.slots.map((slot: number) => <Row key={slot} Icon={CalendarDays} title={when(slot)}>
            <button type="button" className="button secondary small" onClick={() => run('/doctor/availability/' + slot, 'DELETE', undefined, 'Slot removed')}>Remove time</button>
          </Row>)}
        </>}</State>
      </Card>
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

// Legacy local entry. The active Next.js workspace loads this only when local admin is enabled.
export { AdminPortal } from './local-admin';
