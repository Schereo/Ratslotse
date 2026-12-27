import type { Metadata } from "next";
import { Suspense } from "react";
import { DetailSkeleton } from "@/components/ui";
import { PreparationGate } from "./view";

export const metadata: Metadata = {
  title: "Sitzungsvorbereitung",
  description: "Die nächsten Sitzungen deiner Gremien mit ihren Tagesordnungspunkten.",
};

export default function SitzungsvorbereitungPage() {
  // Which session to open stands in the address (useSearchParams) — without
  // the Suspense boundary `next build` aborts while prerendering.
  return (
    <Suspense fallback={<DetailSkeleton />}>
      <PreparationGate />
    </Suspense>
  );
}
