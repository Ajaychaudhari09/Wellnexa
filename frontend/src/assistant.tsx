'use client';
import React, { useEffect, useRef, useState } from 'react';
import { BookOpen, Cpu, Send, Sparkles, Trash2 } from 'lucide-react';
import { Alert, api, Card, Confirm, Emergency, PageHead, useLoad } from './ui';

const promptList = [
  'What counts as physical activity?',
  'What supports healthy sleep?',
  'How is blood pressure measured?',
  'What does HbA1c measure?',
];

type MascotState = 'idle' | 'thinking' | 'explaining' | 'safety' | 'error';

function NexaMascot({ state, flag }: { state: MascotState; flag?: string }) {
  const accent = flag === 'crisis' || flag === 'emergency' || state === 'safety' || state === 'error' ? '#b42318' : '#0f766e';
  const badgeBg = flag === 'crisis' || flag === 'emergency' ? '#fef2f2' : '#f0fdfa';
  const statusLabel =
    flag === 'crisis' || flag === 'emergency'
      ? 'Safety guidance active'
      : state === 'thinking'
      ? 'Checking approved sources…'
      : state === 'error'
      ? 'Unable to complete request'
      : state === 'explaining'
      ? 'Explaining grounded sources'
      : 'Nexa ready to help';

  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexShrink: 0 }} title={statusLabel}>
      <svg
        width="60"
        height="60"
        viewBox="0 0 64 64"
        role="img"
        aria-label={`Nexa healthcare assistant mascot (${statusLabel})`}
        style={{
          flexShrink: 0,
          transition: 'transform 200ms ease',
          transform: state === 'thinking' ? 'translateY(-2px)' : 'none',
        }}
      >
        <circle cx="32" cy="34" r="28" fill={badgeBg} />
        <rect x="12" y="16" width="40" height="34" rx="14" fill="#ffffff" stroke={accent} strokeWidth="2.8" />
        <circle cx="32" cy="9" r="3.8" fill={accent} />
        <line x1="32" y1="12.8" x2="32" y2="16" stroke={accent} strokeWidth="2.8" />
        <circle cx="24" cy="31" r={state === 'thinking' ? 2.4 : 3.4} fill="#0f172a" />
        <circle cx="40" cy="31" r={state === 'thinking' ? 2.4 : 3.4} fill="#0f172a" />
        <path
          d={flag || state === 'error' ? 'M25 42 Q32 38 39 42' : 'M24 39 Q32 45 40 39'}
          fill="none"
          stroke={accent}
          strokeWidth="2.8"
          strokeLinecap="round"
        />
        <path d="M45 20 h4 m-2 -2 v4" stroke={accent} strokeWidth="2" strokeLinecap="round" />
      </svg>
    </div>
  );
}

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
      setLatest(items => [row, ...items]); setQuestion('');
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }

  const head = latest[0]?.flag;
  const mascotState: MascotState = error ? 'error' : busy ? 'thinking' : head ? 'safety' : latest.length ? 'explaining' : 'idle';

  return (
    <>
      <div style={{ display: 'flex', alignItems: 'center', gap: '14px' }}>
        <NexaMascot state={mascotState} flag={head} />
        <div style={{ flex: 1 }}>
          <PageHead title="Health assistant (Nexa)" description="Ask about general health topics and see the sources behind each answer.">
            {latest.length > 0 && <button className="button secondary" onClick={() => setClear(true)}><Trash2 size={17} />Clear history</button>}
          </PageHead>
        </div>
      </div>
      {(head === 'crisis' || head === 'emergency') && <Emergency crisis={head === 'crisis'} />}
      <div className="grid dashboard-grid">
        <Card title="Ask Nexa" note="Nexa answers from reviewed public health summaries and can include records you authorize.">
          <form className="form assistant-form" onSubmit={e => { e.preventDefault(); send(question); }}>
            <label className="field">
              <span>Your question</span>
              <textarea rows={3} maxLength={1500} placeholder="Ask a general health question…" ref={input} value={question} onChange={e => setQuestion(e.target.value)} required />
            </label>
            <label className="check"><input type="checkbox" checked={own} onChange={e => setOwn(e.target.checked)} />Use my saved records for this question</label>
            {error && <Alert danger>{error}</Alert>}
            <button className="button primary" disabled={busy || !question.trim()}><Send size={17} />{busy ? 'Checking sources…' : 'Send question'}</button>
          </form>
          {state.pending && !latest.length && <p className="muted" role="status">Loading history…</p>}
          {state.error && <Alert danger>{state.error}</Alert>}
          <div className="messages" aria-live="polite">
            {latest.map(item => (
              <article key={item.id} className="exchange">
                <div className="question"><strong>You</strong><p>{item.question}</p></div>
                <div className="answer">
                  <span className="ai-badge">
                    <Sparkles size={14} />
                    {item.provider_mode === 'ollama_ranked' ? 'Local model-ranked summary' : item.provider_mode === 'safety_refusal' ? 'Safety guidance' : item.provider_mode === 'unavailable_fallback' ? 'No approved source match' : 'Reviewed-source answer'}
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
            ))}
          </div>
        </Card>
        <div className="stack">
          <Card title="Try asking" note="Start with a topic from the reviewed knowledge library.">
            <div className="prompt-list">
              {promptList.map(prompt => (
                <button className="button secondary" key={prompt} onClick={() => { setQuestion(prompt); input.current?.focus(); }}>
                  <BookOpen size={16} />{prompt}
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
