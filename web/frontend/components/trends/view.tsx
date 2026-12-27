"use client";

import { TRENDS_URL } from "@/lib/analysis-urls";
import { AbrufFehler } from "@/components/abruf-fehler";
import { useFetch } from "@/lib/use-fetch";
import type { ApiAntwort } from "@/lib/vertrag";
import { CouncilFollows, SecondTries } from "./council-turns";
import { Divided, Evenings, LongestDebates } from "./council-voices";
import { PAGE, PageHead, PAIR } from "./frame";
import { Movements } from "./movements";
import { Piles } from "./piles";
import { TrendsSkeleton } from "./skeleton";
import { Subjects } from "./subjects";
import { WordChanges } from "./word-changes";
import { WordHistory } from "./word-history";

export type Overview = ApiAntwort<"/council/trends/overview">;

/** Analyse → Trends: what the council deals with more often, less often and
 *  again and again. Counted in `app/trends_page.py`; only the short texts on the
 *  piles at the end are written by a language model. */
export function TrendsView() {
  const { data, loading, error, refetch } = useFetch<Overview>(TRENDS_URL, { shared: true });
  if (loading) return <TrendsSkeleton />;
  if (!data) return <AbrufFehler error={error} onRetry={refetch} was="Diese Übersicht" />;
  return (
    <div className={PAGE}>
      <PageHead />
      <Movements data={data} />
      <WordHistory data={data} />
      <div className={PAIR}>
        <Divided data={data} />
        <LongestDebates data={data} />
      </div>
      <Evenings data={data} />
      {data.follows && data.second_tries.length > 0 && (
        <div className={PAIR}>
          <CouncilFollows data={data.follows} />
          <SecondTries data={data} />
        </div>
      )}
      <WordChanges data={data} />
      <Subjects data={data} />
      <Piles data={data} />
    </div>
  );
}
