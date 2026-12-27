"use client";

// The top of /haushalt with the switch `haushalt-kompakt`: board, ways into the
// section, then the picture of the areas.
//
// The board keeps the headline and the three sums and hands the bars to a panel
// of their own below the ways. With both in one card, the first way began at
// 880 px on a computer and five screens down on a phone; now headline, sums and
// all six ways stand on the first screen of both.

import type { ReactNode } from "react";
import { BoardChart } from "@/components/haushalt/board-chart";
import { OverviewWays } from "@/components/haushalt/overview-ways";
import { Tafel, type TafelJahr } from "@/components/haushalt/tafel";
import { useErklaerAnker } from "@/lib/erklaer-anker";

export function OverviewTop({ jahre, year, vergleich, entwurf, quelle, entwurfAuswertung, vollzug }: {
  jahre: TafelJahr[];
  year: number;
  vergleich: number | null;
  entwurf: boolean;
  /** The line naming the source of the chart. */
  quelle: ReactNode;
  /** Draft against last year's plan — only while a draft is shown. */
  entwurfAuswertung: ReactNode;
  /** What the administration expects for the running year. */
  vollzug: ReactNode;
}) {
  const anker = useErklaerAnker("bereiche", "Einnahmen und Ausgaben nach Bereich");
  return (
    <>
      <Tafel jahre={jahre} year={year} kurz />
      <OverviewWays />
      {/* The anchor and the heading are for Lotti, too: without them she took a
          marked row for part of the board above. */}
      <section {...anker} aria-labelledby="bereiche-titel" className="hh-tafel rounded-2xl p-4 sm:p-6">
        <h2 id="bereiche-titel" className="sr-only">Einnahmen und Ausgaben {year} nach Bereich</h2>
        <BoardChart jahre={jahre} year={year} vergleich={vergleich} entwurf={entwurf} />
      </section>
      {quelle}
      {entwurfAuswertung}
      {vollzug}
    </>
  );
}
