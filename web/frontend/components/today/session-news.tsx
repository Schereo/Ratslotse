"use client";

import { useInfiniteQuery } from "@tanstack/react-query";
import Link from "next/link";
import { OUTCOME_DOT_CLS } from "@/components/decision-ui";
import { DateTile } from "@/components/tagesordnung";
import { ReviewList, ROW } from "@/components/today/review-list";
import { formatDate } from "@/components/ui";
import { shortCommittee } from "@/lib/committees";
import { sitzungHref } from "@/lib/routes";
import { cn } from "@/lib/utils";
import { vertrag, type ApiAntwort } from "@/lib/vertrag";

type Updates = ApiAntwort<"/today/updates">;
type Item = Updates["items"][number];

const MORE = 10;

/** New results and agendas, one row per session. The first page is the one the
 *  review came with. */
export function SessionNews({ data, userId, alone }: { data: Updates; userId: number; alone: boolean }) {
  const query = useInfiniteQuery({
    queryKey: ["today-sessions", userId, data.since, data.until, data.total],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => vertrag.get(`/today/updates?offset=${pageParam}&limit=${MORE}&since=${encodeURIComponent(data.since)}&until=${encodeURIComponent(data.until)}`),
    getNextPageParam: (last, pages) => {
      const shown = pages.reduce((n, page) => n + page.items.length, 0);
      return last.items.length > 0 && shown < last.total ? shown : undefined;
    },
    initialData: { pages: [data], pageParams: [0] },
    staleTime: Infinity,
  });
  const items = query.data.pages.flatMap((page) => page.items);
  return <ReviewList title="Neu aus den Sitzungen" alone={alone} total={data.total} pages={query}
    more={(left) => left === 1 ? "1 weitere Sitzung" : `${left} weitere Sitzungen`}
    rows={items.map((item) => ({ key: item.id, node: <SessionRow item={item} /> }))} />;
}

function SessionRow({ item }: { item: Item }) {
  const text = item.kind === "protocol" ? resultText(item) : agendaText(item);
  // The tile names day and month. Minutes from half a year ago need the year.
  const old = Date.parse(item.arrived) - Date.parse(item.session_date) > 180 * 86_400_000;
  return <Link href={sitzungHref(item.ksinr)} className={ROW}
    aria-label={`${item.committee}, Sitzung vom ${formatDate(item.session_date)}. ${text}`}>
    <DateTile iso={item.session_date} tinted />
    <span className="min-w-0 flex-1">
      <span className="block text-quelle font-semibold group-hover:text-primary" title={item.committee}>
        {shortCommittee(item.committee)}
        {old && <span className="font-normal text-muted-foreground"> {item.session_date.slice(0, 4)}</span>}
      </span>
      {item.kind === "protocol" && item.decision_count > 0 && <ResultStrip item={item} />}
      <span className="mt-1 block text-meta text-muted-foreground">{text}</span>
    </span>
  </Link>;
}

const agendaText = ({ kind, item_count: n }: Item) =>
  `${kind === "agenda" ? "Neue Tagesordnung" : "Tagesordnung geändert"}${n > 0 ? `, ${n} ${n === 1 ? "Punkt" : "Punkte"}` : ""}`;

/** „11 von 16 angenommen, 4 vertagt" — every colour of the strip by name. */
export function resultText({ outcomes, decision_count: all }: Pick<Item, "outcomes" | "decision_count">): string {
  if (!all) return "Protokoll liegt vor";
  const parts = ([["accepted", "angenommen"], ["rejected", "abgelehnt"], ["postponed", "vertagt"]] as const)
    .flatMap(([key, word]): [number, string][] => outcomes[key] ? [[outcomes[key], word]] : []);
  if (!parts.length && outcomes.noted) parts.push([outcomes.noted, "zur Kenntnis genommen"]);
  if (!parts.length) return `${all} ${all === 1 ? "Punkt" : "Punkte"} behandelt`;
  return parts.map(([n, word], i) => i > 0 ? `${n} ${word}` : n < all ? `${n} von ${all} ${word}` : all > 1 ? `Alle ${all} ${word}` : `1 Punkt, ${word}`).join(", ");
}

/** One dash per decision. What was only noted or ended without a vote is grey:
 *  the line below names every colour, and those it does not. */
function ResultStrip({ item: { outcomes, decision_count: all } }: { item: Item }) {
  const voted = (["accepted", "postponed", "rejected"] as const).flatMap((key) => Array.from({ length: outcomes[key] ?? 0 }, () => key));
  const noted = outcomes.noted ?? 0;
  return <span aria-hidden className={cn("mt-1.5 flex", all > 20 ? "gap-px" : "gap-[3px]")}
    title={noted > 0 ? `${noted} zur Kenntnis genommen` : undefined}>
    {Array.from({ length: all }, (_, i) => <span key={i}
      className={cn("h-[7px] min-w-0 max-w-[13px] flex-1 rounded-full", voted[i] ? OUTCOME_DOT_CLS[voted[i]] : "bg-muted-foreground/25")} />)}
  </span>;
}
