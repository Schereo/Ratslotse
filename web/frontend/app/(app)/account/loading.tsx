// Sofort-Feedback beim Seitenwechsel (Design 29a, P3): Next zeigt diese Datei,
// solange das Bündel der Route lädt. Ohne sie blieb beim ersten Aufruf einer
// Seite der alte Inhalt stehen — es sah aus, als sei der Tipp verpufft.
import { CardListSkeleton, Skeleton } from "@/components/ui";

export default function Loading() {
  return (
    <div>
      <Skeleton className="h-8 w-40 sm:h-9" />
      <Skeleton className="mt-2 h-3.5 w-56" />
      <div className="mt-4 flex h-11 items-center gap-6 border-b border-border px-3">
        {["w-10", "w-20", "w-20", "w-12"].map((w, i) => <Skeleton key={i} className={`h-3.5 ${w}`} />)}
      </div>
      <div className="mt-6"><CardListSkeleton rows={2} /></div>
    </div>
  );
}
