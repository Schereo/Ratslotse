"use client";

import { useState } from "react";
import Link from "next/link";
import { POLICY_FIELD_LABELS } from "@/components/decision-ui";
import { Card } from "@/components/ui";
import { decisionHref, sitzungHref } from "@/lib/routes";
import { formatDate } from "@/lib/utils";
import { ItemLink } from "./item-link";
import { YearBars } from "./year-bars";
import type { Overview } from "./view";

/** The bars run to this share; the highest field stays below it. */
const SCALE = 0.5;
const percent = (part: number, whole: number) => Math.round((100 * part) / whole);

/** How often the council does not vote unanimously, by policy field. A share of
 *  decisions — never who voted how, the minutes do not say that. */
export function Divided({ data }: { data: Overview }) {
  const usual = data.votes > 0 ? data.divided / data.votes : 0;
  const top = Math.max(SCALE, ...data.fields.map((f) => f.divided / f.votes));
  return (
    <Card className="p-4 sm:p-5">
      <h3 className="font-display text-base font-semibold text-foreground">Worüber der Rat uneins ist</h3>
      <p className="mt-0.5 text-sm text-muted-foreground">
        Anteil der Ratsbeschlüsse seit November {data.votes_since.slice(0, 4)}, die nicht einstimmig fielen.
      </p>
      <div className="mt-4 text-sm">
        <div aria-hidden className="grid grid-cols-[8.5rem_minmax(0,1fr)_3rem] gap-3">
          <span className="relative col-start-2 h-5 text-xs text-muted-foreground">
            <span className="absolute -translate-x-1/2 whitespace-nowrap" style={{ left: `${(usual / top) * 100}%` }}>
              alle: {percent(data.divided, data.votes)} %
            </span>
          </span>
        </div>
        <ul>
          {data.fields.map((f) => (
            <li key={f.field} title={`${f.divided} von ${f.votes} Beschlüssen`} className="grid grid-cols-[8.5rem_minmax(0,1fr)_3rem] items-center gap-3">
              <span className="py-1 leading-tight text-foreground">{POLICY_FIELD_LABELS[f.field] ?? f.label}</span>
              <span aria-hidden className="relative flex h-full min-h-8 items-center">
                <span className="block h-2 rounded-r-full bg-primary" style={{ width: `${(f.divided / f.votes / top) * 100}%` }} />
                <span className="absolute inset-y-0 border-l border-dashed border-muted-foreground/50" style={{ left: `${(usual / top) * 100}%` }} />
              </span>
              <span className="whitespace-nowrap text-right font-semibold tabular-nums text-foreground">{percent(f.divided, f.votes)} %</span>
            </li>
          ))}
        </ul>
      </div>
      {data.contested.length > 0 && (
        <>
          <h4 className="mt-5 text-sm font-semibold text-foreground">Mit den meisten Gegenstimmen beschlossen</h4>
          <ul className="mt-1 divide-y divide-border/60">
            {data.contested.map((v) => (
              <li key={v.decision_id}>
                <Link href={decisionHref(v.decision_id)} prefetch={false} className="group grid grid-cols-[2rem_minmax(0,1fr)] items-baseline gap-3 py-2">
                  <span className="text-right font-display text-lg font-semibold tabular-nums text-foreground"><span className="sr-only">Gegenstimmen: </span>{v.no_votes}</span>
                  <span>
                    <span className="block text-sm leading-snug text-foreground group-hover:text-primary group-hover:underline">{v.title}</span>
                    <span className="mt-0.5 block text-meta text-muted-foreground">{formatDate(v.date)}</span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </Card>
  );
}

export function LongestDebates({ data }: { data: Overview }) {
  if (data.debates.length === 0) return null;
  return (
    <Card className="p-4 sm:p-5">
      <h3 className="font-display text-base font-semibold text-foreground">Worüber am meisten gesprochen wurde</h3>
      <p className="mt-0.5 text-sm text-muted-foreground">Wortbeiträge zu einem Punkt in einer Sitzung, letzte zwölf Monate.</p>
      <ol className="mt-2 divide-y divide-border/60">
        {data.debates.map((d) => (
          <li key={`${d.ksinr}-${d.title}`} className="grid grid-cols-[2rem_minmax(0,1fr)] items-baseline gap-3">
            <span className="text-right font-display text-lg font-semibold tabular-nums text-foreground">{d.contributions}</span>
            <ItemLink item={d} />
          </li>
        ))}
      </ol>
    </Card>
  );
}

const clock = (minutes: number) => `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, "0")}`;

/** How long the council sits: the median of a year, and its longest evening. */
export function Evenings({ data }: { data: Overview }) {
  const [at, setAt] = useState(data.evenings.length - 1);
  const e = data.evenings[at];
  if (!e) return null;
  return (
    <Card className="p-4 sm:p-5">
      <h3 className="font-display text-base font-semibold text-foreground">Wie lange der Rat tagt</h3>
      <p className="mt-0.5 text-sm text-muted-foreground">Mittlere Dauer einer Ratssitzung in Stunden, laut Protokoll.</p>
      <YearBars values={data.evenings.map((x) => x.minutes)} firstYear={data.evenings[0].year} selected={at} onSelect={setAt}
        format={clock} unit="Stunden" className="mt-3" />
      <p className="mt-3 text-sm text-foreground" aria-live="polite">
        Längste Sitzung {e.year}:{" "}
        <Link href={sitzungHref(e.longest.ksinr)} prefetch={false} className="text-primary hover:underline">{formatDate(e.longest.date)}</Link>,{" "}
        {clock(e.longest.minutes)} Stunden
      </p>
    </Card>
  );
}
