'use client';
import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import api from '../../lib/api';

export default function Assistant() {
  const router = useRouter();
  const [q, setQ] = useState('');
  const [msgs, setMsgs] = useState([]);
  const [sessionId, setSessionId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    const t = localStorage.getItem('wellnexa_token'); if (!t) { router.replace('/login'); return; }
    api.setToken(t);
    let active = true;
    (async () => {
      try {
        const sessions = await api.request('/assistant/sessions');
        const current = sessions?.[0] || await api.request('/assistant/sessions', { method: 'POST', body: JSON.stringify({ title: 'Health & Wellness Chat' }) });
        if (!active) return;
        setSessionId(current.id);
        if (current.messages_count) {
          const history = await api.request(`/assistant/sessions/${current.id}/messages`);
          if (active) setMsgs((history.messages || []).map(m => ({ role: m.role === 'USER' ? 'user' : 'ai', text: m.content, sources: m.cited_sources || [] })));
        }
      } catch (e) { if (active) setError(e.message); }
      finally { if (active) setLoading(false); }
    })();
    return () => { active = false; };
  }, [router]);
  async function send(e) {
    e.preventDefault();
    const question = q.trim(); if (!question || !sessionId || sending) return;
    setQ(''); setSending(true); setError('');
    setMsgs(m => [...m, { role: 'user', text: question }]);
    try {
      const data = await api.request(`/assistant/sessions/${sessionId}/messages`, { method: 'POST', body: JSON.stringify({ message: question }) });
      setMsgs(m => [...m, { role: 'ai', text: data.content, sources: data.cited_sources || [], safety: data.is_safety_triggered }]);
    } catch (e) { setError(e.message); }
    finally { setSending(false); }
  }
  return (
    <div>
      <div className="nav"><strong>WellNexa AI</strong><a href="/dashboard">Dashboard</a></div>
      <div className="container">
        <div className="page-heading"><div><span className="section-kicker">HEALTH EDUCATION</span><h1>AI health assistant</h1><p>Ask general health questions and review the sources shared with each answer.</p></div></div>
        <div className="warn">AI-generated, not medical advice. Consult a qualified professional.</div>
        <div className="surface-card assistant-thread" aria-live="polite" aria-busy={loading || sending}>
          {loading && <p className="empty-state">Loading your conversation…</p>}
          {!loading && msgs.length === 0 && <div className="assistant-welcome"><span>✦</span><h2>What would you like to understand?</h2><p>Ask a general question about health, wellbeing, or how to prepare for a conversation with your care team.</p></div>}
          {msgs.map((m, i) => <article className={`chat-message ${m.role}`} key={i}><strong>{m.role === 'user' ? 'You' : 'WellNexa assistant'}</strong><p>{m.text}</p>{m.safety&&<small>If you may be in immediate danger, contact local emergency services.</small>}{m.sources?.length>0&&<details><summary>Sources</summary><ul>{m.sources.map((s,j)=><li key={j}>{s.title} · {s.source}</li>)}</ul></details>}</article>)}
          {sending&&<p className="empty-state">Preparing a response…</p>}
        </div>
        {error&&<p className="form-feedback" role="alert">{error}</p>}
        <form onSubmit={send} className="row">
          <input className="input assistant-input" maxLength={2000} disabled={loading || !sessionId || sending} value={q} onChange={e => setQ(e.target.value)} placeholder="Ask a general health question…" />
          <button className="btn" type="submit" disabled={loading || !sessionId || sending || !q.trim()}>{sending ? 'Sending…' : 'Send'}</button>
        </form>
      </div>
    </div>
  );
}
