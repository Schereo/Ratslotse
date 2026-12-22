"use client";

import { useState } from "react";
import { Check, ChevronDown, ExternalLink, Minus, X } from "lucide-react";
import { Aufklapp } from "@/components/aufklapp";
import { partyBrand } from "@/components/decision-ui";
import { partyShort } from "@/lib/live";
import { clock, guardText, pieces, type FactCheckClaim } from "@/lib/fact-check";
import { cn } from "@/lib/utils";

export type Review = "ok" | "false_alarm" | null;
type Props = { claim: FactCheckClaim; fresh: boolean; onReview: (id: number, review: Review) => void };

const KICKER = "font-mono text-xs uppercase tracking-[0.08em] text-muted-foreground";

export function Speaker({ name, party, className }: { name: string | null; party: string | null; className?: string }) {
  const brand = party ? partyBrand(party) : null;
  return (
    <span className={cn("inline-flex min-w-0 items-center gap-1.5", className)}>
      {party && (
        <span aria-hidden className="h-2 w-2 shrink-0 rounded-full bg-muted-foreground ring-1 ring-inset ring-black/15 dark:ring-white/40"
          style={brand ? { backgroundColor: brand.bg } : undefined} />
      )}
      <span className="min-w-0">
        <span className="font-semibold text-foreground">{name ?? "Nicht zugeordnet"}</span>
        {party && <span className="text-muted-foreground"> · {partyShort(party)}</span>}
      </span>
    </span>
  );
}

function Marked({ text, marks, tone }: { text: string; marks: number[][]; tone: "wrong" | "right" }) {
  return pieces(text, marks).map(([part, hit], i) => hit
    ? <mark key={i} className={cn("whitespace-nowrap rounded-[3px] px-0.5 font-semibold text-foreground",
      tone === "wrong" ? "bg-red-500/15" : "bg-green-500/20")}>{part}</mark>
    : <span key={i}>{part}</span>);
}

/** The one figure of a side in large type; with none or several the text alone speaks. */
const figure = (text: string, marks: number[][]) =>
  marks.length === 1 ? text.slice(marks[0][0], marks[0][1]) : null;

function Evidence({ claim }: { claim: FactCheckClaim }) {
  const { source } = claim;
  const wrong = claim.verdict !== "matches";
  const said = source && wrong ? figure(claim.quote, claim.quote_marks) : null;
  const found = source && wrong ? figure(source.passage, source.marks) : null;
  const both = claim.verdict === "differs" && said && found;
  return (
    <div className="grid gap-3 @xl:grid-cols-2">
      <figure className="min-w-0 rounded-xl bg-muted/60 p-3">
        <figcaption className={KICKER}>Gesagt</figcaption>
        {both && <p className="mt-1 font-display text-2xl font-bold tabular-nums text-red-700 dark:text-red-400">{said}</p>}
        <blockquote className="mt-1 text-sm leading-relaxed text-foreground">
          „<Marked text={claim.quote} marks={claim.quote_marks} tone={wrong ? "wrong" : "right"} />“
        </blockquote>
      </figure>
      {source && (
        <figure className="min-w-0 rounded-xl bg-muted/60 p-3">
          <figcaption className={KICKER}>In den Unterlagen</figcaption>
          {both && <p className="mt-1 font-display text-2xl font-bold tabular-nums text-green-800 dark:text-green-400">{found}</p>}
          <blockquote className="mt-1 line-clamp-6 text-sm leading-relaxed text-foreground [overflow-wrap:anywhere]">
            <Marked text={source.passage} marks={source.marks} tone="right" />
          </blockquote>
          <SourceLink source={source} className="mt-2" />
        </figure>
      )}
    </div>
  );
}

function SourceLink({ source, className }: { source: NonNullable<FactCheckClaim["source"]>; className?: string }) {
  const label = `${source.label}${source.page ? `, Seite ${source.page}` : ""}`;
  if (!source.url) return <p className={cn("text-meta text-muted-foreground [overflow-wrap:anywhere]", className)}>{label}</p>;
  return (
    <a href={source.page ? `${source.url}#page=${source.page}` : source.url} target="_blank" rel="noopener noreferrer"
      className={cn("block py-0.5 text-meta font-medium text-primary [overflow-wrap:anywhere] hover:underline", className)}>
      {label}<ExternalLink className="ml-1 inline h-3 w-3 align-[-0.05em]" aria-hidden />
    </a>
  );
}

function ReviewButtons({ claim, onReview }: Pick<Props, "claim" | "onReview">) {
  const button = (value: "ok" | "false_alarm", label: string, Icon: typeof Check, on: string) => {
    const active = claim.review === value;
    return (
      <button type="button" aria-pressed={active} onClick={() => onReview(claim.id, active ? null : value)}
        className={cn("inline-flex min-h-9 items-center gap-1.5 rounded-lg border px-3 text-sm font-medium transition-colors duration-tipp active:scale-[0.97]",
          active ? on : "border-border bg-card text-foreground hover:bg-muted")}>
        <Icon className="h-4 w-4" aria-hidden />{label}
      </button>
    );
  };
  return (
    <div className="flex flex-wrap gap-2" role="group" aria-label="Prüfung bewerten">
      {button("ok", "Richtig erkannt", Check, "border-green-600/40 bg-green-500/10 text-green-800 dark:text-green-300")}
      {button("false_alarm", "Fehlalarm", X, "border-red-600/40 bg-red-500/10 text-red-800 dark:text-red-300")}
    </div>
  );
}

/** A contradiction nobody has judged yet: open, with both sides next to each other. */
export function Correction({ claim, item, fresh, onReview }: Props & { item: string }) {
  return (
    <li className={cn("rounded-2xl border border-red-500/30 bg-card p-4 shadow-sm sm:p-5", fresh && "staffel-auf")}>
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <Speaker name={claim.speaker} party={claim.party} />
        <time dateTime={claim.said_at} className="shrink-0 font-mono text-meta text-muted-foreground">{clock(claim.said_at)} Uhr</time>
      </div>
      <p className="mt-0.5 truncate text-meta text-muted-foreground">{item}</p>
      {claim.note && <p className="mt-2.5 text-lese font-medium text-foreground">{claim.note}</p>}
      <div className="mt-3"><Evidence claim={claim} /></div>
      <div className="mt-3"><ReviewButtons claim={claim} onReview={onReview} /></div>
    </li>
  );
}

const ICON = {
  differs: <X className="h-3.5 w-3.5" />,
  partly: <span className="text-xs font-bold leading-none">!</span>,
  matches: <Check className="h-3.5 w-3.5" />,
  not_found: <Minus className="h-3.5 w-3.5" />,
};
const TINT = {
  differs: "bg-red-500/15 text-red-800 dark:text-red-300",
  partly: "bg-amber-500/15 text-amber-800 dark:text-amber-300",
  matches: "bg-green-500/15 text-green-800 dark:text-green-300",
  not_found: "bg-muted text-muted-foreground",
};
const NAME = { differs: "Widerspruch", partly: "Hinweis", matches: "Bestätigt", not_found: "Nichts gefunden" };

/** Everything that needs no reaction (any more): one line, the evidence on tapping. */
export function Line({ claim, fresh, onReview }: Props) {
  const [open, setOpen] = useState(false);
  const wrong = claim.review === "false_alarm";
  const hint = !wrong && (claim.verdict === "partly" || claim.verdict === "differs") ? claim.note : null;
  const reason = guardText(claim.guard);
  return (
    <li className={cn("border-b border-border/70 last:border-b-0", fresh && "staffel-auf")}>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
        className="grid w-full grid-cols-[1.5rem_minmax(0,1fr)_1rem] items-start gap-x-3 rounded-lg px-1 py-3 text-left transition-colors duration-tipp hover:bg-primary/5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
        <span className={cn("mt-0.5 inline-flex h-6 w-6 items-center justify-center rounded-full", TINT[wrong ? "not_found" : claim.verdict])}>
          <span aria-hidden>{ICON[claim.verdict]}</span><span className="sr-only">{NAME[claim.verdict]}: </span>
        </span>
        <span className="min-w-0">
          <span className={cn("block text-[15px] leading-snug text-foreground", wrong && "text-muted-foreground")}>
            {claim.statement}
          </span>
          {hint && <span className="mt-1 block text-sm leading-snug text-muted-foreground">{hint}</span>}
          <span className="mt-1 flex flex-wrap items-center gap-x-2 text-meta text-muted-foreground">
            <span className="font-mono">{clock(claim.said_at)}</span>
            <Speaker name={claim.speaker} party={claim.party} className="[&_.font-semibold]:font-medium" />
            {wrong && <span className="rounded-full bg-muted px-2 text-xs font-medium">Fehlalarm</span>}
          </span>
        </span>
        <ChevronDown className={cn("mt-1 h-4 w-4 text-muted-foreground transition-transform duration-fluss", open && "rotate-180")} aria-hidden />
      </button>
      <Aufklapp offen={open}>
        <div className="space-y-3 pb-4 pl-10 pr-1">
          {reason && <p className="text-hinweis text-muted-foreground">{reason}</p>}
          <Evidence claim={claim} />
          {claim.verdict === "matches" && claim.note && <p className="text-sm text-muted-foreground">{claim.note}</p>}
          <ReviewButtons claim={claim} onReview={onReview} />
        </div>
      </Aufklapp>
    </li>
  );
}

