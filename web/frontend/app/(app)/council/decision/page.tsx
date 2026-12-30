import type { Metadata } from "next";
import { notFound, permanentRedirect } from "next/navigation";
import { PageFrame } from "@/components/page-frame";
import { JsonLd, WithAppConfig } from "@/components/server-page";
import { isAnonymous, loadAppConfig, loadDecision, withoutAttendeeNames } from "@/lib/page-data";
import { vorschauMetadata } from "@/lib/share-metadata";
import { decisionHref, movedDecisionHref } from "@/lib/routes";
import { decisionJsonLd } from "@/lib/structured-data";
import type { DecisionDetail } from "@/lib/types";
import View from "./view";

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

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
 *  (`follow`), das in der Antwort für Gäste fehlt. Eine alte ID leitet er
 *  dann selbst weiter (view.tsx). */
export default async function Page({ searchParams }: Props) {
  const params = await searchParams;
  const nr = decisionId(params.id);
  if (!nr) notFound();
  if (!(await isAnonymous())) return <PageFrame anonymous={false}><View /></PageFrame>;
  const [detail, config] = await Promise.all([loadDecision(nr), loadAppConfig()]);
  if (detail === null) notFound();
  // An old id answers with its successor: one address per decision.
  if (detail && detail.decision.id !== Number(nr)) {
    permanentRedirect(movedDecisionHref(new URLSearchParams(
      Object.entries(params).flatMap(([k, v]) => [v ?? []].flat().map((x) => [k, x]))), detail.decision.id));
  }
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
