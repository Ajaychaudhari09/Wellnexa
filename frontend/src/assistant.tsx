import React, { useEffect, useRef, useState } from 'react';
import { BookOpen, Send, Sparkles, Trash2 } from 'lucide-react';
import { Alert, api, Card, Confirm, Emergency, PageHead, State, useLoad, when } from './ui';

const promptList = ['What counts as physical activity?', 'What supports healthy sleep?', 'How is blood pressure measured?'];

export function Assistant({ version, change }: any) {
  const state = useLoad('/education/chat', version);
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
    setBusy(true);setError('');
    try {
      const row = await api('/education/chat','POST',{question:value,use_records:own});
      setLatest(items => [row,...items]);setQuestion('');
    } catch (e) {setError((e as Error).message);}
    finally {setBusy(false);}
  }
  const head = latest[0]?.flag;
  return <><PageHead title="Health assistant" description="Ask about general health topics and see the sources behind each answer.">
    {latest.length > 0 && <button className="button secondary" onClick={() => setClear(true)}><Trash2 size={17}/>Clear history</button>}</PageHead>
    {(head === 'crisis' || head === 'emergency') && <Emergency crisis={head === 'crisis'}/>}
    <div className="grid dashboard-grid">
      <Card title="Ask WellNexa" note="Responses are AI-generated and intended for health education.">
        <form className="form assistant-form" onSubmit={e => {e.preventDefault();send(question);}}>
          <label className="field"><span>Your question</span><textarea rows={3} maxLength={1500} placeholder="Ask a general health question…" ref={input} value={question} onChange={e => setQuestion(e.target.value)} required/></label>
          <label className="check"><input type="checkbox" checked={own} onChange={e => setOwn(e.target.checked)}/>Use my saved records for this question</label>
          {error && <Alert danger>{error}</Alert>}
          <button className="button primary" disabled={busy || !question.trim()}><Send size={17}/>{busy ? 'Checking sources…' : 'Send question'}</button>
        </form>
        {state.pending && !latest.length && <p className="muted" role="status">Loading history…</p>}
        {state.error && <Alert danger>{state.error}</Alert>}
        <div className="messages" aria-live="polite">{latest.map(item => <article key={item.id} className="exchange">
          <div className="question"><strong>You</strong><p>{item.question}</p></div>
          <div className="answer"><span className="ai-badge"><Sparkles size={14}/>{item.provider_mode === 'ollama_ranked' ? 'Local model-ranked summary' : item.provider_mode === 'safety_refusal' ? 'Safety guidance' : item.provider_mode === 'unavailable_fallback' ? 'No approved source match' : 'Deterministic grounded summary'}</span><p>{item.answer}</p>
            {item.flag === 'crisis' && <Emergency crisis/>}
            {item.sources?.length > 0 && <ol className="sources">{item.sources.map((source: any, i: number) => <li key={i}>
              {source.url ? <a href={source.url} target="_blank" rel="noreferrer">{source.title}{source.publisher ? ' · ' + source.publisher : ''}</a> : source.title}
            </li>)}</ol>}
            <small>{item.disclaimer}</small>
          </div>
        </article>)}</div>
      </Card>
      <Card title="Try asking" note="Start with a topic from the reviewed knowledge library.">
        <div className="prompt-list">{promptList.map(prompt => <button className="button secondary" key={prompt} onClick={() => {setQuestion(prompt);input.current?.focus();}}><BookOpen size={16}/>{prompt}</button>)}</div>
      </Card>
    </div>
    {clear && <Confirm title="Clear assistant history?" close={() => setClear(false)} label="Clear history"
      onSave={async () => {await api('/education/chat','DELETE');setLatest([]);}} onDone={change}>This permanently deletes questions and answers in this account.</Confirm>}
  </>;
}
