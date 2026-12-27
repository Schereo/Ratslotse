"use client";

/**
 * The preparation page (`/werkzeuge/sitzungsvorbereitung`): the coming
 * sessions of the committees one sits in, each with the items there is to
 * prepare. A row leads to the page of the item, where everything about it
 * stands; nothing is told here a second time (Tim, 27.12.2026).
 *
 * The next session is open, the others say how much waits and name the
 * important items. Which sessions, and how much, comes from
 * `app/session_preparation.py`; the rows are those of the agenda list.
 */
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, ChevronDown, Gavel, Star } from "lucide-react";
import { Aufklapp } from "@/components/aufklapp";
import { AgendaItems } from "@/components/session/agenda-list";
import type { SessionWithCourse } from "@/components/session/agenda-context";
import { useAgendaContext } from "@/components/session/use-agenda-context";
import { DateTile } from "@/components/tagesordnung";
import { Card, EmptyState, ErrorState, PageHeader, Skeleton } from "@/components/ui";
import { PersonSelect, PREPARATION_KEY } from "@/components/werkzeuge/own-committees";
import { api } from "@/lib/api";
import { shortCommittee } from "@/lib/committees";
import { sitzungHref } from "@/lib/routes";
import { listTitle, roughlyIn } from "@/lib/session-page";
import { useNow } from "@/lib/use-now";
import { useFetch } from "@/lib/use-fetch";
import type { SessionDetail } from "@/lib/types";
import { cn } from "@/lib/utils";
import type { ApiAntwort } from "@/lib/vertrag";

type Preparation = ApiAntwort<"/tools/preparation">;
type Session = Preparation["sessions"][number];

const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

export function PreparationPage() {
  const linked = Number(useSearchParams().get("ksinr")) || null;
  const { data, isPending, isError, refetch, isFetching } = useQuery({
    queryKey: PREPARATION_KEY,
    queryFn: () => api.get<Preparation>("/tools/preparation"),
    staleTime: 5 * 60 * 1000,
  });
  const sessions = data ? (data.sessions.length ? data.sessions : data.recent) : [];
  const first = sessions.find((s) => s.ksinr === linked)?.ksinr ?? data?.sessions[0]?.ksinr;
  return (
    <div className="mx-auto max-w-[1240px] space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <PageHeader title="Sitzungsvorbereitung" description="Was in den nächsten Sitzungen deiner Gremien ansteht." />
        {data && data.people.length > 0 && <PersonSelect person={data.person} people={data.people} />}
      </div>
      {isPending ? <Loading /> : isError || !data ? <ErrorState onRetry={() => void refetch()} busy={isFetching} /> : !data.person ? (
        <EmptyState mascot="point" title="Für wen bereitest du vor?"
          hint="Wähle oben dich aus oder das Ratsmitglied, für das du arbeitest. Dann stehen hier die Sitzungen der Gremien." />
      ) : (
        <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 breit:grid-cols-[minmax(0,1fr)_300px]">
          <div className="min-w-0 space-y-3">
            {!data.sessions.length && (
              <>
                <p className="text-sm text-foreground">Für deine nächsten Sitzungen gibt es noch keine Tagesordnung.</p>
                {sessions.length > 0 && <h2 className="pt-2 font-display text-lg font-bold text-foreground">Zuletzt</h2>}
              </>
            )}
            {sessions.map((s) => (
              <SessionCard key={s.ksinr} s={s} upcoming={data.sessions.length > 0} openFirst={s.ksinr === first} linked={s.ksinr === linked} />
            ))}
          </div>
          {data.dates.length > 0 && <Dates dates={data.dates} />}
        </div>
      )}
    </div>
  );
}

function SessionCard({ s, upcoming, openFirst, linked }: { s: Session; upcoming: boolean; openFirst: boolean; linked: boolean }) {
  const [open, setOpen] = useState(openFirst);
  const id = useId();
  const card = useRef<HTMLDivElement>(null);
  // From „Vorbereiten“ at a committee: its session, not the top of the list.
  useEffect(() => { if (linked) card.current?.scrollIntoView({ block: "nearest" }); }, [linked]);
  const now = useNow();
  const soon = upcoming ? roughlyIn(s.session_date, now) : null;
  const role = s.office === "chair" ? "Vorsitz" : s.office === "deputy" ? "stellv. Vorsitz" : null;
  const where = [s.session_time && `${s.session_time.slice(0, 5)} Uhr`, s.location].filter(Boolean).join(" · ");
  return (
    <Card ref={card} id={`sitzung-${s.ksinr}`} className="scroll-mb-40 scroll-mt-24 overflow-hidden">
      <div className="relative flex items-start gap-3.5 p-3.5 transition-colors sm:p-4 maus:hover:bg-accent/40">
        <DateTile iso={s.session_date} />
        <div className="min-w-0 flex-1">
          <h2 className="flex flex-wrap items-center gap-x-2.5 font-display text-[17px] font-bold leading-snug text-foreground">
            <button type="button" aria-expanded={open} aria-controls={id} onClick={() => setOpen((o) => !o)} title={s.committee}
              className="text-left after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-ring">
              {shortCommittee(s.committee)}
            </button>
            {role && (
              <span className="inline-flex items-center gap-1 whitespace-nowrap font-sans text-xs font-medium text-signal-ink">
                <Gavel aria-hidden className="h-3 w-3 shrink-0" />{role}
              </span>
            )}
            {!s.voting && <span className="font-sans text-xs font-normal text-muted-foreground">beratend</span>}
          </h2>
          {where && <p className="mt-0.5 text-meta tabular-nums text-muted-foreground [overflow-wrap:anywhere]">{where}</p>}
          <p className="mt-0.5 text-meta text-muted-foreground">
            <span className="font-medium text-foreground">{count(s.items, "Punkt", "Punkte")}</span>
            {soon && <> · {soon}</>}
          </p>
        </div>
        <ChevronDown aria-hidden className={cn("mt-1 h-5 w-5 flex-none text-muted-foreground transition-transform duration-fluss", open && "rotate-180")} />
      </div>
      {!open && s.highlights.length > 0 && (
        <ul className="space-y-1 border-t border-border/60 px-3.5 py-3 sm:px-4">
          {s.highlights.map((title) => (
            <li key={title} className="flex items-start gap-2 text-sm text-foreground">
              <Star aria-hidden className="mt-[3px] h-3.5 w-3.5 flex-none fill-signal text-signal" />
              <span className="line-clamp-2 min-w-0 [overflow-wrap:anywhere] sm:line-clamp-1"><span className="sr-only">Wichtig: </span>{listTitle(title, false)}</span>
            </li>
          ))}
        </ul>
      )}
      <div id={id}>
        <Aufklapp offen={open}>
          <div className="border-t border-border/60">
            <Items ksinr={s.ksinr} />
            <SessionFoot s={s} />
          </div>
        </Aufklapp>
      </div>
    </Card>
  );
}

/** What was left out, and the way to the whole agenda. */
function SessionFoot({ s }: { s: Session }) {
  const rest = [
    s.other_items > 0 && `${count(s.other_items, "Punkt", "Punkte")} mit Formalien, Fragen und Mitteilungen`,
    s.closed_items > 0 && count(s.closed_items, "nichtöffentlicher Punkt", "nichtöffentliche Punkte"),
  ].filter(Boolean).join(", ");
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-6 border-t border-border/60 bg-muted/20 px-3.5 py-1 sm:px-4">
      {rest && <p className="py-1 text-meta text-muted-foreground">Außerdem: {rest}</p>}
      <Link href={sitzungHref(s.ksinr)} prefetch={false}
        className="group ml-auto inline-flex min-h-11 items-center gap-1.5 text-sm font-medium text-primary">
        <span className="group-hover:underline">Ganze Tagesordnung</span>
        <ArrowRight aria-hidden className="h-4 w-4 transition-transform duration-fluss group-hover:translate-x-0.5" />
      </Link>
    </div>
  );
}

/** Mounted with the open card: a session nobody opens is not fetched. */
function Items({ ksinr }: { ksinr: number }) {
  const { data, error, refetch } = useFetch<SessionDetail>(`/council/session/${ksinr}`, { quiet: true, shared: true });
  if (data && (data as Partial<SessionWithCourse>).course) return <ItemRows data={data as SessionWithCourse} ksinr={ksinr} />;
  if (error) return <div className="p-4"><ErrorState onRetry={refetch} /></div>;
  if (data) return null;
  return <div className="space-y-2 p-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-9 rounded-lg" />)}</div>;
}

function ItemRows({ data, ksinr }: { data: SessionWithCourse; ksinr: number }) {
  const ctx = useAgendaContext(data, ksinr);
  const nrs = data.course.stages.flatMap((s) => s.cells.flatMap((c) => c.items)).filter((nr) => data.course.items[nr]?.own_page);
  return <AgendaItems ctx={ctx} nrs={nrs} />;
}

function Dates({ dates }: { dates: Preparation["dates"] }) {
  return (
    <Card className="p-4">
      <h2 className="font-display text-base font-semibold text-foreground">Noch ohne Tagesordnung</h2>
      <ul className="mt-2 divide-y divide-border/60">
        {dates.map((d) => {
          const row = (
            <>
              <span className="min-w-0 text-foreground [hyphens:auto]" lang="de">{shortCommittee(d.committee)}</span>
              <span className="whitespace-nowrap tabular-nums text-muted-foreground">
                {new Date(`${d.session_date}T12:00:00`).toLocaleDateString("de-DE", { weekday: "short", day: "2-digit", month: "2-digit" }).replace(".,", "")}
              </span>
            </>
          );
          return (
            <li key={d.committee} className="text-sm">
              {d.ksinr
                ? <Link href={sitzungHref(d.ksinr)} prefetch={false} className="flex min-h-11 items-center justify-between gap-4 hover:underline">{row}</Link>
                : <span className="flex min-h-11 items-center justify-between gap-4">{row}</span>}
            </li>
          );
        })}
      </ul>
    </Card>
  );
}

function Loading() {
  return (
    <div className="space-y-3">
      <Skeleton className="h-80 rounded-xl" />
      <Skeleton className="h-28 rounded-xl" />
    </div>
  );
}
