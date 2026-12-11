import type { Metadata } from "next";
import "../src/styles.css";
import "../src/feedback.css";

export const metadata: Metadata = {
  title: "WellNexa AI — Personal Healthcare & Wellness Platform",
  description:
    "AI-powered integrated personal healthcare, OCR medical reports, medication adherence, and clinical portal.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
