"use client";

import { useState, type CSSProperties } from "react";
import Link from "next/link";
import { area, curveMonotoneX } from "d3-shape";
import { POLICY_FIELD_LABELS } from "@/components/decision-ui";
import { Card } from "@/components/ui";
import { decisionHref, themaHref } from "@/lib/routes";
import { useImBild } from "@/lib/use-im-bild";
import { cn, formatDate } from "@/lib/utils";
import { fieldColour } from "./field-icon";
import { ReadCard, useReading, type Read } from "./reading";
import type { Overview } from "./view";

type Subject = Overview["subjects"][number];
type Edge = { x: number; from: number; to: number };

const ROW = "grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 @2xl:grid-cols-[11rem_minmax(0,1fr)_4.5rem]";
/** How long the twenty years take to pass; all rows at the same pace. */
const PASS = { "--vorhang": "1600ms" } as CSSProperties;
/** Below this many a year the band does not fill its row: once or twice a year
 *  should not look like a big matter. */
const FULL = 8;
const colour = (field: string | null) => (field ? fieldColour(field) : { "--field": "var(--muted-foreground)" } as CSSProperties);
const fieldName = (field: string | null) => (field ? POLICY_FIELD_LABELS[field] ?? field : "Übriges");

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

/** One place. The band is read year by year; the number at the end counts what
 *  is being looked at — the year, the field, or everything. */
function Row({ s, firstYear, inView, year, read, locked, onRead, field }: {
  s: Subject;
  firstYear: number;
  inView: boolean;
  /** The year being read, in whichever row. */
  year: number | null;
  /** The reading, if it is in this row: then the card hangs here. */
  read: Read | null;
  /** Another row is held. */
  locked: boolean;
  onRead: (read: Read | null) => void;
  /** The field picked out in the legend; `undefined`: all. */
  field: string | null | undefined;
}) {
  const years = s.examples.length;
  const layers = field === undefined ? s.layers : s.layers.filter((l) => l.field === field);
  const inYear = (y: number) => layers.reduce((n, l) => n + l.counts[y], 0);
  const all = Array.from({ length: years }, (_, y) => s.layers.reduce((n, l) => n + l.counts[y], 0));
  const shown = year !== null ? inYear(year) : field === undefined ? s.total : layers.reduce((n, l) => n + l.counts.reduce((a, b) => a + b, 0), 0);
  const example = year === null ? null : s.examples[year];
  const parts = (y: number) => s.layers.filter((l) => l.counts[y] > 0);
  const { box, slider } = useReading({
    count: years, read, onRead, locked, label: `${s.name}, Jahr für Jahr`,
    name: (y) => [`${firstYear + y}: ${all[y]}-mal`, ...parts(y).map((l) => `${l.counts[y]} ${fieldName(l.field)}`), s.examples[y]?.title].filter(Boolean).join(", "),
  });
  return (
    <li className={cn(ROW, "text-sm")}>
      <Link href={themaHref(s.slug)} prefetch={false} className="truncate py-1 font-semibold text-foreground hover:text-primary hover:underline">{s.name}</Link>
      <span className={cn("text-right tabular-nums @2xl:order-last", year !== null && shown > 0 ? "font-semibold text-foreground" : "text-meta text-muted-foreground")}>{shown}-mal</span>
      <div {...box} className="relative col-span-2 h-11 @2xl:col-span-1 @2xl:h-12">
        <div {...slider} className={cn("absolute inset-0 touch-pan-y", example ? "cursor-pointer" : "cursor-crosshair")}>
          <span className="absolute inset-x-0 top-1/2 h-px bg-border" />
          <span style={PASS} className={cn("absolute inset-0", inView ? "gb-vorhang" : "opacity-0")}>
            <svg aria-hidden viewBox={`0 0 ${years} 100`} preserveAspectRatio="none" className="block h-full w-full">
              {bands(s.layers, Math.max(FULL, ...all)).map((b) => (
                <path key={b.field ?? ""} d={shape(b.edges) ?? ""} style={colour(b.field)}
                  className={cn("transition-opacity duration-fluss", b.field ? "fill-[hsl(var(--field))]" : "fill-[hsl(var(--field)/0.35)]",
                    field !== undefined && field !== b.field && "opacity-15")} />
              ))}
            </svg>
          </span>
          {year !== null && (
            <span aria-hidden style={{ left: `${((year + 0.5) / years) * 100}%` }}
              className={cn("absolute -inset-y-0.5 w-px transition-[left] duration-tipp ease-out-strong", read ? "bg-foreground" : "bg-foreground/30")} />
          )}
        </div>
        {read && year !== null && (
          <ReadCard x={((year + 0.5) / years) * 100} top={0} tall={100} live={read.held} hold head={`${firstYear + year}: ${all[year]}-mal`}
            note={parts(year).map((l) => (
              <span key={l.field ?? ""} style={colour(l.field)} className="flex items-center gap-1.5">
                <span className={cn("h-2 w-2 shrink-0 rounded-[2px]", l.field ? "bg-[hsl(var(--field))]" : "bg-[hsl(var(--field)/0.35)]")} />
                <span className="tabular-nums">{l.counts[year]}</span>{fieldName(l.field)}
              </span>
            ))}
            examples={example ? [{ title: example.title, when: formatDate(example.date), href: decisionHref(example.decision_id) }] : undefined} />
        )}
      </div>
    </li>
  );
}

/** Places and projects that keep coming back: a band through twenty years,
 *  coloured by what it was about. Each row has its own scale — the band shows
 *  when a place mattered most, the number on the right how much in total. */
export function Subjects({ data }: { data: Overview }) {
  const [box, inView] = useImBild<HTMLDivElement>();
  const [read, setRead] = useState<(Read & { slug: string }) | null>(null);
  // Legend: passing over it picks out a field for the moment, a tap keeps it.
  const [kept, setKept] = useState<string | null | undefined>();
  const [over, setOver] = useState<string | null | undefined>();
  if (data.subjects.length === 0) return null;
  const years = data.last_year - data.first_year + 1;
  const named = [...new Set(data.subjects.flatMap((s) => s.layers.map((l) => l.field)))].sort((a, b) => Number(a === null) - Number(b === null));
  const year = read?.at ?? null;
  const field = over !== undefined ? over : kept;
  return (
    <Card className="p-4 sm:p-6">
      <h3 className="font-display text-base font-semibold text-foreground">Was immer wiederkommt</h3>
      <p className="mt-0.5 text-sm text-muted-foreground">
        Orte und Projekte, zu denen fast jedes Jahr etwas beschlossen oder berichtet wurde. Wo das Band am breitesten ist, ging es am häufigsten darum.
      </p>
      <div role="group" aria-label="Themenfeld hervorheben" className="-mx-2 mt-2 flex flex-wrap" onPointerLeave={() => setOver(undefined)}>
        {named.map((f) => (
          <button key={f ?? ""} type="button" aria-pressed={kept === f} onClick={() => { setKept(kept === f ? undefined : f); setOver(undefined); }}
            onPointerEnter={(e) => { if (e.pointerType === "mouse") setOver(f); }}
            className={cn("inline-flex min-h-7 items-center gap-1.5 rounded-md px-2 text-xs transition-[opacity,background-color] duration-fluss",
              field === f ? "bg-muted text-foreground" : "text-muted-foreground", field !== undefined && field !== f && "opacity-60")}>
            <span aria-hidden style={colour(f)} className={cn("h-2.5 w-2.5 rounded-[3px]", f ? "bg-[hsl(var(--field))]" : "bg-[hsl(var(--field)/0.35)]")} />
            {fieldName(f)}
          </button>
        ))}
      </div>
      <div ref={box} className="mt-2">
        <ul className="space-y-3 @2xl:space-y-1">
          {data.subjects.map((s) => (
            <Row key={s.slug} s={s} firstYear={data.first_year} inView={inView} year={year} read={read?.slug === s.slug ? read : null} locked={!!read?.held && read.slug !== s.slug} field={field}
              onRead={(r) => setRead(r && { slug: s.slug, ...r })} />
          ))}
        </ul>
        <div aria-hidden className={cn(ROW, "mt-1 text-xs text-muted-foreground")}>
          <span className="relative col-span-2 h-4 tabular-nums @2xl:col-span-1 @2xl:col-start-2">
            {[...new Set([0, 5, 10, 15, years - 1, ...(year === null ? [] : [year])])].map((y) => (year === null || y === year || Math.abs(y - year) > 2) && (
              <span key={y} style={{ left: `${((y + 0.5) / years) * 100}%` }} className={cn("absolute -translate-x-1/2", y === year && "font-semibold text-foreground")}>{data.first_year + y}</span>
            ))}
          </span>
        </div>
      </div>
    </Card>
  );
}
