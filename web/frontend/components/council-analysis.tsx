"use client";

import { useEffect } from "react";
import dynamic from "next/dynamic";
import { useSearchParams, useRouter } from "next/navigation";
import { analysisSub } from "@/components/analyse-reiter";
import { ANALYSIS_CODE, AnalysisPage, AnalysisSkeleton } from "@/components/analysis-page";
import { TRENDS_URL } from "@/components/trends/frame";
import { useFeature } from "@/lib/features";
import { usePreload } from "@/lib/use-fetch";

// Each view on its own: opening Trends used to load the code of all five, and
// the data were only asked for once it had arrived.
const TrendsView = dynamic(ANALYSIS_CODE.trends, { loading: () => <AnalysisSkeleton sub="trends" /> });
const PartiesView = dynamic(ANALYSIS_CODE.parties, { loading: () => <AnalysisSkeleton sub="parties" /> });
const PeopleView = dynamic(ANALYSIS_CODE.personen, { loading: () => <AnalysisSkeleton sub="personen" /> });
const GoalsView = dynamic(ANALYSIS_CODE.ziele, { loading: () => <AnalysisSkeleton sub="ziele" /> });
const PlansView = dynamic(() => import("@/components/council-plans").then((m) => m.PlansView), { loading: () => <AnalysisSkeleton sub="ziele" /> });

export function AnalysisTab() {
  const sp = useSearchParams();
  const router = useRouter();
  // „Pläne der Stadt“ ersetzt hinter dem Schalter die Ziel-Seite (docs/plan-ziele-plaene.md).
  const plaene = useFeature("plaene");
  const sub = analysisSub(sp.get("sub"));
  usePreload([sub === "trends" && TRENDS_URL]);
  // Den Reiter „Finanzen“ gibt es seit 11/2026 nicht mehr: Er summierte die
  // Euro-Beträge aus Beschlusstexten, der Haushalt zeigt die echten Zahlen
  // (Tims Entscheidung 09.11.2026). Alte Links landen dort statt bei Trends.
  const alterFinanzLink = sp.get("sub") === "finanzen";
  useEffect(() => {
    if (alterFinanzLink) router.replace("/haushalt");
  }, [alterFinanzLink, router]);

  return (
    <AnalysisPage sub={sub}>
      {sub === "parties" ? <PartiesView /> : sub === "personen" ? <PeopleView />
        : sub === "trends" ? <TrendsView /> : plaene ? <PlansView /> : <GoalsView />}
    </AnalysisPage>
  );
}
