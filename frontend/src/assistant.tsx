'use client';
import React, { useEffect, useId, useMemo, useRef, useState } from 'react';
import { BookOpen, Clipboard, Cpu, MessageSquare, Plus, Send, Sparkles, Trash2 } from 'lucide-react';
import { Alert, api, Confirm, Emergency, useLoad } from './ui';

import { NexaMascot } from './nexa-mascot';

import './nexa-chat.css';

const topics = [
  { label: 'Meal plan', question: 'Give me a simple one-day vegetarian meal plan' },
  { label: 'Mental wellness', question: 'Guide me through a short everyday stress routine' },
  { label: 'Sleep', question: 'What supports healthy sleep?' },
  { label: 'Activity', question: 'What counts as physical activity?' },
  { label: 'Nutrition', question: 'What foods contain protein and fiber?' },
  { label: 'Hydration', question: 'What are practical tips for staying hydrated?' },
];
const HEALTH_OVERVIEW = 'Summarize my saved health overview';
const recordExamples = [
  HEALTH_OVERVIEW,
  'Summarize my latest confirmed lab report',
  'Show my fitness over the past 7 days',
  'Show my mood and stress check-ins',
  'Show my medicine doses today',
  'Show my latest recorded blood pressure',
  'Show my food and fitness today',
  'When is my next appointment?',
  'Show my medicine and appointment reminders',
];

const answerLabels = new Map<string, string>([
  ['gemini_grounded', 'Gemini selected from reviewed sources'],
  ['ollama_ranked', 'Local model-ranked summary'],
  ['safety_refusal', 'Safety guidance'],
  ['workspace_navigation', 'WellNexa shortcut'],
  ['unavailable_fallback', 'Could not find a reviewed answer'],
]);

const GEMINI_CONSENT = 'public-wellness-v1';
type GeminiChoice = 'pending' | 'regular' | 'gemini';

function useGeminiChoice(eligible: boolean, savedChoice: unknown) {
  const [saved, setSaved] = useState<GeminiChoice | null>(null);
  const choice = saved ?? (savedChoice === GEMINI_CONSENT ? 'gemini' : savedChoice === 'regular' ? 'regular' : 'pending');
  const [show, setShow] = useState(false);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const writing = useRef(false);
  function withChoice(send: (useGemini: boolean) => void) {
    send(eligible && choice === 'gemini');
  }
  function cancel() {
    if (writing.current) return;
    setShow(false); setError('');
  }
  async function choose(next: Exclude<GeminiChoice, 'pending'>) {
    if (writing.current) return;
    writing.current = true;
    setSaving(true); setError('');
    try {
      await api('/education/gemini-choice', 'PUT', { choice: next === 'gemini' ? GEMINI_CONSENT : 'regular' });
      setSaved(next); setShow(false);
    } catch (err) { setError((err as Error).message); }
    finally { writing.current = false; setSaving(false); }
  }
  return { choice, withChoice, choose, show, saving, error, cancel, review: () => { setError(''); setShow(true); } };
}

function GeminiOptions({ eligible, control }: { eligible: boolean; control: ReturnType<typeof useGeminiChoice> }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useId();
  useEffect(() => {
    const node = dialog.current;
    if (eligible && control.show && node && !node.open) node.showModal();
    return () => { node?.close(); };
  }, [eligible, control.show]);
  return (
    <>
      <p className="nexa-meta">
        <a href="/terms/nexa" target="_blank" rel="noreferrer">Nexa terms &amp; privacy</a>
        {eligible && control.choice === 'gemini' && <> · <button type="button" className="text-button" disabled={control.saving} onClick={() => void control.choose('regular')}>Turn off Gemini</button></>}
        {eligible && control.choice !== 'gemini' && <> · <button type="button" className="text-button" onClick={control.review}>{control.choice === 'pending' ? 'Set up optional Gemini' : 'Review Gemini choice'}</button></>}
      </p>
      {!control.show && control.error && <Alert danger>{control.error}</Alert>}
      <dialog ref={dialog} aria-labelledby={title} onCancel={e => { e.preventDefault(); control.cancel(); }}>
        <header className="modal-head"><h2 id={title}>Use optional Gemini?</h2></header>
        <p>Available only to invited adults (18+). Google Gemini may rank reviewed public wellness excerpts. It does not receive your question, chat history, account details or health records.</p>
        <p>Regular Nexa works without Gemini. We save your choice to your account, and you can change it any time.</p>
        <p><a href="/terms/nexa" target="_blank" rel="noreferrer">Read the Nexa terms and privacy notice</a></p>
        {control.error && <Alert danger>{control.error}</Alert>}
        <div className="nexa-dialog-actions">
          <button type="button" className="button secondary" autoFocus disabled={control.saving} onClick={() => void control.choose('regular')}>Use regular Nexa</button>
          <button type="button" className="button primary" disabled={control.saving} onClick={() => void control.choose('gemini')}>I’m 18+ and agree</button>
        </div>
      </dialog>
    </>
  );
}

const LEGACY_CHAT = 'previous';
const threadKey = (item: any) => item.thread_id || LEGACY_CHAT;
const newThread = () => crypto.randomUUID().replace(/-/g, '');

export function Assistant({ version, change, go }: any) {
  const history = useLoad('/education/chat', version, true);
  const mlStatus = useLoad('/education/ml-status', version, true);
  const eligible = mlStatus.data?.gemini_consent_version === GEMINI_CONSENT;
  const threadsEnabled = mlStatus.data?.chat_threads === true;
  const gemini = useGeminiChoice(eligible, mlStatus.data?.gemini_choice);
  const [question, setQuestion] = useState('');
  const [own, setOwn] = useState(false);
  const [clear, setClear] = useState(false);
  const [busy, setBusy] = useState(false);
  const sending = useRef(false);
  const [error, setError] = useState('');
  const [recent, setRecent] = useState<any[]>([]);
  const [historyCleared, setHistoryCleared] = useState(false);
  const [activeThread, setActiveThread] = useState<string | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const input = useRef<HTMLTextAreaElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const groups = useMemo(() => {
    const all = new Map<string, any>();
    for (const item of [...(historyCleared ? [] : history.data || []), ...recent]) all.set(item.id, item);
    const byThread = new Map<string, any[]>();
    for (const item of [...all.values()].sort((a, b) => a.created - b.created)) {
      const key = threadKey(item);
      byThread.set(key, [...(byThread.get(key) || []), item]);
    }
    return [...byThread].sort((a, b) => b[1][b[1].length - 1].created - a[1][a[1].length - 1].created);
  }, [history.data, historyCleared, recent]);
  const current = activeThread || groups[0]?.[0] || null;
  const messages = groups.find(([key]) => key === current)?.[1] || [];

  useEffect(() => {
    const target = end.current?.parentElement;
    if (target) target.scrollTop = target.scrollHeight;
  }, [current, messages.length, busy]);

  async function send(value: string, records: boolean, useGemini: boolean) {
    const clean = value.trim();
    if (!clean || sending.current) return;
    sending.current = true;
    const thread = current || newThread();
    setActiveThread(threadsEnabled ? thread : LEGACY_CHAT);
    setBusy(true); setError('');
    try {
      const item = await api('/education/chat', 'POST', {
        question: clean, use_records: records,
        ...(threadsEnabled && thread !== LEGACY_CHAT ? { thread_id: thread } : {}),
        ...(useGemini && !records ? { gemini_consent: GEMINI_CONSENT } : {}),
      });
      setRecent(items => [...items, item]); setQuestion('');
      if (clean === HEALTH_OVERVIEW) setOwn(false);
    } catch (err) { setError((err as Error).message); }
    finally { sending.current = false; setBusy(false); input.current?.focus(); }
  }

  function startNew() {
    setActiveThread(newThread()); setQuestion(''); setOwn(false); setError(''); setShowHistory(false);
    input.current?.focus();
  }

  return (
    <section className="nexa-shell" data-empty={!messages.length} aria-label="Nexa conversations">
      <aside className={'nexa-history' + (showHistory ? ' nexa-history-open' : '')} aria-label="Chat history">
        <div className="nexa-history-head">
          <strong>Chat history</strong>
          <button type="button" className="button secondary" onClick={startNew} disabled={!threadsEnabled || busy}><Plus size={16} /> New chat</button>
        </div>
        <div className="nexa-history-items">
          {history.pending && !groups.length && <p role="status">Loading chats…</p>}
          {!history.pending && !groups.length && <p>No saved chats yet.</p>}
          {history.error && <Alert danger>{history.error}</Alert>}
          {groups.map(([key, items]) => (
            <button type="button" key={key} className="nexa-history-item" disabled={busy} aria-current={current === key ? 'true' : undefined} onClick={() => {
              setActiveThread(key); setQuestion(''); setOwn(false); setError(''); setShowHistory(false); input.current?.focus();
            }}>
              <MessageSquare size={16} aria-hidden="true" />
              <span title={key === LEGACY_CHAT ? 'Earlier questions' : items[0].question}>{key === LEGACY_CHAT ? 'Earlier questions' : items[0].question}</span>
              <small>{items.length}</small>
            </button>
          ))}
        </div>
        {!!groups.length && <button type="button" className="text-button nexa-history-clear" onClick={() => setClear(true)} disabled={busy}><Trash2 size={15}/> Clear all chats</button>}
      </aside>
      <div className="nexa-chat">
        <header className="nexa-chat-head">
          <NexaMascot size={42} />
          <div><h1>Nexa AI health assistant</h1><p>General wellness education with reviewed sources</p></div>
          <button type="button" className="button secondary nexa-history-toggle" aria-expanded={showHistory} onClick={() => setShowHistory(!showHistory)}><MessageSquare size={16} /> History</button>
        </header>
        <div className="nexa-transcript" role="log" aria-label="Conversation" aria-live="polite" aria-busy={busy}>
          {!messages.length && (
            <div className="nexa-welcome">
              <h2>What’s on your mind?</h2>
              <p>Ask about wellness, find a section such as Health records, or turn on saved records to ask about your own activity.</p>
              <div className="nexa-suggestions" aria-label="Example questions">
                <button type="button" className="button secondary" onClick={() => { setOwn(true); setQuestion(HEALTH_OVERVIEW); input.current?.focus(); }}>
                  <Sparkles size={16} /> Summarize my saved health
                </button>
                {topics.map(({ question: example }) => (
                <button type="button" className="button secondary" key={example} onClick={() => { setOwn(false); setQuestion(example); input.current?.focus(); }}>
                  <BookOpen size={16} />{example}
                </button>
              ))}</div>
            </div>
          )}
          {messages.map(item => <NexaAnswer key={item.id} item={item} openReport={id => go('records', id)} />)}
          {busy && <p className="nexa-typing" role="status">{own ? 'Checking your saved records…' : 'Checking reviewed sources…'}</p>}
          <div ref={end} aria-hidden="true" />
        </div>
        <div className="nexa-composer-wrap">
          {error && <Alert danger>{error}</Alert>}
          <form className="form nexa-composer" onSubmit={event => {
            event.preventDefault(); if (sending.current || !question.trim() || (!own && mlStatus.pending)) return;
            if (own) void send(question, true, false);
            else gemini.withChoice(use => void send(question, false, use));
          }}>
            <label className="field">
              <span className="nexa-sr-only">Your question</span>
              <textarea ref={input} rows={2} maxLength={1500} placeholder="Ask a health or wellness question…" value={question} readOnly={busy}
                onChange={event => setQuestion(event.target.value)} onKeyDown={event => {
                  if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); event.currentTarget.form?.requestSubmit(); }
                }} required />
            </label>
            <div className="nexa-composer-actions">
              <label className="check"><input type="checkbox" checked={own} disabled={busy} onChange={event => setOwn(event.target.checked)} />Use saved records</label>
              <button className="button primary" disabled={busy || !question.trim() || (!own && mlStatus.pending)}><Send size={17} /> Send</button>
            </div>
            {own && <>
              <p className="nexa-meta">For report questions, confirm the scanned values in <a href="#records">Health records</a> first. Try <button type="button" className="text-button" disabled={busy} onClick={() => { setQuestion('Summarize my latest confirmed OCR report.'); input.current?.focus(); }}>Summarize my latest confirmed OCR report</button>.</p>
              <details className="nexa-method"><summary>More saved-record questions</summary>
                <ul>{recordExamples.map(example => <li key={example}><button type="button" className="text-button" disabled={busy}
                  onClick={() => { setQuestion(example); input.current?.focus(); }}>{example}</button></li>)}</ul>
              </details>
            </>}
          </form>
          <GeminiOptions eligible={eligible} control={gemini} />
          {mlStatus.data?.model_name && <details className="nexa-method"><summary><Cpu size={13}/> How Nexa answers</summary><p>Nexa looks up reviewed sources before answering and links to them. Ask “Tell me more” after a cited answer to stay on the same topic. When you allow it, Nexa can summarize confirmed lab values, vitals, dose logs, nutrition, fitness, mood and stress check-ins, visits, reminders and health profile fields. It does not read journal entries or raw report text, send private records to a model, or diagnose conditions.</p></details>}
        </div>
      </div>
      {clear && (
        <Confirm title="Clear all Nexa chats?" close={() => setClear(false)} label="Clear all chats"
          onSave={async () => { await api('/education/chat', 'DELETE'); setHistoryCleared(true); setRecent([]); startNew(); }}
          onDone={change}>
          This permanently deletes conversations in your account.
        </Confirm>
      )}
    </section>
  );
}

const destinations = new Map([
  ['overview', 'Overview'], ['records', 'Health records'], ['medicines', 'Medicines'],
  ['care', 'Doctors & visits'], ['reminders', 'Reminders'], ['nutrition', 'Food & nutrition'],
  ['fitness', 'Fitness & lifestyle'], ['wellness', 'Mental wellness'], ['preventive', 'Health trends'],
  ['settings', 'Profile & settings'],
]);

function NexaAnswer({ item, onNavigate, openReport }: { item: any; onNavigate?: () => void; openReport?: (id: string) => void }) {
  const destination = destinations.get(item.workspace_target);
  const [copied, setCopied] = useState(false);
  async function copyAnswer() {
    try { await navigator.clipboard.writeText(item.answer); setCopied(true); }
    catch { setCopied(false); }
  }
  return (
    <article className="exchange nexa-exchange">
      <div className="question"><strong>You</strong><p>{item.question}</p></div>
      <div className="answer">
        <span className="ai-badge">
          <Sparkles size={14} />
          {item.record_based ? 'From your saved records' : answerLabels.get(item.provider_mode) || 'Reviewed-source answer'}
        </span>
        <p>{item.answer}</p>
        {destination && <p><a className="button secondary small" href={'#' + item.workspace_target} onClick={onNavigate}>Open {destination}</a></p>}
        {(item.flag === 'crisis' || item.flag === 'emergency') && <Emergency crisis={item.flag === 'crisis'} />}
        {item.sources?.length > 0 && (
          <ol className="sources">
            {item.sources.map((source: any, i: number) => (
              <li key={i}>
                {source.url ? <a href={source.url} target="_blank" rel="noreferrer">{source.title}{source.publisher ? ' · ' + source.publisher : ''}</a> :
                  openReport && source.kind === 'report' && /^[a-f0-9]{32}$/.test(source.record) ?
                    <button type="button" className="text-button" onClick={() => openReport(source.record)}>Open {source.title.toLowerCase()}</button> : source.title}
              </li>
            ))}
          </ol>
        )}
        <div className="nexa-answer-bottom">
          <small>{item.disclaimer}</small>
          <button type="button" className="text-button" onClick={() => void copyAnswer()}><Clipboard size={14} /> {copied ? 'Copied' : 'Copy answer'}</button>
        </div>
      </div>
    </article>
  );
}

export function NexaQuickChat({onNavigate}: {onNavigate?: () => void} = {}) {
  const [question, setQuestion] = useState('');
  const [replies, setReplies] = useState<any[]>([]);
  const [thread] = useState(newThread);
  const end = useRef<HTMLDivElement>(null);
  const mlStatus = useLoad('/education/ml-status');
  const eligible = mlStatus.data?.gemini_consent_version === GEMINI_CONSENT;
  const gemini = useGeminiChoice(eligible, mlStatus.data?.gemini_choice);
  const input = useRef<HTMLTextAreaElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const target = end.current?.parentElement;
    if (target) target.scrollTop = target.scrollHeight;
  }, [replies.length, busy]);

  async function submit(useGemini: boolean) {
    if (busy || !question.trim()) return;
    setBusy(true);
    setError('');
    try {
      const item = await api('/education/chat', 'POST', { question: question.trim(), use_records: false, ...(mlStatus.data?.chat_threads ? {thread_id: thread} : {}), ...(useGemini ? {gemini_consent: GEMINI_CONSENT} : {}) });
      setReplies(items => [...items, item]);
      setQuestion('');
    } catch (error) {
      setError((error as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <p className="nexa-intro">Ask a general health question. This chat does not use your health records. Questions and answers are saved in your assistant history.</p>
      {!replies.length && (
        <div className="nexa-topics" role="group" aria-label="Example topics">
          {topics.map(topic => (
            <button type="button" className="button secondary" key={topic.label} disabled={busy} onClick={() => {
              setQuestion(topic.question);
              input.current?.focus();
            }}>{topic.label}</button>
          ))}
        </div>
      )}
      <div className="nexa-results nexa-quick-transcript" role="log" aria-label="Conversation" aria-live="polite" aria-busy={busy}>
        {replies.map(item => <NexaAnswer key={item.id} item={item} onNavigate={onNavigate} />)}
        {busy && <p className="nexa-intro" role="status">Checking reviewed sources…</p>}
        <div ref={end} aria-hidden="true" />
      </div>
      <form className="form" onSubmit={event => { event.preventDefault(); if (!busy && question.trim() && !mlStatus.pending) gemini.withChoice(use => void submit(use)); }}>
        <label className="field">
          <span>Your question</span>
          <textarea ref={input} rows={2} maxLength={1500} placeholder="Try: What should I eat?" value={question} onChange={event => setQuestion(event.target.value)} required readOnly={busy} />
        </label>
        <button className="button primary" disabled={busy || !question.trim() || mlStatus.pending}><Send size={16} />{busy ? 'Checking sources…' : 'Send question'}</button>
      </form>
      <GeminiOptions eligible={eligible} control={gemini} />
      {error && <Alert danger>{error}</Alert>}
    </>
  );
}
