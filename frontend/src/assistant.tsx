'use client';
import React, { useEffect, useRef, useState } from 'react';
import { BookOpen, Cpu, Send, Sparkles, Trash2 } from 'lucide-react';
import { Alert, api, Card, Confirm, Emergency, PageHead, useLoad } from './ui';

import { NexaMascot } from './nexa-mascot';

const topics = [
  { label: 'Sleep', question: 'What supports healthy sleep?' },
  { label: 'Activity', question: 'What counts as physical activity?' },
  { label: 'Blood pressure', question: 'How is blood pressure measured?' },
  { label: 'HbA1c', question: 'What does HbA1c measure?' },
];

const answerLabels = new Map<string, string>([
  ['gemini_grounded', 'Gemini organized reviewed sources'],
  ['ollama_ranked', 'Local model-ranked summary'],
  ['safety_refusal', 'Safety guidance'],
  ['unavailable_fallback', 'No approved source match'],
]);

export function Assistant({ version, change }: any) {
  const state = useLoad('/education/chat', version);
  const mlStatus = useLoad('/education/ml-status', version);
  const [question, setQuestion] = useState('');
  const [own, setOwn] = useState(false);
  const [clear, setClear] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [latest, setLatest] = useState<any[]>([]);
  const input = useRef<HTMLTextAreaElement>(null);
  useEffect(() => { if (state.data) setLatest(state.data); }, [state.data]);

  async function send(value: string) {
    if (!value.trim() || busy) return;
    setBusy(true); setError('');
    try {
      const row = await api('/education/chat', 'POST', { question: value, use_records: own });
      setLatest(items => [row, ...items]); setQuestion(''); setOwn(false);
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }

  const head = latest[0]?.flag;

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
      {(head === 'crisis' || head === 'emergency') && <Emergency crisis={head === 'crisis'} />}
      <div className="grid dashboard-grid">
        <Card title="Ask Nexa" note="Nexa answers from reviewed sources. If Gemini is enabled, it receives only approved public passages and topic labels. Your question and authorized records stay in WellNexa.">
          <form className="form assistant-form" onSubmit={e => { e.preventDefault(); send(question); }}>
            <label className="field">
              <span>Your question</span>
              <textarea rows={3} maxLength={1500} placeholder="Ask a general health question…" ref={input} value={question} onChange={e => setQuestion(e.target.value)} required />
            </label>
            <label className="check"><input type="checkbox" checked={own} onChange={e => setOwn(e.target.checked)} />Use my saved records for this question</label>
            {error && <Alert danger>{error}</Alert>}
            <button className="button primary" disabled={busy || !question.trim()}><Send size={17} />{busy ? 'Checking sources…' : 'Send question'}</button>
          </form>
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
    <article className="exchange">
      <div className="question"><strong>You</strong><p>{item.question}</p></div>
      <div className="answer">
        <span className="ai-badge">
          <Sparkles size={14} />
          {answerLabels.get(item.provider_mode) || 'Reviewed-source answer'}
          {item.intent?.intent ? ` · Intent: ${item.intent.intent}` : ''}
        </span>
        <p>{item.answer}</p>
        {item.flag === 'crisis' && <Emergency crisis />}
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
  const input = useRef<HTMLTextAreaElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (busy || !question.trim()) return;
    setBusy(true);
    setError('');
    try {
      setReply(await api('/education/chat', 'POST', { question: question.trim(), use_records: false }));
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
      <form className="form" onSubmit={submit}>
        <label className="field">
          <span>Your question</span>
          <textarea ref={input} rows={2} maxLength={1500} placeholder="What supports healthy sleep?" value={question} onChange={event => setQuestion(event.target.value)} required readOnly={busy} />
        </label>
        <button className="button primary" disabled={busy || !question.trim()}><Send size={16} />{busy ? 'Checking sources…' : 'Send question'}</button>
      </form>
      {error && <Alert danger>{error}</Alert>}
      <div className="nexa-results" aria-live="polite" aria-busy={busy}>
        {reply?.flag === 'emergency' && <Emergency />}
        {reply && <NexaAnswer item={reply} />}
      </div>
      {busy && <p className="nexa-intro" role="status">Nexa is checking approved sources…</p>}
    </>
  );
}
