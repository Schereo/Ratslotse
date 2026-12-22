"use client";

/**
 * „Mehr dazu“ — the list under an answer that holds every block except the
 * one that stays open.
 *
 * Until 12/2026 all of them hung open below each other: about 5,000 px on a
 * phone under „Wie ist der Stand beim Stadionneubau?“. Now the key facts and
 * one block that fits the question stay (chosen by the backend,
 * `council/answer_blocks.py`), the rest is one card with a row per block that
 * opens in place. The first version was a line of pills; they wrapped raggedly
 * over three lines (Tim, 22.12.2026: „nicht gerade schön“).
 *
 * **Rows open independently.** With only one at a time, closing a long block
 * further up would pull the tapped row out of view.
 *
 * **Closed blocks stay mounted**, only folded: The party block loads its
 * positions with a model call right after the answer — unmounting would start
 * it again on every tap — and a print shows everything as before.
 *
 * Inside a row a block loses its frame and its head (`.answer-row-body` in
 * globals.css, heads carry `data-block-head`): the row IS the head.
 *
 * Shared by the conversation (`council-qa.tsx`) and the shared answer
 * (`geteilte-antwort.tsx`).
 */
import { useId, useRef, type ReactNode } from "react";
import {
  BookOpen, CalendarClock, ChevronDown, Euro, FileText, History, Landmark, LineChart, ListOrdered,
  Loader2, MapPin, MessagesSquare, Newspaper, Users, type LucideIcon,
} from "lucide-react";

import { cn } from "@/lib/utils";

/** The blocks that can stay open — the names the backend sends. */
export type LeadBlock = "agenda" | "timeline" | "chart" | "money" | "parties" | "outlook" | "map";
export type AnswerBlockKey = LeadBlock | "rules" | "sources" | "speeches" | "attachments" | "press";

const ROWS: Record<AnswerBlockKey, { icon: LucideIcon; label: string }> = {
  agenda: { icon: ListOrdered, label: "Tagesordnung" },
  timeline: { icon: History, label: "Verlauf" },
  parties: { icon: Users, label: "Parteien" },
  chart: { icon: LineChart, label: "Grafik" },
  money: { icon: Euro, label: "Beträge" },
  outlook: { icon: CalendarClock, label: "Wie es weitergeht" },
  map: { icon: MapPin, label: "Karte" },
  rules: { icon: BookOpen, label: "Geschäftsordnung" },
  sources: { icon: Landmark, label: "Beschlüsse" },
  speeches: { icon: MessagesSquare, label: "Wortbeiträge" },
  attachments: { icon: FileText, label: "Anlagen" },
  press: { icon: Newspaper, label: "Pressemitteilungen" },
};

export type AnswerBlock = {
  key: AnswerBlockKey;
  /** Instead of the usual name („Weitere Beschlüsse“ under the cited ones). */
  label?: string;
  /** Right in the row: how much there is („64 Stationen“, „114“). */
  hint?: ReactNode;
  /** Still loading — the row carries the spinner. */
  loading?: boolean;
  /** Loaded and empty: no row. If it is open, it says so. */
  empty?: boolean;
  /** Only below `breit` — from there on the evidence column shows it. */
  narrowOnly?: boolean;
  /** Mount only once opened (the map measures its container). */
  lazy?: boolean;
  /** Belongs on paper even when closed. */
  print?: boolean;
  /** `lead` = this block stays open without a tap; the history is shorter then. */
  render: (lead: boolean) => ReactNode;
};

/** „1 Ort“, „3 Orte“ — for the hint of a row. */
export const counted = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** „64 Stationen · 12 Jahre, 7 Monate“ — the span goes where there is no room. */
export function StationsHint({ count, span }: { count: number; span: string }) {
  return <>{counted(count, "Station", "Stationen")}{span && <> <span className="whitespace-nowrap">· {span}</span></>}</>;
}

/** Without a word from the backend (older server, research report). Parties
 *  and map are missing on purpose, as in `council/answer_blocks.py`. */
const FALLBACK: LeadBlock[] = ["agenda", "timeline", "chart", "money", "outlook"];

/** Splits the blocks into the open one and the rest of the list. `null` from
 *  the backend means none fits the question; `undefined` that it said nothing. */
export function splitBlocks(blocks: AnswerBlock[], lead: string | null | undefined): {
  open: AnswerBlock | null; rest: AnswerBlock[];
} {
  const wanted: (string | null)[] = lead === undefined ? FALLBACK : [lead];
  const open = wanted.map((k) => blocks.find((b) => b.key === k)).find(Boolean) ?? null;
  return { open, rest: blocks.filter((b) => b !== open) };
}

/** How long a row takes to unfold (`.aufklapp` in globals.css), plus a frame. */
export const UNFOLD_MS = 320;

/** One line of the list — also for the research offer at its end. */
export const ROW_CLASS = "flex min-h-11 w-full items-center gap-2.5 px-3.5 py-2 text-left text-[13.5px] "
  + "transition-colors hover:bg-muted/60 focus-visible:-outline-offset-2 desk:min-h-10";

export function AnswerBlocks({ blocks, open, onToggle, action }: {
  blocks: AnswerBlock[];
  open: ReadonlySet<AnswerBlockKey>;
  onToggle: (key: AnswerBlockKey, open: boolean) => void;
  /** An offer as the last row (thorough research). */
  action?: ReactNode;
}) {
  const id = useId();
  const rows = useRef(new Map<AnswerBlockKey, HTMLDivElement>());
  // A map that was open once stays mounted, otherwise it would vanish while folding.
  const seen = useRef(new Set<AnswerBlockKey>());
  open.forEach((key) => seen.current.add(key));
  const visible = blocks.filter((b) => !b.empty || open.has(b.key));
  if (blocks.length === 0 && !action) return null;
  const onlyNarrow = !action && visible.every((b) => b.narrowOnly);

  const tap = (key: AnswerBlockKey) => {
    const next = !open.has(key);
    onToggle(key, next);
    // `nearest`: a block that fits comes fully into view, a taller one starts
    // with its row on top. Nothing moves if it is visible already.
    if (next) {
      window.setTimeout(() => rows.current.get(key)
        ?.scrollIntoView({ behavior: "smooth", block: "nearest" }), UNFOLD_MS);
    }
  };

  return (
    <div role="group" aria-label="Mehr zu dieser Antwort"
      className={cn("answer-rows overflow-hidden rounded-xl border border-border bg-card",
        visible.length === 0 && !action && "hidden", onlyNarrow && "breit:hidden print:block")}>
      {/* Each row has its line on top; the first one slides under the frame —
          so it does not matter which rows are hidden. */}
      <div className="-mt-px">
        {blocks.map((b) => {
          const isOpen = open.has(b.key);
          const { icon: Icon, label } = ROWS[b.key];
          return (
            <div key={b.key} data-print={b.print || undefined}
              ref={(el) => { if (el) rows.current.set(b.key, el); else rows.current.delete(b.key); }}
              className={cn(
                // Room for the header above and the composer below.
                "answer-row scroll-mb-60 scroll-mt-24 border-t border-border/70 desk:scroll-mb-4 desk:scroll-mt-4",
                b.empty && !isOpen && "hidden",
                b.narrowOnly && "breit:hidden print:block",
              )}>
              <button type="button" onClick={() => tap(b.key)}
                aria-expanded={isOpen} aria-controls={`${id}-${b.key}`}
                className={cn(ROW_CLASS, "print:hidden")}>
                <Icon className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden />
                <span className="shrink-0 font-medium">{b.label ?? label}</span>
                {/* One line high: a part that does not fit drops out whole. */}
                <span className="h-[1.5em] min-w-0 flex-1 overflow-hidden text-right text-[12px] leading-[1.5] tabular-nums text-muted-foreground">
                  {b.loading
                    ? <Loader2 className="ml-auto mt-0.5 h-3.5 w-3.5 animate-spin" aria-label="wird geladen" />
                    : b.hint}
                </span>
                <ChevronDown aria-hidden
                  className={cn("h-4 w-4 shrink-0 text-muted-foreground transition-transform", isOpen && "rotate-180")} />
              </button>
              <div id={`${id}-${b.key}`} data-offen={isOpen ? "true" : undefined} className="aufklapp answer-row-fold">
                <div className="min-h-0 overflow-hidden">
                  <div className="answer-row-body px-3.5 pb-3.5 pt-1">
                    {b.lazy && !seen.current.has(b.key) ? null : b.render(false)}
                    {isOpen && b.empty && (
                      <p className="text-hinweis text-muted-foreground">Dazu habe ich nichts gefunden.</p>
                    )}
                  </div>
                </div>
              </div>
            </div>
          );
        })}
        {action && <div className="border-t border-border/70 print:hidden">{action}</div>}
      </div>
    </div>
  );
}
