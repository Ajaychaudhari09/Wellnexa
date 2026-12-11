'use client';

import { HealthLoading } from './health-loading';
import React, { useEffect, useId, useRef, useState } from 'react';
import { Activity, ArrowUpRight, CalendarDays, Check, CircleAlert, HeartPulse, Plus, ScanLine, X } from 'lucide-react';

import { refreshFailure, retryableRead } from './read-recovery.mjs';

export const API_BASE = (process.env.NEXT_PUBLIC_API_URL || '').replace(/\/$/, '');
const AUTH_BASE = process.env.NEXT_PUBLIC_WELLNEXA_SAME_ORIGIN_AUTH === '1' ? '' : API_BASE;
const recoverableAuth = new Set(['/auth/me','/auth/totp/setup','/auth/totp/confirm','/auth/verify-email/request','/auth/verify-email/confirm']);
let refresh: {task: Promise<Response>; abort: AbortController} | undefined;
let authScope = 0;
let accessToken: string | null = null;
const readCache = new Map<string, { scope: number; data: any }>();
const headers = { 'X-WellNexa-Request': '1' };

export function setAccessToken(token: string | null) {
  accessToken = token;
  authScope += 1;
  readCache.clear();
  refresh?.abort.abort();
  refresh = undefined;
}

async function apiResponse(path: string, method: string, data?: unknown, retry = true, signal?: AbortSignal): Promise<Response> {
  const scope = authScope;
  signal?.throwIfAborted();
  const publicStatus = path === '/status' && method === 'GET' && data === undefined
    && process.env.NEXT_PUBLIC_WELLNEXA_COLLEGE_DEMO !== '1';
  // The normal startup check is public. The hosted classroom still needs its gate cookie.
  const reqHeaders: Record<string, string> = publicStatus ? {} : { ...headers };
  if (accessToken && !publicStatus) reqHeaders['Authorization'] = `Bearer ${accessToken}`;
  const init: RequestInit = { method, credentials: publicStatus ? 'omit' : 'include', headers: reqHeaders, signal };
  if (data instanceof FormData) init.body = data;
  else if (data !== undefined) {
    init.body = JSON.stringify(data);
    reqHeaders['Content-Type'] = 'application/json';
  }
  const endpoint = path.split('?', 1)[0];
  const authRequest = endpoint.startsWith('/auth/');
  const response = await fetch((authRequest ? AUTH_BASE : API_BASE) + '/api' + path, init);
  signal?.throwIfAborted();
  const sessionAbsent = endpoint === '/auth/me' && response.headers.get('X-WellNexa-Refresh') === 'none';
  if (response.status === 401 && !publicStatus && !sessionAbsent && retry && scope === authScope && (!authRequest || recoverableAuth.has(endpoint))) {
    if (!refresh) {
      const abort = new AbortController();
      const rotate = async () => {
        abort.signal.throwIfAborted();
        const res = await fetch(AUTH_BASE + '/api/auth/refresh', { method: 'POST', credentials: 'include', headers, signal: abort.signal });
        if (res.ok) {
          const payload = await res.clone().json().catch(() => ({}));
          if (scope === authScope && typeof payload.access_token === 'string') accessToken = payload.access_token;
        }
        return res;
      };
      // A tab must not use a token another tab is in the middle of rotating.
      const rotateWithLock = async (): Promise<Response> => navigator.locks
        ? await navigator.locks.request('wellnexa-auth-refresh', rotate)
        : await rotate();
      const task = rotateWithLock().finally(() => { if (refresh?.task === task) refresh = undefined; });
      refresh = {task, abort};
    }
    const rotated = await refresh.task;
    signal?.throwIfAborted();
    if (scope !== authScope) throw new DOMException('Session changed', 'AbortError');
    if (rotated.ok) return apiResponse(path, method, data, false, signal);
    const failure = refreshFailure(rotated.status);
    if (failure) throw failure;
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const fields = body.fields?.map((field: any) => [field.field, field.message].filter(Boolean).join(' — ')).join(' ');
    const error = new Error(fields || body.detail || 'Please try again.');
    const existingDocumentId = path === '/health/documents' && method === 'POST' && response.status === 409
      && typeof body.existing_id === 'string' && /^[a-f0-9]{32}$/.test(body.existing_id) ? body.existing_id : undefined;
    Object.assign(error, { status: response.status, mfa: body.mfa_required, existingDocumentId,
      normalMode: endpoint === '/auth/me' && response.headers.get('X-WellNexa-Workspace-Mode') === 'normal' });
    throw error;
  }
  return response;
}

export async function api(path: string, method = 'GET', data?: unknown, signal?: AbortSignal): Promise<any> {
  const scope = authScope;
  const result = await (await apiResponse(path, method, data, true, signal)).json();
  signal?.throwIfAborted();
  if (scope !== authScope) throw new DOMException('Session changed', 'AbortError');
  if (path === '/education/gemini-choice' && method === 'PUT') {
    const cached = readCache.get('/education/ml-status');
    if (cached?.scope === scope && (result?.choice === 'regular' || result?.choice === 'public-wellness-v1')) {
      readCache.set('/education/ml-status', {scope, data: {...cached.data, gemini_choice: result.choice}});
    }
  }
  if (path === '/auth/logout' || (path === '/account' && method === 'DELETE')) {
    setAccessToken(null);
  } else if (result && typeof result === 'object' && typeof result.access_token === 'string') {
    setAccessToken(result.access_token);
  }
  return result;
}

export async function startupSession(signal: AbortSignal) {
  try {
    const response = await apiResponse('/auth/me?startup=1', 'GET', undefined, true, signal);
    const account = await response.json();
    return {account: account?.signed_out === true ? null : account, unavailable: false,
      normalMode: response.headers.get('X-WellNexa-Workspace-Mode') === 'normal'};
  } catch (error: any) {
    return {account:null, unavailable:error.status !== 401, normalMode:error.status === 401 && error.normalMode === true};
  }
}

export async function readOriginalDocument(id: string, expected: string, signal?: AbortSignal) {
  if (!['application/pdf', 'image/jpeg', 'image/png', 'image/webp'].includes(expected)) {
    throw new Error('This file type cannot be previewed.');
  }
  const response = await apiResponse('/health/documents/' + encodeURIComponent(id) + '/download?inline=true', 'GET', undefined, true, signal);
  if (response.headers.get('content-type')?.split(';')[0] !== expected) {
    throw new Error('The server did not return the expected document.');
  }
  return response.blob();
}

export async function downloadAccountExport(format: 'json' | 'pdf') {
  const response = await apiResponse('/account/export/' + format, 'GET');
  const expected = format === 'json' ? 'application/json' : 'application/pdf';
  if (!response.headers.get('content-type')?.startsWith(expected)) {
    throw new Error('The server did not return the expected export.');
  }
  downloadBlob(await response.blob(), 'wellnexa-health.' + format);
}

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  try {
    const link = Object.assign(document.createElement('a'), { href: url, download: filename });
    document.body.append(link);
    try { link.click(); } finally { link.remove(); }
  } finally {
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}

export function useLoad(path: string | null, version: number | string = 0, keepPrevious = false, retryReads = false) {
  const key = path === null ? '' : path + ':' + version;
  const [state, set] = useState<{key: string; path: string; data: any; error: string; pending: boolean}>();
  useEffect(() => {
    if (!path) return;
    const scope = authScope;
    const abort = new AbortController();
    let retryTimer: ReturnType<typeof setTimeout> | undefined;
    const read = (attempt: number) => {
      api(path, 'GET', undefined, abort.signal).then(data => {
        if (!abort.signal.aborted) {
          if (scope === authScope) readCache.set(path, { scope, data });
          set({key, path, data, error: '', pending: false});
        }
      })
        .catch(error => {
          if (abort.signal.aborted || error.name === 'AbortError') return;
          if (retryReads && attempt < 2 && retryableRead(error)) {
            retryTimer = setTimeout(() => read(attempt + 1), 1500 * 2 ** attempt);
            return;
          }
          set(previous => ({key, path, data: keepPrevious && previous?.path === path ? previous.data : null, error: error.message, pending: false}));
        });
    };
    read(0);
    return () => { abort.abort(); clearTimeout(retryTimer); };
  }, [path, key, keepPrevious, retryReads]);
  if (state?.key === key) return state;
  if (keepPrevious && state?.path === path && state?.data) return {...state, error: '', pending: false};
  const cached = path ? readCache.get(path) : undefined;
  if (cached && cached.scope === authScope) return {key, path: path!, data: cached.data, error: '', pending: false};
  return {data: null, error: '', pending: true};
}

export const count = (n: number) => Intl.NumberFormat('en-IN', { maximumFractionDigits: 1 }).format(n);
export const day = (d?: string) => d ? new Date(d.slice(0, 10) + 'T12:00:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) : '—';
export const when = (t?: number, tz?: string) => t ? new Date(t * 1000).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short', timeZone: tz }) : '—';
export const todayBrowser = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
export const after = (date: string, days: number) => new Date(Date.parse(date) + days * 86400000).toISOString().slice(0, 10);
export const list = (s: unknown) => String(s || '').split(',').map(item => item.trim()).filter(Boolean);
export const number = (s: unknown) => s === '' || s === null || s === undefined ? null : Number(s);
export const title = (s: string) => s.replaceAll('_', ' ').replace(/^./, c => c.toUpperCase());
export const units: Record<string, string> = { steps: 'steps', exercise: 'min', sleep: 'hr', water: 'L', weight: 'kg', systolic: 'mmHg', diastolic: 'mmHg', glucose: 'mg/dL', pulse: 'bpm' };

export function Brand({ compact = false }) {
  return <div className="brand"><span className="brand-icon"><HeartPulse size={22} strokeWidth={2.2}/></span>{!compact && <span>WellNexa<span className="brand-period">.</span></span>}</div>;
}

export function PageHead({ title: text, description, children }: any) {
  return <div className="page-head"><div><h1>{text}</h1>{description && <p>{description}</p>}</div>{children && <div className="action-row">{children}</div>}</div>;
}

export function Card({ title: text, note, action, children, className = '' }: any) {
  return <section className={'card ' + className}>
    {(text || action) && <header className="card-head"><div>{text && <h2>{text}</h2>}{note && <p>{note}</p>}</div>{action}</header>}
    {children}
  </section>;
}

export function Empty({ children, action, Icon = ScanLine }: any) {
  return <div className="empty"><span className="empty-icon"><Icon size={22}/></span><p>{children}</p>{action}</div>;
}

export function State({ state, children }: any) {
  if (state.pending) return <HealthLoading message="Loading…"/>;
  if (state.error) return <div className="alert danger" role="alert"><CircleAlert size={18}/>{state.error}</div>;
  return children(state.data);
}

export function Pill({ value }: { value: string }) {
  const variant = ['approved', 'verified', 'taken', 'completed', 'within range', 'scheduled', 'active'].includes(value.toLowerCase()) ? 'good' :
    ['requested', 'queued', 'needs_review', 'refill', 'pending'].includes(value.toLowerCase()) ? 'warm' :
    ['revoked', 'cancelled', 'failed', 'above range', 'below range', 'declined', 'missed'].includes(value.toLowerCase()) ? 'bad' : '';
  return <span className={'pill ' + variant}>{title(value)}</span>;
}

export function LinkButton({ children, onClick }: any) {
  return <button type="button" className="text-button" onClick={onClick}>{children}<ArrowUpRight size={15}/></button>;
}

export function Add({ children, onClick }: any) {
  return <button type="button" className="button primary" onClick={onClick}><Plus size={18}/>{children}</button>;
}

export function Field({ label, options, area, hint, ...props }: any) {
  const uid = useId();
  const inputId = props.id || uid;
  const hintId = uid + '-hint';
  const labelId = uid + '-label';
  const described = [props['aria-describedby'], hint && hintId].filter(Boolean).join(' ') || undefined;
  const control = {...props, id:inputId, 'aria-describedby':described,
    'aria-labelledby': props['aria-labelledby'] || (props['aria-label'] ? undefined : labelId)};
  return <div className="field">
    <label htmlFor={inputId}><span id={labelId}>{label}</span>{props.required && <span className="req" aria-hidden="true"> *</span>}</label>
    {options ? <select {...control}>{options.map((option: any) => {
      const [value, label] = Array.isArray(option) ? option : [option, title(String(option))];
      return <option value={value} key={value}>{label}</option>;
    })}</select> : area ? <textarea rows={3} maxLength={4000} {...control}/> : <input {...control}/>}
    {hint && <small id={hintId}>{hint}</small>}
  </div>;
}

type ModalSize = 'compact' | 'standard' | 'wide';

export function Modal({ title: text, close, children, size = 'standard' }: {
  title: string;
  close: () => void;
  children: React.ReactNode;
  size?: ModalSize;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const dialog = ref.current;
    const returnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    dialog?.showModal();
    return () => {
      dialog?.close();
      // React may remove the dialog before the browser restores focus.
      requestAnimationFrame(() => {
        if (document.activeElement === document.body && returnFocus?.isConnected && returnFocus.getClientRects().length) {
          returnFocus.focus({preventScroll: true});
        }
      });
    };
  }, []);
  return <dialog className="app-modal" data-size={size} ref={ref}
    onCancel={(event) => { event.preventDefault(); close(); }} aria-labelledby={titleId}>
    <header className="modal-head"><h2 id={titleId}>{text}</h2><button type="button" className="icon-btn" aria-label="Close dialog" onClick={close}><X size={20}/></button></header>
    <div className="modal-body">{children}</div>
  </dialog>;
}

export function Form({ onSave, children, label = 'Save changes', className = '', onDone, submitDisabled = false }: any) {
  const [error, setError] = useState('');
  const [fieldError, setFieldError] = useState('');
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);
  const errorMessage = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (error) errorMessage.current?.focus();
  }, [error]);
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current || submitDisabled) return;
    const form = new FormData(event.currentTarget);
    submitting.current = true;
    setBusy(true);
    setError('');
    try {
      await onSave(Object.fromEntries(form), form);
      onDone?.();
    } catch (err) { setError((err as Error).message); }
    finally { submitting.current = false; setBusy(false); }
  }
  return <form onSubmit={submit} onInput={() => {if (fieldError) setFieldError('');}}
    onInvalid={(event: React.FormEvent<HTMLFormElement>) => {
      event.preventDefault();
      const first = event.currentTarget.querySelector<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>(
        'input:invalid, select:invalid, textarea:invalid');
      if (!first || event.target !== first) return;
      if (!first.hasAttribute('data-inline-error')) {
        const label = first.labels?.[0]?.textContent?.trim().replace(/\s*\*$/, '');
        setFieldError([label, first.validationMessage || 'Check this field.'].filter(Boolean).join(': '));
      }
      first.focus();
    }} className={'form ' + className} aria-busy={busy}>
    {children}
    {fieldError && <p className="alert danger" role="alert">{fieldError}</p>}
    {error && <p className="alert danger" role="alert" ref={errorMessage} tabIndex={-1}>{error}</p>}
    <button type="submit" disabled={busy || submitDisabled} className="button primary form-submit">{busy ? 'Saving…' : label}</button>
  </form>;
}

export function DialogForm({ title: text, close, onSave, onDone, label, children, size }: any) {
  return <Modal title={text} close={close} size={size}><Form onSave={onSave} label={label} onDone={() => { close(); onDone?.(); }}>{children}</Form></Modal>;
}

export function Confirm({ title: text, children, label = 'Confirm', onSave, close, onDone }: any) {
  return <DialogForm title={text} close={close} onSave={onSave} onDone={onDone} label={label} size="compact"><p className="muted">{children}</p></DialogForm>;
}

export function Chart({ points, labels, legend, height = 155, style = 'bars' }: {points: (number|null)[]; labels?: string[]; legend?: string; height?: number; style?: 'bars' | 'line'}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const target = canvas.current;
    if (!target) return;
    function draw() {
      const node = target!;
      const width = node.clientWidth;
      if (width < 16) return;
      const ratio = window.devicePixelRatio || 1;
      node.width = width * ratio;
      node.height = height * ratio;
      const ctx = node.getContext('2d')!;
      ctx.scale(ratio, ratio);
      const bottom = height - 27, top = 9;
      const observed = points.filter((v): v is number => v !== null && Number.isFinite(v));
      const minimum = style === 'line' && observed.length ? Math.min(...observed) : Math.min(...observed, 0);
      const theme = getComputedStyle(node);
      const accent = theme.getPropertyValue('--chart-accent').trim() || '#20615f';
      const softAccent = theme.getPropertyValue('--chart-muted').trim() || '#a7c6c4';
      const maximum = Math.max(...observed, minimum + 1);
      const spread = (maximum - minimum) * 1.13 || 1;
      const step = (width - 14) / Math.max(1, points.length);
      ctx.strokeStyle = theme.getPropertyValue('--line').trim() || '#e0e8e6';
      for (let row = 0; row < 4; row++) {
        const y = top + (bottom - top) * row / 3;
        ctx.beginPath(); ctx.moveTo(5, y); ctx.lineTo(width - 5, y); ctx.stroke();
      }
      const coords: ([number, number] | null)[] = [];
      const labelStride = Math.max(1, Math.ceil(45 / step));
      points.forEach((point, i) => {
        const x = 7 + (i + .5) * step;
        if (point !== null && Number.isFinite(point)) {
          const y = (bottom - 2) - (bottom - top - 5) * (point - minimum) / spread;
          if (style === 'line') coords.push([x, y - 4]);
          else {
            const w = Math.min(step * .55, 40);
            ctx.fillStyle = i === points.length - 1 ? accent : softAccent;
            ctx.beginPath(); ctx.roundRect(x - w / 2, y, w, Math.max(2, bottom - y), [5, 5, 0, 0]); ctx.fill();
          }
        } else if (style === 'line') coords.push(null);
        if (labels && (i % labelStride === 0 || i === points.length - 1)
            && (i === points.length - 1 || i === 0 || points.length - 1 - i >= labelStride)) {
          ctx.textAlign = 'center'; ctx.font = '11px system-ui';
          ctx.fillStyle = theme.getPropertyValue('--muted').trim() || '#475f5c';
          ctx.fillText(labels[i] || '', x, height - 6, Math.max(6, Math.min(step * labelStride - 4, (x - 2) * 2, (width - x - 2) * 2)));
        }
      });
      if (coords.length) {
        ctx.strokeStyle = accent; ctx.lineWidth = 2.5; ctx.beginPath();
        let connected = false;
        coords.forEach((point) => {
          if (!point) { connected = false; return; }
          const [x, y] = point;
          if (connected) ctx.lineTo(x, y); else ctx.moveTo(x, y);
          connected = true;
        });
        ctx.stroke();
        ctx.fillStyle = accent;
        coords.forEach((point) => { if (point) { ctx.beginPath(); ctx.arc(point[0], point[1], 3, 0, Math.PI * 2); ctx.fill(); }});
      }
    }
    const observer = new ResizeObserver(draw);
    observer.observe(target);
    draw();
    return () => observer.disconnect();
  }, [points, labels, height, style]);
  return <figure className="chart"><canvas ref={canvas} height={height} role="img" aria-label={(legend || 'Trend') + '. ' + points.map((v, i) => (labels?.[i] || i + 1) + ': ' + (v ?? 'no entry')).join(', ')}/>
    {legend && <figcaption>{legend}</figcaption>}
  </figure>;
}

export function Alert({ children, danger = false }: any) {
  return <div className={'alert ' + (danger ? 'danger' : '')} role={danger ? 'alert' : 'status'}><CircleAlert size={18}/><div>{children}</div></div>;
}

export function Emergency({ crisis = false }: any) {
  return <Alert danger><strong>Get immediate support</strong><p>If you may be in immediate danger in India, call <a href="tel:112">112</a>, call <a href="tel:108">108</a> for an ambulance, or go to your nearest emergency department.</p>
    {crisis && <p>For mental health support, call Tele-MANAS at <a href="tel:+9114416?oai_link_source=model_response_hotline">14416</a>.</p>}</Alert>;
}

export function Progress({ value, max, label }: any) {
  return <progress max={Math.max(max, 1)} value={Math.min(max, value)} aria-label={label}/>;
}

export function Row({ Icon = Activity, title: text, note, children }: any) {
  return <div className="data-row"><span className="row-icon"><Icon size={18}/></span><div className="row-label"><strong>{text}</strong>{note && <small>{note}</small>}</div>{children && <div className="row-end">{children}</div>}</div>;
}

export function AppointmentRow({ item, role, tz, children }: any) {
  return <Row Icon={CalendarDays} title={role === 'doctor' ? item.patient_name : item.doctor_name || item.external || 'Clinician'}
    note={when(item.when, tz) + (item.reason ? ' · ' + item.reason : '')}><Pill value={item.status}/>{children}</Row>;
}

export function successToast(set: any, text: string) { set({text, error: false}); }
export function Toast({ value, clear }: any) {
  useEffect(() => {
    if (!value) return;
    const id = window.setTimeout(clear, 4500);
    return () => window.clearTimeout(id);
  }, [value, clear]);
  return value && <div className={'toast ' + (value.error ? 'toast-error' : '')} role="status"><Check size={18}/>{value.text}
    <button className="icon-btn" aria-label="Dismiss message" onClick={clear}><X size={16}/></button></div>;
}
