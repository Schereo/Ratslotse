"use client";

import { useState } from "react";
import Link from "next/link";
import { ChevronDown } from "lucide-react";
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

const COLUMNS = "grid grid-cols-[minmax(0,1fr)_2.75rem_3.5rem_1rem] items-center gap-x-3 @2xl:grid-cols-[11rem_3rem_4rem_minmax(0,1fr)_1rem]";
const FIRST_MOTIONS = 6;

/** „30.11.“ — the year is clear: everything here belongs to the running term. */
function dayMonth(iso: string): string {
  const [, m, d] = iso.split("-");
  return `${Number(d)}.${Number(m)}.`;
}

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
            <Link href={href(s)} prefetch={false} className="hover:text-primary hover:underline">{s.committee} {dayMonth(s.date)}</Link>
            {s.outcome && <OutcomeDot outcome={s.outcome} />}
            {s.preliminary && <span>(vorläufig)</span>}
            {i < m.stations.length - 1 && <span aria-hidden>·</span>}
          </span>
        ))}
      </p>
    </li>
  );
}

function Details({ f }: { f: Row }) {
  const [all, setAll] = useState(false);
  const shown = all ? f.motions : f.motions.slice(0, FIRST_MOTIONS);
  return (
    <div className="grid gap-x-8 gap-y-4 pb-4 pt-1 @3xl:grid-cols-[minmax(0,1fr)_16rem]">
      <div>
        {shown.length === 0 && <p className="text-sm text-muted-foreground">Noch kein eigener Antrag im neuen Rat.</p>}
        <ul className="divide-y divide-border/60">{shown.map((m) => <MotionItem key={m.date + m.title} m={m} />)}</ul>
        {shown.length < f.motions.length && (
          <button type="button" onClick={() => setAll(true)} className="mt-3 text-sm font-medium text-primary hover:underline">
            Alle {f.motions.length} Anträge
          </button>
        )}
      </div>
      <div className="text-meta leading-relaxed text-muted-foreground">
        <p className="mb-1">{f.parties.length > 0 ? `Im Rat, Gruppe aus ${f.parties.join(", ")}:` : "Im Rat:"}</p>
        <ul className={cn(f.independent ? "space-y-1" : "flex flex-wrap gap-x-1.5")}>
          {f.members.map((p, i) => (
            <li key={p.slug}>
              <Link href={personHref(p.slug)} prefetch={false} className="text-foreground hover:text-primary hover:underline">{p.name}</Link>
              {p.note ? ` (${p.note})` : !f.independent && i < f.members.length - 1 ? "," : ""}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

export function FactionList({ factions, onPoint }: { factions: Row[]; onPoint: (f: Row | null) => void }) {
  const [open, setOpen] = useState<string | null>(null);
  const toggle = (key: string) => {
    if (open !== key) reportUiEvent("faction_opened");
    setOpen(open === key ? null : key);
  };
  return (
    <Card className="px-4 py-1.5 sm:px-5">
      <div aria-hidden className={cn(COLUMNS, "border-b border-border/60 py-2 text-xs text-muted-foreground")}>
        <span>Fraktion oder Gruppe</span>
        <span className="text-right">Sitze</span>
        <span className="text-right">Anträge</span>
        <span className="hidden @2xl:block @2xl:pl-3">Neuester Antrag</span>
        <span />
      </div>
      <ul className="divide-y divide-border/60" onMouseLeave={() => onPoint(null)}>
        {factions.map((f) => {
          const newest = f.motions[0];
          const isOpen = open === f.key;
          return (
            <li key={f.key} onMouseEnter={() => onPoint(f)}>
              <button type="button" aria-expanded={isOpen} onClick={() => toggle(f.key)}
                onFocus={() => onPoint(f)} onBlur={() => onPoint(null)}
                className={cn(COLUMNS, "group min-h-11 w-full py-2.5 text-left text-sm")}>
                <span className="flex min-w-0 items-center gap-2 font-semibold text-foreground group-hover:text-primary">
                  <PartyDot color={f.color} colorDark={f.color_dark} hollow={f.independent} />
                  {f.independent || f.parties.length > 0 ? f.label : f.short}
                </span>
                <span className="text-right tabular-nums"><span className="sr-only">Sitze: </span>{f.seats}</span>
                <span className="text-right tabular-nums"><span className="sr-only">Anträge: </span>{f.motions.length}</span>
                <span className="order-last col-span-4 mt-0.5 min-w-0 truncate pl-4 text-meta text-muted-foreground @2xl:order-none @2xl:col-span-1 @2xl:mt-0 @2xl:pl-3 @2xl:text-sm">
                  {newest ? <>{dayMonth(newest.date)} <span className="text-foreground">{newest.title}</span></> : "noch keiner"}
                </span>
                <ChevronDown aria-hidden className={cn("h-4 w-4 text-muted-foreground transition-transform duration-fluss", isOpen && "rotate-180")} />
              </button>
              <Aufklapp offen={isOpen}><Details f={f} /></Aufklapp>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
