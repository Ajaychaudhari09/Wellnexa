'use client';
import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import api from '../../lib/api';

export default function Dashboard() {
  const router = useRouter();
  const [dashboard, setDashboard] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    const t = typeof window !== 'undefined' ? localStorage.getItem('wellnexa_token') : null;
    if (!t) { router.replace('/login'); return; }
    api.setToken(t);
    api.request('/dashboard/home').then(setDashboard).catch(e => setError(e.message));
  }, [router]);
  function logout() { api.setToken(null); router.push('/login'); }
  return (
    <div>
      <div className="nav"><strong>WellNexa AI</strong><a href="/dashboard">Dashboard</a><a href="/profile">Profile</a><a href="/reports">Reports</a><a href="/assistant">Assistant</a><a href="/notifications">Notifications</a><span style={{ marginLeft: 'auto' }}><button className="btn" onClick={logout}>Logout</button></span></div>
      <div className="container">
        <h1>Health Dashboard</h1>
        <div className="warn">AI-generated content is not medical advice. Consult a qualified professional for medical decisions.</div>
        {error && <p role="alert">Dashboard could not load: {error}</p>}
        {dashboard && <>
          <h2>{dashboard.greeting}</h2>
          <div className="row" style={{ marginTop: '1rem' }}>
            <div className="col card"><h3>BMI</h3><p>{dashboard.vitals?.bmi ?? '—'} {dashboard.vitals?.bmi_category || ''}</p></div>
            <div className="col card"><h3>Nutrition today</h3><p>{dashboard.nutrition?.calories_consumed ?? 0} / {dashboard.nutrition?.calorie_target ?? 0} kcal</p></div>
            <div className="col card"><h3>Today's mood</h3><p>{dashboard.mood?.mood_score ?? 'Not logged'}</p></div>
            <div className="col card"><h3>Medicine doses</h3><p>{dashboard.medicines?.taken_count ?? 0} taken / {dashboard.medicines?.total_scheduled ?? 0}</p></div>
          </div>
        </>}
        <div className="section-title"><div><span className="section-kicker">YOUR HEALTH, AT A GLANCE</span><h2>Explore your health space</h2></div></div>
        <div className="module-grid">
          {[
            ['Reports', 'Keep lab results and health documents together.', '/reports', '▤'],
            ['Health metrics', 'Record and follow your key measurements.', '/health', '⌁'],
            ['Timeline', 'See health events in chronological order.', '/timeline', '◷'],
            ['Medicines', `${dashboard?.medicines?.pending_count ?? 0} doses pending today.`, '/medicines', '✚'],
            ['Reminders', `${dashboard?.reminders?.total_due ?? 0} due today.`, '/reminders', '◴'],
            ['Nutrition', `${dashboard?.nutrition?.calories_consumed ?? 0} kcal logged today.`, '/nutrition', '◌'],
            ['Activity', 'Track movement, water, workouts and sleep.', '/fitness', '↗'],
            ['Wellbeing', dashboard?.mood?.is_logged_today ? `Mood check-in: ${dashboard.mood.mood_score}/5.` : 'Take a moment for a mood check-in.', '/wellness', '✳'],
            ['Appointments', 'Organize upcoming visits and care.', '/appointments', '＋'],
            ['AI assistant', 'Get general health education and guidance.', '/assistant', '✦'],
            ['Privacy & sharing', 'Manage consent, sharing and your data export.', '/privacy', '⌑'],
            ['Notifications', 'Review reminders and account activity.', '/notifications', '♧'],
          ].map(([title, summary, href, icon], index) => <a className={`module-card module-tone-${index % 4}`} href={href} key={title}><span className="module-card-icon">{icon}</span><span className="module-card-copy"><strong>{title}</strong><small>{summary}</small></span><span className="module-card-arrow">↗</span></a>)}
        </div>
      </div>
    </div>
  );
}
