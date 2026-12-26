"use client";

import { featureAktiv, useAppConfig } from "@/lib/features";

/** Which version of the budget section to show (switch `haushalt-kompakt`).
 *
 *  Three states, not two: while the answer is on its way neither version may
 *  be drawn — the old one would jump into the new one a moment later. Guests
 *  never see "pending", the server hands them the answer with the page. */
export function useKompakt(): "on" | "off" | "pending" {
  const { data, isPending } = useAppConfig();
  if (isPending) return "pending";
  return featureAktiv(data, "haushalt-kompakt") ? "on" : "off";
}
