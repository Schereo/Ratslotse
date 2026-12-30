"use client";

import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { AnalysisHead } from "@/components/analysis-head";
import { ANALYSE_FRAGEN, type AnalysisSub } from "@/components/analyse-reiter";
import { GoalsSkeleton } from "@/components/council-goals-skeleton";
import { FrageChips } from "@/components/frage-chips";
import { PartiesSkeleton } from "@/components/parties/skeleton";
import { PlansSkeleton } from "@/components/plans/skeleton";
import { PeopleSkeleton } from "@/components/roster/skeleton";
import { TrendsSkeleton } from "@/components/trends/skeleton";
import { FACTIONS_URL, GOALS_URL, PLANS_URL, ROSTER_URL, TOPICS_URL, TRENDS_URL } from "@/lib/analysis-urls";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { featureAktiv, useAppConfig, useConfigPending } from "@/lib/features";
import type { Topic } from "@/lib/types";
import { usePreload } from "@/lib/use-fetch";

/** A view of the analysis: its code, the address of its data, and what stands
 *  in its place until both are there. */
export const VIEWS = {
  trends: { code: () => import("@/components/trends/view").then((m) => m.TrendsView), data: TRENDS_URL, Skeleton: TrendsSkeleton },
  parties: { code: () => import("@/components/parties/view").then((m) => m.PartiesView), data: FACTIONS_URL, Skeleton: PartiesSkeleton },
  personen: { code: () => import("@/components/roster/view").then((m) => m.PeopleView), data: ROSTER_URL, Skeleton: PeopleSkeleton },
  ziele: { code: () => import("@/components/council-goals").then((m) => m.GoalsView), data: GOALS_URL, Skeleton: GoalsSkeleton },
  plaene: { code: () => import("@/components/council-plans").then((m) => m.PlansView), data: PLANS_URL, Skeleton: PlansSkeleton },
};
export type ViewName = keyof typeof VIEWS;

/** „Pläne der Stadt“ ersetzt hinter dem Schalter die Ziel-Seite, unter
 *  derselben Adresse (docs/plan-ziele-plaene.md). `known`: ob der Schalter
 *  schon geantwortet hat — bis dahin steht das Bild der Pläne da. */
export function useAnalysisView(sub: AnalysisSub): { name: ViewName; known: boolean } {
  const config = useAppConfig();
  const pending = useConfigPending();
  if (sub !== "ziele") return { name: sub, known: true };
  return { name: pending || featureAktiv(config.data, "plaene") ? "plaene" : "ziele", known: !pending };
}

/** Ask for the data of a view before its code has arrived. */
export function useAnalysisData(name: ViewName, ready: boolean) {
  usePreload([ready && VIEWS[name].data]);
  // How the council is sorted at first depends on the own districts.
  useQuery({ queryKey: ["topics"], queryFn: () => api.get<Topic[]>(TOPICS_URL), enabled: ready && name === "personen" });
}

/** Everything around a view of the analysis: title, tabs, questions. */
export function AnalysisPage({ sub, children }: { sub: AnalysisSub; children: React.ReactNode }) {
  return (
    <div>
      <AnalysisHead active={sub} className="mt-4" />
      <div className="mt-4 space-y-4">
        {/* Die Auswertungen sind das, was Neue nach dem Wahlabend als Erstes
            anklicken (BartVZ, Neele — Auswertung 17.09.2026), und dort endete
            es. Zwei Fragen je Reiter, die die Zahlen darunter zur Sprache bringen. */}
        <FrageChips fragen={ANALYSE_FRAGEN[sub]} />
        {children}
      </div>
    </div>
  );
}

/** The analysis while the page itself is still on its way. Asks for the code at
 *  once, and for the data as soon as it is clear who is there. */
export function AnalysisPlaceholder({ sub }: { sub: AnalysisSub }) {
  const { user } = useAuth();
  const { name, known } = useAnalysisView(sub);
  useEffect(() => { if (known) void VIEWS[name].code().catch(() => {}); }, [name, known]);
  useAnalysisData(name, known && !!user);
  const { Skeleton } = VIEWS[name];
  return <AnalysisPage sub={sub}><Skeleton /></AnalysisPage>;
}
