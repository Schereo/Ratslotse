"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown } from "lucide-react";

import { api } from "@/lib/api";
import type { ApiAntwort } from "@/lib/vertrag";
import { Card, ErrorState, Segmented, TableSkeleton, formatDate, formatDateTime } from "@/components/ui";
import { cn } from "@/lib/utils";

/**
 * Operations → Cron-Jobs: is the data arriving, and which job needs a look?
 *
 * A list with one line per job (12/2026): state, last run, duration and the
 * last runs as a strip. Jobs that need attention sort to the top; what a job
 * does, its figures and its steps open at the line. Before, every job was a
 * card with its description — 27 cards in which the state stood in running
 * text and a healthy job took as much room as a failed one.
 */

type AdminGrowth = ApiAntwort<"/admin/stats/growth">;
type JobLauf = {
  started_at: string; finished_at: string | null; status: string;
  duration_s: number | null; stats: Record<string, number | string> | null;
  error: string | null;
};
/** `last` is a `SELECT *` row in the contract; the panel sees it narrower. */
type AdminJob = Omit<ApiAntwort<"/admin/jobs">[number], "last"> & { last: JobLauf | null };

const kopf = "font-mono text-xs uppercase tracking-wide text-muted-foreground";
const SPALTEN = "md:grid-cols-[9rem_minmax(0,1fr)_6.5rem_4.5rem_8.5rem_1.25rem]";

const ZUSTAND: Record<AdminJob["state"] | "warn", { dot: string; label: string; text: string }> = {
  ok: { dot: "bg-green-500", label: "läuft", text: "text-muted-foreground" },
  warn: { dot: "bg-amber-500", label: "Mit Warnungen", text: "font-semibold text-amber-800 dark:text-amber-300" },
  stale: { dot: "bg-amber-500", label: "überfällig", text: "font-semibold text-amber-800 dark:text-amber-300" },
  error: { dot: "bg-red-500", label: "fehlgeschlagen", text: "font-semibold text-destructive" },
  unknown: { dot: "bg-muted-foreground/40", label: "noch kein Lauf", text: "text-muted-foreground" },
  // Switched off on purpose — its silence is the wanted state and must not
  // look like an outage (kern/jobs.py, field `pausiert`).
  pausiert: { dot: "bg-muted-foreground/40", label: "pausiert", text: "text-muted-foreground" },
};

const auffaellig = (job: AdminJob) =>
  job.state === "error" || job.state === "stale" || job.steps.some((s) => s.status === "warn" || s.status === "error");
const zustand = (job: AdminJob) => ZUSTAND[job.state === "ok" && auffaellig(job) ? "warn" : job.state];

function alter(hours: number): string {
  if (hours < 1) return `${Math.max(1, Math.round(hours * 60))} min`;
  if (hours < 48) return `${Math.round(hours)} h`;
  return `${Math.round(hours / 24)} Tagen`;
}

function dauer(seconds: number): string {
  if (seconds < 1) return "< 1 s";
  if (seconds < 60) return `${Math.round(seconds)} s`;
  if (seconds < 3600) return `${Math.round(seconds / 60)} min`;
  return `${(seconds / 3600).toFixed(1).replace(".", ",")} h`;
}

export function OperationsTab() {
  const [filter, setFilter] = useState<"all" | "issues" | "unknown">("all");
  const [offen, setOffen] = useState<string | null>(null);
  const { data, isPending, isError, refetch, isFetching } = useQuery({
    queryKey: ["admin", "jobs"],
    queryFn: () => api.get<AdminJob[]>("/admin/jobs"),
  });

  const jobs = data ?? [];
  const mitBefund = jobs.filter(auffaellig);
  const ohneLauf = jobs.filter((j) => j.state === "unknown");
  const rang = { error: 0, stale: 1, unknown: 2, ok: 3, pausiert: 4 };
  const prioritaet = (job: AdminJob) => job.state === "ok" && auffaellig(job) ? 1.5 : rang[job.state];
  const sichtbar = [...(filter === "issues" ? mitBefund : filter === "unknown" ? ohneLauf : jobs)]
    .sort((a, b) => prioritaet(a) - prioritaet(b));

  return (
    <div className="space-y-5">
      <div>
        <p className={kopf}>{data ? `${jobs.length} Jobs · ${mitBefund.length} auffällig` : "Hintergrundaufgaben"}</p>
        <h2 className="mt-1 font-display text-2xl font-bold tracking-tight">Cron-Jobs</h2>
      </div>
      <ImportStand />
      <Card className="min-w-0 p-4">
        {isPending ? <TableSkeleton rows={6} cols={4} /> : isError || !data ? (
          // Never `return null` here: this view exists to show silent outages.
          <ErrorState title="Die Cron-Übersicht konnte nicht geladen werden" onRetry={() => void refetch()} busy={isFetching} />
        ) : (
          <>
            <Segmented value={filter} onChange={(v) => { setFilter(v); setOffen(null); }} className="w-fit max-w-full" options={[
              { value: "all", label: `Alle ${jobs.length}` },
              { value: "issues", label: `Auffällig ${mitBefund.length}` },
              { value: "unknown", label: `Ohne Lauf ${ohneLauf.length}` },
            ]} />
            <div className={cn("mt-4 hidden gap-x-4 border-b border-border pb-2 md:grid", SPALTEN, kopf)} aria-hidden>
              <span>Zustand</span><span>Job</span><span className="text-right">Letzter Lauf</span>
              <span className="text-right">Dauer</span><span>Letzte Läufe</span><span />
            </div>
            <ul aria-label="Cron-Jobs" className="mt-2 md:mt-0">
              {sichtbar.map((job) => {
                const z = zustand(job);
                const auf = offen === job.key;
                const vor = job.age_h != null ? `vor ${alter(job.age_h)}` : "–";
                const lief = job.last?.duration_s != null ? dauer(job.last.duration_s) : "–";
                return (
                  <li key={job.key} className="border-b border-border last:border-b-0">
                    <button type="button" aria-expanded={auf} onClick={() => setOffen(auf ? null : job.key)}
                      className={cn("grid w-full grid-cols-[minmax(0,1fr)_1.25rem] items-center gap-x-4 py-2.5 text-left text-sm transition-colors hover:bg-muted/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                        SPALTEN, auf && "bg-muted/40")}>
                      <span className={cn("hidden items-center gap-2 md:flex", z.text)}>
                        <span className={cn("h-2 w-2 shrink-0 rounded-full", z.dot)} aria-hidden />{z.label}
                      </span>
                      <span className="min-w-0">
                        <span className="block font-semibold text-foreground">{job.label}</span>
                        <span className="hidden text-xs text-muted-foreground md:block">{job.schedule}</span>
                        <span className="flex flex-wrap items-center gap-x-1.5 text-xs text-muted-foreground md:hidden">
                          <span className={cn("h-2 w-2 shrink-0 rounded-full", z.dot)} aria-hidden />
                          <span className={z.text}>{z.label}</span>
                          {job.age_h != null && <span>· {vor}</span>}
                        </span>
                      </span>
                      <span className="hidden text-right tabular-nums text-muted-foreground md:block"
                        title={job.last ? formatDateTime(job.last.started_at) : undefined}>{vor}</span>
                      <span className="hidden text-right tabular-nums text-muted-foreground md:block">{lief}</span>
                      <span className="hidden md:block"><Laeufe history={job.history} /></span>
                      <ChevronDown aria-hidden className={cn("h-4 w-4 text-muted-foreground transition-transform duration-fluss ease-out-strong", auf && "rotate-180")} />
                    </button>
                    {auf && <JobDetail job={job} />}
                  </li>
                );
              })}
            </ul>
            {sichtbar.length === 0 && <p className="px-4 py-6 text-center text-sm text-muted-foreground">
              {filter === "issues" ? "Kein Job ist fehlgeschlagen, überfällig oder mit Warnungen beendet." : "Keine Jobs in dieser Auswahl."}
            </p>}
            <p className="mt-3 text-xs text-muted-foreground">
              Letzte Läufe: bis zu zwölf, der älteste links; rot ist ein fehlgeschlagener Lauf.
            </p>
          </>
        )}
      </Card>
    </div>
  );
}

/** The council import in one line: when the scraper last ran, what comes next. */
function ImportStand() {
  const { data, isPending, isError, refetch, isFetching } = useQuery({
    queryKey: ["admin", "growth", "90d"], queryFn: () => api.get<AdminGrowth>("/admin/stats/growth?range=90d"),
  });
  const c = data?.council;
  if (isPending) return null;
  if (isError || !c) return <ErrorState title="Der Importstatus konnte nicht geladen werden" onRetry={() => void refetch()} busy={isFetching} />;
  const h = c.hours_since_fetch;
  const ton = h == null ? { dot: "bg-muted-foreground/40", wort: "" }
    : h < 26 ? { dot: "bg-green-500", wort: "" }
      : h < 72 ? { dot: "bg-amber-500", wort: "verspätet" } : { dot: "bg-red-500", wort: "überfällig" };
  return (
    <Card className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1.5 p-4 text-sm">
      <p className="flex min-w-0 items-baseline gap-2">
        <span className={cn("h-2 w-2 shrink-0 translate-y-[-1px] rounded-full", ton.dot)} aria-hidden />
        <span>
          <span className="font-semibold text-foreground">Ratsinfo-Import</span>
          {ton.wort && <span className={cn("font-semibold", h != null && h >= 72 ? "text-destructive" : "text-amber-800 dark:text-amber-300")}> · {ton.wort}</span>}
          <span className="text-muted-foreground">
            {c.last_fetch ? ` · letzter Lauf ${formatDate(c.last_fetch.slice(0, 10))}` : " · noch kein Lauf"}
            {h != null && ` (vor ${alter(h)})`}
            {c.last_session_import && ` · neueste Tagesordnung ${formatDate(c.last_session_import.slice(0, 10))}`}
            {c.next_session && ` · nächste Sitzung ${formatDate(c.next_session)}`}
          </span>
        </span>
      </p>
      <p className="font-mono text-xs tabular-nums text-muted-foreground">
        {c.sessions.toLocaleString("de-DE")} Sitzungen · {c.agenda_items.toLocaleString("de-DE")} Tagesordnungspunkte · {c.decisions_with_ki.toLocaleString("de-DE")} Beschlüsse mit KI-Feldern
      </p>
    </Card>
  );
}

/** The last runs of a job, oldest left. One mark per run, not per day. */
function Laeufe({ history }: { history: AdminJob["history"] }) {
  if (!history.length) return <span className="text-muted-foreground">–</span>;
  const fehler = history.filter((h) => h.status !== "ok").length;
  return (
    <span className="flex items-center gap-2" role="img"
      aria-label={`${history.length} Läufe, ${fehler} fehlgeschlagen`}>
      <span className="flex items-center gap-[3px]">
        {history.map((h, i) => (
          <span key={i} title={`${formatDateTime(h.started_at)} · ${h.status === "ok" ? "erfolgreich" : "fehlgeschlagen"}${h.duration_s != null ? ` · ${dauer(h.duration_s)}` : ""}`}
            className={cn("h-3.5 w-1.5 rounded-[2px]", h.status === "ok" ? "bg-primary/45" : "bg-destructive")} />
        ))}
      </span>
      {fehler > 0 && <span className="text-xs font-semibold tabular-nums text-destructive">{fehler}</span>}
    </span>
  );
}

/** The open line: what the job does, what the last run produced, its steps. */
function JobDetail({ job }: { job: AdminJob }) {
  const stats = Object.entries(job.last?.stats ?? {});
  return (
    <div className="space-y-3 border-t border-border bg-muted/20 px-3 py-4 sm:px-4">
      <p className="max-w-[80ch] text-sm text-foreground">{job.description}</p>
      <p className="text-xs text-muted-foreground md:hidden">
        {job.schedule}{job.last?.duration_s != null && ` · Dauer ${dauer(job.last.duration_s)}`}
      </p>
      <div className="md:hidden"><Laeufe history={job.history} /></div>
      {job.state === "error" && job.last?.error && (
        <p className="rounded-lg bg-destructive/10 px-2.5 py-1.5 font-mono text-xs text-destructive [overflow-wrap:anywhere]">{job.last.error}</p>
      )}
      {stats.length > 0 && (
        <dl className="flex flex-wrap gap-1.5">
          {stats.map(([label, value]) => (
            <div key={label} className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-2 py-0.5 text-sm text-muted-foreground">
              <dt>{label}</dt>
              <dd className="font-semibold tabular-nums text-foreground">
                {typeof value === "number" ? value.toLocaleString("de-DE") : value}
              </dd>
            </div>
          ))}
        </dl>
      )}
      <JobSchritte steps={job.steps} />
    </div>
  );
}

/** The sub-steps of a collective job (`weekly_enrich` runs 18 of them).
 *
 *  Most of those steps do not call `run_guarded` and so have no line of their
 *  own; which one took two hours and which one silently did nothing was only
 *  in the server log although the run wrote it down all along. Native
 *  `<details>`: keyboard and screen readers get it for free. */
function JobSchritte({ steps }: { steps: AdminJob["steps"] }) {
  if (!steps.length) return null;
  const fehler = steps.filter((s) => s.status === "error").length;
  const wackelig = steps.filter((s) => s.status === "warn").length;
  // The longest step sets the scale of the bars. They are the point of this
  // list: where the time goes shows at a glance, not after reading seconds.
  const laengster = Math.max(...steps.map((s) => s.duration_s ?? 0), 1);
  return (
    <details className="group" open={fehler + wackelig > 0}>
      <summary className="flex cursor-pointer list-none flex-wrap items-center gap-1.5 text-sm text-muted-foreground">
        <ChevronDown className="h-3.5 w-3.5 shrink-0 transition-transform duration-fluss ease-out-strong group-open:rotate-180" />
        {steps.length} Schritte
        {fehler > 0 && <span className="font-semibold text-destructive">· {fehler} fehlgeschlagen</span>}
        {wackelig > 0 && <span className="font-semibold text-amber-700 dark:text-amber-400">· {wackelig} {wackelig === 1 ? "Warnung" : "Warnungen"}</span>}
        {fehler === 0 && wackelig === 0 && <span>· alle durchgelaufen</span>}
      </summary>
      <ul className="mt-1.5 max-w-3xl space-y-px border-l-2 border-border pl-2.5">
        {steps.map((s, i) => (
          <li key={`${s.script}-${i}`} className="flex items-center gap-2 py-0.5">
            <span className={cn("h-1.5 w-1.5 shrink-0 rounded-full",
              s.status === "ok" ? "bg-green-500" : s.status === "warn" ? "bg-amber-500" : "bg-red-500")}
              title={s.status === "warn" ? "Fehlgeschlagen, aber noch nicht oft genug in Folge für einen Alarm" : undefined} />
            <span className="min-w-0 flex-1 text-sm text-foreground">{s.name}{s.status === "warn" && <span className="block text-xs text-amber-700 dark:text-amber-400">Fehlgeschlagen, vorerst toleriert</span>}</span>
            <span aria-hidden className="hidden h-1 w-16 shrink-0 overflow-hidden rounded-full bg-border sm:block">
              <span className="block h-full rounded-full bg-primary/45"
                style={{ width: `${Math.round(((s.duration_s ?? 0) / laengster) * 100)}%` }} />
            </span>
            {/* Fixed width, right-aligned: otherwise the time ("8 s" vs.
                "31 min") pushes the bar before it back and forth, and a bar
                column that does not line up cannot be compared. */}
            <span className="w-12 shrink-0 text-right tabular-nums text-xs text-muted-foreground">
              {s.duration_s != null ? dauer(s.duration_s) : "—"}
            </span>
          </li>
        ))}
      </ul>
    </details>
  );
}
