"use client";

import { usePreload } from "@/lib/use-fetch";
import { FortschrittMerker } from "@/components/haushalt/fortschritt-merker";
import { usePathname } from "next/navigation";
import { seitenDokumenteUrl } from "@/lib/haushalt-ssr";
import { pfad } from "@/lib/utils";

/** What all pages of the budget section share in the browser — moved out of
 *  haushalt/layout.tsx in 12/2026, so the layout can be a server component
 *  and give every page of the section the same title suffix. */
export function HaushaltHuelle({ children }: { children: React.ReactNode }) {
  // Das Belegverzeichnis braucht jede Seite des Bereichs (`Quellenkontext`),
  // gerendert wird es aber erst nach ihren Hauptdaten — der Abruf kam deshalb
  // als eigene zweite Welle und war auf zehn Seiten die letzte Antwort. Hier
  // startet er zusammen mit den Hauptdaten und gilt danach für alle Schritte.
  // Für Gäste liegt es schon vom Server bei (lib/haushalt-ssr.ts); dann fragt
  // `usePreload` nicht noch einmal.
  // Seit 12/2026 der Ausschnitt der Seite (`SEITEN_BELEGE`), nicht alles.
  usePreload([seitenDokumenteUrl(pfad(usePathname()))]);

  return (
    <>
      {/* Merkt sich besuchte Unterseiten für den Wegweiser-Lesestand — im
          Layout, damit es einmal für alle Seiten gilt. */}
      <FortschrittMerker />
      {children}
    </>
  );
}
