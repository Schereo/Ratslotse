"use client";

// <RankingLinks> — a ranking whose rows lead somewhere (GB-03, the form for
// narrow screens). Name on the left, amount on the right, the bar on its track
// underneath over the full width: that way "Schule, Bildung und Sport" and its
// amount both stay readable at 320 px, where a stacked bar leaves no room for
// either.
//
// The rules of `<RanglisteSchiene>` hold here as well: the track shows where
// zero is, nothing is rated. What is different: the whole row is one target of
// at least 44 px, the colour comes from the page (the ramp of the board), and
// from more than `visible` rows on the rest waits behind a button that says how
// much it hides — count and sum, never "show more" without a number (H4-A).
//
// Nothing here is measured in the browser. The budget pages are delivered with
// their content, so the switch to one line per row (container from 640 px) is
// CSS.

import { type ReactNode, useId, useState } from "react";
import Link from "next/link";
import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

export type RankingRow = {
  key: string;
  label: string;
  /** Exact value — the bar measures this, not the rounded text. */
  value: number;
  /** The finished amount with its unit, rounded once by the page. */
  amount: string;
  color: string;
  /** Where the row leads. A bundled row ("4 kleinere Bereiche") has none. */
  href?: string;
  /** A second line, e.g. the same area in the year compared with. */
  note?: ReactNode;
};

export function RankingLinks({ rows, max, visible = 5, allLabel, restLabel, active, open, onOpenChange, label }: {
  rows: RankingRow[];
  /** End of the track — one scale for everything the reader switches between. */
  max: number;
  visible?: number;
  /** "Alle 13 Bereiche" */
  allLabel: string;
  /** What the button hides, on its right: "der Rest: 113,4 Mio. €". */
  restLabel?: (rest: RankingRow[]) => string;
  /** Key of the row a picture next to the list points at. */
  active?: string | null;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  /** Accessible name of the list. */
  label: string;
}) {
  const id = useId();
  const [own, setOwn] = useState(false);
  const expanded = open ?? own;
  const toggle = () => { setOwn(!expanded); onOpenChange?.(!expanded); };
  const rest = rows.slice(visible);

  const line = (r: RankingRow) => (
    <>
      <span className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1.5 @xl/ranking:grid-cols-[minmax(0,15rem)_minmax(0,1fr)_7rem]">
        <span className={cn("min-w-0 text-[14px] leading-snug text-foreground [overflow-wrap:anywhere]",
          r.href && "group-hover:underline group-hover:decoration-dotted group-hover:underline-offset-4")}>
          {r.label}
        </span>
        <span className="whitespace-nowrap text-right text-[14px] font-semibold tabular-nums @xl/ranking:order-last">
          {r.amount}
        </span>
        <span aria-hidden className="col-span-2 block h-1.5 overflow-hidden rounded-full bg-foreground/10 @xl/ranking:col-span-1">
          <span className="gb-lage block h-full rounded-full"
            style={{ width: `${Math.max(Math.min((r.value / max) * 100, 100), 0.8)}%`, background: r.color }} />
        </span>
      </span>
      {r.note && <span className="mt-1 block text-[12px] leading-snug text-muted-foreground tabular-nums">{r.note}</span>}
    </>
  );

  return (
    <div className="@container/ranking">
      <ul id={id} aria-label={label} className="-mx-2">
        {rows.map((r, i) => {
          const cls = cn(
            "group block min-h-11 rounded-lg px-2 py-2 transition-[opacity,background-color]",
            active === r.key && "bg-card ring-1 ring-signal",
            active != null && active !== r.key && "opacity-50",
          );
          return (
            // `hidden` instead of leaving them out: the rows are part of the
            // delivered page, and the browser's search finds every area.
            <li key={r.key} hidden={i >= visible && !expanded}>
              {r.href
                ? <Link href={r.href} className={cn(cls, "hover:bg-card/60 active:bg-card")}>{line(r)}</Link>
                : <span className={cls}>{line(r)}</span>}
            </li>
          );
        })}
      </ul>
      {rest.length > 0 && (
        <button type="button" onClick={toggle} aria-expanded={expanded} aria-controls={id}
          className="mt-1 flex min-h-11 w-full items-center justify-between gap-3 border-t border-border pt-1 text-left text-[13px] font-semibold text-primary">
          <span className="inline-flex items-center gap-1.5">
            {expanded ? `Nur die ersten ${visible}` : allLabel}
            <ChevronDown aria-hidden className={cn("h-4 w-4 transition-transform motion-reduce:transition-none", expanded && "rotate-180")} />
          </span>
          {!expanded && restLabel && (
            <span className="text-right text-[12px] font-normal text-muted-foreground tabular-nums">{restLabel(rest)}</span>
          )}
        </button>
      )}
    </div>
  );
}
