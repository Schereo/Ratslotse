import type { Metadata } from "next";

/** Nur, um der Übersicht einen Namen zu geben.
 *
 *  **Warum eine Routengruppe.** Bis 12/2026 war das Layout darüber
 *  (`haushalt/layout.tsx`) eine Client-Komponente und konnte kein `metadata`
 *  exportieren, die Seite selbst auch nicht. Die Gruppe `(uebersicht)` ändert
 *  die Adresse nicht (`/haushalt`), gibt der Seite aber ein eigenes
 *  Server-Layout — heute für den absoluten Titel, den die Vorlage des
 *  Bereichs sonst doppelt sagen würde. `tests/test_seitentitel.py` hält, dass
 *  jede Seite einen eigenen Titel hat. */
export const metadata: Metadata = {
  // Absolute: The template of haushalt/layout.tsx would make it „Haushalt —
  // Übersicht · Haushalt der Stadt Oldenburg".
  title: { absolute: "Haushalt der Stadt Oldenburg — Übersicht | Ratslotse" },
  description: "Wofür Oldenburg sein Geld ausgibt und woher es kommt — aus Haushaltsplan und Jahresabschluss.",
  alternates: { canonical: "/haushalt" },
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
