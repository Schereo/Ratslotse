"use client";

// The curated topic page (flag `themenseiten`): what `/council/thema` shows
// when the entity is the page of a curated dossier (council/themenakten.py).
//
// EVERYTHING IS BUILT IN THE BACKEND (`themenakten.public_dossier_view`):
// milestones, subtopics, order, labels and dates arrive ready — this file only
// lays them out. Grammar: the timeline of DESIGNSPRACHE § 5 (rail, 10 px dots,
// the latest recorded station filled), outcomes in lists as dot + word, press
// releases dashed because they are not ours.

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowRight, ArrowUpRight, BarChart3, BookOpen, BookOpenCheck, CalendarClock, Car, ChevronDown, Clock, Coins,
  ExternalLink, FileText, Flag, FolderOpen, Gavel, Hammer, Home, Landmark, Library, MapPin, MessagesSquare, Route,
  Scale, Trees, Users, type LucideIcon,
} from "lucide-react";
import { OutcomeDot } from "@/components/decision-ui";
import { FragDenRatChat } from "@/components/frag-den-rat-chat";
import { KiStern } from "@/components/ki-stern";
import { HALTUNG_BADGE, parteiDot, ZITAT_CHIP } from "@/components/qa-bausteine";
import { DateTile } from "@/components/tagesordnung";
import { api, apiUrl } from "@/lib/api";
import { fragenHref, themaHref } from "@/lib/routes";
import type { DecisionOutcome } from "@/lib/types";
import { cn } from "@/lib/utils";
import type { ApiAntwort } from "@/lib/vertrag";

export type Themenakte = ApiAntwort<"/council/themenakte/{key}">;
export type ThemenakteLink = { key: string; title: string; page_slug: string };
type Meilenstein = Themenakte["meilensteine"][number];
type Tag = Themenakte["anstehend"][number];
type Punkt = Tag["punkte"][number];
type Phase = Themenakte["phasen"][number];
type Kennzahl = Themenakte["kennzahlen"][number];
type Debatte = NonNullable<Themenakte["debatte"]>;
type Fraktion = Debatte["gruppen"][number];
type Beitrag = Fraktion["beitraege"][number];
type Wortlaute = ApiAntwort<"/council/themenakte/{key}/debatte">;
type Parteien = NonNullable<Themenakte["fraktionen"]>;
type Partei = Parteien["gruppen"][number];
type ParteiZeile = Partei["zeilen"][number];
type StimmenListen = ApiAntwort<"/council/themenakte/{key}/stimmen">;
type Fakt = Themenakte["steckbrief"][number];
type Kapitel = Themenakte["kapitel"][number];
type Zitat = Kapitel["teile"][number]["zeilen"][number]["quellen"][number];
type Streitpunkt = Themenakte["streitpunkte"][number];
type Verschiebung = Themenakte["verschiebungen"][number];
type Teilthema = Themenakte["teilthemen"][number];
type Eintrag = Teilthema["eintraege"][number];
type Grundlage = NonNullable<Themenakte["grundlage"]>;
type GrundlageListen = ApiAntwort<"/council/themenakte/{key}/grundlage">;
type GrundlageDebatte = GrundlageListen["debatten"][number];
type GrundlageAnlage = GrundlageListen["anlagen"][number];

const zahl = (n: number) => n.toLocaleString("de-DE");

/** „26.06.2023“ from the ISO date — without `new Date`, which slips to the
 *  previous day depending on the time zone. */
function datumKurz(iso: string | null): string {
  if (!iso) return "";
  const [j, m, t] = iso.split("-");
  return t && m && j ? `${t}.${m}.${j}` : iso;
}

// Anchor the tooltip to the heading. Centering it on the star would
// push the page sideways when a long title runs to the edge of the phone.
const STERN = "static ml-1 [&_[role=tooltip]]:left-0 [&_[role=tooltip]]:translate-x-0";
const H2 = "relative font-display text-xl font-bold leading-tight tracking-tight text-foreground @3xl/thema:text-2xl";

/** The head every section of the page stands under: sign in a small tile,
 *  title, a hairline to the edge and — where there is an honest one — a
 *  figure in mono on the right. Same pattern as the report from building
 *  blocks (DESIGNSPRACHE § 5), so the page shows its shape at a glance. */
function AbschnittKopf({ id, icon: Icon, angabe, children }: {
  id: string; icon: LucideIcon; angabe?: React.ReactNode; children: React.ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 @3xl/thema:gap-x-3">
      <span aria-hidden className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary @3xl/thema:h-8 @3xl/thema:w-8">
        <Icon className="h-4 w-4" />
      </span>
      <h2 id={id} className={cn(H2, "min-w-0 max-w-[calc(100%-2.5rem)] text-balance")}>{children}</h2>
      <span aria-hidden className="hidden h-px flex-1 bg-border @xl/thema:block" />
      {angabe && <p className="basis-full text-pretty font-mono text-meta text-muted-foreground @xl/thema:basis-auto">{angabe}</p>}
    </div>
  );
}

/** A source in mono with the arrow: ours as a link, an official page of the
 *  city in a new tab. */
function QuelleLink({ label, href }: { label: string; href: string }) {
  const cls = "inline-block min-h-6 max-w-full font-mono text-meta leading-6 text-muted-foreground hover:text-primary hover:underline";
  const pfeil = <ArrowUpRight className="ml-0.5 inline h-3 w-3 -translate-y-px" aria-hidden />;
  return href.startsWith("http")
    ? <a href={href} target="_blank" rel="noopener noreferrer" className={cls}>{label}{pfeil}</a>
    : <Link href={href} prefetch={false} className={cls}>{label}{pfeil}</Link>;
}

const bildSrc = (akte: Themenakte, nr: number, w: 640 | 1280) =>
  apiUrl(`/council/themenakte/${akte.key}/bild/${nr}?w=${w}`);

/** The current state is a statement. Only the jump to an upcoming date is a button. */
function KopfZeichen({ akte }: { akte: Themenakte }) {
  const naechster = (akte.anstehend ?? [])[0];
  if (!akte.status_label && !naechster) return null;
  return (
    <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-3 @3xl/thema:mt-5">
      {naechster && (
        <a href="#steht-an" className="inline-flex min-h-9 items-center gap-2 rounded-full bg-primary px-3.5 text-sm font-semibold text-primary-foreground hover:bg-primary/90">
          Steht an · {naechster.when_label}
          <ArrowRight className="h-4 w-4 rotate-90" aria-hidden />
        </a>
      )}
      {akte.status_label && (
        <p className="flex flex-[1_1_15rem] items-start gap-2.5 text-balance text-sm font-medium leading-relaxed text-foreground">
          <span aria-hidden className="ml-1 mt-[0.45rem] h-2 w-2 shrink-0 rounded-full bg-primary ring-4 ring-primary/15" />
          {akte.status_label}
        </p>
      )}
    </div>
  );
}

/** Title and lead have their own surface. The documents remain legible even
 *  when switching to a drawing or a map on white paper. With no picture,
 *  the lead takes its place beside the headline. */
export function ThemenakteKopf({ akte }: { akte: Themenakte }) {
  const bilder = akte.bilder ?? [];
  const [aktiv, setAktiv] = useState(0);
  const [kaputt, setKaputt] = useState(false);
  // A picture the server sent may have failed before React was there to hear
  // it: `onError` never fires then, so ask the element once after mount.
  const hauptbild = useRef<HTMLImageElement>(null);
  useEffect(() => {
    const img = hauptbild.current;
    if (img && img.complete && img.naturalWidth === 0) setKaputt(true);
  }, []);
  const bild = kaputt ? null : bilder[aktiv] ?? bilder[0];
  // A photo from outside the documents names its own author and licence.
  const nachweis = bild?.nachweis ?? akte.bildnachweis;
  return (
    <header className={cn("hh-seitenbuehne mt-3 grid overflow-hidden rounded-[18px]",
      bild ? "@3xl/thema:grid-cols-[minmax(0,47%)_minmax(0,1fr)]" : "@3xl/thema:grid-cols-2 @3xl/thema:items-center")}>
      <div className={cn("flex min-w-0 flex-col justify-center px-4 pt-5 @xl/thema:px-6 @3xl/thema:p-7 @5xl/thema:p-9",
        bild && "pb-5 @xl/thema:pb-6")}>
        <p className="font-mono text-meta font-medium uppercase tracking-[0.07em] text-primary winzig:tracking-normal">
          Thema{akte.stand_label && <> · Stand {akte.stand_label}</>}
        </p>
        <h1 className="mt-2 text-balance hyphens-auto font-display text-[1.875rem] font-bold leading-[1.06] tracking-tight winzig:text-[1.625rem] @xl/thema:text-[2.25rem] @5xl/thema:text-[2.625rem] @6xl/thema:text-[3rem] @7xl/thema:text-[3.25rem]">
          {akte.title}
        </h1>
        {bild && <KopfText akte={akte} />}
        {bild && bilder.length > 1 && (
          <ul className="order-first mb-5 flex gap-2.5 @3xl/thema:order-last @3xl/thema:mb-0 @3xl/thema:mt-6 @3xl/thema:gap-3">
            {bilder.map((b, i) => (
              <li key={b.nr} className="w-1/4 min-w-0 max-w-24 @3xl/thema:w-1/5">
                <button type="button" onClick={() => setAktiv(i)} aria-pressed={i === aktiv} aria-label={b.alt}
                  className={cn("block aspect-[16/10] min-h-11 w-full overflow-hidden rounded-lg bg-muted ring-offset-2 ring-offset-background transition-shadow focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[5px] focus-visible:outline-primary",
                    i === aktiv ? "cursor-default ring-2 ring-primary" : "hover:ring-2 hover:ring-primary/50")}>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={bildSrc(akte, b.nr, 640)} alt="" loading="lazy" className="h-full w-full object-cover" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
      {bild ? (
        <figure className={cn("relative row-start-1 flex flex-col @3xl/thema:col-start-2 @3xl/thema:min-h-[30cqi]",
          bild.hell ? "bg-white" : "aspect-[16/9] @3xl/thema:aspect-auto")}>
          {/* A portrait map needs its own height on a phone. Keep its legend
              and the credit separate, even when the latter wraps. */}
          <div className="relative grow">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img ref={hauptbild} key={bild.nr} src={bildSrc(akte, bild.nr, 1280)}
              srcSet={`${bildSrc(akte, bild.nr, 640)} 640w, ${bildSrc(akte, bild.nr, 1280)} 1280w`}
              sizes="(min-width: 1280px) 760px, (min-width: 850px) 53vw, 100vw" alt={bild.alt} fetchPriority="high"
              onError={() => setKaputt(true)}
              className={cn("w-full", bild.hell
                ? "max-h-[60svh] object-contain @3xl/thema:absolute @3xl/thema:inset-0 @3xl/thema:h-full @3xl/thema:max-h-none"
                : "absolute inset-0 h-full object-cover")} />
          </div>
          {nachweis && (
            <figcaption className={cn("self-end rounded-tl-lg bg-[hsl(212_55%_11%/0.8)] text-[0.6875rem] leading-snug text-white",
              !bild.hell && "absolute bottom-0 right-0")}>
              {!nachweis.href
                ? <span className="block px-2.5 py-1.5">{nachweis.text}</span>
                : nachweis.href.startsWith("http")
                  ? <a href={nachweis.href} target="_blank" rel="noopener noreferrer"
                      className="block px-2.5 py-1.5 hover:underline focus-visible:-outline-offset-2 focus-visible:outline-white">{nachweis.text}<span className="sr-only"> (öffnet in neuem Tab)</span></a>
                  : <Link href={nachweis.href} prefetch={false}
                      className="block px-2.5 py-1.5 hover:underline focus-visible:-outline-offset-2 focus-visible:outline-white">{nachweis.text}</Link>}
            </figcaption>
          )}
        </figure>
      ) : (
        <div className="min-w-0 px-4 pb-5 @xl/thema:px-6 @3xl/thema:p-7 @3xl/thema:pl-0 @5xl/thema:p-10 @5xl/thema:pl-0">
          <KopfText akte={akte} />
        </div>
      )}
    </header>
  );
}

function KopfText({ akte }: { akte: Themenakte }) {
  return (
    <>
      {akte.leitsatz && <p className="mt-3 text-pretty text-lese text-foreground @5xl/thema:text-[1.1875rem] @5xl/thema:leading-[1.5]">{akte.leitsatz}</p>}
      <KopfZeichen akte={akte} />
    </>
  );
}

function AnstehenderPunkt({ p }: { p: Punkt }) {
  const klein = [p.antragsteller, p.art].filter(Boolean).join(" · ");
  return (
    <li className="grid gap-x-8 gap-y-2 px-4 py-4 @4xl/thema:grid-cols-[minmax(0,1fr)_minmax(0,44%)] @4xl/thema:items-center @4xl/thema:px-6">
      <div className="min-w-0">
        <p className="text-pretty break-words text-quelle font-semibold text-foreground">{p.title}</p>
        {klein && <p className="mt-1 text-meta text-muted-foreground">{klein}</p>}
      </div>
      {/* The way through the day: one line per session on a small rail, the
          times in one column — across all points of the day. */}
      <ol className="min-w-0">
        {p.stationen.map((s, i) => {
          const inhalt = (
            <>
              <span className="shrink-0 font-mono font-medium tabular-nums text-primary">{s.time}</span>
              <span className="min-w-0 flex-1 text-foreground group-hover/station:text-primary">{s.committee}</span>
              <span className="col-start-2 font-mono text-meta text-muted-foreground @xl/thema:col-auto">TOP {s.top}</span>
              {s.href && <ArrowRight className="col-start-3 row-start-1 h-4 w-4 translate-y-0.5 text-primary @xl/thema:col-auto @xl/thema:row-auto" aria-hidden />}
            </>
          );
          const cls = "group/station grid min-h-9 grid-cols-[auto_1fr_auto] items-baseline gap-x-3 py-1.5 text-sm leading-snug @xl/thema:grid-cols-[auto_1fr_auto_1rem]";
          return (
            <li key={s.ksinr} className="relative pl-5">
              {i < p.stationen.length - 1 && <span aria-hidden className="absolute -bottom-3 left-[3px] top-5 w-px bg-primary/35" />}
              <span aria-hidden className="absolute left-0 top-[13px] h-[7px] w-[7px] rounded-full bg-primary" />
              {s.href
                ? <Link href={s.href} prefetch={false} className={cls}>{inhalt}</Link>
                : <span className={cls}>{inhalt}</span>}
            </li>
          );
        })}
      </ol>
    </li>
  );
}

/** What is about to be discussed: one card per day — the date across its
 *  head, below it each point once, with the sessions that take it up beside
 *  it. A motion that passes a committee at 16:00 and the council at 18:00 is
 *  one point with two stops. */
export function ThemenakteAnstehend({ akte }: { akte: Themenakte }) {
  // `?? []` here and below: the server keeps an answer for ten minutes
  // (lib/page-data.ts), so right after a deploy one may still lack the field.
  const tage = (akte.anstehend ?? []).filter((t) => (t.punkte ?? []).length > 0);
  if (tage.length === 0) return null;
  return (
    <section id="steht-an" aria-label="Steht an" className="scroll-mt-20 space-y-3">
      {tage.map((t) => (
        <div key={t.date} className="overflow-hidden rounded-2xl border border-primary/25 bg-card shadow-sm">
          <div className="flex items-center gap-3.5 border-b border-primary/15 bg-primary/5 px-4 py-3 @4xl/thema:px-6">
            <DateTile iso={t.date} />
            <div className="min-w-0 flex-1">
              <p className="font-mono text-meta font-medium uppercase tracking-[0.07em] text-primary">
                Steht an · {t.when_label}
              </p>
              <p className="mt-0.5 font-display text-lg font-bold leading-tight text-foreground @3xl/thema:text-xl">{t.date_label}</p>
            </div>
            <p className="hidden shrink-0 font-mono text-meta text-muted-foreground @2xl/thema:block">
              {t.punkte.length} {t.punkte.length === 1 ? "Punkt" : "Punkte"}
            </p>
          </div>
          <ul className="divide-y divide-border">
            {t.punkte.map((p) => <AnstehenderPunkt key={p.matter_key || p.title} p={p} />)}
          </ul>
        </div>
      ))}
    </section>
  );
}

function PhaseSchritt({ p, naechste, letzte }: { p: Phase; naechste?: Phase; letzte: boolean }) {
  const text = (
    <>
      <span className={cn("block font-mono text-meta", p.aktuell ? "font-medium text-primary" : "text-muted-foreground")}>
        {p.date_label ?? "offen"}
      </span>
      <span className={cn("mt-1 block text-pretty text-[0.9375rem] font-semibold leading-snug",
        p.aktuell ? "text-primary group-hover/phase:underline" : p.erreicht ? "text-foreground group-hover/phase:text-primary" : "text-muted-foreground")}>
        {p.label}
        {p.href && <ArrowUpRight aria-hidden className="ml-0.5 inline h-3.5 w-3.5 -translate-y-px text-primary" />}
      </span>
      {p.detail && <span className="mt-1 block text-pretty text-meta text-muted-foreground">{p.detail}</span>}
    </>
  );
  return (
    <li className="relative min-w-0 pb-5 pl-7 last:pb-0 @4xl/thema:pb-0 @4xl/thema:pl-0 @4xl/thema:pr-3 @4xl/thema:pt-7 @4xl/thema:last:pr-0">
      {/* The stretch to the next step: solid where that one is reached. */}
      {!letzte && (
        <span aria-hidden className={cn(
          "absolute -bottom-2 left-[6px] top-2 border-l-2 @4xl/thema:bottom-auto @4xl/thema:left-2 @4xl/thema:right-0 @4xl/thema:top-[6px] @4xl/thema:border-l-0 @4xl/thema:border-t-2",
          naechste?.erreicht ? "border-primary" : "border-dashed border-primary/50")} />
      )}
      <span aria-hidden className={cn(
        "absolute left-0.5 top-[5px] h-2.5 w-2.5 rounded-full border-2 @4xl/thema:top-0.5",
        p.aktuell ? "scale-125 border-primary bg-primary ring-4 ring-primary/20"
          : p.erreicht ? "border-primary bg-primary"
          : "border-primary/70 bg-card")} />
      {!p.href ? <div>{text}</div>
        : p.href.startsWith("http")
          ? <a href={p.href} target="_blank" rel="noopener noreferrer" className="group/phase block">{text}</a>
          : <Link href={p.href} prefetch={false} className="group/phase block">{text}</Link>}
    </li>
  );
}

/** Where the project stands: the big decisions in order, what is still open
 *  dashed behind them. Votes stand as text, never as a graphic. */
export function ThemenaktePhasen({ akte }: { akte: Themenakte }) {
  const phasen = akte.phasen ?? [];
  if (phasen.length < 2) return null;
  const erreicht = phasen.filter((p) => p.erreicht).length;
  return (
    <section aria-labelledby="themenakte-phasen">
      <AbschnittKopf id="themenakte-phasen" icon={Route} angabe={`${erreicht} von ${phasen.length} Schritten`}>
        Wo das Projekt steht
      </AbschnittKopf>
      <div className="mt-4 rounded-2xl border border-border bg-card px-5 py-5 shadow-sm @4xl/thema:p-6">
        <ol className="@4xl/thema:grid" style={{ gridTemplateColumns: `repeat(${phasen.length}, minmax(0, 1fr))` }}>
          {phasen.map((p, i) => (
            <PhaseSchritt key={p.label} p={p} naechste={phasen[i + 1]} letzte={i === phasen.length - 1} />
          ))}
        </ol>
      </div>
    </section>
  );
}

/** Five steps of the primary colour, loudest first — the legend below names
 *  each part, so the order carries the reading, not the hue. */
const ANTEIL_TON = ["bg-primary", "bg-primary/65", "bg-primary/45", "bg-primary/30", "bg-primary/20"];

/** One stacked bar with its legend: the parts add up to the whole. */
function AnteilBalken({ teile }: { teile: Kennzahl["teile"] }) {
  const ton = (i: number) => ANTEIL_TON[Math.min(i, ANTEIL_TON.length - 1)];
  return (
    <>
      <div aria-hidden className="flex h-3.5 gap-px overflow-hidden rounded-md">
        {teile.map((t, i) => (
          <span key={t.label} style={{ flexGrow: t.value }} className={cn("basis-0", ton(i))} />
        ))}
      </div>
      <ul className="mt-2.5 flex flex-1 flex-col divide-y divide-border/60 text-sm">
        {teile.map((t, i) => {
          const zeile = (
            <>
              <span aria-hidden className={cn("h-2.5 w-2.5 shrink-0 translate-y-[5px] rounded-[3px]", ton(i))} />
              <span className="min-w-0 flex-1 text-foreground group-hover/teil:text-primary">{t.label}</span>
              <span className="shrink-0 font-semibold tabular-nums text-foreground">{t.value_label}</span>
            </>
          );
          return (
            <li key={t.label} className="flex grow flex-col justify-center">
              {t.href
                ? <Link href={t.href} prefetch={false} className="group/teil flex min-h-6 items-start gap-2 py-1.5">{zeile}</Link>
                : <span className="flex items-start gap-2 py-1.5">{zeile}</span>}
            </li>
          );
        })}
      </ul>
    </>
  );
}

function KennzahlKarte({ k, className }: { k: Kennzahl; className?: string }) {
  const max = Math.max(...k.teile.map((t) => t.value), 0);
  // Parts under one group name make up a bar of their own ("Was es kostet" /
  // "Wie es bezahlt wird"); without groups all parts are one bar.
  const gruppen: { name: string | null; teile: Kennzahl["teile"] }[] = [];
  for (const t of k.teile) {
    const name = t.gruppe ?? null;
    const g = gruppen.find((x) => x.name === name);
    if (g) g.teile.push(t); else gruppen.push({ name, teile: [t] });
  }
  // Two years with the same categories can be read across, row for row.
  const jahre = gruppen.length === 2 && gruppen.every((g) => /^\d{4}$/.test(g.name ?? ""));
  return (
    <li className={cn("flex min-w-0 flex-col bg-card p-4 @container/zahl @3xl/thema:p-5 @6xl/thema:p-6", className)}>
      <p className="flex flex-wrap items-baseline gap-x-2 font-display font-bold tracking-tight">
        <span className="text-[2.25rem] leading-none tabular-nums text-primary @3xl/thema:text-[2.5rem]">{k.value}</span>
        <span className="font-sans text-base font-semibold tracking-normal text-foreground">{k.unit}</span>
      </p>
      <p className="mt-2 text-pretty text-[0.9375rem] leading-snug text-foreground">{k.label}</p>
      {k.art === "shares" && (
        <div className={cn("mt-5 grid flex-1 gap-4", jahre && "@xs/zahl:grid-cols-2 @xs/zahl:gap-x-5")}>
          {gruppen.map((g) => (
            <div key={g.name ?? ""} className="flex min-w-0 flex-col">
              {g.name && <p className="mb-2 font-mono text-meta font-medium uppercase tracking-[0.07em] text-muted-foreground">{g.name}</p>}
              <AnteilBalken teile={g.teile} />
            </div>
          ))}
        </div>
      )}
      {k.art === "bars" && k.teile.length > 0 && (
        <ul className="mt-5 flex flex-1 flex-col justify-around gap-4 text-sm">
          {k.teile.map((t) => {
            const zeile = (
              <span className="flex items-baseline justify-between gap-3">
                <span className="min-w-0 text-foreground group-hover/teil:text-primary">{t.label}</span>
                <span className="shrink-0 font-semibold tabular-nums text-foreground">{t.value_label}</span>
              </span>
            );
            return (
              <li key={t.label}>
                {t.href ? <Link href={t.href} prefetch={false} className="group/teil block min-h-6">{zeile}</Link> : zeile}
                <span aria-hidden className="mt-1.5 block h-2.5 overflow-hidden rounded-md bg-muted">
                  <span className="block h-full rounded-md bg-primary"
                    style={{ width: `${max > 0 ? (t.value / max) * 100 : 0}%` }} />
                </span>
              </li>
            );
          })}
        </ul>
      )}
      {k.hinweis && <p className="mt-4 text-pretty text-hinweis text-muted-foreground">{k.hinweis}</p>}
      <p className="mt-4 flex flex-wrap gap-x-4 gap-y-1 border-t border-border pt-2.5">
        {k.quellen.map((q) => <QuelleLink key={q.href} label={q.label} href={q.href} />)}
      </p>
    </li>
  );
}

/** The figures of the project as small graphics — each with the decision or
 *  attachment that states it. Curated in council/themenakten.py. Amounts
 *  have their home here; the texts around name them in words. */
export function ThemenakteZahlen({ akte }: { akte: Themenakte }) {
  const kennzahlen = akte.kennzahlen ?? [];
  if (kennzahlen.length === 0) return null;
  const n = kennzahlen.length;
  return (
    <section aria-labelledby="themenakte-zahlen">
      <AbschnittKopf id="themenakte-zahlen" icon={BarChart3}>In Zahlen</AbschnittKopf>
      <ul className={cn("mt-4 grid gap-px overflow-hidden rounded-2xl border border-border bg-border shadow-sm", n > 1 && "@3xl/thema:grid-cols-2", n === 3 && "@5xl/thema:grid-cols-3")}>
        {kennzahlen.map((k, i) => (
          // Three cards in two columns: the last one takes the full row.
          <KennzahlKarte key={k.label} k={k}
            className={n === 3 && i === 2 ? "@3xl/thema:col-span-2 @5xl/thema:col-span-1" : undefined} />
        ))}
      </ul>
    </section>
  );
}

function SteckbriefZeile({ f }: { f: Fakt }) {
  return (
    <div className="grid gap-x-4 gap-y-1 border-t border-border px-4 py-3 @2xl/thema:odd:border-r @5xl/thema:grid-cols-[7.5rem_minmax(0,1fr)] @5xl/thema:px-5 @5xl/thema:py-3.5 @5xl/thema:odd:border-r-0">
      <dt className="font-mono text-meta font-medium uppercase tracking-[0.06em] text-muted-foreground @5xl/thema:pt-0.5">{f.label}</dt>
      <dd className="min-w-0">
        <span className="block text-pretty break-words text-[0.9375rem] font-medium leading-snug text-foreground">{f.value}</span>
        <span className="mt-0.5 block"><QuelleLink label={f.quelle.label} href={f.quelle.href} /></span>
      </dd>
    </div>
  );
}

/** What the project is: an opening sentence, short blocks with a small
 *  heading each — and next to them the fact sheet, every row with the
 *  decision or official page that states it. */
export function ThemenakteWorum({ akte }: { akte: Themenakte }) {
  const kurz = akte.kurzfassung ?? [];
  const bloecke = akte.abschnitte ?? [];
  const fakten = akte.steckbrief ?? [];
  const absaetze = kurz.length > 0 ? kurz : akte.description ? [akte.description] : [];
  if (absaetze.length === 0 && bloecke.length === 0) return null;
  return (
    <section aria-labelledby="themenakte-worum">
      <AbschnittKopf id="themenakte-worum" icon={BookOpen}>Worum es geht</AbschnittKopf>
      <div className={cn("mt-4 grid gap-x-9 gap-y-6", fakten.length > 0 && "@5xl/thema:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] @5xl/thema:items-start")}>
        <div className="min-w-0">
          {absaetze.map((a) => (
            <p key={a} className="text-pretty text-lg font-medium leading-normal text-foreground @3xl/thema:text-xl @3xl/thema:leading-normal">{a}</p>
          ))}
          {bloecke.length > 0 && (
            <div className={cn("grid gap-x-7 gap-y-5 @2xl/thema:grid-cols-2 @3xl/thema:gap-y-6", absaetze.length > 0 && "mt-5")}>
              {bloecke.map((b) => (
                <div key={b.title} className="min-w-0 border-t border-border pt-3.5">
                  <h3 className="font-display text-lg font-bold leading-tight text-foreground">{b.title}</h3>
                  <p className="mb-1.5 mt-1.5 text-pretty text-[0.9375rem] leading-relaxed text-foreground">{b.text}</p>
                  {b.kapitel && (
                    <a href={`#kapitel-${b.kapitel.key}`}
                      className="inline-flex min-h-6 items-center gap-1 text-sm font-semibold text-primary hover:underline">
                      Mehr<span className="sr-only">: {b.kapitel.title}</span>
                      <ArrowRight className="h-3.5 w-3.5" aria-hidden />
                    </a>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
        {fakten.length > 0 && (
          <aside aria-label="Steckbrief" className="min-w-0 overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
            <p className="bg-primary/5 px-4 py-3.5 font-mono text-meta font-medium uppercase tracking-[0.07em] text-primary @5xl/thema:px-5">Steckbrief</p>
            {/* Below the text (medium widths) the rows stand in two columns —
                one column there would leave half the card empty. */}
            <dl className="grid @2xl/thema:grid-cols-2 @5xl/thema:grid-cols-1">
              {fakten.map((f) => <SteckbriefZeile key={f.label} f={f} />)}
            </dl>
          </aside>
        )}
      </div>
    </section>
  );
}

/** One speech: name and a preview of the automatic summary. Opened, it
 *  shows what the minutes say — the whole passage, fetched once for the
 *  debate — and leads to that page of the minutes. Until the passage is
 *  there (or where the minutes could not be matched), the summary stands in
 *  full. */
function BeitragZeile({ b, offen, wortlaut, onToggle }: {
  b: Beitrag; offen: boolean; wortlaut: string | undefined; onToggle: () => void;
}) {
  const id = `stimme-${b.nr}`;
  return (
    <li className={cn("min-w-0", offen && "bg-primary/[0.04]")}>
      <button type="button" onClick={onToggle} aria-expanded={offen} aria-controls={id}
        className="group/beitrag flex min-h-11 w-full items-start gap-3 px-4 py-3 text-left outline-none transition-colors hover:bg-primary/5 focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary @3xl/thema:px-6">
        <span className="min-w-0 flex-1 text-hinweis text-muted-foreground @4xl/thema:grid @4xl/thema:grid-cols-[24%_1fr] @4xl/thema:gap-x-6">
          <span className={cn("font-semibold group-hover/beitrag:text-primary", offen ? "text-primary" : "text-foreground")}>
            {b.name}
            {b.amt && <span className="text-meta font-normal text-muted-foreground">{", "}{b.amt}</span>}
          </span>
          {!offen && <span className="line-clamp-2 text-pretty">{b.text}</span>}
        </span>
        <ChevronDown className={cn("mt-1 h-4 w-4 shrink-0 text-muted-foreground transition-transform group-hover/beitrag:text-primary", offen && "rotate-180 text-primary")} aria-hidden />
      </button>
      <div id={id} hidden={!offen} className="px-4 pb-5 @3xl/thema:px-6">
        {wortlaut ? (
          <>
            <p className="font-mono text-meta uppercase tracking-[0.07em] text-primary">Im Protokoll</p>
            {/* A long passage spans the group, with two balanced columns
                instead of an empty sidebar beside the entire transcript. */}
            <p className={cn("mt-2 gap-x-10 whitespace-pre-line text-lese text-foreground",
              wortlaut.length >= 400 && "@4xl/thema:columns-2")}>{wortlaut}</p>
          </>
        ) : (
          <p className="text-lese text-foreground">{b.text}</p>
        )}
        {b.href && (
          <p className="mt-2">
            <QuelleLink label={b.seite ? `Protokoll, Seite ${b.seite}` : "Protokoll"} href={b.href} />
          </p>
        )}
      </div>
    </li>
  );
}

/** A party and its position introduce the complete list of speakers. */
function FraktionZeile({ g, offen, wortlaute, onToggle }: {
  g: Fraktion; offen: Set<number>; wortlaute: Map<number, string>; onToggle: (nr: number) => void;
}) {
  // A group of several parties has no colour of its own (DESIGNSPRACHE § 2).
  const dot = /^gruppe\b/i.test(g.party) ? parteiDot("") : parteiDot(g.party);
  const haltung = HALTUNG_BADGE[g.stance];
  const n = g.beitraege.length;
  return (
    <li className="min-w-0">
      <div className="grid items-start gap-x-6 gap-y-2 border-b border-border bg-muted/50 px-4 py-4 @3xl/thema:px-6 @3xl/thema:py-5 @4xl/thema:grid-cols-[24%_1fr] @4xl/thema:pr-[3.25rem]">
        <h3 className="flex flex-wrap items-center gap-x-2 gap-y-1.5 font-sans">
          <span className="flex min-w-0 items-start gap-2 font-display text-lg font-bold leading-tight text-foreground">
            {/* Keep the dot with a wrapping name and visible on the dark card. */}
            <span aria-hidden className="mt-[0.45rem] h-2 w-2 shrink-0 rounded-full ring-1 ring-foreground/20"
              style={{ backgroundColor: dot.bg }} />
            {g.party}
          </span>
          {haltung && (
            <span className={cn("whitespace-nowrap rounded-full px-2 py-px text-meta font-semibold", haltung.cls)}>{haltung.label}</span>
          )}
          <span className="whitespace-nowrap font-mono text-meta font-normal text-muted-foreground @4xl/thema:basis-full">{n === 1 ? "1 Beitrag" : `${n} Beiträge`}</span>
        </h3>
        {g.position && <p className="text-pretty text-[0.9375rem] leading-relaxed text-foreground @3xl/thema:text-quelle">{g.position}</p>}
      </div>
      <ul className="min-w-0 divide-y divide-border/70">
        {g.beitraege.map((b) => (
          <BeitragZeile key={b.nr} b={b} offen={offen.has(b.nr)} wortlaut={wortlaute.get(b.nr)} onToggle={() => onToggle(b.nr)} />
        ))}
      </ul>
    </li>
  );
}

/** The decisive debate, bundled by council group: where each group stood,
 *  and below it every speech. The short texts are the automatic summaries of
 *  the minutes (paraphrases, so no quotation marks); a speech opens to the
 *  passage of the minutes itself. Folded below the parties across all
 *  sessions: one debate alone looks as if the others had said nothing. */
function DebatteBlock({ akte, debatte }: { akte: Themenakte; debatte: Debatte }) {
  const [auf, setAuf] = useState(false);
  const [offen, setOffen] = useState<Set<number>>(new Set());
  const [wortlaute, setWortlaute] = useState<Map<number, string>>(new Map());
  const geholt = useRef(false);
  const umschalten = (nr: number) => {
    setOffen((alt) => {
      const neu = new Set(alt);
      if (!neu.delete(nr)) neu.add(nr);
      return neu;
    });
    if (geholt.current) return;
    geholt.current = true;
    // One request for the whole debate; if it fails, the summaries stay and
    // the next click tries again.
    api.get<Wortlaute>(`/council/themenakte/${encodeURIComponent(akte.key)}/debatte`)
      .then((d) => setWortlaute(new Map(d.beitraege.map((w) => [w.nr, w.wortlaut]))))
      .catch(() => { geholt.current = false; });
  };
  const n = debatte.anzahl;
  return (
    <div className="mt-4 overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
      <button type="button" onClick={() => setAuf((o) => !o)} aria-expanded={auf} aria-controls="themenakte-debatte"
        className="group/deb flex min-h-11 w-full items-center gap-3 px-4 py-3.5 text-left outline-none transition-colors hover:bg-primary/5 focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary aria-expanded:bg-primary/5 @3xl/thema:px-6">
        <span className="min-w-0 flex-1">
          <span className={cn("block text-quelle font-semibold", auf ? "text-primary" : "text-foreground group-hover/deb:text-primary")}>Die Debatte im Einzelnen</span>
          <span className="mt-0.5 block font-mono text-meta text-muted-foreground">{debatte.source_label} · {n === 1 ? "1 Wortbeitrag" : `${n} Wortbeiträge`}</span>
        </span>
        <ChevronDown className={cn("h-4 w-4 shrink-0 text-muted-foreground transition-transform", auf && "rotate-180 text-primary")} aria-hidden />
      </button>
      <div id="themenakte-debatte" hidden={!auf} className="border-t border-border">
        <ul className="divide-y divide-border">
          {debatte.gruppen.map((g) => (
            <FraktionZeile key={g.party} g={g} offen={offen} wortlaute={wortlaute} onToggle={umschalten} />
          ))}
        </ul>
        <p className="flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-border px-4 py-3 @3xl/thema:px-6">
          {debatte.ohne_beitrag.length > 0 && (
            <span className="text-meta text-muted-foreground">Ohne Wortbeitrag: {debatte.ohne_beitrag.join(", ")}</span>
          )}
          <span className="ml-auto flex flex-wrap items-center gap-x-5 gap-y-1">
            <QuelleLink label="Beschluss" href={debatte.href} />
            {debatte.protokoll_href && <QuelleLink label="Protokoll" href={debatte.protokoll_href} />}
          </span>
        </p>
      </div>
    </div>
  );
}

/** One position of a party in one debate: when and where on the left, the
 *  sentence of the reading register on the right, with the agenda item and
 *  the page of the minutes. */
function ParteiZeileEintrag({ z }: { z: ParteiZeile }) {
  return (
    <li className="grid min-w-0 gap-x-6 gap-y-1 px-4 py-3 @3xl/thema:px-6 @4xl/thema:grid-cols-[24%_1fr]">
      <p className="font-mono text-meta text-muted-foreground">
        <span className="tabular-nums text-foreground">{datumKurz(z.date)}</span> · {z.committee}
        {z.als && <span className="block">als {z.als}</span>}
      </p>
      <div className="min-w-0">
        <p className="max-w-[75ch] text-pretty text-hinweis text-foreground">{z.satz}</p>
        <p className="mt-1 flex flex-wrap gap-x-5">
          <QuelleLink label="Tagesordnungspunkt" href={z.href} />
          <QuelleLink label="Protokoll" href={z.protokoll_href} />
        </p>
      </div>
    </li>
  );
}

const PARTEI_ANFANG = 8;

/** One party or group across all sessions: its name with the number of
 *  debates and the years, then its position written by hand with the pages
 *  of the minutes — or, where the page has none, its newest line. Unfolded:
 *  every debate it spoke in, newest first. */
function ParteiReihe({ g, zeilen, offen, onToggle }: {
  g: Partei; zeilen: ParteiZeile[] | undefined; offen: boolean; onToggle: () => void;
}) {
  const [alle, setAlle] = useState(false);
  const dot = parteiDot(g.party);
  const id = `partei-${g.key.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;
  const liste = zeilen ?? g.zeilen;
  const gesamt = g.zeilen.length + g.weitere;
  // A party with a single line and no position by hand shows that line.
  const einzeln = !g.haltung && gesamt === 1;
  const sichtbar = alle ? liste : liste.slice(0, PARTEI_ANFANG);
  const erste = g.zeilen[0];
  return (
    <li className="min-w-0">
      <div className="grid items-start gap-x-6 gap-y-2 px-4 py-4 @3xl/thema:px-6 @3xl/thema:py-5 @4xl/thema:grid-cols-[24%_1fr]">
        <h3 className="flex flex-wrap items-center gap-x-2 gap-y-1 font-sans">
          <span className="flex min-w-0 items-start gap-2 font-display text-lg font-bold leading-tight text-foreground">
            <span aria-hidden className="mt-[0.45rem] h-2 w-2 shrink-0 rounded-full ring-1 ring-foreground/20" style={{ backgroundColor: dot.bg }} />
            {g.party}
          </span>
          <span className="whitespace-nowrap font-mono text-meta font-normal text-muted-foreground @4xl/thema:basis-full">
            {g.anzahl === 1 ? "1 Debatte" : `${g.anzahl} Debatten`} · {g.von === g.bis ? g.von : `${g.von}–${g.bis}`}
          </span>
        </h3>
        <div className="min-w-0">
          {g.haltung ? (
            <>
              <p className="max-w-[75ch] text-pretty text-[0.9375rem] leading-relaxed text-foreground @3xl/thema:text-quelle">{g.haltung.text}</p>
              <p className="mt-1.5 flex flex-wrap gap-x-5">
                {g.haltung.quellen.map((q) => <QuelleLink key={q.href} label={q.label} href={q.href} />)}
              </p>
            </>
          ) : erste && (
            <>
              <p className="max-w-[75ch] text-pretty text-hinweis text-muted-foreground">
                <span className="font-mono text-meta">{einzeln ? "" : "Zuletzt, "}{datumKurz(erste.date)} · {erste.committee}{erste.als ? ` · als ${erste.als}` : ""}:</span>{" "}
                <span className="text-foreground">{erste.satz}</span>
              </p>
              {einzeln && (
                <p className="mt-1 flex flex-wrap gap-x-5">
                  <QuelleLink label="Tagesordnungspunkt" href={erste.href} />
                  <QuelleLink label="Protokoll" href={erste.protokoll_href} />
                </p>
              )}
            </>
          )}
          {!einzeln && (
            <button type="button" onClick={onToggle} aria-expanded={offen} aria-controls={id}
              className="mt-1.5 inline-flex min-h-11 items-center gap-2 rounded-md text-sm font-semibold text-primary outline-none hover:underline focus-visible:ring-2 focus-visible:ring-primary">
              <ChevronDown className={cn("h-4 w-4 transition-transform", offen && "rotate-180")} aria-hidden />
              {g.anzahl === 1 ? "Die Debatte" : `Alle ${g.anzahl} Debatten`}
            </button>
          )}
        </div>
      </div>
      {!einzeln && (
        <div id={id} hidden={!offen} className="border-t border-border/70 bg-muted/40">
          <ul className="divide-y divide-border/70">
            {sichtbar.map((z, i) => <ParteiZeileEintrag key={`${z.date}-${z.href}-${i}`} z={z} />)}
          </ul>
          {!alle && liste.length > PARTEI_ANFANG && (
            <button type="button" onClick={() => setAlle(true)}
              className="flex min-h-11 w-full items-center gap-2 border-t border-border/70 px-4 py-2.5 text-sm font-semibold text-primary outline-none hover:underline focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary @3xl/thema:px-6">
              <ChevronDown className="h-4 w-4" aria-hidden />
              Alle {liste.length} zeigen
            </button>
          )}
        </div>
      )}
    </li>
  );
}

/** Who said what — across every session of council and committees, not one
 *  debate: per party and group the position over the years and, unfolded,
 *  each debate it spoke in. The page carries the newest lines; the first
 *  unfolding fetches the rest for all parties at once. Below, folded, the
 *  decisive debate speech by speech. */
export function ThemenakteStimmen({ akte }: { akte: Themenakte }) {
  const parteien = akte.fraktionen;
  const debatte = akte.debatte && akte.debatte.gruppen.length > 0 ? akte.debatte : null;
  const [offen, setOffen] = useState<Set<string>>(new Set());
  const [zeilen, setZeilen] = useState<Map<string, ParteiZeile[]>>(new Map());
  const geholt = useRef(false);
  if (!parteien && !debatte) return null;
  const umschalten = (key: string) => {
    setOffen((alt) => {
      const neu = new Set(alt);
      if (!neu.delete(key)) neu.add(key);
      return neu;
    });
    if (geholt.current) return;
    geholt.current = true;
    api.get<StimmenListen>(`/council/themenakte/${encodeURIComponent(akte.key)}/stimmen`)
      .then((d) => setZeilen(new Map(d.gruppen.map((g) => [g.key, g.zeilen]))))
      .catch(() => { geholt.current = false; });
  };
  const angabe = parteien
    ? `${parteien.debatten === 1 ? "1 Debatte" : `${zahl(parteien.debatten)} Debatten`} · ${parteien.von === parteien.bis ? parteien.von : `${parteien.von}–${parteien.bis}`}`
    : undefined;
  return (
    <section aria-labelledby="themenakte-stimmen">
      <AbschnittKopf id="themenakte-stimmen" icon={MessagesSquare} angabe={angabe}>
        Stimmen aus dem Rat
        <KiStern className={STERN} text="Die Sätze zu den einzelnen Debatten sind automatische Zusammenfassungen aus dem Protokoll, keine wörtlichen Zitate. Verbindlich ist das Protokoll im Ratsinfo." />
      </AbschnittKopf>
      {parteien && (
        <div className="mt-4 overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
          <ul className="divide-y divide-border">
            {parteien.gruppen.map((g) => (
              <ParteiReihe key={g.key} g={g} zeilen={zeilen.get(g.key)} offen={offen.has(g.key)} onToggle={() => umschalten(g.key)} />
            ))}
          </ul>
        </div>
      )}
      {debatte && <DebatteBlock akte={akte} debatte={debatte} />}
    </section>
  );
}

/** The numbered chips behind a statement — the look of „Frag den Rat“.
 *  Each leads straight to its source: our page of the decision, the page of
 *  the report in the Ratsinfo, or the city's press release. */
function Zitate({ zitate, quellen }: { zitate: Zitat[]; quellen: Kapitel["quellen"] }) {
  if (zitate.length === 0) return null;
  return (
    <span className="whitespace-nowrap">
      {zitate.map((z) => {
        const q = quellen.find((x) => x.nr === z.nr);
        const name = `Quelle ${z.nr}${q ? `: ${q.title ?? q.label}` : ""}${z.seite ? `, Seite ${z.seite}` : ""}`;
        return z.href.startsWith("http")
          ? <a key={`${z.nr}-${z.seite ?? 0}`} href={z.href} target="_blank" rel="noopener noreferrer" title={name} aria-label={name} className={ZITAT_CHIP}>{z.nr}</a>
          : <Link key={`${z.nr}-${z.seite ?? 0}`} href={z.href} prefetch={false} title={name} aria-label={name} className={ZITAT_CHIP}>{z.nr}</Link>;
      })}
    </span>
  );
}

/** What a chapter tile shows next to its title where the chapter has no
 *  picture (`Chapter.icon` in council/themenakten_modell.py). */
const KAPITEL_ZEICHEN: Record<string, LucideIcon> = {
  amt: Landmark, bau: Hammer, geld: Coins, menschen: Users, natur: Trees,
  plan: FileText, recht: Gavel, verkehr: Car, wohnen: Home, zeit: Clock,
};

/** The picture of a chapter, first in its text: a photo or a page of an
 *  attachment, below it what it shows and whose it is. */
function KapitelBild({ akte, bild }: { akte: Themenakte; bild: NonNullable<Kapitel["bild"]> }) {
  const [kaputt, setKaputt] = useState(false);
  if (kaputt) return null;
  const n = bild.nachweis;
  return (
    <figure className="mb-6 break-inside-avoid">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={bildSrc(akte, bild.nr, 1280)}
        srcSet={`${bildSrc(akte, bild.nr, 640)} 640w, ${bildSrc(akte, bild.nr, 1280)} 1280w`}
        sizes="(min-width: 1280px) 520px, (min-width: 850px) 40vw, 100vw" alt={bild.alt} loading="lazy"
        onError={() => setKaputt(true)}
        // One column between phone and desktop: a flatter cut, or the picture fills the screen.
        className={cn("aspect-[3/2] w-full rounded-xl border border-border @md/thema:aspect-[2/1] @4xl/thema:aspect-[3/2]",
          bild.hell ? "bg-white object-contain" : "bg-muted object-cover")} />
      <figcaption className="mt-1.5 text-pretty text-hinweis text-muted-foreground">
        <span aria-hidden>{bild.alt}. </span>
        {n && (n.href
          ? <a href={n.href} target="_blank" rel="noopener noreferrer" className="underline decoration-border underline-offset-2 hover:text-primary hover:decoration-primary">{n.text}<span className="sr-only"> (öffnet in neuem Tab)</span></a>
          : n.text)}
      </figcaption>
    </figure>
  );
}

/** The text of a chapter — its parts with the source chips at each
 *  statement — and the folded list of its sources. */
function KapitelText({ akte, k }: { akte: Themenakte; k: Kapitel }) {
  // The list of sources starts folded: the chips at the statements already
  // lead to each source; the list is for whoever wants to see them together.
  const [quellenOffen, setQuellenOffen] = useState(false);
  return (
    <>
        {/* Columns, not a grid: parts differ in length, and a grid would
            leave a hole next to every short one. */}
        <div className={cn("gap-x-10", (k.teile.length > 1 || k.bild) && "@4xl/thema:columns-2")}>
          {k.bild && <KapitelBild akte={akte} bild={k.bild} />}
          {k.teile.map((t, i) => {
            // A table from one source names it once, below — not on every row.
            const zeilenZitate = t.zeilen.flatMap((z) => z.quellen ?? [])
              .filter((z, j, alle) => alle.findIndex((x) => x.nr === z.nr && x.seite === z.seite) === j);
            const stuecke = t.stuecke ?? (t.text ? [{ text: t.text, quellen: [] }] : []);
            return (
              <div key={t.title ?? i} className={cn("mb-6 min-w-0 last:mb-0", t.zeilen.length > 0 && "break-inside-avoid")}>
                {t.title && <h4 className="break-after-avoid font-display text-lg font-bold leading-tight text-foreground">{t.title}</h4>}
                {stuecke.length > 0 && (
                  <p className={cn("text-pretty text-lese text-foreground [orphans:3] [widows:3]", t.title && "mt-1.5")}>
                    {stuecke.map((st, j) => {
                      // The chips stay with the last word: a number alone at
                      // the start of a line would belong to nothing.
                      const schnitt = st.quellen.length > 0 ? st.text.lastIndexOf(" ") + 1 : st.text.length;
                      return (
                        <span key={j}>
                          {j > 0 && " "}{st.text.slice(0, schnitt)}
                          {schnitt < st.text.length && (
                            <span className="whitespace-nowrap">{st.text.slice(schnitt)}<Zitate zitate={st.quellen} quellen={k.quellen} /></span>
                          )}
                        </span>
                      );
                    })}
                  </p>
                )}
                {t.zeilen.length > 0 && (
                  <>
                    <dl className="mt-3 divide-y divide-border rounded-xl border border-border bg-background/60">
                      {t.zeilen.map((z) => (
                        <div key={z.label} className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-0.5 px-3.5 py-2">
                          <dt className="min-w-0 text-sm text-foreground">{z.label}</dt>
                          <dd className="text-sm font-semibold tabular-nums text-foreground">{z.value}</dd>
                        </div>
                      ))}
                    </dl>
                    {zeilenZitate.length > 0 && (
                      <p className="mt-1.5 font-mono text-meta text-muted-foreground">
                        Quelle <Zitate zitate={zeilenZitate} quellen={k.quellen} />
                      </p>
                    )}
                  </>
                )}
              </div>
            );
          })}
        </div>
        {k.quellen.length > 0 && (
          <div className="mt-6 border-t border-border pt-2">
            <button type="button" onClick={() => setQuellenOffen((o) => !o)} aria-expanded={quellenOffen}
              aria-controls={`kapitel-${k.key}-quellen`}
              className="-ml-1.5 inline-flex min-h-11 items-center gap-2 rounded-md px-1.5 font-mono text-meta font-medium uppercase tracking-[0.07em] text-primary outline-none hover:underline focus-visible:ring-2 focus-visible:ring-primary">
              {k.quellen.length} Quellen
              <ChevronDown className={cn("h-3.5 w-3.5 transition-transform", quellenOffen && "rotate-180")} aria-hidden />
            </button>
            <ol id={`kapitel-${k.key}-quellen`} className={cn("mb-3 mt-1 gap-x-8 gap-y-3 @3xl/thema:grid-cols-2", quellenOffen ? "grid" : "hidden")}>
              {k.quellen.map((q, i) => {
                const inhalt = (
                  <>
                    <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded bg-primary/10 font-mono text-meta tabular-nums text-primary">{q.nr ?? i + 1}</span>
                    <span className="min-w-0 flex-1">
                      {q.title && <span className="block text-pretty text-quelle font-medium text-foreground group-hover/quelle:text-primary">{q.title}</span>}
                      <span className="block font-mono text-meta text-muted-foreground">
                        {q.label}<ArrowUpRight className="ml-0.5 inline h-3 w-3 -translate-y-px" aria-hidden />
                      </span>
                    </span>
                  </>
                );
                const cls = "group/quelle flex min-h-6 items-start gap-2 rounded-md py-0.5";
                return (
                  <li key={q.href} className="min-w-0">
                    {q.href.startsWith("http")
                      ? <a href={q.href} target="_blank" rel="noopener noreferrer" className={cls}>{inhalt}</a>
                      : <Link href={q.href} prefetch={false} className={cls}>{inhalt}</Link>}
                  </li>
                );
              })}
            </ol>
          </div>
        )}
    </>
  );
}

function KapitelZeile({ akte, k, nr, offen, umschalten }: { akte: Themenakte; k: Kapitel; nr: number; offen: boolean; umschalten: () => void }) {
  return (
    <li id={`kapitel-${k.key}`} className="scroll-mt-20">
      <h3>
        <button type="button" onClick={umschalten} aria-expanded={offen} aria-controls={`kapitel-${k.key}-text`}
          className="group/kapitel flex min-h-11 w-full items-start gap-2.5 px-4 py-4 text-left outline-none transition-colors hover:bg-primary/5 focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary aria-expanded:bg-primary/5 @3xl/thema:gap-4 @3xl/thema:px-6 @3xl/thema:py-5">
          <span aria-hidden className={cn("mt-0.5 font-mono text-sm font-medium tabular-nums", offen ? "text-primary" : "text-muted-foreground")}>
            {String(nr).padStart(2, "0")}
          </span>
          <span className="min-w-0 flex-1">
            <span className={cn("block text-pretty font-display text-lg font-bold leading-tight @3xl/thema:text-xl", offen ? "text-primary" : "text-foreground group-hover/kapitel:text-primary")}>
              {k.title}
            </span>
            <span className="mt-1 block text-pretty font-sans text-hinweis font-normal text-muted-foreground @3xl/thema:text-[0.9375rem]">{k.frage}</span>
          </span>
          <ChevronDown className={cn("mt-1 h-4 w-4 shrink-0 text-muted-foreground transition-transform", offen && "rotate-180 text-primary")} aria-hidden />
        </button>
      </h3>
      {/* Closed chapters stay in the document: a crawler reads them, and
          the browser's page search opens nothing it cannot see. */}
      <div id={`kapitel-${k.key}-text`} hidden={!offen} className="border-t border-border px-4 pb-3 pt-5 @3xl/thema:px-6 @3xl/thema:pt-6">
        <KapitelText akte={akte} k={k} />
      </div>
    </li>
  );
}

/** Chapters as compartments under group names: title and question on a
 *  tile, the open chapter unfolds below its group across the width. Many
 *  chapters fit where a list of four stood, and a new finding gets a
 *  compartment of its own instead of filling up an old one. One is open at
 *  a time; all texts are in the document either way. */
/** The sign of a chapter tile: its picture cut square, or a line icon on
 *  the tint of the page. Decoration — the opened chapter names the picture. */
function KapitelMarke({ akte, k }: { akte: Themenakte; k: Kapitel }) {
  const [kaputt, setKaputt] = useState(false);
  const Zeichen = (k.zeichen && KAPITEL_ZEICHEN[k.zeichen]) || BookOpen;
  const form = "h-11 w-11 shrink-0 rounded-lg @md/thema:h-14 @md/thema:w-14";
  if (k.bild && !kaputt) {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img src={bildSrc(akte, k.bild.nr, 640)} alt="" loading="lazy" onError={() => setKaputt(true)}
        className={cn(form, "border border-border bg-muted object-cover")} />
    );
  }
  return (
    <span className={cn(form, "grid place-items-center bg-primary/10 text-primary")} aria-hidden>
      <Zeichen className="h-5 w-5 @md/thema:h-6 @md/thema:w-6" />
    </span>
  );
}

function KapitelFaecher({ akte, kapitel }: { akte: Themenakte; kapitel: Kapitel[] }) {
  const [offen, setOffen] = useState<string | null>(null);
  const gruppen: { name: string; kapitel: Kapitel[] }[] = [];
  for (const k of kapitel) {
    const name = k.gruppe ?? "";
    const g = gruppen.find((x) => x.name === name);
    if (g) g.kapitel.push(k); else gruppen.push({ name, kapitel: [k] });
  }
  const zeige = (key: string) => requestAnimationFrame(() =>
    document.getElementById(`kapitel-${key}-text`)?.scrollIntoView({ block: "nearest", behavior: "smooth" }));
  // A link to „#kapitel-bund“ opens that chapter — on arrival and when a
  // block of „Worum es geht“ or a dispute points down to it.
  useEffect(() => {
    const oeffnen = () => {
      const key = window.location.hash.replace(/^#kapitel-/, "");
      if (key && kapitel.some((k) => k.key === key)) { setOffen(key); zeige(key); }
    };
    oeffnen();
    window.addEventListener("hashchange", oeffnen);
    return () => window.removeEventListener("hashchange", oeffnen);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const waehle = (key: string) => {
    const neu = offen === key ? null : key;
    setOffen(neu);
    // On a phone the tiles of a group fill the screen: bring the text into view.
    if (neu) zeige(neu);
  };
  const n = kapitel.length;
  return (
    <section aria-labelledby="themenakte-kapitel">
      <AbschnittKopf id="themenakte-kapitel" icon={Library}
        angabe={[`${n} Kapitel`, akte.kapitel_stand_label && `Stand ${akte.kapitel_stand_label}`].filter(Boolean).join(" · ")}>
        Tiefer einlesen
      </AbschnittKopf>
      <div className="mt-4 space-y-5 @3xl/thema:space-y-6">
        {gruppen.map((g) => (
          <div key={g.name}>
            {g.name && <h3 className="font-mono text-meta font-medium uppercase tracking-[0.07em] text-muted-foreground">{g.name}</h3>}
            {/* As many columns as the group has chapters: no hole in the row.
                Tile and text are both cells of the grid (`contents`), the
                text across all columns; the dense flow lets the tiles after
                it close the row above, so the text stands right below the
                row of its tile — on a phone directly below the tile. */}
            <ul className={cn("mt-2 grid grid-flow-row-dense gap-2.5 @3xl/thema:gap-3",
              g.kapitel.length === 2 ? "@md/thema:grid-cols-2"
                : g.kapitel.length === 4 ? "@md/thema:grid-cols-2 @5xl/thema:grid-cols-4"
                : g.kapitel.length > 1 && "@md/thema:grid-cols-2 @4xl/thema:grid-cols-3")}>
              {g.kapitel.map((k, i) => {
                const auf = offen === k.key;
                return (
                  <li key={k.key} className="contents">
                    {/* Three tiles in two columns: the last one takes the row. */}
                    <button type="button" id={`kapitel-${k.key}`} onClick={() => waehle(k.key)} aria-expanded={auf} aria-controls={`kapitel-${k.key}-text`}
                      className={cn("group/fach flex min-h-11 w-full min-w-0 scroll-mt-20 items-start gap-3 rounded-xl border bg-card px-3 py-3 text-left shadow-sm outline-none transition-colors focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-background @3xl/thema:p-4",
                        g.kapitel.length === 3 && i === 2 && "@md/thema:col-span-2 @4xl/thema:col-span-1",
                        auf ? "border-primary bg-primary/5" : "border-border hover:border-primary/50")}>
                      <KapitelMarke akte={akte} k={k} />
                      <span className="min-w-0 flex-1">
                        <span className={cn("block text-pretty font-display text-base font-bold leading-tight group-hover/fach:text-primary @3xl/thema:text-[1.0625rem]", auf ? "text-primary" : "text-foreground")}>{k.title}</span>
                        {/* On a phone the question waits in the opened text: eight tiles stay one screen. */}
                        <span className="mt-1 hidden text-pretty text-hinweis text-muted-foreground @md/thema:block">{k.frage}</span>
                      </span>
                      <ChevronDown className={cn("mt-0.5 h-4 w-4 shrink-0 text-primary transition-transform", auf && "rotate-180")} aria-hidden />
                    </button>
                    <div id={`kapitel-${k.key}-text`} hidden={!auf}
                      className="col-span-full min-w-0 scroll-mb-6 scroll-mt-20 rounded-xl border border-primary/30 bg-card px-4 pb-3 pt-4 shadow-sm @3xl/thema:px-6 @3xl/thema:pt-5">
                      <p className="mb-4 border-b border-border pb-3">
                        <span className="hidden font-display text-lg font-bold leading-tight text-primary @md/thema:block @3xl/thema:text-xl">{k.title}</span>
                        <span className="block text-pretty text-hinweis text-muted-foreground @md/thema:hidden">{k.frage}</span>
                      </p>
                      <KapitelText akte={akte} k={k} />
                    </div>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </div>
    </section>
  );
}

/** The depth below the overview: chapters, each with the question a reader
 *  brings. Written by hand from the documents named below each chapter
 *  (council/themenakten.py) — nothing generated. A page whose chapters carry
 *  groups shows them as compartments; the others as one list in which title
 *  and question are always visible, the text unfolds in place and the first
 *  chapter stands open. */
export function ThemenakteKapitel({ akte }: { akte: Themenakte }) {
  const kapitel = akte.kapitel ?? [];
  if (kapitel.some((k) => k.gruppe)) return <KapitelFaecher akte={akte} kapitel={kapitel} />;
  return <KapitelListe akte={akte} kapitel={kapitel} />;
}

function KapitelListe({ akte, kapitel }: { akte: Themenakte; kapitel: Kapitel[] }) {
  const [offen, setOffen] = useState<ReadonlySet<string>>(() => new Set(kapitel.slice(0, 1).map((k) => k.key)));
  // A link to „#kapitel-kosten“ opens that chapter — on arrival and when a
  // block of „Worum es geht“ points down to it.
  useEffect(() => {
    const oeffnen = () => {
      const key = window.location.hash.replace(/^#kapitel-/, "");
      if (key && kapitel.some((k) => k.key === key)) setOffen((alt) => new Set(alt).add(key));
    };
    oeffnen();
    window.addEventListener("hashchange", oeffnen);
    return () => window.removeEventListener("hashchange", oeffnen);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  if (kapitel.length === 0) return null;
  const umschalten = (key: string) => setOffen((alt) => {
    const neu = new Set(alt);
    if (!neu.delete(key)) neu.add(key);
    return neu;
  });
  return (
    <section aria-labelledby="themenakte-kapitel">
      <AbschnittKopf id="themenakte-kapitel" icon={Library}
        angabe={akte.kapitel_stand_label ? `Stand ${akte.kapitel_stand_label}` : undefined}>
        Tiefer einlesen
      </AbschnittKopf>
      <ol className="mt-4 divide-y divide-border overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
        {kapitel.map((k, i) => (
          <KapitelZeile akte={akte} key={k.key} k={k} nr={i + 1} offen={offen.has(k.key)} umschalten={() => umschalten(k.key)} />
        ))}
      </ol>
    </section>
  );
}

/** One disputed question: the answers side by side, under each the groups
 *  that gave it — party dot, name, the stance in one curated sentence and the
 *  page of the minutes. No colours for or against: the sides are answers,
 *  not a vote. */
function StreitKarte({ s, einzeln }: { s: Streitpunkt; einzeln: boolean }) {
  return (
    <li className="overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
      <h3 className="text-pretty px-4 pt-4 font-display text-lg font-bold leading-tight text-foreground @3xl/thema:px-6 @3xl/thema:pt-5 @3xl/thema:text-xl">{s.frage}</h3>
      <div className={cn("mt-4 grid gap-px border-y border-border bg-border",
        s.seiten.length === 2 ? "@3xl/thema:grid-cols-2" : s.seiten.length > 2 && "@3xl/thema:grid-cols-3")}>
        {s.seiten.map((seite) => (
          <div key={seite.label} className="min-w-0 bg-card px-4 py-4 @3xl/thema:px-6">
            <p className="flex items-baseline justify-between gap-3 font-mono text-meta font-medium uppercase tracking-[0.07em] text-primary">
              <span className="min-w-0">{seite.label}</span>
              <span className="shrink-0 tabular-nums text-muted-foreground">{seite.stimmen.length}</span>
            </p>
            <ul className="mt-3 space-y-3">
              {seite.stimmen.map((v) => {
                // A group of several parties has no colour of its own (DESIGNSPRACHE § 2).
                const dot = /^gruppe\b/i.test(v.party) ? parteiDot("") : parteiDot(v.party);
                return (
                  <li key={v.party} className="flex min-w-0 items-start gap-2">
                    <span aria-hidden className="mt-[0.45rem] h-2 w-2 shrink-0 rounded-full ring-1 ring-foreground/20" style={{ backgroundColor: dot.bg }} />
                    <span className="min-w-0 flex-1">
                      <span className="block text-[0.9375rem] font-semibold leading-snug text-foreground">{v.party}</span>
                      <span className="block text-pretty text-hinweis text-muted-foreground">{v.text}</span>
                      <QuelleLink label={v.quelle.label} href={v.quelle.href} />
                    </span>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </div>
      <div className="flex flex-wrap items-baseline gap-x-5 gap-y-1 px-4 py-3 @3xl/thema:px-6">
        {s.stand && <p className="min-w-0 basis-full text-pretty text-hinweis text-foreground @4xl/thema:basis-0 @4xl/thema:grow">{s.stand}</p>}
        {s.kapitel && (
          <a href={`#kapitel-${s.kapitel.key}`} aria-label={`Mehr im Kapitel ${s.kapitel.title}`}
            className="inline-flex min-h-6 items-center gap-1 text-meta font-medium text-primary hover:underline">
            Mehr <ArrowRight className="h-3.5 w-3.5" aria-hidden />
          </a>
        )}
        {/* A single card has its session in the head of the section. */}
        <span className="ml-auto"><QuelleLink label={einzeln ? "Sitzung" : s.source_label} href={s.href} /></span>
      </div>
    </li>
  );
}

/** What the council was divided on: one card per question. Only where the
 *  minutes make each stance unambiguous (council/themenakten.py). */
export function ThemenakteStreitpunkte({ akte }: { akte: Themenakte }) {
  const punkte = akte.streitpunkte ?? [];
  if (punkte.length === 0) return null;
  return (
    <section aria-labelledby="themenakte-streit">
      <AbschnittKopf id="themenakte-streit" icon={Scale}
        angabe={punkte.length === 1 ? punkte[0].source_label : `${punkte.length} Fragen`}>
        {punkte.length === 1 ? "Streitpunkt" : "Streitpunkte"}
      </AbschnittKopf>
      <ul className="mt-4 space-y-4">
        {punkte.map((s) => <StreitKarte key={s.frage} s={s} einzeln={punkte.length === 1} />)}
      </ul>
    </section>
  );
}

/** One series that moved. Dates: each announcement is a stroke from the day
 *  it was made to the date it named, all on one time axis whose years stand
 *  under every bar. Lengths: bars from zero. Each row reads as a statement:
 *  what was named, then what happened when („angekündigt im Februar 2013“) —
 *  that part leads to the source. The latest is in full colour. */
function VerschiebungKarte({ v, className }: { v: Verschiebung; className?: string }) {
  const termine = v.art === "dates";
  return (
    <li className={cn("flex min-w-0 flex-col bg-card p-4 @3xl/thema:p-5", className)}>
      <h3 className="font-mono text-meta font-medium uppercase tracking-[0.07em] text-primary">{v.title}</h3>
      <ol className="mt-3 space-y-3">
        {v.schritte.map((st) => (
          <li key={st.gesagt}>
            <p className="flex flex-wrap items-baseline gap-x-2.5">
              <span className={cn("text-[0.9375rem] font-semibold tabular-nums", st.aktuell ? "text-primary" : "text-foreground")}>{st.wert}</span>
              <QuelleLink label={st.gesagt} href={st.href} />
            </p>
            <span aria-hidden className="relative mt-1 block h-2.5 overflow-hidden rounded-md bg-muted">
              {v.achse.map((a) => <span key={a.label} className="absolute inset-y-0 w-px bg-border" style={{ left: `${a.pos}%` }} />)}
              <span className={cn("absolute inset-y-0 min-w-1.5 rounded-md", st.aktuell ? "bg-primary" : "bg-primary/40")}
                style={{ left: `${st.von}%`, width: `${Math.max(st.bis - st.von, 0)}%` }} />
            </span>
            {/* The years under every bar: read alone, each row says where it lies. */}
            {termine && v.achse.length > 0 && (
              <span aria-hidden className="relative mt-1 block h-4 font-mono text-[0.6875rem] tabular-nums text-muted-foreground">
                {v.achse.map((a) => <span key={a.label} className="absolute -translate-x-1/2 whitespace-nowrap" style={{ left: `${a.pos}%` }}>{a.label}</span>)}
              </span>
            )}
          </li>
        ))}
      </ol>
      <p className="mt-auto pt-3 text-pretty text-hinweis text-muted-foreground">
        {termine ? "Balken: von der Ankündigung bis zum genannten Termin." : "Balken: genannte Dauer."}
        {v.hinweis && <>{" "}{v.hinweis}</>}
      </p>
    </li>
  );
}

/** Dates and figures that were announced several times and moved — each
 *  announcement with the minutes or press release that records it. */
export function ThemenakteVerschoben({ akte }: { akte: Themenakte }) {
  const reihen = akte.verschiebungen ?? [];
  if (reihen.length === 0) return null;
  const n = reihen.length;
  return (
    <section aria-labelledby="themenakte-verschoben">
      <AbschnittKopf id="themenakte-verschoben" icon={CalendarClock}>Was sich verschoben hat</AbschnittKopf>
      <ul className={cn("mt-4 grid gap-px overflow-hidden rounded-2xl border border-border bg-border shadow-sm", n > 1 && "@3xl/thema:grid-cols-2", n === 3 && "@5xl/thema:grid-cols-3")}>
        {reihen.map((v, i) => (
          <VerschiebungKarte key={v.title} v={v}
            className={n === 3 && i === 2 ? "@3xl/thema:col-span-2 @5xl/thema:col-span-1" : undefined} />
        ))}
      </ul>
    </section>
  );
}

/** „Frag den Rat“ on the topic page. The page travels along as
 *  `screen.refs.slug`; the server pins the whole dossier to the question
 *  (web/backend … `ask`), so „Was kostet der Bau?“ needs no project name. */
export function ThemenakteFrage({ akte }: { akte: Themenakte }) {
  return (
    <section aria-labelledby="frag-zum-thema"
      className="rounded-2xl border border-primary/25 bg-card shadow-sm @4xl/thema:grid @4xl/thema:grid-cols-[minmax(0,15rem)_minmax(0,1fr)]">
      <div className="rounded-t-2xl border-b border-border bg-primary/5 px-4 py-4 @4xl/thema:rounded-l-2xl @4xl/thema:rounded-tr-none @4xl/thema:border-b-0 @4xl/thema:border-r @4xl/thema:px-6 @4xl/thema:py-5">
        <h2 id="frag-zum-thema" className={H2}>
          Frag den Rat
          <KiStern className={STERN} text="Automatische Antwort aus dem Ratsarchiv. Kann unvollständig sein — Quellen prüfen." />
        </h2>
        <p className="text-sm text-muted-foreground">zu diesem Thema</p>
        {/* The block answers from this dossier only; everything else has its own page. */}
        <Link href={fragenHref()} prefetch={false}
          className="mt-1 inline-flex min-h-11 items-center gap-1 text-sm font-medium text-primary hover:underline @4xl/thema:mt-3">
          Anderes Thema fragen <ArrowRight className="h-4 w-4" aria-hidden />
        </Link>
      </div>
      <div className="min-w-0">
        {/* Wide, the example questions stand side by side above the field. */}
        <FragDenRatChat seite={{ route: "/council/thema", refs: { slug: akte.page_slug } }}
          vorschlaege={akte.beispielfragen} platzhalter="Deine Frage zum Thema …" rollen
          vorschlaegeKlasse="grid gap-2 @3xl/thema:grid-cols-3 [&>li>*]:h-full"
          fallbackHref={(q) => `${fragenHref({ q })}&chip=1`} />
      </div>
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
    <li className={cn("relative pb-6 pl-7 last:pb-0", versteckt && "hidden")}>
      <StationPunkt m={m} stand={stand} />
      <p className={cn("font-mono text-meta", stand ? "font-medium text-primary" : "text-muted-foreground")}>
        {datumKurz(m.date)}{m.committee && <> · {m.committee}</>}
      </p>
      <p className="mt-1 text-pretty break-words text-quelle font-semibold text-foreground">
        {m.href ? (
          <Link href={m.href} prefetch={false} className="hover:text-primary hover:underline">
            {satz}<ArrowUpRight aria-hidden className="ml-1 inline h-3.5 w-3.5 -translate-y-px text-primary" />
          </Link>
        ) : satz}
      </p>
      {m.summary && <p className="mt-1 text-pretty break-words text-hinweis text-muted-foreground">{m.title}</p>}
      <p className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-meta text-muted-foreground">
        {m.outcome ? <OutcomeDot outcome={m.outcome as DecisionOutcome} /> : <span>{m.outcome_label}</span>}
        {m.vote_label && <span>{m.vote_label}</span>}
      </p>
    </li>
  );
}

/** So many stations stand open; the earlier ones stay in the document (a
 *  crawler reads them) and open on request. */
const OFFEN = 4;

/** The milestones, newest first, with the year on the rail. */
export function ThemenakteMeilensteine({ akte }: { akte: Themenakte }) {
  const [alle, setAlle] = useState(false);
  const ms = akte.meilensteine;
  if (ms.length === 0) return null;
  const standIndex = ms.findIndex((m) => m.outcome);
  const rest = ms.length - OFFEN;
  return (
    <section aria-labelledby="themenakte-meilensteine">
      <AbschnittKopf id="themenakte-meilensteine" icon={Flag} angabe={`${ms.length} ${ms.length === 1 ? "Station" : "Stationen"}`}>
        Die wichtigsten Stationen
        <KiStern className={STERN} text="Die Kurzfassungen sind automatisch erstellt. Verbindlich sind die Unterlagen im Ratsinfo." />
      </AbschnittKopf>
      <ol className="relative mt-4 before:absolute before:bottom-2 before:left-[7.5px] before:top-3 before:w-px before:bg-primary/30">
        {ms.flatMap((m, i) => {
          const jahr = m.date?.slice(0, 4);
          const neuesJahr = jahr && jahr !== ms[i - 1]?.date?.slice(0, 4);
          const versteckt = !alle && i >= OFFEN;
          return [
            neuesJahr ? (
              <li key={`jahr-${jahr}`} className={cn("relative flex items-center gap-3 pb-3 pl-7", versteckt && "hidden")}>
                <span aria-hidden className="absolute left-[3px] top-[11px] h-px w-2.5 bg-primary/45" />
                <span className="font-display text-lg font-bold leading-6 tabular-nums text-primary">{jahr}</span>
                <span aria-hidden className="h-px flex-1 bg-border" />
              </li>
            ) : null,
            <Station key={m.matter_key} m={m} stand={i === standIndex} versteckt={versteckt} />,
          ];
        })}
      </ol>
      {rest > 0 && !alle && (
        <button type="button" onClick={() => setAlle(true)}
          className="mt-4 inline-flex min-h-11 items-center gap-2 rounded-md text-sm font-semibold text-primary outline-none hover:underline focus-visible:ring-2 focus-visible:ring-primary">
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
        <span className="break-words text-quelle text-foreground group-hover/zeile:text-primary">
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
  const cls = cn("flex min-h-11 flex-col gap-x-4 gap-y-0.5 border-l-2 px-4 py-3 sm:flex-row sm:items-start",
    e.href && "group/zeile transition-colors hover:bg-primary/5 focus-visible:-outline-offset-2",
    extern ? "border-dashed border-muted-foreground/40" : "border-transparent");
  if (!e.href) return <div className={cls}>{inhalt}</div>;
  return extern
    ? <a href={e.href} target="_blank" rel="noopener noreferrer" className={cls}>{inhalt}</a>
    : <Link href={e.href} prefetch={false} className={cls}>{inhalt}</Link>;
}

/** „21 Beschlüsse · 1 Vorlage ohne Protokoll · 8 Pressemitteilungen · 578 Wortbeiträge“ */
function teilMengen(t: Teilthema): string {
  const anzahl = (art: Eintrag["art"]) => t.eintraege.filter((e) => e.art === art).length;
  return ([
    [anzahl("decision"), "Beschluss", "Beschlüsse"],
    [anzahl("template"), "Vorlage ohne Protokoll", "Vorlagen ohne Protokoll"],
    [anzahl("press"), "Pressemitteilung", "Pressemitteilungen"],
    [t.wortbeitraege_anzahl, "Wortbeitrag", "Wortbeiträge"],
  ] as const).filter(([n]) => n > 0).map(([n, eins, viele]) => `${zahl(n)} ${n === 1 ? eins : viele}`).join(" · ");
}

/** „132 Beschlüsse · 19 Pressemitteilungen · 1.353 Wortbeiträge“ */
function mengen(akte: Themenakte): string {
  const z = akte.zaehler;
  return ([
    [z.beschluesse, "Beschluss", "Beschlüsse"],
    [z.pressemitteilungen, "Pressemitteilung", "Pressemitteilungen"],
    [z.wortbeitraege, "Wortbeitrag", "Wortbeiträge"],
  ] as const).filter(([n]) => n > 0).map(([n, eins, viele]) => `${zahl(n)} ${n === 1 ? eins : viele}`).join(" · ");
}

/** Everything in the dossier, by subtopic: one compartment per subtopic with
 *  its size, and the one that is open unfolds below them across the width.
 *  All rows are in the document either way — a crawler reads them. */
export function ThemenakteTeilthemen({ akte }: { akte: Themenakte }) {
  const [offen, setOffen] = useState<string | null>(null);
  const liste = useRef<HTMLDivElement>(null);
  const mit = akte.teilthemen.filter((t) => t.eintraege.length > 0);
  if (mit.length === 0) return null;
  const waehle = (key: string) => {
    const neu = offen === key ? null : key;
    setOffen(neu);
    // On a phone the compartments fill the screen: bring the list into view.
    if (neu) requestAnimationFrame(() => liste.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }));
  };
  return (
    <section aria-labelledby="themenakte-teilthemen">
      <AbschnittKopf id="themenakte-teilthemen" icon={FolderOpen} angabe={mengen(akte)}>Alle Unterlagen</AbschnittKopf>
      {/* Three compartments share the row; four columns would leave a hole. */}
      <ul className={cn("mt-4 grid gap-2.5 @3xl/thema:gap-4",
        mit.length === 3 ? "@3xl/thema:grid-cols-3" : "@md/thema:grid-cols-2 @5xl/thema:grid-cols-4")}>
        {mit.map((t) => {
          const beschluesse = t.eintraege.filter((e) => e.art === "decision").length;
          const gross = beschluesse > 0 ? beschluesse : t.eintraege.length;
          const wort = beschluesse > 0 ? (beschluesse === 1 ? "Beschluss" : "Beschlüsse") : (gross === 1 ? "Unterlage" : "Unterlagen");
          const auf = offen === t.key;
          return (
            <li key={t.key} className="min-w-0">
              <button type="button" onClick={() => waehle(t.key)} aria-expanded={auf} aria-controls={`fach-${t.key}`}
                className={cn("group/fach flex h-full min-h-11 w-full flex-col rounded-xl border bg-card px-4 py-3 text-left shadow-sm outline-none transition-colors focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-background @md/thema:p-4 @5xl/thema:p-5",
                  auf ? "border-primary bg-primary/5" : "border-border hover:border-primary/50")}>
                <span className="flex w-full items-start gap-2">
                  <span className={cn("min-w-0 flex-1 text-pretty hyphens-auto font-display text-base font-bold leading-tight group-hover/fach:text-primary @5xl/thema:text-[1.0625rem]", auf && "text-primary")}>{t.label}</span>
                  <ChevronDown className={cn("mt-0.5 h-4 w-4 shrink-0 text-primary transition-transform", auf && "rotate-180")} aria-hidden />
                </span>
                <span className="mt-auto flex flex-wrap items-baseline gap-x-4 gap-y-1 pt-2 text-meta tabular-nums @md/thema:flex-col @md/thema:pt-4">
                  <span className="font-medium text-foreground">
                    <span className="mr-1.5 font-display text-2xl font-bold leading-none tracking-tight text-primary @3xl/thema:text-[1.75rem]">{zahl(gross)}</span>
                    {wort}
                  </span>
                  {t.wortbeitraege_anzahl > 0 && (
                    <span className="text-muted-foreground">
                      {zahl(t.wortbeitraege_anzahl)} {t.wortbeitraege_anzahl === 1 ? "Wortbeitrag" : "Wortbeiträge"}
                    </span>
                  )}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
      <div ref={liste} className="scroll-mb-6 scroll-mt-20">
        {mit.map((t) => (
          <div key={t.key} id={`fach-${t.key}`} hidden={offen !== t.key}
            className="mt-3 overflow-hidden rounded-xl border border-primary/30 bg-card shadow-sm">
            <p className="border-b border-border px-4 py-3">
              <span className="block text-quelle font-semibold leading-snug text-foreground">{t.label}</span>
              <span className="mt-0.5 block text-meta text-muted-foreground">{teilMengen(t)}</span>
            </p>
            <ul className="divide-y divide-border">
              {t.eintraege.map((e) => <li key={`${e.art}-${e.id}`}><EintragZeile e={e} /></li>)}
            </ul>
          </div>
        ))}
      </div>
    </section>
  );
}

/** How many pages of an attachment could be read: „121 Seiten, davon 21
 *  lesbar“ — a scanned page has no text and counts as not read. */
function seitenAngabe(a: GrundlageAnlage): string {
  const seiten = a.seiten === 1 ? "1 Seite" : `${zahl(a.seiten)} Seiten`;
  if (a.gelesen >= a.seiten) return seiten;
  return a.gelesen === 0 ? `${seiten}, Scan ohne Text` : `${seiten}, davon ${zahl(a.gelesen)} lesbar`;
}

const GRUNDLAGE_ZEILE = "group/gz flex min-h-11 w-full items-start gap-3 px-4 py-3 text-left outline-none transition-colors hover:bg-primary/5 focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary aria-expanded:bg-primary/5 @3xl/thema:px-6";

/** One debate of the register: the point of a session, and — opened — what
 *  it was about, who said what and how it ended. */
function GrundlageDebatteZeile({ d }: { d: GrundlageDebatte }) {
  const [offen, setOffen] = useState(false);
  const id = `grundlage-debatte-${d.id}`;
  return (
    <li className="min-w-0">
      <button type="button" onClick={() => setOffen((o) => !o)} aria-expanded={offen} aria-controls={id} className={GRUNDLAGE_ZEILE}>
        <span className="hidden w-[5.25rem] shrink-0 pt-px font-mono text-meta text-muted-foreground sm:block">{datumKurz(d.date)}</span>
        <span className="min-w-0 flex-1">
          <span className={cn("block text-pretty text-quelle font-medium", offen ? "text-primary" : "text-foreground group-hover/gz:text-primary")}>{d.title}</span>
          <span className="mt-0.5 block text-meta text-muted-foreground">
            <span className="font-mono sm:hidden">{datumKurz(d.date)} · </span>
            {d.committee} · {d.beitraege === 1 ? "1 Wortbeitrag" : `${zahl(d.beitraege)} Wortbeiträge`}
          </span>
        </span>
        <ChevronDown className={cn("mt-1 h-4 w-4 shrink-0 text-muted-foreground transition-transform", offen && "rotate-180 text-primary")} aria-hidden />
      </button>
      {offen && (
        <div id={id} className="border-t border-border/70 bg-background/60 px-4 pb-4 pt-3 sm:pl-[calc(5.25rem+1.75rem)] @3xl/thema:px-6 @3xl/thema:sm:pl-[calc(5.25rem+2.25rem)]">
          <p className="max-w-[72ch] text-pretty text-quelle text-foreground">{d.worum}</p>
          <dl className="mt-3 max-w-[72ch] space-y-2.5">
            {d.positionen.map((p, i) => {
              const dot = /^gruppe\b/i.test(p.fraktion) ? parteiDot("") : parteiDot(p.fraktion);
              return (
                <div key={i}>
                  <dt className="flex items-start gap-2 text-sm font-semibold text-foreground">
                    <span aria-hidden className="mt-[0.4rem] h-2 w-2 shrink-0 rounded-full ring-1 ring-foreground/20" style={{ backgroundColor: dot.bg }} />
                    {p.fraktion}
                  </dt>
                  <dd className="pl-4 text-pretty text-sm leading-relaxed text-foreground">{p.satz}</dd>
                </div>
              );
            })}
          </dl>
          {d.ergebnis && <p className="mt-3 max-w-[72ch] text-pretty text-sm text-foreground"><span className="font-semibold">Ergebnis: </span>{d.ergebnis}</p>}
          <p className="mt-2 flex flex-wrap gap-x-5 gap-y-1">
            <QuelleLink label="Tagesordnungspunkt" href={d.href} />
            <QuelleLink label={d.seite ? `Protokoll, S. ${d.seite}` : "Protokoll"} href={d.protokoll_href} />
          </p>
        </div>
      )}
    </li>
  );
}

/** One attachment of the register: what it is, and — opened — what stands on
 *  which pages. Every page range opens the attachment at that page. */
function GrundlageAnlageZeile({ a }: { a: GrundlageAnlage }) {
  const [offen, setOffen] = useState(false);
  const id = `grundlage-anlage-${a.id}`;
  return (
    <li className="min-w-0">
      <button type="button" onClick={() => setOffen((o) => !o)} aria-expanded={offen} aria-controls={id} className={GRUNDLAGE_ZEILE}>
        <span className="min-w-0 flex-1">
          <span className={cn("block text-pretty text-quelle font-medium", offen ? "text-primary" : "text-foreground group-hover/gz:text-primary")}>{a.title}</span>
          <span className="mt-0.5 block text-meta text-muted-foreground">
            {[a.vorlage && `Vorlage ${a.vorlage}`, a.art, seitenAngabe(a)].filter(Boolean).join(" · ")}
          </span>
        </span>
        <ChevronDown className={cn("mt-1 h-4 w-4 shrink-0 text-muted-foreground transition-transform", offen && "rotate-180 text-primary")} aria-hidden />
      </button>
      {offen && (
        <div id={id} className="border-t border-border/70 bg-background/60 px-4 pb-4 pt-3 @3xl/thema:px-6">
          <p className="max-w-[72ch] text-pretty text-quelle text-foreground">{a.worum}</p>
          {a.abschnitte.length > 0 && (
            <ol className="mt-3 divide-y divide-border/70 border-y border-border/70">
              {a.abschnitte.map((g) => (
                <li key={g.von} className="grid gap-x-4 gap-y-0.5 py-2.5 sm:grid-cols-[7.5rem_minmax(0,1fr)]">
                  <a href={g.href} target="_blank" rel="noopener noreferrer"
                    className="inline-block min-h-6 whitespace-nowrap font-mono text-meta leading-6 text-primary hover:underline">
                    S. {g.von === g.bis ? g.von : `${g.von}–${g.bis}`}
                    <ArrowUpRight className="ml-0.5 inline h-3 w-3 -translate-y-px" aria-hidden />
                    <span className="sr-only"> (öffnet in neuem Tab)</span>
                  </a>
                  <span className="min-w-0 max-w-[72ch]">
                    <span className="block text-sm font-semibold text-foreground">{g.thema}</span>
                    <span className="block text-pretty text-sm leading-relaxed text-foreground">{g.inhalt}</span>
                  </span>
                </li>
              ))}
            </ol>
          )}
          <p className="mt-2"><QuelleLink label="Anlage im Ratsinfo" href={a.href} /></p>
        </div>
      )}
    </li>
  );
}

/** How many rows a long list shows before „Alle … zeigen“. */
const GRUNDLAGE_ANFANG = 8;

/** The foot of the page: what it was written from. Every debate on the
 *  topic and every attachment of its templates was read through
 *  (council/themenakten_grundlage.py); the figures are the size of that
 *  reading — a page that several attachments carry counts once — and the two lists — folded, fetched on first opening — say what
 *  was said where and what stands on which pages. The summaries are
 *  generated, hence the mark at the head. */
export function ThemenakteGrundlage({ akte }: { akte: Themenakte }) {
  const g: Grundlage | null = akte.grundlage ?? null;
  const [offen, setOffen] = useState<"debatten" | "anlagen" | null>(null);
  const [listen, setListen] = useState<GrundlageListen | null>(null);
  const [fehler, setFehler] = useState(false);
  const [alle, setAlle] = useState({ debatten: false, anlagen: false });
  const holt = useRef(false);
  if (!g) return null;
  const waehle = (was: "debatten" | "anlagen") => {
    setOffen((alt) => (alt === was ? null : was));
    if (listen || holt.current) return;
    holt.current = true;
    setFehler(false);
    api.get<GrundlageListen>(`/council/themenakte/${encodeURIComponent(akte.key)}/grundlage`)
      .then(setListen)
      .catch(() => setFehler(true))
      .finally(() => { holt.current = false; });
  };
  const zahlen: [number, string, string][] = [
    [g.debatten, g.debatten === 1 ? "Debatte" : "Debatten",
      `in ${zahl(g.sitzungen)} ${g.sitzungen === 1 ? "Sitzung" : "Sitzungen"} von ${zahl(g.gremien)} ${g.gremien === 1 ? "Gremium" : "Gremien"}`],
    [g.wortbeitraege, g.wortbeitraege === 1 ? "Wortbeitrag" : "Wortbeiträge", "aus den Protokollen"],
    [g.anlagen, g.anlagen === 1 ? "Anlage" : "Anlagen", "zu den Vorlagen des Themas"],
    [g.seiten_gelesen, g.seiten_gelesen === 1 ? "Seite gelesen" : "Seiten gelesen",
      g.seiten_ohne_text > 0 ? `${zahl(g.seiten_ohne_text)} weitere sind Scans ohne Text` : "jede Seite der Anlagen"],
  ];
  const faecher = [
    { key: "debatten" as const, label: "Alle Debatten", n: g.debatten, satz: "Worum es ging, wer was sagte, wie es ausging" },
    { key: "anlagen" as const, label: "Alle Anlagen", n: g.anlagen, satz: "Was auf welchen Seiten steht" },
  ].filter((f) => f.n > 0);
  const zeilen = offen === "debatten" ? listen?.debatten ?? [] : listen?.anlagen ?? [];
  const sichtbar = offen && !alle[offen] ? zeilen.slice(0, GRUNDLAGE_ANFANG) : zeilen;
  return (
    <section aria-labelledby="themenakte-grundlage">
      <AbschnittKopf id="themenakte-grundlage" icon={BookOpenCheck}>
        Grundlage dieser Seite
        <KiStern className={STERN} text="Die Zusammenfassungen der Debatten und Anlagen sind automatisch erstellt. Verbindlich sind die Protokolle und Unterlagen im Ratsinfo." />
      </AbschnittKopf>
      <div className="mt-4 overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
        <dl className="grid grid-cols-2 gap-px bg-border @3xl/thema:grid-cols-4">
          {zahlen.map(([n, wort, dazu]) => (
            <div key={wort} className="flex flex-col-reverse justify-end bg-card px-4 py-4 @3xl/thema:px-6 @3xl/thema:py-5">
              <dd className="mt-1 text-pretty text-meta text-muted-foreground">{dazu}</dd>
              <dt className="text-sm font-medium text-foreground">
                <span className="block font-display text-[1.75rem] font-bold leading-none tracking-tight text-primary tabular-nums @3xl/thema:text-4xl">{zahl(n)}</span>
                <span className="mt-1.5 block">{wort}</span>
              </dt>
            </div>
          ))}
        </dl>
        <ul className="divide-y divide-border border-t border-border">
          {faecher.map((f) => {
            const auf = offen === f.key;
            return (
              <li key={f.key} className="min-w-0">
                <h3>
                  <button type="button" onClick={() => waehle(f.key)} aria-expanded={auf} aria-controls={`grundlage-${f.key}`}
                    className="group/fach flex min-h-11 w-full items-center gap-3 px-4 py-3.5 text-left outline-none transition-colors hover:bg-primary/5 focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary aria-expanded:bg-primary/5 @3xl/thema:px-6">
                    <span className="min-w-0 flex-1">
                      <span className={cn("font-display text-lg font-bold leading-tight", auf ? "text-primary" : "text-foreground group-hover/fach:text-primary")}>{f.label}</span>
                      <span className="ml-2 font-mono text-meta font-normal tabular-nums text-muted-foreground">{zahl(f.n)}</span>
                      <span className="block font-sans text-hinweis font-normal text-muted-foreground">{f.satz}</span>
                    </span>
                    <ChevronDown className={cn("h-4 w-4 shrink-0 text-muted-foreground transition-transform", auf && "rotate-180 text-primary")} aria-hidden />
                  </button>
                </h3>
                {auf && (
                  <div id={`grundlage-${f.key}`} className="border-t border-border">
                    {!listen && (
                      <p role="status" className="px-4 py-4 text-sm text-muted-foreground @3xl/thema:px-6">
                        {fehler ? "Die Liste lädt gerade nicht." : "Lädt …"}
                      </p>
                    )}
                    {listen && (
                      <>
                        <ul className="divide-y divide-border/70">
                          {f.key === "debatten"
                            ? (sichtbar as GrundlageDebatte[]).map((d) => <GrundlageDebatteZeile key={d.id} d={d} />)
                            : (sichtbar as GrundlageAnlage[]).map((a) => <GrundlageAnlageZeile key={a.id} a={a} />)}
                        </ul>
                        {zeilen.length > sichtbar.length && (
                          <p className="border-t border-border/70 px-4 py-1.5 @3xl/thema:px-6">
                            <button type="button" onClick={() => setAlle((alt) => ({ ...alt, [f.key]: true }))}
                              className="-ml-1.5 inline-flex min-h-11 items-center gap-2 rounded-md px-1.5 font-mono text-meta font-medium uppercase tracking-[0.07em] text-primary outline-none hover:underline focus-visible:ring-2 focus-visible:ring-primary">
                              Alle {zahl(zeilen.length)} zeigen
                              <ChevronDown className="h-3.5 w-3.5" aria-hidden />
                            </button>
                          </p>
                        )}
                      </>
                    )}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      </div>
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

/** The whole page, one column as wide as the shell allows; what stands side
 *  by side is decided per section by the width of the page itself (container
 *  queries), so it reads the same with and without the sidebar.
 *
 *  Order: the picture with title and state, then „Frag den Rat“ — the whole
 *  dossier answers the question, and that is what the page is for, so it
 *  stands where everyone sees it, for guests as well. Then what is coming up,
 *  where the project stands, what it is (with the fact sheet), its figures,
 *  what moved, who says what, and the chapters for reading deeper. The
 *  stations stand next to the map; the page ends with what it was written
 *  from. `karte`: the place of the topic; `children`: what the topic itself
 *  still brings (related topics). */
export function ThemenakteSeite({ akte, kopfzeile, karte, children }: {
  akte: Themenakte; kopfzeile: React.ReactNode; karte?: React.ReactNode; children?: React.ReactNode;
}) {
  const daneben = Boolean(karte || children);
  const stationen = akte.meilensteine.length > 0;
  return (
    <div className="mx-auto max-w-[1480px] [overflow-wrap:anywhere] @container/thema">
      {kopfzeile}
      <ThemenakteKopf akte={akte} />
      <div className="mt-7 space-y-9 @3xl/thema:mt-9 @3xl/thema:space-y-12">
        <ThemenakteFrage akte={akte} />
        <ThemenakteAnstehend akte={akte} />
        <ThemenaktePhasen akte={akte} />
        <ThemenakteWorum akte={akte} />
        <ThemenakteZahlen akte={akte} />
        <ThemenakteVerschoben akte={akte} />
        <ThemenakteStimmen akte={akte} />
        <ThemenakteStreitpunkte akte={akte} />
        <ThemenakteKapitel akte={akte} />
        {(stationen || daneben) && (
          <div className={cn("grid gap-9", stationen && daneben && "@5xl/thema:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] @5xl/thema:items-start")}>
            {stationen && <div className="min-w-0"><ThemenakteMeilensteine akte={akte} /></div>}
            {daneben && (
              <div className="min-w-0">
                {karte && (
                  <section aria-labelledby="themenakte-karte">
                    <AbschnittKopf id="themenakte-karte" icon={MapPin}>Auf der Karte</AbschnittKopf>
                    <div className="mt-4">{karte}</div>
                  </section>
                )}
                {children}
              </div>
            )}
          </div>
        )}
        <ThemenakteTeilthemen akte={akte} />
        <ThemenakteGrundlage akte={akte} />
      </div>
    </div>
  );
}
