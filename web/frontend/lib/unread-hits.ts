import { vertrag } from "@/lib/vertrag";

/** RL-903: how many decisions are new for the own topics — the orange number
 *  at „Meine Themen" (`components/nav.tsx`) and the line on „Heute"
 *  (`components/today/topic-hits.tsx`). Asked calmly, once a minute. */
export const UNREAD_HITS = {
  queryKey: ["topics-unread"],
  queryFn: () => vertrag.get("/topics/unread-count"),
  refetchInterval: 60_000,
  staleTime: 30_000,
};
