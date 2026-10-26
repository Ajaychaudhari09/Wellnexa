'use client';

import { useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import api from '../lib/api';

export default function AuthForm({ initialMode = 'login' }) {
  const router = useRouter();
  const [mode, setMode] = useState(initialMode);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setError('');
    setLoading(true);
    try {
      if (mode === 'login') {
        const data = await api.login(email, password);
        api.setToken(data.access_token);
        router.push('/dashboard');
      } else {
        const parts = name.trim().split(/\s+/);
        await api.register({ email, password, first_name: parts[0], last_name: parts.slice(1).join(' ') || parts[0] });
        setMode('login');
        setError('Account created. Log in to continue.');
      }
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="auth-page">
      <Link className="brand auth-brand" href="/">
        <span className="brand-mark" aria-hidden="true">W</span>
        <span>WellNexa<span className="brand-ai"> AI</span></span>
      </Link>
      <section className="auth-card">
        <Link className="auth-back" href="/">← Back to home</Link>
        <span className="section-kicker">YOUR HEALTH SPACE</span>
        <h1>{mode === 'login' ? 'Welcome back.' : 'Create your account.'}</h1>
        <p className="auth-description">{mode === 'login' ? 'Log in to pick up where you left off.' : 'Start organizing your health in one place.'}</p>
        <div className="auth-switch" role="group" aria-label="Account options">
          <button type="button" onClick={() => { setMode('login'); setError(''); }} aria-pressed={mode === 'login'}>Log in</button>
          <button type="button" onClick={() => { setMode('register'); setError(''); }} aria-pressed={mode === 'register'}>Create account</button>
        </div>
        <form onSubmit={submit}>
          {mode === 'register' && (
            <label className="auth-label">Full name
              <input className="auth-input" autoComplete="name" value={name} onChange={event => setName(event.target.value)} required />
            </label>
          )}
          <label className="auth-label">Email address
            <input className="auth-input" type="email" autoComplete="email" value={email} onChange={event => setEmail(event.target.value)} required />
          </label>
          <label className="auth-label">Password
            <input className="auth-input" type="password" autoComplete={mode === 'login' ? 'current-password' : 'new-password'} value={password} onChange={event => setPassword(event.target.value)} required minLength={8} />
          </label>
          {error && <p className={error.startsWith('Account created') ? 'auth-success' : 'auth-error'} role="status">{error}</p>}
          <button className="primary-link auth-submit" type="submit" disabled={loading}>{loading ? 'Please wait…' : mode === 'login' ? 'Log in' : 'Create account'} <span aria-hidden="true">→</span></button>
        </form>
        <p className="auth-disclaimer">WellNexa supports health organization and education. It does not provide medical advice.</p>
      </section>
    </main>
  );
}
