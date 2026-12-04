'use client';
import React, { useEffect, useId, useRef, useState } from 'react';
import { BookOpen, Cpu, Send, Sparkles, Trash2 } from 'lucide-react';
import { Alert, api, Card, Confirm, Emergency, PageHead, useLoad } from './ui';

import { NexaMascot } from './nexa-mascot';

const topics = [
  { label: 'Food', question: 'What should I eat?' },
  { label: 'Sleep', question: 'What supports healthy sleep?' },
  { label: 'Activity', question: 'What counts as physical activity?' },
  { label: 'Blood pressure', question: 'How is blood pressure measured?' },
  { label: 'HbA1c', question: 'What does HbA1c measure?' },
];

const answerLabels = new Map<string, string>([
  ['gemini_grounded', 'Gemini selected from reviewed sources'],
  ['ollama_ranked', 'Local model-ranked summary'],
  ['safety_refusal', 'Safety guidance'],
  ['unavailable_fallback', 'Could not find a reviewed answer'],
]);

const GEMINI_CONSENT = 'public-wellness-v1';
type GeminiChoice = 'pending' | 'regular' | 'gemini';

function useGeminiChoice(eligible: boolean) {
  const [choice, setChoice] = useState<GeminiChoice>('pending');
  const [deferred, setDeferred] = useState<((useGemini: boolean) => void) | null>(null);
  function withChoice(send: (useGemini: boolean) => void) {
    if (!eligible || choice !== 'pending') {
      send(eligible && choice === 'gemini');
    } else {
      setDeferred(() => send);
    }
  }
  function choose(next: GeminiChoice) {
    setChoice(next);
    setDeferred(null);
    deferred?.(eligible && next === 'gemini');
  }
  return { choice, withChoice, choose, deferred, cancel: () => setDeferred(null) };
}

function GeminiOptions({ eligible, control }: { eligible: boolean; control: ReturnType<typeof useGeminiChoice> }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useId();
  useEffect(() => {
    const node = dialog.current;
    if (eligible && control.deferred && node && !node.open) node.showModal();
    return () => { node?.close(); };
  }, [eligible, control.deferred]);
  return (
    <>
      <p className="nexa-meta">
        <a href="/terms/nexa" target="_blank" rel="noreferrer">Nexa terms &amp; privacy</a>
        {eligible && control.choice === 'gemini' && <> · <button type="button" className="text-button" onClick={() => control.choose('regular')}>Turn off Gemini</button></>}
        {eligible && control.choice === 'regular' && <> · <button type="button" className="text-button" onClick={() => control.choose('pending')}>Review Gemini choice</button></>}
      </p>
      <dialog ref={dialog} aria-labelledby={title} onCancel={e => { e.preventDefault(); control.cancel(); }}>
        <header className="modal-head"><h2 id={title}>Use optional Gemini?</h2></header>
        <p>Available only to invited adults (18+). Google Gemini may rank reviewed public wellness excerpts. It does not receive your question, chat history, account details or health records.</p>
        <p>Regular Nexa works without Gemini. Your choice applies to this open chat; you can turn Gemini off any time.</p>
        <p><a href="/terms/nexa" target="_blank" rel="noreferrer">Read the Nexa terms and privacy notice</a></p>
        <div className="nexa-dialog-actions">
          <button type="button" className="button secondary" autoFocus onClick={() => control.choose('regular')}>Use regular Nexa</button>
          <button type="button" className="button primary" onClick={() => control.choose('gemini')}>I’m 18+ and agree</button>
        </div>
      </dialog>
    </>
  );
}

export function Assistant({ version, change }: any) {
  const state = useLoad('/education/chat', version);
  const mlStatus = useLoad('/education/ml-status', version);
  const eligible = mlStatus.data?.gemini_consent_version === GEMINI_CONSENT;
  const gemini = useGeminiChoice(eligible);
  const [question, setQuestion] = useState('');
  const [own, setOwn] = useState(false);
  const [clear, setClear] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [latest, setLatest] = useState<any[]>([]);
  const input = useRef<HTMLTextAreaElement>(null);
  useEffect(() => { if (state.data) setLatest(state.data); }, [state.data]);

  async function send(value: string, records: boolean, useGemini: boolean) {
    if (!value.trim() || busy) return;
    setBusy(true); setError('');
    try {
      const row = await api('/education/chat', 'POST', { question: value.trim(), use_records: records, ...(useGemini && !records ? {gemini_consent: GEMINI_CONSENT} : {}) });
      setLatest(items => [row, ...items]); setQuestion(''); setOwn(false);
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }

  return (
    <>
      <div style={{ display: 'flex', alignItems: 'center', gap: '14px' }}>
        <NexaMascot size={56} />
        <div style={{ flex: 1 }}>
          <PageHead title="Nexa AI health assistant" description="Ask about general health and see the sources. Nexa is not a clinician.">
            {latest.length > 0 && <button className="button secondary" onClick={() => setClear(true)}><Trash2 size={17} />Clear history</button>}
          </PageHead>
        </div>
      </div>
      <div className="grid dashboard-grid">
        <Card title="Ask Nexa" note="Nexa answers from reviewed public health summaries and can include records you authorize.">
          <form className="form assistant-form" onSubmit={e => { e.preventDefault(); if (!question.trim() || busy) return; if (own) void send(question, true, false); else gemini.withChoice(use => void send(question, false, use)); }}>
            <label className="field">
              <span>Your question</span>
              <textarea rows={3} maxLength={1500} placeholder="Try: What should I eat?" ref={input} value={question} onChange={e => setQuestion(e.target.value)} required />
            </label>
            <label className="check"><input type="checkbox" checked={own} onChange={e => setOwn(e.target.checked)} />Use my saved records for this question</label>
            {error && <Alert danger>{error}</Alert>}
            <button className="button primary" disabled={busy || !question.trim()}><Send size={17} />{busy ? 'Checking sources…' : 'Send question'}</button>
          </form>
          <GeminiOptions eligible={eligible} control={gemini} />
          {busy && <p className="muted" role="status">Nexa is checking approved sources…</p>}
          {state.pending && !latest.length && <p className="muted" role="status">Loading history…</p>}
          {state.error && <Alert danger>{state.error}</Alert>}
          <div className="messages" aria-live="polite">
            {latest.map(item => (
              <NexaAnswer key={item.id} item={item} />
            ))}
          </div>
        </Card>
        <div className="stack">
          <Card title="Try asking" note="Start with a topic from the reviewed knowledge library.">
            <div className="prompt-list">
              {topics.map(({ question: example }) => (
                <button type="button" className="button secondary" key={example} disabled={busy} onClick={() => { setQuestion(example); input.current?.focus(); }}>
                  <BookOpen size={16} />{example}
                </button>
              ))}
            </div>
          </Card>
          {mlStatus.data && (
            <Card title="ML & RAG transparency" note="Intent-routing check on synthetic examples, not clinical accuracy.">
              <p className="muted"><Cpu size={14} style={{ verticalAlign: 'middle', marginRight: 6 }} />{mlStatus.data.model_name} ({mlStatus.data.model_version})</p>
              <p className="muted">Synthetic holdout (n={mlStatus.data.held_out_samples}): {Math.round((mlStatus.data.held_out_accuracy || 0) * 100)}% routing accuracy</p>
            </Card>
          )}
        </div>
      </div>
      {clear && (
        <Confirm
          title="Clear assistant history?"
          close={() => setClear(false)}
          label="Clear history"
          onSave={async () => { await api('/education/chat', 'DELETE'); setLatest([]); }}
          onDone={change}
        >
          This permanently deletes questions and answers in this account.
        </Confirm>
      )}
    </>
  );
}

function NexaAnswer({ item }: { item: any }) {
  return (
    <article className="exchange nexa-exchange">
      <div className="question"><strong>You</strong><p>{item.question}</p></div>
      <div className="answer">
        <span className="ai-badge">
          <Sparkles size={14} />
          {answerLabels.get(item.provider_mode) || 'Reviewed-source answer'}
        </span>
        <p>{item.answer}</p>
        {(item.flag === 'crisis' || item.flag === 'emergency') && <Emergency crisis={item.flag === 'crisis'} />}
        {item.sources?.length > 0 && (
          <ol className="sources">
            {item.sources.map((source: any, i: number) => (
              <li key={i}>
                {source.url ? <a href={source.url} target="_blank" rel="noreferrer">{source.title}{source.publisher ? ' · ' + source.publisher : ''}</a> : source.title}
              </li>
            ))}
          </ol>
        )}
        <small>{item.disclaimer}</small>
      </div>
    </article>
  );
}

export function NexaQuickChat() {
  const [question, setQuestion] = useState('');
  const [reply, setReply] = useState<any>(null);
  const mlStatus = useLoad('/education/ml-status');
  const eligible = mlStatus.data?.gemini_consent_version === GEMINI_CONSENT;
  const gemini = useGeminiChoice(eligible);
  const input = useRef<HTMLTextAreaElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function submit(useGemini: boolean) {
    if (busy || !question.trim()) return;
    setBusy(true);
    setError('');
    try {
      setReply(await api('/education/chat', 'POST', { question: question.trim(), use_records: false, ...(useGemini ? {gemini_consent: GEMINI_CONSENT} : {}) }));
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
      {!reply && (
        <div className="nexa-topics" role="group" aria-label="Example topics">
          {topics.map(topic => (
            <button type="button" className="button secondary" key={topic.label} disabled={busy} onClick={() => {
              setQuestion(topic.question);
              input.current?.focus();
            }}>{topic.label}</button>
          ))}
        </div>
      )}
      <form className="form" onSubmit={event => { event.preventDefault(); if (!busy && question.trim()) gemini.withChoice(use => void submit(use)); }}>
        <label className="field">
          <span>Your question</span>
          <textarea ref={input} rows={2} maxLength={1500} placeholder="Try: What should I eat?" value={question} onChange={event => setQuestion(event.target.value)} required readOnly={busy} />
        </label>
        <button className="button primary" disabled={busy || !question.trim()}><Send size={16} />{busy ? 'Checking sources…' : 'Send question'}</button>
      </form>
      <GeminiOptions eligible={eligible} control={gemini} />
      {error && <Alert danger>{error}</Alert>}
      <div className="nexa-results" aria-live="polite" aria-busy={busy}>
        {reply && <NexaAnswer item={reply} />}
      </div>
      {busy && <p className="nexa-intro" role="status">Nexa is checking approved sources…</p>}
    </>
  );
}
