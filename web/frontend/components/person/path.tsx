"use client";

import { Fragment, useState } from "react";
import Link from "next/link";
import { ChevronDown, Gavel } from "lucide-react";
import { Aufklapp } from "@/components/aufklapp";
import { committeeExplains, committeeIcon, committeeImage, shortCommittee } from "@/lib/committees";
import { committeePath, pathScale, rowYears, type PathRow, type Scale } from "@/lib/person-page";
import { archivHref } from "@/lib/routes";
import type { MemberDetail } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Abschnitt } from "./bausteine";

/** Earlier committees beyond this many wait behind a button. */
const FRUEHER_OFFEN = 4;

/** An office that has ended: the primary colour mixed with the card, not made
 *  transparent — otherwise the line behind the bar shines through. */
const BEENDET = "bg-[color-mix(in_srgb,hsl(var(--primary))_50%,hsl(var(--card)))]";

function RollenZeichen({ note }: { note: string | null }) {
  if (!note) return null;
  const vorsitz = /vorsitz/i.test(note);
  return (
    <span className={cn("inline-flex items-center gap-1 text-xs sm:whitespace-nowrap", vorsitz ? "font-medium text-signal-ink" : "text-muted-foreground")}>
      {vorsitz && <Gavel aria-hidden className="h-3 w-3 shrink-0" />}
      {/* May break on a phone, but not inside the years ("2021–2026"). */}
      <span>{note.split(" ").map((word, i) => <Fragment key={i}>{i > 0 && " "}<span className="whitespace-nowrap">{word}</span></Fragment>)}</span>
    </span>
  );
}

/** The committee's name, as the way to its page where it has one. */
function Name({ row, pages, className }: { row: PathRow; pages: string[]; className?: string }) {
  if (!pages.includes(row.committee)) return <span className={className}>{shortCommittee(row.committee)}</span>;
  return (
    <Link href={archivHref({ gremium: row.committee })} prefetch={false}
      className={cn("underline-offset-4 hover:text-primary hover:underline", className)}>{shortCommittee(row.committee)}</Link>
  );
}

/** `blass`: this office has ended while others go on. Someone who has left
 *  altogether gets full bars — there is nothing to tell apart. */
function Zeile({ row, scale, blass, pages }: { row: PathRow; scale: Scale; blass: boolean; pages: string[] }) {
  const Icon = committeeIcon(row.committee);
  const jahre = rowYears(row);
  return (
    <li className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1.5 py-2 sm:grid-cols-[17rem_1fr_4.5rem]">
      <div className="flex min-w-0 items-start gap-2.5">
        <Icon aria-hidden className={cn("mt-1 h-4 w-4 shrink-0", row.current ? "text-primary" : "text-muted-foreground")} />
        <div className="min-w-0">
          <p className="flex flex-wrap items-baseline gap-x-2 text-sm leading-snug text-foreground" title={row.committee}>
            <Name row={row} pages={pages} className={cn("inline-flex min-h-6 items-center", row.current && "font-medium")} />
            <RollenZeichen note={row.note} />
          </p>
        </div>
      </div>
      {/* Narrow: the years stand beside the name, the bar runs below. Wide:
          only the number, behind the bar. One element for both — crawlers read
          the DOM, not the layout, and got every row twice. */}
      <p className="text-right text-xs tabular-nums text-muted-foreground sm:order-last sm:text-sm">
        <span className="sm:sr-only">
          {jahre.map((j, i) => <span key={j} className="block whitespace-nowrap">{j}{i < jahre.length - 1 && ", "}</span>)}
        </span>{" "}
        {row.sessions === null ? <span aria-hidden className="hidden sm:inline">–</span> : (
          <span className="block sm:inline">{row.sessions}<span className="sm:sr-only"> {row.sessions === 1 ? "Sitzung" : "Sitzungen"}</span></span>
        )}
      </p>
      <div className="relative col-span-2 h-2.5 sm:col-span-1 sm:h-3.5" title={jahre.join(", ")}>
        <span aria-hidden className="absolute inset-x-0 top-1/2 h-px bg-border" />
        {row.spans.map((s) => {
          const left = scale.pct(s.from), right = s.to ? scale.pct(s.to) : 100;
          return (
            <span key={`${s.from}-${s.role}`} aria-hidden
              className={cn("absolute inset-y-0 min-w-1.5 rounded-[4px]",
                s.role !== "member" ? "bg-signal" : blass ? BEENDET : "bg-primary")}
              style={{ left: `min(${left}%, calc(100% - 6px))`, width: `${Math.round((right - left) * 100) / 100}%` }} />
          );
        })}
        {/* A new council term cuts through every bar — not in its first months,
            where the cut would eat the whole bar of a new office. */}
        {scale.terms.filter((t) => t.pct > 0 && t.pct < 97).map((t) => (
          <span key={t.year} aria-hidden className="absolute -inset-y-1 w-[2px] -translate-x-1/2 bg-card" style={{ left: `${t.pct}%` }} />
        ))}
      </div>
    </li>
  );
}

function Achse({ scale, laufend }: { scale: Scale; laufend: boolean }) {
  const marken = scale.terms.filter((t) => t.pct < 90 && t.pct > 6);
  return (
    <div aria-hidden className="relative h-5 text-xs tabular-nums text-muted-foreground">
      <span className="absolute left-0">{scale.from.slice(0, 4)}</span>
      {marken.map((t) => <span key={t.year} className="absolute -translate-x-1/2" style={{ left: `${t.pct}%` }}>{t.year}</span>)}
      <span className="absolute right-0">{laufend ? "heute" : scale.to.slice(0, 4)}</span>
    </div>
  );
}

/** Someone in their first weeks has no way yet, only places: eleven equally
 *  short bars said nothing. The committees say what they are about instead. */
function Kacheln({ rows, pages }: { rows: PathRow[]; pages: string[] }) {
  return (
    <ul className="mt-3 grid gap-2 sm:grid-cols-2 sm:gap-2.5 breit:grid-cols-3">
      {rows.map((r) => {
        const Icon = committeeIcon(r.committee);
        const bild = committeeImage(r.committee);
        return (
          <li key={r.committee} className="relative flex items-center gap-3 rounded-xl border border-border bg-card p-2 shadow-[0_1px_2px_rgba(0,0,0,0.04)] sm:p-3">
            {bild
              // eslint-disable-next-line @next/next/no-img-element -- a small static picture, decorative
              ? <img src={bild} alt="" width={48} height={48} loading="lazy" className="h-10 w-10 shrink-0 rounded-lg object-cover sm:h-12 sm:w-12" />
              : <Icon aria-hidden className="mx-3 h-6 w-6 shrink-0 text-primary" />}
            <div className="min-w-0">
              <p className="flex flex-wrap items-baseline gap-x-2 text-sm font-medium text-foreground" title={r.committee}>
                <Name row={r} pages={pages} className="after:absolute after:inset-0 after:rounded-xl" /> <RollenZeichen note={r.note} />
              </p>
              <p className="mt-0.5 hidden text-meta leading-snug text-muted-foreground sm:block">{committeeExplains(r.committee)}</p>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

/** Offices and attendance in one picture: who sat where, how long, and how
 *  many sessions. Until 12/2026 these were three lists of bars. */
export function CommitteePath({ data, today, pages }: { data: MemberDetail; today: string; pages: string[] }) {
  const [offen, setOffen] = useState(false);
  const { rows, official, elsewhere } = committeePath(data);
  const scale = pathScale(rows, today);
  // A single session is no way: the number in the hero says it.
  if (!rows.length || !scale || (!official && scale.from === scale.to)) return null;

  const jetzt = rows.filter((r) => r.current);
  const frueher = rows.filter((r) => !r.current);
  const neu = !frueher.length && +today.slice(0, 4) * 12 + +today.slice(5, 7) - (+scale.from.slice(0, 4) * 12 + +scale.from.slice(5, 7)) < 12;
  const titel = jetzt.length ? "Rat und Ausschüsse" : "Weg durch die Ausschüsse";
  if (neu && jetzt.length) {
    return <Abschnitt id="gremien" titel={titel} neben={`seit ${scale.from.slice(0, 4)}`}><Kacheln rows={jetzt} pages={pages} /></Abschnitt>;
  }

  const grenze = jetzt.length ? FRUEHER_OFFEN : 8;
  const gleich = frueher.length <= grenze + 1 ? frueher : frueher.slice(0, grenze);
  const rest = frueher.slice(gleich.length);
  const vorsitz = rows.some((r) => r.spans.some((s) => s.role !== "member"));
  return (
    <Abschnitt id="gremien" titel={titel}>
      <div className="mt-3 rounded-2xl border border-border bg-card px-4 pb-4 pt-3 shadow-[0_1px_2px_rgba(0,0,0,0.04)] sm:px-6">
        <div className="hidden grid-cols-[17rem_1fr_4.5rem] gap-x-4 sm:grid">
          <span />
          <Achse scale={scale} laufend={jetzt.length > 0} />
          <span className="text-right text-xs text-muted-foreground">Sitzungen</span>
        </div>
        <ul className="divide-y divide-[hsl(var(--border)/0.6)]">
          {[...jetzt, ...gleich].map((r) => <Zeile key={r.committee} row={r} scale={scale} blass={jetzt.length > 0 && !r.current} pages={pages} />)}
        </ul>
        {rest.length > 0 && (
          <>
            <Aufklapp offen={offen}>
              <ul className="divide-y divide-[hsl(var(--border)/0.6)] border-t border-[hsl(var(--border)/0.6)]">
                {rest.map((r) => <Zeile key={r.committee} row={r} scale={scale} blass={jetzt.length > 0 && !r.current} pages={pages} />)}
              </ul>
            </Aufklapp>
            <button type="button" onClick={() => setOffen((v) => !v)} aria-expanded={offen}
              className="mt-1 inline-flex min-h-11 items-center gap-1.5 text-sm font-medium text-primary hover:underline sm:min-h-8">
              {offen ? "Weniger anzeigen" : `${rest.length} frühere anzeigen`}
              <ChevronDown aria-hidden className={cn("h-4 w-4 transition-transform", offen && "rotate-180")} />
            </button>
          </>
        )}
        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
          {vorsitz && <span className="inline-flex items-center gap-1.5"><span className="h-2 w-3 rounded-[3px] bg-signal" /> Vorsitz oder Stellvertretung</span>}
          {jetzt.length > 0 && frueher.length > 0 && <span className="inline-flex items-center gap-1.5"><span className={cn("h-2 w-3 rounded-[3px]", BEENDET)} /> beendet</span>}
          <span className="tabular-nums sm:hidden">Balken: {scale.from.slice(0, 4)} bis {jetzt.length ? "heute" : scale.to.slice(0, 4)}</span>
          {!official && <span>Balken von der ersten bis zur letzten besuchten Sitzung</span>}
        </div>
        {elsewhere.length > 0 && (
          <p className="mt-2 text-xs text-muted-foreground">
            Weitere besuchte Sitzungen: {elsewhere.map((e) => `${shortCommittee(e.committee)} (${e.n})`).join(", ")}
          </p>
        )}
      </div>
    </Abschnitt>
  );
}
