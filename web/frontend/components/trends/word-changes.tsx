"use client";

import { useState } from "react";
import { area, curveMonotoneX, line } from "d3-shape";
import { ArrowRight } from "lucide-react";
import { Card } from "@/components/ui";
import { useImBild } from "@/lib/use-im-bild";
import { cn } from "@/lib/utils";
import { CHANGE_CHART, CHANGES, Head } from "./frame";
import { useReading, type Read } from "./reading";
import type { Overview } from "./view";

type Change = Overview["word_changes"][number];

const TOP = 8;
/** Years whose names would run into each other on the axis. */
const NEAR = 3;

/** One pair: the old word as a grey line, the new one in blue with its area. The
 *  dot stands where it went ahead for good. */
function Pair({ c, first, inView, delay, read, locked, year, onRead }: {
  c: Change; first: number; inView: boolean; delay: number;
  read: Read | null; locked: boolean;
  /** The year being read, in whichever chart. */
  year: number | null;
  onRead: (read: Read | null) => void;
}) {
  const last = c.after_counts.length - 1;
  const max = Math.max(...c.before_counts, ...c.after_counts, 1);
  const x = (i: number) => 1.5 + (i / last) * 97;
  const y = (n: number) => 98 - (n / max) * (98 - TOP);
  const since = c.since === null ? null : c.since - first;
  const at = (i: number) => `${first + i}: ${c.before} ${c.before_counts[i]}, ${c.after} ${c.after_counts[i]}`;
  const { box, slider } = useReading({
    count: last + 1, read, onRead, locked, place: x, name: at,
    label: `${c.before} und ${c.after}: Protokolle je Jahr${c.since ? `, ${c.after} seit ${c.since} häufiger` : ""}`,
  });
  const path = (counts: number[]) => line<number>().x((_, i) => x(i)).y(y).curve(curveMonotoneX)(counts) ?? "";
  const dot = (i: number, counts: number[], look: string) => (
    <span aria-hidden style={{ left: `${x(i)}%`, top: `${y(counts[i])}%` }}
      className={cn("absolute block h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-card transition-[left,top] duration-tipp ease-out-strong", look)} />
  );
  const shown = year ?? since;
  return (
    <figure>
      <figcaption className="flex flex-wrap items-center gap-x-1.5 font-display text-[15px] font-semibold leading-snug">
        <span className="text-muted-foreground">{c.before}</span>
        <ArrowRight aria-hidden className="h-3.5 w-3.5 text-muted-foreground" />
        <span className="text-primary">{c.after}</span>
      </figcaption>
      <p aria-hidden className="mt-0.5 truncate text-meta tabular-nums text-muted-foreground">
        {year !== null
          ? <>{first + year}: <span className="font-semibold text-foreground">{c.before_counts[year]}</span> zu <span className="font-semibold text-primary">{c.after_counts[year]}</span> Protokolle</>
          : c.since && <>seit {c.since} häufiger</>}
      </p>
      <div {...box} className="mt-2 border-b border-border">
        <div {...slider} className={cn(CHANGE_CHART, "relative cursor-crosshair touch-pan-y")}>
          {year !== null && <span aria-hidden style={{ left: `${x(year)}%` }} className={cn("absolute inset-y-0 w-px transition-[left] duration-tipp ease-out-strong", read ? "bg-foreground/60" : "bg-foreground/25")} />}
          <div style={{ animationDelay: `${delay}ms` }} className={cn("absolute inset-0", inView ? "gb-vorhang" : "opacity-0")}>
            <svg aria-hidden viewBox="0 0 100 100" preserveAspectRatio="none" className="h-full w-full">
              <path d={area<number>().x((_, i) => x(i)).y0(100).y1(y).curve(curveMonotoneX)(c.after_counts) ?? ""} className="fill-primary/10" />
              <path d={path(c.before_counts)} strokeWidth={2} vectorEffect="non-scaling-stroke" strokeLinecap="round" className="fill-none stroke-muted-foreground/60" />
              <path d={path(c.after_counts)} strokeWidth={2.75} vectorEffect="non-scaling-stroke" strokeLinecap="round" className="fill-none stroke-primary" />
            </svg>
          </div>
          {inView && year !== null && dot(year, c.before_counts, "bg-muted-foreground")}
          {inView && shown !== null && dot(shown, c.after_counts, "bg-primary")}
        </div>
      </div>
      <div aria-hidden className="relative mt-1 h-4 text-xs tabular-nums text-muted-foreground">
        {[...new Set([0, last, ...(shown === null ? [] : [shown])])].map((i) => (i === shown || shown === null || Math.abs(i - shown) >= NEAR) && (
          <span key={i} style={{ left: `${x(i)}%`, transform: `translateX(-${x(i)}%)` }} className={cn("absolute", i === shown && "font-semibold text-foreground")}>{first + i}</span>
        ))}
      </div>
    </figure>
  );
}

/** Two words for much the same thing: how one took the place of the other in the
 *  minutes. A year read in one chart is read in all of them. */
export function WordChanges({ data }: { data: Overview }) {
  const [box, inView] = useImBild<HTMLDivElement>();
  const [read, setRead] = useState<(Read & { of: string }) | null>(null);
  return (
    <Card className="p-4 sm:p-6">
      <Head of="wordChanges" />
      <div ref={box} className={CHANGES}>
        {data.word_changes.map((c, i) => (
          <Pair key={c.after} c={c} first={data.first_year} inView={inView} delay={i * 90} year={read?.at ?? null}
            read={read?.of === c.after ? read : null} locked={!!read?.held && read.of !== c.after} onRead={(r) => setRead(r && { of: c.after, ...r })} />
        ))}
      </div>
    </Card>
  );
}
