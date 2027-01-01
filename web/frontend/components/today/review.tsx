"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, History } from "lucide-react";
import { useEffect, useState } from "react";
import { HeuteWidget, type WidgetSize } from "@/components/heute-widget";
import { SessionNews } from "@/components/today/session-news";
import { TopicHits, focusReviewTitle, useHitsSeen, useTopicHits } from "@/components/today/topic-hits";
import { Button, Skeleton } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";
import { vertrag, type ApiAntwort } from "@/lib/vertrag";

type Updates = ApiAntwort<"/today/updates">;

const FOOT = "inline-flex min-h-11 items-center rounded-lg px-2 text-sm transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary disabled:opacity-60";

/** „seit Mittwoch, 23. Dezember"; after a week the weekday says nothing. */
function sinceText(iso: string): string {
  const since = new Date(iso);
  const now = new Date();
  const recent = now.getTime() - since.getTime() < 7 * 86_400_000;
  return `seit ${since.toLocaleDateString("de-DE", {
    day: "numeric", month: "long", timeZone: "Europe/Berlin",
    ...(recent ? { weekday: "long" } : since.getFullYear() !== now.getFullYear() ? { year: "numeric" } : {}),
  })}`;
}

/** „Seit deinem letzten Besuch" with the flag `heute-neu`: the own topics on
 *  the left, the sessions on the right, three rows each. Until 12/2026 it was
 *  three tinted sections with a big number, a chevron and a check in every row
 *  (`seit-besuch-widget.tsx`, still there without the flag): „man weiß nicht,
 *  wo man hingucken soll" (Tim, 27.12.2026).
 *
 *  Only „Alles gesehen" clears it, no longer every single row. */
export function Review({ size, className }: { size?: WidgetSize; className?: string }) {
  const { user } = useAuth();
  const topics = useTopicHits(!!user);
  const hitsSeen = useHitsSeen(topics.news?.total ?? 0);
  const queryClient = useQueryClient();
  // The key is shared with `BesuchErfassen`: while this runs, it sends no
  // visit of its own. Recording and reading are one request (routers/today.py).
  const queryKey = ["today-updates", user?.id];
  const query = useQuery({ queryKey, queryFn: () => vertrag.post("/today/visit/updates"), enabled: !!user });
  const data = query.data;
  const apply = (next: Updates) => {
    queryClient.setQueryData(queryKey, next);
    focusReviewTitle();
  };
  const markSeen = useMutation({
    mutationFn: () => vertrag.post("/today/updates/seen", { since: data!.since, until: data!.until }),
    onSuccess: apply,
  });
  const restore = useMutation({
    mutationFn: () => vertrag.del(`/today/updates/seen?since=${encodeURIComponent(data!.since)}&until=${encodeURIComponent(data!.until)}`),
    onSuccess: apply,
  });
  const busy = markSeen.isPending || restore.isPending || hitsSeen.busy;

  // Both answers usually arrive together, so the card fills once. After a
  // second whatever is there shows.
  const [waited, setWaited] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setWaited(true), 1000);
    return () => clearTimeout(timer);
  }, []);
  const hold = !waited && (query.isPending || topics.pending);

  const news = hold ? null : topics.news;
  const sessions = !hold && data && data.total > 0 ? data : null;
  const hidden = (data?.hidden ?? 0) + hitsSeen.hidden;
  const waiting = hold || query.isPending || topics.pending;
  const footer = !hold && (news || sessions || hidden > 0) && <div className="flex flex-wrap items-center justify-between gap-x-4">
    {(news || sessions) && <button type="button" disabled={busy}
      onClick={() => { if (sessions) markSeen.mutate(); if (news) hitsSeen.seen.mutate(); }}
      className={cn(FOOT, "-ml-2 gap-2 font-medium text-primary hover:bg-primary/[0.06]")}>
      <CircleCheck className="h-[18px] w-[18px]" aria-hidden />Alles gesehen
    </button>}
    {hidden > 0 && <button type="button" disabled={busy}
      onClick={() => { if (data?.hidden) restore.mutate(); if (hitsSeen.hidden > 0) hitsSeen.back.mutate(); }}
      className={cn(FOOT, "-mr-2 ml-auto text-muted-foreground hover:text-primary")}>
      Wieder einblenden
    </button>}
  </div>;

  return (
    <HeuteWidget id="seit-besuch" title={data?.first_visit ? "Dein erster Rückblick" : "Seit deinem letzten Besuch"}
      icon={History} size={size} className={className} footer={footer || undefined} metaBelow
      meta={data ? data.first_visit ? "die letzten sieben Tage" : sinceText(data.since) : query.isPending ? <Skeleton className="my-0.5 h-3.5 w-36" /> : undefined}>
      <div className="@container/review">
        {query.isError && <Failed text={`Der Rückblick konnte nicht ${data ? "aktualisiert" : "geladen"} werden.`} again={query.refetch} busy={query.isFetching} />}
        {!hold && topics.failed && <Failed text="Die Beschlüsse zu deinen Themen konnten nicht geladen werden." again={topics.query.refetch} busy={topics.query.isFetching} />}
        {(news || sessions) && <div className={cn("inhalt-auf grid gap-x-9 gap-y-5",
          news && sessions && "@[42rem]/review:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]")}>
          {news && <TopicHits news={news} query={topics.query} alone={!sessions} />}
          {sessions && user && <SessionNews key={sessions.until} data={sessions} userId={user.id} alone={!news} />}
        </div>}
        {!news && !sessions && (waiting ? <Placeholder />
          : data && <p className="inhalt-auf py-1 text-quelle">
            {hidden > 0 ? "Alles gesehen." : topics.quiet ? "Nichts Neues, auch nicht zu deinen Themen." : "Keine neuen Tagesordnungen oder Ergebnisse."}
          </p>)}
        {(markSeen.isError || restore.isError || hitsSeen.seen.isError || hitsSeen.back.isError)
          && <p role="alert" className="mt-1 text-hinweis text-muted-foreground">Das hat nicht geklappt. Bitte versuch es noch einmal.</p>}
      </div>
    </HeuteWidget>
  );
}

function Failed({ text, again, busy }: { text: string; again: () => unknown; busy: boolean }) {
  return <div role="alert" className="mb-2">
    <p className="text-hinweis text-muted-foreground">{text}</p>
    <Button variant="ghost" onClick={() => again()} disabled={busy} className="-ml-4 h-auto min-h-11 whitespace-normal">Erneut versuchen</Button>
  </div>;
}

/** Four rows in the shape of the list: two by two where there is room. */
function Placeholder() {
  return <div aria-busy="true">
    <span role="status" className="sr-only">Dein Rückblick wird geladen.</span>
    <div aria-hidden className="grid gap-x-9 gap-y-1 @[42rem]/review:grid-cols-2">
      {["w-3/5", "w-2/5", "w-1/2", "w-3/5"].map((width, i) => <div key={i} className="flex items-center gap-3.5 py-1.5">
        <Skeleton className="h-[58px] w-[58px] shrink-0 rounded-[14px]" />
        <div className="min-w-0 flex-1">
          <Skeleton className={cn("h-4", width)} />
          <Skeleton className="mt-2 h-3 w-2/5" />
        </div>
      </div>)}
    </div>
  </div>;
}
