"use client";

// The picture on the board of /haushalt: bars or the 100-euro view where there
// is room to label them, a ranking everywhere else.
//
// Both are in the delivered page and CSS shows one of them. Measuring would
// mean the server guesses a width and the phone redraws the first screen.
//
// The limit is the width of the board, not of the window: from 896 px on every
// area above 8 % of the scale fits its short name into the bar (checked over
// all years); the smaller ones are named by the legend.

import { useState } from "react";
import { AreaRanking, HundredEuroRanking } from "@/components/haushalt/area-ranking";
import { Gegenbalken } from "@/components/haushalt/gegenbalken";
import { Steuereuro } from "@/components/haushalt/steuereuro";
import type { TafelJahr } from "@/components/haushalt/tafel";
import { Segmented } from "@/components/ui";

type View = "aus" | "ein" | "euro";

export function BoardChart({ jahre, year, vergleich, entwurf }: {
  jahre: TafelJahr[];
  year: number;
  vergleich: number | null;
  entwurf: boolean;
}) {
  // One choice for both widths: whoever turns the tablet keeps the 100 euros.
  const [view, setView] = useState<View>("aus");
  const zeilen = jahre.find((j) => j.year === year)?.zeilen ?? [];

  return (
    <div className="@container/board">
      <div className="@4xl/board:hidden">
        <Segmented value={view} onChange={setView} className="mb-4 max-w-md [&>button]:min-h-11 [&>button]:px-1" options={[
          { value: "aus", label: "Ausgaben" },
          { value: "ein", label: "Einnahmen" },
          { value: "euro", label: "Je 100\u00a0€" },
        ]} />
        {view === "euro"
          ? <HundredEuroRanking zeilen={zeilen} year={year} />
          : <AreaRanking jahre={jahre} year={year} vergleich={vergleich} side={view} />}
      </div>
      <div className="hidden @4xl/board:block">
        {view === "euro"
          ? <Steuereuro zeilen={zeilen} year={year} />
          : <Gegenbalken jahre={jahre} year={year} vergleich={vergleich} entwurf={entwurf} />}
        <div className="mt-5 flex justify-end border-t border-border pt-4">
          <Segmented value={view === "euro" ? "euro" : "balken"}
            onChange={(v) => setView(v === "euro" ? "euro" : "aus")}
            options={[
              { value: "balken", label: "Balken" },
              { value: "euro", label: "100-Euro-Ansicht" },
            ]} />
        </div>
      </div>
    </div>
  );
}
