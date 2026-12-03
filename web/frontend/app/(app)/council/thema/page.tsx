import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { PageFrame } from "@/components/page-frame";
import { JsonLd, WithAppConfig } from "@/components/server-page";
import { isAnonymous, loadAppConfig, loadTopic } from "@/lib/page-data";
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

/** Das Thema samt Beschlussliste kommt fertig vom Server
 *  (components/page-frame.tsx). */
export default async function Page({ searchParams }: Props) {
  const slug = topicSlug((await searchParams).slug);
  if (!slug) notFound();
  const [anonymous, topic, config] = await Promise.all([isAnonymous(), loadTopic(slug), loadAppConfig()]);
  if (topic === null) notFound();
  // Die Ansicht fragt `/council/entity/${slug}` mit dem Slug, wie er in der
  // Adresse steht — derselbe Schlüssel hier.
  const initial = anonymous && topic
    ? { path: `/council/entity/${slug}`, data: topic as unknown as EntityDetail }
    : null;
  return (
    <PageFrame anonymous={anonymous}>
      {topic && <JsonLd data={topicJsonLd(topic)} />}
      <WithAppConfig config={config}>
        <View initial={initial} />
      </WithAppConfig>
    </PageFrame>
  );
}
