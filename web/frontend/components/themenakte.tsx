"use client";

// The curated topic page (flag `themenseiten`): what `/council/thema` shows
// when the entity is the page of a curated dossier (council/themenakten.py).
//
// EVERYTHING IS BUILT IN THE BACKEND (`themenakten.public_dossier_view`):
// milestones, subtopics, order, labels and dates arrive ready — this file only
// lays them out. Grammar: the timeline of DESIGNSPRACHE § 5 (rail, 10 px dots,
// the latest recorded station filled), outcomes in lists as dot + word, press
// releases dashed because they are not ours.

import { useState } from "react";
import Link from "next/link";
import { ArrowRight, ChevronDown, ExternalLink, FolderOpen } from "lucide-react";
import { OutcomeDot } from "@/components/decision-ui";
import { FragDenRatChat } from "@/components/frag-den-rat-chat";
import { KiStern } from "@/components/ki-stern";
import { useAuth } from "@/lib/auth";
import { fragenHref, themaHref } from "@/lib/routes";
import type { DecisionOutcome } from "@/lib/types";
import { cn } from "@/lib/utils";
import type { ApiAntwort } from "@/lib/vertrag";

export type Themenakte = ApiAntwort<"/council/themenakte/{key}">;
export type ThemenakteLink = { key: string; title: string; page_slug: string };
type Meilenstein = Themenakte["meilensteine"][number];
type Teilthema = Themenakte["teilthemen"][number];
type Eintrag = Teilthema["eintraege"][number];

const zahl = (n: number) => n.toLocaleString("de-DE");

/** „26.06.2023“ from the ISO date — without `new Date`, which slips to the
 *  previous day depending on the time zone. */
function datumKurz(iso: string | null): string {
  if (!iso) return "";
  const [j, m, t] = iso.split("-");
  return t && m && j ? `${t}.${m}.${j}` : iso;
}

/** Title and the three counts. The counts are the size of the dossier — the
 *  same holdings every question on this page draws from. */
export function ThemenakteKopf({ akte }: { akte: Themenakte }) {
  const z = akte.zaehler;
  const zahlen: [number, string][] = [
    [z.beschluesse, z.beschluesse === 1 ? "Beschluss" : "Beschlüsse"],
    [z.pressemitteilungen, z.pressemitteilungen === 1 ? "Pressemitteilung" : "Pressemitteilungen"],
    [z.wortbeitraege, z.wortbeitraege === 1 ? "Wortbeitrag" : "Wortbeiträge"],
  ];
  return (
    <header className="mt-3">
      <p className="font-mono text-meta uppercase tracking-[0.07em] text-muted-foreground">
        Thema{akte.stand_label && <> · Stand {akte.stand_label}</>}
      </p>
      <h1 className="mt-1.5 hyphens-auto font-display text-2xl font-bold leading-tight text-foreground sm:text-[32px] sm:leading-10">
        {akte.title}
      </h1>
      {akte.description && (
        <p className="mt-2 max-w-[62ch] text-lese text-foreground">{akte.description}</p>
      )}
      <dl className="mt-4 flex flex-wrap gap-x-7 gap-y-3">
        {zahlen.filter(([n]) => n > 0).map(([n, wort]) => (
          <div key={wort} className="flex flex-col-reverse">
            <dt className="text-meta text-muted-foreground">{wort}</dt>
            <dd className="font-display text-[26px] font-semibold leading-8 tabular-nums text-foreground">{zahl(n)}</dd>
          </div>
        ))}
      </dl>
    </header>
  );
}

/** „Frag den Rat“ on the topic page. The page travels along as
 *  `screen.refs.slug`; the server pins the whole dossier to the question
 *  (web/backend … `ask`), so „Was kostet der Bau?“ needs no project name. */
export function ThemenakteFrage({ akte }: { akte: Themenakte }) {
  return (
    <section aria-labelledby="frag-zum-thema"
      className="rounded-2xl border border-primary/25 bg-card shadow-sm">
      <div className="border-b border-border px-4 py-3.5">
        <h2 id="frag-zum-thema" className="font-display text-base font-semibold text-foreground">
          Frag den Rat
          <KiStern className="ml-1" text="Automatische Antwort aus dem Ratsarchiv. Kann unvollständig sein — Quellen prüfen." />
        </h2>
        <p className="text-sm text-muted-foreground">zu diesem Thema</p>
      </div>
      <FragDenRatChat seite={{ route: "/council/thema", refs: { slug: akte.page_slug } }}
        vorschlaege={akte.beispielfragen} platzhalter="Deine Frage zum Thema …"
        fallbackHref={(q) => `${fragenHref({ q })}&chip=1`} />
    </section>
  );
}

function StationPunkt({ m, stand }: { m: Meilenstein; stand: boolean }) {
  return (
    <span aria-hidden className={cn(
      "absolute left-[3px] top-[7px] h-2.5 w-2.5 rounded-full border-2",
      stand ? "border-primary bg-primary shadow-[0_0_0_3px_hsl(var(--primary)/0.15)]"
        : m.outcome ? "border-primary/45 bg-card"
        : "border-dashed border-primary/70 bg-card",
    )} />
  );
}

function Station({ m, stand, versteckt }: { m: Meilenstein; stand: boolean; versteckt: boolean }) {
  const satz = m.summary ?? m.title;
  return (
    <li className={cn("relative pb-5 pl-7 last:pb-0", versteckt && "hidden")}>
      <StationPunkt m={m} stand={stand} />
      <p className="font-mono text-meta text-muted-foreground">
        {datumKurz(m.date)}{m.committee && <> · {m.committee}</>}
      </p>
      <p className="mt-0.5 break-words text-quelle font-medium leading-snug text-foreground">
        {m.href ? (
          <Link href={m.href} prefetch={false} className="hover:text-primary hover:underline">{satz}</Link>
        ) : satz}
      </p>
      {m.summary && <p className="mt-0.5 break-words text-meta text-muted-foreground">{m.title}</p>}
      <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-meta text-muted-foreground">
        {m.outcome ? <OutcomeDot outcome={m.outcome as DecisionOutcome} /> : <span>{m.outcome_label}</span>}
        {m.vote_label && <span>{m.vote_label}</span>}
      </p>
    </li>
  );
}

/** So many stations stand open; the earlier ones stay in the document (a
 *  crawler reads them) and open on request. */
const OFFEN = 6;

/** The milestones, newest first, with the year on the rail. */
export function ThemenakteMeilensteine({ akte }: { akte: Themenakte }) {
  const [alle, setAlle] = useState(false);
  const ms = akte.meilensteine;
  if (ms.length === 0) return null;
  const standIndex = ms.findIndex((m) => m.outcome);
  const rest = ms.length - OFFEN;
  return (
    <section aria-labelledby="themenakte-meilensteine">
      <h2 id="themenakte-meilensteine" className="font-display text-base font-semibold text-foreground">
        Die wichtigsten Stationen
        <KiStern className="ml-1" text="Die Kurzfassungen sind automatisch erstellt. Verbindlich sind die Unterlagen im Ratsinfo." />
      </h2>
      <ol className="relative mt-4 before:absolute before:bottom-2 before:left-[7.5px] before:top-2 before:w-px before:bg-primary/25">
        {ms.flatMap((m, i) => {
          const jahr = m.date?.slice(0, 4);
          const neuesJahr = jahr && jahr !== ms[i - 1]?.date?.slice(0, 4);
          const versteckt = !alle && i >= OFFEN;
          return [
            neuesJahr ? (
              <li key={`jahr-${jahr}`} className={cn("relative pb-2 pl-7", i > 0 && "pt-1", versteckt && "hidden")}>
                <span aria-hidden className="absolute left-[3px] top-[11px] h-px w-2.5 bg-primary/45" />
                <span className="font-display text-[15px] font-semibold tabular-nums text-foreground">{jahr}</span>
              </li>
            ) : null,
            <Station key={m.matter_key} m={m} stand={i === standIndex} versteckt={versteckt} />,
          ];
        })}
      </ol>
      {rest > 0 && !alle && (
        <button type="button" onClick={() => setAlle(true)}
          className="mt-4 inline-flex min-h-11 items-center gap-1.5 text-sm font-medium text-primary hover:underline">
          <ChevronDown className="h-4 w-4" aria-hidden />
          {rest} frühere {rest === 1 ? "Station" : "Stationen"} anzeigen
        </button>
      )}
    </section>
  );
}

function EintragZeile({ e }: { e: Eintrag }) {
  const extern = e.art === "press";
  const inhalt = (
    <>
      {/* Narrow: the date is a line above the title; from `sm` its own column. */}
      <span className="shrink-0 font-mono text-meta text-muted-foreground sm:w-[5.25rem] sm:pt-px">{datumKurz(e.date)}</span>
      <span className="min-w-0 flex-1">
        <span className="break-words text-sm leading-snug text-foreground group-hover/zeile:text-primary">
          {e.title}
          {extern && <ExternalLink className="ml-1 inline h-3 w-3 -translate-y-px text-muted-foreground" aria-hidden />}
        </span>
        <span className="mt-0.5 flex flex-wrap items-center gap-x-2 text-meta text-muted-foreground">
          {e.outcome ? <OutcomeDot outcome={e.outcome as DecisionOutcome} /> : <span>{e.outcome_label}</span>}
          {e.committee && <span>{e.committee}</span>}
        </span>
      </span>
    </>
  );
  // Every row carries the 2 px edge, so titles line up; only a press release
  // shows it — dashed, because it is not ours.
  const cls = cn("group/zeile flex min-h-11 flex-col gap-x-3 gap-y-0.5 border-l-2 px-4 py-2.5 transition-colors hover:bg-primary/5 sm:flex-row sm:items-start",
    extern ? "border-dashed border-muted-foreground/40" : "border-transparent");
  if (!e.href) return <div className={cls}>{inhalt}</div>;
  return extern
    ? <a href={e.href} target="_blank" rel="noopener noreferrer" className={cls}>{inhalt}</a>
    : <Link href={e.href} prefetch={false} className={cls}>{inhalt}</Link>;
}

function TeilthemaKarte({ t }: { t: Teilthema }) {
  const anzahl = (art: Eintrag["art"]) => t.eintraege.filter((e) => e.art === art).length;
  const beschluesse = anzahl("decision");
  const vorlagen = anzahl("template");
  const presse = anzahl("press");
  const teile = [
    beschluesse > 0 && `${zahl(beschluesse)} ${beschluesse === 1 ? "Beschluss" : "Beschlüsse"}`,
    vorlagen > 0 && `${zahl(vorlagen)} ${vorlagen === 1 ? "Vorlage" : "Vorlagen"} ohne Protokoll`,
    presse > 0 && `${zahl(presse)} ${presse === 1 ? "Pressemitteilung" : "Pressemitteilungen"}`,
    t.wortbeitraege_anzahl > 0 && `${zahl(t.wortbeitraege_anzahl)} ${t.wortbeitraege_anzahl === 1 ? "Wortbeitrag" : "Wortbeiträge"}`,
  ].filter(Boolean);
  if (t.eintraege.length === 0) return null;
  return (
    <li>
      <details className="group/teil overflow-hidden rounded-xl border border-border bg-card shadow-sm">
        <summary className="flex min-h-11 cursor-pointer list-none items-center gap-3 px-4 py-3 transition-colors hover:bg-muted/60 [&::-webkit-details-marker]:hidden">
          <span className="min-w-0 flex-1">
            <span className="block break-words text-quelle font-medium leading-snug text-foreground">{t.label}</span>
            <span className="mt-0.5 block text-meta text-muted-foreground">{teile.join(" · ")}</span>
          </span>
          <ChevronDown className="h-4 w-4 shrink-0 text-muted-foreground transition-transform group-open/teil:rotate-180" aria-hidden />
        </summary>
        <ul className="divide-y divide-border border-t border-border">
          {t.eintraege.map((e) => <li key={`${e.art}-${e.id}`}><EintragZeile e={e} /></li>)}
        </ul>
      </details>
    </li>
  );
}

/** Everything in the dossier, by subtopic. Closed by default; the rows are
 *  in the document either way. */
export function ThemenakteTeilthemen({ akte }: { akte: Themenakte }) {
  const mit = akte.teilthemen.filter((t) => t.eintraege.length > 0);
  if (mit.length === 0) return null;
  return (
    <section aria-labelledby="themenakte-teilthemen">
      <h2 id="themenakte-teilthemen" className="font-display text-base font-semibold text-foreground">
        Alle Unterlagen
      </h2>
      <ul className="mt-3 space-y-2">
        {mit.map((t) => <TeilthemaKarte key={t.key} t={t} />)}
      </ul>
    </section>
  );
}

/** One quiet row on a decision or on a neighbouring topic: this belongs to a
 *  larger topic, and here is its page. */
export function ThemenakteVerweis({ akte, className }: { akte: ThemenakteLink; className?: string }) {
  return (
    <Link href={themaHref(akte.page_slug)} prefetch={false}
      className={cn("group/verweis flex min-h-11 items-center gap-2.5 rounded-xl border border-primary/20 bg-primary/5 px-3 py-2 transition-colors hover:bg-primary/10 sm:px-4 print:hidden", className)}>
      <FolderOpen className="h-[18px] w-[18px] shrink-0 text-primary" aria-hidden />
      <span className="min-w-0 flex-1 text-sm leading-snug text-foreground [overflow-wrap:anywhere]">
        <span className="text-muted-foreground">Gehört zum Thema </span>
        <span className="font-semibold">{akte.title}</span>
      </span>
      <ArrowRight className="h-4 w-4 shrink-0 text-primary transition-transform group-hover/verweis:translate-x-0.5" aria-hidden />
    </Link>
  );
}

/** The whole page. Signed in, „Frag den Rat“ leads — the question is what
 *  people come for, and the whole dossier answers it. For guests and crawlers
 *  the stations come first; the server renders exactly that order (`gast`), so
 *  nothing moves once the account is known. `children`: what the topic itself
 *  still brings (map, related topics). */
export function ThemenakteSeite({ akte, gast, kopfzeile, children }: {
  akte: Themenakte; gast: boolean; kopfzeile: React.ReactNode; children?: React.ReactNode;
}) {
  const { user, loading } = useAuth();
  const frageZuerst = !gast && (loading || Boolean(user));
  const frage = <ThemenakteFrage akte={akte} />;
  return (
    <div className="mx-auto max-w-3xl weit:max-w-[1480px]">
      {kopfzeile}
      <ThemenakteKopf akte={akte} />
      <div className="mt-7 weit:grid weit:grid-cols-[minmax(0,1fr)_minmax(0,560px)] weit:items-start weit:gap-x-10">
        <div className="min-w-0 space-y-8">
          {frageZuerst && frage}
          <ThemenakteMeilensteine akte={akte} />
          {!frageZuerst && frage}
        </div>
        <div className="mt-8 min-w-0 space-y-8 weit:mt-0">
          <ThemenakteTeilthemen akte={akte} />
          {children}
        </div>
      </div>
    </div>
  );
}
