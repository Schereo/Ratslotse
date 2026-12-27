"use client";

import { useQuery } from "@tanstack/react-query";
import { GrosseThemenKacheln } from "@/components/grosse-themen";
import { Skeleton } from "@/components/ui";
import { useFeature } from "@/lib/features";
import type { Topic } from "@/lib/types";
import { reportUiEvent } from "@/lib/ui-events";
import { vertrag } from "@/lib/vertrag";

/** With fewer the row looks lost; then the ones already followed stay in. */
const ENOUGH = 4;
const plain = (name: string) => name.trim().toLocaleLowerCase("de");

/** The curated topic pages on „Heute" (flag `heute-neu`), without those the
 *  account follows already — by name, like the button there (`use-follow.ts`).
 *  Until both lists are known a skeleton holds the place. */
export function BigTopics({ own, ownFailed, className }: { own: Topic[] | undefined; ownFailed: boolean; className?: string }) {
  const on = useFeature("themenseiten");
  const { data, isPending } = useQuery({
    queryKey: ["topic-pages"],
    queryFn: () => vertrag.get("/council/topic-pages"),
    enabled: on,
    staleTime: 60 * 60 * 1000,
  });
  if (!on) return null;
  if (isPending || (data?.pages.length && !own && !ownFailed)) return <Placeholder className={className} />;
  if (!data?.pages.length) return null;
  const followed = new Set((own ?? []).map((t) => plain(t.name)));
  const open = data.pages.filter((p) => !followed.has(plain(p.name)));
  return (
    // Counts the way out without giving the shared tiles a prop for it.
    <div className={className} onClick={(e) => {
      if ((e.target as Element).closest('a[href*="/council/thema"]')) reportUiEvent("today_topic_opened");
    }}>
      <GrosseThemenKacheln themen={open.length >= ENOUGH ? open : data.pages} titelClassName="text-lg" />
    </div>
  );
}

/** Heading and two rows of tiles — one row to swipe where it is narrow. */
function Placeholder({ className }: { className?: string }) {
  return (
    <div aria-hidden className={className}>
      <div className="@container/themen">
        <Skeleton className="mb-3 mt-1 h-5 w-32" />
        <div className="flex gap-3 overflow-hidden pb-2 pt-0.5 @3xl/themen:grid @3xl/themen:grid-cols-4 @3xl/themen:gap-4">
          {Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-[9.875rem] w-[10.5rem] shrink-0 rounded-xl @3xl/themen:w-auto" />)}
        </div>
      </div>
    </div>
  );
}
