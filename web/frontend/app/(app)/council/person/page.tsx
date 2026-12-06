import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { PageFrame } from "@/components/page-frame";
import { JsonLd, WithAppConfig } from "@/components/server-page";
import { isAnonymous, loadAppConfig, loadElected, loadPerson, type PersonData } from "@/lib/page-data";
import { personHref } from "@/lib/routes";
import { vorschauMetadata } from "@/lib/share-metadata";
import { personJsonLd } from "@/lib/structured-data";
import type { PersonProfil } from "@/lib/types";
import View from "./view";

type Props = { searchParams: Promise<{ slug?: string | string[] }> };

function personSlug(raw: string | string[] | undefined): string | undefined {
  const s = (Array.isArray(raw) ? raw[0] : raw)?.trim();
  return s || undefined;
}

/** Who belongs in a search index: people in a public function — a council
 *  mandate or an office in the administration. Advisory committee members
 *  (associations, advisory boards, experts) can be read here like before,
 *  but are not listed by search engines (Tim's decision on the levers,
 *  06.12.2026; the sitemap lists council mandates only). */
function indexierbar(p: PersonData | null | undefined, elected: unknown): boolean {
  // Fail closed: without an answer from the backend (`undefined`) nobody can
  // say whether this is an advisory member — then no index.
  if (p === undefined) return false;
  // No profile from the protocols yet: only an elected council member counts.
  if (p === null) return Boolean(elected);
  return p.type === "administration" || p.kind === "council";
}

/** Design 29a, P1 — Name und Fraktion in die Link-Vorschau. */
export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const slug = personSlug((await searchParams).slug);
  const meta = await vorschauMetadata("person", slug, slug ? personHref(slug) : "");
  if (!slug) return meta;
  const [person, elected] = await Promise.all([loadPerson(slug), loadElected(slug)]);
  return indexierbar(person, elected) ? meta : { ...meta, robots: { index: false, follow: true } };
}

/** Für Gäste kommt das Profil fertig vom Server (components/page-frame.tsx),
 *  samt dem gewählten Rat, auf den die Ansicht sonst wartet; mit
 *  Sitzungs-Cookie bleibt alles wie bisher (s. council/decision/page.tsx). */
export default async function Page({ searchParams }: Props) {
  const slug = personSlug((await searchParams).slug);
  if (!slug) notFound();
  if (!(await isAnonymous())) return <PageFrame anonymous={false}><View slug={slug} /></PageFrame>;
  const [person, elected, config] = await Promise.all([loadPerson(slug), loadElected(slug), loadAppConfig()]);
  if (person === null && !elected) notFound();
  const named = person ?? elected;
  return (
    <PageFrame anonymous>
      {named && indexierbar(person, elected) && (
        <JsonLd data={personJsonLd({
          slug: named.slug, name: named.name,
          party: person?.type === "council" ? person.party : elected?.list_short ?? null,
          role: person?.type === "administration" ? person.role : null,
        })} />
      )}
      {/* `useGewaehlt` asks react-query for the elected council; known here
          already (`null` = not elected), so the server renders the profile
          instead of the skeleton. */}
      <WithAppConfig config={config} seed={elected === undefined ? [] : [[["gewaehlt", slug], elected]]}>
        <View slug={slug} initial={person ? { path: `/council/person/${slug}`, data: person as unknown as PersonProfil } : null} />
      </WithAppConfig>
    </PageFrame>
  );
}
