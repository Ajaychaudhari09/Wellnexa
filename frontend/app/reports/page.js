'use client';
import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import api from '../../lib/api';

export default function Reports() {
  const router = useRouter();
  const [list, setList] = useState([]);
  const [file, setFile] = useState(null);
  const [text, setText] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    const t = localStorage.getItem('wellnexa_token'); if (!t) { router.replace('/login'); return; }
    api.setToken(t);
    api.reports().then(setList).catch(e => setError(e.message));
  }, [router]);
  async function upload(e) {
    e.preventDefault();
    if (!file) return;
    setError(''); setLoading(true);
    try {
      const doc = await api.uploadDocument(file);
      const report = await api.processReport(doc.id);
      setText(report?.extractions?.map(x => `${x.test_name}: ${x.detected_value} ${x.unit || ''}`).join('\n') || 'OCR completed. Review the detected report fields in saved reports.');
      api.reports().then(setList).catch(e => setError(e.message));
    } catch (err) { setError(err.message); } finally { setLoading(false); }
  }
  return (
    <div>
      <div className="nav"><strong>WellNexa AI</strong><a href="/dashboard">Dashboard</a></div>
      <div className="container">
        <div className="page-heading"><div><span className="section-kicker">YOUR RECORDS</span><h1>Report analyzer</h1><p>Upload a lab report and review detected values before relying on them.</p></div></div>
        <div className="warn">AI-generated explanations are not medical advice.</div>
        <form className="surface-card upload-card" onSubmit={upload}>
          <input type="file" accept=".pdf,image/*" onChange={e => setFile(e.target.files[0])} />
          <button className="btn" type="submit" disabled={loading || !file} style={{ marginLeft: '.5rem' }}>{loading ? 'Processing…' : 'Upload & analyze'}</button>
        </form>
        {error && <p className="form-feedback" role="alert">{error}</p>}
        {text && <div className="surface-card"><h3>Detected values — please verify</h3><pre style={{ whiteSpace: 'pre-wrap' }}>{text}</pre></div>}
        <div className="surface-card"><h3>Saved reports</h3>{list.length ? <ul>{list.map((r, i) => <li key={r.id || i}>{r.report_type} — {r.status} ({r.extractions?.length || 0} values)</li>)}</ul> : <p className="empty-state">Reports you upload will appear here.</p>}</div>
      </div>
    </div>
  );
}
