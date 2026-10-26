'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import api from '../lib/api';

const modules = [
  ['Overview', '/dashboard', '⌂'], ['Health profile', '/profile', '◉'],
  ['Health metrics', '/health', '⌁'], ['Timeline', '/timeline', '◷'],
  ['Reports', '/reports', '▤'], ['Medicines', '/medicines', '✚'],
  ['Reminders', '/reminders', '◴'], ['Nutrition', '/nutrition', '◌'],
  ['Activity', '/fitness', '↗'], ['Wellbeing', '/wellness', '✳'],
  ['Appointments', '/appointments', '＋'], ['AI assistant', '/assistant', '✦'],
  ['Notifications', '/notifications', '♧'], ['Privacy & sharing', '/privacy', '⌑'],
];

export default function AppShell({ children }) {
  const pathname = usePathname();
  const router = useRouter();
  const [authenticated, setAuthenticated] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    const token = localStorage.getItem('wellnexa_token');
    if (token) { api.setToken(token); setAuthenticated(true); }
    else setAuthenticated(false);
  }, [pathname]);

  function logout() { api.setToken(null); setAuthenticated(false); router.push('/login'); }
  if (!authenticated || pathname === '/' || pathname === '/login' || pathname === '/register') return children;

  return (
    <div className="product-shell">
      <header className="product-topbar">
        <Link className="brand" href="/dashboard"><span className="brand-mark">W</span><span>WellNexa<span className="brand-ai"> AI</span></span></Link>
        <button className="mobile-menu-toggle" type="button" aria-expanded={menuOpen} aria-label="Toggle navigation" onClick={() => setMenuOpen(v => !v)}>{menuOpen ? 'Close' : 'Menu'} <span>☰</span></button>
        <div className="topbar-actions"><span className="secure-indicator"><i /> Personal health space</span><button className="quiet-button" onClick={logout}>Sign out</button></div>
      </header>
      <div className="product-frame">
        <aside className={`product-sidebar ${menuOpen ? 'is-open' : ''}`}>
          <p className="sidebar-label">YOUR HEALTH</p>
          <nav aria-label="Health modules" className="module-nav">
            {modules.map(([label, href, icon]) => <Link key={href} href={href} aria-current={pathname === href ? 'page' : undefined} onClick={() => setMenuOpen(false)}><span className="module-icon" aria-hidden="true">{icon}</span><span>{label}</span></Link>)}
          </nav>
          <div className="sidebar-note"><span>✦</span><p>Small steps add up.</p><small>Your health information stays under your control.</small></div>
        </aside>
        <main className="product-content">{children}</main>
      </div>
    </div>
  );
}
