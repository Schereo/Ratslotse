"use client";

import { useState, type CSSProperties } from "react";
import Link from "next/link";
import { ArrowDown, ArrowUp, Plus } from "lucide-react";
import { ScrollZeile } from "@/components/ui/scroll-zeile";
import { reportUiEvent } from "@/lib/ui-events";
import { cn, formatDate } from "@/lib/utils";
import { FieldIcon, fieldColour } from "./field-icon";
import { Head, LATEST, STAGE, STAGE_SPLIT, TILE, TILES } from "./frame";
import { ItemLink } from "./item-link";
import { MiniCurve, sessions, TopicCurve } from "./topic-curve";
import type { Overview } from "./view";

type Topic = Overview["rising"][number];

function Tile({ t, up, at, chosen, onChoose }: { t: Topic; up: boolean; at: number; chosen: boolean; onChoose: () => void }) {
  const Arrow = up ? ArrowUp : ArrowDown;
  // Under the pointer the small curve draws itself once more.
  const [again, setAgain] = useState(0);
  return (
    // `relative`: the sr-only text would otherwise escape the scrolling row and widen the page.
    <button type="button" aria-pressed={chosen} onClick={onChoose} onPointerEnter={(e) => { if (e.pointerType === "mouse") setAgain(again + 1); }}
      style={fieldColour(t.field)}
      className={cn(TILE, "relative text-left transition-[border-color,box-shadow,transform] duration-fluss ease-out-strong maus:hover:-translate-y-0.5 maus:hover:shadow-md",
        chosen ? "border-[hsl(var(--field))] shadow-sm ring-1 ring-[hsl(var(--field))]" : "border-transparent hover:border-[hsl(var(--field)/0.45)]")}>
      {/* The tile itself already stood there while loading, only what is on it comes in. */}
      <span style={{ animationDelay: `${at * 45}ms` }} className="gb-einblenden block">
        <span className="block truncate text-sm font-semibold text-foreground">{t.label}</span>
        <span className="mt-1 flex items-end gap-3">
          <span className="flex items-center gap-0.5 font-display text-2xl font-bold leading-none tabular-nums text-foreground">
            {t.now}
            <span aria-hidden className="overflow-hidden">
              <Arrow style={{ "--from-y": up ? "110%" : "-110%", animationDelay: `${at * 45 + 500}ms` } as CSSProperties}
                className="gb-schub h-4 w-4 text-[hsl(var(--field))]" strokeWidth={3} />
            </span>
            <span className="sr-only">{up ? "häufiger" : "seltener"} als sonst</span>
          </span>
          <MiniCurve key={again} counts={t.counts} delay={again ? 0 : at * 45} className="h-8 min-w-0 flex-1" />
        </span>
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
    <section aria-labelledby="bewegung" style={fieldColour(t.field)} className={STAGE}>
      <Head of="movements" id="bewegung"> {formatDate(data.since)}.</Head>
      <ScrollZeile className={TILES}>
        {all.map((a, i) => <Tile key={a.t.label} {...a} at={i} chosen={a.t.label === chosen} onChoose={() => choose(a.t.label)} />)}
      </ScrollZeile>
      <div className={STAGE_SPLIT}>
        <div className="flex flex-col">
          <h4 className="flex items-center gap-3 font-display text-3xl font-bold leading-tight tracking-tight text-foreground">
            <FieldIcon field={t.field} className="h-10 w-10 rounded-xl bg-[hsl(var(--field))] text-card [&>svg]:h-5 [&>svg]:w-5" />
            <span className="min-w-0 [overflow-wrap:anywhere]">{t.label}</span>
          </h4>
          <p className="mt-1 text-quelle text-foreground">
            {sessions(t.now)} im letzten halben Jahr, {t.year_ago === 0 ? "im selben Halbjahr davor keine" : `ein Jahr davor ${t.year_ago}`}.
          </p>
          <TopicCurve label={t.label} counts={t.counts} ends={data.curve_ends} subjects={t.subjects} className="mt-4 flex-1" />
        </div>
        <div className={LATEST}>
          <h5 className="text-sm font-semibold text-foreground">Zuletzt auf der Tagesordnung</h5>
          <ul key={t.label} className="gb-einblenden mt-1 divide-y divide-border/60">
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
