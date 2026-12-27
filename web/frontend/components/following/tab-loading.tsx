"use client";

import { CardListSkeleton, Skeleton } from "@/components/ui";
import { useKnownFeature } from "@/lib/features";

/** While the bundle of a tab loads. The old pages bring their head along, the
 *  frame of "Was du verfolgst" already stands. */
export function TabLoading({ rows, old }: { rows: number; old: { className?: string; title: string; note: string } }) {
  if (useKnownFeature("bescheid")) return <CardListSkeleton rows={rows} />;
  return (
    <div className={old.className}>
      <Skeleton className={`h-7 ${old.title}`} />
      <Skeleton className={`mt-2 h-3.5 ${old.note}`} />
      <div className="mt-6"><CardListSkeleton rows={rows} /></div>
    </div>
  );
}
