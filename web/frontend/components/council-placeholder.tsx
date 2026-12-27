"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { analysisSub } from "@/components/analyse-reiter";
import { AnalysisPlaceholder } from "@/components/analysis-page";
import { CardListSkeleton, Skeleton } from "@/components/ui";
import { pfad } from "@/lib/utils";

function General() {
  return (
    <div>
      <Skeleton className="h-7 w-52" />
      <Skeleton className="mt-2 h-3.5 w-80 max-w-full" />
      <Skeleton className="mt-5 h-11 w-full rounded-xl" />
      <div className="mt-6"><CardListSkeleton rows={4} /></div>
    </div>
  );
}

function ByTab() {
  const params = useSearchParams();
  return params.get("tab") === "analysis" ? <AnalysisPlaceholder sub={analysisSub(params.get("sub"))} /> : <General />;
}

/** `/council` before the page is there. Two places show it one after the other:
 *  the shell while it asks who is signed in (`shell-skeleton.tsx`), then
 *  `council/loading.tsx` while the route loads. With one picture in both nothing
 *  changes until the content comes.
 *
 *  `loading.tsx` also covers the pages below `/council`. Some of them are
 *  static, and those must not read the search parameters while they are built. */
export function CouncilPlaceholder() {
  return pfad(usePathname()) === "/council" ? <ByTab /> : <General />;
}
