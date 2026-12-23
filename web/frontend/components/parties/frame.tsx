import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/** What the page and its skeleton have in common: address, headings, grids. */

export const PAGE = "space-y-4 @container";
export const STAGE = "grid items-center gap-x-8 gap-y-4 p-4 sm:p-5 @2xl:grid-cols-[270px_minmax(0,1fr)]";
export const LIST = "px-4 py-1.5 sm:px-5";
export const PAIR = "grid gap-4 @4xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]";
export const AMENDMENT_ROW = "grid grid-cols-[7.5rem_minmax(0,1fr)_4.5rem] items-center gap-3 text-sm";
const COLUMNS = "grid grid-cols-[minmax(0,1fr)_2.75rem_3.5rem_1rem] items-center gap-x-3 @2xl:grid-cols-[13rem_3rem_4rem_minmax(0,1fr)_1rem]";
export const ROW = cn(COLUMNS, "group min-h-11 w-full py-2.5 text-left text-sm");
/** The newest motion: below the name on a phone, a column of its own from tablet width on. */
export const NEWEST = "order-last col-span-4 mt-0.5 min-w-0 truncate pl-4 text-meta text-muted-foreground @2xl:order-none @2xl:col-span-1 @2xl:mt-0 @2xl:pl-3 @2xl:text-sm";
/** Of the points of dispute, so many stand there at first. */
export const FIRST_DISPUTES = 3;
export const STANCES = [["for", "dafür"], ["partly", "teils"], ["against", "dagegen"]] as const;

export function PageHead({ line, children }: { line: ReactNode; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h2 className="font-display text-xl font-bold tracking-tight text-foreground">Parteien</h2>
        <p className="mt-0.5 text-sm text-muted-foreground">{line}</p>
      </div>
      {children}
    </div>
  );
}

export function StageTitle() {
  return <h3 className="font-display text-base font-semibold text-foreground">Was gerade von wem kommt</h3>;
}

export function ListHead() {
  return (
    <div aria-hidden className={cn(COLUMNS, "border-b border-border/60 py-2 text-xs text-muted-foreground")}>
      <span>Fraktion oder Gruppe</span>
      <span className="text-right">Sitze</span>
      <span className="text-right">Anträge</span>
      <span className="hidden @2xl:block @2xl:pl-3">Neuester Antrag</span>
      <span />
    </div>
  );
}

export function AloneTitle() {
  return <h3 id="ohne-fraktion" className="border-y border-border/60 pb-2 pt-5 text-xs font-normal text-muted-foreground">Ohne Fraktion</h3>;
}

export function DisputesHead() {
  return (
    <>
      <h3 className="font-display text-base font-semibold text-foreground">Wo die Programme auseinandergehen</h3>
      <p className="mt-0.5 text-sm text-muted-foreground">
        Aus den Wahlprogrammen 2026, beim BSW aus dem Rahmenprogramm für Niedersachsen. Zukunft Oldenburg hat kein gemeinsames Programm.
      </p>
    </>
  );
}

export function AmendmentsHead({ years }: { years: ReactNode }) {
  return (
    <>
      <h3 className="font-display text-base font-semibold text-foreground">Wessen Änderungen der Rat übernahm</h3>
      <p className="mt-0.5 text-sm text-muted-foreground">
        Angenommene Änderungsanträge im Rat, {years}. Gemeinsame zählen für jede
        beteiligte Fraktion, Listen zum Haushalt einmal im Jahr.
      </p>
    </>
  );
}
