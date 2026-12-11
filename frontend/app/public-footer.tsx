import Link from "next/link";
import { HeartPulse } from "lucide-react";
import s from "./landing.module.css";

export const publicLinks = [
  ["About", "/about"],
  ["Contact", "/contact"],
  ["Developers", "/developers"],
  ["Support", "/support"],
] as const;

export default function PublicFooter() {
  return (
    <footer className={`${s.wrap} ${s.footer}`}>
      <Link className={s.brand} href="/"><span><HeartPulse size={20} aria-hidden="true" /></span>WellNexa</Link>
      <nav className={s.footerNav} aria-label="Project information">
        {publicLinks.map(([label, href]) => <Link key={href} href={href}>{label}</Link>)}
      </nav>
      <p>For health management and education, not emergency care. For an emergency in India, <a href="tel:112">call 112</a>.</p>
    </footer>
  );
}
