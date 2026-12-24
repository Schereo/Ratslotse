import type { Metadata } from "next";
import { Suspense } from "react";
import { DetailSkeleton } from "@/components/ui";
import { FolderPage } from "./view";

export const metadata: Metadata = {
  title: "Sitzungsmappe",
  description: "Eine Sitzung des Rats oder eines Ausschusses als ein Dokument zum Vorbereiten.",
};

export default function MappePage() {
  // Which session stands in the address (useSearchParams) — without the
  // Suspense boundary `next build` aborts while prerendering.
  return (
    <Suspense fallback={<DetailSkeleton />}>
      <FolderPage />
    </Suspense>
  );
}
