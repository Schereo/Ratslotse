import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/** What the page and its skeleton have in common: address, headings, grids. In
 *  a module of its own, because the skeleton stands there before the code of
 *  the charts has arrived — and a grid changed here changes in both. */

const HEADS = {
  movements: ["Was gerade öfter und seltener vorkommt", "Sitzungen mit dem Thema auf der Tagesordnung, seit dem"],
  word: ["Ein Wort durch die Jahre", "In wie vielen Sitzungen es auf der Tagesordnung stand."],
  newWords: ["Zum ersten Mal im Rat", "Ein Wort je Jahr, das vorher weder auf einer Tagesordnung noch in einem Protokoll stand."],
  divided: ["Worüber der Rat uneins ist", ""],
  debates: ["Worüber am meisten gesprochen wurde", "Wortbeiträge zu einem Punkt in einer Sitzung, letzte zwölf Monate."],
  evenings: ["Wie lange der Rat tagt", ""],
  follows: ["Der Rat folgt seinen Ausschüssen", ""],
  secondTries: ["Erst abgelehnt, später angenommen", "Fünf Beispiele aus dem Rat und wie viel Zeit dazwischen lag."],
  wordChanges: ["Wörter lösen sich ab", "In wie vielen Protokollen je Jahr das alte und das neue Wort steht."],
  subjects: ["Was immer wiederkommt", "Orte und Projekte, zu denen fast jedes Jahr etwas beschlossen oder berichtet wurde. Wo das Band am breitesten ist, ging es am häufigsten darum. Die Zahl rechts zählt alle seit 2006."],
  piles: ["Zuletzt entschieden", "Die wichtigsten Beschlüsse je Themenfeld, letzte zwölf Monate."],
} as const;

/** The heading of a block. `sign` stands behind the title; `children` continue
 *  the line below it, `text` replaces it, `level` is its place in the outline. */
export function Head({ of, id, sign, text, level = of === "newWords" ? 4 : 3, className, children }: {
  of: keyof typeof HEADS; id?: string; sign?: ReactNode; text?: string; level?: 2 | 3 | 4; className?: string; children?: ReactNode;
}) {
  const [title, usual] = HEADS[of];
  const line = text ?? usual;
  const H = `h${level}` as const;
  return (
    <>
      <H id={id} className={cn("font-display text-base font-semibold text-foreground", sign && "flex items-center gap-1.5", className)}>{title}{sign && <> {sign}</>}</H>
      {line && <p className="mt-0.5 text-sm text-muted-foreground">{line}{children}</p>}
    </>
  );
}

export const CONTESTED = "Mit den meisten Gegenstimmen beschlossen, letzte zwölf Monate";
export const PAGE = "space-y-4 @container";
export const PAIR = "grid gap-4 @4xl:grid-cols-2";
export const STAGE = "hh-tafel trend-stage rounded-[18px] p-4 sm:p-6";
export const TILES = "-mx-4 mt-4 flex gap-2 px-4 py-0.5 sm:-mx-6 sm:px-6 @2xl:mx-0 @2xl:grid @2xl:grid-cols-4 @2xl:px-0.5";
export const TILE = "w-40 shrink-0 rounded-xl border bg-card px-3 py-2.5 @2xl:w-auto";
export const STAGE_SPLIT = "mt-6 grid gap-x-8 gap-y-5 @4xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]";
export const LATEST = "flex flex-col rounded-xl bg-card px-4 pb-4 pt-3";
export const WORD_CHART = "min-h-[23rem]";
export const NEW_WORDS = "relative mt-4 grid grid-cols-2 gap-x-4 gap-y-3 @2xl:grid-cols-4 @4xl:flex @4xl:h-32 @4xl:gap-0";
export const DIVIDED_ROW = "grid grid-cols-[9.5rem_minmax(0,1fr)_3.5rem] gap-2 sm:gap-3";
export const EVENINGS = "grid gap-x-10 gap-y-5 p-4 sm:p-6 @3xl:grid-cols-[15rem_minmax(0,1fr)]";
export const FLOW = "h-44";
/** How much of that height the band of adopted templates takes, in percent. */
export const FLOW_BAND = 56;
export const TURN_ROW = "mt-1.5 grid grid-cols-[auto_minmax(0,1.5fr)_auto_minmax(0,1fr)] gap-x-2";
export const SPAN_ROW = "mt-2 grid grid-cols-[5.25rem_minmax(0,1fr)_6rem] items-center gap-x-2";
export const CHANGES = "mt-4 grid gap-x-8 gap-y-6 @2xl:grid-cols-2 @4xl:grid-cols-3";
export const CHANGE_CHART = "h-24";
export const SUBJECT_ROW = "grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 @2xl:grid-cols-[11rem_minmax(0,1fr)_4.5rem]";
export const PILES = "scrollbar-none -mx-4 mt-4 flex snap-x snap-mandatory scroll-px-4 gap-4 overflow-x-auto px-4 sm:-mx-6 sm:scroll-px-6 sm:px-6 @2xl:mx-0 @2xl:grid @2xl:grid-cols-2 @2xl:gap-x-5 @2xl:gap-y-6 @2xl:overflow-visible @2xl:px-0 @5xl:grid-cols-3";
export const PILE = "w-[min(19rem,82vw)] shrink-0 snap-start @2xl:w-auto";
/** The measures of a pile, in pixels: a sheet, what the second one shows of
 *  itself, and the edge of every further one. */
export const SHEET = 216, STRIP = 44, EDGE = 8;
export const pileHeight = (sheets: number) => SHEET + (sheets > 1 ? STRIP : 0) + Math.max(0, sheets - 2) * EDGE + 8;

/** The title of the page, the same before and after loading. */
export function PageHead() {
  return (
    <div>
      <h2 className="font-display text-xl font-bold tracking-tight text-foreground">Trends</h2>
      <p className="mt-0.5 text-sm text-muted-foreground">Was Rat und Ausschüsse beschäftigt, gezählt aus Tagesordnungen und Protokollen.</p>
    </div>
  );
}
