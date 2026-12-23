"use client";

import { useMemo } from "react";
import { useAuth } from "@/lib/auth";
import { useFeature } from "@/lib/features";
import { useFetch } from "@/lib/use-fetch";
import type { ApiAntwort } from "@/lib/vertrag";

/** Zu welchen Punkten einer Sitzung eine eigene Notiz liegt. Nur dass es sie
 *  gibt — dafür braucht es keinen Schlüssel, der Text bleibt verschlossen. Ein
 *  Mitschrieb zählt nicht mit: Der Hinweis führt zur Notiz, und die wäre leer. */
export function useOwnNotes(ksinr: number): ReadonlySet<string> {
  const { user } = useAuth();
  const an = useFeature("notizen");
  const { data } = useFetch<ApiAntwort<"/notes">>(user && an ? "/notes?target_kind=agenda_item" : null, { quiet: true });
  return useMemo(() => {
    const vorne = `${ksinr}|`;
    return new Set((data?.notes ?? []).filter((n) => n.kind === "note" && n.target_key.startsWith(vorne)).map((n) => n.target_key.slice(vorne.length)));
  }, [data, ksinr]);
}
