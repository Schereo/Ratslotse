import type { ReactNode } from "react";

/** What the page and its skeleton have in common: address, headings, grids. */

export const PAGE = "space-y-6";
export const SWITCH = "mt-3 grid w-full grid-cols-3 @2xl:flex @2xl:w-fit";
export const ROW = "grid gap-x-5 gap-y-1.5 border-t border-border py-3 first:border-t-0 @2xl:grid-cols-[10rem_minmax(0,1fr)]";
export const ROW_TITLE = "text-sm font-semibold leading-snug text-foreground @2xl:pt-2";
export const ROW_NOTE = "font-normal text-muted-foreground @2xl:block @2xl:text-xs";
export const PLATES = "flex flex-wrap gap-x-1.5 gap-y-2";
export const OTHERS = "pt-4 @container";
export const PEOPLE = "mt-3 grid gap-x-8 @xl:grid-cols-2";
export const PERSON = "flex min-h-11 items-center justify-between gap-3 py-1.5";
/** Rows at first; all 363 advisory members made the page 24,000 px long on a phone. */
export const FIRST = 12;

export function CouncilTitle({ count }: { count: ReactNode }) {
  return <h2 id="der-rat" className="font-display text-xl font-bold tracking-tight text-foreground">{count} Menschen, ein Rat</h2>;
}

export function OthersTitle() {
  return <h2 id="weitere-personen" className="font-display text-lg font-bold text-foreground">Weitere Personen</h2>;
}
