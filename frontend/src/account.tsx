'use client';
import React, { useEffect, useRef, useState } from 'react';
import { ArrowLeft, ClipboardList, LockKeyhole, MailCheck, ShieldCheck, Stethoscope, UserRound } from 'lucide-react';
import { Alert, api, Brand, Card, Field, Form, Modal, Row, title, useLoad } from './ui';
import './public-auth.css';

function trimInput(event: React.FormEvent<HTMLInputElement>) {
  const field = event.currentTarget;
  field.setCustomValidity('');
  const value = field.value.trim();
  if (field.value !== value) field.value = value;
}

function AuthField({ check, hint, clean, onValueChange, ...props }: {
  check: (input: HTMLInputElement) => string;
  hint?: React.ReactNode;
  clean?: (event: React.FormEvent<HTMLInputElement>) => void;
  onValueChange?: (value: string) => void;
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
    hint={issue ? <span className="auth-field-error" role="alert">{issue}</span> : hint}
    onInvalid={(event: React.FormEvent<HTMLInputElement>) => validate(event.currentTarget)}
    onBlur={(event: React.FocusEvent<HTMLInputElement>) => validate(event.currentTarget)}
    onInput={(event: React.FormEvent<HTMLInputElement>) => {
      clean?.(event);
      const field = event.currentTarget;
      onValueChange?.(field.value);
      if (field.value.length > 0 || issue) validate(field);
      else {
        field.setCustomValidity('');
        field.setCustomValidity(check(field));
      }
    }}/>;
}

function passwordProblem(value: string, isLogin: boolean) {
  if (!value) return 'Enter your password.';
  if (isLogin) return '';
  if (value.length < 10) return 'Use at least 10 characters.';
  if (!/[A-Z]/.test(value)) return 'Add at least 1 uppercase letter (A–Z).';
  if (!/[a-z]/.test(value)) return 'Add at least 1 lowercase letter (a–z).';
  if (!/[0-9]/.test(value)) return 'Add at least 1 number (0–9).';
  if (!/[^A-Za-z0-9\s]/.test(value)) return 'Add at least 1 special character (such as ! @ # -).';
  if (new Set(value).size < 5) return 'Use at least 5 unique characters.';
  return '';
}

function PasswordChecklist({ value }: { value: string }) {
  const rules = [
    ['10+ chars', value.length >= 10],
    ['Uppercase (A–Z)', /[A-Z]/.test(value)],
    ['Lowercase (a–z)', /[a-z]/.test(value)],
    ['Number (0–9)', /[0-9]/.test(value)],
    ['Special (!@#…)', /[^A-Za-z0-9\s]/.test(value)],
    ['5+ unique chars', new Set(value).size >= 5],
  ] as const;
  return <ul className="auth-checklist" aria-label="Password requirements">
    {rules.map(([label, ok]) => <li key={label} className={ok ? 'met' : ''}>
      <span aria-hidden="true">{ok ? '✓' : '○'}</span> {label}
    </li>)}
  </ul>;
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
  const [passwordDraft, setPasswordDraft] = useState('');
  const [passwordActive, setPasswordActive] = useState(false);
  const [councilDraft, setCouncilDraft] = useState('');
  const [regDraft, setRegDraft] = useState('');
  const [certActive, setCertActive] = useState(false);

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
    setPasswordDraft(''); setPasswordActive(false); setCouncilDraft(''); setRegDraft(''); setCertActive(false);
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
          <AuthField label="Classroom password" name="password" type="password" minLength={10} maxLength={128}
            autoComplete={classroomMode==='create'?'new-password':'current-password'} required
            onFocus={() => setPasswordActive(true)}
            onValueChange={v => { setPasswordDraft(v); if (v) setPasswordActive(true); }}
            check={field => passwordProblem(field.value, classroomMode !== 'create')}/>
          {classroomMode === 'create' && (passwordActive || passwordDraft.length > 0) && <PasswordChecklist value={passwordDraft}/>}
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
            check={field => !field.value.trim() ? 'Enter your full name.'
              : (field.value.match(/\p{L}/gu)?.length ?? 0) < 2 ? 'Enter your full name using at least 2 letters.' : ''}/></>}
        {view !== 'reset' && view !== 'verify_otp' && <EmailField signIn={view === 'login'}
          defaultValue={view === 'forgot' ? resetEmail : undefined}/>}
        {view === 'verify_otp' && <>
          {resetEmail ? <p className="muted">Address entered: {resetEmail}.{' '}
            <button type="button" className="text-button" onClick={() => go('forgot')}>Change address or request another code</button>
          </p> : <EmailField/>}
          <Field label="6-digit verification code" name="otp" autoComplete="one-time-code"
            pattern="[0-9]{6}" inputMode="numeric" maxLength={12} onInput={trimInput} required/>
        </>}
        {view !== 'forgot' && view !== 'verify_otp' && <>
          <AuthField label={view==='reset'?'New password':'Password'} name="password" type="password" minLength={view==='login'?undefined:10} maxLength={128}
            autoComplete={view==='login'?'current-password':'new-password'} required
            onFocus={() => setPasswordActive(true)}
            onValueChange={v => { setPasswordDraft(v); if (v) setPasswordActive(true); }}
            check={field => passwordProblem(field.value, view === 'login')}
            hint={passwordActive && (view==='register' || view==='reset') ? 'At least 10 characters with uppercase, lowercase, number, special character, and 5+ unique characters.' : undefined}/>
          {(view === 'register' || view === 'reset') && (passwordActive || passwordDraft.length > 0) && <PasswordChecklist value={passwordDraft}/>}
        </>}
        {view==='register' && role==='doctor' && <>
          <AuthField label="Issuing State Medical Council" name="council" required maxLength={120}
            onFocus={() => setCertActive(true)}
            onValueChange={v => { setCouncilDraft(v); if (v) setCertActive(true); }}
            hint={certActive || councilDraft.length > 0 ? 'Enter the council name as printed on your certificate (e.g., Maharashtra Medical Council or Gujarat Medical Council).' : undefined}
            check={field => (field.value.match(/\p{L}/gu)?.length ?? 0) < 2 || !/^[\p{L}\p{M}\p{N} .,&'’()-]+$/u.test(field.value.trim())
              ? 'Enter the issuing council name as printed on your certificate.' : ''}/>
          <AuthField label="Professional registration number" name="registration" required maxLength={75}
            spellCheck={false} autoCapitalize="none" autoCorrect="off"
            onFocus={() => setCertActive(true)}
            onValueChange={v => { setRegDraft(v); if (v) setCertActive(true); }}
            hint={certActive || regDraft.length > 0 ? 'Copy the number and any prefix from your certificate (e.g., MMC/2019/048215 or DMC-84219). Format checks do not verify a license; your doctor account stays pending until reviewed.' : undefined}
            check={field => !field.value.trim() ? 'Enter the registration number printed on your certificate.'
              : !/[0-9]/.test(field.value)
                ? 'Include the registration number digits from your certificate (e.g., MMC/2019/048215 or DMC-84219).'
                : !/^[a-z0-9][a-z0-9 ./()-]{0,74}$/i.test(field.value.trim())
                  ? 'Use only letters, digits, spaces, and separators (/ . - ( )) shown on your certificate (e.g., MMC/2019/048215).' : ''}/>
          {(certActive || councilDraft.length > 0 || regDraft.length > 0) && <div className="cert-example-box">
            <strong>Medical certificate format examples</strong>
            <p>Issuing Council: <code>Maharashtra Medical Council</code>, <code>Delhi Medical Council</code>, <code>Gujarat Medical Council</code></p>
            <p>Registration No.: <code>MMC/2019/048215</code> · <code>DMC-84219</code> · <code>2021/05/12345</code></p>
            {(councilDraft.trim() || regDraft.trim()) && <p className="cert-live-preview">
              Preview: <code>{councilDraft.trim() || 'Council name'}</code> · <code>{regDraft.trim() || 'Prefix/Number'}</code>
            </p>}
          </div>}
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
