"use client";

import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { History, CircleCheck, ChevronDown, ChevronRight, Loader2 } from "lucide-react";
import { createContext, useContext, useEffect, useId, useMemo, useRef, useState } from "react";
import { useAuth } from "@/lib/auth";
import { vertrag, type ApiAntwort } from "@/lib/vertrag";
import { sitzungHref } from "@/lib/routes";
import { shortCommittee } from "@/lib/committees";
import { Button, Skeleton, formatDate } from "@/components/ui";
import { HeuteWidget, useWidgetDetail, type WidgetSize } from "@/components/heute-widget";
import { TopicHits, focusReviewTitle, useHitsSeen, useTopicHits } from "@/components/today/topic-hits";
import { useFeature } from "@/lib/features";
import { cn } from "@/lib/utils";
import styles from "./seit-besuch-widget.module.css";

type Updates = ApiAntwort<"/today/updates">;
type Update = Updates["items"][number];
type Group = Updates["groups"][number];
type Kind = Group["kind"];
const labels: Record<Kind, string> = { protocol: "Protokolle & Ergebnisse", agenda: "Neue Tagesordnungen", agenda_change: "Tagesordnungen geändert" };
const order: Kind[] = ["agenda", "agenda_change", "protocol"];

/** What to mark as seen: single entries, a committee group, a whole kind —
 *  or, with nothing set, the whole review. The server resolves it against the
 *  review window. */
type Selection = { ids?: string[]; kind?: Kind; committee?: string };
const SeenContext = createContext<{ markSeen: (selection: Selection) => void; busy: boolean } | null>(null);

function range(first: string, last: string) {
  return first === last ? formatDate(first) : `${formatDate(first)} – ${formatDate(last)}`;
}

export function SeitBesuchWidget({ size, className }: { size?: WidgetSize; className?: string }) {
  const { user } = useAuth();
  const withHits = useFeature("heute-neu") && !!user;
  const topics = useTopicHits(withHits);
  const hitsSeen = useHitsSeen(topics.news?.total ?? 0);
  const queryClient = useQueryClient();
  const queryKey = ["today-updates", user?.id];
  const query = useQuery({
    queryKey,
    // Besuch aufzeichnen und Rückblick lesen in EINEM Aufruf — vorher erst
    // POST /today/visit und danach GET /today/updates, eine Netzlaufzeit mehr.
    // Die Reihenfolge hält der Server (routers/today.py), und solange diese
    // Abfrage läuft, lässt BesuchErfassen seinen eigenen POST weg.
    queryFn: () => vertrag.post("/today/visit/updates"),
    enabled: !!user,
  });
  const data = query.data;
  // The response IS the new review. Expanded committees reload their list
  // first so count and list change in the same moment (the mutation waits for
  // onSuccess, the buttons stay disabled until then).
  const apply = async (next: Updates) => {
    await queryClient.invalidateQueries({ queryKey: ["today-update-group"] });
    queryClient.setQueryData(queryKey, next);
    focusReviewTitle();
  };
  const markSeen = useMutation({
    mutationFn: (selection: Selection) => vertrag.post("/today/updates/seen", { since: data!.since, until: data!.until, ...selection }),
    onSuccess: apply,
  });
  const restore = useMutation({
    mutationFn: () => vertrag.del(`/today/updates/seen?since=${encodeURIComponent(data!.since)}&until=${encodeURIComponent(data!.until)}`),
    onSuccess: apply,
  });
  const busy = markSeen.isPending || restore.isPending || hitsSeen.busy;
  // Both answers usually arrive together, so the card fills once. After a
  // second whatever is there shows, and a line holds the place of the rest.
  const [waited, setWaited] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setWaited(true), 1000);
    return () => clearTimeout(timer);
  }, []);
  const loading = query.isPending || topics.pending;
  const hold = loading && !waited;
  const hidden = (data?.hidden ?? 0) + hitsSeen.hidden;
  const hits = <>
    {topics.pending && <div className="mt-3"><ZeilenSkelett breite="w-1/2" /></div>}
    {topics.failed && <div role="alert" className="mt-3">
      <p className="text-hinweis text-muted-foreground">Die Treffer zu deinen Themen konnten nicht geladen werden.</p>
      <Button variant="ghost" onClick={() => topics.query.refetch()} disabled={topics.query.isFetching} className="-ml-4 min-h-11 h-auto whitespace-normal">Erneut versuchen</Button>
    </div>}
    {topics.news && <div className="@container/rueckblick mt-3">
      <TopicHits news={topics.news} query={topics.query} onSeen={() => hitsSeen.seen.mutate()} busy={busy} />
    </div>}
  </>;
  // "Alles gesehen" lives in the footer, not the header: next to the long
  // title it wrapped into a second header line on phones (Tim, 03.12.2026).
  const footer = data && !hold && (data.total > 0 || hidden > 0) && <div className="flex flex-wrap items-center justify-between gap-x-4">
    {data.total > 0 && <button type="button" onClick={() => { markSeen.mutate({}); if (topics.news) hitsSeen.seen.mutate(); }} disabled={busy}
      className="-ml-2 inline-flex min-h-11 items-center gap-2 rounded-lg px-2 text-sm font-medium text-primary transition-colors hover:bg-primary/[0.06] focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary disabled:opacity-60">
      <CircleCheck className="h-[18px] w-[18px]" aria-hidden />Alles gesehen
    </button>}
    {hidden > 0 && <button type="button" disabled={busy}
      onClick={() => { if (data.hidden > 0) restore.mutate(); if (hitsSeen.hidden > 0) hitsSeen.back.mutate(); }}
      aria-label={hidden === 1 ? "1 gesehenen Eintrag wieder einblenden" : `${hidden} gesehene Einträge wieder einblenden`}
      className="-mr-2 ml-auto inline-flex min-h-11 items-center rounded-lg px-2 text-sm text-muted-foreground transition-colors hover:text-primary focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary disabled:opacity-60">
      Wieder einblenden ({hidden})
    </button>}
  </div>;
  return (
    // Beim ersten Besuch NICHT „Neu bei Ratslotse": So heißt die Release-Karte
    // im Hinweis-Slot direkt darüber, und zwei gleiche Überschriften auf
    // einer Seite meinen zwei verschiedene Dinge (Review 07.10.2026).
    <HeuteWidget id="seit-besuch" title={data?.first_visit ? "Dein erster Rückblick" : "Seit deinem letzten Besuch"}
      icon={History} size={size} footer={footer || undefined} className={className}>
      {(hold || (query.isPending && !topics.news)) && <RueckblickSkelett />}
      {query.isError && <div role="alert">
        <p className="text-hinweis text-muted-foreground">Der Rückblick konnte nicht {data ? "aktualisiert" : "geladen"} werden.</p>
        <Button variant="ghost" onClick={() => query.refetch()} disabled={query.isFetching} className="min-h-11 h-auto whitespace-normal">Erneut versuchen</Button>
      </div>}
      {!hold && !data && hits}
      {!hold && query.isPending && topics.news && <div className="mt-2"><ZeilenSkelett breite="w-2/5" /></div>}
      {data && !hold && <div className="inhalt-auf">
        <p className="text-hinweis text-muted-foreground">
          {data.first_visit ? "Zum Einstieg: die letzten sieben Tage." : `Seit ${formatDate(data.since)} – auch außerhalb deiner Themen.`}
        </p>
        {hits}
        <SeenContext.Provider value={{ markSeen: selection => markSeen.mutate(selection), busy }}>
          {data.total > 0 ? <div className={cn("@container/rueckblick space-y-2", topics.news ? "mt-2" : "mt-3")}>
            {order.map(kind => {
              const groups = data.groups.filter(group => group.kind === kind);
              return groups.length > 0 && <UpdateSection key={`${data.until}-${kind}`} kind={kind} groups={groups} window={data} userId={user!.id} />;
            })}
          </div> : topics.pending ? null : topics.news || topics.failed ? <p className="mt-3 text-hinweis text-muted-foreground">Sonst keine neuen Unterlagen.</p>
          : hidden > 0 ? <p className="mt-3 text-quelle font-medium">Alles gesehen.</p>
          : topics.quiet ? <p className="mt-3 text-quelle font-medium">Nichts Neues, auch nicht zu deinen Themen.</p> : <div className="mt-3">
            <p className="text-quelle font-medium">Keine neuen relevanten Ratsunterlagen in diesem Zeitraum.</p>
            <p className="mt-1 text-hinweis text-muted-foreground">Hier erscheinen Tagesordnungen für Sitzungen ab heute und ergänzte Protokolle mit ihren Ergebnissen.</p>
          </div>}
        </SeenContext.Provider>
        {(markSeen.isError || restore.isError || hitsSeen.seen.isError || hitsSeen.back.isError) && <p role="alert" className="mt-1 text-hinweis text-muted-foreground">Das hat nicht geklappt. Bitte versuch es noch einmal.</p>}
      </div>}
    </HeuteWidget>
  );
}

/** Zeitraum-Zeile und zwei Arten-Zeilen (Zahl, Name, Meta) — die Form, die der
 *  Rückblick fast immer hat. Vorher stand hier ein einzelner Satz, und die
 *  Karte sprang beim Eintreffen auf ihre doppelte Höhe. */
function RueckblickSkelett() {
  return <div aria-busy="true">
    <span role="status" className="sr-only">Dein Rückblick wird geladen.</span>
    <div aria-hidden>
      <Skeleton className="h-3.5 w-3/5" />
      <div className="mt-3 space-y-2">
        {["w-2/5", "w-1/2"].map(breite => <ZeilenSkelett key={breite} breite={breite} />)}
      </div>
    </div>
  </div>;
}

function ZeilenSkelett({ breite }: { breite: string }) {
  return <div aria-hidden className="flex items-center gap-2.5 rounded-xl bg-primary/[0.045] px-3 py-2.5">
    <Skeleton className="h-7 w-5 shrink-0" />
    <div className="min-w-0 flex-1">
      <Skeleton className={`h-4 ${breite}`} />
      <Skeleton className="mt-1.5 h-3 w-3/4" />
    </div>
  </div>;
}

function UpdateSection({ kind, groups, window, userId }: { kind: Kind; groups: Group[]; window: Updates; userId: number }) {
  const [expanded, setExpanded] = useState(false);
  const [visible, setVisible] = useState(4);
  const detail = useWidgetDetail();
  const id = useId();
  const count = groups.reduce((n, group) => n + group.count, 0);
  const firstDate = groups.map(group => group.first_session_date).sort()[0];
  const lastDate = groups.map(group => group.last_session_date).sort().at(-1)!;
  // Every section is one tinted tile, closed or open, so the rows below read as
  // this section's (Tim, 04.12.2026) and opening it moves nothing. The tile's
  // own padding keeps the count off its edge. At very large text the tile
  // would take the room the rows need, so there the sections stay plain.
  return <div className="rounded-xl @[15rem]/rueckblick:bg-primary/[0.045] @[15rem]/rueckblick:px-3">
    <div className="flex items-center gap-1">
      <button type="button" aria-expanded={expanded} aria-controls={id} onClick={() => setExpanded(!expanded)}
        className={`-ml-2 flex min-w-0 flex-1 items-center gap-2.5 rounded-lg px-2 py-2 text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary ${styles.row}`}>
        <span className="shrink-0 font-display text-2xl font-bold tabular-nums text-primary" aria-hidden>{count}</span>
        <span className="min-w-0 flex-1">
          <span className="block text-quelle font-semibold"><span className="sr-only">{count} </span>{labels[kind]}</span>
          <span className="mt-1 block text-meta text-muted-foreground">
            {kind === "protocol" ? `${groups.length} ${groups.length === 1 ? "Gremium" : "Gremien"} · ${range(firstDate, lastDate)}` : `Für Sitzungen ab heute · nächster Termin ${formatDate(firstDate)}`}
          </span>
        </span>
        <ChevronDown className={`h-4 w-4 shrink-0 text-muted-foreground ${styles.chevron} ${expanded ? styles.expanded : ""}`} aria-hidden />
      </button>
      {/* Only with room to spare: at very large text the big count, the chevron
          and a 44 px button no longer fit next to the label (320 px, 200 %).
          "Alles gesehen" and the rows below still cover it there. */}
      <SeenButton selection={{ kind }} label={`${labels[kind]}: alle als gesehen markieren`}
        className="hidden @[15rem]/rueckblick:flex" />
    </div>
    {!expanded && detail === "expanded" && <div className="grid grid-cols-2 gap-x-6 pb-2">
      {groups.slice(0, 2).map(group => <UpdateLink key={group.committee} item={group.latest} />)}
    </div>}
    <div id={id} hidden={!expanded}>
      {expanded && <div className={`flex pb-2 @[15rem]/rueckblick:gap-2.5 ${styles.arrival}`}>
        {/* The section's own line, from under the count down to its last
            committee. The gutter is the count again, invisible, so the
            committees start exactly under the section title whatever its
            number of digits. Only with room, like the tile. */}
        <span aria-hidden className="relative hidden shrink-0 select-none font-display text-2xl font-bold tabular-nums text-transparent @[15rem]/rueckblick:block">
          {count}
          <span className="absolute bottom-1 top-0 left-[calc(0.5ch-1px)] w-0.5 rounded-full bg-primary/30" />
        </span>
        <div className="min-w-0 flex-1">
          <ul className="divide-y divide-border/60">
            {groups.slice(0, visible).map(group => <li key={group.committee}>
              <UpdateGroup group={group} window={window} userId={userId} />
            </li>)}
          </ul>
          {visible < groups.length && <Button variant="ghost" className="min-h-11 h-auto whitespace-normal" onClick={() => setVisible(visible + 4)}>
            Weitere Gremien ({groups.length - visible})
          </Button>}
        </div>
      </div>}
    </div>
  </div>;
}

function UpdateGroup({ group, window, userId }: { group: Group; window: Updates; userId: number }) {
  const [expanded, setExpanded] = useState(false);
  const id = useId();
  if (group.count === 1) return <UpdateLink item={group.latest} dismissible />;
  const art = group.kind === "protocol" ? "Protokolle" : "Sitzungen";
  return <div>
    <div className="flex items-center gap-1">
      <button type="button" aria-expanded={expanded} aria-controls={id} onClick={() => setExpanded(!expanded)}
        className={`flex min-w-0 flex-1 items-center gap-3 rounded-lg py-2.5 text-left text-quelle focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary ${styles.row}`}>
        <span className="min-w-0 flex-1">
          <span className="block font-semibold" title={group.committee}>{shortCommittee(group.committee)}</span>
          <span className="mt-1 block text-meta text-muted-foreground">
            {group.count} {art} · {range(group.first_session_date, group.last_session_date)}
          </span>
        </span>
        <ChevronDown className={`h-4 w-4 shrink-0 ${styles.chevron} ${expanded ? styles.expanded : ""}`} aria-hidden />
      </button>
      <SeenButton selection={{ kind: group.kind, committee: group.committee }}
        label={`${group.committee}: alle ${art} als gesehen markieren`} />
    </div>
    <div id={id} hidden={!expanded}>
      {expanded && <GroupEntries group={group} window={window} userId={userId} />}
    </div>
  </div>;
}

function GroupEntries({ group, window, userId }: { group: Group; window: Updates; userId: number }) {
  const nextFocus = useRef<number | null>(null);
  const id = useId();
  const query = useInfiniteQuery({
    queryKey: ["today-update-group", userId, window.since, window.until, group.kind, group.committee],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => vertrag.get(`/today/updates?offset=${pageParam}&limit=3&since=${encodeURIComponent(window.since)}&until=${encodeURIComponent(window.until)}&kind=${group.kind}&committee=${encodeURIComponent(group.committee)}`),
    getNextPageParam: (last, pages) => {
      const shown = pages.reduce((n, page) => n + page.items.length, 0);
      return shown < last.total ? shown : undefined;
    },
  });
  const items = useMemo(() => query.data?.pages.flatMap(page => page.items) ?? [], [query.data]);
  useEffect(() => {
    if (nextFocus.current !== null && items.length > nextFocus.current) {
      document.getElementById(`${id}-${items[nextFocus.current].id}`)?.focus();
      nextFocus.current = null;
    }
  }, [items, id]);
  return <div className={`ml-2 border-l border-border pl-3 ${styles.arrival}`}>
    {query.isPending && <p role="status" className="py-3 text-hinweis text-muted-foreground">Sitzungen werden geladen.</p>}
    {query.isError && <div role="alert" className="py-2 text-hinweis text-muted-foreground">
      <p>Die Sitzungen konnten nicht {items.length ? "aktualisiert" : "geladen"} werden.</p>
      <Button variant="ghost" className="min-h-11 h-auto whitespace-normal" disabled={query.isFetching}
        onClick={() => query.isFetchNextPageError ? query.fetchNextPage() : query.refetch()}>Erneut versuchen</Button>
    </div>}
    <ul className="divide-y divide-border/60">{items.map(item => <li key={item.id}><UpdateLink item={item} id={`${id}-${item.id}`} inGroup dismissible /></li>)}</ul>
    {query.hasNextPage && <Button variant="ghost" className="min-h-11 h-auto whitespace-normal" disabled={query.isFetching}
      onClick={() => { nextFocus.current = items.length; void query.fetchNextPage(); }}>
      {query.isFetchingNextPage ? "Wird geladen …" : `Weitere Sitzungen (${query.data!.pages[0].total - items.length})`}
      {query.isFetchingNextPage && <Loader2 className="ml-2 h-4 w-4 motion-safe:animate-spin" aria-hidden />}
    </Button>}
  </div>;
}

/** Takes entries out of the review. A ringed check, so it never reads as one
 *  more chevron next to the row's own arrow (Tim, 03.12.2026). No menu, no
 *  confirmation: "Wieder einblenden" in the footer brings everything back. */
function SeenButton({ selection, label, className }: { selection: Selection; label: string; className?: string }) {
  const seen = useContext(SeenContext);
  if (!seen) return null;
  return <button type="button" onClick={() => seen.markSeen(selection)} disabled={seen.busy}
    aria-label={label} title="Als gesehen markieren"
    className={cn("flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-primary/[0.06] hover:text-primary focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary disabled:opacity-60", className)}>
    <CircleCheck className="h-5 w-5" strokeWidth={1.75} aria-hidden />
  </button>;
}

function UpdateLink({ item, inGroup = false, id, dismissible = false }: { item: Update; inGroup?: boolean; id?: string; dismissible?: boolean }) {
  const link = <Link id={id} href={sitzungHref(item.ksinr)}
    aria-label={`${item.committee}. Sitzung vom ${formatDate(item.session_date)}${item.decision_count ? `. ${item.decision_count} Ergebnisse` : ""}. Bei Ratslotse ergänzt am ${formatDate(item.arrived)}.`}
    className={`group flex min-w-0 flex-1 items-center gap-3 rounded-lg py-2.5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary ${styles.row}`}>
    <span className="min-w-0 flex-1">
      <span className="block text-quelle font-semibold group-hover:text-primary">{inGroup ? `Sitzung vom ${formatDate(item.session_date)}` : shortCommittee(item.committee)}</span>
      <span className="mt-1 block text-meta text-muted-foreground">
        {inGroup ? `Ergänzt am ${formatDate(item.arrived)}` : `Sitzung vom ${formatDate(item.session_date)}`}
        {item.kind === "protocol" && item.decision_count > 0 ? ` · ${item.decision_count} ${item.decision_count === 1 ? "Ergebnis" : "Ergebnisse"}` : ""}
      </span>
    </span>
    <ChevronRight className={`h-4 w-4 shrink-0 text-muted-foreground ${styles.arrow}`} aria-hidden />
  </Link>;
  if (!dismissible) return link;
  return <div className="flex items-center gap-1">
    {link}
    <SeenButton selection={{ ids: [item.id] }}
      label={`${item.committee}, Sitzung vom ${formatDate(item.session_date)} als gesehen markieren`} />
  </div>;
}
