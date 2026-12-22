"use client";

import { useState } from "react";
import Link from "next/link";
import { POLICY_FIELD_LABELS } from "@/components/decision-ui";
import { Card } from "@/components/ui";
import { decisionHref, sitzungHref } from "@/lib/routes";
import { useImBild } from "@/lib/use-im-bild";
import { cn, formatDate } from "@/lib/utils";
import { FieldIcon } from "./field-icon";
import { ItemLink } from "./item-link";
import { YearColumns } from "./year-columns";
import type { Overview } from "./view";

const percent = (part: number, whole: number) => Math.round((100 * part) / whole);

/** How far a field is from the average: a bar from the common line to its
 *  own share. A share of decisions — never who voted how, the minutes do not
 *  say that. */
export function Divided({ data }: { data: Overview }) {
  const [box, inView] = useImBild<HTMLDivElement>();
  const usual = data.votes > 0 ? data.divided / data.votes : 0;
  const top = Math.max(0.5, ...data.fields.map((f) => f.divided / f.votes + 0.04));
  const at = (share: number) => (share / top) * 100;
  return (
    <Card className="p-4 sm:p-6">
      <h3 className="font-display text-base font-semibold text-foreground">Worüber der Rat uneins ist</h3>
      <p className="mt-3 flex items-center gap-4">
        <span className="shrink-0 font-display text-4xl font-bold tabular-nums tracking-tight text-foreground">{percent(data.divided, data.votes)} %</span>
        <span className="text-sm text-muted-foreground">
          der Ratsbeschlüsse seit November {data.votes_since.slice(0, 4)} fielen nicht einstimmig.
        </span>
      </p>
      <div ref={box} className="mt-4 text-sm">
        <ul>
          {data.fields.map((f, i) => {
            const share = f.divided / f.votes;
            const more = share >= usual;
            return (
              <li key={f.field} title={`${f.divided} von ${f.votes} Beschlüssen`} className="grid grid-cols-[9.5rem_minmax(0,1fr)_2.75rem] items-center gap-3">
                <span className="flex items-center gap-2.5 py-1 leading-tight text-foreground">
                  <FieldIcon field={f.field} />{POLICY_FIELD_LABELS[f.field] ?? f.label}
                </span>
                <span aria-hidden className="relative h-full min-h-9">
                  <span className="absolute inset-y-0 border-l border-dashed border-muted-foreground/60" style={{ left: `${at(usual)}%` }} />
                  <span style={{ left: `${at(Math.min(share, usual))}%`, width: `${at(Math.abs(share - usual))}%`, transformOrigin: more ? "0 50%" : "100% 50%", animationDelay: `${i * 40}ms` }}
                    className={cn("absolute top-1/2 -mt-[3px] h-1.5", inView ? "gb-balken-auf" : "opacity-0", more ? "bg-primary" : "bg-primary/35")} />
                  <span style={{ left: `${at(share)}%`, animationDelay: `${200 + i * 40}ms` }}
                    className={cn("absolute top-1/2 -ml-[7px] -mt-[7px] h-3.5 w-3.5 rounded-full border-2 border-card", inView ? "gb-einblenden" : "opacity-0",
                      more ? "bg-primary" : "bg-[color-mix(in_srgb,hsl(var(--primary))_45%,hsl(var(--card)))]")} />
                </span>
                <span className="whitespace-nowrap text-right font-semibold tabular-nums text-foreground">{percent(f.divided, f.votes)} %</span>
              </li>
            );
          })}
        </ul>
        <div aria-hidden className="grid grid-cols-[9.5rem_minmax(0,1fr)_2.75rem] gap-3 text-xs text-muted-foreground">
          <span className="relative col-start-2 mt-1 h-4">
            <span className="absolute -translate-x-1/2 whitespace-nowrap" style={{ left: `${at(usual)}%` }}>alle Beschlüsse</span>
          </span>
        </div>
      </div>
      {data.contested.length > 0 && (
        <>
          <h4 className="mt-5 border-t border-border/60 pt-4 text-sm font-semibold text-foreground">Mit den meisten Gegenstimmen beschlossen</h4>
          <ul className="mt-1 divide-y divide-border/60">
            {data.contested.map((v) => (
              <li key={v.decision_id}>
                <Link href={decisionHref(v.decision_id)} prefetch={false} className="group grid grid-cols-[2.25rem_minmax(0,1fr)] items-baseline gap-3 py-2.5">
                  <span className="text-right font-display text-2xl font-bold leading-none tabular-nums text-foreground"><span className="sr-only">Gegenstimmen: </span>{v.no_votes}</span>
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

/** One dot per contribution, so that the length of a debate can be seen. */
export function LongestDebates({ data }: { data: Overview }) {
  const [box, inView] = useImBild<HTMLOListElement>();
  if (data.debates.length === 0) return null;
  return (
    <Card className="flex flex-col p-4 sm:p-6">
      <h3 className="font-display text-base font-semibold text-foreground">Worüber am meisten gesprochen wurde</h3>
      <p className="mt-0.5 text-sm text-muted-foreground">Wortbeiträge zu einem Punkt in einer Sitzung, letzte zwölf Monate. Ein Kreis je Beitrag.</p>
      <ol ref={box} className="mt-3 flex flex-1 flex-col justify-between divide-y divide-border/60">
        {data.debates.map((d, row) => (
          <li key={`${d.ksinr}-${d.title}`} className="grid grid-cols-[2.25rem_minmax(0,1fr)] gap-3 py-2.5">
            <span className="text-right font-display text-2xl font-bold leading-none tabular-nums text-foreground">{d.contributions}</span>
            <div>
              <span aria-hidden style={{ animationDelay: `${row * 90}ms` }} className={cn("mt-1 flex flex-wrap gap-[3px]", inView ? "gb-einblenden" : "opacity-0")}>
                {Array.from({ length: d.contributions }, (_, i) => <span key={i} className="h-[7px] w-[7px] rounded-full bg-primary" />)}
              </span>
              <ItemLink item={d} />
            </div>
          </li>
        ))}
      </ol>
    </Card>
  );
}

const clock = (minutes: number) => `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, "0")}`;
/** Sessions of one evening beside each other instead of on top. */
const SPREAD = [0, -28, 28, -14, 14];

/** How long the council sits: a dot per session, a line at the median. */
export function Evenings({ data }: { data: Overview }) {
  const [at, setAt] = useState(data.evenings.length - 1);
  const [box, inView] = useImBild<HTMLDivElement>();
  const e = data.evenings[at];
  if (!e) return null;
  const hours = Math.ceil(Math.max(...data.evenings.map((x) => x.longest.minutes)) / 60);
  const y = (minutes: number) => `${(minutes / (hours * 60)) * 100}%`;
  return (
    <Card className="grid gap-x-10 gap-y-5 p-4 sm:p-6 @3xl:grid-cols-[14rem_minmax(0,1fr)]">
      <div className="flex flex-col">
        <h3 className="font-display text-base font-semibold text-foreground">Wie lange der Rat tagt</h3>
        <div aria-live="polite">
          <p className="mt-3 font-display text-4xl font-bold tabular-nums tracking-tight text-foreground">{clock(e.minutes)}</p>
          <p className="mt-1 text-sm text-muted-foreground">
            Stunden dauerte eine Ratssitzung {e.year} im Mittel. Die längste:{" "}
            <Link href={sitzungHref(e.longest.ksinr)} prefetch={false} className="textlink">{formatDate(e.longest.date)}</Link>, {clock(e.longest.minutes)} Stunden.
          </p>
        </div>
        <p aria-hidden className="mt-auto flex flex-wrap gap-x-4 gap-y-1 pt-4 text-xs text-muted-foreground">
          <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-primary/60" />eine Sitzung</span>
          <span className="inline-flex items-center gap-1.5"><span className="h-[3px] w-4 rounded-full bg-primary" />Mittel des Jahres</span>
        </p>
      </div>
      <div ref={box} className="relative pl-7">
        <div aria-hidden className="absolute inset-x-0 top-0 h-52 text-xs tabular-nums text-muted-foreground">
          {Array.from({ length: Math.floor(hours / 2) }, (_, i) => (i + 1) * 2).map((h) => (
            <span key={h} style={{ bottom: y(h * 60) }} className="absolute inset-x-0 border-t border-border/60">
              <span className="absolute left-0 top-0 -translate-y-1/2 bg-card pr-1">{h} h</span>
            </span>
          ))}
        </div>
        <YearColumns years={data.evenings.length} firstYear={data.evenings[0].year} selected={at} onSelect={setAt}
          label="Dauer der Ratssitzungen je Jahr" name={(i) => `${data.evenings[i].year}: im Mittel ${clock(data.evenings[i].minutes)} Stunden`} className="h-52">
          {(i, chosen) => {
            const year = data.evenings[i];
            return (
              <>
                <span aria-hidden className={cn("absolute inset-0 rounded-t-md transition-colors", chosen ? "bg-primary/10" : "group-hover:bg-primary/5")} />
                {year.each.map((n, j) => (
                  <span key={j} aria-hidden style={{ bottom: y(n), left: `calc(50% + ${SPREAD[j % SPREAD.length]}%)`, animationDelay: `${i * 18}ms` }}
                    className={cn("absolute -mb-[3px] h-1.5 w-1.5 -translate-x-1/2 rounded-full transition-colors @3xl:-mb-1 @3xl:h-2 @3xl:w-2", inView ? "gb-einblenden" : "opacity-0",
                      chosen ? "bg-primary" : "bg-primary/35")} />
                ))}
                <span aria-hidden style={{ bottom: y(year.minutes) }}
                  className={cn("absolute inset-x-0 -mb-[1.5px] h-[3px] rounded-full", chosen ? "bg-signal" : "bg-primary")} />
              </>
            );
          }}
        </YearColumns>
      </div>
    </Card>
  );
}
