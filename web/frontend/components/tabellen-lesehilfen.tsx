/**
 * The reading aids of a table of values — shared by the table block of the
 * research report (`bericht-bausteine.tsx`) and the Markdown table in the
 * quick answer (`qa-bausteine.tsx`). The server works them out
 * (`council/report_table.py`); this only draws them (DESIGNSPRACHE, Tabelle).
 */
import { ArrowDown, ArrowUp } from "lucide-react";
import type { ReactNode } from "react";

import type { TabellenAuswertung } from "@/lib/bausteine";
import { cn } from "@/lib/utils";

/** Direction of a change, no verdict — the colours of the budget's number table (`haushalt/zahlen-tabelle.tsx`). */
export const RICHTUNG = {
  1: "text-emerald-700 dark:text-emerald-400",
  0: "text-muted-foreground",
  [-1]: "text-signal-ink",
} as const;

/** The highest value of a column on a primary tint with an arrow up, the lowest outlined with an arrow down. */
export function Marke({ art, children }: { art: "max" | "min"; children: ReactNode }) {
  const Pfeil = art === "max" ? ArrowUp : ArrowDown;
  return (
    // The negative margin puts the digits back in line with the unmarked cells above and below.
    <span className={cn("-my-0.5 -mr-1.5 inline-flex items-center gap-0.5 rounded-md px-1.5 py-0.5 sm:gap-1",
      art === "max" ? "bg-primary/10 font-semibold text-primary" : "border border-border bg-card font-medium text-foreground")}>
      <Pfeil aria-hidden className="h-3 w-3" strokeWidth={2.5} />
      <span className="sr-only">{art === "max" ? "größter Wert: " : "kleinster Wert: "}</span>
      {children}
    </span>
  );
}

/** Uses a change in percentage points somewhere? Then the legend says what „Pkt.“ means. */
export function mitPunkten(a: TabellenAuswertung): boolean {
  return a.spalten.some((s) => s?.delta.some((x) => x?.text.includes("Pkt.")));
}

/** What the marks mean, said once — a graphic without its key is a riddle. */
export function TabellenLegende({ a, className }: { a: TabellenAuswertung; className?: string }) {
  if (!a.marken && !a.zwischen) return null;
  return (
    <span className={cn("flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-muted-foreground", className)}>
      {a.marken && (
        <span className="inline-flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="inline-flex items-center gap-1 rounded-md bg-primary/10 px-1.5 py-0.5 font-semibold text-primary">
            <ArrowUp aria-hidden className="h-3 w-3" strokeWidth={2.5} />größter
          </span>
          <span className="inline-flex items-center gap-1 rounded-md border border-border bg-card px-1.5 py-0.5 font-medium text-foreground">
            <ArrowDown aria-hidden className="h-3 w-3" strokeWidth={2.5} />kleinster
          </span>
          Wert der Spalte
        </span>
      )}
      {a.zwischen && (
        <span>Zwischen den Zeilen: Abstand und Veränderung{mitPunkten(a) && " (Pkt. = Prozentpunkte)"}</span>
      )}
    </span>
  );
}
