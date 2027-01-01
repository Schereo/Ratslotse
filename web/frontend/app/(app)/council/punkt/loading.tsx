// Sofort-Feedback beim Seitenwechsel (Design 29a, P3): Next zeigt diese Datei,
// solange das Bündel der Route lädt. Ohne sie blieb beim ersten Aufruf einer
// Seite der alte Inhalt stehen — es sah aus, als sei der Tipp verpufft.
// Die Seite rahmt sich selbst (components/page-frame.tsx), ihr Platzhalter auch.
import { CouncilDetailSkeleton } from "@/components/council-detail/skeleton";
import { PageFrameLoading } from "@/components/page-frame";

export default function Loading() {
  return <PageFrameLoading><CouncilDetailSkeleton /></PageFrameLoading>;
}
