import type { Metadata } from "next";
import { ClassicLanding } from "@/components/landing/classic";
import { Landing } from "@/components/landing/landing";
import { WithAppConfig } from "@/components/server-page";
import { isAnonymous, loadAppConfig, loadLanding, loadTopicPages } from "@/lib/page-data";

export const metadata: Metadata = {
  alternates: { canonical: "/" },
  title: "Ratslotse — Oldenburger Ratsinformationen verständlich",
  description:
    "Beschlüsse des Oldenburger Stadtrats durchsuchen, Fragen in eigenen Worten stellen, Themen auf der Karte entdecken und den Rat besser verstehen. Aus dem amtlichen Ratsinformationssystem, verständlich aufbereitet.",
};

/** Welche Fassung gilt, entscheidet der Server (Schalter `startseite-suche`):
 *  Der Browser bekommt nur eine zu sehen, und sie ist fertig.
 *
 *  Bei jedem Aufruf gerendert, nicht beim Bauen: Gebaut wird ohne Backend, eine
 *  vorgerenderte Seite trüge nach jedem Deploy die alte Fassung ohne Inhalt.
 *  `isAnonymous` liest dafür den Cookie; die Antworten des Backends kommen aus
 *  Nexts Datenspeicher (`lib/page-data.ts`). */
export default async function LandingPage() {
  const [, config] = await Promise.all([isAnonymous(), loadAppConfig()]);
  if (!config?.features.includes("startseite-suche")) return <ClassicLanding />;
  const [content, themen] = await Promise.all([loadLanding(), loadTopicPages()]);
  return (
    <WithAppConfig config={config}>
      <Landing content={content} themen={themen?.pages ?? []} />
    </WithAppConfig>
  );
}
