import type { ReactNode } from "react";
import { Diamond, MarkGlyph } from "@/components/plans/time-band";
import { cn } from "@/lib/utils";

/** What the overview and its skeleton have in common: address, headings, grids. */

export const PAGE = "space-y-5";
export const STAGE = "hh-tafel @container/head rounded-[18px] p-4 sm:p-6";
export const COUNTERS = "flex flex-wrap gap-x-7 gap-y-2";
export const COUNT = "block font-display text-[30px] font-bold tabular-nums leading-none text-foreground";
export const COUNT_LABEL = "mt-1 block text-meta text-muted-foreground";
/** Around today: what was reported last on the left, what the plans name next on
 *  the right. Narrow it runs downwards, with today between the two. */
export const AROUND = "relative mt-6 @3xl/head:mt-9 @3xl/head:grid @3xl/head:grid-cols-2";
export const AROUND_SIDE = "flex flex-col @3xl/head:grid @3xl/head:grid-cols-2";
export const AROUND_ITEM = "relative block pb-4 pl-6 @3xl/head:h-full @3xl/head:pb-0 @3xl/head:pl-0 @3xl/head:pr-4 @3xl/head:pt-7";
export const CHIPS = "-mx-1 flex gap-1.5 px-1 py-1 sm:flex-wrap";
export const GROUP = "@container scroll-mt-20 overflow-clip rounded-2xl border border-border bg-card shadow-sm";
/** Text · Zeitband · Berichtslage. Schmal untereinander, ab Tablet-Breite
 *  steht das Band neben dem Text, breit bekommt die Berichtslage ihre Spalte.
 *  Kopfzeile, Feld-Zeilen und Plan-Zeilen teilen sich diese Spalten — nur so
 *  liegen die Jahreslinien von Zeile zu Zeile übereinander. */
export const COLUMNS = "grid grid-cols-1 @2xl:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] @5xl:grid-cols-[minmax(0,22rem)_minmax(0,1fr)_13rem]";
export const LANE_CELL = "px-4 @2xl:col-start-2 @2xl:row-start-1 @2xl:px-3";
export const TITLE_CELL = "min-w-0 px-4 pb-1.5 pt-3 @2xl:col-start-1 @2xl:row-start-1 @5xl:pb-3";
export const LANE_ROWS = "@2xl:row-span-2 @5xl:row-span-1";
export const LANE = "h-8 @2xl:h-full @2xl:min-h-11";
export const REPORT_CELL = "flex min-w-0 items-start gap-2 px-4 pb-3 pt-1.5 @2xl:col-start-1 @2xl:row-start-2 @2xl:pt-0 @5xl:col-start-3 @5xl:row-start-1 @5xl:pt-3";
/** The heading of a policy field between the rows. */
export const FIELD = "flex items-center gap-2.5 px-4 pb-1.5 pt-5 text-[15px] font-semibold text-foreground";
/** What a row says below its title. */
export const TIMING = "mt-0.5 text-meta text-muted-foreground";

export const COUNTER_LABELS = {
  running: "laufen",
  preparing: "in Arbeit",
  ended: "abgelaufen oder abgelöst",
};

export function StageHead({ howCounted, children }: { howCounted: ReactNode; children: ReactNode }) {
  return (
    <div className="grid gap-x-10 gap-y-4 @4xl/head:grid-cols-[minmax(0,1fr)_auto] @4xl/head:items-end">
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
  );
}

/** One side of today. The line is whole up to today and dashed after it, as a
 *  dashed edge means "not yet" everywhere. */
export function AroundSide({ title, next, children }: { title: string; next?: boolean; children: ReactNode }) {
  return (
    <div className="relative min-w-0">
      <h3 className={cn("mb-3 text-sm font-semibold text-foreground", next && "@3xl/head:pl-5")}>{title}</h3>
      <div className="relative">
        <span aria-hidden className={cn("absolute bottom-0 left-[5px] top-0 border-l-2 @3xl/head:bottom-auto @3xl/head:right-0 @3xl/head:left-0 @3xl/head:top-[5px] @3xl/head:border-l-0 @3xl/head:border-t-2",
          next ? "border-dashed border-primary/45" : "border-primary/45")} />
        <ul className={cn(AROUND_SIDE, next && "@3xl/head:pl-5")}>{children}</ul>
      </div>
    </div>
  );
}

/** Today between the two sides: across the line on a phone, upright beside it. */
export function AroundToday() {
  return (
    <div aria-hidden className="my-3 flex items-center gap-2 text-xs font-semibold leading-none text-orange-800 dark:text-orange-300 @3xl/head:absolute @3xl/head:-top-4 @3xl/head:bottom-0 @3xl/head:left-1/2 @3xl/head:my-0 @3xl/head:-translate-x-1/2 @3xl/head:flex-col @3xl/head:gap-1">
      heute<span className="h-[2px] flex-1 rounded-full bg-signal @3xl/head:h-auto @3xl/head:w-[2px]" />
    </div>
  );
}

/** One report or date on the line. */
export function AroundItem({ when, plan, what, next }: { when: ReactNode; plan: ReactNode; what: ReactNode; next?: boolean }) {
  return (
    <>
      <span aria-hidden className="absolute left-0 top-1 flex h-3 w-3 items-center justify-center @3xl/head:top-0">
        {next ? <Diamond large /> : <span className="h-3 w-3 rounded-full bg-primary ring-2 ring-background" />}
      </span>
      <span className="block text-meta tabular-nums text-muted-foreground">{when}</span>
      <span className="mt-0.5 block hyphens-auto break-words text-[15px] font-semibold leading-snug text-foreground group-hover/a:text-primary group-hover/a:underline">{plan}</span>
      <span className="mt-0.5 line-clamp-2 break-words text-meta text-muted-foreground">{what}</span>
    </>
  );
}

/** The signs of the time band, with the shapes the band uses: the three that
 *  stand on every other band, the rest behind "Alle Zeichen". */
export function Legend({ all }: { all?: boolean }) {
  const item = "inline-flex items-center gap-1.5 whitespace-nowrap";
  const band = "inline-block h-3 w-6 rounded-full";
  return (
    <ul aria-label={all ? "Alle Zeichen der Zeitbänder" : "Legende der Zeitbänder"} className={cn("text-meta text-muted-foreground", all ? "grid gap-y-2" : "flex flex-wrap gap-x-4 gap-y-1")}>
      <li className={item}><span className={cn(all && "flex w-6 justify-center")}><MarkGlyph kind="adoption" oral={false} look="adopted" className="h-3.5" /></span> Beschluss</li>
      <li className={item}><span className={cn(all && "flex w-6 justify-center")}><MarkGlyph kind="report" oral={false} look="adopted" /></span> Bericht</li>
      <li className={item}><span className={cn(all && "flex w-6 justify-center")}><Diamond /></span> Überprüfung vorgesehen</li>
      {all && (
        <>
          <li className={item}><span className="flex w-6 justify-center"><MarkGlyph kind="report" oral look="adopted" /></span> Bericht mündlich, ohne Text</li>
          <li className={item}><span className={cn(band, "bg-primary/25")} aria-hidden /> beschlossen</li>
          <li className={item}><span className={cn(band, "bg-muted-foreground/20")} aria-hidden /> zur Kenntnis genommen</li>
          <li className={item}><span className={cn(band, "border-[1.5px] border-dashed border-primary/60")} aria-hidden /> in Arbeit</li>
          <li className={item}>
            <span className={cn(band, "rounded-r-none bg-primary/30 [mask-image:linear-gradient(to_right,black,transparent)]")} aria-hidden />
            ohne Enddatum
          </li>
          <li className={item}><span className="inline-block h-[2px] w-6 rounded-full bg-muted-foreground/45" aria-hidden /> Vorgänger</li>
        </>
      )}
    </ul>
  );
}
