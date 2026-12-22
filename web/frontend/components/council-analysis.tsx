"use client";

import { useEffect } from "react";
import { useSearchParams, useRouter } from "next/navigation";
import { FrageChips } from "@/components/frage-chips";
import { TrendsView } from "@/components/council-trends";
import { GoalsView } from "@/components/council-goals";
import { PlansView } from "@/components/council-plans";
import { useFeature } from "@/lib/features";
import { PartiesView } from "@/components/parties/view";
import { PersonenView } from "@/components/council-members";
import { AnalyseReiter, ANALYSE_FRAGEN, analysisSub } from "@/components/analyse-reiter";

// Reiterleiste, Unterreiter und ihre Fragen stehen seit 11/2026 in
// components/analyse-reiter.tsx — die Ideen-Seite braucht nur die Leiste und
// zog vorher mit ihr den ganzen Analyse-Code mit.

export function AnalysisTab() {
  const sp = useSearchParams();
  const router = useRouter();
  // „Pläne der Stadt“ ersetzt hinter dem Schalter die Ziel-Seite (docs/plan-ziele-plaene.md).
  const plaene = useFeature("plaene");
  const sub = analysisSub(sp.get("sub"));
  // Den Reiter „Finanzen“ gibt es seit 11/2026 nicht mehr: Er summierte die
  // Euro-Beträge aus Beschlusstexten, der Haushalt zeigt die echten Zahlen
  // (Tims Entscheidung 09.11.2026). Alte Links landen dort statt bei Trends.
  const alterFinanzLink = sp.get("sub") === "finanzen";
  useEffect(() => {
    if (alterFinanzLink) router.replace("/haushalt");
  }, [alterFinanzLink, router]);

  return (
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
        {sub === "parties" ? <PartiesView /> : sub === "personen" ? <PersonenView />
          : sub === "trends" ? <TrendsView /> : plaene ? <PlansView /> : <GoalsView />}
      </div>
    </div>
  );
}
