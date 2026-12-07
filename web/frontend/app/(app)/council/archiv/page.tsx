import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ChevronLeft, ChevronRight, Rss, Users } from "lucide-react";
import {
  KICKER, SitzungsGruppe, SuchFeld, TITEL, heuteBerlin, zahl, type ArchivSitzung,
} from "@/components/archiv";
import { PageFrame } from "@/components/page-frame";
import { JsonLd } from "@/components/server-page";
import { Card } from "@/components/ui/card";
import { shortCommittee } from "@/lib/committees";
import { feedHref, feedTitle } from "@/lib/feed";
import { isAnonymous, loadArchive, loadArchiveSessions, type ArchiveIndex } from "@/lib/page-data";
import { archivHref, ratsmitgliederHref } from "@/lib/routes";
import { archiveJsonLd } from "@/lib/structured-data";

/**
 * The council archive: every committee and every year, each with its
 * sessions — the way INTO the public council pages by links.
 *
 * Before 12/2026 a session page was reachable only from one of its decisions
 * or from the sitemap; a crawler or an agent starting at the front page found
 * nothing to follow. Three views of one page (query parameters, like every
 * detail page — lib/routes.ts):
 * - no parameter: the index of committees and years;
 * - `?gremium=…`: the sessions of one committee, by year;
 * - `?jahr=…`: the sessions of one year, by month (both together narrow it).
 *
 * Renders completely on the server and is the same for everyone — nothing
 * personal is on it.
 */
type Props = { searchParams: Promise<{ gremium?: string | string[]; jahr?: string | string[] }> };

function auswahl(raw: Awaited<Props["searchParams"]>): { gremium: string | null; jahr: number | null } {
  const eins = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v)?.trim() || null;
  const g = eins(raw.gremium);
  const j = eins(raw.jahr);
  return { gremium: g, jahr: j && /^\d{4}$/.test(j) ? Number(j) : null };
}

function titelFuer(gremium: string | null, jahr: number | null): string {
  if (gremium && jahr) return `${gremium} ${jahr}`;
  if (gremium) return gremium;
  return `Sitzungen ${jahr}`;
}

export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const { gremium, jahr } = auswahl(await searchParams);
  const url = archivHref({ gremium, jahr });
  // The feed of the committee shown, else the one of all committees — so a
  // feed reader given this page finds it (`<link rel="alternate">`).
  const types = { "application/atom+xml": [{ url: feedHref(gremium), title: feedTitle(gremium) }] };
  if (!gremium && !jahr) {
    return {
      title: "Ratsarchiv: Rat und Ausschüsse der Stadt Oldenburg | Ratslotse",
      description: "Alle Sitzungen des Oldenburger Stadtrats und seiner Ausschüsse seit 2006 — nach Gremium und Jahr, mit Tagesordnung, Beschlüssen und Protokoll.",
      alternates: { canonical: url, types },
    };
  }
  const wer = gremium ? `${gremium} der Stadt Oldenburg` : "Rat und Ausschüsse der Stadt Oldenburg";
  return {
    title: `${wer}: Sitzungen${jahr ? ` ${jahr}` : ""} | Ratslotse`,
    description: `Alle Sitzungen${jahr ? ` ${jahr}` : ""} — ${wer}, mit Tagesordnung, Beschlüssen und Protokoll.`,
    alternates: { canonical: url, types },
  };
}

export default async function Page({ searchParams }: Props) {
  const { gremium, jahr } = auswahl(await searchParams);
  const anonymous = await isAnonymous();
  const index = await loadArchive();
  if (index === null) notFound();
  if (!gremium && !jahr) {
    return (
      <PageFrame anonymous={anonymous}>
        <JsonLd data={archiveJsonLd("Ratsarchiv der Stadt Oldenburg", archivHref(), [])} />
        <Uebersicht index={index} />
      </PageFrame>
    );
  }
  const daten = await loadArchiveSessions(gremium, jahr);
  if (daten === null) notFound();
  const trail = [
    ...(gremium ? [{ name: gremium, url: archivHref({ gremium }) }] : []),
    ...(jahr ? [{ name: String(jahr), url: archivHref({ gremium, jahr }) }] : []),
  ];
  return (
    <PageFrame anonymous={anonymous}>
      {daten && <JsonLd data={archiveJsonLd(titelFuer(gremium, jahr), archivHref({ gremium, jahr }), trail)} />}
      <Liste gremium={gremium} jahr={jahr} index={index} sitzungen={daten?.sessions ?? null} />
    </PageFrame>
  );
}

/** Without the backend: the frame stands, the content says so. */
function Ausfall() {
  return (
    <Card className="mt-6 p-6 text-center text-sm text-muted-foreground">
      Das Archiv antwortet gerade nicht. Versuch es in ein paar Minuten noch einmal.
    </Card>
  );
}

function Uebersicht({ index }: { index: ArchiveIndex | undefined }) {
  const sitzungen = index?.years.reduce((n, y) => n + y.sessions, 0) ?? 0;
  const erstes = index?.years.at(-1)?.year;
  // A committee that has not met for a year is history (renamed, dissolved).
  const grenze = `${Number(heuteBerlin().slice(0, 4)) - 1}${heuteBerlin().slice(4)}`;
  const aktiv = index?.committees.filter((c) => c.last_date >= grenze) ?? [];
  const frueher = index?.committees.filter((c) => c.last_date < grenze) ?? [];
  return (
    <div className="mx-auto max-w-4xl">
      <p className={KICKER}>Ratsarchiv</p>
      <h1 className={`mt-1.5 ${TITEL}`}>Rat und Ausschüsse der Stadt Oldenburg</h1>
      {index && (
        <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-meta text-muted-foreground">
          <span>{zahl(sitzungen)} Sitzungen seit {erstes}</span>
          <FeedLink gremium={null} />
        </p>
      )}
      <SuchFeld className="mt-5" />
      {!index ? <Ausfall /> : (
        <>
          <Link href={ratsmitgliederHref} prefetch={false}
            className="group mt-6 flex min-h-11 items-center gap-3 rounded-xl border border-border bg-card px-4 py-3 transition-colors hover:border-primary/50 hover:bg-muted">
            <Users aria-hidden className="h-4 w-4 shrink-0 text-muted-foreground" />
            <span className="min-w-0 flex-1">
              <span className="block text-quelle font-medium text-foreground">Ratsmitglieder</span>
              <span className="mt-0.5 block text-meta text-muted-foreground">Wer im Rat sitzt, die Stadtverwaltung und alle früheren Mitglieder</span>
            </span>
            <ChevronRight aria-hidden className="h-4 w-4 shrink-0 text-muted-foreground group-hover:text-primary" />
          </Link>
          <GremienListe titel="Gremien" id="gremien" gremien={aktiv} />
          {frueher.length > 0 && <GremienListe titel="Frühere Gremien" id="fruehere" gremien={frueher} />}
          <section aria-labelledby="jahre" className="mt-8">
            <h2 id="jahre" className="font-display text-lg font-bold text-foreground">Jahre</h2>
            <ul className="mt-2 grid grid-cols-[repeat(auto-fill,minmax(7.5rem,1fr))] gap-2">
              {index.years.map((y) => (
                <li key={y.year}>
                  <Link href={archivHref({ jahr: y.year })} prefetch={false}
                    className="flex min-h-11 flex-col rounded-lg border border-border bg-card px-3 py-2 transition-colors hover:border-primary/50 hover:bg-muted">
                    <span className="font-display text-base font-bold tabular-nums text-foreground">{y.year}</span>
                    <span className="text-meta text-muted-foreground">{zahl(y.sessions)} Sitzungen</span>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </div>
  );
}

function GremienListe({ titel, id, gremien }: { titel: string; id: string; gremien: ArchiveIndex["committees"] }) {
  return (
    <section aria-labelledby={id} className="mt-8">
      <h2 id={id} className="font-display text-lg font-bold text-foreground">{titel}</h2>
      <Card className="mt-2 p-1.5">
        <ul className="divide-y divide-border/60">
          {gremien.map((c) => (
            <li key={c.name}>
              <Link href={archivHref({ gremium: c.name })} prefetch={false}
                className="group flex min-h-11 items-center gap-3 rounded-lg px-3 py-2.5 transition-colors hover:bg-muted">
                <span className="min-w-0 flex-1">
                  <span className="block text-quelle font-medium text-foreground [overflow-wrap:anywhere]">{c.name}</span>
                  <span className="mt-0.5 block text-meta text-muted-foreground">
                    {zahl(c.sessions)} {c.sessions === 1 ? "Sitzung" : "Sitzungen"} · {jahre(c.first_date, c.last_date)}
                  </span>
                </span>
                <ChevronRight aria-hidden className="h-4 w-4 shrink-0 text-muted-foreground group-hover:text-primary" />
              </Link>
            </li>
          ))}
        </ul>
      </Card>
    </section>
  );
}

function jahre(von: string, bis: string): string {
  const a = von.slice(0, 4);
  const b = bis.slice(0, 4);
  return a === b ? a : `${a}–${b}`;
}

const MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
  "September", "Oktober", "November", "Dezember"];

function gruppieren(sitzungen: ArchivSitzung[], nach: "jahr" | "monat"): [string, ArchivSitzung[]][] {
  const gruppen = new Map<string, ArchivSitzung[]>();
  for (const s of sitzungen) {
    const k = nach === "jahr" ? s.session_date.slice(0, 4) : MONATE[Number(s.session_date.slice(5, 7)) - 1] ?? "";
    gruppen.set(k, [...(gruppen.get(k) ?? []), s]);
  }
  return [...gruppen];
}

function Liste({ gremium, jahr, index, sitzungen }: {
  gremium: string | null; jahr: number | null; index: ArchiveIndex | undefined; sitzungen: ArchivSitzung[] | null;
}) {
  const heute = heuteBerlin();
  const jahre = index?.years.map((y) => y.year) ?? [];
  const pos = jahr ? jahre.indexOf(jahr) : -1;
  const neuer = pos > 0 ? jahre[pos - 1] : null;
  const aelter = pos >= 0 && pos < jahre.length - 1 ? jahre[pos + 1] : null;
  const gremiumInfo = gremium ? index?.committees.find((c) => c.name === gremium) : undefined;
  // A single year reads by month, a committee across all years by year.
  const gruppen = sitzungen ? gruppieren(sitzungen, jahr ? "monat" : "jahr") : [];
  return (
    <div className="mx-auto max-w-4xl">
      <nav aria-label="Brotkrumen" className={KICKER}>
        <Link href={archivHref()} className="underline decoration-muted-foreground/40 underline-offset-2 hover:text-foreground">Ratsarchiv</Link>
        {gremium && jahr && (
          <> / <Link href={archivHref({ gremium })} className="underline decoration-muted-foreground/40 underline-offset-2 hover:text-foreground">{shortCommittee(gremium)}</Link></>
        )}
      </nav>
      <h1 className={`mt-1.5 ${TITEL}`}>{titelFuer(gremium, jahr)}</h1>
      <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-meta text-muted-foreground">
        <span>
          {sitzungen ? `${zahl(sitzungen.length)} ${sitzungen.length === 1 ? "Sitzung" : "Sitzungen"}` : ""}
          {gremiumInfo && !jahr ? ` · ${jahreText(gremiumInfo.first_date, gremiumInfo.last_date)}` : ""}
          {jahr && !gremium ? " · Rat und alle Ausschüsse" : ""}
        </span>
        {gremium && <FeedLink gremium={gremium} />}
      </p>

      {jahr && (neuer || aelter) && (
        <nav aria-label="Jahre" className="mt-4 flex flex-wrap gap-2">
          {neuer && (
            <Link href={archivHref({ gremium, jahr: neuer })} prefetch={false}
              className="inline-flex min-h-10 items-center gap-1 rounded-full border border-border bg-card px-3 text-sm text-foreground hover:bg-muted">
              <ChevronLeft aria-hidden className="h-4 w-4" /> {neuer}
            </Link>
          )}
          {aelter && (
            <Link href={archivHref({ gremium, jahr: aelter })} prefetch={false}
              className="inline-flex min-h-10 items-center gap-1 rounded-full border border-border bg-card px-3 text-sm text-foreground hover:bg-muted">
              {aelter} <ChevronRight aria-hidden className="h-4 w-4" />
            </Link>
          )}
        </nav>
      )}
      {!jahr && gruppen.length > 1 && (
        <nav aria-label="Springe zu Jahr" className="mt-4 flex flex-wrap gap-1.5">
          {gruppen.map(([j]) => (
            <a key={j} href={`#jahr-${j}`}
              className="inline-flex min-h-8 items-center rounded-full border border-border bg-card px-2.5 text-meta tabular-nums text-foreground hover:bg-muted">
              {j}
            </a>
          ))}
        </nav>
      )}

      {!sitzungen ? <Ausfall /> : gruppen.map(([titel, liste]) => (
        <SitzungsGruppe key={titel} titel={titel} id={jahr ? `monat-${titel}` : `jahr-${titel}`}
          sitzungen={liste} mitGremium={!gremium} heute={heute} />
      ))}
    </div>
  );
}

/** „seit 2006" for a committee that still meets, „2013–2021" for one that
 *  no longer does. */
function jahreText(von: string, bis: string): string {
  const laeuft = bis.slice(0, 4) >= String(Number(heuteBerlin().slice(0, 4)) - 1);
  return laeuft && von.slice(0, 4) !== bis.slice(0, 4) ? `seit ${von.slice(0, 4)}` : jahre(von, bis);
}

/** The feed of new decisions — all committees or this one (lib/feed.ts). A
 *  plain link: a feed reader takes the address, a browser shows the XML. */
function FeedLink({ gremium }: { gremium: string | null }) {
  return (
    <a href={feedHref(gremium)} type="application/atom+xml"
      className="inline-flex min-h-6 items-center gap-1 underline decoration-muted-foreground/40 underline-offset-2 hover:text-foreground">
      <Rss aria-hidden className="h-3.5 w-3.5" />
      {gremium ? "Beschlüsse als Feed" : "Neue Beschlüsse als Feed"}
    </a>
  );
}
