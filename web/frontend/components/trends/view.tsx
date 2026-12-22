"use client";

import { AbrufFehler } from "@/components/abruf-fehler";
import { CardListSkeleton } from "@/components/ui";
import { useFetch } from "@/lib/use-fetch";
import type { ApiAntwort } from "@/lib/vertrag";
import { Divided, Evenings, LongestDebates } from "./council-voices";
import { Movements } from "./movements";
import { Piles } from "./piles";
import { Subjects } from "./subjects";
import { WordHistory } from "./word-history";

export type Overview = ApiAntwort<"/council/trends/overview">;

/** Analyse → Trends: what the council deals with more often, less often and
 *  again and again. Counted in `app/trends_page.py`; only the short texts on the
 *  piles at the end are written by a language model. */
export function TrendsView() {
  const { data, loading, error, refetch } = useFetch<Overview>("/council/trends/overview");
  if (loading) return <CardListSkeleton rows={4} />;
  if (!data) return <AbrufFehler error={error} onRetry={refetch} was="Diese Übersicht" />;
  return (
    <div className="space-y-4 @container">
      <div>
        <h2 className="font-display text-xl font-bold tracking-tight text-foreground">Trends</h2>
        <p className="mt-0.5 text-sm text-muted-foreground">Was Rat und Ausschüsse beschäftigt, gezählt aus Tagesordnungen und Protokollen.</p>
      </div>
      <Movements data={data} />
      <WordHistory data={data} />
      <div className="grid gap-4 @4xl:grid-cols-2">
        <Divided data={data} />
        <LongestDebates data={data} />
      </div>
      <Evenings data={data} />
      <Subjects data={data} />
      <Piles data={data} />
    </div>
  );
}
