// Sofort-Feedback beim Seitenwechsel (Design 29a, P3). Bis 12/2026 galt hier
// der Platzhalter der Ratsseiten (../loading.tsx) — derselbe steht weiter da,
// nur gerahmt wie die Seite selbst (components/page-frame.tsx). Er gilt auch
// für das Mitlesen darunter; das rahmt sich nicht selbst und sieht deshalb
// nur den Platzhalter, wie bisher.
import { PageFrameLoading } from "@/components/page-frame";
import { CardListSkeleton, Skeleton } from "@/components/ui";

export default function Loading() {
  return (
    <PageFrameLoading>
      <Skeleton className="h-7 w-52" />
      <Skeleton className="mt-2 h-3.5 w-80" />
      <Skeleton className="mt-5 h-11 w-full rounded-xl" />
      <div className="mt-6"><CardListSkeleton rows={4} /></div>
    </PageFrameLoading>
  );
}
