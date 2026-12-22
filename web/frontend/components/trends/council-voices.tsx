"use client";

import { useState, type CSSProperties } from "react";
import Link from "next/link";
import { POLICY_FIELD_LABELS } from "@/components/decision-ui";
import { Card } from "@/components/ui";
import { decisionHref, sitzungHref } from "@/lib/routes";
import { useGlide } from "@/lib/use-glide";
import { useImBild } from "@/lib/use-im-bild";
import { cn, formatDate } from "@/lib/utils";
import { FieldIcon, fieldColour } from "./field-icon";
import { ItemLink } from "./item-link";
import { YearColumns } from "./year-columns";
import type { Overview } from "./view";

const percent = (part: number, whole: number) => Math.round((100 * part) / whole);

/** How far a field is from the average: a bar that runs from the common line to
 *  its own share. A share of decisions — never who voted how, the minutes do
 *  not say that. */
export function Divided({ data }: { data: Overview }) {
  const [box, inView] = useImBild<HTMLDivElement>();
  const usual = data.votes > 0 ? data.divided / data.votes : 0;
  const top = Math.max(0.5, ...data.fields.map((f) => f.divided / f.votes + 0.04));
  const at = (share: number) => (share / top) * 100;
  const shares = data.fields.map((f) => percent(f.divided, f.votes));
  const total = percent(data.divided, data.votes);
  const [counted, ...rows] = useGlide([total, ...shares], inView);
  return (
    <Card className="p-4 sm:p-6">
      <h3 className="font-display text-base font-semibold text-foreground">Worüber der Rat uneins ist</h3>
      <p className="mt-3 flex items-center gap-4">
        <span className="shrink-0 font-display text-4xl font-bold tabular-nums tracking-tight text-foreground">
          <span aria-hidden>{Math.round(counted)} %</span><span className="sr-only">{total} %</span>
        </span>
        <span className="text-sm text-muted-foreground">
          der Ratsbeschlüsse seit November {data.votes_since.slice(0, 4)} fielen nicht einstimmig.
        </span>
      </p>
      <div ref={box} className="relative mt-4 text-sm">
        <ul>
          {data.fields.map((f, i) => {
            const share = f.divided / f.votes;
            const more = share >= usual;
            return (
              <li key={f.field} style={fieldColour(f.field)} title={`${f.divided} von ${f.votes} Beschlüssen`}
                className="grid grid-cols-[9.5rem_minmax(0,1fr)_2.75rem] items-center gap-3">
                <span className="flex items-center gap-2.5 py-1 leading-tight text-foreground">
                  <FieldIcon field={f.field} />{POLICY_FIELD_LABELS[f.field] ?? f.label}
                </span>
                <span aria-hidden className="relative h-full min-h-11">
                  <span className="absolute inset-y-0 border-l border-dashed border-muted-foreground/60" style={{ left: `${at(usual)}%` }} />
                  {/* Cut off at the common line, so the bar comes out from behind it. */}
                  <span style={{ left: `${at(Math.min(share, usual))}%`, width: `${at(Math.abs(share - usual))}%` }} className="absolute top-1/2 -mt-2 h-4 overflow-hidden">
                    <span style={{ "--from-x": more ? "-101%" : "101%", animationDelay: `${i * 60}ms` } as CSSProperties}
                      className={cn("block h-full", inView ? "gb-schub" : "opacity-0",
                        more ? "rounded-r-full bg-[hsl(var(--field))]" : "rounded-l-full bg-[hsl(var(--field)/0.45)]")} />
                  </span>
                </span>
                <span className="whitespace-nowrap text-right font-semibold tabular-nums text-foreground">
                  <span aria-hidden>{Math.round(rows[i] ?? shares[i])} %</span><span className="sr-only">{shares[i]} %</span>
                </span>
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

/** The longest debates as speech bubbles: the more was said, the longer. */
export function LongestDebates({ data }: { data: Overview }) {
  const [box, inView] = useImBild<HTMLOListElement>();
  if (data.debates.length === 0) return null;
  const most = data.debates[0].contributions;
  return (
    <Card className="flex flex-col p-4 sm:p-6">
      <h3 className="font-display text-base font-semibold text-foreground">Worüber am meisten gesprochen wurde</h3>
      <p className="mt-0.5 text-sm text-muted-foreground">Wortbeiträge zu einem Punkt in einer Sitzung, letzte zwölf Monate.</p>
      <ol ref={box} className="mt-4 flex flex-1 flex-col justify-between gap-3">
        {data.debates.map((d, i) => {
          const begin = i * 170;
          return (
            <li key={`${d.ksinr}-${d.title}`} style={fieldColour(d.field)} className="grid grid-cols-[1.75rem_minmax(0,1fr)] gap-x-3">
              <FieldIcon field={d.field ?? ""} className="mt-1" />
              <div className="min-w-0">
                <div style={{ width: `${(d.contributions / most) * 100}%` }} className="relative overflow-hidden rounded-2xl rounded-tl">
                  <p style={{ "--from-x": "-101%", animationDelay: `${begin + 480}ms` } as CSSProperties}
                    className={cn("flex items-baseline gap-2 rounded-2xl rounded-tl bg-[hsl(var(--field))] px-3.5 py-2 text-card", inView ? "gb-schub" : "opacity-0")}>
                    <span className="font-display text-xl font-bold leading-none tabular-nums">{d.contributions}</span>
                    <span className="whitespace-nowrap text-sm">Beiträge<span className="hidden sm:inline"> von {d.speakers} Personen</span></span>
                  </p>
                  {inView && (
                    <span aria-hidden className="absolute inset-y-0 left-3 flex items-center gap-1">
                      {[0, 1, 2].map((n) => (
                        <span key={n} style={{ animationDelay: `${begin + n * 90}ms` }} className="gb-tippen h-1.5 w-1.5 rounded-full bg-[hsl(var(--field))]" />
                      ))}
                    </span>
                  )}
                </div>
                <ItemLink item={d} extra={`${d.speakers}\u00a0Personen`} extraClass="sm:hidden" />
              </div>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}

const clock = (minutes: number) => `${Math.floor(minutes / 60)}:${String(Math.round(minutes) % 60).padStart(2, "0")}`;

/** The time as a dial: the hour hand covers what the council needed. */
function Dial({ minutes }: { minutes: number }) {
  const angle = (minutes / 720) * 2 * Math.PI;
  const end = [50 + 38 * Math.sin(angle), 50 - 38 * Math.cos(angle)];
  return (
    <svg aria-hidden viewBox="0 0 100 100" className="h-24 w-24 shrink-0">
      <circle cx="50" cy="50" r="47" className="fill-muted stroke-border" strokeWidth="1.5" />
      <path d={`M50 50 L50 12 A38 38 0 ${angle > Math.PI ? 1 : 0} 1 ${end[0]} ${end[1]} Z`} className="fill-[hsl(var(--evening-1)/0.28)]" />
      {Array.from({ length: 12 }, (_, i) => (
        <line key={i} x1="50" y1="6.5" x2="50" y2={i % 3 === 0 ? 13 : 10} transform={`rotate(${i * 30} 50 50)`} className="stroke-muted-foreground" strokeWidth={i % 3 === 0 ? 2.5 : 1.25} strokeLinecap="round" />
      ))}
      <line x1="50" y1="50" x2="50" y2="17" transform={`rotate(${(minutes % 60) * 6} 50 50)`} className="stroke-foreground" strokeWidth="2.5" strokeLinecap="round" />
      <line x1="50" y1="50" x2="50" y2="28" transform={`rotate(${minutes / 2} 50 50)`} className="stroke-[hsl(var(--evening-1))]" strokeWidth="5" strokeLinecap="round" />
      <circle cx="50" cy="50" r="4" className="fill-foreground" />
    </svg>
  );
}

const DUSK = "linear-gradient(to top, hsl(var(--evening-0)), hsl(var(--evening-1)) 55%, hsl(var(--evening-2)))";

/** How long the council sits: a column per year that grows into the night, a
 *  line at the longest session, and the chosen year on a clock. */
export function Evenings({ data }: { data: Overview }) {
  const [at, setAt] = useState(data.evenings.length - 1);
  const [box, inView] = useImBild<HTMLDivElement>();
  const e = data.evenings[at];
  const [shown] = useGlide([e?.minutes ?? 0], inView, 1400, 300);
  if (!e) return null;
  const hours = Math.ceil(Math.max(...data.evenings.map((x) => x.longest.minutes)) / 60);
  const y = (minutes: number) => `${(minutes / (hours * 60)) * 100}%`;
  return (
    <Card className="grid gap-x-10 gap-y-5 p-4 sm:p-6 @3xl:grid-cols-[15rem_minmax(0,1fr)]">
      <div className="flex flex-col">
        <h3 className="font-display text-base font-semibold text-foreground">Wie lange der Rat tagt</h3>
        <div className="mt-3 flex items-center gap-4">
          <Dial minutes={shown} />
          <p className="font-display text-4xl font-bold tabular-nums tracking-tight text-foreground">
            <span aria-hidden>{clock(shown)}</span><span className="sr-only">{clock(e.minutes)}</span>
          </p>
        </div>
        <p aria-live="polite" className="mt-3 text-sm text-muted-foreground">
          Stunden dauerte eine Ratssitzung {e.year} im Mittel. Die längste:{" "}
          <Link href={sitzungHref(e.longest.ksinr)} prefetch={false} className="textlink">{formatDate(e.longest.date)}</Link>, {clock(e.longest.minutes)} Stunden.
        </p>
        <p aria-hidden className="mt-auto flex flex-wrap gap-x-4 gap-y-1 pt-4 text-xs text-muted-foreground">
          <span className="inline-flex items-center gap-1.5"><span style={{ backgroundImage: DUSK }} className="h-3 w-2.5 rounded-sm" />Mittel des Jahres</span>
          <span className="inline-flex items-center gap-1.5"><span className="h-[3px] w-4 rounded-full bg-[hsl(var(--evening-2))]" />längste Sitzung</span>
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
            const delay = { animationDelay: `${i * 45}ms` };
            return (
              <>
                {/* The picture is as tall as the axis and only cut off at the
                    height of the year: the same hour has the same colour in every column. */}
                <span aria-hidden style={{ height: y(year.minutes) }} className={cn("absolute inset-x-0 bottom-0 overflow-hidden rounded-t-[4px] transition-opacity duration-fluss",
                  chosen ? "" : "opacity-65 group-hover:opacity-85")}>
                  <span style={{ height: `${(hours * 6000) / year.minutes}%`, backgroundImage: DUSK, "--from-y": y(year.minutes), ...delay } as CSSProperties}
                    className={cn("absolute inset-x-0 bottom-0", inView ? "gb-schub" : "opacity-0")} />
                </span>
                <span aria-hidden style={{ bottom: y(year.longest.minutes), animationDelay: `${i * 45 + 500}ms` }}
                  className={cn("absolute inset-x-0 -mb-[1.5px] h-[3px] rounded-full bg-[hsl(var(--evening-2))] transition-opacity", inView ? "gb-tupfen" : "opacity-0",
                    chosen ? "" : "opacity-60")} />
              </>
            );
          }}
        </YearColumns>
      </div>
    </Card>
  );
}
