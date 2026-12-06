import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { PageFrame } from "@/components/page-frame";
import { JsonLd, WithAppConfig } from "@/components/server-page";
import { isAnonymous, loadAppConfig, loadSession, withoutAttendeeNames } from "@/lib/page-data";
import { vorschauMetadata } from "@/lib/share-metadata";
import { sitzungHref } from "@/lib/routes";
import { sessionJsonLd } from "@/lib/structured-data";
import type { SessionDetail } from "@/lib/types";
import View from "./view";

type Props = { searchParams: Promise<{ ksinr?: string | string[] }> };

function sessionNr(raw: string | string[] | undefined): number | undefined {
  const k = Array.isArray(raw) ? raw[0] : raw;
  return k && /^\d+$/.test(k) && Number(k) > 0 ? Number(k) : undefined;
}

/** Die geteilte Sitzung: Gremium und Datum in die Link-Vorschau (die Vorschau
 *  gab es für Sitzungen schon, sie hing nur an der Listen-Adresse). */
export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const nr = sessionNr((await searchParams).ksinr);
  // Kanonisch ohne `&top=`: Der Sprung zu einem Punkt ist dieselbe Seite.
  return vorschauMetadata("sitzung", nr ? String(nr) : undefined, nr ? sitzungHref(nr) : "");
}

/** Für Gäste kommen Tagesordnung und Ergebnisse fertig vom Server, in
 *  derselben Ansicht wie im Browser (components/page-frame.tsx); mit
 *  Sitzungs-Cookie bleibt alles wie bisher (s. council/decision/page.tsx). */
export default async function Page({ searchParams }: Props) {
  const nr = sessionNr((await searchParams).ksinr);
  if (!nr) notFound();
  if (!(await isAnonymous())) return <PageFrame anonymous={false}><View /></PageFrame>;
  const [session, config] = await Promise.all([loadSession(nr), loadAppConfig()]);
  if (session === null) notFound();
  return (
    <PageFrame anonymous>
      {session && <JsonLd data={sessionJsonLd({ ...session, ksinr: nr })} />}
      <WithAppConfig config={config}>
        <View initial={session
          ? { path: `/council/session/${nr}`, data: withoutAttendeeNames(session) as unknown as SessionDetail }
          : null} />
      </WithAppConfig>
    </PageFrame>
  );
}
