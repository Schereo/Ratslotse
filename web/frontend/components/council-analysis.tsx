"use client";

import { useEffect, type ComponentType } from "react";
import dynamic from "next/dynamic";
import { useSearchParams, useRouter } from "next/navigation";
import { analysisSub } from "@/components/analyse-reiter";
import { AnalysisPage, useAnalysisData, useAnalysisView, VIEWS, type ViewName } from "@/components/analysis-page";

// Each view on its own: opening Trends used to load the code of all five, and
// the data were only asked for once it had arrived.
const COMPONENTS: Record<ViewName, ComponentType> = {
  trends: dynamic(VIEWS.trends.code, { loading: VIEWS.trends.Skeleton }),
  parties: dynamic(VIEWS.parties.code, { loading: VIEWS.parties.Skeleton }),
  personen: dynamic(VIEWS.personen.code, { loading: VIEWS.personen.Skeleton }),
  ziele: dynamic(VIEWS.ziele.code, { loading: VIEWS.ziele.Skeleton }),
  plaene: dynamic(VIEWS.plaene.code, { loading: VIEWS.plaene.Skeleton }),
};

export function AnalysisTab() {
  const sp = useSearchParams();
  const router = useRouter();
  const sub = analysisSub(sp.get("sub"));
  const { name, known } = useAnalysisView(sub);
  useAnalysisData(name, known);
  // Den Reiter „Finanzen“ gibt es seit 11/2026 nicht mehr: Er summierte die
  // Euro-Beträge aus Beschlusstexten, der Haushalt zeigt die echten Zahlen
  // (Tims Entscheidung 09.11.2026). Alte Links landen dort statt bei Trends.
  const alterFinanzLink = sp.get("sub") === "finanzen";
  useEffect(() => {
    if (alterFinanzLink) router.replace("/haushalt");
  }, [alterFinanzLink, router]);

  const View = known ? COMPONENTS[name] : VIEWS[name].Skeleton;
  return <AnalysisPage sub={sub}><View /></AnalysisPage>;
}
