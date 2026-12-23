"use client";

import { useEffect } from "react";
import { AnalyseReiter, ANALYSE_FRAGEN, type AnalysisSub } from "@/components/analyse-reiter";
import { FrageChips } from "@/components/frage-chips";
import { TRENDS_URL } from "@/components/trends/frame";
import { TrendsSkeleton } from "@/components/trends/skeleton";
import { ChartSkeleton, PageHeader, TableSkeleton } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { useFeature } from "@/lib/features";
import { usePreload } from "@/lib/use-fetch";

/** The code of each view, loaded when it is opened. */
export const ANALYSIS_CODE = {
  trends: () => import("@/components/trends/view").then((m) => m.TrendsView),
  parties: () => import("@/components/parties/view").then((m) => m.PartiesView),
  personen: () => import("@/components/roster/view").then((m) => m.PeopleView),
  ziele: () => import("@/components/council-goals").then((m) => m.GoalsView),
};

/** Everything around a view of the analysis: title, tabs, questions. */
export function AnalysisPage({ sub, children }: { sub: AnalysisSub; children: React.ReactNode }) {
  const plans = useFeature("plaene");
  return (
    <div>
      <PageHeader title="Analyse" description={`Trends, Parteien, Personen und ${plans ? "Pläne" : "Ziele"} im Überblick.`} />
      <div className="mt-4">
        {/* Die Leiste steht AUSSERHALB des Stapels und bringt ihren Abstand
            selbst mit: Am Schreibtisch gibt es sie nicht (dort führt das
            Untermenü der Seitenleiste), und als ausgeblendeter erster Platz im
            Stapel ließe sie 16 px Lücke über den Fragen stehen. */}
        <AnalyseReiter aktiv={sub} className="mb-4" />
        <div className="space-y-4">
          {/* Die Auswertungen sind das, was Neue nach dem Wahlabend als Erstes
              anklicken (BartVZ, Neele — Auswertung 17.09.2026), und dort endete
              es. Zwei Fragen je Reiter, die die Zahlen darunter zur Sprache bringen. */}
          <FrageChips fragen={ANALYSE_FRAGEN[sub]} />
          {children}
        </div>
      </div>
    </div>
  );
}

/** What stands in the place of a view until its code AND its data are there:
 *  one picture for both, so that nothing changes in between. */
export function AnalysisSkeleton({ sub }: { sub: AnalysisSub }) {
  if (sub === "trends") return <TrendsSkeleton />;
  return <div className="py-4">{sub === "personen" ? <TableSkeleton rows={8} cols={4} /> : <ChartSkeleton bars={sub === "parties" ? 8 : 6} />}</div>;
}

/** The analysis while the page itself is still on its way. Asks for the code at
 *  once, and for the data as soon as it is clear who is there. */
export function AnalysisPlaceholder({ sub }: { sub: AnalysisSub }) {
  const { user } = useAuth();
  useEffect(() => { void ANALYSIS_CODE[sub]().catch(() => {}); }, [sub]);
  usePreload([!!user && sub === "trends" && TRENDS_URL]);
  return <AnalysisPage sub={sub}><AnalysisSkeleton sub={sub} /></AnalysisPage>;
}
