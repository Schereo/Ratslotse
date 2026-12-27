"use client";

import { BookmarkCard, BookmarkFilter, BookmarksEmpty, BookmarksNoMatch, SessionCluster, useBookmarkList } from "@/components/bookmark-list";
import { CardListSkeleton, ErrorState, PageHeader } from "@/components/ui";

export function BookmarksView() {
  const list = useBookmarkList();
  const { query, entries, search, filtered, grouped, actions, leeren } = list;

  if (query.isPending) return <><PageHeader title="Merkliste" description="Deine gespeicherten Ratsinhalte an einem Ort." /><div className="mt-6"><CardListSkeleton rows={4} /></div></>;
  if (query.isError) return <><PageHeader title="Merkliste" description="Deine gespeicherten Ratsinhalte an einem Ort." /><div className="mt-6"><ErrorState title="Merkliste konnte nicht geladen werden" onRetry={() => void query.refetch()} busy={query.isFetching} /></div></>;

  return (
    <div className="mx-auto max-w-5xl">
      <PageHeader title="Merkliste" description="Nach Sitzung gebündelt – damit auch viele gemerkte TOPs übersichtlich bleiben." />
      {!entries.length ? (
        <div className="mt-6">
          <BookmarksEmpty />
        </div>
      ) : (
        <>
          <BookmarkFilter list={list} className="mt-6" />

          {filtered.length ? (
            <section className="mt-6" aria-label="Gefilterte Merkliste">
              <div className="mb-3 flex items-baseline justify-between gap-3">
                <h2 className="font-display text-lg font-bold text-foreground">
                  {filtered.length} {filtered.length === 1 ? "gemerkter Eintrag" : "gemerkte Einträge"}
                </h2>
                <p className="text-xs text-muted-foreground">
                  {grouped.length} {grouped.length === 1 ? "Sitzung" : "Sitzungen"}
                </p>
              </div>
              <div className="space-y-3">
                {grouped.map((group) => group.session || group.entries[0]?.ksinr != null ? (
                  <SessionCluster key={group.key} groupKey={group.key} session={group.session}
                    entries={group.entries} forceExpanded={Boolean(search.trim())} {...actions} />
                ) : (
                  <BookmarkCard key={group.key} entry={group.entries[0]} {...actions} />
                ))}
              </div>
            </section>
          ) : (
            <div className="mt-6">
              <BookmarksNoMatch onReset={leeren} />
            </div>
          )}
        </>
      )}
    </div>
  );
}
