"use client";

import type { CSSProperties } from "react";
import Link from "next/link";
import { area, curveMonotoneX } from "d3-shape";
import { POLICY_FIELD_LABELS } from "@/components/decision-ui";
import { Card } from "@/components/ui";
import { themaHref } from "@/lib/routes";
import { useImBild } from "@/lib/use-im-bild";
import { cn } from "@/lib/utils";
import { fieldColour } from "./field-icon";
import type { Overview } from "./view";

type Subject = Overview["subjects"][number];
type Edge = { x: number; from: number; to: number };

const ROW = "grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 @2xl:grid-cols-[11rem_minmax(0,1fr)_4.5rem]";
/** How long the twenty years take to pass; all rows at the same pace. */
const PASS = { "--vorhang": "1600ms" } as CSSProperties;
/** Below this many a year the band does not fill its row: once or twice a year
 *  should not look like a big matter. */
const FULL = 8;
const REST = { "--field": "var(--muted-foreground)" } as CSSProperties;

/** The bands of one place, stacked around the middle line. A year stands at the
 *  centre of its column; first and last run on to the edge. */
function bands(layers: Subject["layers"], max: number): { field: string | null; edges: Edge[] }[] {
  const years = layers[0].counts.length;
  const top = Array.from({ length: years }, (_, y) => 50 - (layers.reduce((n, l) => n + l.counts[y], 0) / max) * 50);
  return layers.map(({ field, counts }) => {
    const edges = counts.map((n, y): Edge => {
      const from = top[y];
      top[y] = from + (n / max) * 100;
      return { x: y + 0.5, from, to: top[y] };
    });
    return { field, edges: [{ ...edges[0], x: 0 }, ...edges, { ...edges[years - 1], x: years }] };
  });
}

const shape = area<Edge>().x((e) => e.x).y0((e) => e.from).y1((e) => e.to).curve(curveMonotoneX);

/** Places and projects that keep coming back: a band through twenty years,
 *  coloured by what it was about. Each row has its own scale — the band shows
 *  when a place mattered most, the number on the right how much in total. */
export function Subjects({ data }: { data: Overview }) {
  const [box, inView] = useImBild<HTMLDivElement>();
  if (data.subjects.length === 0) return null;
  const years = data.last_year - data.first_year + 1;
  const inYear = (s: Subject, y: number) => s.layers.reduce((n, l) => n + l.counts[y], 0);
  const named = [...new Set(data.subjects.flatMap((s) => s.layers.map((l) => l.field)))].sort((a, b) => Number(a === null) - Number(b === null));
  return (
    <Card className="p-4 sm:p-6">
      <h3 className="font-display text-base font-semibold text-foreground">Was immer wiederkommt</h3>
      <p className="mt-0.5 text-sm text-muted-foreground">
        Orte und Projekte, zu denen fast jedes Jahr etwas beschlossen oder berichtet wurde. Wo das Band am breitesten ist, ging es am häufigsten darum.
      </p>
      <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
        {named.map((f) => (
          <li key={f ?? ""} className="inline-flex items-center gap-1.5">
            <span aria-hidden style={f ? fieldColour(f) : REST} className={cn("h-2.5 w-2.5 rounded-[3px]", f ? "bg-[hsl(var(--field))]" : "bg-[hsl(var(--field)/0.35)]")} />
            {f ? POLICY_FIELD_LABELS[f] ?? f : "Übriges"}
          </li>
        ))}
      </ul>
      <div ref={box} className="mt-3">
        <ul className="space-y-3 @2xl:space-y-1">
          {data.subjects.map((s) => (
            <li key={s.slug}>
              <Link href={themaHref(s.slug)} prefetch={false} className={cn(ROW, "group rounded-lg text-sm")}>
                <span className="truncate font-semibold text-foreground group-hover:text-primary group-hover:underline">{s.name}</span>
                <span className="text-right text-meta text-muted-foreground @2xl:order-last">{s.total}-mal</span>
                <span className="relative col-span-2 block h-11 @2xl:col-span-1 @2xl:h-12" role="img" aria-label={`in ${s.years} von ${years} Jahren`}>
                  <span className="absolute inset-x-0 top-1/2 h-px bg-border" />
                  <span style={PASS} className={cn("absolute inset-0", inView ? "gb-vorhang" : "opacity-0")}>
                    <svg viewBox={`0 0 ${years} 100`} preserveAspectRatio="none" className="block h-full w-full">
                      {bands(s.layers, Math.max(FULL, ...Array.from({ length: years }, (_, y) => inYear(s, y)))).map((b) => (
                        <path key={b.field ?? ""} d={shape(b.edges) ?? ""} style={b.field ? fieldColour(b.field) : REST}
                          className={b.field ? "fill-[hsl(var(--field))]" : "fill-[hsl(var(--field)/0.35)]"} />
                      ))}
                    </svg>
                  </span>
                  <span className="absolute inset-0 flex">
                    {Array.from({ length: years }, (_, y) => <span key={y} title={`${data.first_year + y}: ${inYear(s, y)}-mal`} className="flex-1" />)}
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
        <div aria-hidden className={cn(ROW, "mt-1 text-xs text-muted-foreground")}>
          <span className="relative col-span-2 h-4 tabular-nums @2xl:col-span-1 @2xl:col-start-2">
            {[0, 5, 10, 15, years - 1].map((y) => (
              <span key={y} style={{ left: `${((y + 0.5) / years) * 100}%` }} className="absolute -translate-x-1/2">{data.first_year + y}</span>
            ))}
          </span>
        </div>
      </div>
    </Card>
  );
}
