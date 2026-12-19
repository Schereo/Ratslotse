"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown } from "lucide-react";

import { api } from "@/lib/api";
import type { ApiAntwort } from "@/lib/vertrag";
import { Card, ChartSkeleton, ErrorState, Segmented, formatDate } from "@/components/ui";
import { cn } from "@/lib/utils";

import { AbschnittKopf, Basis, KennzahlCard, Veraenderung } from "./primitives";

/**
 * The tab "Messungen" — does a feature do what it was built for?
 *
 * One line per running measurement from `kern/wirkung.py` (12/2026): its
 * leading figure with the change against the span before, when it is decided
 * and since when it counts. The question in full, the target, the funnels and
 * every figure open at the line. Before, each measurement was a large card
 * that showed all its counters even while they were empty — 3,800 px for
 * seven measurements, and the one that is due did not stand out.
 *
 * Funnels count accounts, not clicks, and every step is a share of the first
 * one. Without a basis there is "–", never 0 %.
 *
 * Built on Tim's rule of 07.12.2026: every feature gets a measurement of
 * whether it makes sense. On the review day the heartbeat mails the same
 * numbers; this tab is the look in between.
 */
type AdminWirkung = ApiAntwort<"/admin/stats/wirkung">;
type Messung = AdminWirkung["measurements"][number];
type Spanne = "7" | "30" | "90";

const kopf = "font-mono text-xs uppercase tracking-wide text-muted-foreground";
const SPALTEN = "md:grid-cols-[minmax(0,1fr)_minmax(0,18rem)_7.5rem_7.5rem_1.25rem]";
const schritt = (label: string) => label.replace(/^.*?: /, "");

export function WirkungTab() {
  const [tage, setTage] = useState<Spanne>("30");
  const [offen, setOffen] = useState<string | null>(null);
  const { data, isPending, isError, refetch, isFetching } = useQuery({
    queryKey: ["admin", "wirkung", tage],
    queryFn: () => api.get<AdminWirkung>(`/admin/stats/wirkung?days=${tage}`),
  });
  // What is due for a decision comes first; the rest keeps the registry's order.
  const messungen = data ? [...data.measurements].sort((a, b) => Number(b.due) - Number(a.due)) : [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className={kopf}>
            {data ? `${messungen.length} Messungen · ohne Betreiber- und Testkonten (${data.excluded} herausgerechnet)` : "Je Feature eine Messung"}
          </p>
          <h2 className="mt-1 font-display text-2xl font-bold tracking-tight">Messungen</h2>
        </div>
        <Segmented value={tage} onChange={setTage}
          options={[{ value: "7", label: "7 Tage" }, { value: "30", label: "30 Tage" }, { value: "90", label: "90 Tage" }]} />
      </div>

      {isPending ? <ChartSkeleton /> : isError || !data ? (
        <ErrorState title="Die Wirkungszahlen konnten nicht geladen werden"
          onRetry={() => void refetch()} busy={isFetching} />
      ) : messungen.length === 0 ? (
        <p className="text-hinweis text-muted-foreground">Gerade läuft keine Messung.</p>
      ) : (
        <Card className={cn("min-w-0 p-4", isFetching && "opacity-60")}>
          <div className={cn("hidden gap-x-4 border-b border-border pb-2 md:grid", SPALTEN, kopf)} aria-hidden>
            <span>Messung</span><span>Leitzahl · {data.days} Tage</span><span>Prüfen am</span><span>Zählt seit</span><span />
          </div>
          <ul aria-label="Messungen">
            {messungen.map((m) => {
              const auf = offen === m.key;
              return (
                <li key={m.key} className="border-b border-border last:border-b-0">
                  <button type="button" aria-expanded={auf} onClick={() => setOffen(auf ? null : m.key)}
                    className={cn("grid w-full grid-cols-[minmax(0,1fr)_1.25rem] items-center gap-x-4 gap-y-1.5 py-3 text-left text-sm transition-colors hover:bg-muted/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                      SPALTEN, auf && "bg-muted/40")}>
                    <span className="min-w-0">
                      <span className="block font-semibold text-foreground">{m.title}</span>
                      <span className="block text-xs leading-snug text-muted-foreground">{m.question}</span>
                    </span>
                    <ChevronDown aria-hidden className={cn("h-4 w-4 text-muted-foreground transition-transform duration-fluss ease-out-strong md:order-last", auf && "rotate-180")} />
                    <span className="col-span-2 min-w-0 md:col-span-1"><Leitzahl m={m} /></span>
                    <span className={cn("hidden md:block", m.due ? "font-semibold text-amber-800 dark:text-amber-300" : "text-muted-foreground")}>
                      {formatDate(m.review_on)}{m.due && <span className="block text-xs">fällig</span>}
                    </span>
                    <span className="hidden text-muted-foreground md:block">{m.live_since ? formatDate(m.live_since) : "–"}</span>
                  </button>
                  {auf && <MessungDetail m={m} tage={data.days} />}
                </li>
              );
            })}
          </ul>
        </Card>
      )}
    </div>
  );
}

/** The figure a measurement leads with: its first result, or — for one that
 *  is only a funnel — the last step of its first funnel. The order comes from
 *  `kern/wirkung.py`; this only picks the head of it. */
function Leitzahl({ m }: { m: Messung }) {
  const k = m.results[0];
  if (k) {
    const text = k.value == null ? "–" : k.is_share ? `${Math.round(k.value * 100)} %` : k.value.toLocaleString("de-DE");
    return (
      <span className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
        <span className={cn("font-display text-lg font-bold leading-none tabular-nums", k.value == null ? "text-muted-foreground" : "text-foreground")}>{text}</span>
        <Veraenderung jetzt={k.value} vorher={k.previous} prozent={k.is_share} invers={k.lower_is_better} klein />
        <span className="basis-full text-xs text-muted-foreground">
          {k.label}{k.base && k.value != null && <> · <Basis n={k.base[0]} von={k.base[1]} /></>}
        </span>
      </span>
    );
  }
  const t = m.funnels[0];
  if (!t) return <span className="text-muted-foreground">–</span>;
  const erster = t.steps[0];
  const letzter = t.steps[t.steps.length - 1];
  return (
    <span className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
      <span className={cn("font-display text-lg font-bold leading-none tabular-nums", letzter.share == null ? "text-muted-foreground" : "text-foreground")}>
        {letzter.share == null ? "–" : `${Math.round(letzter.share * 100)} %`}
      </span>
      <Veraenderung jetzt={letzter.share} vorher={erster.previous_users >= 5 ? letzter.previous_share : null} prozent klein
        invers={/_no$/.test(letzter.key)} />
      <span className="basis-full text-xs text-muted-foreground">
        {schritt(letzter.label)} · <Basis n={letzter.users} von={erster.users} was="Konten" />
      </span>
    </span>
  );
}

/** The open line: target, decisions taken, then every funnel and figure. */
function MessungDetail({ m, tage }: { m: Messung; tage: number }) {
  return (
    <div className="space-y-4 border-t border-border bg-muted/20 px-3 py-4 sm:px-4">
      <dl className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-[auto_1fr]">
        <dt className={cn(kopf, "sm:pt-0.5")}>Ziel</dt>
        <dd className="max-w-[90ch] text-foreground">{m.target}</dd>
        <dt className={cn(kopf, "sm:pt-0.5 md:hidden")}>Prüfen am</dt>
        <dd className={cn("md:hidden", m.due ? "font-semibold text-amber-800 dark:text-amber-300" : "text-foreground")}>
          {formatDate(m.review_on)}{m.due && " · fällig"}
        </dd>
        {!m.live_since && <>
          <dt className={cn(kopf, "sm:pt-0.5")}>Zählt seit</dt>
          <dd className="text-foreground">Noch keine Zählung: Das Feature ist nicht live, oder niemand kam vorbei.</dd>
        </>}
        {m.reviews.map((r) => (
          <div key={r} className="contents">
            <dt className={cn(kopf, "sm:pt-0.5")}>Entschieden</dt>
            <dd className="max-w-[90ch] text-foreground">{r}</dd>
          </div>
        ))}
      </dl>

      {m.funnels.length > 0 && (
        <div className="grid gap-4 lg:grid-cols-2">
          {m.funnels.map((t) => <TrichterKarte key={t.title} t={t} tage={tage} />)}
        </div>
      )}

      {m.results.length > 0 && (
        <div className="space-y-3">
          <AbschnittKopf titel="Ergebnis" rechts={`${tage} Tage`} />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {m.results.map((k) => (
              <KennzahlCard key={k.key} label={k.label} hint={k.hint} wert={k.value} vorher={k.previous}
                basis={k.base ? [k.base[0], k.base[1]] as const : undefined}
                anteil={k.is_share} invers={k.lower_is_better} />
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function TrichterKarte({ t, tage }: { t: Messung["funnels"][number]; tage: number }) {
  const [erster, ...rest] = t.steps;
  return (
    <Card className="p-3.5">
      <p className="font-mono text-xs uppercase tracking-[0.06em] text-muted-foreground">{t.title}</p>
      <p className="mt-1.5 text-sm text-foreground">
        <span className="font-display text-2xl font-extrabold tabular-nums">{erster.users.toLocaleString("de-DE")}</span>{" "}
        {erster.users === 1 ? "Konto" : "Konten"} · {schritt(erster.label)}
        <span className="ml-1 font-mono text-xs text-muted-foreground">({tage} Tage, davor {erster.previous_users})</span>
      </p>
      <ul className="mt-3 space-y-2.5">
        {rest.map((s) => (
          <li key={s.key}>
            <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
              <span className="min-w-0 text-sm text-foreground">{schritt(s.label)}</span>
              <span className="flex items-center gap-2">
                <span className="font-display text-base font-bold tabular-nums text-foreground">
                  {s.share == null ? "–" : `${Math.round(s.share * 100)} %`}
                </span>
                <Veraenderung jetzt={s.share} vorher={erster.previous_users >= 5 ? s.previous_share : null} prozent klein
                  invers={/_no$/.test(s.key)} />
              </span>
            </div>
            <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-muted" aria-hidden>
              {s.share != null && s.share > 0 && (
                <div className="h-full rounded-full bg-primary" style={{ width: `${Math.round(s.share * 100)}%` }} />
              )}
            </div>
            <div className="mt-0.5"><Basis n={s.users} von={erster.users} was="Konten" /></div>
          </li>
        ))}
      </ul>
    </Card>
  );
}
