import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { PageFrame } from "@/components/page-frame";
import { Ratsmitglieder } from "@/components/ratsmitglieder";
import { Card } from "@/components/ui/card";
import { JsonLd, WithAppConfig } from "@/components/server-page";
import {
  isAnonymous, loadAppConfig, loadArchive, loadElected, loadMemberDirectory, loadPerson, loadStatement, type PersonData,
} from "@/lib/page-data";
import { councilSeat } from "@/lib/person-page";
import { personHref, ratsmitgliederHref } from "@/lib/routes";
import { risPerson } from "@/lib/ris";
import { vorschauMetadata } from "@/lib/share-metadata";
import { memberDirectoryJsonLd, personJsonLd } from "@/lib/structured-data";
import type { MemberDetail, PersonProfil } from "@/lib/types";
import View, { type PersonContext } from "./view";

type Props = { searchParams: Promise<{ slug?: string | string[] }> };

function personSlug(raw: string | string[] | undefined): string | undefined {
  const s = (Array.isArray(raw) ? raw[0] : raw)?.trim();
  return s || undefined;
}

/** Who belongs in a search index: people in a public function — a council
 *  mandate or an office in the administration. Advisory committee members
 *  (associations, advisory boards, experts) can be read here like before,
 *  but are not listed by search engines (Tim's decision on the levers,
 *  06.12.2026; the sitemap draws the same line). */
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
  if (!slug) {
    return {
      title: "Ratsmitglieder der Stadt Oldenburg | Ratslotse",
      description: "Wer im Oldenburger Stadtrat sitzt, nach Liste und Wahlbereich — dazu die Stadtverwaltung mit Amt und alle früheren Ratsmitglieder seit 2006.",
      alternates: { canonical: ratsmitgliederHref },
    };
  }
  const meta = await vorschauMetadata("person", slug, personHref(slug));
  const [person, elected] = await Promise.all([loadPerson(slug), loadElected(slug)]);
  return indexierbar(person, elected) ? meta : { ...meta, robots: { index: false, follow: true } };
}

/** The seat in the council and today's date: the same for everyone, so guests
 *  and accounts get it from the server. The directory knows a person only by
 *  the canonical slug — an older spelling is folded by the profile. */
async function personContext(slug: string): Promise<PersonContext> {
  const [directory, person, archive] = await Promise.all([loadMemberDirectory(), loadPerson(slug), loadArchive()]);
  return {
    today: new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Berlin" }).format(new Date()),
    seat: councilSeat(directory, person?.slug ?? slug),
    termStart: directory?.term_start ?? null,
    committees: archive ? [...archive.committees.map((c) => c.name), ...archive.closed] : [],
  };
}

/** What the structured data may say about somebody, in the right tense. */
function publicFunction(
  named: { slug: string; name: string }, person: PersonData | null,
  elected: Awaited<ReturnType<typeof loadElected>> | null, context: PersonContext,
): Parameters<typeof personJsonLd>[0] {
  const base = { slug: named.slug, name: named.name };
  if (person?.type === "administration") return { ...base, inCouncil: false, role: person.aktiv ? person.role : null };
  // The contract does not type `ris` yet; the view reads it the same way.
  const ris = (person as unknown as MemberDetail | null)?.ris ?? null;
  const inCouncil = context.termStart ? !!context.seat
    : !!ris?.memberships.some((m) => m.committee === "Rat" && !m.valid_until);
  return {
    ...base, inCouncil,
    party: inCouncil && !elected?.affiliation ? elected?.list_short ?? person?.party : null,
    offices: ris?.memberships,
    attended: person?.committees.find((c) => c.committee === "Rat"),
    source: ris ? risPerson(ris.kpenr) : null,
  };
}

/** Für Gäste kommt das Profil fertig vom Server (components/page-frame.tsx),
 *  samt dem gewählten Rat, auf den die Ansicht sonst wartet; mit
 *  Sitzungs-Cookie bleibt alles wie bisher (s. council/decision/page.tsx). */
export default async function Page({ searchParams }: Props) {
  const slug = personSlug((await searchParams).slug);
  if (!slug) return <Verzeichnis />;
  const context = await personContext(slug);
  if (!(await isAnonymous())) return <PageFrame anonymous={false}><View slug={slug} context={context} /></PageFrame>;
  const [person, elected, config, statement] = await Promise.all([
    loadPerson(slug), loadElected(slug), loadAppConfig(), loadStatement(slug),
  ]);
  if (person === null && !elected) notFound();
  const named = person ?? elected;
  return (
    <PageFrame anonymous>
      {named && indexierbar(person, elected) && (
        <JsonLd data={personJsonLd(publicFunction(named, person ?? null, elected ?? null, context))} />
      )}
      {/* `useGewaehlt` asks react-query for the elected council; known here
          already (`null` = not elected), so the server renders the profile
          instead of the skeleton. */}
      <WithAppConfig config={config} seed={elected === undefined ? [] : [[["gewaehlt", slug], elected]]}>
        <View slug={slug} context={context}
          initial={person ? { path: `/council/person/${slug}`, data: person as unknown as PersonProfil } : null}
          statement={statement ? { path: `/council/person/${slug}/statement`, data: statement } : null} />
      </WithAppConfig>
    </PageFrame>
  );
}

/** Without a slug: the directory of the council and the administration
 *  (components/ratsmitglieder.tsx) — the way in to the person pages. */
async function Verzeichnis() {
  const [anonymous, daten] = await Promise.all([isAnonymous(), loadMemberDirectory()]);
  if (daten === null) notFound();
  return (
    <PageFrame anonymous={anonymous}>
      {daten ? (
        <>
          <JsonLd data={memberDirectoryJsonLd("Ratsmitglieder der Stadt Oldenburg", daten.current)} />
          <Ratsmitglieder daten={daten} />
        </>
      ) : (
        // Without the backend: the frame stands, the content says so.
        <Card className="mx-auto mt-6 max-w-4xl p-6 text-center text-sm text-muted-foreground">
          Das Verzeichnis antwortet gerade nicht. Versuch es in ein paar Minuten noch einmal.
        </Card>
      )}
    </PageFrame>
  );
}
