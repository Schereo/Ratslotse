import type { ReactNode } from "react";
import { Diamond, MarkGlyph } from "@/components/plans/time-band";
import { cn } from "@/lib/utils";
import { Kicker } from "./parts";

/** What the overview and its skeleton have in common: address, headings, grids. */

export const PAGE = "space-y-5";
export const STAGE = "@container/head rounded-[18px] border border-primary/15 bg-primary/[0.04] p-4 sm:p-6";
export const COUNTERS = "flex flex-wrap gap-x-7 gap-y-2";
export const COUNT = "block font-display text-[30px] font-bold tabular-nums leading-none text-foreground";
export const COUNT_LABEL = "mt-1 block text-meta text-muted-foreground";
export const LISTS = "mt-5 grid gap-3 @3xl/head:grid-cols-2";
export const HEAD_ROW = "flex gap-3 px-3.5 py-2";
export const WHEN = "w-[5.25rem] shrink-0 pt-px font-mono text-meta text-muted-foreground";
/** Schmal nur die ersten zwei: Auf dem Handy ist der Kopf sonst länger als ein Bildschirm. */
export const ONLY_WIDE = "hidden @3xl/head:block";
export const CHIPS = "-mx-1 flex gap-1.5 px-1 py-1 sm:flex-wrap";
export const GROUP = "@container scroll-mt-20 overflow-clip rounded-2xl border border-border bg-card shadow-sm";
/** Text · Zeitband · Berichtslage. Schmal untereinander, ab Tablet-Breite
 *  steht das Band neben dem Text, breit bekommt die Berichtslage ihre Spalte.
 *  Kopfzeile, Feld-Zeilen und Plan-Zeilen teilen sich diese Spalten — nur so
 *  liegen die Jahreslinien von Zeile zu Zeile übereinander. */
export const COLUMNS = "grid grid-cols-1 @2xl:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] @5xl:grid-cols-[minmax(0,23rem)_minmax(0,1fr)_17.5rem]";
export const LANE_CELL = "px-4 @2xl:col-start-2 @2xl:row-start-1 @2xl:px-3";
export const TITLE_CELL = "min-w-0 px-4 pb-1.5 pt-3 @2xl:col-start-1 @2xl:row-start-1 @5xl:pb-3";
export const LANE_ROWS = "@2xl:row-span-2 @5xl:row-span-1";
export const LANE = "h-7 @2xl:h-full @2xl:min-h-11";
export const REPORT_CELL = "flex min-w-0 items-start gap-2 px-4 pb-3 pt-1.5 @2xl:col-start-1 @2xl:row-start-2 @2xl:pt-0 @5xl:col-start-3 @5xl:row-start-1 @5xl:pt-3";
export const FIELD = "px-4 py-1.5 font-mono text-[10.5px] font-medium uppercase tracking-[0.1em] text-muted-foreground";

export const COUNTER_LABELS = {
  running: "laufen",
  preparing: "in Arbeit",
  ended: "abgelaufen oder abgelöst",
};

export function StageHead({ date, howCounted, children }: { date: ReactNode; howCounted: ReactNode; children: ReactNode }) {
  return (
    <>
      <Kicker>Pläne der Stadt · Stand {date}</Kicker>
      <div className="mt-2 grid gap-x-10 gap-y-4 @4xl/head:grid-cols-[minmax(0,1fr)_auto] @4xl/head:items-end">
        <div className="min-w-0">
          <h2 id="plans-title" className="font-display text-[22px] font-bold leading-tight text-foreground sm:text-[28px]">
            Was sich Oldenburg vorgenommen hat
          </h2>
          <p className="mt-1.5 max-w-[60ch] text-hinweis text-muted-foreground">
            Zu jedem Plan: wann er beschlossen wurde, wie lange er läuft und was die Verwaltung dem
            Rat seither berichtet hat. {howCounted}
          </p>
        </div>
        {children}
      </div>
    </>
  );
}

export function HeadBox({ kicker, children }: { kicker: string; children: ReactNode }) {
  return (
    <div className="min-w-0 rounded-xl border border-border bg-card">
      <Kicker className="px-3.5 pt-3">{kicker}</Kicker>
      <ul className="mt-1 divide-y divide-border/70">{children}</ul>
    </div>
  );
}

export function ViewLabel() {
  return <span className="shrink-0 pr-0.5 font-mono text-[10.5px] uppercase tracking-[0.08em] text-muted-foreground">Ansicht</span>;
}

/** Die Zeichen des Zeitbands, einmal erklärt — mit denselben Formen wie im Band. */
export function Legend() {
  const item = "inline-flex items-center gap-1.5 whitespace-nowrap";
  const band = "inline-block h-2.5 w-5 rounded-full";
  return (
    <ul aria-label="Legende der Zeitbänder" className="flex flex-wrap gap-x-4 gap-y-1 text-meta text-muted-foreground">
      <li className={item}><span className={cn(band, "border border-primary/45 bg-primary/20")} aria-hidden /> beschlossen</li>
      <li className={item}><span className={cn(band, "border border-muted-foreground/45 bg-muted-foreground/15")} aria-hidden /> zur Kenntnis genommen</li>
      <li className={item}><span className={cn(band, "border-[1.5px] border-dashed border-primary/60")} aria-hidden /> in Arbeit</li>
      <li className={item}>
        <span className={cn(band, "rounded-r-none border border-r-0 border-primary/45 bg-primary/20 [mask-image:linear-gradient(to_right,black,transparent)]")} aria-hidden />
        ohne Enddatum
      </li>
      <li className={item}><MarkGlyph kind="report" oral={false} look="adopted" /> Bericht</li>
      <li className={item}><MarkGlyph kind="report" oral look="adopted" /> mündlich, ohne Text</li>
      <li className={item}><MarkGlyph kind="adoption" oral={false} look="adopted" className="h-3" /> Beschluss</li>
      <li className={item}><Diamond /> Überprüfung vorgesehen</li>
      <li className={item}><span className="inline-block h-px w-5 bg-muted-foreground/60" aria-hidden /> Vorgänger</li>
    </ul>
  );
}
