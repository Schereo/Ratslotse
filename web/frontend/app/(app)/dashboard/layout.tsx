import type { Metadata } from "next";
import { WithAppConfig } from "@/components/server-page";
import { loadAppConfig } from "@/lib/page-data";

/**
 * Der Name der Seite — und die Schalter, bevor sie rendert.
 *
 * **Warum ein eigenes Layout.** `page.tsx` ist eine Client-Komponente und
 * kann kein `metadata` exportieren; ohne diese Datei trug der Tab den langen
 * Marketing-Titel aus dem Wurzel-Layout.
 *
 * **Und warum das über Kosmetik hinausgeht.** Die `h1` der Seite ist ein Gruß
 * mit dem Anzeigenamen („Moin, Ratsfrau!"). Lotti darf beides nicht sehen
 * (`lib/assistentin.ts::seitenUeberschrift`), schickt deshalb eine leere
 * Überschrift — und Fenster wie Backend fallen auf den Seitentitel zurück.
 * Der heißt damit hier genauso wie in `kern/knowledge.py` („Heute").
 */
export const metadata: Metadata = {
  title: "Heute",
  description: "Was seit dem letzten Besuch dazugekommen ist: neue Beschlüsse, "
    + "anstehende Sitzungen und was in den eigenen Vierteln passiert.",
};

/** The flags come with the page (from the data cache, five minutes): `heute-neu`
 *  decides the whole arrangement, and asked for in the browser it would arrive
 *  after the first cards. Without an answer the browser asks as before. */
export default async function Layout({ children }: { children: React.ReactNode }) {
  return <WithAppConfig config={await loadAppConfig()}>{children}</WithAppConfig>;
}
