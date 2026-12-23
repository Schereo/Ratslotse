"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { ROSTER_URL } from "@/lib/analysis-urls";
import { AbrufFehler } from "@/components/abruf-fehler";
import { EmptyState, Segmented, TableSkeleton } from "@/components/ui";
import { NEUER_RAT_HREF } from "@/components/neuer-rat";
import { api } from "@/lib/api";
import { shortCommittee } from "@/lib/committees";
import { useFeature } from "@/lib/features";
import { useFlip } from "@/lib/flip";
import { arrange, inOrder, orderFromAddress, orderToAddress, type District, type Mode, type Order, partiesOf, type Roster, type RosterMember, type RosterTopic, type Row } from "@/lib/roster";
import { archivHref } from "@/lib/routes";
import { fetchShared, preloadShared } from "@/lib/shared-fetch";
import type { Topic } from "@/lib/types";
import { reportUiEvent, type UiEvent } from "@/lib/ui-events";
import { useFetch } from "@/lib/use-fetch";
import { cn } from "@/lib/utils";
import { AreaMap } from "./area-map";
import { Parties } from "./dots";
import { CouncilTitle, PAGE, PLATES, ROW, ROW_NOTE, ROW_TITLE, SWITCH } from "./frame";
import { Others } from "./others";
import { PeekCard, Plate, type Peek } from "./plate";
import { PeopleSkeleton } from "./skeleton";
import { CommitteeTables } from "./tables";
import { PartyVoices } from "./voices";

const MODES: { value: Mode; label: string }[] = [
  { value: "since", label: "Im Rat seit" },
  { value: "area", label: "Wahlbereich" },
  { value: "topic", label: "Thema" },
  { value: "faction", label: "Fraktion" },
  { value: "committee", label: "Ausschuss" },
  { value: "born", label: "Jahrgang" },
];
/** So long the card stays when the mouse leaves a plate: on the way to the next
 *  one there is no gap, and the next card does not have to fade in. */
const LINGER = 90;

const topicPath = (key: string) => `/council/roster/topic/${key}`;

/** Analyse → Personen: today's council as name plates that regroup, and below
 *  them everybody else with a page. The groups come from `app/roster_page.py`. */
export function PeopleView() {
  const { data, loading, error, refetch } = useFetch<Roster>(ROSTER_URL, { shared: true });
  // The key of "Meine Themen": the navigation has asked for them already.
  const topics = useQuery({ queryKey: ["topics"], queryFn: () => api.get<Topic[]>("/topics") });
  if (loading || topics.isPending) return <PeopleSkeleton />;
  if (!data) return <AbrufFehler error={error} onRetry={refetch} was="Diese Übersicht" />;
  if (data.members.length === 0 && data.others.length === 0) {
    return <EmptyState mascot="sleep" title="Noch keine Personen" hint="Es sind noch keine Anwesenheitslisten eingelesen." />;
  }
  const districts = (topics.data ?? []).flatMap((t) => (t.place_id ? [{ id: t.place_id, name: t.name }] : []));
  return (
    <div className={PAGE}>
      {data.members.length > 0 && <Plates roster={data} districts={districts} />}
      <Others roster={data} />
    </div>
  );
}

/** Reported once per visit, however often somebody taps. */
function useOnce() {
  const done = useRef(new Set<UiEvent>());
  return (event: UiEvent) => {
    if (done.current.has(event)) return;
    done.current.add(event);
    reportUiEvent(event);
  };
}

function Plates({ roster, districts }: { roster: Roster; districts: District[] }) {
  const client = useQueryClient();
  const address = useSearchParams();
  const report = useOnce();
  const elections = useFeature("neuer-rat");
  const mine = roster.views.some((v) => v.groups.some((g) => districts.some((d) => g.place_ids.includes(d.id))));
  // Whoever has saved a district starts with the people elected there.
  const [order, setOrder] = useState<Order>(() =>
    orderFromAddress(new URLSearchParams(address), roster) ?? { mode: mine ? "area" : "since", at: null });
  const [answers, setAnswers] = useState<Record<string, RosterTopic>>({});
  const [failed, setFailed] = useState<string | null>(null);
  const [waiting, setWaiting] = useState<string | null>(null);
  /** Whose quote is open, per party; without an entry the newest. */
  const [voices, setVoices] = useState<Record<string, string>>({});
  const [peek, setPeek] = useState<Peek | null>(null);
  const [party, setParty] = useState<string | null>(null);
  /** The constituency the mouse is on: on the map the other rows step back,
   *  in the rows they stay as they are. */
  const [area, setArea] = useState<{ key: string; on: "map" | "row" } | null>(null);
  const linger = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const wanted = useRef(0);
  const tapped = useRef<{ table: HTMLElement; top: number } | null>(null);
  // The table that was tapped stays under the finger, although the plates of
  // the one before it, further up, are gone. Before `useFlip`, which measures.
  useLayoutEffect(() => {
    const was = tapped.current;
    tapped.current = null;
    if (was) window.scrollBy({ top: was.table.getBoundingClientRect().top - was.top, behavior: "instant" });
  }, [order]);
  const { root, capture } = useFlip<HTMLDivElement>(`${order.mode}|${order.at}`, "buehne");

  const topic = order.mode === "topic" && order.at ? answers[order.at] ?? null : null;
  const missing = order.mode === "topic" && !topic ? order.at : null;
  useEffect(() => {
    if (!missing) return;
    let gone = false;
    fetchShared<RosterTopic>(client, topicPath(missing))
      .then((t) => { if (!gone) setAnswers((a) => ({ ...a, [missing]: t })); })
      .catch(() => { if (!gone) setFailed(missing); });
    return () => { gone = true; };
  }, [client, missing]);
  // The first topic is ready before anybody taps on "Thema".
  const firstTopic = roster.topics[0]?.key;
  useEffect(() => { if (firstTopic) preloadShared(client, topicPath(firstTopic)); }, [client, firstTopic]);
  useEffect(() => () => clearTimeout(linger.current), []);
  // A finger never leaves a plate: the card goes with a tap anywhere else.
  const byTouch = peek?.by === "touch";
  useEffect(() => {
    if (!byTouch) return;
    const outside = (e: Event) => {
      if (!(e.target as Element).closest?.("[data-peek],[data-flip]")) setPeek(null);
    };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [byTouch]);

  const show = (p: Peek | null) => {
    clearTimeout(linger.current);
    if (p) setPeek((open) => (open?.slug === p.slug && open.dot === p.dot ? { ...open, by: p.by } : { ...p, follows: open !== null }));
    else linger.current = setTimeout(() => setPeek(null), LINGER);
  };

  const choose = async (next: Order) => {
    const turn = ++wanted.current;
    setFailed(null);
    if (next.mode === "topic" && next.at && !answers[next.at]) {
      const key = next.at;
      setWaiting(key);
      try {
        // The plates stay where they are until the answer is there: they are
        // to glide to their new place, not to vanish in between.
        const answer = await fetchShared<RosterTopic>(client, topicPath(key));
        if (turn !== wanted.current) return;
        setAnswers((a) => ({ ...a, [key]: answer }));
      } catch {
        if (turn === wanted.current) { setFailed(key); setWaiting(null); }
        return;
      }
    }
    setWaiting(null);
    clearTimeout(linger.current);
    setPeek(null);
    capture();
    setOrder(next);
    setVoices({});
    report(next.mode === "topic" ? "roster_topic_chosen" : "roster_regrouped");
    const here = new URL(window.location.href);
    window.history.replaceState(null, "", `${here.pathname}?${orderToAddress(here.searchParams, next)}`);
  };
  const chooseMode = (mode: Mode) => void choose({
    mode, at: mode === "topic" ? roster.topics[0]?.key ?? null : mode === "committee" ? inOrder(roster.committees)[0]?.name ?? null : null,
  });

  const { sentence, rows } = arrange(roster, order, topic, districts);
  const members = new Map(roster.members.map((m) => [m.slug, m]));
  const committee = order.mode === "committee" ? roster.committees.find((c) => c.name === order.at) : undefined;
  const chips = order.mode === "topic" ? roster.topics.map((t) => ({ at: t.key, label: t.label })) : [];
  const peeked = peek ? members.get(peek.slug) : undefined;
  const speaking = rows.filter((r) => r.sayings);
  const parties = partiesOf(roster);
  const ranks = new Map(parties.flatMap((p) => p.slugs).map((slug, i) => [slug, i]));
  const picture = {
    members, onPeek: show, rank: (slug: string) => ranks.get(slug) ?? ranks.size,
    lit: peek ? new Set([peek.slug]) : party ? new Set(parties.find((p) => p.key === party)?.slugs) : null,
  };
  const areas = order.mode === "area" ? roster.views.find((v) => v.key === "area")?.groups ?? [] : [];
  const plates = rows.filter((r) => !r.sayings).map((row) => (
    <RowOfPlates key={row.key} row={row} members={members} chair={committee?.chair ?? null} peek={peek} onPeek={show}
      faded={area?.on === "map" && area.key !== row.key}
      onPoint={areas.length ? (on) => setArea(on ? { key: row.key, on: "row" } : null) : undefined} />
  ));

  return (
    <section aria-labelledby="der-rat" className="@container">
      <CouncilTitle count={roster.members.length} />
      <p aria-live="polite" className="mt-0.5 min-h-5 text-sm text-muted-foreground">{sentence}</p>
      <Segmented className={SWITCH} value={order.mode} onChange={chooseMode}
        options={roster.topics.length ? MODES : MODES.filter((m) => m.value !== "topic")} />
      {chips.length > 0 && (
        <div role="group" aria-label="Thema wählen" className="mt-3 flex flex-wrap gap-1.5">
          {chips.map((c) => (
            <button key={c.at} type="button" aria-pressed={order.at === c.at} aria-busy={waiting === c.at}
              onClick={() => { if (order.at !== c.at) void choose({ mode: order.mode, at: c.at }); }}
              className={cn("inline-flex min-h-8 items-center rounded-full border px-3 text-sm transition-colors duration-tipp",
                order.at === c.at ? "border-primary bg-primary text-primary-foreground"
                  : "border-border bg-card text-foreground hover:bg-muted", waiting === c.at && "text-muted-foreground")}>
              {c.label}
            </button>
          ))}
        </div>
      )}
      {failed && (
        <p role="alert" className="mt-3 text-sm text-signal-ink">
          Das konnte ich nicht laden.{" "}
          <button type="button" className="min-h-6 font-medium underline"
            onClick={() => void choose({ mode: "topic", at: failed })}>Nochmal versuchen</button>
        </p>
      )}
      <div ref={root} className="relative mt-3">
        {missing && !failed && <TableSkeleton rows={5} cols={3} />}
        {speaking.length > 0 && (
          <div className="grid grid-cols-1 gap-x-10 @2xl:grid-cols-2">
            {speaking.map((row) => (
              <PartyVoices key={row.key} row={row} members={members} speaker={voices[row.key]}
                onSpeak={(slug) => setVoices((v) => ({ ...v, [row.key]: slug }))} />
            ))}
          </div>
        )}
        {committee ? (
          <div className="flex flex-col">
            <div className="order-last mt-3 @4xl:order-first @4xl:mb-2 @4xl:mt-0">
              <Parties parties={parties} lit={party} onLight={setParty}>
                <span className="inline-flex min-h-7 items-center gap-1.5 whitespace-nowrap px-1.5">
                  <span aria-hidden className="h-3 w-3 rounded-full border-2 border-foreground" />Vorsitz
                </span>
                <span className="inline-flex min-h-7 items-center gap-1.5 whitespace-nowrap px-1.5">
                  <span aria-hidden className="h-2.5 w-2.5 rounded-full border-2 border-muted-foreground" />berät mit
                </span>
              </Parties>
            </div>
            <CommitteeTables {...picture} committees={inOrder(roster.committees)} chosen={committee.name}
              onChoose={(name, table) => {
                if (name === committee.name) return;
                tapped.current = { table, top: table.getBoundingClientRect().top };
                void choose({ mode: "committee", at: name });
              }}>
              <h3 className="font-display text-lg font-semibold leading-snug text-foreground">{committee.name}</h3>
              <p aria-live="polite" className="mb-1 mt-1 text-sm text-muted-foreground">{committee.sentence}</p>
              {plates}
              <More href={archivHref({ gremium: committee.name })}>Seite des Ausschusses</More>
            </CommitteeTables>
          </div>
        ) : areas.length > 0 ? (
          <div className="@4xl:grid @4xl:grid-cols-[minmax(0,25rem)_minmax(0,1fr)] @4xl:gap-x-8">
            <div className="@4xl:sticky @4xl:top-20 @4xl:self-start">
              <AreaMap {...picture} areas={areas} chosen={order.at} pointed={area?.key ?? null}
                own={new Set(areas.filter((g) => districts.some((d) => g.place_ids.includes(d.id))).map((g) => g.key))}
                onPoint={(key) => setArea(key ? { key, on: "map" } : null)}
                onChoose={(key) => { if (key !== order.at) void choose({ mode: "area", at: key }); }} />
              <Parties parties={parties} lit={party} onLight={setParty} />
            </div>
            <div className="@container mt-3 @4xl:mt-0">{plates}</div>
          </div>
        ) : plates}
        {peek && peeked && <PeekCard key={`${peek.slug}${peek.dot ? "-punkt" : ""}`} root={root} peek={peek} m={peeked} />}
      </div>
      {elections && order.mode !== "committee" && order.mode !== "topic" && <More href={NEUER_RAT_HREF}>Wie sie gewählt wurden</More>}
    </section>
  );
}

function More({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <Link href={href} className="mt-2 inline-flex min-h-6 items-center gap-1 text-sm font-medium text-primary hover:underline">
      {children}<ArrowRight aria-hidden className="h-3.5 w-3.5" />
    </Link>
  );
}

function RowOfPlates({ row, members, chair, peek, onPeek, faded, onPoint }: {
  row: Row;
  members: Map<string, RosterMember>;
  chair: string | null;
  peek: Peek | null;
  onPeek: (p: Peek | null) => void;
  /** Another row is the one in question right now. */
  faded?: boolean;
  onPoint?: (on: boolean) => void;
}) {
  return (
    <div onPointerEnter={(e) => { if (e.pointerType === "mouse") onPoint?.(true); }}
      onPointerLeave={(e) => { if (e.pointerType === "mouse") onPoint?.(false); }}
      className={cn(ROW, "transition-opacity duration-tipp", faded && "opacity-30")}>
      <h3 className={ROW_TITLE}>
        {row.label}{" "}
        <span className={ROW_NOTE}>{row.note}</span>
      </h3>
      <div className={PLATES}>
        {row.slugs.map((slug) => {
          const m = members.get(slug);
          return m && <Plate key={slug} m={m} chair={slug === chair} quiet={row.quiet} peek={peek} onPeek={onPeek} />;
        })}
      </div>
    </div>
  );
}
