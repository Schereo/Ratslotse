"use client";

import type { ReactNode } from "react";
import { useKnownFeature } from "@/lib/features";

/** The tab, or the page that stood at this address before (flag `bescheid`).
 *  Asks the same way as the shell above, so that the two always agree. */
export function FlagSwitch({ tab, old }: { tab: ReactNode; old: ReactNode }) {
  return <>{useKnownFeature("bescheid") ? tab : old}</>;
}
