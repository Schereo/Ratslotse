"use client";

import { useSyncExternalStore } from "react";

/** Die Frage, die gerade im Suchfeld der Startseite steht. Das Feld sagt „Deine
 *  Frage ist notiert" — dann nimmt sie auch mit, wer „Anmelden" in der Kopfzeile
 *  oder „Kostenlos registrieren" antippt statt der Knöpfe am Feld. Nur solange
 *  die Seite offen ist, nirgends gespeichert. */
let notiert: string | null = null;
const hoerer = new Set<() => void>();

export function frageNotieren(frage: string | null): void {
  if (frage === notiert) return;
  notiert = frage;
  hoerer.forEach((h) => h());
}

export function useNotierteFrage(): string | null {
  return useSyncExternalStore(
    (h) => { hoerer.add(h); return () => { hoerer.delete(h); }; },
    () => notiert,
    () => null,
  );
}
