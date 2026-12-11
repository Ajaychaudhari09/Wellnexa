import Link from 'next/link';

export const metadata = { title: 'Nexa assistant terms and privacy | WellNexa' };

export default function NexaTerms() {
  return (
    <main className="nexa-terms">
      <Link href="/workspace">Back to WellNexa</Link>
      <h1>Nexa assistant terms and privacy</h1>
      <h2>General wellness education</h2>
      <p>Nexa answers using reviewed public sources. Its answers can be incomplete and are not a diagnosis, a treatment plan, or a substitute for professional care. For personal advice, talk to a qualified clinician.</p>
      <h2>Optional Gemini beta for invited adults</h2>
      <p>Only invited users aged 18 or older with a verified WellNexa email can opt in. You can decline and still use regular Nexa. Your decision is saved to your account and applies across chats and devices. You can change it any time in Nexa.</p>
      <p>If you opt in, Google Gemini may rank a small set of reviewed public wellness excerpts. WellNexa does not send Google your question, conversations, account details, or health records. If you ask Nexa to use your saved records, Gemini is not used. See <a href="https://aistudio.google.com/docs/terms" target="_blank" rel="noreferrer">Google’s Gemini API terms</a>.</p>
      <h2>Your history</h2>
      <p>WellNexa saves questions and answers in your account. You can use Clear history in the full assistant to delete them.</p>
    </main>
  );
}
