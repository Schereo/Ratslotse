"use client";

import { useInfiniteQuery, useMutation, useQuery, useQueryClient, type InfiniteData } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { OutcomeDot } from "@/components/decision-ui";
import { ReviewList, ROW } from "@/components/today/review-list";
import { api } from "@/lib/api";
import { committeeImage } from "@/lib/committees";
import { decisionHref } from "@/lib/routes";
import { UNREAD_HITS } from "@/lib/unread-hits";
import { reportUiEvent } from "@/lib/ui-events";
import { cn } from "@/lib/utils";
import { vertrag, type ApiAntwort } from "@/lib/vertrag";

type Page = ApiAntwort<"/today/topic-hits">;
type Hit = Page["hits"][number];

const FIRST = 5;
const MORE = 10;

/** Starts with the key of the menu (`lib/unread-hits.ts`): whatever refreshes
 *  the number refreshes this. */
const TODAY_KEY = [...UNREAD_HITS.queryKey, "today"];

/** The new hits behind the number at „Meine Themen". */
export function useTopicHits(enabled: boolean) {
  const queryClient = useQueryClient();
  const query = useInfiniteQuery({
    queryKey: TODAY_KEY,
    initialPageParam: 0,
    queryFn: ({ pageParam }) => vertrag.get(`/today/topic-hits?offset=${pageParam}&limit=${pageParam ? MORE : FIRST}`),
    getNextPageParam: (last, pages) => {
      const shown = pages.reduce((n, page) => n + page.hits.length, 0);
      return last.hits.length > 0 && shown < last.total ? shown : undefined;
    },
    enabled,
  });
  const first = query.data?.pages[0];
  // The menu asks every minute, this list does not. Whichever of the two is
  // newer wins, so the page never shows two numbers for the same thing.
  const menu = useQuery({ ...UNREAD_HITS, enabled });
  const total = first?.total;
  const { refetch, dataUpdatedAt } = query;
  useEffect(() => {
    if (total === undefined || menu.data === undefined || menu.data.total === total) return;
    if (dataUpdatedAt >= menu.dataUpdatedAt) queryClient.setQueryData(UNREAD_HITS.queryKey, { total }, { updatedAt: dataUpdatedAt });
    else void refetch({ cancelRefetch: false });
  }, [total, dataUpdatedAt, menu.data, menu.dataUpdatedAt, refetch, queryClient]);
  return {
    query,
    /** False while loading; an error counts as settled, the review goes on without. */
    pending: enabled && query.isPending,
    /** Null: nothing new, or not known. */
    news: first && first.total > 0 && first.hits.length > 0 ? first : null,
    /** The account has topics, and none of them has anything new. */
    quiet: !!first && first.topic_count > 0 && first.total === 0,
    /** Never shown as „nothing new" (DESIGNSPRACHE, „Widgets auf Heute“). */
    failed: enabled && query.isError && !first,
  };
}

/** The focused button went away together with its row: carry on at the title. */
export function focusReviewTitle() {
  requestAnimationFrame(() => {
    if (document.activeElement === document.body) document.getElementById("seit-besuch-title")?.focus();
  });
}

/** A look at the overview silences the number in the menu; so does this. The
 *  „n neue" on each topic card stays (`topics_uebersicht_gesehen`). As long as
 *  the page is open it can be taken back, like the other entries. */
export function useHitsSeen(count: number) {
  const queryClient = useQueryClient();
  const [undo, setUndo] = useState<{ previous: string | null; count: number } | null>(null);
  const reload = () => queryClient.invalidateQueries({ queryKey: UNREAD_HITS.queryKey });
  const seen = useMutation({
    mutationFn: () => vertrag.post("/topics/overview-seen"),
    onSuccess: async ({ previous }) => {
      setUndo((u) => ({ previous: u ? u.previous : previous, count: (u?.count ?? 0) + count }));
      await reload();
      focusReviewTitle();
    },
  });
  const back = useMutation({
    mutationFn: () => undo?.previous
      ? vertrag.post(`/topics/overview-seen/undo?previous=${encodeURIComponent(undo.previous)}`)
      : vertrag.post("/topics/overview-seen/undo"),
    onSuccess: async () => {
      setUndo(null);
      await reload();
      focusReviewTitle();
    },
  });
  return { seen, back, hidden: undo?.count ?? 0, busy: seen.isPending || back.isPending };
}

/** The loaded pages without one matter, for the moment it is opened. */
function without(data: InfiniteData<Page> | undefined, { id, decision_ids: { length: gone } }: Hit): InfiniteData<Page> | undefined {
  if (!data?.pages.some((page) => page.hits.some((hit) => hit.id === id))) return data;
  return { ...data, pages: data.pages.map((page) => ({ ...page, total: page.total - gone, matter_count: page.matter_count - 1, hits: page.hits.filter((hit) => hit.id !== id) })) };
}

/** Like the server: latest session first. */
const latestFirst = (a: Hit, b: Hit) => (b.session_date ?? "").localeCompare(a.session_date ?? "") || b.id - a.id;

/** The own topics in the review on „Heute" (flag `heute-neu`): the new
 *  decisions behind the number in the menu, one row per matter. Opening one
 *  marks its decisions read, as on the topic cards. */
export function TopicHits({ news, query, alone }: {
  news: Page; query: ReturnType<typeof useTopicHits>["query"]; alone: boolean;
}) {
  const queryClient = useQueryClient();
  const loaded = query.data?.pages.flatMap((page) => page.hits) ?? [];
  // Opened in another tab, a hit stays where it was until the page is left;
  // otherwise the next one moves up under the pointer.
  const [read, setRead] = useState<Hit[]>([]);
  const kept = read.filter((r) => !loaded.some((hit) => hit.id === r.id));
  const hits = kept.length === 0 ? loaded : [...loaded, ...kept].sort(latestFirst);

  const reported = useRef(false);
  useEffect(() => {
    if (reported.current) return;
    reported.current = true;
    reportUiEvent("today_hits_shown");
  }, []);

  function markRead(hit: Hit) {
    if (read.some((r) => r.id === hit.id)) return;
    reportUiEvent("today_hits_opened");
    setRead((r) => [...r, hit]);
    // Right away, so nobody comes back to a number that drops a moment later.
    queryClient.setQueryData<InfiniteData<Page>>(TODAY_KEY, (old) => without(old, hit));
    queryClient.setQueryData<{ total: number }>(UNREAD_HITS.queryKey, (old) => old && { total: Math.max(0, old.total - hit.decision_ids.length) });
    Promise.all(hit.decision_ids.map((id) => api.post(`/topics/decisions/${id}/seen`)))
      .then(() => queryClient.invalidateQueries({ queryKey: ["topics"] }))
      .catch(() => { /* the server still counts it, and the next load says so */ })
      .finally(() => void queryClient.invalidateQueries({ queryKey: UNREAD_HITS.queryKey }));
  }

  return <ReviewList title="Zu deinen Themen" alone={alone} total={news.matter_count + kept.length} pages={query}
    more={(left) => left === 1 ? "1 weiterer Beschluss" : `${left} weitere Beschlüsse`}
    rows={hits.map((hit) => ({ key: hit.id, node: <HitRow hit={hit} read={read.some((r) => r.id === hit.id)} onOpen={() => markRead(hit)} /> }))} />;
}

/** What a decision is about, for a topic that has no picture of its own (a
 *  district, a street): the drawings of the committees, `public/gremien`. */
const FIELD_PICTURE: Record<string, string> = {
  verkehr: "traffic", klima_umwelt: "green", bauen_wohnen: "planning", soziales_gesundheit: "social",
  bildung: "school", finanzen: "finance", kultur_sport: "culture", wirtschaft: "business",
  migration_integration: "integration", verwaltung_digital: "general", sicherheit_ordnung: "general",
};

function picture({ image_key, policy_field, committee }: Hit): string {
  if (image_key) return `/themen/${image_key}.webp`;
  const field = policy_field && FIELD_PICTURE[policy_field];
  return field ? `/gremien/${field}.webp` : committeeImage(committee) ?? "/gremien/council.webp";
}

function HitRow({ hit, read, onOpen }: { hit: Hit; read: boolean; onOpen: () => void }) {
  return <Link href={decisionHref(hit.id)} onClick={onOpen} className={ROW}>
    <span aria-hidden className={cn("block h-[58px] w-[58px] shrink-0 overflow-hidden rounded-[14px] bg-muted", read && "opacity-60")}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={picture(hit)} alt="" width={58} height={58} decoding="async" className="h-full w-full object-cover" />
    </span>
    <span className="min-w-0 flex-1">
      <span lang="de" className={cn("line-clamp-2 text-quelle hyphens-auto text-pretty [hyphenate-limit-chars:14_5_5] group-hover:text-primary", read ? "font-medium text-muted-foreground" : "font-semibold")}>
        {read && <span className="sr-only">Gelesen: </span>}{hit.title || "Beschluss ohne Titel"}
      </span>
      <span className="mt-1 flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-meta text-muted-foreground">
        <OutcomeDot outcome={hit.outcome} />
        {hit.outcome && <span aria-hidden>·</span>}
        <span className="min-w-0">{hit.topics.map((t) => t.name).join(", ")}</span>
      </span>
    </span>
  </Link>;
}
