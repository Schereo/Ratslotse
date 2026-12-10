import type { Metadata } from "next";

/** Nur, um der Seite einen Namen zu geben: `page.tsx` ist eine
 *  Client-Komponente und kann kein `metadata` exportieren — bis 10/2026 trug
 *  der Tab deshalb den langen Titel aus dem Wurzel-Layout
 *  (s. `app/(app)/dashboard/layout.tsx`). `tests/test_seitentitel.py` hält,
 *  dass jede Seite einen eigenen Titel hat.
 *  Der Titel ist derselbe wie in `kern/knowledge.py` (Lottis Seitenwissen). */
export const metadata: Metadata = {
  title: "Pflichtausgaben und Spielraum",
  description: "Welche Ausgaben der Stadt gesetzlich vorgeschrieben sind und wo der Rat frei entscheidet.",
  alternates: { canonical: "/haushalt/pflicht" },
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
