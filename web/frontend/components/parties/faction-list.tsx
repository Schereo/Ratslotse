"use client";

import { useState } from "react";
import Link from "next/link";
import { ChevronDown, ChevronRight } from "lucide-react";
import { Aufklapp } from "@/components/aufklapp";
import { OutcomeDot } from "@/components/decision-ui";
import { Card } from "@/components/ui";
import { useFeature } from "@/lib/features";
import { personHref, punktHref, sitzungHref } from "@/lib/routes";
import { reportUiEvent } from "@/lib/ui-events";
import { cn, formatDate } from "@/lib/utils";
import { PartyDot } from "./seat-arc";
import type { Overview } from "./view";

type Row = Overview["factions"][number];
type Motion = Row["motions"][number];

const COLUMNS = "grid grid-cols-[minmax(0,1fr)_2.75rem_3.5rem_1rem] items-center gap-x-3 @2xl:grid-cols-[13rem_3rem_4rem_minmax(0,1fr)_1rem]";
const FIRST_MOTIONS = 6;

/** „30.11.“ — next to a date that names the year. */
function dayMonth(iso: string): string {
  const [, m, d] = iso.split("-");
  return `${Number(d)}.${Number(m)}.`;
}

/** The day of a sitting next to the day of the motion: with the year only if it is another one. */
const stationDay = (day: string, motion: string) =>
  day.slice(0, 4) === motion.slice(0, 4) ? dayMonth(day) : formatDate(day);

function MotionItem({ m }: { m: Motion }) {
  // Without the flag the item has no page of its own; the session shows it instead.
  const itemPage = useFeature("punkt-seite");
  const href = (s: Motion["stations"][number]) =>
    itemPage ? punktHref(s.ksinr, s.item_number) : sitzungHref(s.ksinr, [s.item_number]);
  return (
    <li className="py-3 first:pt-0 last:pb-0">
      <Link href={href(m.stations[m.stations.length - 1])} prefetch={false} className="text-sm font-medium leading-snug text-foreground hover:text-primary hover:underline">
        {m.title}
      </Link>
      <p className="mt-1 flex flex-wrap items-center gap-x-1.5 gap-y-1 text-meta text-muted-foreground">
        <span>vom {formatDate(m.date)}{m.joint_with.length > 0 && `, mit ${m.joint_with.join(", ")}`} ·</span>
        {m.stations.map((s, i) => (
          <span key={`${s.ksinr} ${s.item_number}`} className="inline-flex flex-wrap items-center gap-x-1.5">
            <Link href={href(s)} prefetch={false} className="hover:text-primary hover:underline">{s.committee} {stationDay(s.date, m.date)}</Link>
            {s.outcome && <OutcomeDot outcome={s.outcome} />}
            {s.preliminary && <span>(vorläufig)</span>}
            {i < m.stations.length - 1 && <span aria-hidden>·</span>}
          </span>
        ))}
      </p>
    </li>
  );
}

/** The motions of one faction, newest first: a few, then `step` more per click (default: all). */
export function MotionList({ motions, step = motions.length }: { motions: Motion[]; step?: number }) {
  const [count, setCount] = useState(FIRST_MOTIONS);
  const left = motions.length - count;
  return (
    <>
      <ul className="divide-y divide-border/60">
        {motions.slice(0, count).map((m) => <MotionItem key={`${m.date} ${m.title} ${m.stations[0].ksinr} ${m.stations[0].item_number}`} m={m} />)}
      </ul>
      {left > 0 && (
        <button type="button" onClick={() => setCount(count + step)} className="mt-3 text-sm font-medium text-primary hover:underline">
          {left <= step ? `Alle ${motions.length} Anträge` : `${step} weitere von ${motions.length} Anträgen`}
        </button>
      )}
    </>
  );
}

function Details({ f, person }: { f: Row; person: boolean }) {
  return (
    <div className="grid gap-x-8 gap-y-4 pb-4 pt-1 @3xl:grid-cols-[minmax(0,1fr)_16rem]">
      <div>
        {f.motions.length === 0
          ? <p className="text-sm text-muted-foreground">Noch kein eigener Antrag im neuen Rat.</p>
          : <MotionList motions={f.motions} />}
      </div>
      {person ? (
        <Link href={personHref(f.members[0].slug)} prefetch={false} className="text-meta text-primary hover:underline">
          Mehr zu {f.members[0].name}
        </Link>
      ) : (
        <div className="text-meta leading-relaxed text-muted-foreground">
          <p className="mb-1">{f.parties.length > 0 ? `Im Rat, Gruppe aus ${f.parties.join(", ")}:` : "Im Rat:"}</p>
          <ul className="flex flex-wrap gap-x-1.5">
            {f.members.map((p, i) => (
              <li key={p.slug}>
                <Link href={personHref(p.slug)} prefetch={false} className="text-foreground hover:text-primary hover:underline">{p.name}</Link>
                {i < f.members.length - 1 && ","}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

/** One line of the list. `person`: a single member, named with whom they sit for. */
function RowCells({ f, person, end }: { f: Row; person: boolean; end: React.ReactNode }) {
  const newest = f.motions[0];
  const mayor = f.kind === "mayor";
  return (
    <>
      <span className="flex min-w-0 items-baseline gap-2">
        <PartyDot color={f.color} colorDark={f.color_dark} className="relative -top-px" />
        <span className="min-w-0">
          <span className="block font-semibold text-foreground group-hover:text-primary">
            {person ? f.members[0]?.name : f.kind === "group" ? f.label : f.short}
          </span>
          {person && <span className="block text-meta text-muted-foreground">{f.label}</span>}
        </span>
      </span>
      <span className="text-right tabular-nums"><span className="sr-only">Sitze: </span>{f.seats}</span>
      <span className="text-right tabular-nums"><span className="sr-only">Anträge: </span>{mayor ? "–" : f.motions.length}</span>
      <span className="order-last col-span-4 mt-0.5 min-w-0 truncate pl-4 text-meta text-muted-foreground @2xl:order-none @2xl:col-span-1 @2xl:mt-0 @2xl:pl-3 @2xl:text-sm">
        {newest ? <>{dayMonth(newest.date)} <span className="text-foreground">{newest.title}</span></>
          : mayor ? "stimmt im Rat mit" : "noch keiner"}
      </span>
      {end}
    </>
  );
}

const ROW = cn(COLUMNS, "group min-h-11 w-full py-2.5 text-left text-sm");

export function FactionList({ factions, onPoint }: { factions: Row[]; onPoint: (key: string | null) => void }) {
  const [open, setOpen] = useState<string | null>(null);
  const toggle = (key: string) => {
    if (open !== key) reportUiEvent("faction_opened");
    setOpen(open === key ? null : key);
  };
  const row = (f: Row) => {
    const person = (f.kind === "single" || f.kind === "mayor") && f.members.length > 0;
    const isOpen = open === f.key;
    const point = { onFocus: () => onPoint(f.key), onBlur: () => onPoint(null) };
    return (
      <li key={f.key} onMouseEnter={() => onPoint(f.key)}>
        {person && f.motions.length === 0 ? (
          // Nothing to open: the line leads to the person.
          <Link href={personHref(f.members[0].slug)} prefetch={false} className={ROW} {...point}>
            <RowCells f={f} person end={<ChevronRight aria-hidden className="h-4 w-4 text-muted-foreground" />} />
          </Link>
        ) : (
          <>
            <button type="button" aria-expanded={isOpen} onClick={() => toggle(f.key)} className={ROW} {...point}>
              <RowCells f={f} person={person}
                end={<ChevronDown aria-hidden className={cn("h-4 w-4 text-muted-foreground transition-transform duration-fluss", isOpen && "rotate-180")} />} />
            </button>
            <Aufklapp offen={isOpen}><Details f={f} person={person} /></Aufklapp>
          </>
        )}
      </li>
    );
  };
  const joined = factions.filter((f) => f.kind === "faction" || f.kind === "group");
  const alone = factions.filter((f) => !joined.includes(f));
  return (
    <Card className="px-4 py-1.5 sm:px-5" onMouseLeave={() => onPoint(null)}>
      <div aria-hidden className={cn(COLUMNS, "border-b border-border/60 py-2 text-xs text-muted-foreground")}>
        <span>Fraktion oder Gruppe</span>
        <span className="text-right">Sitze</span>
        <span className="text-right">Anträge</span>
        <span className="hidden @2xl:block @2xl:pl-3">Neuester Antrag</span>
        <span />
      </div>
      <ul className="divide-y divide-border/60">{joined.map(row)}</ul>
      {alone.length > 0 && (
        <>
          <h3 id="ohne-fraktion" className="border-y border-border/60 pb-2 pt-5 text-xs font-normal text-muted-foreground">Ohne Fraktion</h3>
          <ul aria-labelledby="ohne-fraktion" className="divide-y divide-border/60">{alone.map(row)}</ul>
        </>
      )}
    </Card>
  );
}
