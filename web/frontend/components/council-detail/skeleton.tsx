"use client";

import { DetailSkeleton, Skeleton } from "@/components/ui";
import { useFeature } from "@/lib/features";

/** The placeholder of a decision or an agenda item: the shape of the page that
 *  comes — head, tabs, one card, the column beside them. Without the flag
 *  `beschluss-kopf`, and while it is unknown, the one it always was. */
export function CouncilDetailSkeleton() {
  const compact = useFeature("beschluss-kopf");
  if (!compact) return <DetailSkeleton />;
  return (
    <div className="@container/detail" aria-busy="true" aria-live="polite">
      <div className="mx-auto max-w-[1240px] @4xl/detail:grid @4xl/detail:grid-cols-[minmax(0,1fr)_clamp(340px,32%,420px)] @4xl/detail:gap-x-8 @[84rem]/detail:max-w-[1360px] @[84rem]/detail:gap-x-10">
        <div className="-mt-3 @4xl/detail:mt-0">
          <div className="flex h-11 items-center gap-3">
            <Skeleton className="h-8 w-32" />
            <Skeleton className="ml-auto h-8 w-40" />
          </div>
          <Skeleton className="mt-1.5 h-6 w-full @4xl/detail:mt-2 @4xl/detail:h-10" />
          <Skeleton className="mt-1.5 h-6 w-3/5 @4xl/detail:h-10" />
          <Skeleton className="mt-2.5 h-4 w-56" />
          <Skeleton className="mt-3 h-11 w-full rounded-xl @4xl/detail:hidden" />
          <div className="mt-3 flex gap-5 border-b border-border pb-3 @4xl/detail:mt-6">
            {["w-16", "w-14", "w-14", "w-20"].map((w, i) => <Skeleton key={i} className={`h-4 ${w}`} />)}
          </div>
          <Skeleton className="mt-4 h-56 w-full rounded-2xl" />
        </div>
        <div className="hidden space-y-4 @4xl/detail:block">
          <Skeleton className="h-64 rounded-2xl" />
          <Skeleton className="h-60 rounded-2xl" />
        </div>
      </div>
    </div>
  );
}
