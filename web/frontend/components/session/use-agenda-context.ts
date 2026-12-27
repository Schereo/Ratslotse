"use client";

import { useMemo } from "react";
import type { Ctx, SessionWithCourse } from "@/components/session/agenda-context";
import { ergebnisseJeTop, topKey } from "@/components/tagesordnung";
import { useFeature } from "@/lib/features";
import { useOwnNotes } from "@/lib/own-notes";
import { sessionPhase } from "@/lib/session-page";
import { useNow } from "@/lib/use-now";

/** Everything a row of an agenda reads (`agenda-context.ts`), from the answer
 *  of `/council/session/{ksinr}` — for the session page and for the sessions
 *  on the preparation page (`components/werkzeuge/preparation.tsx`). */
export function useAgendaContext(data: SessionWithCourse, ksinr: number, { flashTop = null, tops = [] }: {
  flashTop?: string | null; tops?: string[];
} = {}): Ctx {
  const course = data.course;
  const now = useNow();
  const phase = sessionPhase(data, now);
  const { outcomeByItem, decisionByItem, videoByItem } = useMemo(() => ergebnisseJeTop(data), [data]);
  const { voteByItem, decisionTextByItem } = useMemo(() => {
    const votes: Record<string, string | null> = {};
    const texte: Record<string, string | null> = {};
    for (const d of data.decisions ?? []) {
      if (d.kind !== "decision" || !d.item_number) continue;
      const k = topKey(d.item_number);
      votes[k] ??= d.vote ?? null;
      texte[k] ??= d.simple_summary || d.summary || null;
    }
    return { voteByItem: votes, decisionTextByItem: texte };
  }, [data]);
  const itemsByNr = useMemo(() => new Map((data.agenda_items ?? []).map((it) => [it.item_number, it])), [data]);
  const punktSeite = useFeature("punkt-seite");
  const antraege = useFeature("aenderungsantraege");
  const ausDenUnterlagen = useFeature("aus-den-unterlagen");
  const vorbereitung = useFeature("sitzung-vorbereitung");
  const mitlesen = useFeature("mitlesen");
  const notizen = useOwnNotes(ksinr);
  return { data, ksinr, phase, itemsByNr, course, outcomeByItem, decisionByItem, videoByItem, voteByItem, decisionTextByItem, flashTop, punktSeite, antraege, ausDenUnterlagen, vorbereitung, mitlesen, now, notizen, tops };
}
