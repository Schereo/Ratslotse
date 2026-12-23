"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { AbrufFehler } from "@/components/abruf-fehler";
import { AnalysisSkeleton } from "@/components/analysis-page";
import { EmptyState, Segmented, TableSkeleton } from "@/components/ui";
import { NEUER_RAT_HREF } from "@/components/neuer-rat";
import { api } from "@/lib/api";
import { shortCommittee } from "@/lib/committees";
import { useFeature } from "@/lib/features";
import { useFlip } from "@/lib/flip";
import { arrange, firstCommittee, orderFromAddress, orderToAddress, type District, type Mode, type Order, type Roster, type RosterMember, type RosterSaying, type RosterTopic, type Row } from "@/lib/roster";
import { archivHref, decisionHref, sitzungHref } from "@/lib/routes";
import { fetchShared, preloadShared } from "@/lib/shared-fetch";
import type { Topic } from "@/lib/types";
import { reportUiEvent, type UiEvent } from "@/lib/ui-events";
import { useFetch } from "@/lib/use-fetch";
import { cn, formatDate } from "@/lib/utils";
import { Others } from "./others";
import { PeekCard, Plate, type Peek } from "./plate";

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
  const { data, loading, error, refetch } = useFetch<Roster>("/council/roster", { shared: true });
  // The key of "Meine Themen": the navigation has asked for them already.
  const topics = useQuery({ queryKey: ["topics"], queryFn: () => api.get<Topic[]>("/topics") });
  if (loading || topics.isPending) return <AnalysisSkeleton sub="personen" />;
  if (!data) return <AbrufFehler error={error} onRetry={refetch} was="Diese Übersicht" />;
  if (data.members.length === 0 && data.others.length === 0) {
    return <EmptyState mascot="sleep" title="Noch keine Personen" hint="Es sind noch keine Anwesenheitslisten eingelesen." />;
  }
  const districts = (topics.data ?? []).flatMap((t) => (t.place_id ? [{ id: t.place_id, name: t.name }] : []));
  return (
    <div className="space-y-6">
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
  const [all, setAll] = useState(false);
  const [picked, setPicked] = useState<string[]>([]);
  const [peek, setPeek] = useState<Peek | null>(null);
  const linger = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const wanted = useRef(0);
  const { root, capture } = useFlip<HTMLDivElement>(`${order.mode}|${order.at}|${all}|${picked.length}`, "buehne");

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
    if (p) setPeek((open) => (open?.slug === p.slug ? { ...open, by: p.by } : { ...p, follows: open !== null }));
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
    setAll(false);
    setPicked([]);
    report(next.mode === "topic" ? "roster_topic_chosen" : "roster_regrouped");
    const here = new URL(window.location.href);
    window.history.replaceState(null, "", `${here.pathname}?${orderToAddress(here.searchParams, next)}`);
  };
  const chooseMode = (mode: Mode) => void choose({
    mode, at: mode === "topic" ? roster.topics[0]?.key ?? null : mode === "committee" ? firstCommittee(roster) : null,
  });

  const { sentence, rows } = arrange(roster, order, topic, all, picked, districts);
  const members = new Map(roster.members.map((m) => [m.slug, m]));
  const chair = order.mode === "committee" ? roster.committees.find((c) => c.name === order.at)?.chair : null;
  const chips = order.mode === "topic" ? roster.topics.map((t) => ({ at: t.key, label: t.label }))
    : order.mode === "committee" ? roster.committees.map((c) => ({ at: c.name, label: shortCommittee(c.name) }))
      .sort((a, b) => a.label.localeCompare(b.label, "de")) : [];
  const peeked = peek ? members.get(peek.slug) : undefined;
  const quote = peek && rows.find((r) => r.opens)?.slugs.includes(peek.slug)
    ? topic?.sayings.find((s) => s.slug === peek.slug) : undefined;

  return (
    <section aria-labelledby="der-rat" className="@container">
      <h2 id="der-rat" className="font-display text-xl font-bold tracking-tight text-foreground">
        {roster.members.length} Menschen, ein Rat
      </h2>
      <p aria-live="polite" className="mt-0.5 min-h-5 text-sm text-muted-foreground">{sentence}</p>
      <Segmented className="mt-3 grid w-full grid-cols-3 @2xl:flex @2xl:w-fit" value={order.mode} onChange={chooseMode}
        options={roster.topics.length ? MODES : MODES.filter((m) => m.value !== "topic")} />
      {chips.length > 0 && (
        <div role="group" aria-label={order.mode === "topic" ? "Thema wählen" : "Ausschuss wählen"} className="mt-3 flex flex-wrap gap-1.5">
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
        {missing && !failed ? <TableSkeleton rows={5} cols={3} /> : rows.map((row) => (
          <RowOfPlates key={row.key} row={row} members={members} chair={chair ?? null} peek={peek} onPeek={show}
            onPick={(slug) => { capture(); setPicked((p) => [...p, slug]); }}
            onAll={row.sayings && topic && topic.sayings.length > row.sayings.length
              ? () => { capture(); setAll(true); } : undefined}
            total={topic?.sayings.length ?? 0} />
        ))}
        {peek && peeked && <PeekCard key={peek.slug} root={root} peek={peek} m={peeked} saying={quote} />}
      </div>
      {order.mode === "committee" && order.at && (
        <More href={archivHref({ gremium: order.at })}>Seite des Ausschusses</More>
      )}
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

function RowOfPlates({ row, members, chair, peek, onPeek, onPick, onAll, total }: {
  row: Row;
  members: Map<string, RosterMember>;
  chair: string | null;
  peek: Peek | null;
  onPeek: (p: Peek | null) => void;
  onPick: (slug: string) => void;
  onAll?: () => void;
  total: number;
}) {
  const plate = (slug: string) => {
    const m = members.get(slug);
    return m && <Plate key={slug} m={m} chair={slug === chair} quiet={row.quiet} peek={peek} onPeek={onPeek}
      onPick={row.opens ? () => onPick(slug) : undefined} />;
  };
  return (
    <div className="grid gap-x-5 gap-y-1.5 border-t border-border py-3 first:border-t-0 @2xl:grid-cols-[10rem_minmax(0,1fr)]">
      <h3 className="text-sm font-semibold leading-snug text-foreground @2xl:pt-2">
        {row.label}{" "}
        <span className="font-normal text-muted-foreground @2xl:block @2xl:text-xs">{row.note}</span>
      </h3>
      {row.sayings ? (
        <div>
          <ul className="space-y-4">
            {row.sayings.map((s) => <Saying key={s.slug} s={s} plate={plate(s.slug)} />)}
          </ul>
          {onAll && (
            <button type="button" onClick={onAll} className="mt-3 min-h-6 text-sm font-medium text-primary hover:underline">
              Alle {total} zeigen
            </button>
          )}
        </div>
      ) : (
        <div className="flex flex-wrap gap-x-1.5 gap-y-2">{row.slugs.map(plate)}</div>
      )}
    </div>
  );
}

/** What somebody said, as the minutes paraphrase it — hence italic and without
 *  quotation marks —, with the way to the item it was said about. */
function Saying({ s, plate }: { s: RosterSaying; plate: React.ReactNode }) {
  return (
    <li className="grid items-start gap-x-4 gap-y-1.5 @xl:grid-cols-[9.5rem_minmax(0,1fr)]">
      <div>{plate}</div>
      <div className="max-w-prose @xl:pt-1.5">
        <p className="text-[15px] italic leading-relaxed text-foreground">{s.text}</p>
        <p className="mt-0.5 text-meta text-muted-foreground">
          {shortCommittee(s.committee)}, {formatDate(s.date)}{" · "}
          <Link href={s.decision_id ? decisionHref(s.decision_id) : sitzungHref(s.ksinr)} prefetch={false}
            className="text-primary underline-offset-2 hover:underline [overflow-wrap:anywhere]">{s.title}</Link>
        </p>
      </div>
    </li>
  );
}
