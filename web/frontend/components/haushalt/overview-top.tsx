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
  return (
    <>
      <Tafel jahre={jahre} year={year} kurz />
      <OverviewWays />
      <section aria-label={`Bereiche im Haushalt ${year}`} className="hh-tafel rounded-2xl p-4 sm:p-6">
        <BoardChart jahre={jahre} year={year} vergleich={vergleich} entwurf={entwurf} />
      </section>
      {quelle}
      {entwurfAuswertung}
      {vollzug}
    </>
  );
}
