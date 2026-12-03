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
  const [meta] = await Promise.all([
    vorschauMetadata("decision", nr, nr ? decisionHref(nr) : ""),
    nr && loadDecision(nr), isAnonymous(), loadAppConfig(),
  ]);
  return meta;
}

/** Der Beschluss kommt fertig vom Server (Suchmaschinen, KI-Suchen, Gäste
 *  ohne JavaScript-Wartezeit); die Ansicht ist dieselbe wie im Browser
 *  (components/page-frame.tsx). */
export default async function Page({ searchParams }: Props) {
  const nr = decisionId((await searchParams).id);
  if (!nr) notFound();
  const [anonymous, detail, config] = await Promise.all([isAnonymous(), loadDecision(nr), loadAppConfig()]);
  if (detail === null) notFound();
  // Only guests get the server's answer as their starting point: for a signed-in
  // reader it lacks the personal part (`follow`), the browser fetches as before.
  const initial = anonymous && detail
    ? { path: `/council/decision/${nr}`, data: withoutAttendeeNames(detail) as unknown as DecisionDetail }
    : null;
  return (
    <PageFrame anonymous={anonymous}>
      {detail && <JsonLd data={decisionJsonLd(detail)} />}
      <WithAppConfig config={config}>
        <View initial={initial} />
      </WithAppConfig>
    </PageFrame>
  );
}
