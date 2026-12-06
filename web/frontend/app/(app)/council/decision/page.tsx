import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { PageFrame } from "@/components/page-frame";
import { JsonLd, WithAppConfig } from "@/components/server-page";
import { isAnonymous, loadAppConfig, loadDecision, withoutAttendeeNames } from "@/lib/page-data";
import { vorschauMetadata } from "@/lib/share-metadata";
import { decisionHref } from "@/lib/routes";
import { decisionJsonLd } from "@/lib/structured-data";
import type { DecisionDetail } from "@/lib/types";
import View from "./view";

type Props = { searchParams: Promise<{ id?: string | string[] }> };

function decisionId(raw: string | string[] | undefined): string | undefined {
  const id = Array.isArray(raw) ? raw[0] : raw;
  return id && /^\d+$/.test(id) ? id : undefined;
}

/** Design 29a, P1 — schreibt Titel, Ergebnis, Gremium und Datum in die
 *  Link-Vorschau. */
export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const nr = decisionId((await searchParams).id);
  return vorschauMetadata("decision", nr, nr ? decisionHref(nr) : "");
}

/** Für Gäste (Suchmaschinen, KI-Suchen, geteilte Links) kommt der Beschluss
 *  fertig vom Server, in derselben Ansicht wie im Browser
 *  (components/page-frame.tsx). Wer ein Sitzungs-Cookie hat, bekommt die Seite
 *  wie bisher: Der Browser holt den Beschluss selbst, samt dem Persönlichen
 *  (`follow`), das in der Antwort für Gäste fehlt. */
export default async function Page({ searchParams }: Props) {
  const nr = decisionId((await searchParams).id);
  if (!nr) notFound();
  if (!(await isAnonymous())) return <PageFrame anonymous={false}><View /></PageFrame>;
  const [detail, config] = await Promise.all([loadDecision(nr), loadAppConfig()]);
  if (detail === null) notFound();
  return (
    <PageFrame anonymous>
      {detail && <JsonLd data={decisionJsonLd(detail)} />}
      <WithAppConfig config={config}>
        <View initial={detail
          ? { path: `/council/decision/${nr}`, data: withoutAttendeeNames(detail) as unknown as DecisionDetail }
          : null} />
      </WithAppConfig>
    </PageFrame>
  );
}
