"use client";

import type { CSSProperties } from "react";
import { area, curveMonotoneX, line } from "d3-shape";
import { useGlide } from "@/lib/use-glide";
import { cn } from "@/lib/utils";

/** Room above the highest point and below the lowest, in percent. */
const TOP = 16;
const BOTTOM = 4;
/** How long the line takes to run through the years. */
const DRAW = 1100;

type Point = [number, number];

function Shape({ points, width }: { points: Point[]; width: number }) {
  return (
    <svg aria-hidden viewBox="0 0 100 100" preserveAspectRatio="none" className="h-full w-full overflow-visible">
      <path d={area<Point>().x((p) => p[0]).y0(100).y1((p) => p[1]).curve(curveMonotoneX)(points) ?? ""}
        className="fill-[hsl(var(--field)/0.16)]" />
      <path d={line<Point>().x((p) => p[0]).y((p) => p[1]).curve(curveMonotoneX)(points) ?? ""}
        className="fill-none stroke-[hsl(var(--field))]" strokeWidth={width} strokeLinecap="round" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

/** Sessions per half-year as an area. It is drawn from left to right once; with
 *  the next topic it bends into the new shape. The numbers stand at three
 *  points only: now, a year ago and the peak. Line and dots do not stretch
 *  with the box, so the dots and numbers are HTML above the picture. */
export function TopicCurve({ counts, ends, className }: { counts: number[]; ends: string[]; className?: string }) {
  const last = counts.length - 1;
  const max = Math.max(...counts, 4);
  const x = (i: number) => 3 + (i / last) * 94;
  const heights = useGlide(counts.map((n) => 100 - BOTTOM - (n / max) * (100 - TOP - BOTTOM)), true, 0);
  const peak = counts.indexOf(Math.max(...counts));
  const labelled = new Set([last, last - 2, peak]);
  const year = (i: number) => ends[i].slice(0, 4);
  return (
    <figure className={cn("flex flex-col", className)} aria-label={`Sitzungen je Halbjahr seit ${year(0)}: ${counts.join(", ")}`} role="img">
      <div className="relative min-h-44 flex-1 border-b border-border">
        <div className="gb-vorhang absolute inset-0"><Shape points={counts.map((_, i): Point => [x(i), heights[i]])} width={3} /></div>
        {counts.map((n, i) => (
          <span key={i} aria-hidden style={{ left: `${x(i)}%`, top: `${heights[i]}%`, animationDelay: `${(x(i) / 100) * DRAW}ms` }} className="gb-tupfen absolute">
            <span className={cn("absolute block -translate-x-1/2 -translate-y-1/2 rounded-full border-background bg-[hsl(var(--field))]",
              i === last ? "h-[18px] w-[18px] border-[3px]" : "h-2 w-2 border-2")} />
            {labelled.has(i) && (
              <span className={cn("absolute whitespace-nowrap tabular-nums",
                // Coming from above, the line runs through the place over the last dot.
                i === last && n < counts[i - 1] ? "right-4 -translate-y-1/2" : "bottom-3 -translate-x-1/2",
                i === last ? "font-display text-2xl font-bold text-foreground" : "text-xs font-semibold text-muted-foreground")}>{n}</span>
            )}
          </span>
        ))}
      </div>
      <div aria-hidden className="relative mt-1.5 h-4 text-xs tabular-nums text-muted-foreground">
        {ends.map((_, i) => (i === last || year(i) !== year(i + 1)) && (
          <span key={i} style={{ left: `${x(i)}%` }} className="absolute -translate-x-1/2">{i === last ? "heute" : year(i)}</span>
        ))}
      </div>
    </figure>
  );
}

/** The same curve without axis or numbers, for a tile. */
export function MiniCurve({ counts, delay = 0, className }: { counts: number[]; delay?: number; className?: string }) {
  const last = counts.length - 1;
  const max = Math.max(...counts, 6);
  const points = counts.map((n, i): Point => [(i / last) * 100, 92 - (n / max) * 80]);
  return (
    <span aria-hidden className={cn("relative block", className)}>
      <span style={{ "--vorhang": "700ms", "--vorhang-ab": `${delay}ms` } as CSSProperties} className="gb-vorhang block h-full w-full">
        <Shape points={points} width={2} />
      </span>
      <span style={{ top: `${points[last][1]}%`, animationDelay: `${delay + 640}ms` }} className="gb-tupfen absolute right-0 -mr-1 -mt-1 block h-2 w-2 rounded-full bg-[hsl(var(--field))]" />
    </span>
  );
}
