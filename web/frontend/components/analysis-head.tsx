"use client";

import { Suspense } from "react";
import { AnalyseReiter } from "@/components/analyse-reiter";
import { PageHeader } from "@/components/ui/page-header";
import type { AnalysisSection } from "@/lib/analysis-nav";
import { cn } from "@/lib/utils";

/** Title and tab bar of the analysis. The ideas and the elections are tabs of
 *  it too, on addresses of their own. */
export function AnalysisHead({ active, className }: { active: AnalysisSection; className?: string }) {
  return (
    <>
      <PageHeader title="Analyse" description="Zahlen und Übersichten zum Oldenburger Rat." />
      {/* Die Leiste bringt ihren Abstand selbst mit: Am Schreibtisch gibt es sie
          nicht (dort führt das Untermenü der Seitenleiste). Sie liest die
          Suchparameter, und die gibt es beim Bauen der statischen Seiten nicht. */}
      <Suspense fallback={<div className={cn("h-10 desk:hidden", className)} />}>
        <AnalyseReiter aktiv={active} className={className} />
      </Suspense>
    </>
  );
}
