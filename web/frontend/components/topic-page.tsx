"use client";

// The page of a topic without a curated dossier (`/council/thema`): what the
// council decided about one street, organisation or project. Agreed with Tim
// on 21.12.2026 — the decisions first, not the figures about them.
//
// Grouping, titles and the choice of highlights come from the server
// (`council/topic_page.py`); here they are only drawn.

import { useEffect, useMemo, useRef, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Bell, BellRing, ChevronDown } from "lucide-react";
import { ENTITY_KIND } from "@/lib/entity-kind";
import { OutcomeDot, POLICY_FIELD_LABELS, formatEuro } from "@/components/decision-ui";
import { FragDenRatChat } from "@/components/frag-den-rat-chat";
import { FollowByMail } from "@/components/follow-by-mail";
import { KiStern } from "@/components/ki-stern";
import { NotifyButton, NotifyPanel } from "@/components/bescheid";
import { SchulBlock } from "@/components/schul-block";
import { ThemenakteVerweis } from "@/components/themenakte";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { shortCommittee } from "@/lib/committees";
import { usePrefetchRoute } from "@/lib/route-prefetch";
import { useFeature } from "@/lib/features";
import { decisionHref, fragenHref, themaHref } from "@/lib/routes";
import type { CouncilDecision, EntityDetail, RelatedEntity, Topic } from "@/lib/types";
import { useFollow } from "@/lib/use-follow";
import { cn, formatDate } from "@/lib/utils";

// Leaflet needs `window` → load the map client-only.
const EntityMap = dynamic(() => import("@/components/entity-map").then((m) => m.EntityMap), {
  ssr: false,
  loading: () => <div className="h-full w-full animate-pulse rounded-2xl border border-border bg-skeleton/60" />,
});

const H2 = "font-display text-xl font-bold tracking-tight text-foreground @4xl/thema:text-[1.375rem]";
const H2_SIDE = "font-display text-base font-bold tracking-tight text-foreground";

/** Below this a topic is read in one go: no filter, no years to jump to. */
const LONG_LIST = 12;
/** Twenty at a time — until 10/2026 all of them stood there, 40,000 px on a phone. */
const STEP = 20;
/** Stations named in a row; a matter with more shows its first and last ones. */
const STATIONS_MAX = 4;

type Matter = NonNullable<EntityDetail["matters"]>[number];
/** A matter with its rows looked up; `last` is the station it stands for. */
type Row = Matter & { stations: CouncilDecision[]; last: CouncilDecision; year: string };

const dayMonth = (iso?: string | null) => (iso ? `${iso.slice(8, 10)}.${iso.slice(5, 7)}.` : "");
const fullDate = (iso?: string | null) => (iso ? formatDate(iso) : "");
const count = (n: number, one: string, many: string) => `${n.toLocaleString("de-DE")} ${n === 1 ? one : many}`;

export function TopicPage({ data, slug, header }: { data: EntityDetail; slug: string; header: React.ReactNode }) {
  const kind = ENTITY_KIND[data.entity.kind] ?? ENTITY_KIND.project;
  usePrefetchRoute(decisionHref(0));
  const rows = useMemo<Row[]>(() => {
    const byId = new Map(data.decisions.map((d) => [d.id, d]));
    // Right after a release the page can still get an answer from the cache
    // that does not know the matters: then every decision stands for itself.
    const matters: Matter[] = data.matters ?? data.decisions.map((d) => ({
      decision_ids: [d.id], title: d.title ?? "Beschluss", field: d.policy_field ?? null,
      amount_eur: d.amount_eur ?? null, text: null,
    }));
    return matters.flatMap((m) => {
      const stations = m.decision_ids.map((id) => byId.get(id)).filter((d): d is CouncilDecision => !!d);
      const last = stations[stations.length - 1];
      return last ? [{ ...m, stations, last, year: (last.session_date ?? "").slice(0, 4) }] : [];
    });
  }, [data]);

  const [field, setField] = useState<string | null>(null);
  const chips = useMemo(() => fieldChips(rows), [rows]);
  const chosen = chips.find((c) => c.key === field);
  const shown = useMemo(() => (chosen ? rows.filter((r) => chosen.has(r)) : rows), [rows, chosen]);
  const long = rows.length >= LONG_LIST;
  const years = useMemo(() => perYear(shown), [shown]);
  const withYears = long && years.length >= 3;

  const [amount, setAmount] = useState(STEP);
  const [goTo, setGoTo] = useState<string | null>(null);
  const jump = (year: string) => {
    const lastOfYear = shown.map((r) => r.year).lastIndexOf(year);
    setAmount((n) => Math.max(n, lastOfYear + 1));
    setGoTo(year);
  };
  useEffect(() => {
    if (!goTo) return;
    const heading = document.getElementById(`jahr-${goTo}`);
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    heading?.scrollIntoView({ behavior: still ? "auto" : "smooth", block: "start" });
    heading?.focus({ preventScroll: true });
    setGoTo(null);
  }, [goTo]);

  const highlights = data.highlights;
  const byId = useMemo(() => new Map(data.decisions.map((d) => [d.id, d])), [data]);
  const related = data.related ?? [];
  const aside = !!data.geo || related.length > 0 || withYears;
  const asideRef = useStickyAside();

  return (
    <div className={cn("@container/thema mx-auto", aside ? "max-w-[1180px]" : "max-w-3xl")}>
      {header}
      <div className={cn("mt-3", aside
        && "@4xl/thema:grid @4xl/thema:grid-cols-[minmax(0,1fr)_320px] @4xl/thema:grid-rows-[auto_1fr] @4xl/thema:gap-x-12 @5xl/thema:grid-cols-[minmax(0,1fr)_380px] @5xl/thema:gap-x-[72px]")}>
        <div className="min-w-0">
          <p className="flex items-center gap-1.5 text-meta text-muted-foreground">
            <kind.Icon className="h-3.5 w-3.5" aria-hidden /> {kind.label}
          </p>
          <h1 className="mt-1 text-balance break-words font-display text-[2rem] font-bold leading-[1.1] tracking-tight text-foreground @4xl/thema:text-[2.5rem]">
            {data.entity.name}
          </h1>
          <Intro intro={data.intro ?? (data.description ? { lead: data.description, rest: "" } : null)} />
          <Actions name={data.entity.name} kindLabel={kind.label} slug={slug} />
          {data.themenakte && data.themenakte.page_slug !== slug
            && <ThemenakteVerweis akte={data.themenakte} className="mt-4" />}
          {data.school && <SchulBlock profil={data.school} />}

          {highlights && (
            <section aria-labelledby="wichtig" className="mt-7 @4xl/thema:mt-11">
              <h2 id="wichtig" className={H2}>
                Wichtige Beschlüsse{highlights.since ? ` seit ${highlights.since}` : ""}
                <KiStern className="ml-1.5" text="Auswahl und Kurzfassungen sind automatisch erstellt. Verbindlich ist der Beschluss." />
              </h2>
              <div className="mt-2.5 divide-y divide-border border-y border-border @4xl/thema:mt-3">
                {highlights.items.map((h, i) => {
                  const d = byId.get(h.decision_id);
                  return (
                    <article key={h.decision_id} className="group/wichtig relative py-4 @4xl/thema:py-[18px]">
                      <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-meta text-muted-foreground">
                        <OutcomeDot outcome={d?.outcome ?? null} />
                        <span title={d?.committee ?? undefined}>
                          {[shortCommittee(d?.committee), fullDate(d?.session_date)].filter(Boolean).join(" · ")}
                        </span>
                      </p>
                      <p className={cn("mt-2 text-pretty text-foreground", i === 0
                        ? "font-display text-xl font-semibold leading-[1.3] tracking-tight @4xl/thema:text-[1.625rem]"
                        : "text-quelle @4xl/thema:text-lese")}>
                        {h.text}
                      </p>
                      <Link href={decisionHref(h.decision_id)} prefetch={false}
                        className="mt-2 inline-block break-words text-hinweis text-primary after:absolute after:inset-0 after:content-[''] group-hover/wichtig:underline">
                        {h.title}
                      </Link>
                    </article>
                  );
                })}
              </div>
            </section>
          )}
        </div>

        {aside && (
          <aside ref={asideRef} aria-label="Lage, Jahre und Nachbarn"
            className="min-w-0 @4xl/thema:sticky @4xl/thema:col-start-2 @4xl/thema:row-span-2 @4xl/thema:row-start-1 @4xl/thema:self-start">
            {data.geo && (
              <EntityMap geo={data.geo} name={data.entity.name}
                className="mt-7 h-[170px] w-full overflow-hidden rounded-2xl border border-border @4xl/thema:mt-0 @4xl/thema:h-[290px]" />
            )}
            <div className={cn("hidden @4xl/thema:block", data.geo && "mt-8")}>
              {withYears && <YearBars years={years} onJump={jump} />}
              <Related related={related} />
            </div>
          </aside>
        )}

        <section aria-labelledby="vorgaenge" className="mt-8 min-w-0 @4xl/thema:col-start-1 @4xl/thema:mt-11">
          <h2 id="vorgaenge" className={H2}>
            {long ? `Alle ${count(rows.length, "Vorgang", "Vorgänge")}` : count(rows.length, "Vorgang", "Vorgänge")}
            {rows.some((r) => r.text) && (
              <KiStern className="ml-1.5" text="Die Kurzfassungen sind automatisch erstellt. Verbindlich ist der Beschluss." />
            )}
          </h2>
          {data.decisions.length > rows.length && (
            <p className="mt-1 text-hinweis text-muted-foreground">
              Zusammen {data.decisions.length.toLocaleString("de-DE")}-mal beraten. Mehrere Beratungen derselben Sache stehen in einer Zeile.
            </p>
          )}
          {withYears && <YearColumns years={years} />}
          {chips.length > 0 && (
            <div role="group" aria-label="Nach Themenfeld filtern" className="mt-3.5 flex flex-wrap gap-1.5">
              <Chip on={!chosen} onClick={() => { setField(null); setAmount(STEP); }}>Alle</Chip>
              {chips.map((c) => (
                <Chip key={c.key} on={c.key === field} n={c.n} onClick={() => { setField(c.key); setAmount(STEP); }}>
                  {c.label}
                </Chip>
              ))}
            </div>
          )}
          <MatterList rows={shown.slice(0, amount)} />
          {shown.length > amount && (
            <button type="button" onClick={() => setAmount((n) => n + STEP)}
              className="mt-4 flex min-h-11 w-full items-center justify-center gap-1.5 rounded-xl border border-border bg-card px-3 text-sm font-medium text-primary transition-colors hover:bg-muted">
              <ChevronDown className="h-4 w-4" aria-hidden />
              {Math.min(shown.length - amount, STEP)} weitere anzeigen
              <span className="font-normal text-muted-foreground">· noch {shown.length - amount}</span>
            </button>
          )}
          {related.length > 0 && (
            <div className={cn("mt-8", aside && "@4xl/thema:hidden")}><Related related={related} /></div>
          )}
        </section>
      </div>
    </div>
  );
}

/** The first sentence, the rest on request — but in the document from the start. */
function Intro({ intro }: { intro: EntityDetail["intro"] }) {
  const [open, setOpen] = useState(false);
  if (!intro) return null;
  return (
    <p className="mt-2.5 max-w-[62ch] text-pretty text-quelle leading-relaxed text-foreground @4xl/thema:mt-3.5 @4xl/thema:text-lese">
      {intro.lead}
      {intro.rest && <span hidden={!open}> {intro.rest}</span>}
      <KiStern className="ml-1" />
      {intro.rest && !open && (
        <button type="button" onClick={() => setOpen(true)} aria-expanded={false}
          className="ml-1 inline-flex min-h-6 items-center font-medium text-primary hover:underline">
          Mehr
        </button>
      )}
    </p>
  );
}

const ACTION = "inline-flex h-11 flex-none items-center justify-center gap-2 rounded-xl px-4 text-[0.9375rem] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2";

/** What one can do here. A guest cannot ask (the question field needs an
 *  account), so there is one button that keeps its promise after signing up;
 *  with an account the question field stands next to it (Tim, 21.12.2026). */
function Actions({ name, kindLabel, slug }: { name: string; kindLabel: string; slug: string }) {
  const { signedIn, byMail, followed, href } = useFollow(name);
  const [open, setOpen] = useState(false);
  const bell = useFeature("bescheid");
  if (bell && !signedIn) {
    // With an account the bell stands in the head row, next to the question field below.
    return (
      <div className="mt-4 @4xl/thema:mt-[22px] print:hidden">
        <NotifyButton look="action" align="start" label="Kostenlos Bescheid bekommen"
          className={cn(ACTION, "bg-primary text-primary-foreground hover:bg-primary/90")} />
        <NotifyPanel className="mt-3" />
      </div>
    );
  }
  if (byMail) {
    return (
      <div className="mt-4 max-w-[480px] @4xl/thema:mt-[22px] print:hidden">
        {open ? <FollowByMail name={name} target={{ topic_slug: slug }} /> : (
          <button type="button" onClick={() => setOpen(true)}
            aria-label={`Neuigkeiten zu „${name}“ kostenlos verfolgen`}
            className={cn(ACTION, "bg-primary text-primary-foreground hover:bg-primary/90")}>
            <Bell className="h-[18px] w-[18px]" aria-hidden /> Kostenlos verfolgen
          </button>
        )}
      </div>
    );
  }
  if (!signedIn) {
    return (
      <div className="mt-4 @4xl/thema:mt-[22px] print:hidden">
        <Link href={href} prefetch={false}
          aria-label={`Neuigkeiten zu „${name}“ kostenlos verfolgen`}
          className={cn(ACTION, "bg-primary text-primary-foreground hover:bg-primary/90")}>
          <Bell className="h-[18px] w-[18px]" aria-hidden /> Kostenlos verfolgen
        </Link>
      </div>
    );
  }
  const Icon = followed ? BellRing : Bell;
  const label = followed ? "Wird verfolgt" : "Verfolgen";
  return (
    <div className="mt-4 max-w-[640px] @4xl/thema:mt-[22px] print:hidden">
      <FragDenRatChat seite={{ route: "/council/thema", refs: { slug } }} vorschlaege={[]} rollen kompakt
        platzhalter={`Frag den Rat zu ${kindLabel === "Ort" ? "diesem Ort" : kindLabel === "Organisation" ? "dieser Organisation" : "diesem Projekt"}`}
        fallbackHref={(q) => fragenHref({ q })}
        neben={!bell && (
          <Link href={href} prefetch={false} aria-label={label}
            className={cn(ACTION, "w-11 border border-border bg-card px-0 text-foreground hover:bg-muted @lg/thema:w-auto @lg/thema:px-4")}>
            <Icon className={cn("h-[18px] w-[18px]", followed && "text-primary")} aria-hidden />
            <span className="hidden @lg/thema:inline">{label}</span>
          </Link>
        )} />
    </div>
  );
}

function MatterList({ rows }: { rows: Row[] }) {
  const groups: { year: string; rows: Row[] }[] = [];
  for (const r of rows) {
    const open = groups[groups.length - 1];
    if (open?.year === r.year) open.rows.push(r);
    else groups.push({ year: r.year, rows: [r] });
  }
  return (
    <>
      {groups.map((g) => (
        <div key={g.year}>
          <h3 id={`jahr-${g.year}`} tabIndex={-1}
            className="scroll-mt-20 border-b border-border pb-2 pt-[22px] font-display text-[1.0625rem] font-bold tabular-nums text-foreground outline-none">
            {g.year || "Ohne Datum"}
          </h3>
          <ol className="divide-y divide-border/60">
            {g.rows.map((r) => <MatterRow key={r.last.id} row={r} />)}
          </ol>
        </div>
      ))}
    </>
  );
}

/** The whole row opens the last station; the earlier ones have links of
 *  their own above that surface. */
function MatterRow({ row }: { row: Row }) {
  const { last, stations } = row;
  const voted = last.outcome === "accepted" || last.outcome === "rejected";
  return (
    <li className="group/zeile relative grid grid-cols-[50px_minmax(0,1fr)] py-[13px] @4xl/thema:grid-cols-[58px_minmax(0,1fr)]">
      <time dateTime={last.session_date ?? undefined} className="pt-0.5 text-hinweis tabular-nums text-muted-foreground">
        {dayMonth(last.session_date)}
      </time>
      <div className="min-w-0">
        <Link href={decisionHref(last.id)} prefetch={false}
          className={cn("block text-pretty break-words text-quelle leading-snug text-foreground after:absolute after:inset-0 after:content-[''] group-hover/zeile:text-primary",
            voted ? "font-semibold" : "font-normal")}>
          {row.title}
        </Link>
        <div className="mt-1 flex flex-wrap items-center gap-x-3.5 gap-y-0.5 text-meta text-muted-foreground">
          <OutcomeDot outcome={last.outcome ?? null} />
          <Stations stations={stations} year={row.year} />
          {row.amount_eur && <span className="font-medium text-foreground" title="Im Beschlusstext genannter Betrag">{formatEuro(row.amount_eur)}</span>}
        </div>
        {row.text && <p className="mt-1.5 text-pretty text-[0.9375rem] leading-relaxed text-foreground">{row.text}</p>}
      </div>
    </li>
  );
}

function Stations({ stations, year }: { stations: CouncilDecision[]; year: string }) {
  if (stations.length === 1) {
    return <span title={stations[0].committee ?? undefined}>{shortCommittee(stations[0].committee)}</span>;
  }
  const cut = stations.length > STATIONS_MAX;
  const items: (CouncilDecision | null)[] = cut
    ? [stations[0], null, ...stations.slice(-2)] : stations;
  return (
    <span className="flex flex-wrap items-center gap-x-1.5">
      {items.map((d, i) => (
        <span key={d?.id ?? "mitte"} className="inline-flex items-center gap-1.5">
          {i > 0 && <span aria-hidden>→</span>}
          {d ? (
            <Link href={decisionHref(d.id)} prefetch={false} title={d.committee ?? undefined}
              className="relative z-[1] inline-flex min-h-6 items-center gap-1 hover:text-primary hover:underline">
              {shortCommittee(d.committee)}
              <span className="tabular-nums">{d.session_date?.startsWith(year) ? dayMonth(d.session_date) : fullDate(d.session_date)}</span>
            </Link>
          ) : <span>{stations.length - 3} weitere</span>}
        </span>
      ))}
    </span>
  );
}

type FieldChip = { key: string; label: string; n: number; has: (r: Row) => boolean };

/** The three fields most matters belong to, everything else under "Weitere".
 *  No chips where they would not divide anything. */
function fieldChips(rows: Row[]): FieldChip[] {
  if (rows.length < LONG_LIST) return [];
  const counts = new Map<string, number>();
  for (const r of rows) if (r.field && r.field !== "sonstiges") counts.set(r.field, (counts.get(r.field) ?? 0) + 1);
  const top = [...counts].filter(([, n]) => n >= 3).sort((a, b) => b[1] - a[1]).slice(0, 3);
  if (top.length === 0) return [];
  const names = new Set(top.map(([key]) => key));
  const rest = rows.length - top.reduce((sum, [, n]) => sum + n, 0);
  if (top[0][1] > rows.length * 0.85) return [];
  return [
    ...top.map(([key, n]) => ({ key, n, label: POLICY_FIELD_LABELS[key] ?? key, has: (r: Row) => r.field === key })),
    ...(rest > 0 ? [{ key: "weitere", n: rest, label: "Weitere", has: (r: Row) => !r.field || !names.has(r.field) }] : []),
  ];
}

function Chip({ on, n, onClick, children }: { on: boolean; n?: number; onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" aria-pressed={on} onClick={onClick}
      className={cn("inline-flex min-h-9 items-center gap-1.5 rounded-full border px-3 text-sm transition-colors",
        on ? "border-primary bg-primary text-primary-foreground" : "border-border bg-card text-foreground hover:bg-muted")}>
      {children}
      {n != null && <span className={cn("text-meta tabular-nums", on ? "text-primary-foreground" : "text-muted-foreground")}>{n}</span>}
    </button>
  );
}

type YearCount = { year: string; n: number };

/** Every year from the first to the last, also the empty ones. */
function perYear(rows: Row[]): YearCount[] {
  const counts = new Map<number, number>();
  for (const r of rows) if (r.year) counts.set(Number(r.year), (counts.get(Number(r.year)) ?? 0) + 1);
  if (counts.size === 0) return [];
  const first = Math.min(...counts.keys());
  const latest = Math.max(...counts.keys());
  return Array.from({ length: latest - first + 1 }, (_, i) => ({ year: String(latest - i), n: counts.get(latest - i) ?? 0 }));
}

/** Next to the list: a year is a way into it. */
function YearBars({ years, onJump }: { years: YearCount[]; onJump: (year: string) => void }) {
  const max = Math.max(...years.map((y) => y.n));
  return (
    <section aria-labelledby="je-jahr" className="mt-8 first:mt-0">
      <h2 id="je-jahr" className={H2_SIDE}>Vorgänge je Jahr</h2>
      <ul className="mt-2">
        {years.map((y) => (
          <li key={y.year}>
            <button type="button" disabled={y.n === 0} onClick={() => onJump(y.year)}
              aria-label={`${y.year}: ${count(y.n, "Vorgang", "Vorgänge")}`}
              className="group/jahr grid h-6 w-full grid-cols-[40px_minmax(0,1fr)_24px] items-center gap-2 rounded text-left text-meta tabular-nums text-muted-foreground enabled:hover:text-foreground disabled:cursor-default">
              <span>{y.year}</span>
              <span className="h-2.5 rounded-[3px] bg-primary/60 transition-colors group-enabled/jahr:group-hover/jahr:bg-primary"
                style={{ width: `${(y.n / max) * 100}%` }} aria-hidden />
              <span className="text-right">{y.n}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** The same counts on a phone, as a picture above the list: 21 years do not
 *  fit as targets next to each other. */
function YearColumns({ years }: { years: YearCount[] }) {
  const inOrder = [...years].reverse();
  const max = Math.max(...years.map((y) => y.n));
  const peak = inOrder.findIndex((y) => y.n === max);
  const last = inOrder.length - 1;
  // The first, the last and what fits in between.
  const every = last <= 6 ? 1 : last <= 12 ? 3 : 5;
  const labelled = (i: number) => i === last || (i % every === 0 && last - i >= Math.min(every, 3));
  const columns = { gridTemplateColumns: `repeat(${inOrder.length}, minmax(0, 1fr))` };
  return (
    <div className="mt-3 @4xl/thema:hidden" role="img"
      aria-label={`Vorgänge je Jahr: ${inOrder.map((y) => `${y.year}: ${y.n}`).join(", ")}`}>
      <p className="text-meta text-muted-foreground" aria-hidden>Vorgänge je Jahr</p>
      <div className="mt-6 grid h-16 items-end gap-[3px] border-b border-border" style={columns} aria-hidden>
        {inOrder.map((y, i) => (
          <span key={y.year} className="relative block rounded-t-[2px] bg-primary/60" style={{ height: `${(y.n / max) * 100}%` }}>
            {i === peak && <span className="absolute -top-5 left-1/2 -translate-x-1/2 text-xs font-medium tabular-nums text-muted-foreground">{y.n}</span>}
          </span>
        ))}
      </div>
      <div className="mt-1 grid gap-[3px] text-xs tabular-nums text-muted-foreground" style={columns} aria-hidden>
        {inOrder.map((y, i) => (
          <span key={y.year} className={cn("whitespace-nowrap", i === 0 ? "justify-self-start" : i === last ? "justify-self-end" : "justify-self-center")}>
            {labelled(i) ? y.year : ""}
          </span>
        ))}
      </div>
    </div>
  );
}

/** Two lists, because they say different things: shared decisions are
 *  evidence, a similar text is not. */
function Related({ related }: { related: RelatedEntity[] }) {
  const proven = related.filter((r) => r.rel_type === "documented").sort((a, b) => b.evidence - a.evidence);
  const similar = related.filter((r) => r.rel_type !== "documented");
  const often = proven.some((r) => r.evidence >= 3);
  return (
    <>
      <RelatedList title={often ? "Oft zusammen beraten" : "Zusammen beraten"} items={proven} evidence />
      <RelatedList title="Thematisch ähnlich" items={similar} />
    </>
  );
}

function RelatedList({ title, items, evidence = false }: { title: string; items: RelatedEntity[]; evidence?: boolean }) {
  if (items.length === 0) return null;
  return (
    <section className="mt-8 first:mt-0">
      <h2 className={H2_SIDE}>{title}</h2>
      <ul className="mt-1.5 divide-y divide-border/60">
        {items.map((r) => (
          <li key={r.slug}>
            <Link href={themaHref(r.slug)} prefetch={false}
              className="flex min-h-10 items-center justify-between gap-3 py-1.5 text-[0.9375rem] text-primary hover:underline">
              <span className="min-w-0 break-words">{r.name}</span>
              {evidence && <span className="flex-none text-meta tabular-nums text-muted-foreground">{r.evidence}-mal</span>}
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Keeps the side column in view next to a long list. Where it is taller than
 *  the window, it scrolls along until its end is reached and stays there —
 *  a fixed `top` would hide its lower half for good. */
function useStickyAside() {
  const ref = useRef<HTMLElement | null>(null);
  // Guests have a bar across the top, the app shell has none there.
  const { user } = useAuth();
  const top = user ? 24 : 80;
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const place = () => { el.style.top = `${Math.min(top, window.innerHeight - el.offsetHeight - 24)}px`; };
    const observer = new ResizeObserver(place);
    observer.observe(el);
    window.addEventListener("resize", place);
    return () => { observer.disconnect(); window.removeEventListener("resize", place); };
  }, [top]);
  return ref;
}
