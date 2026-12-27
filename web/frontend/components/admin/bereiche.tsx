"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { api } from "@/lib/api";
import type { ApiAntwort } from "@/lib/vertrag";
import { Button, Card, ErrorState, Segmented, toast } from "@/components/ui";
import { deZahl } from "@/components/grafik/format";
import { cn } from "@/lib/utils";
import { seitenName } from "./statistics";
import { anlassLabel } from "./mail";
import { Eintrag, Liste } from "./overview";

/** The start pages of the areas Nutzung, Qualität, Inhalte and Betrieb
 *  (since 12/2026, Tim's redesign). Each answers its area's question before
 *  the detail tabs do, and follows the overview's rule: what found nothing
 *  stands in one small line, an empty list is left out. Every number comes
 *  from one endpoint per page (`web/backend/app/bereiche.py`); nothing is
 *  computed here but the spelling. */

type Nutzung = ApiAntwort<"/admin/usage">;
type Qualitaet = ApiAntwort<"/admin/quality">;
type Inhalte = ApiAntwort<"/admin/content">;
type Betrieb = ApiAntwort<"/admin/operations">;

const tagKurz = (iso: string) => `${iso.slice(8, 10)}.${iso.slice(5, 7)}.`;
const tagLang = (iso: string) => `${tagKurz(iso)}${iso.slice(0, 4)}`;
const mal = (n: number) => (n === 1 ? "1-mal" : `${deZahl(n)}-mal`);

// ---- building blocks ------------------------------------------------------- //

function Kopf({ kicker, titel, tage, onTage }: {
  kicker: string; titel: string; tage?: number; onTage?: (t: number) => void;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <p className="font-mono text-xs uppercase tracking-wide text-muted-foreground">{kicker}</p>
        <h2 className="mt-1 font-display text-2xl font-bold tracking-tight">{titel}</h2>
      </div>
      {tage != null && onTage && (
        <Segmented value={String(tage)} onChange={(v) => onTage(Number(v))}
          options={[{ value: "7", label: "7 Tage" }, { value: "30", label: "30 Tage" }, { value: "90", label: "90 Tage" }]} />
      )}
    </div>
  );
}

function Box({ titel, rechts, children, className }: {
  titel: string; rechts?: React.ReactNode; children: React.ReactNode; className?: string;
}) {
  return (
    <Card className={cn("p-5", className)}>
      <div className="flex items-baseline justify-between gap-3">
        <h3 className="font-display text-lg font-bold">{titel}</h3>
        {rechts != null && <span className="text-right font-mono text-xs text-muted-foreground">{rechts}</span>}
      </div>
      {children}
    </Card>
  );
}

function Weiter({ view, children }: { view: string; children: React.ReactNode }) {
  return (
    <a href={`#${view}`} className="group mt-3 inline-flex min-h-11 items-center gap-1.5 text-sm font-medium text-primary hover:underline">
      {children}<ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" aria-hidden />
    </a>
  );
}

/** Label, track, value — one row of a bar list. Below 28rem the track moves
 *  under the label. */
function Reihe({ label, wert, anteil }: { label: string; wert: string; anteil: number | null }) {
  return (
    <li className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 py-2 text-sm @md:grid-cols-[12rem_minmax(0,1fr)_6rem]">
      <span>{label}</span>
      <span className="col-span-2 row-start-2 h-2 overflow-hidden rounded bg-muted @md:col-span-1 @md:row-start-auto" aria-hidden>
        <span className="block h-full rounded bg-primary/60" style={{ width: `${Math.max(0, Math.min(1, anteil ?? 0)) * 100}%` }} />
      </span>
      <span className="text-right font-semibold tabular-nums">{wert}</span>
    </li>
  );
}

/** Columns with their value above. Zero gets no decorative height; the
 *  values are in the label, because the columns alone say nothing to a
 *  screen reader. `zeigen` picks which values are written above. */
function Saeulen({ werte, namen, titel, format, zeigen = () => true }: {
  werte: number[]; namen: string[]; titel: string; format: (v: number) => string; zeigen?: (i: number) => boolean;
}) {
  const max = Math.max(...werte, 0);
  return (
    <div>
      <div role="img" aria-label={`${titel}: ${werte.map((v, i) => `${namen[i]} ${format(v)}`).join(", ")}`}
        className="mt-7 flex h-24 items-end gap-1.5">
        {werte.map((v, i) => (
          <span key={namen[i]} title={`${namen[i]}: ${format(v)}`}
            className={cn("relative min-w-0 flex-1 rounded-t-[3px]", i === werte.length - 1 ? "bg-primary" : "bg-primary/35")}
            style={{ height: max > 0 ? `${(v / max) * 100}%` : 0 }}>
            {zeigen(i) && (
              <span className="absolute inset-x-0 -top-5 whitespace-nowrap text-center text-[11px] font-medium tabular-nums text-muted-foreground" aria-hidden>
                {format(v)}
              </span>
            )}
          </span>
        ))}
      </div>
    </div>
  );
}

function Achse({ links, mitte, rechts }: { links: string; mitte: string; rechts: string }) {
  return (
    <div className="mt-1 flex justify-between gap-2 border-t border-border pt-1 font-mono text-[11px] text-muted-foreground">
      <span>{links}</span><span>{mitte}</span><span>{rechts}</span>
    </div>
  );
}

const SEGMENT_FARBEN = ["bg-primary", "bg-primary/60", "bg-primary/30", "bg-foreground", "bg-muted-foreground/25"];

/** Parts of a whole as one bar with a legend. */
function Segmente({ teile, vor }: { teile: { label: string; n: number; farbe?: string }[]; vor?: string }) {
  const summe = teile.reduce((s, t) => s + t.n, 0);
  return (
    <div className="mt-3">
      {summe > 0 && (
        <div className="flex h-3 gap-0.5 overflow-hidden rounded" aria-hidden>
          {teile.filter((t) => t.n > 0).map((t) => (
            <span key={t.label} className={cn("h-full", t.farbe ?? SEGMENT_FARBEN[teile.indexOf(t) % SEGMENT_FARBEN.length])} style={{ flex: t.n }} />
          ))}
        </div>
      )}
      <p className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
        {vor && <span>{vor}</span>}
        {teile.map((t, i) => (
          <span key={t.label} className="inline-flex items-center gap-1.5">
            <span className={cn("h-2 w-2 rounded-sm", t.farbe ?? SEGMENT_FARBEN[i % SEGMENT_FARBEN.length])} aria-hidden />
            {t.label} <b className="font-semibold tabular-nums text-foreground">{deZahl(t.n)}</b>
          </span>
        ))}
      </p>
    </div>
  );
}

const th = "py-2 pl-3 text-right font-mono text-[11px] font-medium uppercase tracking-wide text-muted-foreground first:pl-0 first:text-left";
const td = "border-t border-border py-2.5 pl-3 text-right tabular-nums first:pl-0 first:text-left";

function Tabelle({ kopf, zeilen }: { kopf: string[]; zeilen: (string | number)[][] }) {
  return (
    <div tabIndex={0} className="relative mt-3 overflow-x-auto rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary">
      <table className="w-full border-collapse text-sm">
        <thead><tr>{kopf.map((k) => <th key={k} scope="col" className={th}>{k}</th>)}</tr></thead>
        <tbody>
          {zeilen.map((z) => (
            <tr key={String(z[0])}>
              {z.map((w, i) => i === 0
                ? <th key={i} scope="row" className={cn(td, "font-semibold")}>{w}</th>
                : <td key={i} className={td}>{typeof w === "number" ? deZahl(w) : w}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** A row with a number chip — amber while something waits. */
function Zeile({ zahl, von, titel, detail, view, aktion, warn }: {
  zahl: string; von?: string; titel: string; detail?: React.ReactNode; view: string; aktion?: string; warn?: boolean;
}) {
  return (
    <li className="border-t border-border first:border-0">
      <a href={`#${view}`} className="group flex min-h-14 items-center gap-4 py-3 hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary">
        <span className={cn("min-w-14 shrink-0 rounded-lg px-1.5 py-1 text-center font-display text-base font-bold leading-tight tabular-nums",
          warn ? "border border-amber-500/40 bg-amber-500/10 text-amber-800 dark:text-amber-300" : "bg-muted text-muted-foreground")}>
          {zahl}
          {von && <span className="block font-sans text-[11px] font-medium">von {von}</span>}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-semibold">{titel}</span>
          {detail && <span className="mt-0.5 block text-sm leading-snug text-muted-foreground">{detail}</span>}
        </span>
        {aktion
          ? <span className="shrink-0 text-sm font-medium text-primary">{aktion}</span>
          : <ArrowRight className="h-4 w-4 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-1" aria-hidden />}
      </a>
    </li>
  );
}

function Ruhig({ vor, namen }: { vor: string; namen: string[] }) {
  if (namen.length === 0) return null;
  return <p className="text-sm text-muted-foreground">{vor}: {namen.join(" · ")}</p>;
}

function useBereich<T>(pfad: "/admin/usage" | "/admin/quality" | "/admin/content" | "/admin/operations", tage?: number) {
  return useQuery({
    queryKey: ["admin", pfad.slice(7), tage ?? null].filter((k) => k !== null),
    queryFn: () => api.get<T>(tage ? `${pfad}?days=${tage}` : pfad),
    placeholderData: (vorher) => vorher,
  });
}

function Laden<T>({ q, titel, children }: { q: ReturnType<typeof useBereich<T>>; titel: string; children: (d: T) => React.ReactNode }) {
  if (q.isPending) return <p className="py-10 text-sm text-muted-foreground">Wird geladen…</p>;
  if (q.isError || !q.data) return <ErrorState title={`${titel} konnte nicht geladen werden`} onRetry={() => void q.refetch()} busy={q.isFetching} />;
  return <div className={cn("@container space-y-5 transition-opacity", q.isFetching && "opacity-60")}>{children(q.data)}</div>;
}

// ---- Nutzung --------------------------------------------------------------- //

type Themenseite = Nutzung["topic_pages"]["pages"][number];

/** Who comes to which topic page, and from where — visits from outside without
 *  an account, against the span before. A row opens the page. */
function Themenseiten({ t }: { t: Nutzung["topic_pages"] }) {
  const zeile = (s: Themenseite) => (
    <tr key={s.slug}>
      <th scope="row" className={cn(td, "min-w-40 font-semibold")}>
        <a href={`/council/thema?slug=${encodeURIComponent(s.slug)}`} className="inline-block min-h-6 hover:text-primary hover:underline">{s.title}</a>
        {s.sources.length > 0 && (
          <span className="block text-xs font-normal text-muted-foreground">
            {s.sources.slice(0, 4).map((q) => `${q.label} ${deZahl(q.n)}`).join(" · ")}
          </span>
        )}
      </th>
      <td className={cn(td, "font-semibold")}>{deZahl(s.visits)}</td>
      <td className={td}>{s.previous == null ? "–" : deZahl(s.previous)}</td>
      <td className={td}>{deZahl(s.continued)}</td>
      <td className={td}>{deZahl(s.signup)}</td>
      <td className={td}>{deZahl(s.internal)}</td>
    </tr>
  );
  const spalten = ["Seite", "Besuche", `${t.days} Tage davor`, "Lasen weiter", "Zur Registrierung", "Von Ratslotse aus"];
  return (
    <Box titel="Themenseiten" rechts={`${deZahl(t.visits)} Besuche von außen · ohne Konto`}>
      {t.sources.length > 0 && <Segmente vor="Herkunft:" teile={gebuendelt(t.sources)} />}
      <div tabIndex={0} className="relative mt-3 overflow-x-auto rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary">
        <table className="w-full border-collapse text-sm">
          <thead><tr>{spalten.map((k) => <th key={k} scope="col" className={th}>{k}</th>)}</tr></thead>
          <tbody>
            {t.pages.map(zeile)}
            {t.other.length > 0 && (
              <tr><th scope="rowgroup" colSpan={spalten.length} className={cn(th, "border-t border-border pb-1 pt-5")}>
                Meistbesuchte Themen ohne eigene Seite
              </th></tr>
            )}
            {t.other.map(zeile)}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-muted-foreground">
        {t.since ? `Gezählt seit ${tagLang(t.since)}` : "Noch kein Besuch gezählt"}
      </p>
    </Box>
  );
}

/** At most five parts, so every segment keeps a colour of its own. */
function gebuendelt(teile: { label: string; n: number }[]) {
  if (teile.length <= SEGMENT_FARBEN.length) return teile;
  const oben = teile.slice(0, SEGMENT_FARBEN.length - 1);
  return [...oben, { label: "Sonstige", n: teile.slice(oben.length).reduce((s, q) => s + q.n, 0) }];
}

export function NutzungSeite() {
  const [tage, setTage] = useState(30);
  const q = useBereich<Nutzung>("/admin/usage", tage);
  return (
    <Laden q={q} titel="Die Nutzung">
      {(d) => {
        const ohne = d.functions.filter((f) => f.accounts === 0);
        const mit = d.functions.filter((f) => f.accounts > 0);
        const maxF = Math.max(...mit.map((f) => f.accounts), 1);
        const enden = d.week_ends;
        return (
          <>
            <Kopf kicker={`${deZahl(d.accounts)} Konten`} titel="Nutzung" tage={tage} onTage={setTage} />
            <div className="grid items-start gap-5 @3xl:grid-cols-2">
              <Box titel="Aktive Konten je Woche" rechts={`${enden.length} Wochen`}>
                <Saeulen werte={d.active_per_week} namen={enden.map((e) => `bis ${tagKurz(e)}`)} titel="Aktive Konten je Woche" format={(v) => deZahl(v)} />
                <Achse links={`bis ${tagKurz(enden[0])}`} mitte="Enddatum der Woche" rechts={`bis ${tagKurz(enden[enden.length - 1])}`} />
                <Weiter view="aktivitaet">Verläufe</Weiter>
              </Box>
              <Box titel="Neue Konten" rechts={`${deZahl(d.new_accounts)} in ${d.cohort_weeks} Wochen`}>
                <ul className="mt-2">
                  {d.steps.map((s) => (
                    <Reihe key={s.key} label={s.label} anteil={s.eligible ? s.n / s.eligible : null}
                      wert={s.eligible ? `${deZahl(s.n)} von ${deZahl(s.eligible)}` : "–"} />
                  ))}
                </ul>
                <Weiter view="konten">Nach Registrierungswoche</Weiter>
              </Box>
            </div>

            <div className="grid items-start gap-5 @3xl:grid-cols-2">
              <Box titel="Konten nach Aktivität" rechts={`${deZahl(d.accounts)} Konten · ${d.days} Tage`}>
                <Segmente teile={[
                  { label: "regelmäßig", n: d.levels.regular, farbe: "bg-primary" },
                  { label: "gelegentlich", n: d.levels.occasional, farbe: "bg-primary/50" },
                  { label: "inaktiv", n: d.levels.inactive, farbe: "bg-muted-foreground/25" },
                ]} />
                <Tabelle kopf={["Gruppe", "Konten", "Aktiv", "Regelmäßig"]}
                  zeilen={d.groups.map((g) => [g.label, g.accounts, g.active, g.regular])} />
                <p className="mt-3 text-xs text-muted-foreground">Regelmäßig ab {d.regular_from_days} aktiven Tagen</p>
              </Box>
              <Box titel="Funktionen" rechts={`Konten · ${d.days} Tage`}>
                {mit.length > 0
                  ? <ul className="mt-2">{mit.map((f) => <Reihe key={f.key} label={f.label} anteil={f.accounts / maxF} wert={deZahl(f.accounts)} />)}</ul>
                  : <p className="mt-3 text-sm text-muted-foreground">Keine Nutzung im Zeitraum</p>}
                {ohne.length > 0 && mit.length > 0 && (
                  <p className="mt-2 text-xs text-muted-foreground">Ohne Nutzung: {ohne.map((f) => f.label).join(" · ")}</p>
                )}
              </Box>
            </div>

            <div className="grid items-start gap-5 @3xl:grid-cols-2">
              <Box titel="Versandanlässe" rechts={`${deZahl(d.mails)} E-Mails`}>
                {d.mail_reasons.length > 0
                  ? <Tabelle kopf={["Anlass", "Versandt", "Konten"]}
                      zeilen={d.mail_reasons.slice(0, 6).map((a) => [anlassLabel(a.reason), a.mails, a.accounts])} />
                  : <p className="mt-3 text-sm text-muted-foreground">Kein Versand im Zeitraum</p>}
                {d.mails_failed > 0 && <p className="mt-2 text-xs text-muted-foreground">{deZahl(d.mails_failed)} fehlgeschlagen</p>}
                <Weiter view="emails">E-Mails</Weiter>
              </Box>
              <Box titel="Reichweite" rechts={`${deZahl(d.visits)} Besuche · ${deZahl(d.page_views)} Seitenaufrufe`}>
                <Segmente vor="Herkunft der Besuche:" teile={d.sources.map((s) => ({ label: s.label, n: s.n }))} />
                {d.ai_services.length > 0 && (
                  <Tabelle kopf={["KI-Dienst", "Besuche über Links", "Abrufe für eine Person"]}
                    zeilen={d.ai_services.map((k) => [k.label, k.visits, k.fetches])} />
                )}
                {d.pages.length > 0 && (
                  <Tabelle kopf={["Seite", "Seitenaufrufe", "Ohne Konto"]}
                    zeilen={d.pages.map((p) => [seitenName(p.route), p.views, p.guest_views])} />
                )}
                <Weiter view="reichweite">Reichweite</Weiter>
              </Box>
            </div>
            <Themenseiten t={d.topic_pages} />
            <p className="text-xs leading-relaxed text-muted-foreground">
              Kontozahlen ohne Betreiber- und Testkonten. Seitenaufrufe und Besuche sind keinem Konto zugeordnet.
            </p>
          </>
        );
      }}
    </Laden>
  );
}

// ---- Qualität -------------------------------------------------------------- //

function messwert(m: Qualitaet["measurements"][number]): string | null {
  if (m.label == null || m.value == null) return null;
  if (m.is_share && m.base) return `${m.label}: ${deZahl(m.base[0])} von ${deZahl(m.base[1])}`;
  if (m.is_share) return `${m.label}: ${Math.round(m.value * 100)} %`;
  return `${m.label}: ${deZahl(m.value)}`;
}

export function QualitaetSeite() {
  const [tage, setTage] = useState(30);
  const q = useBereich<Qualitaet>("/admin/quality", tage);
  return (
    <Laden q={q} titel="Die Qualität">
      {(d) => {
        const ruhig = [
          ...(d.dead_ends === 0 ? ["Fragen ohne belegte Antwort"] : []),
          ...(d.stale_pipelines.length === 0 ? ["Benchmarks"] : []),
        ];
        return (
          <>
            <Kopf kicker={`${deZahl(d.questions)} Fragen von ${deZahl(d.accounts_asking)} Konten`} titel="Qualität" tage={tage} onTage={setTage} />
            <div className="grid items-start gap-5 @3xl:grid-cols-2">
              <Box titel="Antworten ohne Quelle" rechts="Frag den Rat">
                <p className="mt-3 flex flex-wrap items-baseline gap-2">
                  <strong className="font-display text-4xl font-extrabold tabular-nums">{deZahl(d.answers_without_source)}</strong>
                  <span className="text-sm text-muted-foreground">von {deZahl(d.questions)}</span>
                </p>
                <p className="mt-2 text-sm text-muted-foreground">{d.accounts_without_source === 1 ? "1 Konto" : `${deZahl(d.accounts_without_source)} Konten`}</p>
                <Weiter view="antworten">Antworten</Weiter>
              </Box>
              <Box titel="Benchmarks" rechts={`${d.pipelines} Pipelines`}>
                <p className="mt-3 flex flex-wrap items-baseline gap-2">
                  <strong className="font-display text-4xl font-extrabold tabular-nums">{deZahl(d.pipelines_current)}</strong>
                  <span className="text-sm text-muted-foreground">aktuell</span>
                </p>
                <Segmente teile={[
                  { label: "aktuell", n: d.pipelines_current, farbe: "bg-primary" },
                  { label: "überholt", n: d.pipelines_stale, farbe: "bg-amber-600" },
                  { label: "ungemessen", n: d.pipelines_unmeasured, farbe: "bg-muted-foreground/25" },
                ]} />
                <Weiter view="pipelines">Pipelines</Weiter>
              </Box>
            </div>

            {/* Columns, not a grid: cards drop out when empty, and a grid
                would leave their hole standing. */}
            <div className="gap-5 @3xl:columns-2 [&>*]:mb-5 [&>*]:break-inside-avoid">
              {d.dead_ends > 0 && (
                <Box titel="Fragen ohne belegte Antwort" rechts={`${deZahl(d.dead_ends)} gespeichert`}>
                  <ul className="mt-2">
                    {d.dead_ends_latest.map((s, i) => (
                      <li key={i} className="flex gap-3 border-t border-border py-2.5 text-sm first:border-0">
                        <span className="w-14 shrink-0 pt-0.5 font-mono text-xs text-muted-foreground">{tagKurz(s.created)}</span>
                        <span className="min-w-0 flex-1 break-words">„{s.question}“</span>
                      </li>
                    ))}
                  </ul>
                  <Weiter view="antworten">{d.dead_ends > d.dead_ends_latest.length ? `Alle ${deZahl(d.dead_ends)} anzeigen` : "Antworten"}</Weiter>
                </Box>
              )}
              <Box titel="Messungen" rechts={d.measurements.length === 1 ? "1 Messung" : `${d.measurements.length} Messungen`}>
                <ul className="mt-2">
                  {d.measurements.map((m) => (
                    <li key={m.key} className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 border-t border-border py-2.5 first:border-0">
                      <span className="min-w-0">
                        <span className="block text-sm font-semibold">{m.title}</span>
                        {messwert(m) && <span className="block text-sm text-muted-foreground">{messwert(m)}</span>}
                      </span>
                      {m.review_on && (
                        <span className={cn("shrink-0 rounded-full px-2.5 py-0.5 text-xs font-semibold",
                          m.due ? "border border-amber-500/40 bg-amber-500/10 text-amber-800 dark:text-amber-300" : "bg-muted text-muted-foreground")}>
                          {m.due ? "Prüfung fällig" : `Prüfung ${tagKurz(m.review_on)}`}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
                <Weiter view="wirkung">Messungen</Weiter>
              </Box>
              {d.stale_pipelines.length > 0 && (
                <Box titel="Überholte Benchmarks" rechts={d.stale_pipelines.length === 1 ? "1 Pipeline" : `${d.stale_pipelines.length} Pipelines`}>
                  <ul className="mt-2">
                    {d.stale_pipelines.map((p) => (
                      <li key={p.key} className="border-t border-border first:border-0">
                        <a href={`#pipelines?p=${p.key}`} className="flex min-h-11 items-center justify-between gap-3 py-2 text-sm font-semibold hover:text-primary">
                          {p.title}<span className="font-medium text-primary">Öffnen</span>
                        </a>
                      </li>
                    ))}
                  </ul>
                </Box>
              )}
              <Box titel="Lotti und Agenten" rechts={`${d.days} Tage`}>
                <ul className="mt-2">
                  <Zeile zahl={deZahl(d.lotti_questions)} titel="Fragen an Lotti" view="lotti"
                    detail={`Hinweis ${mal(d.lotti_nudge_shown)} gezeigt, ${mal(d.lotti_nudge_accepted)} angenommen`} />
                  <Zeile zahl={deZahl(d.agent_empty_searches)} von={deZahl(d.agent_searches)} titel="Suchanfragen ohne Treffer (Agenten)" view="mcp"
                    detail={d.agent_empty_queries.length > 0 ? d.agent_empty_queries.map((s) => `„${s}“`).join(" · ") : undefined} />
                </ul>
              </Box>
              {d.feedback_unread > 0 && (
                <Card className="px-5 py-2">
                  <ul>
                    <Zeile warn zahl={deZahl(d.feedback_unread)} titel="Ungelesene Rückmeldungen" view="feedback"
                      detail={d.feedback_last ? `Zuletzt ${tagLang(d.feedback_last)}` : undefined} />
                  </ul>
                </Card>
              )}
            </div>
            <Ruhig vor="Ohne Einträge" namen={[
              ...ruhig,
              ...(d.feedback_unread === 0 ? [`Rückmeldungen${d.feedback_last ? ` · zuletzt ${tagLang(d.feedback_last)}` : ""}`] : []),
            ]} />
          </>
        );
      }}
    </Laden>
  );
}

// ---- Inhalte --------------------------------------------------------------- //

export function InhalteSeite() {
  const q = useBereich<Inhalte>("/admin/content");
  return (
    <Laden q={q} titel="Der Bereich Inhalte">
      {(d) => {
        const pruefungen = [
          { key: "orte", n: d.place_candidates, title: "Ortskandidaten", detail: "Automatisch erkannt, ohne Katalogeintrag" },
          { key: "quiz", n: d.quiz_reported, title: "Quiz",
            detail: `${d.quiz_reported === 1 ? "1 gemeldete Frage" : `${deZahl(d.quiz_reported)} gemeldete Fragen`} · ${deZahl(d.quiz_active)} aktive Fragen` },
          { key: "viertel", n: d.district_reports_open, title: "Meldungen aus „Mein Viertel“",
            detail: d.district_reports_open === 1 ? "1 offenes Vorhaben" : `${deZahl(d.district_reports_open)} offene Vorhaben` },
        ];
        const offen = pruefungen.filter((p) => p.n > 0).sort((a, b) => b.n - a.n);
        const summe = offen.reduce((s, p) => s + p.n, 0);
        return (
          <>
            <Kopf kicker={summe === 1 ? "1 offene Prüfung" : `${deZahl(summe)} offene Prüfungen`} titel="Inhalte" />
            {offen.length > 0 && (
              <Box titel="Prüfungen" rechts="Offene zuerst">
                <ul className="mt-2">
                  {offen.map((p) => <Zeile key={p.key} warn zahl={deZahl(p.n)} titel={p.title} detail={p.detail} view={p.key} aktion="Prüfen" />)}
                </ul>
              </Box>
            )}
            <Box titel="Verwaltung" rechts="Bestand">
              <ul className="mt-2">
                <Zeile zahl={deZahl(d.aliases)} titel="Zusammengeführte Themen" detail="Ansehen oder aufheben" view="themen" aktion="Öffnen" />
                <Zeile zahl="–" titel="Neuigkeiten" detail="Versionsankündigungen versenden" view="news" aktion="Öffnen" />
              </ul>
            </Box>
            <Ruhig vor="Ohne offene Einträge" namen={pruefungen.filter((p) => p.n === 0).map((p) => p.title)} />
          </>
        );
      }}
    </Laden>
  );
}

// ---- Betrieb --------------------------------------------------------------- //

export function BetriebSeite() {
  const q = useBereich<Betrieb>("/admin/operations");
  const qc = useQueryClient();
  const ablegen = useMutation({
    mutationFn: () => api.post<ApiAntwort<"/admin/errors/resolve-older", "post">>("/admin/errors/resolve-older", {}),
    onSuccess: (r) => {
      toast.success(r.resolved === 1 ? "1 Fehlerart abgelegt" : `${r.resolved} Fehlerarten abgelegt`);
      void qc.invalidateQueries({ queryKey: ["admin"] });
    },
    onError: () => toast.error("Die Fehlerarten konnten nicht abgelegt werden"),
  });
  return (
    <Laden q={q} titel="Der Betrieb">
      {(d) => {
        const stand = new Date(`${d.generated_at}Z`);
        const kosten = d.costs.map((c) => c.cost);
        const maxI = kosten.indexOf(Math.max(...kosten));
        const usd = (v: number) => deZahl(v, 2);
        return (
          <>
            <Kopf titel="Betrieb"
              kicker={`Stand ${stand.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" })}, ${stand.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" })} Uhr`} />
            {d.findings.length > 0 && (
              <Liste titel="Auffälligkeiten" anzahl={d.findings.length}>
                {d.findings.map((f) => <Eintrag key={f.key} zahl={f.value} titel={f.title} detail={f.detail} view={f.view} />)}
              </Liste>
            )}
            <div className="gap-5 @3xl:columns-2 [&>*]:mb-5 [&>*]:break-inside-avoid">
              {d.costs.length > 0 && (
                <Box titel="Modellkosten je Tag" rechts={`${d.costs.length} Tage · US-Dollar`}>
                  <Saeulen werte={kosten} namen={d.costs.map((c) => tagKurz(c.date))} titel="Modellkosten je Tag in US-Dollar"
                    format={usd} zeigen={(i) => i === maxI || i === kosten.length - 1} />
                  <Achse links={tagKurz(d.costs[0].date)} mitte="Kosten je Tag" rechts={tagKurz(d.costs[d.costs.length - 1].date)} />
                  <Weiter view="llm">Modellkosten</Weiter>
                </Box>
              )}
              {d.errors_open > 0 && (
                <Box titel="Fehlerarten" rechts={`${deZahl(d.errors_open)} offen`}>
                  <ul className="mt-2">
                    {d.errors_recent.slice(0, 5).map((f) => (
                      <li key={f.id} className="border-t border-border first:border-0">
                        <a href="#fehler" className="flex gap-3 py-2.5 text-sm hover:text-primary">
                          <span className="w-14 shrink-0 pt-0.5 font-mono text-xs text-muted-foreground">{tagKurz(f.last_seen)}</span>
                          <span className="min-w-0 flex-1">
                            <span className="block break-words font-semibold">{f.exc_type}</span>
                            <span className="block break-words text-muted-foreground">
                              {f.source === "browser" ? "Browser" : "Server"} · {seitenName(f.route)} · {mal(f.count)}
                            </span>
                          </span>
                        </a>
                      </li>
                    ))}
                    {d.errors_recent.length > 5 && (
                      <li className="border-t border-border py-2.5 text-sm text-muted-foreground">
                        {d.errors_recent.length - 5} weitere aus den letzten {d.errors_older_days} Tagen
                      </li>
                    )}
                    {d.errors_older > 0 && (
                      <li className="flex items-center gap-4 border-t border-border py-3 first:border-0">
                        <span className="min-w-14 shrink-0 rounded-lg bg-muted px-1.5 py-1 text-center font-display text-base font-bold tabular-nums text-muted-foreground">{deZahl(d.errors_older)}</span>
                        <span className="min-w-0 flex-1 text-sm">
                          <span className="block font-semibold">Ältere Fehlerarten</span>
                          <span className="block text-muted-foreground">Seit über {d.errors_older_days} Tagen ohne Vorkommen</span>
                        </span>
                        <Button variant="secondary" size="sm" disabled={ablegen.isPending} onClick={() => ablegen.mutate()}>
                          {ablegen.isPending ? "Legt ab…" : "Ablegen"}
                        </Button>
                      </li>
                    )}
                  </ul>
                  <Weiter view="fehler">Fehler</Weiter>
                </Box>
              )}
              {d.crawler_requests > 0 && (
                <Box titel="Maschinelle Abrufe" rechts={`${deZahl(d.crawler_requests)} in 30 Tagen`}>
                  <Tabelle kopf={["Dienst", "Abrufe"]} zeilen={d.crawlers.map((c) => [c.label, c.n])} />
                  <Weiter view="reichweite">Reichweite</Weiter>
                </Box>
              )}
            </div>
            <Ruhig vor="Unauffällig" namen={d.quiet} />
          </>
        );
      }}
    </Laden>
  );
}
