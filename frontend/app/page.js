import Link from 'next/link';

const features = [
  { icon: '01', title: 'Understand your reports', description: 'Keep lab results and medical documents organized in one clear timeline.' },
  { icon: '02', title: 'Stay on top of routines', description: 'Track medicines, appointments, and reminders that fit your day.' },
  { icon: '03', title: 'See the bigger picture', description: 'Bring nutrition, activity, and wellbeing check-ins together.' },
];

export default function Home() {
  return (
    <main className="landing-page">
      <header className="landing-nav">
        <Link className="brand" href="/" aria-label="WellNexa home">
          <span className="brand-mark" aria-hidden="true">W</span>
          <span>WellNexa<span className="brand-ai"> AI</span></span>
        </Link>
        <nav aria-label="Main navigation" className="landing-nav-links">
          <a href="#features">Features</a>
          <a href="#privacy">Privacy</a>
          <Link href="/login">Log in</Link>
          <Link className="landing-nav-cta" href="/register">Create account <span aria-hidden="true">↗</span></Link>
        </nav>
      </header>

      <section className="landing-hero">
        <div className="hero-copy">
          <div className="eyebrow"><span className="eyebrow-dot" /> YOUR HEALTH, IN ONE PLACE</div>
          <h1>A clearer picture of your health starts here.</h1>
          <p className="hero-description">WellNexa brings your health records, daily routines, and wellbeing into one calm, easy-to-use space.</p>
          <div className="hero-actions">
            <Link className="primary-link" href="/register">Get started <span aria-hidden="true">→</span></Link>
            <Link className="secondary-link" href="/login">I already have an account</Link>
          </div>
          <p className="hero-note"><span aria-hidden="true">✳</span> Built to support your conversations with healthcare professionals.</p>
        </div>

        <div className="hero-art" aria-label="WellNexa health dashboard preview">
          <div className="preview-orbit orbit-one" />
          <div className="preview-orbit orbit-two" />
          <div className="preview-card">
            <div className="preview-topline"><span className="preview-label">YOUR HEALTH SPACE</span><span className="preview-status"><i /> All together</span></div>
            <div className="preview-greeting">A little more clarity, every day.</div>
            <div className="preview-summary">Your health, organized around you.</div>
            <div className="preview-grid">
              <div className="preview-tile tile-lavender"><span className="tile-icon">▤</span><strong>Reports</strong><small>Results & history</small></div>
              <div className="preview-tile tile-mint"><span className="tile-icon">◷</span><strong>Daily care</strong><small>Medicines & reminders</small></div>
              <div className="preview-tile tile-peach"><span className="tile-icon">↗</span><strong>Movement</strong><small>Activity & routines</small></div>
              <div className="preview-tile tile-blue"><span className="tile-icon">✳</span><strong>Wellbeing</strong><small>Check in with yourself</small></div>
            </div>
            <div className="preview-footer"><span className="footer-sparkle">✦</span><span>Small steps. A more complete view.</span></div>
          </div>
          <div className="hero-sticker"><span>Care,</span><br />connected.</div>
        </div>
      </section>

      <section className="landing-features" id="features">
        <div className="section-heading">
          <span className="section-kicker">MADE FOR EVERYDAY HEALTH</span>
          <h2>Everything has a place.</h2>
          <p>Spend less time searching and more time focusing on what matters to you.</p>
        </div>
        <div className="feature-grid">
          {features.map(feature => (
            <article className="feature-card" key={feature.title}>
              <span className="feature-number">{feature.icon}</span>
              <h3>{feature.title}</h3>
              <p>{feature.description}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="privacy-strip" id="privacy">
        <div className="privacy-icon" aria-hidden="true">⌑</div>
        <div><span className="section-kicker">YOUR INFORMATION, YOUR CHOICE</span><h2>Share records with a doctor only when you choose.</h2><p>Doctor access requires your consent and a time-limited sharing grant.</p></div>
        <Link href="/register">Start with WellNexa <span aria-hidden="true">→</span></Link>
      </section>

      <footer className="landing-footer">
        <Link className="brand footer-brand" href="/"><span className="brand-mark" aria-hidden="true">W</span><span>WellNexa<span className="brand-ai"> AI</span></span></Link>
        <p>Health education and organization, designed around you.</p>
        <span className="footer-disclaimer">WellNexa does not diagnose, treat, or prescribe. AI content is not medical advice.</span>
      </footer>
    </main>
  );
}
