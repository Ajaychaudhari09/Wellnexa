import type { Metadata } from "next";
import Link from "next/link";
import {
  Activity, ArrowRight, Bell, CalendarDays, Check, FileText, Footprints,
  HeartPulse, LockKeyhole, Pill, ShieldCheck, Sparkles, Stethoscope, Utensils,
} from "lucide-react";
import LegacyFragment from "./legacy-fragment";
import s from "./landing.module.css";

export const metadata: Metadata = {
  title: "WellNexa | Your health, in one place",
  description: "Organize health records, keep track of medicines, and share selected information with your doctor in WellNexa.",
};

const features = [
  { icon: FileText, title: "Health records", copy: "Upload a report and review the values we extract before adding them to your timeline." },
  { icon: Pill, title: "Medicines & reminders", copy: "Track your medicines, record doses, and see upcoming reminders in your workspace." },
  { icon: CalendarDays, title: "Doctor portal & appointments", copy: "Book available appointments and choose which records to share with a clinician." },
  { icon: Utensils, title: "Nutrition", copy: "Log foods and portions to see estimated calories and nutrients." },
  { icon: Footprints, title: "Fitness & wellness", copy: "Track activity and mood, and follow your own wellness routine." },
  { icon: Sparkles, title: "Nexa health assistant", copy: "Ask health and wellness questions. Nexa does not diagnose conditions or replace a clinician." },
];

export default function Page() {
  return (
    <div className={s.landing}>
      <LegacyFragment />
      <a className={s.skip} href="#landing-main">Skip to content</a>
      <header className={s.header}>
        <div className={`${s.wrap} ${s.nav}`}>
          <Link href="/" className={s.brand}><span><HeartPulse size={22} aria-hidden="true" /></span>WellNexa</Link>
          <nav aria-label="Main navigation">
            <a href="#landing-tools">What you can do</a>
            <a href="#landing-sharing">Record sharing</a>
          </nav>
          <Link href="/workspace" className={s.navAction}>Sign in <ArrowRight size={17} aria-hidden="true" /></Link>
        </div>
      </header>
      <main id="landing-main">
        <section className={s.hero}>
          <div className={`${s.wrap} ${s.heroGrid}`}>
            <div className={s.intro}>
              <p className={s.kicker}><span /> A PERSONAL HEALTH WORKSPACE</p>
              <h1>Your health,<br /> <em>in one place.</em></h1>
              <p className={s.lede}>Keep reports, medicines, and daily health habits organized. Share the records you choose with your doctor when you need to.</p>
              <div className={s.actions}>
                <Link href="/workspace?mode=register" className={s.primary}>Create account <ArrowRight size={19} aria-hidden="true" /></Link>
                <a href="#landing-tools" className={s.secondary}>Explore features</a>
              </div>
            </div>
            <figure className={s.preview}>
              <div className={s.previewCard} aria-hidden="true">
                <div className={s.previewHead}>
                  <span className={s.previewIcon}><Activity size={23} /></span>
                  <div><strong>Health overview</strong><small>Here’s what’s in your workspace</small></div>
                </div>
                <div className={s.previewRows}>
                  <div><span><FileText size={17} /></span><p><strong>Lab report</strong><small>Review extracted values</small></p><i>To review</i></div>
                  <div><span><Bell size={17} /></span><p><strong>Medicine reminder</strong><small>Track your next dose</small></p><Check size={17} /></div>
                  <div><span><Stethoscope size={17} /></span><p><strong>Doctor appointment</strong><small>See upcoming visits</small></p><Check size={17} /></div>
                </div>
              </div>
              <figcaption>Workspace illustration · No patient data</figcaption>
            </figure>
          </div>
        </section>
        <section id="landing-tools" className={`${s.wrap} ${s.tools}`} aria-labelledby="tools-heading">
          <p className={s.kicker}><span /> EXPLORE WELLNEXA</p>
          <h2 id="tools-heading">Tools for everyday health</h2>
          <ul className={s.featureGrid}>
            {features.map(({ icon: Icon, title, copy }) => (
              <li key={title}><span className={s.featureIcon}><Icon size={22} aria-hidden="true" /></span><h3>{title}</h3><p>{copy}</p></li>
            ))}
          </ul>
        </section>
        <section id="landing-sharing" className={s.sharing} aria-labelledby="sharing-heading">
          <div className={`${s.wrap} ${s.sharingGrid}`}>
            <div><span className={s.sharingIcon}><ShieldCheck size={28} aria-hidden="true" /></span><h2 id="sharing-heading">Choose what your doctor sees</h2></div>
            <div>
              <p>Share selected records with a clinician and revoke access from your patient workspace. You can review information extracted from a report before saving it.</p>
              <Link href="/workspace" className={s.sharingLink}><LockKeyhole size={16} aria-hidden="true" /> Go to the workspace <ArrowRight size={17} aria-hidden="true" /></Link>
            </div>
          </div>
        </section>
      </main>
      <footer className={`${s.wrap} ${s.footer}`}>
        <Link className={s.brand} href="/"><span><HeartPulse size={20} aria-hidden="true" /></span>WellNexa</Link>
        <p>For health management and education, not diagnosis or emergency care.</p>
      </footer>
    </div>
  );
}
