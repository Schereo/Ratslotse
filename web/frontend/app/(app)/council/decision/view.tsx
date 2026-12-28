"use client";

/* The page of a decision: loads it, remembers it, and hands it to
   `components/council-detail/decision-page.tsx`. */

import { useEffect } from "react";
import { notFound, useSearchParams } from "next/navigation";
import { AbrufFehler } from "@/components/abruf-fehler";
import { DecisionPage } from "@/components/council-detail/decision-page";
import { CouncilDetailSkeleton } from "@/components/council-detail/skeleton";
import { istNichtGefunden } from "@/lib/api";
import { useAppConfig } from "@/lib/features";
import { trackRecentDecision } from "@/lib/recent";
import type { DecisionDetail } from "@/lib/types";
import { useFetch, type Initial } from "@/lib/use-fetch";

/** No Suspense boundary around the content (until 12/2026 there was one for
 *  `useSearchParams`): the route is dynamic, nothing is prerendered, and a
 *  boundary would make React stream the content as a hidden block — for a
 *  crawler without JavaScript the page stayed empty (lib/full-page.ts). */
export default function DecisionDetailPage({ initial }: { initial?: Initial<DecisionDetail> }) {
  const id = useSearchParams().get("id");
  const { isPending: configPending } = useAppConfig();
  // Quiet: the page shows the error itself (<AbrufFehler>), the toast beside it
  // said the same sentence a second time.
  const { data, loading, error, refetch } = useFetch<DecisionDetail>(id ? `/council/decision/${id}` : null, { quiet: true, initial });
  // For „Zuletzt angesehen“ (dashboard) and the command palette.
  useEffect(() => {
    const d = data?.decision;
    if (d) trackRecentDecision({ id: d.id, title: d.title ?? "Beschluss", committee: d.committee, session_date: d.session_date });
  }, [data]);

  // Flags decide about single tabs: wait for them rather than letting a tab
  // turn up late (guests get them along with the page, `WithAppConfig`).
  if (loading || (configPending && !initial)) return <CouncilDetailSkeleton />;
  if (!data) {
    if (error && !istNichtGefunden(error)) return <AbrufFehler error={error} onRetry={refetch} was="Dieser Beschluss" />;
    notFound();
  }
  return <DecisionPage key={data.decision.id} data={data} />;
}
