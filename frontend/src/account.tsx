'use client';
import React, { useEffect, useRef, useState } from 'react';
import { ArrowLeft, ClipboardList, Download, LockKeyhole, MailCheck, ShieldCheck, Stethoscope, UserRound } from 'lucide-react';
import { Alert, api, Brand, Card, DialogForm, downloadAccountExport, Field, Form, list, Modal, number, PageHead, Row, State, title, useLoad } from './ui';
import './public-auth.css';

function trimInput(event: React.FormEvent<HTMLInputElement>) {
  const field = event.currentTarget;
  field.setCustomValidity('');
  const value = field.value.trim();
  if (field.value !== value) field.value = value;
}

function AuthField({ check, hint, clean, ...props }: {
  check: (input: HTMLInputElement) => string;
  hint?: string;
  clean?: (event: React.FormEvent<HTMLInputElement>) => void;
  [key: string]: any;
}) {
  const [issue, setIssue] = useState('');
  function validate(field: HTMLInputElement) {
    field.setCustomValidity('');
    const problem = check(field);
    field.setCustomValidity(problem);
    setIssue(problem);
  }
  return <Field {...props} aria-invalid={Boolean(issue) || undefined}
    hint={issue ? <span role="alert">{issue}</span> : hint}
    onInvalid={(event: React.FormEvent<HTMLInputElement>) => validate(event.currentTarget)}
    onBlur={(event: React.FocusEvent<HTMLInputElement>) => validate(event.currentTarget)}
    onInput={(event: React.FormEvent<HTMLInputElement>) => {
      clean?.(event);
      if (issue) validate(event.currentTarget);
      else {
        const field = event.currentTarget;
        field.setCustomValidity('');
        field.setCustomValidity(check(field));
      }
    }}/>;
}

function EmailField({ defaultValue, signIn = false }: {defaultValue?: string; signIn?: boolean}) {
  // Native email validation runs before submit. Trim pasted Unicode padding on input,
  // without changing the typed address or removing whitespace from its middle.
  return <AuthField label="Email address" name="email" type="email" defaultValue={defaultValue}
    autoComplete={signIn ? 'username' : 'email'} autoCapitalize="none" autoCorrect="off" spellCheck={false}
    maxLength={254} required clean={trimInput}
    check={field => !field.value ? 'Enter your email address.'
      : field.validity.typeMismatch || !/@[^@\s]+\.[^@\s]+$/.test(field.value) ? 'Enter an email address such as name@example.com.' : ''}/>;
}

function EmailVerificationPanel({ email, onVerified }: { email: string; onVerified: () => void | Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [requested, setRequested] = useState(false);
  const [status, setStatus] = useState({text: '', error: false});
  async function requestVerification() {
    if (busy) return;
    setBusy(true);
    setStatus({text: '', error: false});
    try {
      await api('/auth/me'); // refresh expired access for the signed-in account
      const response = await api('/auth/verify-email/request', 'POST');
      if (response.already_verified) {
        await onVerified();
      } else {
        setRequested(true);
        setStatus({text: 'Request received. Check your inbox or spam folder, then paste the token from the latest email.', error: false});
      }
    } catch (e) { setStatus({text: (e as Error).message, error: true}); }
    finally { setBusy(false); }
  }
  return <>
    <p>Verify <strong className="verification-address">{email}</strong> to unlock protected features.</p>
    <button type="button" className="button secondary" disabled={busy} onClick={requestVerification}>
      {busy ? 'Requesting…' : requested ? 'Request a new verification email' : 'Send verification email'}
    </button>
    {status.text && <div className="top-gap" role={status.error ? 'alert' : 'status'}><Alert danger={status.error}>{status.text}</Alert></div>}
    <Form className="top-gap" label="Confirm email" onSave={async (v: any) => {
      await api('/auth/me');
      await api('/auth/verify-email/confirm', 'POST', {token: v.token.trim()});
      await onVerified();
    }}>
      <Field label="Verification token" name="token" required minLength={40} maxLength={120}
        autoCapitalize="none" autoCorrect="off" spellCheck={false} onInput={trimInput}
        hint="Copy just the token from the email. The newest token expires after 30 minutes."/>
    </Form>
  </>;
}

export function EmailVerificationDialog({ email, onVerified, close, newlyRegistered = false }: {
  email: string; onVerified: () => void | Promise<void>; close: () => void; newlyRegistered?: boolean;
}) {
  return <Modal title={newlyRegistered ? 'Account created. Verify your email' : 'Verify your email'} close={close}>
    <EmailVerificationPanel email={email} onVerified={onVerified}/>
    <button type="button" className="text-button top-gap" onClick={close}>Verify later</button>
  </Modal>;
}

export function EmailVerification({ email, verified, onVerified }: {
  email: string; verified: boolean; onVerified: () => void | Promise<void>;
}) {
  const [opened, setOpened] = useState(false);
  return <Card title="Email verification">
    <Row Icon={ShieldCheck} title={verified ? 'Email verified' : 'Email not verified'} note={email}>
      {!verified && <button type="button" className="button primary small" onClick={() => setOpened(true)}>Verify email</button>}
    </Row>
    {opened && !verified && <EmailVerificationDialog email={email} close={() => setOpened(false)}
      onVerified={async () => { await onVerified(); setOpened(false); }}/>}
  </Card>;
}

export function VerifyEmailGate({ accountId, email, requested, mailToken, onVerified, onSignOut }: {
  accountId: string; email: string; requested: boolean; mailToken: string; onVerified: (account: any) => void;
  onSignOut: () => Promise<void>;
}) {
  const [status, setStatus] = useState({ text: '', error: false });
  const [pending, setPending] = useState(false);
  const checking = useRef(false);
  const lastChecked = useRef(0);
  const onVerifiedRef = useRef(onVerified);
  onVerifiedRef.current = onVerified;
  useEffect(() => {
    let active = true;
    function checkOnReturn() {
      if (document.hidden || checking.current || Date.now() - lastChecked.current < 5000) return;
      checking.current = true;
      lastChecked.current = Date.now();
      api('/auth/me').then(account => {
        if (active && account.id === accountId && account.email_verified) onVerifiedRef.current(account);
      }).catch(() => { /* Keep the gate open when the service cannot be reached. */ })
        .finally(() => { checking.current = false; });
    }
    document.addEventListener('visibilitychange', checkOnReturn);
    return () => { active = false; document.removeEventListener('visibilitychange', checkOnReturn); };
  }, [accountId]);
  async function resend() {
    setPending(true);
    setStatus({ text: '', error: false });
    try {
      const result = await api('/auth/verify-email/request', 'POST');
      if (result.already_verified) {
        onVerified(await api('/auth/me'));
      } else {
        setStatus({ text: 'New email requested. Use the latest email and check Spam if it doesn’t appear.', error: false });
      }
    } catch (err) {
      setStatus({ text: (err as Error).message, error: true });
    } finally { setPending(false); }
  }
  return <main className="enrollment">
    <Brand/>
    <Card title="Verify your email" note="Verify your address to use WellNexa’s health features.">
      <Row Icon={MailCheck} title={email} note={requested ? 'We requested a verification email for this address.' : 'Use the link or token in your WellNexa email.'}/>
      <p className="muted">Look for “Verify your WellNexa email” in your inbox or Spam. The token expires after 30 minutes. If you verified in another tab, return here and WellNexa will check for you.</p>
      {status.text && <Alert danger={status.error}>{status.text}</Alert>}
      <Form key={mailToken} label="Verify email" onSave={async (v: any) => {
        await api('/auth/verify-email/confirm', 'POST', { token: v.token.trim() });
        onVerified(await api('/auth/me'));
      }}>
        <Field label="Verification token" name="token" defaultValue={mailToken} required
          minLength={40} maxLength={100} autoComplete="off" autoCapitalize="none" autoCorrect="off"
          spellCheck={false} onInput={trimInput} hint="Paste the token from the most recent email."/>
      </Form>
      <p className="top-gap"><button type="button" className="text-button" disabled={pending} onClick={resend}>
        {pending ? 'Requesting…' : 'Resend verification email'}</button></p>
      <button type="button" className="text-button top-gap" onClick={onSignOut}>Sign out</button>
    </Card>
  </main>;
}

export function Auth({ setUser, demo, hasDemoClinicians = false, localAdmin = false, source, mode: initial, connecting = false }: any) {
  const [mode, setMode] = useState(initial || 'login');
  const [token, setToken] = useState('');
  useEffect(() => {
    const hash = window.location.hash;
    if (hash.startsWith('#reset=')) setToken(hash.slice(7));
    if (initial !== 'register' && new URLSearchParams(window.location.search).get('mode') === 'register') {
      setMode('register'); // Legacy deep links remain valid, without blocking static rendering.
    }
  }, [initial]);
  const [doctorProfile, setDoctorProfile] = useState('');
  const demoClinicians = useLoad(demo && hasDemoClinicians ? '/demo/clinicians' : null);
  const [classroomMode, setClassroomMode] = useState<'create' | 'login' | null>(null);
  const [role, setRole] = useState('patient');
  const [needsCode, setNeedsCode] = useState(false);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [resetEmail, setResetEmail] = useState('');
  const [otpResetToken, setOtpResetToken] = useState('');

  const view = token ? 'reset' : mode;
  const specs: any = {
    login: ['Sign in', 'Use your WellNexa email address and password.', 'Sign in'],
    register: ['Create your account', 'Choose Patient or Doctor. Some features require email verification.', 'Create account'],
    forgot: ['Reset your password', 'Enter your email to receive a 6-digit verification code.', 'Send OTP'],
    verify_otp: ['Verify code', 'Enter the 6-digit code sent to your email.', 'Verify code'],
    reset: ['Choose a new password', 'Use a new password of at least 10 characters.', 'Reset password'],
  };
  const [heading, description, label] = specs[view];
  function clearRegisterEntry() {
    const current = new URL(window.location.href);
    if (current.pathname === '/register' || current.searchParams.get('mode') === 'register') {
      current.pathname = '/workspace';
      current.searchParams.delete('mode');
      history.replaceState(null, '', current.pathname + current.search + current.hash);
    }
  }
  function go(next: string) {
    setMessage(''); setNeedsCode(false); setMode(next);
    if (next === 'login') { setResetEmail(''); setOtpResetToken(''); clearRegisterEntry(); }
    if (window.location.hash.startsWith('#reset=')) history.replaceState(null, '', window.location.pathname);
    setToken('');
  }
  async function submit(v: any) {
    const email = String(v.email ?? resetEmail).trim();
    if (view === 'forgot') {
      const result = await api('/auth/forgot-password', 'POST', { email });
      setResetEmail(email);
      setMessage(result.message);
      setMode('verify_otp');
      return;
    }
    if (view === 'verify_otp') {
      const result = await api('/auth/verify-otp', 'POST', { email, otp: v.otp.trim() });
      setOtpResetToken(result.reset_token);
      setMessage('Code verified. Choose a new password.');
      setMode('reset');
      return;
    }
    if (view === 'reset') {
      if (otpResetToken) {
        await api('/auth/reset-password', 'POST', { reset_token: otpResetToken, new_password: v.password });
      } else {
        await api('/auth/reset', 'POST', { token, password: v.password });
      }
      go('login');
      setMessage('Password updated. Sign in with your new password.');
      return;
    }
    if (view === 'register') {
      const {council, registration, nexa_consent, ...account} = v;
      let user;
      try {
        user = await api('/auth/register', 'POST', {
          ...account, email, role, ...(role === 'doctor' ? {council: council.trim(), registration: registration.trim()} : {}),
          ...(role === 'patient' && nexa_consent === 'public-wellness-v1' ? { nexa_consent } : {}),
        });
      } catch (error) {
        if ((error as {status?: number}).status === 409) {
          throw new Error('Unable to create an account with these details. Check your entries, or try signing in or resetting your password.');
        }
        throw error;
      }
      clearRegisterEntry();
      setUser(user, true);
      return;
    }
    try { setUser(await api('/auth/login', 'POST', {...v, email})); }
    catch (e: any) { if (e.mfa) setNeedsCode(true); throw e; }
  }
  async function demoLogin(r: string) {
    setMessage('');setBusy(true);
    try {setUser(await api('/demo/' + r,'POST', r === 'doctor' && doctorProfile ? {profile: doctorProfile} : undefined));} catch (e) {setMessage((e as Error).message);} finally {setBusy(false);}
  }
  async function classroomAuth(values: any) {
    const alias = String(values.alias || '').trim().toLowerCase();
    if (!/^[a-z][a-z0-9-]{2,23}$/.test(alias)) throw new Error('Use 3–24 letters, numbers, or hyphens, starting with a letter.');
    const credentials = {email:alias + '@example.invalid', password:values.password};
    const user = classroomMode === 'create'
      ? await api('/auth/register', 'POST', {...credentials, name:alias, role:'patient'})
      : await api('/auth/login', 'POST', credentials);
    setUser(user);
  }
  const clinicianChoice = Array.isArray(demoClinicians.data) && demoClinicians.data.length > 0 && <Field
    label="Demo doctor profile" value={doctorProfile} disabled={busy} onChange={(event: React.ChangeEvent<HTMLSelectElement>) => setDoctorProfile(event.target.value)}
    options={[['','Default: Dr. Arjun Mehta'], ...demoClinicians.data.map((clinician: any) =>
      [clinician.id, clinician.name + ' · ' + clinician.specialty])]} />;
  if (process.env.NEXT_PUBLIC_WELLNEXA_COLLEGE_DEMO === '1') return <main className="enrollment public-demo">
    <div className="public-demo-inner">
      <Brand/>
      <h1>WellNexa college demo</h1>
      <p className="muted">Patient and doctor accounts use the same workspace. Use sample health records only. Appointments here are classroom simulations.</p>
      {message && <Alert danger>{message}</Alert>}
      <div className="demo-role-list">
        <div><UserRound size={20} aria-hidden="true"/><p>Review reports and request a sample appointment.</p><button type="button" disabled={busy || !demo} className="button primary" onClick={() => demoLogin('patient')}>Patient demo</button></div>
        <div><Stethoscope size={20} aria-hidden="true"/><p>Open appointment requests and approve or decline them.</p>{clinicianChoice}<button type="button" disabled={busy || !demo} className="button secondary" onClick={() => demoLogin('doctor')}>Doctor demo</button></div>
      </div>
      <p className="public-demo-note">Book any <strong>manual demo doctor</strong>, then choose the matching profile in Doctor demo in a second browser profile. Approve the visit and return to the patient’s reminders.</p>
      <section className="top-gap" aria-label="Personal classroom patient account">
        <h2>Use your own demo patient account</h2>
        <p className="muted">Choose a made-up alias, not your name or email. Other patients cannot see your records. Doctors only see their own appointment requests and records you choose to share. Resetting the classroom server can erase sample accounts.</p>
        <div className="action-row top-gap">
          <button type="button" className="button secondary" disabled={busy || !demo} aria-pressed={classroomMode==='create'} onClick={() => setClassroomMode('create')}>Create demo patient</button>
          <button type="button" className="button secondary" disabled={busy || !demo} aria-pressed={classroomMode==='login'} onClick={() => setClassroomMode('login')}>Sign in as demo patient</button>
        </div>
        {classroomMode && <Form key={classroomMode} className="top-gap" onSave={classroomAuth} label={classroomMode==='create'?'Create patient account':'Sign in'}>
          <Field label="Classroom alias" name="alias" autoComplete="username" autoCapitalize="none" spellCheck={false}
            minLength={3} maxLength={24} pattern="[A-Za-z][A-Za-z0-9\-]{2,23}" required/>
          <Field label="Classroom password" name="password" type="password" minLength={10} maxLength={128}
            autoComplete={classroomMode==='create'?'new-password':'current-password'} required/>
        </Form>}
      </section>
    </div>
  </main>;
  return <main className="auth-page public-auth">
    <aside className="auth-visual" aria-label="About WellNexa">
      <a className="public-auth-home" href="/" aria-label="WellNexa home"><Brand/></a>
      <div className="public-auth-note">
        <ClipboardList size={28} aria-hidden="true"/>
        <h2>Keep a record of your care.</h2>
        <p>Review your reports and medicine schedules in one workspace. You choose which records to share with your clinician.</p>
      </div>
      <p className="auth-foot"><ShieldCheck size={17} aria-hidden="true"/>Use WellNexa for tracking and education, not emergencies.</p>
    </aside>
    <section className="auth-main"><div className="auth-inner">
      <a className="auth-mobile-brand public-auth-home" href="/" aria-label="WellNexa home"><Brand/></a>
      <h1>{heading}</h1><p className="muted">{description}</p>
      {message && <Alert>{message}</Alert>}
      {connecting && <p className="auth-connection" role="status"><span aria-hidden="true"/>Connecting to WellNexa. You can fill in your details now.</p>}
      <Form key={view} onSave={submit} label={label} submitDisabled={connecting}>
        {view === 'register' && <><div className="role-select" aria-label="Account role">{[['patient','Patient',UserRound],['doctor','Doctor',Stethoscope]].map(([key,text,Icon]: any) => <button type="button" key={key}
          className={key===role ? 'chosen' : ''} aria-pressed={key===role} onClick={() => setRole(key)}><Icon size={19}/>{text}</button>)}</div>
          <AuthField label="Full name" name="name" autoComplete="name" maxLength={200} required
            check={field => field.value.trim() ? '' : 'Enter your full name.'}/></>}
        {view !== 'reset' && view !== 'verify_otp' && <EmailField signIn={view === 'login'}
          defaultValue={view === 'forgot' ? resetEmail : undefined}/>}
        {view === 'verify_otp' && <>
          {resetEmail ? <p className="muted">Address entered: {resetEmail}.{' '}
            <button type="button" className="text-button" onClick={() => go('forgot')}>Change address or request another code</button>
          </p> : <EmailField/>}
          <Field label="6-digit verification code" name="otp" autoComplete="one-time-code"
            pattern="[0-9]{6}" inputMode="numeric" maxLength={12} onInput={trimInput} required/>
        </>}
        {view !== 'forgot' && view !== 'verify_otp' && <AuthField label={view==='reset'?'New password':'Password'} name="password" type="password" minLength={view==='login'?undefined:10} maxLength={128}
          autoComplete={view==='login'?'current-password':'new-password'} required
          check={field => !field.value ? 'Enter your password.' : view !== 'login' && field.value.length < 10 ? 'Use at least 10 characters.' : ''}
          hint={view==='register'?'At least 10 characters. Choose a unique password.':undefined}/>}
        {view==='register' && role==='doctor' && <>
          <AuthField label="Issuing State Medical Council" name="council" required maxLength={120}
            hint="Use the name printed on your certificate, such as Gujarat Medical Council."
            check={field => (field.value.match(/\p{L}/gu)?.length ?? 0) < 2 || !/^[\p{L}\p{M}\p{N} .,&'’()-]+$/u.test(field.value.trim())
              ? 'Enter the issuing council name as printed on your certificate.' : ''}/>
          <AuthField label="Professional registration number" name="registration" required maxLength={75}
            spellCheck={false} autoCapitalize="none" autoCorrect="off"
            hint="Copy the number and any prefix from your certificate. Format checks do not verify a license; your doctor account stays pending until reviewed."
            check={field => !field.value.trim() ? 'Enter the registration number printed on your certificate.'
              : !/^[a-z0-9][a-z0-9 ./()-]{0,74}$/i.test(field.value.trim()) || !/[0-9]/.test(field.value)
                ? 'Use the letters, digits, spaces and separators shown on your certificate. Include the number.' : ''}/>
        </>}
        {view === 'register' && role === 'patient' && <div>
          <label className="check"><input type="checkbox" name="nexa_consent" value="public-wellness-v1"/> I’m 18+ and agree to optional Gemini for reviewed wellness sources, if invited.</label>
          <small className="muted">You can leave this unchecked and use regular Nexa. <a href="/terms/nexa" target="_blank" rel="noreferrer">Nexa terms and privacy</a></small>
        </div>}
        {needsCode && view==='login' && <Field label="Authenticator code" name="code" autoComplete="one-time-code"
          pattern="[0-9]{6}" inputMode="numeric" maxLength={12} onInput={trimInput} required/>}
        {view === 'login' && <button type="button" className="text-button" onClick={() => go('forgot')}>Forgot password?</button>}
      </Form>
      {view === 'login' ? <p className="auth-switch">New to WellNexa? <button className="text-button" onClick={() => go('register')}>Create an account</button></p> :
        <button className="text-button auth-switch" onClick={() => go('login')}><ArrowLeft size={16}/>Back to sign in</button>}
      {view === 'login' && <details className="top-gap">
        <summary>How WellNexa works</summary>
        <ol>
          <li>Create a patient account and verify your email.</li>
          <li>Upload a health report, check the extracted values, and confirm them in your timeline.</li>
          <li>Choose what to share with a verified doctor and revoke access when needed.</li>
        </ol>
        <p className="muted">This walkthrough does not sign you in or use sample accounts.</p>
      </details>}
      {demo && !connecting && view === 'login' && <div className="demo-options"><span>Explore with synthetic records</span>{clinicianChoice}<div className="action-row">
        <button disabled={busy} className="button secondary" onClick={() => demoLogin('patient')}>Patient demo</button>
        <button disabled={busy} className="button secondary" onClick={() => demoLogin('doctor')}>Doctor demo</button>
        {localAdmin && <button disabled={busy} className="button secondary" onClick={() => demoLogin('admin')}>Admin demo</button>}
      </div>{source && <a href="/api/demo/source" download>Download project ZIP</a>}</div>}
    </div></section>
  </main>;
}

export function Mfa({ setUser, close }: any) {
  const [secret, setSecret] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function setup() {
    setBusy(true);
    try {setSecret((await api('/auth/totp/setup','POST')).secret);}
    catch (e) {setError((e as Error).message);}
    finally {setBusy(false);}
  }
  return <div className="mfa-flow"><p className="muted">Add WellNexa to your authenticator app using the setup key, then enter its six-digit code.</p>
    {error && <Alert danger>{error}</Alert>}
    {!secret ? <button className="button primary" onClick={setup} disabled={busy}><LockKeyhole size={17}/>Generate setup key</button> : <>
      <div className="secret"><strong>Setup key</strong><code>{secret}</code></div>
      <Form label="Enable authenticator" onSave={async (v: any) => {setUser(await api('/auth/totp/confirm','POST',v));close?.();}}>
        <Field label="Authenticator code" name="code" pattern="[0-9]{6}" inputMode="numeric" autoComplete="one-time-code" required/>
      </Form>
    </>}
  </div>;
}

export function PatientSettings({ info, user, setUser, change, signedOut }: any) {
  const [tab, setTab] = useState('profile');
  const [modal, setModal] = useState('');
  const [exportBusy, setExportBusy] = useState(false);
  const [exportError, setExportError] = useState('');
  const [sessionsVersion, setSessionsVersion] = useState(0);
  const [sessionBusy, setSessionBusy] = useState(false);
  const [sessionMessage, setSessionMessage] = useState('');
  const sessions = useLoad(tab === 'security' ? '/account/sessions' : null, sessionsVersion);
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
  React.useEffect(() => {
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
    </Card><Card title="Health measurements">
      <Row title="Height" note={p.height ? p.height + ' cm' : 'Not entered'}/>
      <Row title="Weight" note={p.weight ? p.weight + ' kg' : 'Not entered'}/>
      <Row title="BMI" note={info.indicators.bmi === null ? 'Available for adult profiles with height and weight' : info.indicators.bmi + ' · ' + info.indicators.bmi_category}/>
      <Row title="Schedule time zone" note={p.timezone || 'Asia/Kolkata'}/>
    </Card></div>}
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
        </form> : consentBusy && <p className="muted" role="status">Loading privacy preferences…</p>}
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
      ...v,birth:v.birth || null,height:number(v.height),weight:number(v.weight),allergies:list(v.allergies),diet:p.diet || 'omnivore',
      activity:p.activity || 'sedentary',calories:p.calories ?? null,goals:p.goals || {},...(p.version ? {version:p.version} : {})
    })}>
      <div className="form-grid"><Field label="Date of birth" name="birth" type="date" max={info.today} defaultValue={p.birth || ''}/>
      <Field label="Sex for calorie estimate" name="sex" options={ [['undisclosed','Prefer not to say'],'female','male']} defaultValue={p.sex || 'undisclosed'}/>
      <Field label="Height (cm)" name="height" type="number" min="40" max="260" step=".1" defaultValue={p.height ?? ''}/>
      <Field label="Weight (kg)" name="weight" type="number" min="2" max="500" step=".1" defaultValue={p.weight ?? ''}/></div>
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
