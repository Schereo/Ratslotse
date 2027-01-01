"use client";

import { useQuery } from "@tanstack/react-query";
import { bookmarksQuery, followsQuery, subscriptionsQuery, topicsQuery } from "@/components/bescheid/state";
import type { FollowingKey } from "@/lib/following";

/** How many there are of each. The queries are those of the four tabs, so
 *  asking for the numbers also has the next tab ready. `undefined` until known. */
export function useFollowingCounts(enabled: boolean): Record<FollowingKey, number | undefined> {
  const ask = { enabled, staleTime: 30_000 };
  const topics = useQuery({ ...topicsQuery, ...ask });
  const subscriptions = useQuery({ ...subscriptionsQuery, ...ask });
  const follows = useQuery({ ...followsQuery, ...ask });
  const bookmarks = useQuery({ ...bookmarksQuery, ...ask });
  const count = (list: unknown) => (Array.isArray(list) ? list.length : undefined);
  return {
    topics: count(topics.data), committees: count(subscriptions.data),
    matters: count(follows.data), saved: count(bookmarks.data),
  };
}
