"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { OUTCOME_WORD } from "@/components/decision-ui";
import { Card } from "@/components/ui";
import { decisionHref } from "@/lib/routes";
import { reportUiEvent } from "@/lib/ui-events";
import { useImBild } from "@/lib/use-im-bild";
import { cn, formatDate } from "@/lib/utils";
import { FLOW, FLOW_BAND, Head, SPAN_ROW, TURN_ROW } from "./frame";
import { useSpot } from "./reading";
import type { Overview } from "./view";

type Voice = NonNullable<Overview["follows"]>["turns"][number]["council"];

/** Adopted is a full dot, rejected a ring: the same sign in both blocks. */
function Dot({ outcome, className }: { outcome: Voice["outcome"]; className?: string }) {
  return <span aria-hidden className={cn("block h-3 w-3 shrink-0 rounded-full border-[2.5px] border-primary", outcome === "accepted" ? "bg-primary" : "bg-card", className)} />;
}

/** One of two decisions on a matter: what came out, below it where and when. */
function VoiceLink({ voice, title, children }: { voice: Voice; title: string; children: ReactNode }) {
  const word = OUTCOME_WORD[voice.outcome];
  return (
    <Link href={decisionHref(voice.decision_id)} prefetch={false} onClick={() => reportUiEvent("trend_example_opened")}
      aria-label={`${title}: ${word}, ${voice.committee}, ${formatDate(voice.date)}`} className="group/v block min-w-0 py-0.5">
      <span className="block text-sm font-medium leading-snug text-foreground group-hover/v:text-primary group-hover/v:underline">{word}</span>
      <span className="block text-meta leading-snug text-muted-foreground">{children}</span>
    </Link>
  );
}

/** Where a line of the flow stands, in percent of its height. Those that turn
 *  the same way run side by side, so that they cross the others and not each other. */
const LOWER = 80, GAP = 1.3;
const crossing = (up: boolean, nth: number) => {
  const above = FLOW_BAND - 6 - nth * 8;
  const below = LOWER - 6 - nth * 8;
  return up ? [below, above] : [above, below];
};
const thread = (from: number, to: number) => `M0 ${from} C45 ${from} 55 ${to} 100 ${to}`;

/** From the committee on the left to the council on the right: what both adopted
 *  is one broad band, what both rejected a line each — and the few on which the
 *  council decided otherwise cross over. */
export function CouncilFollows({ data }: { data: NonNullable<Overview["follows"]> }) {
  const [box, inView] = useImBild<HTMLDivElement>();
  const { on, spot } = useSpot<number>();
  const { turns } = data;
  const nth = turns.map((t, i) => turns.slice(0, i).filter((o) => o.council.outcome === t.council.outcome).length);
  const number = (n: number) => n.toLocaleString("de-DE");
  return (
    <Card className="flex flex-col p-4 sm:p-6">
      <Head of="follows" />
      <p className="mt-3 flex items-center gap-4">
        <span className="shrink-0 font-display text-4xl font-bold tabular-nums tracking-tight text-foreground">{turns.length}</span>
        <span className="text-sm text-muted-foreground">
          von {number(data.templates)} Vorlagen entschied der Rat seit {data.since_year} anders als der Ausschuss davor.
        </span>
      </p>
      <div ref={box} className="mt-4">
        <p aria-hidden className="flex justify-between text-meta font-semibold text-foreground"><span>Ausschuss</span><span>Rat</span></p>
        <div role="img" aria-label={`${number(data.accepted)} Vorlagen beide Male angenommen, ${data.rejected} beide Male abgelehnt, ${turns.length} mit anderem Ergebnis`} className={cn(FLOW, "relative mt-1.5")}>
          <div className={cn("absolute inset-0", inView ? "gb-vorhang" : "opacity-0")}>
            <svg aria-hidden viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 h-full w-full">
              <rect width="100" height={FLOW_BAND} className={cn("fill-primary/15 transition-opacity duration-fluss", on !== null && "opacity-60")} />
              {Array.from({ length: data.rejected }, (_, i) => LOWER + i * GAP).map((y) => (
                <line key={y} x1="0" x2="100" y1={y} y2={y} strokeWidth="1.25" vectorEffect="non-scaling-stroke"
                  className={cn("stroke-foreground/35 transition-opacity duration-fluss", on !== null && "opacity-60")} />
              ))}
              {turns.map((t, i) => {
                const [from, to] = crossing(t.council.outcome === "accepted", nth[i]);
                return (
                  <path key={t.council.decision_id} d={thread(from, to)} vectorEffect="non-scaling-stroke" strokeWidth={on === i ? 5 : 2.5}
                    className={cn("fill-none stroke-primary transition-[stroke-width,opacity] duration-fluss", on !== null && on !== i && "opacity-30")} />
                );
              })}
            </svg>
          </div>
          <span aria-hidden className="absolute left-3 top-2.5 text-sm text-foreground">
            <span className="font-display text-xl font-bold tabular-nums">{number(data.accepted)}</span> beide Male angenommen
          </span>
        </div>
        <p aria-hidden className="mt-1 pl-3 text-sm text-foreground">
          <span className="font-display text-xl font-bold tabular-nums">{data.rejected}</span> beide Male abgelehnt
        </p>
      </div>
      <ul className="-mb-3 mt-3 divide-y divide-border/60 border-t border-border/60">
        {turns.map((t, i) => (
          <li key={t.council.decision_id}>
            <div {...spot(i)} className="gb-zeile -mx-2 px-2 py-3">
              <p className="text-[15px] font-semibold leading-snug text-foreground">{t.title}</p>
              <div className={TURN_ROW}>
                <Dot outcome={t.committee.outcome} className="mt-1.5" />
                <VoiceLink voice={t.committee} title={t.title}>{t.committee.committee}, {formatDate(t.committee.date)}</VoiceLink>
                <Dot outcome={t.council.outcome} className="mt-1.5" />
                <VoiceLink voice={t.council} title={t.title}>{t.council.committee}, {formatDate(t.council.date)}</VoiceLink>
              </div>
            </div>
          </li>
        ))}
      </ul>
    </Card>
  );
}

const months = (from: string, to: string) => {
  const [a, b] = [new Date(from), new Date(to)];
  return Math.max(1, Math.round((b.getTime() - a.getTime()) / (86_400_000 * 30.44)));
};
/** "2 Monate", "2 Jahre", "6,5 Jahre". */
function span(n: number): string {
  if (n < 12) return n === 1 ? "1 Monat" : `${n} Monate`;
  const years = Math.round((n / 12) * 10) / 10;
  return years === 1 ? "1 Jahr" : `${years.toLocaleString("de-DE")} Jahre`;
}
const monthYear = (day: string) => new Date(day).toLocaleDateString("de-DE", { month: "short", year: "numeric" });

/** What the council rejected and later adopted: a line from one decision to the
 *  other, as long as the time in between. */
export function SecondTries({ data }: { data: Overview }) {
  const [box, inView] = useImBild<HTMLUListElement>();
  const { spot } = useSpot<number>();
  const lengths = data.second_tries.map((t) => months(t.rejected.date, t.accepted.date));
  const longest = Math.max(...lengths);
  return (
    <Card className="flex flex-col p-4 sm:p-6">
      <Head of="secondTries" />
      <ul ref={box} className="-mb-3 mt-1 flex flex-1 flex-col divide-y divide-border/60">
        {data.second_tries.map((t, i) => {
          const begin = 200 + i * 120;
          const lit = spot(i)["data-schwebt"];
          return (
            <li key={t.title} className="flex flex-1 flex-col justify-center">
              <div {...spot(i)} className="gb-zeile -mx-2 px-2 py-3.5">
                <p className="text-[15px] font-semibold leading-snug text-foreground">{t.title}</p>
                <p className="mt-0.5 text-meta text-muted-foreground">{t.note}</p>
                <div className={SPAN_ROW}>
                  <VoiceLink voice={t.rejected} title={t.title}>{monthYear(t.rejected.date)}</VoiceLink>
                  {/* The line is the scale: the longest wait leaves just the room for its number. */}
                  <div aria-hidden className="flex min-w-0 items-center">
                    <Dot outcome="rejected" />
                    <span style={{ width: `calc((100% - 5.75rem) * ${lengths[i] / longest})`, animationDelay: `${begin}ms` }}
                      className={cn("h-[3px] shrink-0 transition-colors duration-fluss", lit ? "bg-primary" : "bg-primary/30", inView ? "gb-balken-auf" : "opacity-0")} />
                    <span style={{ animationDelay: `${begin + 480}ms` }} className={cn("flex shrink-0 items-center gap-2", inView ? "gb-tupfen" : "opacity-0")}>
                      <Dot outcome="accepted" />
                      <span className="whitespace-nowrap text-xs font-medium tabular-nums text-foreground">{span(lengths[i])}</span>
                    </span>
                  </div>
                  <VoiceLink voice={t.accepted} title={t.title}>{monthYear(t.accepted.date)}</VoiceLink>
                </div>
              </div>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
