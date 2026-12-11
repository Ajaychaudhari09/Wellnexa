'use client';

import { HealthLoading } from './health-loading';
import { useEffect, useState } from 'react';
import { ClipboardList, Download, LockKeyhole, ShieldCheck, UserRound } from 'lucide-react';
import { EmailVerification, Mfa } from './account';
import { adultBmi } from './adult-bmi.mjs';
import { Alert, api, Card, DialogForm, downloadAccountExport, Field, list, Modal, number, PageHead, Row, State, useLoad } from './ui';

const ACTIVITY_LABELS = [['sedentary','Mostly sitting'], ['light','Lightly active'], ['moderate','Moderately active'], ['active','Very active']];
const DIET_LABELS = [['omnivore','No dietary preference'], ['vegetarian','Vegetarian'], ['vegan','Vegan']];

function BmiCalculator({p, age}: {p: any; age?: number | null}) {
  const [height, setHeight] = useState(String(p.height ?? ''));
  const [weight, setWeight] = useState(String(p.weight ?? ''));
  const [adult, setAdult] = useState(false);
  const eligible = age == null ? adult : age >= 18;
  const bmi = eligible ? adultBmi(height, weight) : null;
  return <Card title="Adult BMI calculator" note="Try a calculation without changing your saved measurements.">
    {age != null && age < 18 ? <p className="muted">Adult BMI is not intended for anyone under 18.</p> : <div className="form top-gap">
      {age == null && <label className="check"><input type="checkbox" checked={adult} onChange={e => setAdult(e.target.checked)}/>I am 18 or older</label>}
      {eligible && <>
        <div className="form-grid">
          <Field label="Calculator height (cm)" inputMode="decimal" type="number" min="40" max="260" step=".1" value={height} onChange={(e: React.ChangeEvent<HTMLInputElement>) => setHeight(e.target.value)}/>
          <Field label="Calculator weight (kg)" inputMode="decimal" type="number" min="2" max="500" step=".1" value={weight} onChange={(e: React.ChangeEvent<HTMLInputElement>) => setWeight(e.target.value)}/>
        </div>
        <output aria-live="polite" className="muted">{bmi === null ? 'Enter height in cm and weight in kg within the shown limits.' : <><strong>BMI {bmi}</strong> kg/m²</>}</output>
      </>}
    </div>}
    <p className="muted">BMI is a screening estimate, not a diagnosis or a measure of body fat. General adult bands do not mean the same risk for everyone. <a href="https://www.nhs.uk/health-assessment-tools/calculate-your-body-mass-index/" target="_blank" rel="noreferrer">NHS BMI guidance</a>.</p>
  </Card>;
}

export function PatientSettings({ info, user, setUser, change, signedOut }: any) {
  const [tab, setTab] = useState('profile');
  const [modal, setModal] = useState('');
  const [exportBusy, setExportBusy] = useState(false);
  const [exportError, setExportError] = useState('');
  const [sessionsVersion, setSessionsVersion] = useState(0);
  const [sessionBusy, setSessionBusy] = useState(false);
  const [sessionMessage, setSessionMessage] = useState('');
  const sessions = useLoad(tab === 'security' ? '/account/sessions' : null, sessionsVersion, true);
  async function exportData(format: 'json' | 'pdf') {
    setExportError('');
    setExportBusy(true);
    try { await downloadAccountExport(format); }
    catch (e) { setExportError((e as Error).message); }
    finally { setExportBusy(false); }
  }
  const [consent, setConsent] = useState<any>(null);
  const [consentMsg, setConsentMsg] = useState('');
  const [consentError, setConsentError] = useState('');
  const [consentBusy, setConsentBusy] = useState(false);
  async function loadConsent() {
    setConsentError(''); setConsentBusy(true);
    try { setConsent(await api('/health/consent')); }
    catch (error) { setConsentError((error as Error).message); }
    finally { setConsentBusy(false); }
  }
  useEffect(() => {
    if (tab === 'data' && !consent) void loadConsent();
  // Load on the first visit, or when re-entering after a failed request.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab]);
  const p = info.profile;
  const close = () => setModal('');
  const deviceTz = Intl.DateTimeFormat().resolvedOptions().timeZone;
  return <><PageHead title="Profile & settings" description="Manage your health profile, account security, and who can use your data."/>
    <div className="tabs">{[['profile','Health profile'],['security','Security'],['data','Data & privacy']].map(([key,label]) => <button key={key} className={key===tab ? 'selected' : ''} aria-pressed={key===tab} onClick={() => setTab(key)}>{label}</button>)}</div>
    {tab === 'profile' && <div className="grid columns"><Card title="Personal information" action={<button className="button primary small" onClick={() => setModal('profile')}>Edit health profile</button>}>
      <Row Icon={UserRound} title={user.name} note={user.email}/>
      <Row Icon={ClipboardList} title="Recorded allergies" note={p.allergies?.length ? p.allergies.join(', ') : 'No allergies recorded'}/>
      <Row Icon={ClipboardList} title="Health goals" note={p.health_goals || 'No goals recorded'}/>
      <Row title="Diet preference" note={DIET_LABELS.find(([key]) => key === p.diet)?.[1] || 'Not entered'}/>
      <Row title="Usual activity" note={ACTIVITY_LABELS.find(([key]) => key === p.activity)?.[1] || 'Not entered'}/>
      <Row title="Lifestyle notes" note={p.lifestyle || 'No notes recorded'}/>
    </Card><Card title="Health measurements">
      <Row title="Height" note={p.height ? p.height + ' cm' : 'Not entered'}/>
      <Row title="Weight" note={p.weight ? p.weight + ' kg' : 'Not entered'}/>
      <Row title="Age" note={info.indicators?.age == null ? 'Not entered' : info.indicators.age + ' years'}/>
      <Row title="Saved BMI estimate" note={info.indicators?.bmi == null ? 'Available for adult profiles with height and weight' : info.indicators.bmi + ' kg/m² · ' + info.indicators.bmi_category}/>
      <Row title="Schedule time zone" note={p.timezone || 'Asia/Kolkata'}/>
    </Card><BmiCalculator key={String(p.height) + ':' + String(p.weight)} p={p} age={info.indicators?.age}/></div>}
    {tab === 'security' && <div className="grid columns">
      {process.env.NEXT_PUBLIC_WELLNEXA_COLLEGE_DEMO === '1'
        ? <Card title="Classroom account" note="This workspace does not send verification or reset emails. Use your invented alias and password to sign in again."/>
        : <><EmailVerification email={user.email} verified={user.email_verified}
          onVerified={async () => setUser(await api('/auth/me'))}/>
      <Card title="Two-factor authentication">
        <Row Icon={ShieldCheck} title={user.mfa ? 'Authenticator enabled' : 'Add an authenticator'} note="Use a time-based code in addition to your password.">
          {!user.mfa && <button className="button primary small" onClick={() => setModal('mfa')}>Set up authenticator</button>}</Row>
      </Card></>}
      <Card title="Other signed-in sessions" note="Sign out other browsers without signing out this one.">
        <State state={sessions}>{(value: {other_active_sessions: number}) => <>
          <Row Icon={LockKeyhole} title={String(value.other_active_sessions)} note="Other active sessions">
            <button type="button" className="button secondary small" disabled={sessionBusy || value.other_active_sessions === 0}
              onClick={async () => {
                setSessionBusy(true);
                setSessionMessage('');
                try {
                  const result = await api('/account/sessions/revoke-others', 'POST');
                  setSessionMessage('Other sessions signed out: ' + result.revoked + '.');
                  setSessionsVersion(v => v + 1);
                } catch (error) { setSessionMessage((error as Error).message); }
                finally { setSessionBusy(false); }
              }}>Sign out other sessions</button>
          </Row>
          {sessionMessage && <Alert>{sessionMessage}</Alert>}
        </>}</State>
      </Card>
    </div>}
    {tab === 'data' && <div className="grid columns">
      <Card title="Privacy & consent preferences" note="Control AI record analysis and doctor sharing.">
        {consent ? <form className="form" onSubmit={async e => {
          e.preventDefault();
          if (consentBusy) return;
          setConsentBusy(true); setConsentError(''); setConsentMsg('');
          try {
            setConsent(await api('/health/consent', 'PUT', consent));
            setConsentMsg('Preferences saved.');
          } catch (error) { setConsentError((error as Error).message); }
          finally { setConsentBusy(false); }
        }}>
          <label className="check"><input type="checkbox" checked={Boolean(consent.allow_ai_analysis)} onChange={e => setConsent({...consent, allow_ai_analysis: e.target.checked})}/>Allow AI analysis over saved records</label>
          <label className="check"><input type="checkbox" checked={Boolean(consent.allow_doctor_sharing)} onChange={e => setConsent({...consent, allow_doctor_sharing: e.target.checked})}/>Allow doctor sharing</label>
          <p className="muted">Turning doctor sharing off pauses existing grants. Turning it back on restores any unexpired grants you have not revoked. Revoke individual grants in Doctors &amp; visits to remove access permanently.</p>
          {consentMsg && <Alert>{consentMsg}</Alert>}
          <button className="button primary small" disabled={consentBusy}>{consentBusy ? 'Saving…' : 'Save preferences'}</button>
        </form> : consentBusy && <HealthLoading message="Loading privacy preferences…"/>}
        {consentError && <Alert danger>{consentError} {!consent && <button type="button" className="text-button" onClick={loadConsent}>Try again</button>}</Alert>}
      </Card>
      <Card title="Export health summary" note="Download the same structured tables as JSON or PDF. Original reports and private review notes remain in Health records.">
        <div className="action-row top-gap">
          <button type="button" className="button secondary" disabled={exportBusy} onClick={() => exportData('json')}><Download size={17}/>Export JSON</button>
          <button type="button" className="button secondary" disabled={exportBusy} onClick={() => exportData('pdf')}><Download size={17}/>Export PDF</button>
        </div>
        <p className="muted">Exports omit account identifiers, raw OCR, journals and chat. The downloaded file contains private health information and is not encrypted. Store it securely.</p>
        {exportError && <Alert danger>{exportError}</Alert>}
      </Card>
      <Card title="Delete your account" note="This permanently removes your account and associated health records."><button className="button danger-btn top-gap" onClick={() => setModal('delete')}>Delete account</button></Card>
    </div>}
    {modal === 'profile' && <DialogForm title="Edit health profile" close={close} onDone={change} onSave={(v: any) => api('/health/profile','PUT',{
      ...v,birth:v.birth || null,height:number(v.height),weight:number(v.weight),allergies:list(v.allergies),diet:v.diet || 'omnivore',
      activity:v.activity || 'sedentary',calories:p.calories ?? null,goals:p.goals || {},...(p.version ? {version:p.version} : {})
    })}>
      <div className="form-grid"><Field label="Date of birth" name="birth" type="date" max={info.today} defaultValue={p.birth || ''}/>
      <Field label="Sex for calorie estimate" name="sex" options={ [['undisclosed','Prefer not to say'],'female','male']} defaultValue={p.sex || 'undisclosed'}/>
      <Field label="Height (cm)" name="height" type="number" min="40" max="260" step=".1" defaultValue={p.height ?? ''}/>
      <Field label="Weight (kg)" name="weight" type="number" min="2" max="500" step=".1" defaultValue={p.weight ?? ''}/></div>
      <div className="form-grid">
        <Field label="Diet preference" name="diet" options={DIET_LABELS} defaultValue={p.diet || 'omnivore'}/>
        <Field label="Usual activity" name="activity" options={ACTIVITY_LABELS} defaultValue={p.activity || 'sedentary'}/>
      </div>
      <Field label="Allergies" name="allergies" defaultValue={p.allergies?.join(', ') || ''} hint="Separate items with commas."/>
      <Field label="Lifestyle notes" name="lifestyle" area defaultValue={p.lifestyle || ''}/>
      <Field label="Health goals" name="health_goals" area defaultValue={p.health_goals || ''}/>
      <Field label="Schedule time zone" name="timezone" required defaultValue={p.timezone || deviceTz || 'Asia/Kolkata'} hint="An IANA time zone, such as Asia/Kolkata."/>
    </DialogForm>}
    {modal === 'mfa' && <Modal title="Set up an authenticator" close={close}><Mfa setUser={setUser} close={close}/></Modal>}
    {modal === 'delete' && <DialogForm title="Permanently delete account?" close={close} label="Delete my account"
      onSave={(v: any) => api('/account','DELETE',v)} onDone={signedOut}>
      <Field label="Type DELETE MY ACCOUNT" name="confirmation" required pattern="DELETE MY ACCOUNT"/>
      <Field label="Confirm your password" name="password" type="password" required autoComplete="current-password"/>
    </DialogForm>}
  </>;
}
