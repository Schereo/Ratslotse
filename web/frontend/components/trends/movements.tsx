"use client";

import { useState } from "react";
import Link from "next/link";
import { ChevronDown, Plus } from "lucide-react";
import { Aufklapp } from "@/components/aufklapp";
import { Card } from "@/components/ui";
import { reportUiEvent } from "@/lib/ui-events";
import { cn, formatDate } from "@/lib/utils";
import { ItemLink } from "./item-link";
import type { Overview } from "./view";

type Topic = Overview["rising"][number];

const COLUMNS = "grid grid-cols-[minmax(0,1fr)_4.5rem_2rem_2.75rem_1rem] items-center gap-x-2 @2xl:grid-cols-[minmax(0,1fr)_9rem_4rem_4rem_1rem] @2xl:gap-x-4";

/** Sessions per half-year since the first one, the running one filled. All
 *  curves of the card share a scale. */
function Curve({ counts, max }: { counts: number[]; max: number }) {
  return (
    <span aria-hidden className="flex h-9 items-end gap-0.5 border-b border-border">
      {counts.map((n, i) => (
        <span key={i} style={{ height: `${(n / max) * 100}%` }}
          className={cn("flex-1 rounded-t-[2px]", i === counts.length - 1 ? "bg-primary" : "bg-primary/30")} />
      ))}
    </span>
  );
}

function Row({ t, max, open, onToggle }: { t: Topic; max: number; open: boolean; onToggle: () => void }) {
  const newest = t.items[0];
  return (
    <li>
      <button type="button" aria-expanded={open} onClick={onToggle} className={cn(COLUMNS, "group w-full py-3 text-left text-sm")}>
        <span className="min-w-0">
          <span className="hyphens-auto font-semibold text-foreground group-hover:text-primary">{t.label}</span>
          {newest && !open && <span className="mt-0.5 hidden truncate text-meta text-muted-foreground @2xl:block">{newest.title}</span>}
        </span>
        <Curve counts={t.counts} max={max} />
        <span className="text-right font-semibold tabular-nums text-foreground"><span className="sr-only">Sitzungen im letzten halben Jahr: </span>{t.now}</span>
        <span className="text-right tabular-nums text-muted-foreground"><span className="sr-only">ein Jahr davor: </span>{t.year_ago}</span>
        <ChevronDown aria-hidden className={cn("h-4 w-4 text-muted-foreground transition-transform duration-fluss", open && "rotate-180")} />
        {newest && !open && <span className="col-span-5 mt-1.5 truncate text-meta text-muted-foreground @2xl:hidden">{newest.title}</span>}
      </button>
      <Aufklapp offen={open}>
        <div className="pb-4">
          <ul className="divide-y divide-border/60">
            {t.items.map((i) => <li key={`${i.ksinr}-${i.item_number}`}><ItemLink item={i} /></li>)}
          </ul>
          <p className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm font-medium">
            <Link href={`/topics?neu=${encodeURIComponent(t.label)}`} className="inline-flex items-center gap-1 text-primary hover:underline">
              <Plus className="h-3.5 w-3.5" aria-hidden />Thema folgen
            </Link>
            <Link href={`/council?tab=decisions&q=${encodeURIComponent(t.label)}`} prefetch={false} className="text-primary hover:underline">
              Beschlüsse dazu
            </Link>
          </p>
        </div>
      </Aufklapp>
    </li>
  );
}

/** Topics that are on the agenda clearly more or less often than usual.
 *  Which ones: `council/trends.py: movement`. */
export function Movements({ data }: { data: Overview }) {
  const [open, setOpen] = useState<string | null>(null);
  const toggle = (label: string) => {
    if (open !== label) reportUiEvent("trend_topic_opened");
    setOpen(open === label ? null : label);
  };
  const all = [...data.rising, ...data.falling];
  if (all.length === 0) return null;
  const max = Math.max(1, ...all.flatMap((t) => t.counts));
  const list = (rows: Topic[]) => rows.map((t) => (
    <Row key={t.label} t={t} max={max} open={open === t.label} onToggle={() => toggle(t.label)} />
  ));
  return (
    <Card className="px-4 pb-1.5 pt-4 sm:px-5 sm:pt-5">
      <h3 className="font-display text-base font-semibold text-foreground">Was gerade zunimmt</h3>
      <p className="mt-0.5 text-sm text-muted-foreground">
        Sitzungen mit dem Thema auf der Tagesordnung, je Halbjahr. „Jetzt“ zählt seit dem {formatDate(data.since)}.
      </p>
      <div aria-hidden className={cn(COLUMNS, "mt-3 items-end border-b border-border/60 pb-2 text-xs text-muted-foreground")}>
        <span>Thema</span>
        <span className="flex justify-between"><span>{data.curve_from}</span><span>heute</span></span>
        <span className="text-right">jetzt</span>
        <span className="text-right">Vorjahr</span>
        <span />
      </div>
      {data.rising.length > 0
        ? <ul className="divide-y divide-border/60">{list(data.rising)}</ul>
        : <p className="py-4 text-sm text-muted-foreground">Gerade steht kein Thema auffällig oft auf der Tagesordnung.</p>}
      {data.falling.length > 0 && (
        <>
          <h4 id="seltener" className="border-y border-border/60 pb-2 pt-5 text-xs font-normal text-muted-foreground">Seltener geworden</h4>
          <ul aria-labelledby="seltener" className="divide-y divide-border/60">{list(data.falling)}</ul>
        </>
      )}
    </Card>
  );
}
