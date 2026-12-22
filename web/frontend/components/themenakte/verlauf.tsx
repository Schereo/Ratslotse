"use client";

// „Verlauf“: dates that moved, on a board of their own — and the years of
// the topic, what happened outside the council and what in it.

import { useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { Segmented } from "@/components/ui/segmented";
import type { components } from "@/lib/api-schema";
import { cn } from "@/lib/utils";
import { Titel, Verweis, type Themenakte } from "./bausteine";

type Reihe = Themenakte["verschiebungen"][number];
type Schritt = Reihe["schritte"][number];
type Jahr = Themenakte["zeitstrahl"][number];
type Eintrag = components["schemas"]["ThemenakteStrahlEintrag"];

/** Marks of the time axis across one track: the years, and today dashed. */
function Marken({ r }: { r: Reihe }) {
  return (
    <>
      {r.achse.map((a) => <span key={a.label} className="absolute inset-y-0 w-px bg-border" style={{ left: `${a.pos}%` }} />)}
      {r.heute != null && <span className="absolute inset-y-0 border-l-2 border-dashed border-signal" style={{ left: `calc(${r.heute}% - 1px)` }} />}
    </>
  );
}

function Achse({ r, className }: { r: Reihe; className?: string }) {
  return (
    <div aria-hidden className={cn("relative h-5 text-meta font-medium leading-5 tabular-nums text-muted-foreground @5xl/thema:ml-64", className)}>
      {r.achse.map((a) => <span key={a.label} className="absolute -translate-x-1/2 whitespace-nowrap" style={{ left: `${a.pos}%` }}>{a.label}</span>)}
    </div>
  );
}

/** One announcement: when it was made (that is the source), a bar from that
 *  day to the date it named, and the date. Wide, the date stands in the bar
 *  or, where that is too short for it, beside it on the free side; narrow it
 *  stands above. */
function SchrittZeile({ s, r }: { s: Schritt; r: Reihe }) {
  const breite = Math.max(s.bis - s.von, 0);
  // The track is at least 700 px where the value stands on it: a character of
  // the value takes 8 px, 1 % of the track 7.
  const platz = s.wert.length * 8 + 26;
  const drin = breite * 7 >= platz;
  // Beside the bar the value would run into the dashed line of today when the
  // named date lies shortly before it; then it moves to the free left side.
  const kreuztHeute = r.heute != null && s.bis <= r.heute && r.heute < s.bis + platz / 7;
  const rechts = (100 - s.bis) * 7 >= platz && !(kreuztHeute && s.von * 7 >= platz);
  // The arrow stays with the last word, otherwise it wraps onto a line alone.
  const schnitt = s.gesagt.lastIndexOf(" ") + 1;
  const vorher = s.gesagt.slice(0, schnitt);
  const letztes = s.gesagt.slice(schnitt);
  return (
    <li className="py-1.5 @5xl/thema:grid @5xl/thema:h-12 @5xl/thema:grid-cols-[16rem_minmax(0,1fr)] @5xl/thema:py-0">
      <p className="flex items-baseline justify-between gap-3 text-sm @5xl/thema:items-center @5xl/thema:pr-5 @5xl/thema:text-[0.9375rem]">
        <Verweis href={s.href} className={cn("inline-block min-h-6 min-w-0 leading-6 hover:text-primary hover:underline @5xl/thema:leading-snug", s.aktuell ? "font-medium text-foreground" : "text-muted-foreground")}>
          {vorher}<span className="whitespace-nowrap">{letztes}<ArrowUpRight className="ml-0.5 inline h-3 w-3 -translate-y-px" aria-hidden /></span>
        </Verweis>
        <span className={cn("shrink-0 font-semibold tabular-nums @5xl/thema:sr-only", s.aktuell ? "text-primary" : "text-foreground")}>{s.wert}</span>
      </p>
      <div aria-hidden className="relative mt-0.5 h-5 @5xl/thema:mt-0 @5xl/thema:h-12">
        <Marken r={r} />
        <span className={cn("absolute top-1 h-3.5 min-w-1.5 rounded-full @5xl/thema:top-2.5 @5xl/thema:h-7 @5xl/thema:rounded-[9px]",
          s.aktuell ? "bg-primary" : "bg-[color-mix(in_srgb,hsl(var(--primary))_38%,hsl(var(--background)))]")}
          style={{ left: `${s.von}%`, width: `${breite}%` }} />
        <span className={cn("absolute top-2.5 hidden h-7 items-center whitespace-nowrap px-3 text-[0.9375rem] font-semibold tabular-nums @5xl/thema:flex",
          drin && s.aktuell ? "text-primary-foreground" : s.aktuell ? "text-primary" : "text-foreground")}
          style={drin || !rechts ? { right: `${100 - (drin ? s.bis : s.von)}%` } : { left: `${s.bis}%` }}>
          {s.wert}
        </span>
      </div>
    </li>
  );
}

/** Dates and figures that were announced several times and moved: one series
 *  at a time, its latest value as the headline. All series are in the
 *  document; the switch only shows one. It stands outside of them, once: a
 *  pressed button that disappears with its series would lose the focus. */
function Verschoben({ reihen }: { reihen: Reihe[] }) {
  const [aktiv, setAktiv] = useState(reihen[0].title);
  return (
    <div className="hh-tafel rounded-[20px] px-5 pb-4 pt-5 @4xl/thema:rounded-3xl @4xl/thema:px-9 @4xl/thema:pb-6 @4xl/thema:pt-8">
      <div className="flex flex-col items-start gap-x-8 gap-y-3.5 @3xl/thema:flex-row @3xl/thema:justify-between">
        {reihen.map((r) => (
          <h3 key={r.title} hidden={r.title !== aktiv} className="min-w-0 font-display text-[1.75rem] font-bold leading-[1.08] tracking-tight text-primary @4xl/thema:text-[2.5rem]">
            <span className="mb-1 block font-sans text-[0.9375rem] font-medium leading-snug tracking-normal text-foreground">{r.title}</span>
            {(r.schritte.find((s) => s.aktuell) ?? r.schritte[r.schritte.length - 1]).wert}
          </h3>
        ))}
        {reihen.length > 1 && (
          <Segmented tone="primary" value={aktiv} onChange={setAktiv} className="bg-card [&_button]:flex-auto [&_button]:whitespace-normal [&_button]:text-balance [&_button]:hyphens-auto [&_button]:[hyphenate-limit-chars:15_6_5] [&_button]:[overflow-wrap:break-word]"
            options={reihen.map((x) => ({ value: x.title, label: x.title }))} />
        )}
      </div>
      {reihen.map((r) => (
        <div key={r.title} hidden={r.title !== aktiv} className="mt-4 @4xl/thema:mt-5">
          {r.heute != null && (
            <div aria-hidden className="relative h-5 text-meta font-semibold leading-5 text-signal-ink @5xl/thema:ml-64">
              <span className="absolute -translate-x-1/2 whitespace-nowrap" style={{ left: `${r.heute}%` }}>heute</span>
            </div>
          )}
          {r.achse.length > 0 && <Achse r={r} />}
          <ol>{r.schritte.map((s) => <SchrittZeile key={s.gesagt} s={s} r={r} />)}</ol>
          {r.achse.length > 0 && <Achse r={r} />}
          <p className="mt-3 text-pretty text-meta text-muted-foreground">
            {r.art === "dates" && "Balken: von der Ankündigung bis zum genannten Termin. "}
            {r.hinweis}
          </p>
        </div>
      ))}
    </div>
  );
}

function StrahlEintrag({ e, leiste }: { e: Eintrag; leiste: boolean }) {
  return (
    <div className={cn("min-w-0", leiste && "@5xl/thema:pr-3")}>
      <p className={cn("text-pretty text-quelle font-semibold leading-snug", leiste && "@5xl/thema:hyphens-auto @5xl/thema:text-[0.9375rem] [hyphenate-limit-chars:11_5_4]", e.geplant ? "text-muted-foreground" : "text-foreground")}>
        {e.href
          ? <Verweis href={e.href} className="inline-block min-h-6 hover:text-primary hover:underline">{e.title}</Verweis>
          : e.title}
      </p>
      {(e.wann || e.zusatz) && (
        <p className="text-pretty text-meta leading-snug text-muted-foreground">
          {e.wann}{e.wann && e.zusatz && <span className={cn(leiste && "@5xl/thema:hidden")}> · </span>}
          {e.zusatz && <span className={cn(leiste && "@5xl/thema:block")}>{e.zusatz}</span>}
        </p>
      )}
    </div>
  );
}

/** One year. Narrow: the year on a rail at the left, its entries beside it
 *  under the name of their side. Wide (`leiste`): a column — what happened
 *  outside the council above the axis, what in it below. */
function JahrSpalte({ j, naechstes, projekt, leiste }: { j: Jahr; naechstes?: Jahr; projekt: string; leiste: boolean }) {
  const seiten = [
    { key: "oben", name: projekt, eintraege: j.projekt, zeile: "@5xl/thema:row-start-1 @5xl/thema:self-end @5xl/thema:pb-3" },
    { key: "unten", name: "Rat", eintraege: j.rat, zeile: "@5xl/thema:row-start-3 @5xl/thema:pt-3" },
  ].filter((s) => s.eintraege.length > 0);
  // The stretch to the next year: solid up to today, dashed where it is planned.
  const strich = naechstes?.geplant || (!naechstes && j.geplant);
  return (
    <li className={cn("relative grid break-inside-avoid grid-cols-[4.75rem_minmax(0,1fr)] gap-x-3 pb-6",
      leiste && "@5xl/thema:row-span-3 @5xl/thema:grid-cols-1 @5xl/thema:grid-rows-subgrid @5xl/thema:gap-0 @5xl/thema:pb-0")}>
      {naechstes && (
        <span aria-hidden className={cn("absolute bottom-0 left-[2.0625rem] top-2 border-l-2", leiste && "@5xl/thema:hidden",
          strich ? "border-dashed border-primary/40" : "border-primary/35")} />
      )}
      <div className={cn("relative row-span-2 row-start-1", leiste && "@5xl/thema:row-span-1 @5xl/thema:row-start-2 @5xl/thema:py-1")}>
        {leiste && (
          <span aria-hidden className={cn("absolute inset-x-0 top-1/2 hidden -translate-y-px border-t-2 @5xl/thema:block",
            strich ? "border-dashed border-primary/40" : "border-primary/35")} />
        )}
        <h3 className={cn("relative inline-block min-w-[4.25rem] whitespace-nowrap rounded-full border-2 py-0.5 text-center font-display font-bold leading-6 tabular-nums",
          j.jahr ? "px-2.5 text-[1.0625rem]" : "px-1 text-[0.9375rem]",
          j.aktuell ? "border-primary bg-primary text-primary-foreground"
            : j.geplant ? "border-dashed border-primary/45 bg-background text-muted-foreground"
            : "border-primary/35 bg-background text-primary")}>
          {j.jahr ?? "offen"}
        </h3>
      </div>
      {seiten.map((s) => (
        <div key={s.key} className={cn("col-start-2 min-w-0 pb-2.5 pt-0.5 last:pb-0", leiste && cn("@5xl/thema:col-start-1 @5xl/thema:pt-0", s.zeile))}>
          <p className={cn("text-meta font-semibold leading-5 text-primary", leiste && "@5xl/thema:sr-only")}>{s.name}</p>
          <div className="space-y-2.5">{s.eintraege.map((e) => <StrahlEintrag key={`${e.title}-${e.wann}`} e={e} leiste={leiste} />)}</div>
        </div>
      ))}
    </li>
  );
}

/** The years of the topic. Few and even: one axis across the page. Many
 *  years, or one with a pile of decisions, would press a column to a sliver
 *  — then the years run down in columns, each on its rail. */
function Zeitstrahl({ jahre, projekt }: { jahre: Jahr[]; projekt: string }) {
  const leiste = jahre.length > 2 && jahre.length <= 8 && jahre.every((j) => j.projekt.length < 3 && j.rat.length < 3);
  return (
    <ol className={cn(leiste ? "@3xl/thema:columns-2 @3xl/thema:gap-x-10 @5xl/thema:grid @5xl/thema:columns-1 @5xl/thema:gap-x-0"
      : "@3xl/thema:columns-2 @3xl/thema:gap-x-10 @5xl/thema:columns-3")}
      style={leiste ? { gridTemplateColumns: `minmax(4rem, max-content) repeat(${jahre.length}, minmax(0, 1fr))`, gridTemplateRows: "auto auto auto" } : undefined}>
      {leiste && (
        <li aria-hidden className="hidden text-sm font-semibold text-muted-foreground @5xl/thema:row-span-3 @5xl/thema:grid @5xl/thema:grid-rows-subgrid">
          <span className="self-end pb-3 pr-4">{projekt}</span>
          <span className="row-start-3 pt-3">Rat</span>
        </li>
      )}
      {jahre.map((j, i) => <JahrSpalte key={j.jahr ?? "danach"} j={j} naechstes={jahre[i + 1]} projekt={projekt} leiste={leiste} />)}
    </ol>
  );
}

export function Verlauf({ akte }: { akte: Themenakte }) {
  const reihen = akte.verschiebungen ?? [];
  const jahre = akte.zeitstrahl ?? [];
  if (reihen.length === 0 && jahre.length === 0) return null;
  return (
    <section id="verlauf" aria-labelledby="themenakte-verlauf" className="scroll-mt-20">
      <Titel id="themenakte-verlauf">Verlauf</Titel>
      {reihen.length > 0 && <Verschoben reihen={reihen} />}
      {jahre.length > 0 && (
        <div className={cn(reihen.length > 0 && "mt-9")}>
          <Zeitstrahl jahre={jahre} projekt={akte.projekt_label || "Projekt"} />
        </div>
      )}
    </section>
  );
}
