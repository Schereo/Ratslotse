"use client";

import { useInfiniteQuery, useMutation, useQuery, useQueryClient, type InfiniteData } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import { ChevronDown, ChevronRight, CircleCheck } from "lucide-react";
import { Button, formatDate } from "@/components/ui";
import { OutcomeDot } from "@/components/decision-ui";
import { useWidgetDetail } from "@/components/heute-widget";
import styles from "@/components/seit-besuch-widget.module.css";
import { api } from "@/lib/api";
import { shortCommittee } from "@/lib/committees";
import { decisionHref } from "@/lib/routes";
import { UNREAD_HITS } from "@/lib/unread-hits";
import { reportUiEvent } from "@/lib/ui-events";
import { cn } from "@/lib/utils";
import { vertrag, type ApiAntwort } from "@/lib/vertrag";

type Page = ApiAntwort<"/today/topic-hits">;
type Hit = Page["hits"][number];

const FIRST = 4;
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

/** The loaded pages without one decision, for the moment it is opened. */
function without(data: InfiniteData<Page> | undefined, id: number): InfiniteData<Page> | undefined {
  if (!data?.pages.some((page) => page.hits.some((hit) => hit.id === id))) return data;
  return { ...data, pages: data.pages.map((page) => ({ ...page, total: page.total - 1, hits: page.hits.filter((hit) => hit.id !== id) })) };
}

/** Like the server: latest session first. */
const latestFirst = (a: Hit, b: Hit) => (b.session_date ?? "").localeCompare(a.session_date ?? "") || b.id - a.id;

/** „2 neue Treffer zu deinen Themen" in the review on „Heute" (flag
 *  `heute-neu`). Until 12/2026 the menu counted them while the page next to it
 *  said „Keine neuen relevanten Ratsunterlagen".
 *
 *  A line of the review, not a second card for topics (Tim, 09/2026), built
 *  like the sections below it. Opening it changes no count; opening a hit
 *  marks that decision read, as on the topic cards. */
export function TopicHits({ news, query, onSeen, busy }: {
  news: Page; query: ReturnType<typeof useTopicHits>["query"]; onSeen: () => void; busy: boolean;
}) {
  const queryClient = useQueryClient();
  const wide = useWidgetDetail() === "expanded";
  const [chosen, setChosen] = useState<boolean | null>(null);
  // A short list is open right away: two rows of two, or three below each other.
  const [short] = useState(news.total);
  const open = chosen ?? short <= (wide ? 4 : 3);
  const id = useId();
  const loaded = query.data?.pages.flatMap((page) => page.hits) ?? [];
  // Opened in another tab, a hit stays where it was until the page is left;
  // otherwise the next one moves up under the pointer.
  const [read, setRead] = useState<Hit[]>([]);
  const hits = read.length === 0 ? loaded
    : [...loaded, ...read.filter((r) => !loaded.some((hit) => hit.id === r.id))].sort(latestFirst);
  const isRead = (hit: Hit) => read.some((r) => r.id === hit.id);

  const reported = useRef(false);
  useEffect(() => {
    if (reported.current) return;
    reported.current = true;
    reportUiEvent("today_hits_shown");
  }, []);

  const nextFocus = useRef<number | null>(null);
  const count = hits.length;
  useEffect(() => {
    if (nextFocus.current !== null && count > nextFocus.current) {
      document.getElementById(`${id}-${nextFocus.current}`)?.focus();
      nextFocus.current = null;
    }
  }, [count, id]);

  function markRead(hit: Hit) {
    if (isRead(hit)) return;
    reportUiEvent("today_hits_opened");
    setRead((r) => [...r, hit]);
    // Right away, so nobody comes back to a number that drops a moment later.
    queryClient.setQueryData<InfiniteData<Page>>(TODAY_KEY, (old) => without(old, hit.id));
    queryClient.setQueryData<{ total: number }>(UNREAD_HITS.queryKey, (old) => old && { total: Math.max(0, old.total - 1) });
    api.post(`/topics/decisions/${hit.id}/seen`)
      .then(() => queryClient.invalidateQueries({ queryKey: ["topics"] }))
      .catch(() => { /* the server still counts it, and the next load says so */ })
      .finally(() => void queryClient.invalidateQueries({ queryKey: UNREAD_HITS.queryKey }));
  }

  const names = news.topics.slice(0, 3).map((t) => t.name).join(" · ");
  const more = news.topics.length - 3;
  return (
    <div className="rounded-xl @[15rem]/rueckblick:bg-signal/[0.07] @[15rem]/rueckblick:px-3">
      <div className="flex items-center gap-1">
        <button type="button" aria-expanded={open} aria-controls={id} onClick={() => setChosen(!open)}
          className={`-ml-2 flex min-w-0 flex-1 items-center gap-2.5 rounded-lg px-2 py-2 text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary ${styles.row}`}>
          <span className="shrink-0 font-display text-2xl font-bold tabular-nums text-signal-ink" aria-hidden>{news.total}</span>
          <span className="min-w-0 flex-1">
            <span className="block text-quelle font-semibold">
              <span className="sr-only">{news.total} </span>{news.total === 1 ? "Neuer Treffer" : "Neue Treffer"} zu deinen Themen
            </span>
            <span className="mt-1 block text-meta text-muted-foreground">
              {names}{more > 0 && ` und ${more} ${more === 1 ? "weiteres" : "weitere"}`}
            </span>
          </span>
          <ChevronDown className={`h-4 w-4 shrink-0 text-muted-foreground ${styles.chevron} ${open ? styles.expanded : ""}`} aria-hidden />
        </button>
        <button type="button" onClick={onSeen} disabled={busy}
          aria-label="Treffer zu deinen Themen: alle als gesehen markieren" title="Als gesehen markieren"
          className="hidden h-11 w-11 shrink-0 items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-primary/[0.06] hover:text-primary focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary disabled:opacity-60 @[15rem]/rueckblick:flex">
          <CircleCheck className="h-5 w-5" strokeWidth={1.75} aria-hidden />
        </button>
      </div>
      {/* Closed, the wide card shows the two latest, like the sections below. */}
      {!open && wide && <div className="grid grid-cols-2 gap-x-6 border-t border-border/60 pb-1">
        {hits.slice(0, 2).map((hit) => <HitLink key={hit.id} hit={hit} read={isRead(hit)} onOpen={() => markRead(hit)} />)}
      </div>}
      <div id={id} hidden={!open}>
        {open && <div className={cn("pb-2", styles.arrival)}>
          <ul className={cn("border-t border-border/60", wide && "grid grid-cols-2 gap-x-6")}>
            {hits.map((hit, i) => <li key={hit.id} className={cn(i >= (wide ? 2 : 1) && "border-t border-border/60")}>
              <HitLink hit={hit} id={`${id}-${i}`} read={isRead(hit)} onOpen={() => markRead(hit)} />
            </li>)}
          </ul>
          {query.hasNextPage && <Button variant="ghost" className="-ml-2 min-h-11 h-auto whitespace-normal px-2" disabled={query.isFetching}
            onClick={() => { nextFocus.current = hits.length; void query.fetchNextPage(); }}>
            {query.isFetchingNextPage ? "Wird geladen …" : `Weitere Treffer (${news.total - loaded.length})`}
          </Button>}
          {query.isFetchNextPageError && <p role="alert" className="text-hinweis text-muted-foreground">Die weiteren Treffer konnten nicht geladen werden.</p>}
        </div>}
      </div>
    </div>
  );
}

function HitLink({ hit, id, read, onOpen }: { hit: Hit; id?: string; read: boolean; onOpen: () => void }) {
  return <Link id={id} href={decisionHref(hit.id)} onClick={onOpen}
    className={`group flex min-w-0 items-center gap-3 rounded-lg py-2.5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary ${styles.row}`}>
    <span className="min-w-0 flex-1">
      <span lang="de" className={cn("line-clamp-2 text-quelle hyphens-auto group-hover:text-primary", read ? "font-medium text-muted-foreground" : "font-semibold")}>
        {read && <span className="sr-only">Gelesen: </span>}{hit.title || "Beschluss ohne Titel"}
      </span>
      <span className="mt-1 flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-meta text-muted-foreground">
        <span>{hit.topics.map((t) => t.name).join(", ")} · {shortCommittee(hit.committee)} · {formatDate(hit.session_date)}</span>
        <OutcomeDot outcome={hit.outcome} />
      </span>
    </span>
    <ChevronRight className={`h-4 w-4 shrink-0 text-muted-foreground ${styles.arrow}`} aria-hidden />
  </Link>;
}
