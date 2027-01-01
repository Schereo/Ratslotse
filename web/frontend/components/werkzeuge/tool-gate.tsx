"use client";

import { useKnownFeature } from "@/lib/features";

/** Shows a tool of the overview only while its flag is on (`kern/features.py`);
 *  without a flag it is always there. Until the flags are known the card stands:
 *  it used to push the one below it away, under the finger. */
export function ToolGate({ feature, children }: { feature?: string; children: React.ReactNode }) {
  const on = useKnownFeature(feature ?? "");
  return !feature || on !== false ? children : null;
}
