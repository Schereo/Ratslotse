"use client";

/* The live fact check of a council session (flag `live-faktencheck`, admins
   only). During the session this page lies open next to the broadcast: what
   contradicts the documents stands large and on top until somebody has judged
   it, everything else is one line. Before the session it shows what lies ready. */

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { notFound, useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowUp, ChevronDown } from "lucide-react";
import { Aufklapp } from "@/components/aufklapp";
import { Correction, Line, Speaker, type Review } from "@/components/fact-check/claim";
import { Documents } from "@/components/fact-check/documents";
import { Floor } from "@/components/fact-check/floor";
import { KiStern } from "@/components/ki-stern";
import { ErrorState, Select, Spinner, toast } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  RUNNING_REFRESH_MS, VERDICTS, WAITING_REFRESH_MS, byItem, clock, dayText, isOpen, visibleClaims,
  type FactCheckClaim, type FactCheckSessionRow, type FactCheckSessions, type FactCheckView, type Verdict,
} from "@/lib/fact-check";
import { useConfigPending, useFeature } from "@/lib/features";
import { darfAdmin } from "@/lib/rechte";
import { cn } from "@/lib/utils";

const KICKER = "font-mono text-meta uppercase tracking-[0.06em] text-muted-foreground";
const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

export function FactCheckPage() {
  const { user, loading } = useAuth();
  const router = useRouter();
  const configPending = useConfigPending();
  const on = useFeature("live-faktencheck");
  const allowed = !!user && darfAdmin(user);
  useEffect(() => { if (!loading && !allowed) router.replace("/dashboard"); }, [loading, allowed, router]);
  if (loading || !allowed || configPending) return <Spinner />;
  if (!on) notFound();
  return <FactCheck />;
}

const urlSession = () => {
  const n = Number(new URLSearchParams(window.location.search).get("ksinr"));
  return Number.isInteger(n) && n > 0 ? n : null;
};

function FactCheck() {
  const [picked, setPicked] = useState<number | null>(urlSession);
  const sessions = useQuery({
    queryKey: ["fact-check", "sessions"],
    queryFn: () => api.get<FactCheckSessions>("/admin/fact-check/sessions"),
    refetchInterval: WAITING_REFRESH_MS,
  });
  const ksinr = picked ?? sessions.data?.default_ksinr ?? null;
  const pick = (n: number) => {
    setPicked(n);
    window.history.replaceState(null, "", `?ksinr=${n}`);
  };

  return (
    <div className="@container">
      <Link href="/admin#inhalte" className="inline-flex min-h-9 items-center gap-1.5 text-sm font-medium text-muted-foreground hover:text-foreground">
        <ArrowLeft className="h-4 w-4" aria-hidden />Admin
      </Link>
      <div className="mt-1 flex flex-wrap items-center justify-between gap-3">
        <h1 className="font-display text-2xl font-bold tracking-tight text-foreground sm:text-[30px] sm:leading-9">Faktencheck</h1>
        {!!sessions.data?.sessions.length && ksinr && (
          <Select aria-label="Sitzung wählen" className="w-full sm:w-auto" value={ksinr} onChange={(e) => pick(Number(e.target.value))}>
            {!sessions.data.sessions.some((s) => s.ksinr === ksinr) && <option value={ksinr}>Sitzung {ksinr}</option>}
            {sessions.data.sessions.map((s) => <option key={s.ksinr} value={s.ksinr}>{sessionLabel(s)}</option>)}
          </Select>
        )}
      </div>
      <div className="mt-4">
        {sessions.isPending ? <Spinner />
          : sessions.isError ? <ErrorState title="Der Faktencheck konnte nicht geladen werden" onRetry={() => void sessions.refetch()} busy={sessions.isFetching} />
            : ksinr ? <Session key={ksinr} ksinr={ksinr} />
              : <NextSession date={sessions.data.next_date} time={sessions.data.next_time} />}
      </div>
    </div>
  );
}

function sessionLabel(s: FactCheckSessionRow) {
  const state = s.state === "running" || s.state === "silent" ? "läuft"
    : s.state === "upcoming" ? "steht an"
      : plural(s.corrections, "Widerspruch", "Widersprüche");
  return `${dayText(s.session_date)} · ${state}`;
}

function NextSession({ date, time }: { date: string | null; time: string | null }) {
  return (
    <section className="hh-tafel rounded-2xl p-5">
      <p className={KICKER}>Nächste Ratssitzung</p>
      <p className="mt-1 font-display text-xl font-bold text-foreground">
        {date ? `${dayText(date)}${time ? `, ${time} Uhr` : ""}` : "Noch kein Termin im Ratsinfo"}
      </p>
      <p className="mt-1 text-sm text-muted-foreground">Der Faktencheck beginnt mit der Übertragung.</p>
    </section>
  );
}

function Session({ ksinr }: { ksinr: number }) {
  const qc = useQueryClient();
  const key = ["fact-check", "session", ksinr];
  const [filter, setFilter] = useState<Verdict | null>(null);
  const { data, isPending, isError, refetch, isFetching } = useQuery({
    queryKey: key,
    queryFn: () => api.get<FactCheckView>(`/admin/fact-check/${ksinr}`),
    refetchInterval: (q) => {
      const state = q.state.data?.run.state;
      return state === "running" ? RUNNING_REFRESH_MS : state === "finished" ? false : WAITING_REFRESH_MS;
    },
    // The page lies open for hours next to the broadcast, often in the background.
    refetchIntervalInBackground: true,
  });
  const review = useMutation({
    mutationFn: ({ id, value }: { id: number; value: Review }) => api.post(`/admin/fact-check/claims/${id}/review`, { review: value }),
    onMutate: ({ id, value }) => qc.setQueryData<FactCheckView>(key, (old) => old && {
      ...old, claims: old.claims.map((c) => (c.id === id ? { ...c, review: value } : c)),
    }),
    onError: () => toast.error("Die Bewertung wurde nicht gespeichert."),
    onSettled: () => void qc.invalidateQueries({ queryKey: ["fact-check"], refetchType: "active" }),
  });
  const { fresh, unseen, seen } = useNewClaims(data?.claims);

  if (isPending) return <Spinner />;
  if (isError && !data) return <ErrorState title="Diese Sitzung konnte nicht geladen werden" onRetry={() => void refetch()} busy={isFetching} />;

  const shown = visibleClaims(data.claims, filter);
  const open = shown.filter(isOpen);
  const waiting = data.run.state === "upcoming";
  const onReview = (id: number, value: Review) => review.mutate({ id, value });
  return (
    <>
      <Board data={data} filter={filter} onFilter={setFilter} />
      {unseen > 0 && (
        <button type="button" onClick={() => { setFilter(null); seen(); window.scrollTo({ top: 0, behavior: "smooth" }); }}
          className="staffel-auf fixed inset-x-0 bottom-24 z-40 mx-auto flex min-h-11 w-max items-center gap-2 rounded-full bg-red-700 px-4 text-sm font-semibold text-white shadow-lg lg:bottom-8">
          <ArrowUp className="h-4 w-4" aria-hidden />{plural(unseen, "neuer Widerspruch", "neue Widersprüche")}
        </button>
      )}
      <div className="mt-6 grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_21rem]">
        {!waiting && (
          <section aria-label="Geprüfte Aussagen" className="min-w-0" aria-live="polite">
            {shown.length === 0
              ? <Empty data={data} filter={filter} />
              : (
                <>
                  {open.length > 0 && (
                    <>
                    <h2 className="font-display text-base font-semibold leading-snug text-foreground">
                      {plural(open.length, "offener Widerspruch", "offene Widersprüche")}
                    </h2>
                    <ul className="mt-2.5 space-y-3">
                      {open.map((c) => <Correction key={c.id} claim={c} item={itemLabel(data, c.item_number)} fresh={fresh.has(c.id)} onReview={onReview} />)}
                    </ul>
                    </>
                  )}
                  {byItem(shown.filter((c) => !isOpen(c))).map((block, i) => (
                    <div key={`${block.item}-${block.claims.at(-1)!.id}`} className={cn((i > 0 || open.length > 0) && "mt-7")}>
                      <h2 className="font-display text-base font-semibold leading-snug text-foreground">{itemLabel(data, block.item)}</h2>
                      <ul className="mt-2.5 rounded-2xl border border-border bg-card px-3 shadow-sm">
                        {block.claims.map((c) => <Line key={c.id} claim={c} fresh={fresh.has(c.id)} onReview={onReview} />)}
                      </ul>
                    </div>
                  ))}
                </>
              )}
          </section>
        )}
        <DocumentsPanel ksinr={ksinr} current={data.live?.item_number ?? null} open={data.run.state !== "finished"} wide={waiting} />
      </div>
    </>
  );
}

const itemLabel = (data: FactCheckView, item: string | null) =>
  item ? `TOP ${item}${data.titles[item] ? ` · ${data.titles[item]}` : ""}` : "Ohne Punkt";

function Empty({ data, filter }: { data: FactCheckView; filter: Verdict | null }) {
  const text = filter ? "Keine Aussage in dieser Gruppe."
    : data.claims.length ? "Bisher keine Aussage, zu der etwas in den Unterlagen steht."
      : data.run.state === "running" ? "Noch keine prüfbare Aussage." : "In dieser Sitzung wurde nichts geprüft.";
  return <p className="rounded-2xl border border-dashed border-border px-4 py-10 text-center text-sm text-muted-foreground">{text}</p>;
}

function Board({ data, filter, onFilter }: { data: FactCheckView; filter: Verdict | null; onFilter: (v: Verdict | null) => void }) {
  const { run, live } = data;
  const running = run.state === "running";
  const item = live?.item_number;
  return (
    <section aria-label="Stand" className="hh-tafel rounded-2xl p-4 sm:p-5">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        {running && (
          <span className="inline-flex items-center gap-2 font-mono text-meta font-medium uppercase tracking-[0.06em] text-red-700 dark:text-red-400">
            <span aria-hidden className="live-punkt h-2 w-2 rounded-full bg-red-600" />Live
          </span>
        )}
        {!running && <span className={KICKER}>{data.committee} · {dayText(data.session_date)}</span>}
        {running && run.heard_at && <span className="ml-auto text-meta text-muted-foreground">gehört bis {clock(run.heard_at)} Uhr</span>}
      </div>
      <p className="mt-2 line-clamp-2 font-display text-xl font-bold leading-snug text-foreground sm:text-2xl">
        {item ? <><span className="text-muted-foreground">TOP {item}</span> {data.titles[item] ?? live?.item_title}</>
          : run.state === "upcoming" ? `Beginnt mit der Übertragung${data.session_time ? ` um ${data.session_time} Uhr` : ""}`
            : <>{plural(data.claims.length, "Aussage", "Aussagen")} geprüft</>}
        <KiStern className="ml-1" text="Aussagen werden automatisch erkannt und mit den Unterlagen verglichen. Vor dem Weitersagen selbst nachlesen." />
      </p>
      {data.floor ? <Floor ksinr={data.ksinr} floor={data.floor} />
        : live?.speaker && <Speaker name={live.speaker} party={live.party} className="mt-1.5 text-sm" />}
      {run.capped && <Notice>Die Kostengrenze ist erreicht. Es wird nichts mehr geprüft.</Notice>}
      {run.state === "silent" && run.heard_at && <Notice>Seit {clock(run.heard_at)} Uhr kommt nichts mehr an.</Notice>}
      {run.state !== "upcoming" && (
        <div role="group" aria-label="Nach Ergebnis filtern" className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4 sm:gap-2.5">
          {VERDICTS.map(({ key, one, many }) => {
            const n = data.counts[key] ?? 0;
            const active = filter === key;
            return (
              <button key={key} type="button" aria-pressed={active} disabled={!n} onClick={() => onFilter(active ? null : key)}
                className={cn("flex min-h-11 min-w-0 items-baseline gap-2 rounded-xl border px-3 py-2 text-left transition-colors duration-tipp focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:block",
                  active ? "border-primary bg-card" : "border-transparent bg-card/60 enabled:hover:bg-card")}>
                <span className={cn("font-display text-2xl font-bold leading-none tabular-nums sm:block sm:text-[28px]",
                  key === "differs" && n > 0 ? "text-red-700 dark:text-red-400" : "text-foreground")}>{n}</span>
                <span className="text-meta leading-tight text-muted-foreground sm:mt-1 sm:block">{n === 1 ? one : many}</span>
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
}

function Notice({ children }: { children: React.ReactNode }) {
  return <p className="mt-3 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-sm font-medium text-amber-900 dark:text-amber-200">{children}</p>;
}

function DocumentsPanel({ ksinr, current, open: initially, wide }: { ksinr: number; current: string | null; open: boolean; wide: boolean }) {
  const [open, setOpen] = useState(initially);
  return (
    <section aria-label="Unterlagen" className={cn("min-w-0 rounded-2xl border border-border bg-card p-4 shadow-sm",
      wide ? "lg:col-span-2" : "lg:sticky lg:top-6 lg:max-h-[calc(100dvh-3rem)] lg:overflow-y-auto")}>
      <h2>
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
          className="flex min-h-9 w-full items-center justify-between gap-3 rounded-lg text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
          <span className="font-display text-base font-semibold text-foreground">Unterlagen je Punkt</span>
          <ChevronDown className={cn("h-4 w-4 text-muted-foreground transition-transform duration-fluss", open && "rotate-180")} aria-hidden />
        </button>
      </h2>
      <Aufklapp offen={open}><div className="pt-2"><Documents ksinr={ksinr} current={current} /></div></Aufklapp>
    </section>
  );
}

/** Which claims arrived while the page was open, and how many corrections among
 *  them came in above the part one is reading. */
function useNewClaims(claims: FactCheckClaim[] | undefined) {
  const known = useRef<Set<number> | null>(null);
  const [fresh, setFresh] = useState<Set<number>>(() => new Set());
  const [unseen, setUnseen] = useState(0);
  useEffect(() => {
    if (!claims) return;
    const added = known.current ? claims.filter((c) => !known.current!.has(c.id)) : [];
    known.current = new Set(claims.map((c) => c.id));
    if (!added.length) return;
    setFresh(new Set(added.map((c) => c.id)));
    const corrections = added.filter(isOpen).length;
    if (corrections && window.scrollY > 300) setUnseen((n) => n + corrections);
  }, [claims]);
  useEffect(() => {
    if (!unseen) return;
    const onScroll = () => { if (window.scrollY < 200) setUnseen(0); };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, [unseen]);
  return { fresh, unseen, seen: () => setUnseen(0) };
}
