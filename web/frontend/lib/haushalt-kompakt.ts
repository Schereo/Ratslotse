"use client";

import { featureAktiv, useAppConfig, useConfigPending } from "@/lib/features";

/** Which version of the budget section to show (switch `haushalt-kompakt`).
 *
 *  Three states, not two: while the answer is on its way neither version may
 *  be drawn — the old one would jump into the new one a moment later. Rare: the
 *  server hands the answer over with the page (`HaushaltSeite`). */
export function useKompakt(): "on" | "off" | "pending" {
  const { data } = useAppConfig();
  const pending = useConfigPending();
  if (pending) return "pending";
  return featureAktiv(data, "haushalt-kompakt") ? "on" : "off";
}
