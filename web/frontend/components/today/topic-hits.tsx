"use client";

import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query";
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
import { reportUiEvent } from "@/lib/ui-events";
import { cn } from "@/lib/utils";
import { vertrag, type ApiAntwort } from "@/lib/vertrag";

type Page = ApiAntwort<"/today/topic-hits">;
type Hit = Page["hits"][number];

const FIRST = 4;
const MORE = 10;

/** The new hits behind the number at „Meine Themen". The key starts with the
 *  one of the menu (`nav.tsx`): whatever refreshes the number refreshes this. */
export function useTopicHits(enabled: boolean) {
  const query = useInfiniteQuery({
    queryKey: ["topics-unread", "today"],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => vertrag.get(`/today/topic-hits?offset=${pageParam}&limit=${pageParam ? MORE : FIRST}`),
    getNextPageParam: (last, pages) => {
      const shown = pages.reduce((n, page) => n + page.hits.length, 0);
      return last.hits.length > 0 && shown < last.decisions ? shown : undefined;
    },
    enabled,
  });
  const first = query.data?.pages[0];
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

/** A look at the overview silences the number in the menu; so does this. The
 *  „n neue" on each topic card stays (`topics_uebersicht_gesehen`). */
export function useHitsSeen() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => vertrag.post("/topics/overview-seen"),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["topics-unread"] }),
  });
}

/** „2 neue Treffer zu deinen Themen" in the review on „Heute" (flag
 *  `heute-neu`). Until 12/2026 the menu counted them while the page next to it
 *  said „Keine neuen relevanten Ratsunterlagen".
 *
 *  A line of the review, not a second card for topics (Tim, 09/2026), built
 *  like the sections below it. Opening it changes no count; opening a hit
 *  marks that decision read, as on the topic cards. */
export function TopicHits({ news, query }: { news: Page; query: ReturnType<typeof useTopicHits>["query"] }) {
  const queryClient = useQueryClient();
  const wide = useWidgetDetail() === "expanded";
  const [chosen, setChosen] = useState<boolean | null>(null);
  // A short list is open right away: two rows of two, or three below each other.
  const open = chosen ?? news.decisions <= (wide ? 4 : 3);
  const id = useId();
  const seen = useHitsSeen();
  const hits = query.data?.pages.flatMap((page) => page.hits) ?? [];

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

  function read(hit: Hit) {
    reportUiEvent("today_hits_opened");
    api.post(`/topics/decisions/${hit.id}/seen`).then(() => {
      void queryClient.invalidateQueries({ queryKey: ["topics"] });
      void queryClient.invalidateQueries({ queryKey: ["topics-unread"] });
    }).catch(() => { /* the number stays until the next look */ });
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
        <button type="button" onClick={() => seen.mutate()} disabled={seen.isPending}
          aria-label="Treffer zu deinen Themen: alle als gesehen markieren" title="Als gesehen markieren"
          className="hidden h-11 w-11 shrink-0 items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-primary/[0.06] hover:text-primary focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary disabled:opacity-60 @[15rem]/rueckblick:flex">
          <CircleCheck className="h-5 w-5" strokeWidth={1.75} aria-hidden />
        </button>
      </div>
      {/* Closed, the wide card shows the two latest, like the sections below. */}
      {!open && wide && <div className="grid grid-cols-2 gap-x-8 border-t border-border/60 pb-1">
        {hits.slice(0, 2).map((hit) => <HitLink key={hit.id} hit={hit} onOpen={() => read(hit)} />)}
      </div>}
      <div id={id} hidden={!open}>
        {open && <div className={cn("pb-2", styles.arrival)}>
          <ul className={cn("border-t border-border/60", wide && "grid grid-cols-2 gap-x-8")}>
            {hits.map((hit, i) => <li key={hit.id} className={cn(i >= (wide ? 2 : 1) && "border-t border-border/60")}>
              <HitLink hit={hit} id={`${id}-${i}`} onOpen={() => read(hit)} />
            </li>)}
          </ul>
          {query.hasNextPage && <Button variant="ghost" className="-ml-2 min-h-11 h-auto whitespace-normal px-2" disabled={query.isFetching}
            onClick={() => { nextFocus.current = hits.length; void query.fetchNextPage(); }}>
            {query.isFetchingNextPage ? "Wird geladen …" : `Weitere Treffer (${news.decisions - hits.length})`}
          </Button>}
          {query.isFetchNextPageError && <p role="alert" className="text-hinweis text-muted-foreground">Die weiteren Treffer konnten nicht geladen werden.</p>}
        </div>}
      </div>
      {seen.isError && <p role="alert" className="pb-2 text-hinweis text-muted-foreground">Das hat nicht geklappt. Bitte versuch es noch einmal.</p>}
    </div>
  );
}

function HitLink({ hit, id, onOpen }: { hit: Hit; id?: string; onOpen: () => void }) {
  return <Link id={id} href={decisionHref(hit.id)} onClick={onOpen}
    className={`group flex min-w-0 items-center gap-3 rounded-lg py-2.5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary ${styles.row}`}>
    <span className="min-w-0 flex-1">
      <span lang="de" className="line-clamp-2 text-quelle font-semibold hyphens-auto group-hover:text-primary">{hit.title || "Beschluss ohne Titel"}</span>
      <span className="mt-1 flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-meta text-muted-foreground">
        <span>{hit.topics.map((t) => t.name).join(", ")} · {shortCommittee(hit.committee)} · {formatDate(hit.session_date)}</span>
        <OutcomeDot outcome={hit.outcome} />
      </span>
    </span>
    <ChevronRight className={`h-4 w-4 shrink-0 text-muted-foreground ${styles.arrow}`} aria-hidden />
  </Link>;
}
