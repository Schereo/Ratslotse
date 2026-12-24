"use client";

import Link from "next/link";
import { useFeature } from "@/lib/features";
import { punktHref, sitzungHref } from "@/lib/routes";
import { formatDate } from "@/lib/utils";

export type Item = { title: string; date: string; committee: string; ksinr: number; item_number: string | null };

/** The page of an agenda item, or its session where the item has none. */
export function useItemHref(): (item: Item) => string {
  const itemPage = useFeature("punkt-seite");
  return ({ ksinr, item_number: nr }) => (nr && itemPage ? punktHref(ksinr, nr) : sitzungHref(ksinr, nr ? [nr] : undefined));
}

/** An agenda item in a list: its subject, below it when and where. Leads to the
 *  item, or to the session where the item has no page. */
export function ItemLink({ item, extra }: { item: Item; extra?: string }) {
  return (
    <Link href={useItemHref()(item)} prefetch={false} className="group/item block py-2">
      <span className="block text-sm leading-snug text-foreground group-hover/item:text-primary group-hover/item:underline">{item.title}</span>
      <span className="mt-0.5 block text-meta text-muted-foreground">
        {formatDate(item.date)} · {item.committee}{extra && ` · ${extra}`}
      </span>
    </Link>
  );
}
