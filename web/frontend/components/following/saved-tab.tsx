"use client";

import Link from "next/link";
import { CalendarDays, Trash2 } from "lucide-react";
import { NOTICE, ReportsOff } from "@/components/bescheid/notify-choice";
import { useSwitch, useSwitchState } from "@/components/bescheid/state";
import {
  BookmarkCard, BookmarkFilter, BookmarksEmpty, BookmarksNoMatch, SessionCluster, UNSAVE, useBookmarkList,
  type BookmarkActions, type SessionGroup,
} from "@/components/bookmark-list";
import { Button, CardListSkeleton, ErrorState, formatDate } from "@/components/ui";
import { sitzungHref } from "@/lib/routes";
import type { BookmarkEntry } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Up to this many entries lie open, each with its switch. */
const OPEN_UP_TO = 8;

/** "Gemerkt" in "Was du verfolgst": the saved entries by session. */
export function SavedTab() {
  const list = useBookmarkList({ inTab: true });
  const { query, entries, search, filtered, grouped, leeren } = list;
  const state = useSwitchState({ result: true });
  const flip = useSwitch();

  if (query.isPending) return <CardListSkeleton rows={4} />;
  if (query.isError) {
    return (
      <ErrorState title="Gemerktes konnte nicht geladen werden"
        onRetry={() => void query.refetch()} busy={query.isFetching} />
    );
  }
  if (!entries.length) return <BookmarksEmpty title="Noch nichts gemerkt" />;

  // The switch is the one behind the bell of the item — same state, same tap.
  const target = (e: BookmarkEntry) => e.kind === "agenda_item" && e.ksinr != null && e.item_number
    ? { kind: "result" as const, ksinr: e.ksinr, item_number: e.item_number } : null;
  const withState = (e: BookmarkEntry): BookmarkEntry => {
    const t = target(e);
    return t && !e.decision ? { ...e, notify_result: state.isOn(t) } : e;
  };
  const actions: BookmarkActions = {
    ...list.actions,
    inTab: true,
    onNotify: (id, on) => {
      const t = target(entries.find((e) => e.id === id)!);
      if (t) flip({ ...t, on });
    },
  };
  const open = entries.length <= OPEN_UP_TO;

  return (
    <div className="@container">
      <BookmarkFilter list={list} inline />
      {entries.some((e) => withState(e).notify_result && !e.decision) && (
        <ReportsOff kind="result" className={cn(NOTICE, "mb-0 mt-3")} />
      )}
      {filtered.length === 0 ? <div className="mt-6"><BookmarksNoMatch title="Nichts Passendes gemerkt" onReset={leeren} /></div> : (
        <div className={open ? "mt-4 grid gap-x-4 gap-y-6 grid-flow-row-dense @4xl:grid-cols-2" : "mt-4 space-y-3"}>
          {grouped.map((group) => {
            const own = group.entries.map(withState);
            if (!group.session && own[0].ksinr == null) return <BookmarkCard key={group.key} entry={own[0]} {...actions} />;
            return open
              ? <OpenSession key={group.key} group={{ ...group, entries: own }} actions={actions} />
              : <SessionCluster key={group.key} groupKey={group.key} session={group.session} entries={own}
                  forceExpanded={Boolean(search.trim())} {...actions} />;
          })}
        </div>
      )}
    </div>
  );
}

/** A session with its saved items below it. When the session itself is saved,
 *  this line is its entry: a card with nothing but the name would repeat it. */
function OpenSession({ group: { session, entries }, actions }: { group: SessionGroup; actions: BookmarkActions }) {
  const own = entries.find((e) => e.kind === "session");
  const items = entries.filter((e) => e !== own);
  const ksinr = entries[0].ksinr;
  const name = session?.committee || entries[0].subtitle || "Sitzung";
  const when = [
    session?.session_date && formatDate(session.session_date),
    session?.session_time && `${session.session_time} Uhr`, session?.location,
  ].filter(Boolean).join(" · ");
  return (
    // One item takes half the width, so that two sessions stand side by side.
    <section className={cn("min-w-0", items.length > 1 && "@4xl:col-span-2")}>
      <div className={cn("flex items-center gap-3", own && !items.length && "rounded-xl border border-border bg-card py-1.5 pl-4 pr-2 shadow-sm")}>
        <CalendarDays className="mt-2 h-4 w-4 flex-none self-start text-primary" aria-hidden />
        <div className="min-w-0 flex-1 py-1.5">
          <h3 className="text-sm font-semibold leading-snug text-foreground">
            {ksinr != null ? <Link href={sitzungHref(ksinr)} className="hover:text-primary hover:underline">{name}</Link> : name}
            {own && <span className="ml-2 whitespace-nowrap text-xs font-normal text-muted-foreground">Sitzung gemerkt</span>}
          </h3>
          {when && <p className="mt-0.5 text-xs tabular-nums text-muted-foreground">{when}</p>}
        </div>
        {own && (
          <Button variant="ghost" size="icon" onClick={() => actions.onDelete(own.id)} disabled={actions.busy}
            aria-label={`Sitzung ${name} nicht mehr merken`} title={UNSAVE}
            className="h-11 w-11 flex-none text-muted-foreground hover:text-destructive">
            <Trash2 />
          </Button>
        )}
      </div>
      {items.length > 0 && (
        <div className={cn("mt-2 grid gap-3", items.length > 1 && "@4xl:grid-cols-2 @4xl:gap-x-4")}>
          {items.map((entry) => <BookmarkCard key={entry.id} entry={entry} showSession={false} {...actions} />)}
        </div>
      )}
    </section>
  );
}
