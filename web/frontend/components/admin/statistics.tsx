"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown } from "lucide-react";
import { api } from "@/lib/api";
import type { ApiAntwort } from "@/lib/vertrag";
import { Card, CardListSkeleton, ChartSkeleton, ErrorState, formatDate } from "@/components/ui";
import { StatKicker } from "@/components/admin-charts";
import { AdminVerlauf } from "@/components/grafik/admin-verlauf";
import { Mascot } from "@/components/mascot";
import { cn } from "@/lib/utils";
import { AntwortText } from "@/components/qa-bausteine";
import { clientFarbe, clientLabel } from "@/lib/clients";
import { KohortenSection } from "./cohorts";
import { AbschnittKopf, Basis, KennzahlCard, Veraenderung } from "./primitives";

export type AdminGrowth = ApiAntwort<"/admin/stats/growth">;
export type AdminKohorten = ApiAntwort<"/admin/stats/cohorts">;
type AdminSackgasse = ApiAntwort<"/admin/stats/dead-ends">[number];
type AdminDaumenRunter = ApiAntwort<"/admin/stats/thumbs-down">[number];
export type AdminEreignisse = ApiAntwort<"/admin/stats/events">;
export type AdminSeitenaufrufe = ApiAntwort<"/admin/stats/page-views">;
type AdminHerkunft = ApiAntwort<"/admin/stats/traffic">;
export type AdminAnmeldungen = ApiAntwort<"/admin/stats/signups">;

const GROWTH_RANGES: [string, string][] = [["30d", "30 Tage"], ["90d", "90 Tage"], ["12m", "12 Monate"], ["all", "Maximal"]];

/** „App oder Web?" — zwei Balken nebeneinander.
 *
 *  Links die NUTZUNG der letzten 30 Tage, rechts der ANMELDEWEG des gesamten
 *  Bestands. Die beiden zu trennen ist der Punkt: Wer sich im Browser
 *  registriert und danach nur noch die App öffnet, taucht links als App und
 *  rechts als Web auf — genau die Differenz, die man sehen will.
 *
 *  Bei der Nutzung zählen KONTEN, nicht Zugriffe: Ein einzelnes vielbenutztes
 *  Gerät soll nicht wie eine Plattform mit vielen Leuten aussehen.
 */
export function ClientCard({ clients, both, signup, iosRelease }: {
  clients: AdminGrowth["clients"];
  both: number;
  signup: AdminGrowth["signup_clients"];
  iosRelease?: "internal" | "public";
}) {
  // `unknown` fliegt raus: ungemessen ist keine Plattform. Es steht statt-
  // dessen als Fußnote unter dem Anmeldeweg, damit die Summe erklärbar bleibt.
  const nutzung = clients.filter((c) => c.users > 0);
  const wege = signup.filter((c) => c.client !== "unknown" && c.n > 0);
  const ungemessen = signup.find((c) => c.client === "unknown")?.n ?? 0;

  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      <Card className="p-4">
        <div className="flex items-baseline justify-between">
          <StatKicker>Womit genutzt</StatKicker>
          <span className="text-sm text-muted-foreground">30 Tage · Konten</span>
        </div>
        <ClientBalken werte={nutzung.map((c) => ({ client: c.client, n: c.users }))}
          leer="Noch nichts gemessen." />
        {/* Ohne diese Zeile liest sich der Balken so, als benutzte jede:r genau
            eins. Jedes Konto steht dort unter seinem meistgenutzten Client —
            wie viele überhaupt wechseln, sagt erst die Zahl hier. */}
        {both > 0 && (
          <p className="mt-2.5 text-sm text-muted-foreground">
            Jedes Konto zählt einmal, unter dem Weg, den es am häufigsten
            nimmt. {both === 1 ? "Ein Konto nutzt" : `${both} Konten nutzen`} beides.
          </p>
        )}
        {iosRelease === "internal" && (
          <p className="mt-2 text-sm text-muted-foreground">
            Die iOS-App ist noch nicht im App Store veröffentlicht (nur intern / TestFlight).
          </p>
        )}
      </Card>
      <Card className="p-4">
        <div className="flex items-baseline justify-between">
          <StatKicker>Womit registriert</StatKicker>
          <span className="text-sm text-muted-foreground">gesamter Bestand</span>
        </div>
        <ClientBalken werte={wege} leer="Noch kein Konto seit Einführung der Messung." />
        {ungemessen > 0 && (
          <p className="mt-2.5 text-sm text-muted-foreground">
            Dazu {ungemessen.toLocaleString("de-DE")} {ungemessen === 1 ? "Konto" : "Konten"} von vor
            der Messung (09/2026) — deren Anmeldeweg wurde nie festgehalten.
          </p>
        )}
      </Card>
    </div>
  );
}

/** Ein waagerechter Anteilsbalken plus Legende. Web trägt das Primär-, alles
 *  Native das Signalblau — dieselbe Zuordnung wie im Nutzer-Detail. */
function ClientBalken({ werte, leer }: { werte: { client: string; n: number }[]; leer: string }) {
  const gesamt = werte.reduce((s, w) => s + w.n, 0);
  if (!gesamt) return <p className="mt-3 text-sm text-muted-foreground">{leer}</p>;
  const sortiert = werte.slice().sort((a, b) => b.n - a.n);
  return (
    <>
      <div className="mt-3 flex h-2.5 overflow-hidden rounded-full bg-muted">
        {sortiert.map((w) => (
          <span key={w.client} title={`${clientLabel(w.client)}: ${w.n}`}
            className={cn("h-full", clientFarbe(w.client))}
            style={{ width: `${(w.n / gesamt) * 100}%` }} />
        ))}
      </div>
      <div className="mt-3 flex flex-col gap-1.5">
        {sortiert.map((w) => (
          <div key={w.client} className="flex items-baseline justify-between gap-2">
            <span className="inline-flex items-center gap-2 text-sm text-foreground">
              <span className={cn("h-2 w-2 shrink-0 rounded-full", clientFarbe(w.client))} />
              {clientLabel(w.client)}
            </span>
            <span className="text-sm text-muted-foreground">
              <span className="font-display text-base font-bold tabular-nums text-foreground">
                {Math.round((w.n / gesamt) * 100)} %
              </span>{" "}
              <span className="tabular-nums">({w.n.toLocaleString("de-DE")})</span>
            </span>
          </div>
        ))}
      </div>
    </>
  );
}

function GrowthCard({ kicker, total, delta, series, days }: { kicker: string; total: number; delta: number; series: number[]; days: string[] }) {
  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <StatKicker>{kicker}</StatKicker>
          <p className="mt-1.5 font-display text-[28px] font-extrabold leading-none tracking-tight tabular-nums text-foreground">{total.toLocaleString("de-DE")}</p>
        </div>
        <span className="text-sm text-muted-foreground">+{delta} im Zeitraum</span>
      </div>
      <AdminVerlauf values={series} days={days} label={kicker} mode="line" height={160} />
    </Card>
  );
}

/** Scraper-Ampel: Läufe um 8 und 14 Uhr, also sind bis zu ~18 h Abstand normal.
 *  Grün bis 26 h, danach ist mindestens ein Lauf ausgefallen. */
/** Lesbare Namen für die Seitenmuster — der Pfad bleibt als Zweitzeile stehen,
 *  weil er die Wahrheit ist; der Name ist die Übersetzung. Die vier Reiter der
 *  Ratsinfo-Seite tragen ihren Bereich, sonst sähen sie aus wie vier Seiten. */
const SEITEN_NAMEN: Record<string, string> = {
  "/": "Startseite", "/login": "Anmelden", "/register": "Registrieren", "/forgot-password": "Passwort vergessen",
  "/reset-password": "Passwort zurücksetzen", "/verify-email": "E-Mail bestätigen", "/abmelden": "E-Mails abbestellen", "/folgen": "Verfolgen bestätigen", "/hilfe": "Hilfe",
  "/impressum": "Impressum", "/datenschutz": "Datenschutz", "/barrierefreiheit": "Barrierefreiheit",
  "/changelog": "Changelog", "/g": "Geteilte Antwort", "/kommunalwahl": "Kommunalwahl", "/wahlabend": "Wahlabend",
  "/council": "Ratsinfo", "/council?tab=decisions": "Ratsinfo · Suche", "/council?tab=sessions": "Ratsinfo · Sitzungen",
  "/council?tab=themen": "Ratsinfo · Themen", "/council?tab=analysis": "Ratsinfo · Analyse",
  "/council/decision": "Beschluss-Seite", "/council/sitzung": "Sitzungs-Seite", "/council/thema": "Themen-Seite",
  "/council/person": "Personen-Seite", "/council/ort": "Orts-Seite", "/council/ideen": "Ideen",
  "/dashboard": "Heute", "/fragen": "Fragen", "/karte": "Stadtkarte", "/viertel": "Mein Viertel",
  "/topics": "Meine Themen", "/topics/vorgaenge": "Verfolgte Vorgänge", "/abos": "Abos", "/bookmarks": "Merkliste", "/quiz": "Quiz", "/quiz/stats": "Quiz-Statistik",
  "/account": "Konto", "/admin": "Admin", "/haushalt": "Haushalt", "/andere": "Sonstiges",
};
export function seitenName(route: string): string {
  if (SEITEN_NAMEN[route]) return SEITEN_NAMEN[route];
  if (route.startsWith("/haushalt/")) return "Haushalt · " + route.slice("/haushalt/".length);
  if (route.startsWith("/kommunalwahl/")) return "Kommunalwahl · " + route.slice("/kommunalwahl/".length).replace("/{slug}", "");
  return route;
}

/** Zwei Anteile als EIN Balken — ergibt zusammen immer die ganze Breite. */
function AnteilBalken({ teile }: { teile: { label: string; n: number; ton: string }[] }) {
  const summe = Math.max(1, teile.reduce((a, t) => a + t.n, 0));
  return (
    <div>
      <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-muted" aria-hidden>
        {teile.map((t) => <span key={t.label} className={t.ton} style={{ width: `${(t.n / summe) * 100}%` }} />)}
      </div>
      <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1">
        {teile.map((t) => (
          <span key={t.label} className="inline-flex items-center gap-1.5 text-sm text-muted-foreground">
            <span className={cn("h-2 w-2 rounded-full", t.ton)} />
            {t.label} <span className="font-mono tabular-nums text-foreground">{Math.round((t.n / summe) * 100)} %</span>
          </span>
        ))}
      </div>
    </div>
  );
}

/** Anonyme Seitenaufrufe — die Nutzung, die vorher gar nicht sichtbar war.
 *
 *  Die Ansicht sagt bewusst „Aufrufe" und „Besuche", nie „Besucher": Ohne
 *  Wiedererkennung gibt es keine eindeutigen Personen, und eine Zahl, die so
 *  tut, wäre gelogen. Ein „Besuch" ist der erste Aufruf in einem Browser-Tab.
 */
function SeitenaufrufeSection() {
  const { data, isPending, isError, refetch, isFetching } = useQuery({
    queryKey: ["admin", "page-views"],
    queryFn: () => api.get<AdminSeitenaufrufe>("/admin/stats/page-views?days=30"),
  });

  if (isPending) return <div className="pt-2"><ChartSkeleton /></div>;
  if (isError || !data) {
    return (
      <div className="pt-2">
        <ErrorState title="Die Seitenaufrufe konnten nicht geladen werden" onRetry={() => void refetch()} busy={isFetching} />
      </div>
    );
  }

  if (data.total + data.single_page_direct === 0) {
    return (
      <div className="@container space-y-3 pt-2">
        <AbschnittKopf titel="Seitenaufrufe" rechts="anonym · ohne Kennung" />
        <Card className="flex flex-wrap items-center gap-4 p-4">
          <Mascot pose="search" className="h-14 w-14 shrink-0" />
          <p className="text-sm text-muted-foreground">
            Noch nichts gezählt. Die Zählung läuft ab dem Deploy dieser Version — vorher
            aufgerufene Seiten lassen sich nicht nachtragen.
          </p>
        </Card>
      </div>
    );
  }

  const angemeldet = data.total - data.anonymous;
  const spitze = data.pages[0]?.n ?? 1;
  // The list of pages still contains the automatic views, so its shares do too.
  const alleAufrufe = data.total + data.single_page_direct;

  return (
    <div className="@container space-y-3 pt-2">
      <AbschnittKopf titel="Seitenaufrufe" rechts={`${data.days} Tage · anonym, ohne Kennung`}>
        Ein „Besuch" ist der erste Aufruf in einem Browser-Tab. Wiedererkennung gibt es nicht — deshalb steht hier nirgends eine Zahl von Besucher*innen.
      </AbschnittKopf>

      <div className="grid grid-cols-1 items-start gap-3 @3xl:grid-cols-[1.5fr_1fr]">
        <Card className="p-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <StatKicker>Aufrufe je Tag</StatKicker>
              <div className="mt-1.5 flex items-end gap-2">
                <p className="font-display text-[28px] font-extrabold leading-none tracking-tight tabular-nums text-foreground">{data.total.toLocaleString("de-DE")}</p>
                <Veraenderung jetzt={data.total} vorher={data.previous_total} />
              </div>
            </div>
            <div className="text-right">
              <StatKicker>Besuche</StatKicker>
              <div className="mt-1.5 flex items-end justify-end gap-2">
                <p className="font-display text-[22px] font-extrabold leading-none tracking-tight tabular-nums text-foreground">{data.sessions.toLocaleString("de-DE")}</p>
                <Veraenderung jetzt={data.sessions} vorher={data.previous_sessions} klein />
              </div>
            </div>
          </div>
          <AdminVerlauf values={data.series.map((d) => d.n)} days={data.series.map((d) => d.day)} label="Aufrufe" extras={[{ label: "Besuche", values: data.series.map((d) => d.sessions) }]} />
          {data.single_page_direct > 0 && (
            <p className="mt-3 text-sm leading-snug text-muted-foreground">
              Dazu {data.single_page_direct.toLocaleString("de-DE")} vermutlich automatische Aufrufe (eine Seite, ohne Verweis, ohne Konto). Gezählt seit 19.12.2026.
            </p>
          )}
        </Card>
        <Card className="flex flex-col gap-4 p-4">
          <div>
            <StatKicker>Angemeldet oder nicht</StatKicker>
            <div className="mt-2.5">
              <AnteilBalken teile={[
                { label: "ohne Anmeldung", n: data.anonymous, ton: "bg-primary/30" },
                { label: "angemeldet", n: angemeldet, ton: "bg-primary" },
              ]} />
            </div>
          </div>
          {data.clients.length > 1 && (
            <div>
              <StatKicker>Womit</StatKicker>
              <div className="mt-2.5">
                <AnteilBalken teile={data.clients.map((c, i) => ({
                  label: clientLabel(c.client), n: c.n, ton: i === 0 ? "bg-primary" : i === 1 ? "bg-signal/70" : "bg-primary/30",
                }))} />
              </div>
            </div>
          )}
        </Card>
      </div>

      <Card className="p-4">
        <div className="flex items-baseline justify-between">
          <StatKicker>Meistgesehene Seiten</StatKicker>
          <span className="font-mono text-xs text-muted-foreground">Aufrufe · Anteil</span>
        </div>
        <div className="mt-3.5 flex flex-col gap-2">
          {data.pages.map((seite) => (
            <div key={seite.route} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 @3xl:grid-cols-[13rem_minmax(0,1fr)_7rem]">
              <div className="min-w-0">
                <p className="text-sm text-foreground">{seitenName(seite.route)}</p>
                <p className="truncate font-mono text-xs text-muted-foreground">{seite.route}</p>
              </div>
              <div className="hidden h-2.5 overflow-hidden rounded-full bg-muted @3xl:block" aria-hidden>
                <div className="h-full rounded-full bg-primary" style={{ width: `${Math.max(2, Math.round((seite.n / spitze) * 100))}%` }} />
              </div>
              <span className="whitespace-nowrap text-right text-sm tabular-nums">
                <span className="font-semibold text-foreground">{seite.n.toLocaleString("de-DE")}</span>
                <span className="font-mono text-xs text-muted-foreground"> · {Math.round((seite.n / alleAufrufe) * 100)} %</span>
              </span>
            </div>
          ))}
        </div>
        <p className="mt-3 text-sm leading-snug text-muted-foreground">
          Detailseiten tragen ihre Kennung in der Query, und die wird nicht gemeldet —
          „Beschluss-Seite" heißt also „irgendein Beschluss", nie welcher.
          {data.single_page_direct > 0 && " Vermutlich automatische Aufrufe sind in dieser Liste enthalten."}
        </p>
      </Card>
    </div>
  );
}

/** Eine Zeile „Name · Balken · Zahl" wie bei den meistgesehenen Seiten. */
function AnteilZeile({ titel, unter, n, spitze, summe }: {
  titel: string; unter?: string; n: number; spitze: number; summe: number;
}) {
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 @3xl:grid-cols-[minmax(0,1fr)_7rem_6.5rem]">
      <div className="min-w-0">
        <p className="truncate text-sm text-foreground">{titel}</p>
        {unter && <p className="truncate font-mono text-xs text-muted-foreground">{unter}</p>}
      </div>
      <div className="hidden h-2.5 overflow-hidden rounded-full bg-muted @3xl:block" aria-hidden>
        <div className="h-full rounded-full bg-primary" style={{ width: `${Math.max(2, Math.round((n / Math.max(1, spitze)) * 100))}%` }} />
      </div>
      <span className="whitespace-nowrap text-right text-sm tabular-nums">
        <span className="font-semibold text-foreground">{n.toLocaleString("de-DE")}</span>
        <span className="font-mono text-xs text-muted-foreground"> · {Math.round((n / Math.max(1, summe)) * 100)} %</span>
      </span>
    </div>
  );
}

/** Woher Besuche kommen und welche Crawler lesen — beides nur als Kategorie
 *  (`kern/traffic.py`). Die Frage dahinter: Finden Suchmaschinen und
 *  KI-Dienste Ratslotse, und schicken sie Leute vorbei? */
function HerkunftSection() {
  const { data, isPending, isError, refetch, isFetching } = useQuery({
    queryKey: ["admin", "traffic"],
    queryFn: () => api.get<AdminHerkunft>("/admin/stats/traffic?days=30"),
  });

  if (isPending) return <div className="pt-2"><ChartSkeleton /></div>;
  if (isError || !data) {
    return (
      <div className="pt-2">
        <ErrorState title="Herkunft und Crawler konnten nicht geladen werden" onRetry={() => void refetch()} busy={isFetching} />
      </div>
    );
  }

  const spitzeQuelle = data.sources[0]?.n ?? 1;
  const spitzeBot = data.bots[0]?.n ?? 1;
  const netze = data.networks;

  return (
    <div className="@container space-y-3 pt-2">
      <AbschnittKopf titel="Herkunft und Crawler" rechts={`${data.days} Tage · nur Kategorien`} />
      <div className="grid grid-cols-1 items-start gap-3 @3xl:grid-cols-2">
        <div className="space-y-3">
          <Card className="p-4">
            <div className="flex items-baseline justify-between">
              <StatKicker>Woher Besuche kommen</StatKicker>
              <span className="font-mono text-xs text-muted-foreground">{data.visits.toLocaleString("de-DE")} Besuche</span>
            </div>
            {data.sources.length === 0 ? (
              <p className="mt-3 text-sm text-muted-foreground">Noch nichts gezählt.</p>
            ) : (
              <div className="mt-3.5 flex flex-col gap-2">
                {data.sources.map((q) => (
                  <AnteilZeile key={q.source} titel={q.label} n={q.n} spitze={spitzeQuelle} summe={data.visits} />
                ))}
              </div>
            )}
            {data.single_page_direct > 0 && (
              <p className="mt-3 text-sm leading-snug text-muted-foreground">
                Dazu {data.single_page_direct.toLocaleString("de-DE")} vermutlich automatische Besuche (eine Seite, ohne Verweis, ohne Konto).
              </p>
            )}
          </Card>
          <Card className="p-4">
            <div className="flex items-baseline justify-between gap-3">
              <StatKicker>Netze der Besuche ohne Verweis</StatKicker>
              <span className="font-mono text-xs text-muted-foreground">{netze.visits.toLocaleString("de-DE")} Besuche</span>
            </div>
            {netze.networks.length === 0 ? (
              <p className="mt-3 text-sm text-muted-foreground">Noch nichts gezählt.</p>
            ) : (
              <>
                <div className="mt-3.5 flex flex-col gap-2">
                  {netze.networks.map((z) => (
                    <AnteilZeile key={`${z.kind}-${z.network ?? ""}`} n={z.n} spitze={netze.networks[0].n} summe={netze.visits}
                      titel={z.network ?? (z.kind === "unknown" ? "Netz unbekannt" : "Kleinere Netze")}
                      unter={[...(z.kind === "unknown" ? [] : [z.kind_label]),
                        ...z.browsers.slice(0, 3).map((b) => `${b.label} ${b.n.toLocaleString("de-DE")}`)].join(" · ")} />
                  ))}
                </div>
                <p className="mt-3 text-sm leading-snug text-muted-foreground">
                  Nur Besuche ohne Konto{netze.since && `, gezählt seit ${netze.since.slice(8, 10)}.${netze.since.slice(5, 7)}.${netze.since.slice(0, 4)}`}. Netze mit weniger als {netze.min_visits} Besuchen am Tag stehen unter „Kleinere Netze“.
                </p>
              </>
            )}
          </Card>
        </div>
        <Card className="p-4">
          <div className="flex items-baseline justify-between">
            <StatKicker>Crawler und KI-Agenten</StatKicker>
            <span className="font-mono text-xs text-muted-foreground">{data.bot_requests.toLocaleString("de-DE")} Abrufe</span>
          </div>
          {data.bots.length === 0 ? (
            <p className="mt-3 text-sm text-muted-foreground">Noch nichts gezählt.</p>
          ) : (
            <>
              {data.bot_series.length > 1 && (
                <AdminVerlauf values={data.bot_series.map((d) => d.n)} days={data.bot_series.map((d) => d.day)}
                  label="Abrufe" extras={[{ label: "davon KI", values: data.bot_series.map((d) => d.ai) }]} />
              )}
              <div className="mt-3.5 flex flex-col gap-2">
                {data.bots.map((b) => (
                  <AnteilZeile key={b.bot} titel={b.label} n={b.n} spitze={spitzeBot} summe={data.bot_requests}
                    unter={[b.group_label, ...b.pages.slice(0, 3).map((s) => `${s.label} ${s.n.toLocaleString("de-DE")}`)].join(" · ")} />
                ))}
              </div>
            </>
          )}
        </Card>
      </div>
    </div>
  );
}

/** Warum eine Registrierung abgewiesen wurde — nur für die Anzeige.
 *  Die Werte selbst bleiben englisch (kern.store.SIGNUP_REJECTION_REASONS). */
const ABWEISUNG_LABEL: Record<string, string> = {
  rate_limit: "Bremse",
  disposable_email: "Wegwerf-Adresse",
  duplicate_email: "Adresse schon vergeben",
};

/** Neue Konten — und wer es versucht hat, ohne durchzukommen.
 *
 *  Warum beides in einem Bild: Die FYI-Mail an die Admins geht erst raus, wenn
 *  jemand seine Adresse BESTÄTIGT hat. Ein Skript, das Konten anlegt und nie
 *  einen Link klickt, löst keine einzige Mail aus — und wer an der Bremse oder
 *  am Wegwerf-Riegel abprallt, hinterließ bis 09/2026 gar keine Spur. „Es hat
 *  niemand versucht" war damit von „es haben 500 versucht" nicht zu
 *  unterscheiden.
 *
 *  Die Abweisungen tragen weder Adresse noch Domain noch Netzadresse — nur
 *  Tag, Grund und Anzahl. Wer einen Einzelfall braucht, findet die Domain im
 *  Server-Log.
 */
function AnmeldungenSection() {
  const { data, isPending, isError, refetch, isFetching } = useQuery({
    queryKey: ["admin", "signups"],
    queryFn: () => api.get<AdminAnmeldungen>("/admin/stats/signups?days=30"),
  });

  if (isPending) return <div className="pt-2"><ChartSkeleton /></div>;
  if (isError || !data) {
    return (
      <div className="pt-2">
        <ErrorState title="Die Registrierungen konnten nicht geladen werden" onRetry={() => void refetch()} busy={isFetching} />
      </div>
    );
  }

  const unbestaetigt = data.created - data.verified;
  const abgewiesen = data.reasons.filter((r) => r.n > 0);

  return (
    <div className="@container space-y-3 pt-2">
      <AbschnittKopf titel="Registrierungen" rechts={`${data.days} Tage`}>
        Abgewiesene Versuche tragen nur Tag, Grund und Anzahl — keine Adresse, keine Domain, keine Netzadresse. Der tägliche Herzschlag meldet sich per E-Mail, sobald hier ungewöhnlich viel zusammenkommt.
      </AbschnittKopf>

      <div className="grid grid-cols-1 items-start gap-3 @3xl:grid-cols-[1.5fr_1fr]">
        <Card className="p-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <StatKicker>Neue Konten</StatKicker>
              <p className="mt-1.5 font-display text-[28px] font-extrabold leading-none tracking-tight tabular-nums text-foreground">
                {data.created.toLocaleString("de-DE")}
              </p>
            </div>
            <div className="text-right">
              <StatKicker>Adresse bestätigt</StatKicker>
              <p className="mt-1.5 font-display text-[22px] font-extrabold leading-none tracking-tight tabular-nums text-foreground">
                {data.verified.toLocaleString("de-DE")}
                {unbestaetigt > 0 && (
                  <span className="ml-1.5 font-mono text-xs font-normal text-muted-foreground">
                    · {unbestaetigt.toLocaleString("de-DE")} offen
                  </span>
                )}
              </p>
            </div>
          </div>
          <p className="mt-3 text-sm text-muted-foreground">Anmeldetag der Konten. Die Bestätigung zeigt den heutigen Stand, nicht den Stand am Anmeldetag.</p>
          <AdminVerlauf values={data.series.map((d) => d.created)} days={data.series.map((d) => d.day)} label="neue Konten" extras={[{ label: "davon bestätigt", values: data.series.map((d) => d.verified) }, { label: "Versuche abgewiesen", values: data.series.map((d) => d.rejected) }]} />
        </Card>

        <Card className="flex flex-col gap-4 p-4">
          <div>
            <StatKicker>Abgewiesen</StatKicker>
            <p className="mt-1.5 font-display text-[22px] font-extrabold leading-none tracking-tight tabular-nums text-foreground">
              {data.rejected.toLocaleString("de-DE")}
            </p>
          </div>
          {abgewiesen.length > 0 ? (
            <>
              <div>
                <StatKicker>Woran</StatKicker>
                <div className="mt-2.5">
                  <AnteilBalken teile={abgewiesen.map((r, i) => ({
                    label: ABWEISUNG_LABEL[r.reason] ?? r.reason,
                    n: r.n,
                    ton: i === 0 ? "bg-signal/70" : i === 1 ? "bg-primary" : "bg-primary/30",
                  }))} />
                </div>
              </div>
              <p className="mt-auto text-sm leading-snug text-muted-foreground">
                „Adresse schon vergeben“ ist meist harmlos — wer sein Konto vergessen hat,
                landet dort genauso. Nur die beiden anderen lösen eine Mail aus.
              </p>
            </>
          ) : (
            <p className="text-sm leading-snug text-muted-foreground">
              Niemand ist an der Bremse oder am Wegwerf-Riegel hängengeblieben. Gezählt
              wird ab dem Deploy dieser Version; frühere Versuche lassen sich nicht
              nachtragen.
            </p>
          )}
        </Card>
      </div>
    </div>
  );
}

/** Welche Handlungen wie oft vorkommen — und die zwei Anteile dahinter.
 *
 *  Neben jeder Zahl steht, aus wie vielen KONTEN sie stammt, und wie sie sich
 *  gegen die Spanne davor bewegt hat. Das ist der Unterschied zwischen
 *  „hundert Fragen" und „hundert Fragen von einer Person, halb so viele wie
 *  im Monat davor".
 */
function EreignisSection({ qualityOnly = false }: { qualityOnly?: boolean }) {
  const [sort, setSort] = useState("users");
  const { data, isPending, isError, refetch, isFetching } = useQuery({
    queryKey: ["admin", "events"],
    queryFn: () => api.get<AdminEreignisse>("/admin/stats/events?days=30"),
  });

  if (isPending) return <div className="pt-2"><ChartSkeleton /></div>;
  if (isError || !data) {
    return (
      <div className="pt-2">
        <ErrorState title="Die Ereignisse konnten nicht geladen werden" onRetry={() => void refetch()} busy={isFetching} />
      </div>
    );
  }

  const zugriffe = data.events.find((e) => e.key === "session");
  const fragen = data.events.find((e) => e.key === "ai_question");
  const zeilen = data.events.filter((e) => e.key !== "session").sort((a, b) => sort === "users" ? b.users - a.users || b.n - a.n : b.n - a.n);
  const spitze = Math.max(1, ...zeilen.map((e) => sort === "users" ? e.users : e.n));
  const chipN = data.events.find((e) => e.key === "ai_question_chip")?.n ?? 0;
  const leerN = data.events.find((e) => e.key === "ai_answer_empty")?.n ?? 0;

  return (
    <div className="@container space-y-3 pt-2">
      <AbschnittKopf titel={qualityOnly ? "Fragen und Quellen" : "Welche Funktionen werden genutzt?"}
        rechts={zugriffe ? `${zugriffe.n.toLocaleString("de-DE")} Zugriffe · ${zugriffe.users} Konten · ${data.days} Tage` : `${data.days} Tage`}>
        Jede Zeile mit Konten-Zahl und Veränderung gegen die {data.days} Tage davor.
      </AbschnittKopf>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Card className="p-3.5">
          <StatKicker>Fragen aus einem Vorschlag</StatKicker>
          <div className="mt-1.5 flex items-end justify-between gap-2">
            <p className={cn("font-display text-[28px] font-extrabold leading-none tracking-tight tabular-nums", data.chip_share == null ? "text-muted-foreground" : "text-foreground")}>
              {data.chip_share == null ? "–" : `${Math.round(data.chip_share * 100)} %`}
            </p>
            <Veraenderung jetzt={data.chip_share} vorher={data.previous_chip_share} prozent neutral />
          </div>
          <div className="mt-2 flex flex-wrap items-baseline justify-between gap-x-2">
            <span className="text-sm text-muted-foreground">{data.chip_share == null ? "noch keine Fragen im Zeitraum" : "der Rest wurde ins Feld getippt"}</span>
            {fragen && data.chip_share != null && <Basis n={chipN} von={fragen.n} was="Fragen" />}
          </div>
        </Card>
        <Card className="p-3.5">
          <StatKicker>Antworten ohne Quelle</StatKicker>
          <div className="mt-1.5 flex items-end justify-between gap-2">
            <p className={cn("font-display text-[28px] font-extrabold leading-none tracking-tight tabular-nums", data.empty_share == null ? "text-muted-foreground" : "text-foreground")}>
              {data.empty_share == null ? "–" : `${Math.round(data.empty_share * 100)} %`}
            </p>
            <Veraenderung jetzt={data.empty_share} vorher={data.previous_empty_share} prozent invers />
          </div>
          <div className="mt-2 flex flex-wrap items-baseline justify-between gap-x-2">
            <span className="text-sm text-muted-foreground">{data.empty_share == null ? "noch keine Fragen im Zeitraum" : "jede davon ist eine Sackgasse"}</span>
            {fragen && data.empty_share != null && <Basis n={leerN} von={fragen.n} was="Antworten" />}
          </div>
        </Card>
      </div>

      {!qualityOnly && <Card className="p-4">
        <label className="mb-4 flex flex-wrap items-center gap-2 text-sm">Sortieren nach<select value={sort} onChange={(e) => setSort(e.target.value)} className="min-h-11 min-w-0 max-w-full rounded-lg border border-border bg-card px-3"><option value="users">Anzahl der Konten</option><option value="n">Anzahl der Aktionen</option></select></label>
        <div role="list" aria-label="Genutzte Funktionen" className="flex flex-col gap-2">
          {zeilen.map((e) => (
            <div role="listitem" key={e.key} className="grid grid-cols-1 items-center gap-x-3 gap-y-1 border-b border-border py-2 last:border-0 @3xl:grid-cols-[15rem_minmax(0,1fr)_13rem]">
              <span className={cn("flex flex-wrap items-center gap-1.5 text-sm", e.n === 0 ? "text-muted-foreground" : "text-foreground")}>
                <span>{e.label}</span>
                {e.feature_active === false && (
                  <span className="inline-flex min-h-6 items-center rounded-full border border-border bg-muted px-2 py-0.5 text-xs font-medium text-muted-foreground">
                    aus · nur Dev
                  </span>
                )}
              </span>
              <div className="hidden h-2.5 overflow-hidden rounded-full bg-muted @3xl:block" aria-hidden>
                <div className={cn("h-full rounded-full", e.n === 0 ? "bg-transparent" : "bg-primary")} style={{ width: `${Math.min(100, Math.round(((sort === "users" ? e.users : e.n) / spitze) * 100))}%` }} />
              </div>
              <div className="flex min-w-0 flex-col items-start gap-1 tabular-nums @3xl:items-end">
                <p className="text-sm">
                  <span className={cn("font-semibold", e.n === 0 ? "text-muted-foreground" : "text-foreground")}>{e.n.toLocaleString("de-DE")}</span>
                  <span className="text-muted-foreground"> {e.n === 1 ? "Aktion" : "Aktionen"}</span>
                  <span className="font-mono text-xs text-muted-foreground"> · {e.users} {e.users === 1 ? "Konto" : "Konten"}</span>
                </p>
                <p className="flex items-center gap-1.5 text-xs">
                  <span className="text-muted-foreground">davor</span>
                  <Veraenderung jetzt={e.n} vorher={e.previous} invers={e.key === "ai_answer_empty" || e.key === "ai_question_unclear"}
                    neutral={e.key === "ai_question_chip"} klein />
                </p>
              </div>
            </div>
          ))}
        </div>
        <p className="mt-3 text-sm leading-snug text-muted-foreground">
          Zuerst stehen die Aktionen, dann die Zahl der Konten. Der farbige Chip
          zeigt die Veränderung gegenüber den {data.days} Tagen davor.
        </p>
      </Card>}
      {!qualityOnly && data.rollout && <RolloutCard rollout={data.rollout} />}
    </div>
  );
}

/** Freischaltungsstand unveröffentlichter oder schaltergesteuerter Bereiche.
 *  Macht direkt neben den Nutzungszahlen sichtbar, warum z. B. Notizen,
 *  Passkeys oder die iOS-App auf Prod (noch) bei 0 liegen. */
function RolloutCard({ rollout }: { rollout: NonNullable<AdminEreignisse["rollout"]> }) {
  const unveroeffentlicht = rollout.areas.filter((a) => a.state !== "live").length;
  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <StatKicker>Freischaltungsstand</StatKicker>
          <p className="mt-1 text-sm text-muted-foreground">
            Bereiche mit Status „nur Dev“ oder „intern“ sind noch nicht allgemein veröffentlicht — eine 0 in den Zahlen ist dort erwartet.
          </p>
        </div>
        <span className="font-mono text-xs text-muted-foreground">
          {rollout.stage === "dev" ? "Dev-Stand" : "Prod-Stand"} · {rollout.active_flags_count}/{rollout.total_flags_count} Schalter aktiv
          {unveroeffentlicht > 0 ? ` · ${unveroeffentlicht} unveröffentlicht` : ""}
        </span>
      </div>
      <div role="list" aria-label="Freischaltungsstand nach Bereich" className="mt-3 divide-y divide-border">
        {rollout.areas.map((a) => (
          <div role="listitem" key={a.key} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-2.5 first:pt-1 last:pb-0">
            <div className="min-w-0">
              <p className="text-sm font-medium text-foreground">{a.label}</p>
              <p className="text-xs text-muted-foreground">{a.note}</p>
            </div>
            <span className={cn(
              "inline-flex min-h-6 shrink-0 items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium",
              a.state === "live"
                ? "bg-primary/10 text-primary"
                : a.state === "internal"
                  ? "bg-signal/10 text-signal-ink"
                  : "border border-border bg-muted text-muted-foreground",
            )}>
              <span className={cn(
                "h-1.5 w-1.5 rounded-full",
                a.state === "live" ? "bg-primary" : a.state === "internal" ? "bg-signal" : "bg-muted-foreground",
              )} aria-hidden />
              {a.state_label}
            </span>
          </div>
        ))}
      </div>
    </Card>
  );
}

/** Fragen, auf die es keine belegte Antwort gab — die Liste hinter der Quote.
 *
 *  Eine Quote sagt „9 % scheitern", diese Liste sagt woran. Der bekannteste
 *  Fall stand am 09.08.2026 im Bestand: zweimal „Giftmüll am Fliegerhorst",
 *  zweimal „keine Informationen" — weil die Unterlagen „Sondermüll" und
 *  „Schießanlage" sagen. Ein Blick hierher hätte das am selben Tag gezeigt.
 */
function SackgassenSection() {
  const { data, isPending, isError, refetch, isFetching } = useQuery({
    queryKey: ["admin", "dead-ends"],
    queryFn: () => api.get<AdminSackgasse[]>("/admin/stats/dead-ends?days=30"),
  });

  if (isPending) return <div className="pt-2"><CardListSkeleton /></div>;
  if (isError || !data) {
    return (
      <div className="pt-2">
        <ErrorState title="Die Liste konnte nicht geladen werden" onRetry={() => void refetch()} busy={isFetching} />
      </div>
    );
  }

  return (
    <div className="@container space-y-3 pt-2">
      <AbschnittKopf titel="Fragen ohne Antwort"
        rechts={`${data.length} ${data.length === 1 ? "Frage" : "Fragen"} · 30 Tage · gespeicherte Gespräche`}>
        Woran es scheitert — ohne Konto und ohne Gesprächs-id, denn eine Liste mit Kennung neben der Frage wäre ein Leseprotokoll.
      </AbschnittKopf>

      {data.length === 0 ? (
        <Card className="flex flex-wrap items-center gap-4 p-4">
          <Mascot pose="wave" className="h-14 w-14 shrink-0" />
          <p className="text-sm text-muted-foreground">
            Keine in den letzten 30 Tagen. Entweder fand alles etwas — oder es gab keine gespeicherten Gespräche im Zeitraum.
          </p>
        </Card>
      ) : (
        <Card className="divide-y divide-border p-0">
          {data.map((s, i) => (
            <div key={`${s.created}-${i}`} className="grid gap-x-4 gap-y-1 p-4 sm:grid-cols-[5.5rem_minmax(0,1fr)]">
              <span className="font-mono text-xs uppercase tracking-[0.08em] text-muted-foreground sm:pt-1">
                {formatDate(s.created.slice(0, 10))}
              </span>
              <div className="min-w-0">
                <p className="text-[14px] font-semibold leading-snug text-foreground">{s.question}</p>
                <p className="mt-1 text-sm italic leading-snug text-muted-foreground">{s.answer}</p>
              </div>
            </div>
          ))}
        </Card>
      )}
      <p className="text-sm leading-snug text-muted-foreground">
        Die vollständige Zahl steht oben unter „Antworten ohne Quelle" — diese Liste zeigt nur die Fälle, die ohnehin gespeichert sind.
      </p>
    </div>
  );
}

/** Die festen Gründe zum Daumen runter (`QaFeedbackBody.reason_kind`). */
const DAUMEN_GRUND: Record<string, string> = {
  wrong: "Falsch", incomplete: "Unvollständig", outdated: "Veraltet", off_topic: "Thema verfehlt",
};

/** Daumen runter aus „Frag den Rat" — mit Grund und, wo freigegeben, der
 *  ganzen Antwort samt Quellen (seit 10/2026). Vorher kam ein 👎 nur als
 *  Frage und 500 Zeichen an und stand nirgends im Panel. */
function DaumenRunterSection() {
  const { data, isPending, isError, refetch, isFetching } = useQuery({
    queryKey: ["admin", "thumbs-down"],
    queryFn: () => api.get<AdminDaumenRunter[]>("/admin/stats/thumbs-down?days=90"),
  });

  if (isPending) return <div className="pt-2"><CardListSkeleton /></div>;
  if (isError || !data) {
    return (
      <div className="pt-2">
        <ErrorState title="Die Liste konnte nicht geladen werden" onRetry={() => void refetch()} busy={isFetching} />
      </div>
    );
  }
  const freigegeben = data.filter((d) => d.shared).length;
  const jeGrund = Object.entries(DAUMEN_GRUND)
    .map(([id, label]) => ({ label, n: data.filter((d) => d.reason_kind === id).length }))
    .filter((g) => g.n > 0);

  return (
    <div className="@container space-y-3 pt-2">
      <AbschnittKopf titel="Daumen runter"
        rechts={`${data.length} · davon ${freigegeben} mit Antwort · 90 Tage`}>
        Was Leute an einer Antwort schlecht fanden — ohne Konto. Die ganze Antwort samt Quellen steht nur dort, wo jemand sie beim Absenden ausdrücklich zur Prüfung freigegeben hat.
      </AbschnittKopf>
      {jeGrund.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {jeGrund.map((g) => (
            <span key={g.label} className="rounded-full border border-border px-2.5 py-0.5 text-xs text-muted-foreground">
              {g.label} <span className="font-semibold tabular-nums text-foreground">{g.n}</span>
            </span>
          ))}
        </div>
      )}
      {data.length === 0 ? (
        <Card className="flex flex-wrap items-center gap-4 p-4">
          <Mascot pose="wave" className="h-14 w-14 shrink-0" />
          <p className="text-sm text-muted-foreground">Kein Daumen runter in den letzten 90 Tagen.</p>
        </Card>
      ) : (
        <Card className="divide-y divide-border p-0">
          {data.map((d, i) => <DaumenRunterZeile key={`${d.created}-${i}`} d={d} />)}
        </Card>
      )}
    </div>
  );
}

function DaumenRunterZeile({ d }: { d: AdminDaumenRunter }) {
  const [offen, setOffen] = useState(false);
  // Die Chips in der Antwort zählen in der Reihenfolge der Quellenliste.
  const nummern = new Map<number, number>();
  for (const [i, q] of (d.shared?.sources ?? []).entries()) if (q.id != null) nummern.set(q.id, i + 1);
  return (
    <div className="grid gap-x-4 gap-y-1 p-4 sm:grid-cols-[5.5rem_minmax(0,1fr)]" data-daumen-runter>
      <span className="font-mono text-xs uppercase tracking-[0.08em] text-muted-foreground sm:pt-1">
        {formatDate(d.created.slice(0, 10))}
      </span>
      <div className="min-w-0">
        <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
          <p className="text-[14px] font-semibold leading-snug text-foreground">{d.question}</p>
          {d.reason_kind && (
            <span className="rounded-full bg-signal/10 px-2 py-0.5 text-[11px] font-medium text-signal-ink">
              {DAUMEN_GRUND[d.reason_kind] ?? d.reason_kind}
            </span>
          )}
        </div>
        {d.reason && <p className="mt-1 text-sm leading-snug text-foreground">„{d.reason}“</p>}
        {!d.shared && d.answer_excerpt && (
          <p className="mt-1 text-sm italic leading-snug text-muted-foreground">{d.answer_excerpt}{d.answer_excerpt.length >= 500 ? "…" : ""}</p>
        )}
        {d.shared && (
          <div className="mt-2">
            <button type="button" onClick={() => setOffen((o) => !o)} aria-expanded={offen}
              className="inline-flex items-center gap-1 rounded-md text-sm font-medium text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-ring">
              Freigegebene Antwort {offen ? "ausblenden" : "ansehen"}
              <ChevronDown className={cn("h-4 w-4 transition-transform duration-fluss", offen && "rotate-180")} aria-hidden />
            </button>
            {offen && (
              <div className="mt-2 space-y-3 rounded-lg border border-border bg-muted/40 p-3">
                {/* Dieselbe Darstellung wie im Gespräch: Die Person sah Chips
                    und Zwischenköpfe, nicht Sternchen und Rauten. */}
                <div className="text-sm leading-relaxed text-foreground">
                  <AntwortText text={d.shared.answer} idToNum={nummern} />
                </div>
                {d.shared.sources.length > 0 && (
                  <div>
                    <StatKicker>Quellen der Antwort · {d.shared.sources.length}</StatKicker>
                    <ol className="mt-1 space-y-1 text-sm">
                      {d.shared.sources.map((q, j) => (
                        <li key={`${q.id}-${j}`} className="flex gap-2">
                          <span className="w-5 flex-none pt-0.5 text-right font-mono text-xs tabular-nums text-muted-foreground">{j + 1}</span>
                          <span className="min-w-0">
                            {q.id ? (
                              <Link href={`/council/decision?id=${q.id}`} className="text-foreground hover:text-primary hover:underline">
                                {q.title}
                              </Link>
                            ) : q.title}
                            <span className="text-muted-foreground"> · {[q.committee, q.session_date ? formatDate(q.session_date) : null].filter(Boolean).join(" · ")}</span>
                          </span>
                        </li>
                      ))}
                    </ol>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export function StatsTab({ view }: { view: string }) {
  if (view === "konten") return <div className="space-y-8"><KohortenSection /><AnmeldungenSection /></div>;
  if (view === "reichweite") return <div className="space-y-8"><SeitenaufrufeSection /><HerkunftSection /></div>;
  if (view === "antworten") return <div className="space-y-6"><QualityMetrics /><EreignisSection qualityOnly /><DaumenRunterSection /><SackgassenSection /></div>;
  return <ActivityTab />;
}

function QualityMetrics() {
  const { data, isPending, isError, refetch, isFetching } = useQuery({
    queryKey: ["admin", "cohorts"], queryFn: () => api.get<AdminKohorten>("/admin/stats/cohorts?weeks=8"),
  });
  if (isPending) return <ChartSkeleton />;
  if (isError || !data) return <ErrorState title="Der Vergleich konnte nicht geladen werden" onRetry={() => void refetch()} busy={isFetching} />;
  return <div className="space-y-3">
    <AbschnittKopf titel="Finden Fragen eine belegte Antwort?">Die Ereigniszählung umfasst alle erfassten Fragen. Die 90-Tage-Quote darunter bezieht sich nur auf gespeicherte Gespräche.</AbschnittKopf>
    <KennzahlCard label="Ohne Quelle · gespeicherte Gespräche" hint="90 Tage; Vergleich mit den 90 Tagen davor" wert={data.kennzahlen.sackgassen_quote} vorher={data.previous.sackgassen_quote} basis={data.basis.sackgassen} anteil invers />
  </div>;
}

function ActivityTab() {
  const [range, setRange] = useState("90d");
  const { data, isPending, isError, refetch, isFetching } = useQuery({
    queryKey: ["admin", "growth", range],
    queryFn: () => api.get<AdminGrowth>(`/admin/stats/growth?range=${range}`),
    placeholderData: (previous) => previous,
  });
  const eventsQuery = useQuery({
    queryKey: ["admin", "events"],
    queryFn: () => api.get<AdminEreignisse>("/admin/stats/events?days=30"),
  });
  if (isPending) return <ChartSkeleton />;
  if (isError || !data) return <ErrorState title="Die Nutzungsdaten konnten nicht geladen werden" onRetry={() => void refetch()} busy={isFetching} />;
  return <div className="space-y-6">
    <AbschnittKopf titel="Wie regelmäßig wird Ratslotse genutzt?">Aktive Konten, genutzte Funktionen und die Entwicklung des Bestands.</AbschnittKopf>
    <WeeklyActivity data={data} />
    <EreignisSection />
    <ClientCard clients={data.clients} both={data.clients_both} signup={data.signup_clients} iosRelease={eventsQuery.data?.rollout?.ios_release} />
    <section className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="font-display text-lg font-bold">Wie wächst der Bestand?</h3>
        <div role="group" aria-label="Zeitraum für den Bestand" className="inline-flex flex-wrap gap-1 rounded-xl bg-muted p-1">
          {GROWTH_RANGES.map(([v, label]) => <button key={v} aria-pressed={range === v} onClick={() => setRange(v)} className={cn("min-h-11 rounded-lg px-3 py-2 text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary", range === v ? "bg-card font-semibold text-primary shadow-sm" : "text-muted-foreground hover:text-foreground")}>{label}</button>)}
        </div>
      </div>
      <p className="text-sm text-muted-foreground">Kumulierter Bestand einschließlich Betreiber-/Testkonten. Der Zeitraum gilt für diese beiden Verläufe. „Maximal“ zeigt bis zu 366 Tage.{isFetching && " Wird aktualisiert…"}</p>
      <div className={cn("@container", isFetching && "liste-laedt")} aria-busy={isFetching}>
        <div className="grid gap-4 @3xl:grid-cols-2">
          <GrowthCard kicker="Registrierte Konten" total={data.users.total} delta={data.users.delta} series={data.users.series} days={data.users.days} />
          <GrowthCard kicker="Angelegte Themen" total={data.topics.total} delta={data.topics.delta} series={data.topics.series} days={data.topics.days} />
        </div>
      </div>
    </section>
  </div>;
}

export function WeeklyActivity({ data }: { data: AdminGrowth }) {
  return <Card className="p-5">
    <AbschnittKopf titel="Aktive Konten" rechts="8 Wochen">
      Jedes Konto zählt je Siebentageszeitraum einmal, auch bei mehreren Besuchen. Betreiber-/Testkonten sind enthalten.
    </AbschnittKopf>
    <AdminVerlauf values={data.wau} days={data.wau_days} label="aktive Konten" weekly />
  </Card>;
}
