import { area, curveMonotoneX, line } from "d3-shape";
import { cn } from "@/lib/utils";

/** Room above the highest point and below the lowest, in percent. */
const TOP = 16;
const BOTTOM = 4;

/** Sessions per half-year as an area. The numbers stand at three points only:
 *  now, a year ago and the peak. The picture stretches with its box; line and
 *  dots do not, so the dots and numbers are HTML above it. */
export function TopicCurve({ counts, ends, className }: { counts: number[]; ends: string[]; className?: string }) {
  const last = counts.length - 1;
  const max = Math.max(...counts, 4);
  const x = (i: number) => 3 + (i / last) * 94;
  const y = (n: number) => 100 - BOTTOM - (n / max) * (100 - TOP - BOTTOM);
  const points = counts.map((n, i): [number, number] => [x(i), y(n)]);
  const peak = counts.indexOf(Math.max(...counts));
  const labelled = new Set([last, last - 2, peak]);
  const year = (i: number) => ends[i].slice(0, 4);
  return (
    <figure className={cn("flex flex-col", className)} aria-label={`Sitzungen je Halbjahr seit ${year(0)}: ${counts.join(", ")}`} role="img">
      <div className="relative min-h-44 flex-1 border-b border-border">
        <svg aria-hidden viewBox="0 0 100 100" preserveAspectRatio="none" className="gb-saeule-auf absolute inset-0 h-full w-full overflow-visible">
          <path d={area<[number, number]>().x((p) => p[0]).y0(100).y1((p) => p[1]).curve(curveMonotoneX)(points) ?? ""}
            className="fill-primary/15" />
          <path d={line<[number, number]>().x((p) => p[0]).y((p) => p[1]).curve(curveMonotoneX)(points) ?? ""}
            className="fill-none stroke-primary" strokeWidth={2.5} strokeLinecap="round" vectorEffect="non-scaling-stroke" />
        </svg>
        {counts.map((n, i) => (
          <span key={i} aria-hidden style={{ left: `${x(i)}%`, top: `${y(n)}%` }} className="gb-einblenden absolute [animation-delay:320ms]">
            <span className={cn("absolute block -translate-x-1/2 -translate-y-1/2 rounded-full",
              i === last ? "h-4 w-4 border-[3px] border-background bg-signal" : "h-2 w-2 border-2 border-background bg-primary")} />
            {labelled.has(i) && (
              <span className={cn("absolute whitespace-nowrap tabular-nums",
                // Coming from above, the line runs through the place over the last dot.
                i === last && n < counts[i - 1] ? "right-3.5 -translate-y-1/2" : "bottom-2.5 -translate-x-1/2",
                i === last ? "font-display text-xl font-bold text-foreground" : "text-xs font-semibold text-muted-foreground")}>{n}</span>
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
export function MiniCurve({ counts, className }: { counts: number[]; className?: string }) {
  const last = counts.length - 1;
  const max = Math.max(...counts, 6);
  const points = counts.map((n, i): [number, number] => [(i / last) * 100, 92 - (n / max) * 80]);
  return (
    <span aria-hidden className={cn("relative block", className)}>
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="h-full w-full overflow-visible">
        <path d={area<[number, number]>().x((p) => p[0]).y0(100).y1((p) => p[1]).curve(curveMonotoneX)(points) ?? ""} className="fill-primary/15" />
        <path d={line<[number, number]>().x((p) => p[0]).y((p) => p[1]).curve(curveMonotoneX)(points) ?? ""}
          className="fill-none stroke-primary" strokeWidth={1.75} strokeLinecap="round" vectorEffect="non-scaling-stroke" />
      </svg>
      <span style={{ top: `${points[last][1]}%` }} className="absolute right-0 block h-2 w-2 -translate-y-1/2 translate-x-1/2 rounded-full bg-signal" />
    </span>
  );
}
