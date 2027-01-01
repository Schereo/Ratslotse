"use client";

import { AbrufFehler } from "@/components/abruf-fehler";
import { Card, ChartSkeleton } from "@/components/ui";
import { useFetch } from "@/lib/use-fetch";
import type { TrendWords } from "@/lib/page-data";
import { WORD_CHART } from "./frame";
import { WordHistory } from "./word-history";

const WORDS_URL = "/council/trends/words";

/** The word search on its own page (`/analyse`). `data` comes from the server;
 *  without it the browser asks. `start`: the word it opens with. */
export function WordSearch({ data: first, start }: { data: TrendWords | null; start?: string }) {
  const { data, loading, error, refetch } = useFetch<TrendWords>(WORDS_URL, { initial: first ? { path: WORDS_URL, data: first } : undefined });
  if (data) return <WordHistory key={start} data={data} alone start={start} />;
  if (loading) return <Card className={`p-4 sm:p-6 ${WORD_CHART}`}><ChartSkeleton bars={12} /></Card>;
  return <AbrufFehler error={error} onRetry={refetch} was="Die Wortsuche" />;
}
