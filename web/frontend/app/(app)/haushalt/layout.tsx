"use client";

import { usePreload } from "@/lib/use-fetch";
import { FortschrittMerker } from "@/components/haushalt/fortschritt-merker";
import { DOCUMENTS_URL } from "@/components/haushalt/source";

// Das Layout des Haushalts-Bereichs — die zwanzig Seiten unter /haushalt.
//
// Bis 12/2026 stand hier ein Rechte-Gate (Recht `budget`, davor bis 09/2026
// ein Umgebungs-Gate für dev). Seit Tims Entscheidung vom 04.12.2026 ist der
// Haushalt öffentlich wie Beschlüsse und Sitzungen, auch ohne Konto: Die
// Zahlen sind Veröffentlichungen der Stadt, und der Link aus der App landete
// im Browser sonst vor einer Anmeldung.
//
// Der Bereich lebt INNERHALB von app/(app)/ und erbt damit dessen Layout
// (Navigation, Auth) — anders als die Kommunalwahl, die bewusst außerhalb
// liegt. Hier steht deshalb nur, was alle Seiten des Bereichs teilen.
export default function HaushaltLayout({ children }: { children: React.ReactNode }) {
  // Das Belegverzeichnis braucht jede Seite des Bereichs (`Quellenkontext`),
  // gerendert wird es aber erst nach ihren Hauptdaten — der Abruf kam deshalb
  // als eigene zweite Welle und war auf zehn Seiten die letzte Antwort. Hier
  // startet er zusammen mit den Hauptdaten und gilt danach für alle Schritte.
  usePreload([DOCUMENTS_URL]);

  return (
    <>
      {/* Merkt sich besuchte Unterseiten für den Wegweiser-Lesestand — im
          Layout, damit es einmal für alle Seiten gilt. */}
      <FortschrittMerker />
      {children}
    </>
  );
}
