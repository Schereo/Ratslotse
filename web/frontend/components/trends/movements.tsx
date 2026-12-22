"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowDown, ArrowUp, Plus } from "lucide-react";
import { ScrollZeile } from "@/components/ui/scroll-zeile";
import { reportUiEvent } from "@/lib/ui-events";
import { cn, formatDate } from "@/lib/utils";
import { ItemLink } from "./item-link";
import { MiniCurve, TopicCurve } from "./topic-curve";
import type { Overview } from "./view";

type Topic = Overview["rising"][number];

const sessions = (n: number) => (n === 1 ? "1 Sitzung" : `${n} Sitzungen`);

function Tile({ t, up, chosen, onChoose }: { t: Topic; up: boolean; chosen: boolean; onChoose: () => void }) {
  const Arrow = up ? ArrowUp : ArrowDown;
  return (
    // `relative`: the sr-only text would otherwise escape the scrolling row and widen the page.
    <button type="button" aria-pressed={chosen} onClick={onChoose}
      className={cn("relative w-40 shrink-0 rounded-xl border bg-card px-3 py-2.5 text-left transition-[border-color,box-shadow] duration-fluss @2xl:w-auto",
        chosen ? "border-primary shadow-sm ring-1 ring-primary" : "border-transparent hover:border-primary/40")}>
      <span className="block truncate text-sm font-semibold text-foreground">{t.label}</span>
      <span className="mt-1 flex items-end gap-3">
        <span className="flex items-center gap-0.5 font-display text-2xl font-bold leading-none tabular-nums text-foreground">
          {t.now}<Arrow aria-hidden className="h-4 w-4 text-signal-ink" strokeWidth={2.5} />
          <span className="sr-only">{up ? "häufiger" : "seltener"} als sonst</span>
        </span>
        <MiniCurve counts={t.counts} className="h-8 min-w-0 flex-1" />
      </span>
    </button>
  );
}

/** Topics that are on the agenda clearly more or less often than usual: the
 *  stage of the page. One tile each, the chosen one large below.
 *  Which ones: `council/trends.py: movement`. */
export function Movements({ data }: { data: Overview }) {
  const all = [...data.rising.map((t) => ({ t, up: true })), ...data.falling.map((t) => ({ t, up: false }))];
  const [chosen, setChosen] = useState(all[0]?.t.label);
  const current = all.find((a) => a.t.label === chosen);
  if (!current) return null;
  const { t } = current;
  const choose = (label: string) => {
    if (label !== chosen) reportUiEvent("trend_topic_opened");
    setChosen(label);
  };
  return (
    <section aria-labelledby="bewegung" className="hh-tafel rounded-[18px] p-4 sm:p-6">
      <h3 id="bewegung" className="font-display text-base font-semibold text-foreground">Was gerade öfter und seltener vorkommt</h3>
      <p className="mt-0.5 text-sm text-muted-foreground">Sitzungen mit dem Thema auf der Tagesordnung, seit dem {formatDate(data.since)}.</p>
      <ScrollZeile className="-mx-4 mt-4 flex gap-2 px-4 py-0.5 sm:-mx-6 sm:px-6 @2xl:mx-0 @2xl:grid @2xl:grid-cols-4 @2xl:px-0.5">
        {all.map((a) => <Tile key={a.t.label} {...a} chosen={a.t.label === chosen} onChoose={() => choose(a.t.label)} />)}
      </ScrollZeile>
      <div className="mt-6 grid gap-x-8 gap-y-5 @4xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="flex flex-col">
          <h4 className="font-display text-3xl font-bold leading-tight tracking-tight text-foreground [overflow-wrap:anywhere]">{t.label}</h4>
          <p className="mt-1 text-quelle text-foreground">
            {sessions(t.now)} im letzten halben Jahr, {t.year_ago === 0 ? "im selben Halbjahr davor keine" : `ein Jahr davor ${t.year_ago}`}.
          </p>
          <TopicCurve key={t.label} counts={t.counts} ends={data.curve_ends} className="mt-4 flex-1" />
        </div>
        <div className="flex flex-col rounded-xl bg-card px-4 pb-4 pt-3">
          <h5 className="text-sm font-semibold text-foreground">Zuletzt auf der Tagesordnung</h5>
          <ul className="mt-1 divide-y divide-border/60">
            {t.items.map((i) => <li key={`${i.ksinr}-${i.item_number}`}><ItemLink item={i} /></li>)}
          </ul>
          <p className="mt-auto flex flex-wrap gap-x-5 gap-y-1 pt-3 text-sm font-medium">
            <Link href={`/topics?neu=${encodeURIComponent(t.label)}`} className="inline-flex items-center gap-1 text-primary hover:underline">
              <Plus className="h-3.5 w-3.5" aria-hidden />Thema folgen
            </Link>
            <Link href={`/council?tab=decisions&q=${encodeURIComponent(t.label)}`} prefetch={false} className="text-primary hover:underline">
              Beschlüsse dazu
            </Link>
          </p>
        </div>
      </div>
    </section>
  );
}
