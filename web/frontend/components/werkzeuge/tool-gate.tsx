"use client";

import { useFeature } from "@/lib/features";

/** Shows a tool of the overview only while its flag is on (`kern/features.py`);
 *  without a flag it is always there. */
export function ToolGate({ feature, children }: { feature?: string; children: React.ReactNode }) {
  const on = useFeature(feature ?? "");
  return !feature || on ? children : null;
}
