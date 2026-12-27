"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { Button } from "@/components/ui";
import { cn } from "@/lib/utils";
import styles from "./review.module.css";

/** What a list needs of its `useInfiniteQuery`. */
export type Pages = {
  hasNextPage: boolean; isFetching: boolean; isFetchingNextPage: boolean; isFetchNextPageError: boolean;
  fetchNextPage: () => unknown;
};

/** One side of the review: at most three rows, the others behind one line.
 *
 *  Alone in the card it takes both columns and shows four, so nothing stands
 *  empty beside it. One row more than that is shown right away: „1 weitere"
 *  would take the same room. Opening only adds rows below; the ones above
 *  neither move nor load again (Tim, 27.12.2026). */
export function ReviewList({ title, alone, rows, total, more, pages }: {
  title: string; alone: boolean; rows: { key: string | number; node: ReactNode }[];
  /** How many rows there are, loaded or not. */
  total: number;
  more: (left: number) => string;
  pages: Pages;
}) {
  const [open, setOpen] = useState(false);
  const preview = alone ? 4 : 3;
  const closed = total <= preview + 1 ? total : preview;
  const shown = open ? rows : rows.slice(0, closed);
  const left = total - shown.length;

  const list = useRef<HTMLUListElement>(null);
  const nextFocus = useRef<number | null>(null);
  useEffect(() => {
    if (nextFocus.current === null || shown.length <= nextFocus.current) return;
    list.current?.children[nextFocus.current]?.querySelector("a")?.focus({ preventScroll: true });
    nextFocus.current = null;
  }, [shown.length]);

  function toggle() {
    if (left <= 0) return setOpen(false);
    nextFocus.current = shown.length;
    setOpen(true);
    if (pages.hasNextPage) void pages.fetchNextPage();
  }

  return <section className="min-w-0">
    <h3 className={alone ? "sr-only" : "mb-1.5 text-hinweis font-semibold text-muted-foreground"}>{title}</h3>
    <ul ref={list} className={cn("grid gap-y-1", alone && "gap-x-9 @[42rem]/review:grid-cols-2")}>
      {shown.map(({ key, node }, i) => <li key={key} className={cn("min-w-0", i >= closed && styles.added)}>{node}</li>)}
    </ul>
    {(left > 0 || total > closed) && <Button variant="ghost" onClick={toggle} disabled={pages.isFetching && left > 0}
      className="-ml-2 mt-1 h-auto min-h-11 whitespace-normal px-2 text-primary">
      {pages.isFetchingNextPage ? "Wird geladen …" : left > 0 ? more(left) : "Weniger anzeigen"}
    </Button>}
    {pages.isFetchNextPageError && <p role="alert" className="text-hinweis text-muted-foreground">Das Laden hat nicht geklappt. Bitte versuch es noch einmal.</p>}
  </section>;
}

/** The row of both lists: a picture or a date, then one or two lines — below
 *  each other where very large text leaves no room beside it. */
export const ROW = cn("group -mx-2 flex min-w-0 flex-col gap-x-3.5 gap-y-1 rounded-xl px-2 py-1.5 @[15rem]/review:flex-row @[15rem]/review:items-center",
  "focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary", styles.row);
