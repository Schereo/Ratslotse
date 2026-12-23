"use client";

import { useState, type CSSProperties } from "react";
import Link from "next/link";
import { ChevronDown } from "lucide-react";
import { Aufklapp } from "@/components/aufklapp";
import { OUTCOME_WORD, POLICY_FIELD_LABELS } from "@/components/decision-ui";
import { Card } from "@/components/ui";
import { decisionHref, sitzungHref } from "@/lib/routes";
import type { DecisionOutcome } from "@/lib/types";
import { reportUiEvent } from "@/lib/ui-events";
import { useGlide } from "@/lib/use-glide";
import { useImBild } from "@/lib/use-im-bild";
import { cn, formatDate } from "@/lib/utils";
import { FieldIcon } from "./field-icon";
import { useItemHref } from "./item-link";
import { ReadCard, useSpot } from "./reading";
import { YearColumns } from "./year-columns";
import type { Overview } from "./view";

const percent = (part: number, whole: number) => Math.round((100 * part) / whole);

const ROW = "grid grid-cols-[9.5rem_minmax(0,1fr)_3.5rem] gap-2 sm:gap-3";

/** How far a field is from the average: a bar that runs from the common line to
 *  its own share. Under the pointer a card names the latest decision behind it
 *  and leads there, a tap opens the last three. A share of decisions — never who
 *  voted how, the minutes do not say that. */
export function Divided({ data }: { data: Overview }) {
  const [box, inView] = useImBild<HTMLDivElement>();
  const { on, below, spot } = useSpot<string>();
  // The card hangs where the pointer is, so that a straight way leads into it.
  const [x, setX] = useState(60);
  const [open, setOpen] = useState<string | null>(null);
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
      <div ref={box} className="mt-4 text-sm">
        <ul>
          {data.fields.map((f, i) => {
            const share = f.divided / f.votes;
            const more = share >= usual;
            const lit = on === f.field;
            const behind = `${f.divided} von ${f.votes} Beschlüssen`;
            return (
              <li key={f.field}>
                <div {...spot(f.field)} className={cn("gb-zeile relative -mx-2", lit && "z-10")}>
                  <button type="button" aria-expanded={open === f.field} onClick={() => setOpen(open === f.field ? null : f.field)}
                    onPointerMove={(e) => {
                      const row = e.currentTarget.getBoundingClientRect();
                      setX(Math.round(((e.clientX - row.left) / row.width) * 20) * 5);
                    }}
                    className={cn(ROW, "w-full items-center px-2 text-left")}>
                    <span className="flex items-center gap-2.5 py-1 leading-tight text-foreground">
                      <FieldIcon plain field={f.field} />{POLICY_FIELD_LABELS[f.field] ?? f.label}
                    </span>
                    <span aria-hidden className="relative h-full min-h-11">
                      <span className="absolute inset-y-0 border-l border-dashed border-muted-foreground/60" style={{ left: `${at(usual)}%` }} />
                      {/* Cut off at the common line, so the bar comes out from behind it. */}
                      <span style={{ left: `${at(Math.min(share, usual))}%`, width: `${at(Math.abs(share - usual))}%` }}
                        className={cn("absolute top-1/2 h-4 -translate-y-1/2 overflow-hidden transition-[height] duration-fluss ease-out-strong", lit && "h-6")}>
                        <span style={{ "--from-x": more ? "-101%" : "101%", animationDelay: `${i * 60}ms` } as CSSProperties}
                          className={cn("block h-full transition-colors duration-fluss", inView ? "gb-schub" : "opacity-0",
                            more ? "rounded-r-full bg-primary" : lit ? "rounded-l-full bg-primary/50" : "rounded-l-full bg-primary/30")} />
                      </span>
                    </span>
                    <span className="flex items-center justify-end gap-1 whitespace-nowrap font-semibold tabular-nums text-foreground">
                      <span aria-hidden>{Math.round(rows[i] ?? shares[i])} %</span><span className="sr-only">{shares[i]} %, {behind}</span>
                      <ChevronDown aria-hidden className={cn("h-3.5 w-3.5 shrink-0 transition-[transform,color] duration-fluss", open === f.field && "rotate-180", lit ? "text-primary" : "text-muted-foreground")} />
                    </span>
                  </button>
                  {lit && open !== f.field && (
                    // Never over the list of the row above, whose links would be out of reach.
                    <ReadCard live x={x} top={below || open === data.fields[i - 1]?.field ? 100 : 0} tall={100} below={below || open === data.fields[i - 1]?.field}
                      head={behind} note={f.latest[0] && "nicht einstimmig, zuletzt:"}
                      examples={f.latest.slice(0, 1).map((d) => ({ title: d.title, when: formatDate(d.date), href: decisionHref(d.decision_id) }))} />
                  )}
                </div>
                <Aufklapp offen={open === f.field}>
                  <div className="pb-3 pl-[2.375rem] pt-1">
                    <p className="text-meta text-muted-foreground">{behind} fielen nicht einstimmig, zuletzt:</p>
                    <ul>
                      {f.latest.map((d) => (
                        <li key={d.decision_id}>
                          <Link href={decisionHref(d.decision_id)} prefetch={false} onClick={() => reportUiEvent("trend_example_opened")} className="group/d block py-1.5">
                            <span className="block leading-snug text-foreground group-hover/d:text-primary group-hover/d:underline">{d.title}</span>
                            <span className="block text-meta text-muted-foreground">{formatDate(d.date)}</span>
                          </Link>
                        </li>
                      ))}
                    </ul>
                  </div>
                </Aufklapp>
              </li>
            );
          })}
        </ul>
        <div aria-hidden className={cn(ROW, "text-xs text-muted-foreground")}>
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

type Debate = Overview["debates"][number];

/** How many of the most active people the card adds up. */
const ACTIVE = 3;

/** One debate: what it was about, below it the bubble. Under the pointer the
 *  bubble falls into one part per person. */
function DebateRow({ d, place, most, inView, spot }: {
  d: Debate; place: number; most: number; inView: boolean; spot: ReturnType<ReturnType<typeof useSpot<number>>["spot"]>;
}) {
  const begin = place * 170;
  const lit = spot["data-schwebt"];
  const longest = place === 0;
  const active = d.per_speaker.slice(0, ACTIVE).reduce((a, b) => a + b, 0);
  const cuts = d.per_speaker.slice(0, -1).map((_, i) => d.per_speaker.slice(0, i + 1).reduce((a, b) => a + b, 0));
  return (
    <li>
      <Link href={useItemHref()(d)} prefetch={false} {...spot} className="gb-zeile group -mx-2 grid grid-cols-[1.75rem_minmax(0,1fr)] gap-x-3 px-2 py-3">
        <FieldIcon plain field={d.field ?? ""} className="mt-0.5" />
        <span className="min-w-0">
          <span className="block text-[15px] font-semibold leading-snug text-foreground group-hover:text-primary">{d.title}</span>
          <span className="mt-0.5 block text-meta text-muted-foreground">
            {[formatDate(d.date), d.committee, d.outcome && OUTCOME_WORD[d.outcome as DecisionOutcome]].filter(Boolean).join(" · ")}
            <span className="sm:hidden"> · {d.speakers}{"\u00a0"}Personen</span>
          </span>
          <span className="relative mt-2 block">
            <span style={{ width: `${(d.contributions / most) * 100}%` }} className="relative block overflow-hidden rounded-2xl rounded-tl">
              <span style={{ "--from-x": "-101%", animationDelay: `${begin + 480}ms` } as CSSProperties}
                className={cn("relative flex items-baseline gap-2 rounded-2xl rounded-tl px-3.5 py-2", longest ? "bg-primary text-primary-foreground" : "bg-primary/15 text-foreground", inView ? "gb-schub" : "opacity-0")}>
                <span aria-hidden style={{ width: `${(active / d.contributions) * 100}%` }}
                  className={cn("absolute inset-y-0 left-0 transition-opacity duration-fluss", longest ? "bg-primary-foreground/15" : "bg-primary/15", lit ? "opacity-100" : "opacity-0")} />
                {cuts.map((n, i) => (
                  <span key={n} aria-hidden style={{ left: `${(n / d.contributions) * 100}%`, transitionDelay: lit ? `${i * 22}ms` : "0ms" }}
                    className={cn("absolute inset-y-0 -ml-px w-0.5 transition-transform duration-fluss ease-out-strong", longest ? "bg-primary-foreground/45" : "bg-card", lit ? "scale-y-100" : "scale-y-0")} />
                ))}
                <span className="relative font-display text-xl font-bold leading-none tabular-nums">{d.contributions}</span>
                <span className="relative whitespace-nowrap text-sm">Beiträge<span className="hidden sm:inline"> von {d.speakers} Personen</span></span>
              </span>
              {inView && (
                <span aria-hidden className="absolute inset-y-0 left-3 flex items-center gap-1">
                  {[0, 1, 2].map((n) => (
                    <span key={n} style={{ animationDelay: `${begin + n * 90}ms` }} className="gb-tippen h-1.5 w-1.5 rounded-full bg-primary" />
                  ))}
                </span>
              )}
            </span>
            {lit && d.speakers > ACTIVE && (
              <ReadCard x={0} top={100} below head={`Drei Personen: ${active} der ${d.contributions} Beiträge`} note="Jeder Abschnitt ist eine Person." />
            )}
          </span>
        </span>
      </Link>
    </li>
  );
}

/** The longest debates as speech bubbles: the more was said, the longer. */
export function LongestDebates({ data }: { data: Overview }) {
  const [box, inView] = useImBild<HTMLOListElement>();
  const { spot } = useSpot<number>();
  if (data.debates.length === 0) return null;
  return (
    <Card className="p-4 sm:p-6">
      <h3 className="font-display text-base font-semibold text-foreground">Worüber am meisten gesprochen wurde</h3>
      <p className="mt-0.5 text-sm text-muted-foreground">Wortbeiträge zu einem Punkt in einer Sitzung, letzte zwölf Monate.</p>
      <ol ref={box} className="-mb-3 mt-1 divide-y divide-border/60">
        {data.debates.map((d, i) => (
          <DebateRow key={`${d.ksinr}-${d.title}`} d={d} place={i} most={data.debates[0].contributions} inView={inView} spot={spot(i)} />
        ))}
      </ol>
    </Card>
  );
}

const clock = (minutes: number) => `${Math.floor(minutes / 60)}:${String(Math.round(minutes) % 60).padStart(2, "0")}`;

/** From twelve o'clock to `minutes`, on a circle around the middle. */
function arc(minutes: number, r: number): string {
  const angle = (minutes / 720) * 2 * Math.PI;
  return `M50 ${50 - r} A${r} ${r} 0 ${angle > Math.PI ? 1 : 0} 1 ${50 + r * Math.sin(angle)} ${50 - r * Math.cos(angle)}`;
}

/** The time as a dial: the hour hand covers what the council needed, the line
 *  at the edge runs on to the longest session. */
function Dial({ minutes, longest }: { minutes: number; longest: number }) {
  return (
    <svg aria-hidden viewBox="0 0 100 100" className="h-24 w-24 shrink-0">
      <circle cx="50" cy="50" r="47" className="fill-muted stroke-border" strokeWidth="1.5" />
      <path d={`${arc(minutes, 38)} L50 50 Z`} className="fill-primary/20" />
      <path d={arc(longest, 47)} className="fill-none stroke-foreground/60" strokeWidth="3" strokeLinecap="round" />
      {Array.from({ length: 12 }, (_, i) => (
        <line key={i} x1="50" y1="6.5" x2="50" y2={i % 3 === 0 ? 13 : 10} transform={`rotate(${i * 30} 50 50)`} className="stroke-muted-foreground" strokeWidth={i % 3 === 0 ? 2.5 : 1.25} strokeLinecap="round" />
      ))}
      <line x1="50" y1="50" x2="50" y2="17" transform={`rotate(${(minutes % 60) * 6} 50 50)`} className="stroke-foreground" strokeWidth="2.5" strokeLinecap="round" />
      <line x1="50" y1="50" x2="50" y2="28" transform={`rotate(${minutes / 2} 50 50)`} className="stroke-primary" strokeWidth="5" strokeLinecap="round" />
      <circle cx="50" cy="50" r="4" className="fill-foreground" />
    </svg>
  );
}

/** The later the evening, the deeper the blue. */
const DUSK = "linear-gradient(to top, hsl(var(--primary) / 0.3), hsl(var(--primary)))";

/** How long the council sits: a column per year that grows into the night, a
 *  line at the longest session. The clock shows the year under the pointer,
 *  otherwise the chosen one. */
export function Evenings({ data }: { data: Overview }) {
  const [chosen, setChosen] = useState(data.evenings.length - 1);
  const [over, setOver] = useState<number | null>(null);
  const [box, inView] = useImBild<HTMLDivElement>();
  const e = data.evenings[over ?? chosen];
  const [shown, longest] = useGlide([e?.minutes ?? 0, e?.longest.minutes ?? 0], inView, 1400, 300);
  if (!e) return null;
  const hours = Math.ceil(Math.max(...data.evenings.map((x) => x.longest.minutes)) / 60);
  const y = (minutes: number) => `${(minutes / (hours * 60)) * 100}%`;
  return (
    <Card className="grid gap-x-10 gap-y-5 p-4 sm:p-6 @3xl:grid-cols-[15rem_minmax(0,1fr)]">
      <div className="flex flex-col">
        <h3 className="font-display text-base font-semibold text-foreground">Wie lange der Rat tagt</h3>
        <div className="mt-3 flex items-center gap-4">
          <Dial minutes={shown} longest={longest} />
          <p className="font-display text-4xl font-bold tabular-nums tracking-tight text-foreground">
            <span aria-hidden>{clock(shown)}</span><span className="sr-only">{clock(e.minutes)}</span>
          </p>
        </div>
        <p aria-live="polite" className="mt-3 text-sm text-muted-foreground">
          Stunden im Mittel der {e.sessions} Ratssitzungen {e.year}. Die längste:{" "}
          <Link href={sitzungHref(e.longest.ksinr)} prefetch={false} className="textlink">{formatDate(e.longest.date)}</Link>, {clock(e.longest.minutes)} Stunden.
        </p>
        <p aria-hidden className="mt-auto flex flex-wrap gap-x-4 gap-y-1 pt-4 text-xs text-muted-foreground">
          <span className="inline-flex items-center gap-1.5"><span style={{ backgroundImage: DUSK }} className="h-3 w-2.5 rounded-sm" />Mittel des Jahres</span>
          <span className="inline-flex items-center gap-1.5"><span className="h-[3px] w-4 rounded-full bg-foreground/60" />längste Sitzung</span>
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
        <YearColumns years={data.evenings.length} firstYear={data.evenings[0].year} selected={chosen} onSelect={setChosen} over={over} onOver={setOver}
          label="Dauer der Ratssitzungen je Jahr" name={(i) => `${data.evenings[i].year}: im Mittel ${clock(data.evenings[i].minutes)} Stunden`} className="h-52">
          {(i, lit) => {
            const year = data.evenings[i];
            const delay = { animationDelay: `${i * 45}ms` };
            return (
              <>
                {/* The picture is as tall as the axis and only cut off at the
                    height of the year: the same hour has the same colour in every column. */}
                <span aria-hidden style={{ height: y(year.minutes) }} className={cn("absolute inset-x-0 bottom-0 overflow-hidden rounded-t-[4px] transition-opacity duration-fluss",
                  lit ? "" : "opacity-50")}>
                  <span style={{ height: `${(hours * 6000) / year.minutes}%`, backgroundImage: DUSK, "--from-y": y(year.minutes), ...delay } as CSSProperties}
                    className={cn("absolute inset-x-0 bottom-0", inView ? "gb-schub" : "opacity-0")} />
                </span>
                <span aria-hidden style={{ bottom: y(year.longest.minutes), animationDelay: `${i * 45 + 500}ms` }}
                  className={cn("absolute inset-x-0 -mb-[1.5px] h-[3px] rounded-full bg-foreground/60 transition-opacity", inView ? "gb-tupfen" : "opacity-0",
                    lit ? "" : "opacity-50")} />
              </>
            );
          }}
        </YearColumns>
      </div>
    </Card>
  );
}
