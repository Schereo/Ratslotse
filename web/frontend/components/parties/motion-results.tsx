"use client";

import { useState } from "react";
import { Card } from "@/components/ui";
import { useImBild } from "@/lib/use-im-bild";
import { cn } from "@/lib/utils";
import { PartyDot } from "./seat-arc";
import type { Overview } from "./view";

type Previous = Overview["previous"];
type Result = keyof Previous["factions"][number]["results"];

const ROW = "grid grid-cols-[7.5rem_minmax(0,1fr)_5.25rem] items-center gap-3 text-sm";

/** From the left: what got through, what was answered, what is open, what failed. */
const RESULTS: { key: Result; label: string; fill: string }[] = [
  { key: "accepted", label: "beschlossen", fill: "bg-primary" },
  { key: "noted", label: "zur Kenntnis", fill: "bg-primary/35" },
  { key: "open", label: "vertagt oder ohne Beschluss", fill: "bg-muted-foreground/25" },
  { key: "rejected", label: "abgelehnt", fill: "bg-destructive/80" },
];

/** What became of the motions of the last term, counted in `council/faction_motions.py: result_of`.
 *  The bar is all motions of a party; the number on the right follows the legend. */
export function MotionResults({ previous }: { previous: Previous }) {
  const [box, inView] = useImBild<HTMLUListElement>();
  // Passing over the legend shows a result for the moment, a tap keeps it.
  const [kept, setKept] = useState<Result>("accepted");
  const [over, setOver] = useState<Result | null>(null);
  const shown = over ?? kept;
  const word = RESULTS.find((r) => r.key === shown)?.label;
  const rows = previous.factions
    .map((f) => ({ ...f, all: RESULTS.reduce((n, r) => n + f.results[r.key], 0) }))
    .filter((f) => f.all > 0);
  return (
    <Card className="self-start p-4 sm:p-5">
      <h3 className="font-display text-base font-semibold text-foreground">Was aus den Anträgen wurde</h3>
      <p className="mt-0.5 text-sm text-muted-foreground">
        Ohne Umbesetzungen in Ausschüssen. Gemeinsame zählen für jede beteiligte Partei. „Zur Kenntnis“ heißt meist: Der gewünschte Bericht kam.
      </p>
      <div role="group" aria-label="Ergebnis hervorheben" className="-mx-2 mt-2 flex flex-wrap" onPointerLeave={() => setOver(null)}>
        {RESULTS.map((r) => (
          <button key={r.key} type="button" aria-pressed={kept === r.key} onClick={() => { setKept(r.key); setOver(null); }}
            onPointerEnter={(e) => { if (e.pointerType === "mouse") setOver(r.key); }}
            className={cn("inline-flex min-h-7 items-center gap-1.5 rounded-md px-2 text-xs transition-colors duration-fluss",
              shown === r.key ? "bg-muted text-foreground" : "text-muted-foreground")}>
            <span aria-hidden className={cn("h-2.5 w-2.5 rounded-[3px]", r.fill)} />{r.label}
          </button>
        ))}
      </div>
      <ul ref={box} className="mt-3 space-y-2.5">
        {rows.map((f, i) => (
          <li key={f.key} className={ROW}>
            <span className="flex items-center gap-2 font-medium text-foreground">
              <PartyDot color={f.color} colorDark={f.color_dark} />{f.short}
            </span>
            <span aria-hidden style={{ transitionDelay: `${i * 40}ms`, transform: inView ? "none" : "scaleX(0)" }}
              className="flex h-3 origin-left gap-px overflow-hidden rounded-full transition-transform duration-500 ease-out-strong motion-reduce:transition-none">
              {RESULTS.map((r) => f.results[r.key] > 0 && (
                <span key={r.key} style={{ width: `${(100 * f.results[r.key]) / f.all}%` }}
                  className={cn("h-full transition-opacity duration-fluss", r.fill, shown !== r.key && "opacity-40")} />
              ))}
            </span>
            <span className="whitespace-nowrap text-right tabular-nums">
              {f.results[shown]} von {f.all}<span className="sr-only"> {word}</span>
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}
