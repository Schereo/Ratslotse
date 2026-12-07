"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CalendarClock } from "lucide-react";

import { api } from "@/lib/api";
import type { ApiAntwort } from "@/lib/vertrag";
import { Card, ChartSkeleton, ErrorState, formatDate } from "@/components/ui";
import { cn } from "@/lib/utils";

import { AbschnittKopf, Basis, KennzahlCard, Veraenderung } from "./primitives";

/**
 * Der Reiter „Wirkung" — bringt ein Feature, wofür es gebaut wurde?
 *
 * Jede laufende Messung aus `kern/wirkung.py` als ein Block: die Frage, das
 * Ziel, wann entschieden wird, dann die Zahlen. Die Trichter zählen Konten,
 * nicht Klicks, und jeder Schritt steht als Anteil des ersten da — mit dem
 * Vergleich gegen dieselbe Spanne davor. Ohne Grundlage steht „–", nie 0 %.
 *
 * Gebaut auf Tims Vorgabe vom 07.12.2026: Jedes Feature bekommt eine Messung,
 * ob es sinnvoll ist. Am Prüftag bringt der Herzschlag dieselben Zahlen per
 * Mail; dieser Reiter ist der Blick dazwischen.
 */
type AdminWirkung = ApiAntwort<"/admin/stats/wirkung">;
type Messung = AdminWirkung["measurements"][number];

const SPANNEN = [7, 30, 90] as const;

export function WirkungTab() {
  const [tage, setTage] = useState<(typeof SPANNEN)[number]>(30);
  const { data, isPending, isError, refetch, isFetching } = useQuery({
    queryKey: ["admin", "wirkung", tage],
    queryFn: () => api.get<AdminWirkung>(`/admin/stats/wirkung?days=${tage}`),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-[62ch] text-sm text-muted-foreground">
          Je Feature die Frage, die es beantworten soll, und die Zahlen dazu — ohne
          Betreiber- und Testkonten{data ? ` (${data.excluded} herausgerechnet)` : ""}.
        </p>
        <div role="group" aria-label="Zeitraum" className="inline-flex rounded-lg border border-border bg-card p-0.5">
          {SPANNEN.map((t) => (
            <button key={t} type="button" onClick={() => setTage(t)} aria-pressed={tage === t}
              className={cn("min-h-9 rounded-md px-3 text-sm transition-colors",
                tage === t ? "bg-primary/10 font-semibold text-primary" : "text-muted-foreground hover:text-foreground")}>
              {t} Tage
            </button>
          ))}
        </div>
      </div>

      {isPending ? <ChartSkeleton /> : isError || !data ? (
        <ErrorState title="Die Wirkungszahlen konnten nicht geladen werden"
          onRetry={() => void refetch()} busy={isFetching} />
      ) : data.measurements.length === 0 ? (
        <p className="text-hinweis text-muted-foreground">Gerade läuft keine Messung.</p>
      ) : (
        data.measurements.map((m) => <MessungBlock key={m.key} m={m} tage={data.days} />)
      )}
    </div>
  );
}

function MessungBlock({ m, tage }: { m: Messung; tage: number }) {
  return (
    <section className="space-y-4 rounded-2xl border border-border bg-card p-4 sm:p-5"
      aria-labelledby={`wirkung-${m.key}`}>
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
        <div className="min-w-0">
          <h3 id={`wirkung-${m.key}`} className="font-display text-lg font-bold text-foreground">{m.title}</h3>
          <p className="mt-1 max-w-[70ch] text-sm text-foreground">{m.question}</p>
        </div>
        <span className={cn(
          "inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-1 font-mono text-xs",
          m.due ? "bg-amber-500/10 font-semibold text-amber-800 dark:text-amber-300"
                : "bg-muted text-muted-foreground")}>
          <CalendarClock className="h-3.5 w-3.5" aria-hidden />
          {m.due ? `Prüfung fällig seit ${formatDate(m.review_on)}` : `Prüfen am ${formatDate(m.review_on)}`}
        </span>
      </div>

      <dl className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-[auto_1fr]">
        <dt className="font-mono text-xs uppercase tracking-[0.06em] text-muted-foreground sm:pt-0.5">Ziel</dt>
        <dd className="text-foreground">{m.target}</dd>
        <dt className="font-mono text-xs uppercase tracking-[0.06em] text-muted-foreground sm:pt-0.5">Gemessen seit</dt>
        <dd className="text-foreground">{m.live_since ? formatDate(m.live_since) : "noch keine Zählung — das Feature ist nicht live oder niemand kam vorbei"}</dd>
        {m.reviews.map((r) => (
          <div key={r} className="contents">
            <dt className="font-mono text-xs uppercase tracking-[0.06em] text-muted-foreground sm:pt-0.5">Entschieden</dt>
            <dd className="text-foreground">{r}</dd>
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
    </section>
  );
}

function TrichterKarte({ t, tage }: { t: Messung["funnels"][number]; tage: number }) {
  const [erster, ...rest] = t.steps;
  return (
    <Card className="p-3.5">
      <p className="font-mono text-xs uppercase tracking-[0.06em] text-muted-foreground">{t.title}</p>
      <p className="mt-1.5 text-sm text-foreground">
        <span className="font-display text-2xl font-extrabold tabular-nums">{erster.users.toLocaleString("de-DE")}</span>{" "}
        {erster.users === 1 ? "Konto" : "Konten"} · {erster.label.replace(/^.*?: /, "")}
        <span className="ml-1 font-mono text-xs text-muted-foreground">({tage} Tage, davor {erster.previous_users})</span>
      </p>
      <ul className="mt-3 space-y-2.5">
        {rest.map((s) => (
          <li key={s.key}>
            <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
              <span className="min-w-0 text-sm text-foreground">{s.label.replace(/^.*?: /, "")}</span>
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
