import type { Metadata } from "next";

/** Nur der Seitentitel — `page.tsx` ist eine Client-Komponente
 *  (`tests/test_seitentitel.py` hält, dass jede Seite einen eigenen hat). */
export const metadata: Metadata = {
  title: "Thema verfolgen",
  description: "Bestätigen, dass du E-Mails zu einem Thema aus dem Oldenburger Rat bekommen möchtest.",
  robots: { index: false, follow: false },
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
