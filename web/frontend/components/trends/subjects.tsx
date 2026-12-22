"use client";

import Link from "next/link";
import { Card } from "@/components/ui";
import { themaHref } from "@/lib/routes";
import { useImBild } from "@/lib/use-im-bild";
import { cn } from "@/lib/utils";
import type { Overview } from "./view";

const ROW = "grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 @2xl:grid-cols-[11rem_minmax(0,1fr)_6.5rem]";
const LEGEND = [1, 5, 10, 20];
/** Diameter of the busiest year in px. On a phone neighbours overlap; the
 *  ring in the colour of the card keeps them apart. */
const LARGEST = 26;
const CIRCLE = "block shrink-0 rounded-full bg-[color-mix(in_srgb,hsl(var(--primary))_78%,hsl(var(--card)))]";

/** Places and projects that keep coming back: a line of twenty years, a circle
 *  per year. Its area is the number of sessions. */
export function Subjects({ data }: { data: Overview }) {
  const [box, inView] = useImBild<HTMLDivElement>();
  if (data.subjects.length === 0) return null;
  const years = data.last_year - data.first_year + 1;
  const max = Math.max(...data.subjects.flatMap((s) => s.sessions));
  const size = (n: number) => { const d = Math.max(Math.sqrt(n / max) * LARGEST, 6); return { width: d, height: d }; };
  return (
    <Card className="p-4 sm:p-6">
      <h3 className="font-display text-base font-semibold text-foreground">Was immer wiederkommt</h3>
      <p className="mt-0.5 text-sm text-muted-foreground">Orte und Projekte, zu denen fast jedes Jahr etwas beschlossen oder berichtet wurde.</p>
      <div ref={box} className="mt-4">
        <ul className="space-y-3 @2xl:space-y-0">
          {data.subjects.map((s, row) => (
            <li key={s.slug}>
              <Link href={themaHref(s.slug)} prefetch={false} className={cn(ROW, "group rounded-lg text-sm")}>
                <span className="truncate font-semibold text-foreground group-hover:text-primary group-hover:underline">{s.name}</span>
                <span className="text-right text-meta tabular-nums text-muted-foreground @2xl:order-last">{s.total} Sitzungen</span>
                <span className="relative col-span-2 flex h-7 items-center @2xl:col-span-1 @2xl:h-9" role="img" aria-label={`in ${s.years} von ${years} Jahren`}>
                  <span className="absolute inset-x-0 top-1/2 h-px bg-border" />
                  {s.sessions.map((n, i) => (
                    <span key={i} title={`${data.first_year + i}: ${n === 1 ? "1 Sitzung" : `${n} Sitzungen`}`} className="relative flex h-full min-w-0 flex-1 items-center justify-center">
                      {n > 0 && (
                        <span style={{ ...size(n), animationDelay: `${row * 40 + i * 12}ms` }}
                          className={cn(CIRCLE, "ring-1 ring-card transition-colors group-hover:bg-primary", inView ? "gb-auf" : "opacity-0")} />
                      )}
                    </span>
                  ))}
                </span>
              </Link>
            </li>
          ))}
        </ul>
        <div aria-hidden className={cn(ROW, "text-xs text-muted-foreground")}>
          <span className="col-span-2 flex justify-between tabular-nums @2xl:col-span-1 @2xl:col-start-2">
            <span>{data.first_year}</span><span>{data.last_year}</span>
          </span>
        </div>
      </div>
      <p className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span>Sitzungen im Jahr:</span>
        {LEGEND.filter((n) => n <= max).map((n) => (
          <span key={n} className="inline-flex items-center gap-1.5">
            <span aria-hidden style={size(n)} className={CIRCLE} />{n}
          </span>
        ))}
      </p>
    </Card>
  );
}
