"use client";

import Link from "next/link";
import { Card } from "@/components/ui";
import { themaHref } from "@/lib/routes";
import { cn } from "@/lib/utils";
import type { Overview } from "./view";

/** Four steps of one colour, from `from` sessions a year on. */
const STEPS = [
  { from: 10, tone: "bg-primary", label: "ab 10" },
  { from: 5, tone: "bg-primary/70", label: "5–9" },
  { from: 2, tone: "bg-primary/40", label: "2–4" },
  { from: 1, tone: "bg-primary/20", label: "1" },
] as const;
const tone = (n: number) => STEPS.find((s) => n >= s.from)?.tone ?? "bg-muted/60";

const ROW = "grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1.5 @2xl:grid-cols-[11rem_minmax(0,1fr)_6.5rem]";

/** Places and projects that keep coming back, one cell per year. */
export function Subjects({ data }: { data: Overview }) {
  if (data.subjects.length === 0) return null;
  const years = data.last_year - data.first_year + 1;
  return (
    <Card className="p-4 sm:p-5">
      <h3 className="font-display text-base font-semibold text-foreground">Was immer wiederkommt</h3>
      <p className="mt-0.5 text-sm text-muted-foreground">Orte und Projekte, zu denen fast jedes Jahr etwas beschlossen oder berichtet wurde.</p>
      <ul className="mt-4 space-y-3 @2xl:space-y-1">
        {data.subjects.map((s) => (
          <li key={s.slug}>
            <Link href={themaHref(s.slug)} prefetch={false} className={cn(ROW, "group text-sm")}>
              <span className="truncate font-medium text-foreground group-hover:text-primary group-hover:underline">{s.name}</span>
              <span className="text-right text-meta tabular-nums text-muted-foreground @2xl:order-last">{s.total} Sitzungen</span>
              <span className="col-span-2 flex h-6 gap-0.5 @2xl:col-span-1" role="img" aria-label={`in ${s.years} von ${years} Jahren`}>
                {s.sessions.map((n, i) => (
                  <span key={i} title={`${data.first_year + i}: ${n === 1 ? "1 Sitzung" : `${n} Sitzungen`}`} className={cn("flex-1 rounded-[3px]", tone(n))} />
                ))}
              </span>
            </Link>
          </li>
        ))}
      </ul>
      <div className={cn(ROW, "mt-1.5 text-xs text-muted-foreground")}>
        <span className="col-span-2 flex justify-between tabular-nums @2xl:col-span-1 @2xl:col-start-2">
          <span>{data.first_year}</span><span>{data.last_year}</span>
        </span>
      </div>
      <p className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span>Sitzungen im Jahr:</span>
        {[...STEPS].reverse().map((s) => (
          <span key={s.label} className="inline-flex items-center gap-1.5"><span aria-hidden className={cn("h-3 w-3 rounded-[3px]", s.tone)} />{s.label}</span>
        ))}
      </p>
    </Card>
  );
}
