'use client';
import React, { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react';
import { Activity, Bell, CalendarDays, ChevronDown, ClipboardList, Download, FileText, Footprints, Heart, House, LockKeyhole, LogOut, Menu, Pill, Settings, ShieldCheck, Sparkles, Stethoscope, UserRound, UsersRound, Utensils, X } from 'lucide-react';
import { BootLoading } from './workspace-loading';
import { Auth, EmailVerificationDialog, Mfa, VerifyEmailGate } from './account';
import { Alert, api, Brand, Card, setAccessToken, startupSession, Toast } from './ui';
import './workspace-refinement.css';


const loadPatient = () => import('./patient');
const loadCare = () => import('./care');
const loadWellness = () => import('./wellness');
const loadAssistant = () => import('./assistant');
const loadPatientSettings = () => import('./patient-settings');
const Dashboard = lazy(() => loadPatient().then(module => ({default: module.Dashboard})));
const Medicines = lazy(() => loadPatient().then(module => ({default: module.Medicines})));
const Records = lazy(() => loadPatient().then(module => ({default: module.Records})));
const DoctorPortal = lazy(() => loadCare().then(module => ({default: module.DoctorPortal})));
const PatientCare = lazy(() => loadCare().then(module => ({default: module.PatientCare})));
const Feedback = lazy(() => import('./feedback').then(module => ({default: module.Feedback})));
const AdminPortal = lazy(() => import('./local-admin').then(module => ({default: module.AdminPortal})));
const Fitness = lazy(() => loadWellness().then(module => ({default: module.Fitness})));
const Nutrition = lazy(() => loadWellness().then(module => ({default: module.Nutrition})));
const Preventive = lazy(() => loadWellness().then(module => ({default: module.Preventive})));
const Wellness = lazy(() => loadWellness().then(module => ({default: module.Wellness})));
const Assistant = lazy(() => loadAssistant().then(module => ({ default: module.Assistant })));
const PatientSettings = lazy(() => loadPatientSettings().then(module => ({default: module.PatientSettings})));
const NexaLauncher = lazy(() => import('./nexa-launcher').then(module => ({default: module.NexaLauncher})));

const hosted = process.env.NEXT_PUBLIC_WELLNEXA_HOSTED === '1';

const navigation: any = {
  patient: [
    ['Care', [['overview','Overview',House],['records','Health records',FileText],['medicines','Medicines',Pill],['care','Doctors & visits',Stethoscope],['reminders','Reminders',Bell]]],
    ['Daily wellness', [['nutrition','Food & nutrition',Utensils],['fitness','Fitness & lifestyle',Footprints],['wellness','Mental wellness',Heart],['preventive','Health trends',Activity]]],
    ['Account', [['assistant','Nexa assistant',Sparkles],['settings','Profile & settings',Settings]]]
  ],
  doctor: [['', [['overview','Overview',House],['appointments','Appointments',CalendarDays],['patients','Shared patients',UsersRound],
    ['prescriptions','Prescriptions',ClipboardList],['profile','Professional profile',UserRound]]]],
  admin: [['', [['users','User management',UsersRound],['operations','Operations',Activity],['verifications','Verifications',ShieldCheck],['audit','Audit log',ClipboardList],['knowledge','Knowledge sources',FileText]]]]
};
const collegeDemo = process.env.NEXT_PUBLIC_WELLNEXA_COLLEGE_DEMO === '1';
const entry = (role: string) => role === 'admin' ? 'users' : 'overview';
const freshOnEntry = new Set(['care', 'reminders', 'overview', 'medicines', 'records']);

function WorkspaceLoading({message}: {message: string}) {
  return <div className="workspace-wait">
    <p role="status">{message}</p>
    <div className="workspace-wait-lines" aria-hidden="true"><span/><span/><span/></div>
    <div className="workspace-wait-track" aria-hidden="true"><span/></div>
  </div>;
}

export default function App({ initialAuthMode = 'login' }: { initialAuthMode?: 'login' | 'register' } = {}) {
  const [user, setUser] = useState<any>(undefined);
  const [authMode, setAuthMode] = useState(initialAuthMode);
  const [demo, setDemo] = useState(false);
  const [hasDemoClinicians, setHasDemoClinicians] = useState(false);
  const [switchingDemo, setSwitchingDemo] = useState(false);
  const [localAdmin, setLocalAdmin] = useState(false);
  const [emailRequired, setEmailRequired] = useState(false);
  const [mailToken, setMailToken] = useState('');
  const emailBlocked = Boolean(user && emailRequired && user.role !== 'admin' && !user.email_verified);
  const [serviceUnavailable, setServiceUnavailable] = useState(false);
  const [source, setSource] = useState(false);
  const [page, setPage] = useState('');
  const [snapshot, setSnapshot] = useState<{owner:string; data:any} | null>(null);
  const info = snapshot && snapshot.owner === user?.id ? snapshot.data : null;
  const refreshWorkspace = useRef<(() => void) | null>(null);
  const lastWorkspaceRead = useRef(0);
  const visibleWorkspacePage = useRef('');
  const [version, setVersion] = useState(0);
  const [notice, setNotice] = useState<any>(null);
  const [error, setError] = useState('');
  const [menu, setMenu] = useState(false);
  const mobileNavigation = useRef<HTMLDialogElement>(null);
  const [profileMenu, setProfileMenu] = useState(false);
  const accountDisclosure = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!profileMenu) return;
    function dismissOutside(event: PointerEvent | FocusEvent) {
      if (event.target instanceof Node && !accountDisclosure.current?.contains(event.target)) setProfileMenu(false);
    }
    function dismissEscape(event: KeyboardEvent) {
      if (event.key !== 'Escape') return;
      setProfileMenu(false);
      accountDisclosure.current?.querySelector<HTMLButtonElement>('button')?.focus();
    }
    document.addEventListener('pointerdown', dismissOutside);
    document.addEventListener('focusin', dismissOutside);
    document.addEventListener('keydown', dismissEscape);
    return () => {
      document.removeEventListener('pointerdown', dismissOutside);
      document.removeEventListener('focusin', dismissOutside);
      document.removeEventListener('keydown', dismissEscape);
    };
  }, [profileMenu]);
  const [careInitial, setCareInitial] = useState('');
  const [verifyEmail, setVerifyEmail] = useState<'signup' | 'upload' | null>(null);
  const afterVerification = useRef<(() => void) | null>(null);
  useEffect(() => {
    const dialog = mobileNavigation.current;
    if (!dialog) return;
    if (menu && !dialog.open) {
      dialog.showModal();
      // A reopening should start at the top, regardless of the previous scroll.
      dialog.querySelector('nav')?.scrollTo({ top: 0, behavior: 'instant' });
    }
    if (!menu && dialog.open) dialog.close();
  }, [menu, user?.id]);
  useEffect(() => {
    const compact = window.matchMedia('(max-width:680px), (max-width:1100px) and (pointer:coarse) and (hover:none)');
    const close = () => { if (!compact.matches) setMenu(false); };
    compact.addEventListener('change', close);
    return () => compact.removeEventListener('change', close);
  }, []);
  const clearNotice = useCallback(() => setNotice(null), []);
  const change = useCallback(() => setVersion(n => n + 1), []);
  useEffect(() => {
    let active = true;
    const abort = new AbortController();
    const startupTimeout = window.setTimeout(() => {
      abort.abort();
      if (active) setServiceUnavailable(true);
    }, 75_000);
    const captureMailToken = () => {
      const prefix = '#verify-email=';
      if (!location.hash.startsWith(prefix)) return;
      const token = location.hash.slice(prefix.length);
      if (/^[A-Za-z0-9_-]{43}$/.test(token)) setMailToken(token);
      history.replaceState(null, '', location.pathname + location.search);
    };
    captureMailToken();
    window.addEventListener('hashchange', captureMailToken);
    async function openWorkspace() {
      const resetting = location.hash.startsWith('#reset=');
      const identity = resetting ? null : startupSession(abort.signal);
      if (hosted && !collegeDemo && identity) {
        // A valid session response already attests normal mode. Don't start a
        // second request solely because the same response is slow to arrive.
        const session = await identity;
        if (!active || abort.signal.aborted) return;
        if (session && !session.unavailable && session.normalMode) {
          setEmailRequired(true);
          setUser(session.account);
          return;
        }
      }
      // Local/classroom and older backends keep the separate mode check.
      try {
        const result = await api('/status', 'GET', undefined, abort.signal);
        if (!active) return;
        if ((hosted || collegeDemo) && (result?.ok !== true || result.demo !== collegeDemo)) {
          abort.abort();
          setServiceUnavailable(true);
          return;
        }
        setEmailRequired(result?.email_verification_required === true);
        setLocalAdmin(!hosted && !collegeDemo && result.local_admin === true);
        setDemo(!hosted && result.demo === true);
        setHasDemoClinicians(!hosted && (collegeDemo || result.demo_clinicians === true));
        setSource(!hosted && result.source === true);
      } catch {
        if (!active) return;
        if (hosted || collegeDemo) {
          abort.abort();
          setServiceUnavailable(true);
          return;
        }
      }
      let session = await identity;
      if (!active || abort.signal.aborted) return;
      // A proxy can time out while a free backend wakes. Only retry after the
      // separately validated mode check returns, and never retry a normal 401.
      if (hosted && !collegeDemo && session?.unavailable) session = await startupSession(abort.signal);
      if (!active || abort.signal.aborted) return;
      if (session?.unavailable) setServiceUnavailable(true);
      else setUser(session?.account ?? null);
    }
    void openWorkspace().finally(() => window.clearTimeout(startupTimeout));
    return () => {
      active = false;
      abort.abort();
      window.clearTimeout(startupTimeout);
      window.removeEventListener('hashchange', captureMailToken);
    };
  }, []);
  useEffect(() => {
    if (!user) return;
    const path = location.hash.slice(1);
    const valid = navigation[user.role].some(([,items]: any) => items.some(([key]: any) => key === path));
    setPage(valid ? path : entry(user.role));
    setError('');
    const navigate = () => {
      const hash = location.hash.slice(1);
      setPage(navigation[user.role].some(([,items]: any) => items.some(([key]: any) => key === hash)) ? hash : entry(user.role));
      setMenu(false);
    };
    window.addEventListener('hashchange',navigate);
    return () => window.removeEventListener('hashchange',navigate);
  }, [user?.id, user?.role]);

  function signedOut() {
    afterVerification.current = null; setVerifyEmail(null); setAuthMode('login');
    setAccessToken(null);setSnapshot(null);setUser(null);setMailToken('');setPage('');setMenu(false);setProfileMenu(false);
    history.replaceState(null, '', location.pathname === '/register' ? '/workspace' : location.pathname);
  }
  async function logout() {
    try {await api('/auth/logout','POST');signedOut();}
    catch (e) {setNotice({text:(e as Error).message,error:true});}
  }
  useEffect(() => {
    if (user?.role !== 'patient' || emailBlocked || switchingDemo) return;
    const owner = user.id;
    // Start downloading the dashboard while the first workspace read is in flight.
    void loadPatient().catch(() => {});
    const abort = new AbortController();
    let loading = false;
    async function load() {
      if (loading) return;
      loading = true;
      lastWorkspaceRead.current = Date.now();
      try {
        const data = await api('/health/workspace', 'GET', undefined, abort.signal);
        if (!abort.signal.aborted) {setSnapshot({owner, data});setError('');}
      } catch (e: any) {
        if (!abort.signal.aborted && e.name !== 'AbortError') {
          if (e.status === 401) signedOut();
          else setError(e.message);
        }
      } finally {loading = false;}
    }
    refreshWorkspace.current = load;
    void load();
    const prefetch = setTimeout(() => {
      void loadCare().catch(() => {});
      void loadWellness().catch(() => {});
      void loadAssistant().catch(() => {});
      void loadPatientSettings().catch(() => {});
    }, 150);
    const wake = () => { if (!document.hidden) void load(); };
    const interval = setInterval(() => {
      // Keep booking, medication and reminder screens responsive to changes;
      // don't rebuild the full dashboard every 30s while using other modules.
      if (freshOnEntry.has(visibleWorkspacePage.current) || Date.now() - lastWorkspaceRead.current >= 120_000) wake();
    }, 30_000);
    document.addEventListener('visibilitychange', wake);
    return () => {
      abort.abort();
      clearTimeout(prefetch);
      refreshWorkspace.current = null;
      clearInterval(interval);
      document.removeEventListener('visibilitychange', wake);
    };
  }, [user?.id, user?.role, version, emailBlocked, switchingDemo]);
  // Cross-role appointments, prescriptions, notes and reminders stay fresh on entry;
  // ordinary navigation reuses only the snapshot already owned by this session.
  useEffect(() => {
    visibleWorkspacePage.current = page;
    if (freshOnEntry.has(page)) refreshWorkspace.current?.();
  }, [page]);

  const go = (key: string, initial = '') => {
    setCareInitial(initial);setPage(key);setMenu(false);setProfileMenu(false);
    if (location.hash !== '#' + key) location.hash = key;
    window.scrollTo({top:0});
    requestAnimationFrame(() => document.querySelector<HTMLElement>('#main-content')?.focus({preventScroll:true}));
  };
  const run = async (path: string, method: string, data: any, success: string) => {
    try {await api(path,method,data);change();if (success) setNotice({text:success,error:false});}
    catch (e) {setNotice({text:(e as Error).message,error:true});}
  };
  const login = (account: any, newlyRegistered = false) => {
    setSnapshot(null); setUser(account); setPage(entry(account.role));
    if (newlyRegistered && !account.email_verified) setVerifyEmail('signup');
  };
  function withDocumentAccess(action: () => void) {
    if (!hosted || user?.email_verified) { action(); return; }
    afterVerification.current = action;
    setVerifyEmail('upload');
  }
  function skipVerification() {
    afterVerification.current = null;
    setVerifyEmail(null);
  }
  async function verifyComplete() {
    const account = await api('/auth/me');
    if (account?.id !== user?.id || !account.email_verified) throw new Error('Could not confirm the verification. Try signing in again.');
    const action = afterVerification.current;
    skipVerification();
    setUser(account);
    setNotice({text:'Email verified.',error:false});
    action?.();
  }
  const switchDemo = async (role: string) => {
    setSwitchingDemo(true);
    try {
      await api('/auth/logout','POST');
      signedOut();
      login(await api('/demo/' + role,'POST'));
    } catch (e) {setNotice({text:(e as Error).message,error:true});}
    finally {setSwitchingDemo(false);}
  };

  if (serviceUnavailable) return <main className="enrollment"><Brand/><Card title="Sign-in is temporarily unavailable" note={collegeDemo ? "The synthetic demo service is unavailable. No real account was contacted." : "WellNexa couldn't verify that the normal account service is online. Your login details were not checked."}>
    <button type="button" className="text-button" onClick={() => window.location.reload()}>Try again</button>
  </Card></main>;
  if ((user === undefined && collegeDemo) || switchingDemo) return <BootLoading/>;
  if (!user) return <><Auth setUser={login} demo={demo} hasDemoClinicians={hasDemoClinicians} localAdmin={localAdmin} source={source} mode={authMode} connecting={user === undefined}/><Toast value={notice} clear={clearNotice}/></>;
  if (user.role === 'admin' && !localAdmin) return <main className="enrollment"><Brand/><Card title="Admin console unavailable" note="The admin console is available only on an authorized local WellNexa instance.">
    <button type="button" className="button secondary" onClick={logout}>Sign out</button>
  </Card></main>;
  if (emailBlocked) return <><VerifyEmailGate key={user.id} accountId={user.id} email={user.email} requested={user.verification_email_requested === true}
    mailToken={mailToken} onVerified={account => { setMailToken(''); setUser(account); }} onSignOut={logout}/><Toast value={notice} clear={clearNotice}/></>;
  const verificationDialog = verifyEmail && !user.email_verified && <EmailVerificationDialog
    email={user.email} newlyRegistered={verifyEmail === 'signup'} close={skipVerification} onVerified={verifyComplete}/>;
  if (user.needs_mfa) return <main className="enrollment"><Brand/><Card title="Secure your account" note="An authenticator is required for clinician and administrator access.">
    <Mfa setUser={setUser}/><button className="text-button top-gap" onClick={logout}>Sign out</button></Card>{verificationDialog}</main>;
  const role = user.role;
  const activePage = page || entry(role);
  const roleName = role === 'doctor' ? 'Doctor portal' : role === 'admin' ? 'Admin console' : 'Patient portal';
  const dueCount = info?.reminders?.filter((r: any) => r.due).length || 0;
  const initials = user.name.split(/\s+/).filter((part: string) => part !== 'Dr.').slice(0,2).map((part: string) => part[0]).join('').toUpperCase();
  const synthetic = demo && user.email === role + '@wellnexa.example';
  const allOptions = navigation[role].flatMap(([,items]: any) => items);
  const currentLabel = allOptions.find(([key]: any) => key === activePage)?.[1] || roleName;
  const common = {info, user, go, change, run, version, withDocumentAccess};
  const pages: any = {overview:Dashboard, records:Records, medicines:Medicines, care:PatientCare, reminders:PatientCare,
    nutrition:Nutrition, fitness:Fitness, wellness:Wellness, preventive:Preventive, assistant:Assistant, settings:PatientSettings};
  const PatientPage = pages[activePage] || Dashboard;
  const refreshDoctor = async () => {
    try {setUser(await api('/auth/me'));change();} catch (e) {setNotice({text:(e as Error).message,error:true});}
  };
  const mobileLinks = role === 'patient' ? allOptions.filter(([key]: any) => ['overview','records','medicines','care'].includes(key)) : allOptions.slice(0,4);
  function sectionLinks() {
    return navigation[role].map(([group, items]: any, i: number) => (
      <div className="nav-group" key={group || i}>
        {group && <div className="nav-label">{group}</div>}
        {items.map(([key, label, Icon]: any) => <button type="button" key={key} className={'nav-item ' + (activePage === key ? 'nav-active' : '')}
          aria-current={activePage === key ? 'page' : undefined} onClick={() => go(key)}>
          <Icon size={19} aria-hidden="true"/><span>{label}</span>{key === 'reminders' && dueCount > 0 && <small aria-label={dueCount + ' due'}>{dueCount}</small>}
        </button>)}
      </div>
    ));
  }
  const mobileLabels: Record<string, string> = {overview:'Home',records:'Records',medicines:'Medicines',care:'Visits',patients:'Patients',prescriptions:'Prescriptions',users:'Users',verifications:'Verify',audit:'Audit'};
  return <div className="layout" data-workspace-role={role}>
    <a className="skip" href="#main-content" onClick={e => {e.preventDefault();document.getElementById('main-content')?.focus();}}>Skip to content</a>
    <aside className="sidebar" aria-label="Workspace navigation">
      <div className="side-brand"><Brand/></div>
      <div className="portal-label"><span><ShieldCheck size={16} aria-hidden="true"/></span>{roleName}</div>
      <nav aria-label="Workspace sections">{sectionLinks()}</nav>
    </aside>
    <dialog id="workspace-drawer" className="workspace-menu" ref={mobileNavigation} aria-labelledby="workspace-menu-title" onClose={() => setMenu(false)}
      onCancel={event => {event.preventDefault();setMenu(false);}}
      onClick={event => {
        if (event.target !== event.currentTarget) return;
        const {left, right, top, bottom} = event.currentTarget.getBoundingClientRect();
        if (event.clientX < left || event.clientX >= right || event.clientY < top || event.clientY >= bottom) setMenu(false);
      }}>
      <header className="modal-head"><div><h2 id="workspace-menu-title">All sections</h2><p>{roleName}</p></div>
        <button type="button" className="icon-btn" aria-label="Close navigation" onClick={() => setMenu(false)} autoFocus><X size={21}/></button>
      </header>
      <nav aria-label="All workspace sections">{sectionLinks()}</nav>
    </dialog>
    <div className="main-layout">
      <header className="topbar">
        <div className="topbar-left"><button className="icon-btn top-menu" aria-label="Open navigation" aria-haspopup="dialog" aria-controls="workspace-drawer" aria-expanded={menu} onClick={() => setMenu(true)}><Menu size={22}/></button><span>{roleName}</span><span className="crumb-divider" aria-hidden="true">/</span><strong>{currentLabel}</strong></div>
        <div className="top-actions">
          {synthetic && !collegeDemo && <Suspense fallback={null}><Feedback key={user.id} page={activePage} role={role}/></Suspense>}
          {(synthetic || collegeDemo) && <span className="demo-tag" aria-label="Demo workspace">Demo<span className="demo-tag-detail"> workspace</span></span>}
          {role==='patient' && <button className="icon-btn top-bell" aria-label={dueCount ? dueCount + ' due reminders' : 'Reminders'} onClick={() => go('reminders')}><Bell size={20} aria-hidden="true"/>{dueCount>0 && <span className="reminder-count" aria-hidden="true">{dueCount > 99 ? '99+' : dueCount}</span>}</button>}
          <div className="account-wrap" ref={accountDisclosure}>
            <button className="account-button" onClick={() => setProfileMenu(!profileMenu)} aria-expanded={profileMenu} aria-controls="workspace-account-actions"><span className="avatar" aria-hidden="true">{initials}</span><span className="account-name"><strong>{user.name}</strong>{' '}<small>{roleName}</small></span><span className="sr-only">Account menu</span><ChevronDown size={16} aria-hidden="true"/></button>
            <div id="workspace-account-actions" className="account-menu" hidden={!profileMenu}>
              <button onClick={() => go(role==='patient'?'settings':role==='doctor'?'profile':'users')}><Settings size={17}/>{role === 'admin' ? 'User management' : 'Account settings'}</button>
              {synthetic && role !== 'admin' && ['patient','doctor'].filter(r => r!==role).map(r => <button key={r} onClick={() => switchDemo(r)}><UsersRound size={17}/>Open {r} demo</button>)}
              {source && <a href="/api/demo/source" download><Download size={17}/>Download project ZIP</a>}
              <button onClick={logout}><LogOut size={17}/>Sign out</button>
            </div>
          </div>
        </div>
      </header>
      <main className="main-content" id="main-content" tabIndex={-1}>
        {error && <Alert danger>{error} <button className="text-button" onClick={() => {setError('');change();}}>Try again</button></Alert>}
        {role === 'patient' && (!info && activePage !== 'assistant' ? (!error && <WorkspaceLoading message="Loading your health workspace…"/>) :
          <Suspense fallback={<WorkspaceLoading message={activePage === "assistant" ? "Opening Nexa assistant…" : "Opening this section…"}/>}><PatientPage key={user.id + ':' + activePage + (activePage==='care' || activePage==='reminders' ? ':' + careInitial : '')} {...common} initial={careInitial} reminderOnly={activePage==='reminders'} setUser={setUser} signedOut={signedOut}/></Suspense>)}
        {role === 'doctor' && <Suspense fallback={<WorkspaceLoading message="Opening the doctor portal…"/>}><DoctorPortal key={user.id} page={activePage} {...common} change={refreshDoctor}/></Suspense>}
        {role === 'admin' && localAdmin && <Suspense fallback={<div className="loading" role="status">Opening the local admin console…</div>}><AdminPortal key={user.id + ':' + activePage} page={activePage} user={user} change={change} version={version}/></Suspense>}
        {collegeDemo && <p className="footer">College demo: synthetic data only. Do not upload real health records. Visits are simulations.</p>}
        <footer className="footer">WellNexa supports health management and education. For medical decisions, consult a qualified professional. 24/7 emergency help in India: <a href="tel:112">Call 112</a>. WellNexa is not an emergency service.</footer>
      </main>
    </div>
    <nav className="bottom-nav" aria-label="Mobile navigation">{mobileLinks.map(([key,label,Icon]: any) => <button key={key} className={activePage===key?'selected':''} aria-current={activePage===key?'page':undefined} onClick={() => go(key)}><Icon size={18} aria-hidden="true"/><span>{mobileLabels[key] || label}</span></button>)}
      <button type="button" className={menu || !mobileLinks.some(([key]: any) => key === activePage) ? 'selected' : undefined}
        onClick={() => setMenu(true)} aria-expanded={menu} aria-controls="workspace-drawer" aria-haspopup="dialog"><Menu size={19} aria-hidden="true"/><span>More</span></button></nav>
    {role === 'patient' && activePage !== 'assistant' && <Suspense fallback={null}><NexaLauncher key={user.id} openFull={() => go('assistant')}/></Suspense>}
    {verificationDialog}
    <Toast value={notice} clear={clearNotice}/>
  </div>;
}
