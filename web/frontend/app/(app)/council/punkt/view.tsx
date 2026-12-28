"use client";

/* Ein Tagesordnungspunkt auf seiner eigenen Seite (Schalter `punkt-seite`,
   Plan `docs/plan-sitzungsseite-kurs.md`, Schritt 4). Gezeichnet wird sie in
   `components/council-detail/item-page.tsx`.

   Für Punkte ohne Protokoll-Beschluss. Hat der Punkt einen, steht oben ein
   Hinweis mit Link zur Beschluss-Seite — der Inhalt bleibt lesbar, niemand
   landet woanders als erwartet (Plan 3.9). */

import { notFound, useSearchParams } from "next/navigation";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { AbrufFehler } from "@/components/abruf-fehler";
import { ItemPage } from "@/components/council-detail/item-page";
import { CouncilDetailSkeleton } from "@/components/council-detail/skeleton";
import type { Punkt } from "@/components/session/item-sections";
import { istNichtGefunden } from "@/lib/api";
import { useAppConfig, useFeature } from "@/lib/features";
import { sitzungHref } from "@/lib/routes";
import { useFetch, type Initial } from "@/lib/use-fetch";

// Keine Suspense-Grenze um den Inhalt — Begründung an DecisionDetailPage
// (council/decision/view.tsx).
export default function PunktPage({ initial }: { initial?: Initial<Punkt> }) {
  const sp = useSearchParams();
  const ksinr = Number(sp.get("ksinr") || 0);
  const nr = (sp.get("top") || "").trim();
  const an = useFeature("punkt-seite");
  const { isPending: configPending } = useAppConfig();
  const { data, loading, error, refetch } = useFetch<Punkt>(
    ksinr > 0 && nr ? `/council/session/${ksinr}/item?nr=${encodeURIComponent(nr)}` : null, { quiet: true, initial });

  if (ksinr <= 0 || !nr) notFound();
  // The flag decides whether there is this page: wait for it rather than
  // drawing the way out first (guests get it along with the page, `WithAppConfig`).
  if ((loading && !data) || (configPending && !initial)) return <CouncilDetailSkeleton />;
  if (!data) {
    if (error && !istNichtGefunden(error)) return <AbrufFehler error={error} onRetry={refetch} was="Dieser Tagesordnungspunkt" />;
    notFound();
  }
  // Ohne Schalter gibt es die Seite nicht — wer einen Link hat, landet beim
  // Punkt in der Sitzung (dort, wo er heute schon steht).
  if (!an) {
    return (
      <div className="mx-auto max-w-2xl py-10 text-center">
        <h1 className="text-foreground">Diesen Punkt findest du in der Tagesordnung der Sitzung.</h1>
        <Link href={sitzungHref(ksinr, [nr])} className="mt-3 inline-flex min-h-11 items-center gap-1.5 font-medium text-primary hover:underline">
          Zur Sitzung <ArrowRight className="h-4 w-4" aria-hidden /></Link>
      </div>
    );
  }
  return <ItemPage key={`${data.ksinr}|${data.item.item_number}`} p={data} />;
}
