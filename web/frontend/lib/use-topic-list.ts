"use client";

import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "@/components/ui";
import { api } from "@/lib/api";
import { wirdNochGezaehlt } from "@/lib/themen-zaehlung";
import type { Topic } from "@/lib/types";
import { reportUiEvent } from "@/lib/ui-events";
import { vertrag } from "@/lib/vertrag";

/** The topics of this account with everything the page does to them: loading,
 *  deleting, marking hits as seen, and the counts a visit reports. */
export function useTopicList() {
  const qc = useQueryClient();
  /** The topic whose delete question stands open. */
  const [loeschFrage, setLoeschFrage] = useState<number | null>(null);

  const topicsQuery = useQuery({
    queryKey: ["topics"],
    queryFn: () => api.get<Topic[]>("/topics"),
    // Ein frisch gemerktes Viertel zählt der Server nach der Antwort — bis
    // die Zahl steht, alle drei Sekunden nachsehen (lib/themen-zaehlung.ts).
    refetchInterval: (q) => (wirdNochGezaehlt(q.state.data) ? 3_000 : false),
  });

  /* Ein Blick auf die Übersicht lässt die Bubble verstummen (Tims Wunsch
     18.08.). Fire-and-forget: Ein Fehler darf die Seite nicht stören. */
  useEffect(() => {
    api.post("/topics/overview-seen", {})
      .then(() => qc.invalidateQueries({ queryKey: ["topics-unread"] }))
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /* Nenner der Messung `themen-steht-an`: einmal je Besuch, sobald eine Karte
     „Steht an" trägt — ohne ihn sagt die Zahl der geöffneten Punkte nichts. */
  const stehtAnGemeldet = useRef(false);
  useEffect(() => {
    const daten = topicsQuery.data;
    if (stehtAnGemeldet.current || !Array.isArray(daten)) return;
    if (daten.some((t) => (t.upcoming ?? []).length > 0)) {
      stehtAnGemeldet.current = true;
      reportUiEvent("topic_upcoming_shown");
    }
  }, [topicsQuery.data]);

  const suggestionsQuery = useQuery({
    queryKey: ["topic-suggestions"],
    queryFn: () =>
      vertrag.get("/topics/suggestions")
        .then((d) => d.suggestions),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => api.del(`/topics/${id}`),
    onSuccess: () => {
      toast.success("Thema gelöscht.");
      setLoeschFrage(null);
      qc.invalidateQueries({ queryKey: ["topics"] });
      qc.invalidateQueries({ queryKey: ["topics-unread"] });
    },
    onError: () => toast.error("Löschen fehlgeschlagen."),
  });

  /* RL-903: Alle Treffer eines Themas als gelesen markieren. Hängt am
     „n neue"-Abzeichen (ein Klick räumt es weg) und am Öffnen der
     Trefferliste. Fire-and-forget — ein Fehler darf weder den Seitenwechsel
     aufhalten noch die Seite stören; beim nächsten Laden steht der Zähler
     dann eben noch. */
  const gelesenMelden = (topicId: number, decisionId?: number) => {
    api.post(`/topics/${topicId}/seen`, decisionId ? { decision_id: decisionId } : {}).then(() => {
      qc.invalidateQueries({ queryKey: ["topics"] });
      qc.invalidateQueries({ queryKey: ["topics-unread"] });
    }).catch(() => {});
  };

  const alleGelesen = (t: Topic) => {
    if ((t.unread_count ?? 0) <= 0) return;
    gelesenMelden(t.id);
  };

  return { topicsQuery, suggestionsQuery, deleteMutation, loeschFrage, setLoeschFrage, gelesenMelden, alleGelesen };
}
