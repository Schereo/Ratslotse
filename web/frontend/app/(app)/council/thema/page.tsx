import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { PageFrame } from "@/components/page-frame";
import { JsonLd, WithAppConfig } from "@/components/server-page";
import { isAnonymous, loadAppConfig, loadTopic, loadTopicDossier } from "@/lib/page-data";
import { vorschauMetadata } from "@/lib/share-metadata";
import { themaHref } from "@/lib/routes";
import { topicJsonLd } from "@/lib/structured-data";
import type { EntityDetail } from "@/lib/types";
import View from "./view";

type Props = { searchParams: Promise<{ slug?: string | string[] }> };

function topicSlug(raw: string | string[] | undefined): string | undefined {
  const s = (Array.isArray(raw) ? raw[0] : raw)?.trim();
  return s || undefined;
}

/** Design 29a, P1 — Thema und Anzahl der Beschlüsse in die Link-Vorschau. */
export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const slug = topicSlug((await searchParams).slug);
  return vorschauMetadata("thema", slug, slug ? themaHref(slug) : "");
}

/** Für Gäste kommt das Thema samt Beschlussliste fertig vom Server
 *  (components/page-frame.tsx); mit Sitzungs-Cookie bleibt alles wie bisher
 *  (s. council/decision/page.tsx). */
export default async function Page({ searchParams }: Props) {
  const slug = topicSlug((await searchParams).slug);
  if (!slug) notFound();
  if (!(await isAnonymous())) return <PageFrame anonymous={false}><View /></PageFrame>;
  const [topic, config] = await Promise.all([loadTopic(slug), loadAppConfig()]);
  if (topic === null) notFound();
  // The page of a curated dossier (flag `themenseiten`): its milestones and
  // subtopics come along, so a crawler reads the whole page.
  const link = topic?.themenakte;
  const dossier = link && link.page_slug === slug ? await loadTopicDossier(link.key) : null;
  return (
    <PageFrame anonymous>
      {topic && <JsonLd data={topicJsonLd(topic, dossier)} />}
      <WithAppConfig config={config}>
        {/* Die Ansicht fragt `/council/entity/${slug}` mit dem Slug, wie er in
            der Adresse steht — derselbe Schlüssel hier. */}
        <View initial={topic ? { path: `/council/entity/${slug}`, data: topic as unknown as EntityDetail } : null}
          initialDossier={dossier && link ? { path: `/council/themenakte/${link.key}`, data: dossier } : null} />
      </WithAppConfig>
    </PageFrame>
  );
}
