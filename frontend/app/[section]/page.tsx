import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { HeartPulse } from "lucide-react";
import PublicFooter, { publicLinks } from "../public-footer";
import s from "../landing.module.css";

const repo = "https://github.com/Ajaychaudhari09/Wellnexa";
const descriptions = {
  about: "A student-built health and wellness workspace.",
  contact: "How to reach the project team about WellNexa.",
  developers: "Source code and technical documentation for the WellNexa capstone.",
  support: "Get help with your account, appointments, and scanned reports.",
};
type Section = keyof typeof descriptions;
type Props = { params: Promise<{ section: string }> };

function sectionKey(value: string): Section {
  if (!Object.hasOwn(descriptions, value)) notFound();
  return value as Section;
}

export const dynamicParams = false;
export function generateStaticParams() {
  return Object.keys(descriptions).map(section => ({ section }));
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const section = sectionKey((await params).section);
  return { title: `${publicLinks.find(([, href]) => href === "/" + section)?.[0]} | WellNexa`, description: descriptions[section] };
}

function ContactChannels() {
  const candidate = (process.env.NEXT_PUBLIC_WELLNEXA_SUPPORT_EMAIL ?? "").trim();
  const email = /^[a-z0-9._+-]+@[a-z0-9.-]+\.[a-z]{2,}$/i.test(candidate) ? candidate : "";
  return (
    <>
      {email ? <p>For project and account-support questions, email <a href={`mailto:${email}`}>{email}</a>.</p> :
        <p>No public support inbox is listed. Use the <a href={`${repo}/issues`}>project’s GitHub issues</a> for general questions or public bug reports.</p>}
      <p>Never include passwords, verification codes, medical reports, or screenshots containing personal information.</p>
    </>
  );
}

export default async function InformationPage({ params }: Props) {
  const section = sectionKey((await params).section);
  const title = publicLinks.find(([, href]) => href === "/" + section)?.[0];
  return (
    <div className={s.landing}>
      <a className={s.skip} href="#information-main">Skip to content</a>
      <header className={s.header}>
        <div className={`${s.wrap} ${s.nav}`}>
          <Link href="/" className={s.brand}><span><HeartPulse size={22} aria-hidden="true" /></span>WellNexa</Link>
          <Link href="/workspace" className={s.navAction}>Sign in</Link>
        </div>
      </header>
      <main id="information-main" className={`${s.wrap} ${s.infoPage}`}>
        <Link href="/">← Home</Link>
        <h1>{title}</h1>
        <p className={s.lede}>{descriptions[section]}</p>
        {section === "about" && <>
          <h2>What WellNexa does</h2>
          <p>WellNexa is an MCA capstone project at GLS University. It brings together personal health records, medicines, appointments, and wellness logs. You can review scanned details before saving and choose which records to share with a clinician.</p>
          <h2>What it doesn’t do</h2>
          <p>WellNexa and its Nexa assistant don’t diagnose conditions, provide emergency care, or replace a healthcare professional. Simulated doctors are labeled and aren’t real providers.</p>
        </>}
        {section === "contact" && <ContactChannels />}
        {section === "developers" && <>
          <h2>Code and documentation</h2>
          <p>The frontend is built with Next.js and React. The API uses FastAPI, with PostgreSQL for hosted storage and Tesseract for report and prescription OCR.</p>
          <ul><li><a href={repo}>WellNexa repository and setup guide</a></li><li><a href={`${repo}/issues`}>Project issues</a></li></ul>
          <p>Use synthetic records when developing or testing. Don’t attach patient information to a bug report.</p>
        </>}
        {section === "support" && <>
          <h2>Sign-in and verification</h2>
          <p>Check your spam folder and the spelling of your email address. To request a fresh verification message or reset your password, use the options in the <Link href="/workspace">workspace</Link>.</p>
          <h2>Scanned reports</h2>
          <p>Compare the extracted values and units against the original report. Correct errors before saving; don’t rely on OCR to interpret results.</p>
          <h2>Need more help?</h2>
          <p>See <Link href="/contact">Contact</Link> for project support and safe bug reporting.</p>
        </>}
      </main>
      <PublicFooter />
    </div>
  );
}
