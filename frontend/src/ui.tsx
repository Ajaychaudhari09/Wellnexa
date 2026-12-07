'use client';

import React, { useEffect, useId, useRef, useState } from 'react';
import { Activity, ArrowUpRight, CalendarDays, Check, CircleAlert, HeartPulse, Plus, ScanLine, X } from 'lucide-react';

import { refreshFailure, retryableRead } from './read-recovery.mjs';

export const API_BASE = (process.env.NEXT_PUBLIC_API_URL || '').replace(/\/$/, '');
const AUTH_BASE = process.env.NEXT_PUBLIC_WELLNEXA_SAME_ORIGIN_AUTH === '1' ? '' : API_BASE;
const recoverableAuth = new Set(['/auth/me','/auth/totp/setup','/auth/totp/confirm','/auth/verify-email/request','/auth/verify-email/confirm']);
let refresh: Promise<Response> | undefined;
let accessToken: string | null = null;
const headers = { 'X-WellNexa-Request': '1' };

export function setAccessToken(token: string | null) {
  accessToken = token;
}

async function apiResponse(path: string, method: string, data?: unknown, retry = true, signal?: AbortSignal): Promise<Response> {
  const reqHeaders: Record<string, string> = { ...headers };
  if (accessToken) reqHeaders['Authorization'] = `Bearer ${accessToken}`;
  const init: RequestInit = { method, credentials: 'include', headers: reqHeaders, signal };
  if (data instanceof FormData) init.body = data;
  else if (data !== undefined) {
    init.body = JSON.stringify(data);
    reqHeaders['Content-Type'] = 'application/json';
  }
  const authRequest = path.startsWith('/auth/');
  const response = await fetch((authRequest ? AUTH_BASE : API_BASE) + '/api' + path, init);
  if (response.status === 401 && retry && (!authRequest || recoverableAuth.has(path))) {
    if (!refresh) {
      const rotate = async () => {
        const res = await fetch(AUTH_BASE + '/api/auth/refresh', { method: 'POST', credentials: 'include', headers });
        if (res.ok) {
          const payload = await res.clone().json().catch(() => ({}));
          if (typeof payload.access_token === 'string') accessToken = payload.access_token;
        }
        return res;
      };
      // A tab must not use a token another tab is in the middle of rotating.
      const rotateWithLock = async (): Promise<Response> => navigator.locks
        ? await navigator.locks.request('wellnexa-auth-refresh', rotate)
        : await rotate();
      refresh = rotateWithLock().finally(() => { refresh = undefined; });
    }
    const rotated = await refresh;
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
    Object.assign(error, { status: response.status, mfa: body.mfa_required, existingDocumentId });
    throw error;
  }
  return response;
}

export async function api(path: string, method = 'GET', data?: unknown): Promise<any> {
  const result = await (await apiResponse(path, method, data)).json();
  if (path === '/auth/logout' || (path === '/account' && method === 'DELETE')) {
    accessToken = null;
  } else if (result && typeof result === 'object' && typeof result.access_token === 'string') {
    accessToken = result.access_token;
  }
  return result;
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

export function useLoad(path: string | null, version: number = 0, keepPrevious = false, retryReads = false) {
  const key = path === null ? '' : path + ':' + version;
  const [state, set] = useState<{key: string; path: string; data: any; error: string; pending: boolean}>();
  useEffect(() => {
    let current = true;
    if (!path) return;
    let retryTimer: ReturnType<typeof setTimeout> | undefined;
    const read = (attempt: number) => {
      api(path).then(data => { if (current) set({key, path, data, error: '', pending: false}); })
        .catch(error => {
          if (!current) return;
          if (retryReads && attempt < 2 && retryableRead(error)) {
            retryTimer = setTimeout(() => read(attempt + 1), 1500 * 2 ** attempt);
            return;
          }
          set(previous => ({key, path, data: keepPrevious && previous?.path === path ? previous.data : null, error: error.message, pending: false}));
        });
    };
    read(0);
    return () => { current = false; clearTimeout(retryTimer); };
  }, [path, key, keepPrevious, retryReads]);
  return state?.key === key ? state : keepPrevious && state?.path === path && state?.data
    ? {...state, error: '', pending: false} : {data: null, error: '', pending: true};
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
  if (state.pending) return <div className="loading" role="status">Loading…</div>;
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
  return <label className="field"><span>{label}{props.required && <span className="req"> *</span>}</span>
    {options ? <select {...props}>{options.map((option: any) => {
      const [value, label] = Array.isArray(option) ? option : [option, title(String(option))];
      return <option value={value} key={value}>{label}</option>;
    })}</select> : area ? <textarea rows={3} maxLength={4000} {...props}/> : <input {...props}/>}
    {hint && <small>{hint}</small>}
  </label>;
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
    dialog?.showModal();
    return () => { dialog?.close(); };
  }, []);
  return <dialog className="app-modal" data-size={size} ref={ref}
    onCancel={(event) => { event.preventDefault(); close(); }} aria-labelledby={titleId}>
    <header className="modal-head"><h2 id={titleId}>{text}</h2><button type="button" className="icon-btn" aria-label="Close dialog" onClick={close}><X size={20}/></button></header>
    <div className="modal-body">{children}</div>
  </dialog>;
}

export function Form({ onSave, children, label = 'Save changes', className = '', onDone }: any) {
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) return;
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
  return <form onSubmit={submit} className={'form ' + className}>
    {children}
    {error && <p className="alert danger" role="alert">{error}</p>}
    <button type="submit" disabled={busy} className="button primary form-submit">{busy ? 'Saving…' : label}</button>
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
      const ratio = window.devicePixelRatio || 1;
      node.width = width * ratio;
      node.height = height * ratio;
      const ctx = node.getContext('2d')!;
      ctx.scale(ratio, ratio);
      const bottom = height - 27, top = 9;
      const observed = points.filter((v): v is number => v !== null);
      const minimum = style === 'line' ? Math.min(...observed, Infinity) : Math.min(...observed, 0);
      const maximum = Math.max(...observed, minimum + 1);
      const spread = (maximum - minimum) * 1.13 || 1;
      const step = (width - 14) / Math.max(1, points.length);
      ctx.strokeStyle = '#ece9f1';
      for (let row = 0; row < 4; row++) {
        const y = top + (bottom - top) * row / 3;
        ctx.beginPath(); ctx.moveTo(5, y); ctx.lineTo(width - 5, y); ctx.stroke();
      }
      const coords: [number, number][] = [];
      points.forEach((point, i) => {
        const x = 7 + (i + .5) * step;
        if (point !== null) {
          const y = (bottom - 2) - (bottom - top - 5) * (point - minimum) / spread;
          if (style === 'line') coords.push([x, y - 4]);
          else {
            const w = Math.min(step * .55, 40);
            ctx.fillStyle = i === points.length - 1 ? '#5b43a7' : '#d4c8f4';
            ctx.beginPath(); ctx.roundRect(x - w / 2, y, w, Math.max(2, bottom - y), [5, 5, 0, 0]); ctx.fill();
          }
        }
        if (labels && (points.length <= 10 || i % 5 === 0 || i === points.length - 1)) {
          ctx.textAlign = 'center'; ctx.font = '11px system-ui'; ctx.fillStyle = '#665f73'; ctx.fillText(labels[i] || '', x, height - 6);
        }
      });
      if (coords.length) {
        ctx.strokeStyle = '#5b43a7'; ctx.lineWidth = 2.5; ctx.beginPath();
        coords.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)); ctx.stroke();
        ctx.fillStyle = '#5b43a7';
        coords.forEach(([x, y]) => { ctx.beginPath(); ctx.arc(x, y, 3, 0, Math.PI * 2); ctx.fill(); });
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
