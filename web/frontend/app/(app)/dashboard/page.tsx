"use client";

import { useState, useEffect, useRef } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Sparkles, ArrowRight, Check, Play, Hash } from "lucide-react";
import { api } from "@/lib/api";
import { vertrag, type ApiAntwort } from "@/lib/vertrag";
import { useAuth } from "@/lib/auth";
import { Topic } from "@/lib/types";
import { useHeute } from "@/lib/use-heute";
import { Button, Card, Skeleton } from "@/components/ui";
import { Mascot } from "@/components/mascot";
import { SitzungspauseBanner } from "@/components/sitzungspause-banner";
import { LiveBanner } from "@/components/live-banner";
import { FundstueckCard } from "@/components/fundstueck-card";
import { SeitBesuchWidget } from "@/components/seit-besuch-widget";
import { SitzungsberichtWidget } from "@/components/sitzungsbericht-widget";
import { HeuteWidget, HeuteWidgetGrid } from "@/components/heute-widget";
import { useUltra } from "@/lib/use-ultra";
import { MeinViertelWidget } from "@/components/mein-viertel-widget";
import { RecentDecisions } from "@/components/recent-decisions";
import { WocheImRat, WocheImRatSkelett, type Wochenvorschau } from "@/components/woche-im-rat";
import { NaechsteSitzungKarte } from "@/components/naechste-sitzung-karte";
import { HinweisSlot } from "@/components/note-slot";
import { WahlabendHinweis } from "@/components/wahlabend-hinweis";
import { ReleaseNewsCard } from "@/components/release-news-card";
import { MeldungenNachfrage } from "@/components/meldungen-nachfrage";
import { formatEuro } from "@/components/decision-ui";
import { fragenHref, decisionHref, punktHref } from "@/lib/routes";
import { deZahl } from "@/components/grafik/format";
import { startGuidedTour } from "@/components/tour";
import { ConfettiBurst } from "@/components/confetti";
import { useOnboarding, type StepId } from "@/components/onboarding";
import { useCountUp } from "@/lib/use-countup";
import { STAFFEL, staffelStil } from "@/components/staffel";
import { cn } from "@/lib/utils";
import { ChanukkaZeile } from "@/components/festtagsschmuck";
import { AskField } from "@/components/today/ask-field";
import { BigTopics } from "@/components/today/big-topics";
import { Review } from "@/components/today/review";
import { featureAktiv, useAppConfig } from "@/lib/features";
import { signedInWithPassword } from "@/lib/passkey-device";
import { reportUiEvent } from "@/lib/ui-events";

// Brings the whole passkey code along, for a line few people see once: loaded
// only in a tab that signed in with a password.
const PasskeyAsk = dynamic(() => import("@/components/passkey-ask").then((m) => m.PasskeyAsk), { ssr: false });
function AfterPasswordLogin() {
  const [ask, setAsk] = useState(false);
  useEffect(() => setAsk(signedInWithPassword()), []);
  return ask ? <PasskeyAsk /> : null;
}

const FRAGEN_HREF = fragenHref();

// Aus dem API-Vertrag statt von Hand — `kind` unterscheidet die Fälle.
type ZahlDerWoche = ApiAntwort<"/council/zahl-der-woche">;

/** ISO-Datum von vor n Tagen — Ziel des „Diese N ansehen"-Links (Design 28a/S5).
 *  Dasselbe Fenster, das der Endpoint gezählt hat, damit die Suche wirklich
 *  dieselben Beschlüsse zeigt wie die Zahl auf der Karte. */
const lastWeekIso = (days: number) =>
  new Date(Date.now() - days * 86400000).toISOString().slice(0, 10);


/** Heute: kompakter Rückblick und Kennzahl, darunter die breite Wochenübersicht. */
export default function DashboardPage() {
  const { user } = useAuth();
  const heute = useHeute();

  // Datumszeile erst nach dem Mount (vermeidet SSR/Client-Hydration-Drift).
  const [today, setToday] = useState("");
  useEffect(() => {
    setToday(new Date().toLocaleDateString("de-DE", { weekday: "long", day: "numeric", month: "long" }));
  }, []);

  const topicsQuery = useQuery({ queryKey: ["topics"], queryFn: () => api.get<Topic[]>("/topics") });
  const ultra = useUltra();

  const zahlQuery = useQuery({
    queryKey: ["zahl-der-woche"],
    queryFn: () => vertrag.get("/council/zahl-der-woche"),
  });
  // Design 14: Die Wochen-Karte steht jetzt IMMER — sie ersetzt „Nächste
  // Sitzungen" und ist damit die vollständige Sicht auf die Woche, nicht mehr
  // ein Ersatz für einen Leerzustand.
  const vorschauQuery = useQuery({
    queryKey: ["wochenvorschau"],
    queryFn: () => api.get<Wochenvorschau>("/council/week-preview"),
    staleTime: 60 * 60 * 1000,
  });
  const vorschau = vorschauQuery.data?.found ? vorschauQuery.data : null;

  // Lokales ISO-Datum für den „HEUTE"-Chip der Wochen-Karte. Bewusst nicht
  // über toISOString(): Das rechnet in UTC und machte aus 00:30 Uhr deutscher
  // Zeit den Vortag. Vor dem Mount ist es leer — dann zeigt die Karte Daten
  // statt „heute", genau wie useHeute() es vorsieht.
  const heuteIso = heute
    ? `${heute.getFullYear()}-${String(heute.getMonth() + 1).padStart(2, "0")}-${String(heute.getDate()).padStart(2, "0")}`
    : "";

  const zahl = zahlQuery.data;

  // Known from the first render on (`layout.tsx` brings it along).
  const config = useAppConfig();
  const neu = featureAktiv(config.data, "heute-neu");
  // The measurement `heute-neu`: how many visits to the page lead on from it.
  const reported = useRef(false);
  const opened = useRef(false);
  useEffect(() => {
    if (!neu || reported.current) return;
    reported.current = true;
    reportUiEvent("today_shown");
  }, [neu]);
  const reportOpened = (e: React.MouseEvent) => {
    if (!neu || opened.current || !(e.target as Element).closest("a[href]")) return;
    opened.current = true;
    reportUiEvent("today_opened");
  };
  // The pair of small cards, side by side from two columns on: same height, so
  // no gap under the shorter one.
  const paired = neu ? "@3xl/widgets:self-stretch @3xl/widgets:[&>div]:h-full" : undefined;

  // Solange die Woche lädt, hält ein Skelett ihren Platz — sonst erschien die
  // Karte erst mit den Daten und schob alles darunter weg. Ohne Sitzungen
  // (`found: false`) und bei einem Fehler entfällt sie wie bisher.
  // Ohne Sitzung in den nächsten sieben Tagen steht stattdessen der nächste
  // Sitzungstag da — bis 10/2026 fiel die Karte dann ganz weg (NV-05).
  const woche = vorschau
    ? <WocheImRat vorschau={vorschau} heuteIso={heuteIso} size="wide" />
    : vorschauQuery.isPending ? <WocheImRatSkelett size="wide" />
    : vorschauQuery.isSuccess ? <NaechsteSitzungKarte size="wide" heute={heute} /> : null;

  // Zahl der Woche (RL-905) — eine Zahl und ein Satz, braucht am wenigsten Breite.
  const zahlDerWoche = (
    <HeuteWidget id="zahl-der-woche" title="Zahl der Woche" icon={Hash} className={paired}>
      {/* In der Woche, in der ein Haushaltsentwurf beraten wird, kann die
          Zahl aus ihm kommen (Lauf zahl_der_woche, Schalter
          haushaltsentwurf-befunde). Das Vorzeichen steckt im Satz. */}
      {zahl?.kind === "budget_draft" && (
        <div className="inhalt-auf">
          <p className="font-display text-[40px] font-extrabold leading-none tracking-tight tabular-nums text-signal-ink">
            {deZahl(zahl.value, Number.isInteger(zahl.value) ? 0 : 1)}
            {zahl.unit && <span className="ml-1.5 text-[26px]">{zahl.unit}</span>}
          </p>
          <p className="mt-2 line-clamp-3 text-hinweis text-muted-foreground">{zahl.sentence}</p>
          <p className="mt-1 flex-1 text-xs text-muted-foreground">
            {zahl.budget_year ? `Haushaltsentwurf ${zahl.budget_year}` : "Haushaltsentwurf"}
          </p>
          <Link
            href={punktHref(zahl.ksinr, zahl.item_number)}
            className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline"
          >
            Was der Entwurf zeigt <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      )}
      {zahl?.kind === "amount" && (
        <div className="inhalt-auf">
          <p className="font-display text-[40px] font-extrabold leading-none tracking-tight text-signal-ink">
            <CountUpEuro amount={zahl.amount_eur} /></p>
          {/* Wofür das Geld ist, in Alltagssprache (Lauf zahl_der_woche,
              sonst erster Satz der Kurzfassung) — statt des Vorlagentitels.
              Tim, 25.11.2026: „beschlossen für: Überplanmäßige Bewilligung
              … Teilhaushalt 02, Budget 10“ sagt niemandem etwas. */}
          <p className="mt-2 line-clamp-3 flex-1 text-hinweis text-muted-foreground">
            {zahl.sentence ?? `beschlossen für: ${zahl.title}`}
          </p>
          <Link
            href={decisionHref(zahl.decision_id)}
            className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline"
          >
            Zum Beschluss <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      )}
      {zahl?.kind === "count" && (
        <div className="inhalt-auf">
          {/* Eine Null in Signal-Orange las sich wie „Achtung" — sie steht
              jetzt gedämpft, und der Satz erklärt sie. Das Fenster wählt
              der Server (7/30/90 Tage, das kleinste mit Beschlüssen); bis
              10/2026 stand hier fest „7 Tage — in der Sitzungspause",
              auch wenn die Ausschüsse längst wieder tagten. */}
          <p className={cn("font-display text-[40px] font-extrabold leading-none tracking-tight",
            zahl.count > 0 ? "text-signal-ink" : "text-muted-foreground")}>
            <CountUpNumber value={zahl.count} />
          </p>
          <p className="mt-2 flex-1 text-hinweis text-muted-foreground">
            {zahl.count > 0
              ? zahl.sentence
              : "Noch keine neuen Beschlüsse — die Protokolle erscheinen meist ein bis drei Wochen nach einer Sitzung."}
          </p>
          {/* Design 28a/S5: Die auffälligste Zahl des Screens war in dieser
              Variante der einzige Inhalt ohne Ziel. `cat=vote` ist hier
              ausdrücklich gesetzt, weil die Karte nur Beschlüsse zählt,
              während die Suche standardmäßig Beschlüsse und Berichte zeigt. */}
          {zahl.count > 0 && (
            <Link
              href={`/council?tab=decisions&cat=vote&date_from=${zahl.date_from ?? lastWeekIso(zahl.window_days)}`}
              className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline"
            >
              Diese {zahl.count} ansehen <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          )}
        </div>
      )}
      {/* Formgleich mit der Karte: Zahl und zwei Zeilen Satz. Vorher
          stand hier ein 40-px-Balken, und die Karte wuchs beim Eintreffen
          auf das Dreifache. */}
      {zahlQuery.isError && !zahl && <div role="alert" className="text-hinweis text-muted-foreground">
        Die Zahl der Woche konnte nicht geladen werden.
        <Button variant="ghost" className="h-auto min-h-11 whitespace-normal" onClick={() => zahlQuery.refetch()} disabled={zahlQuery.isFetching}>Erneut versuchen</Button>
      </div>}
      {zahlQuery.isPending && <div aria-busy="true">
        <span role="status" className="sr-only">Die Zahl der Woche wird geladen.</span>
        <div aria-hidden>
          <Skeleton className="h-10 w-40 rounded-lg bg-signal/10" />
          <Skeleton className="mt-4 h-3.5 w-full" />
          <Skeleton className="mt-2 h-3.5 w-3/4" />
        </div>
      </div>}
    </HeuteWidget>
  );

  const grosseThemen = <BigTopics own={topicsQuery.data} ownFailed={topicsQuery.isError} className="mt-1 @3xl/widgets:col-span-2" />;

  return (
    <div onClickCapture={reportOpened}>
      {/* Kopf: Begrüßung + DIE Signal-Handlung des Screens („Frag den Rat").
          Die vier Blöcke des Briefings laufen versetzt ein (s.
          components/staffel.tsx) — man liest die Seite in der Reihenfolge,
          in der sie gemeint ist, statt vor einem fertigen Block zu stehen. */}
      <div className={cn("flex flex-wrap items-center justify-between gap-4", neu && "sm:flex-nowrap", STAFFEL)} style={staffelStil(0)}>
        <div className="flex min-w-0 items-center gap-4">
          <Mascot pose="wave" className="h-[72px] w-[72px] shrink-0 sm:h-[88px] sm:w-[88px]" />
          <div className="min-w-0">
            <h1 className="truncate font-display text-2xl font-bold tracking-tight text-foreground sm:text-[30px] sm:leading-9">
              {/* Persönliche Ansprache, sobald ein Anzeigename da ist. */}
              Moin{user?.display_name ? `, ${user.display_name}` : ""}!
            </h1>
            {/* min-h hält die Zeile, bis das Datum clientseitig da ist. */}
            <p className="min-h-5 text-sm text-muted-foreground">{today}{today && <ChanukkaZeile />}</p>
          </div>
        </div>
        {neu ? <AskField className="w-full sm:w-64 sm:shrink-0 md:w-[21rem] xl:w-[26rem]" />
        : <Button variant="signal" asChild className="w-full shrink-0 sm:w-auto" data-tour="frag-den-rat">
          <Link href={FRAGEN_HREF}>
            <Sparkles /> Frag den Rat
          </Link>
        </Button>}
      </div>

      {/* Design 28a/R4: ein Platz für Hinweise statt bis zu vier gestapelter
          Banner. Die Reihenfolge ist die Priorität — Live schlägt Pause (die
          beiden schließen sich ohnehin aus), erst danach kommt Kür. */}
      <HinweisSlot
        className={cn("mt-6", STAFFEL)}
        style={staffelStil(1)}
        hinweise={[
          // Am Wahlabend das Dringendste — nur um den Wahltag (`election.prominent`).
          { key: "wahlabend", label: "Wahlabend", node: <WahlabendHinweis /> },
          { key: "live", label: "Sitzung läuft", node: <LiveBanner /> },
          // Themen oder Abos, aber keine Meldungen: die eine Frage, an der
          // hängt, ob jemand je wieder von uns hört. Vor allem, was wochenlang
          // steht (Pause, Erste Schritte) — sie geht mit einer Antwort weg.
          { key: "meldungen", label: "Benachrichtigungen", node: <MeldungenNachfrage /> },
          // „Neu bei Ratslotse": nach dem, was gerade passiert (Sitzung,
          // Wahlabend), aber vor Pause und Erste Schritte. Die beiden stehen
          // wochenlang da; die Karte kommt viermal im Jahr und geht, sobald sie
          // angesehen oder weggeklickt ist. Dahinter stand sie bis 10/2026 und
          // war damit bei jedem Konto mit offenen Ersten Schritten nur eine
          // Pille (gemessen 07.10.2026 an „Nutzerin", 2/4 Schritte).
          { key: "neuigkeiten", label: "Neu bei Ratslotse", node: <ReleaseNewsCard /> },
          // Only right after signing in with a password.
          { key: "passkey", label: "Anmelden ohne Passwort", node: <AfterPasswordLogin /> },
          { key: "pause", label: "Sitzungspause", node: <SitzungspauseBanner /> },
          { key: "erste-schritte", label: "Erste Schritte", node: <FirstStepsBar /> },
        ]}
      />

      {/* Größe ist eine Layout-Vorgabe. Die Karten entscheiden anhand ihrer
          eigenen Breite, wie viele Details passen — auch auf dem Telefon.
          Ab `ultra` (1440p, 21:9) steht „Die Woche im Rat" als eigene Spalte
          links, das übrige Raster rechts — beide gut 1.000 px breit, die
          Karten behalten also ihren vollen Detailgrad. Drei Spalten hätten
          sie auf ~700 px und damit eine Stufe kürzer gezogen. Umgehängt wird
          per Hook statt doppelt per CSS, weil jede Karte selbst lädt. */}
      <div className={cn("mt-6", ultra && "grid grid-cols-2 items-start gap-4", STAFFEL)} style={staffelStil(2)}>
      {ultra && !neu && woche}
      <HeuteWidgetGrid>
        {neu ? <>
          {/* What is new comes over the whole width, so its lists have two
              columns and nothing stands empty beside them. The two small cards
              go together further down. */}
          <Review size="wide" />
          <SitzungsberichtWidget size="wide" />
          {!ultra && <>
            {woche}
            {grosseThemen}
            {zahlDerWoche}
            <FundstueckCard className={paired} />
          </>}
          <MeinViertelWidget topics={topicsQuery.data} topicsFailed={topicsQuery.isError} heuteIso={heuteIso} size="wide" />
          <RecentDecisions size="wide" />
        </> : <>
          <SeitBesuchWidget />
          {zahlDerWoche}
          {/* Der Bericht vom Abend, in der Woche nach einer Ratssitzung: erst
              was war, dann die Woche, die kommt. */}
          <SitzungsberichtWidget size="wide" />
          {!ultra && woche}
          <MeinViertelWidget topics={topicsQuery.data} topicsFailed={topicsQuery.isError} heuteIso={heuteIso} size="wide" />
          <RecentDecisions size="wide" />
          <FundstueckCard size="wide" />
        </>}
      </HeuteWidgetGrid>
      {/* Two columns: one's own on the left, the council on the right — also in
          the break, when there is no week to show. */}
      {ultra && neu && <HeuteWidgetGrid>
        {woche}
        {grosseThemen}
        {zahlDerWoche}
        <FundstueckCard className={paired} />
      </HeuteWidgetGrid>}
      </div>

    </div>
  );
}

/** RL-1104: Zahl der Woche zählt hoch — Betrag über den Roh-Euro-Wert
 *  (formatEuro formatiert jeden Zwischenstand), Anzahl direkt. */
function CountUpEuro({ amount }: { amount: number }) {
  const n = useCountUp(Math.round(amount), true, 1100);
  return <>{formatEuro(n)}</>;
}

function CountUpNumber({ value }: { value: number }) {
  const n = useCountUp(value, true, 900);
  return <>{n}</>;
}

/** „Erste Schritte" als EINZEILIGE Leiste (RL-401): Lotti 40 px, Fortschritt,
 *  „Weitermachen" zum nächsten offenen Schritt. Konfetti-Logik wie zuvor;
 *  nach Abschluss (auf irgendeinem Gerät) verschwindet die Leiste. */
function FirstStepsBar() {
  const { ready, state, setCelebrated } = useOnboarding();
  const visited = state.steps;

  const steps: { id: StepId; title: string; href: string; done?: boolean }[] = [
    { id: "frag", title: "Stell dem Rat eine Frage", href: FRAGEN_HREF },
    { id: "beschluesse", title: "Beschlüsse durchstöbern", href: "/council" },
    { id: "analyse", title: "Die Analyse erkunden", href: "/council?tab=analysis" },
    { id: "karten", title: "Die Stadtkarte entdecken", href: "/karte" },
    // „Erstes Thema anlegen" stand hier früher als fünfter Punkt. Er war der
    // einzige, den die Tour nicht abhaken konnte (er verlangt ein echtes
    // Thema) — die Leiste blieb deshalb nach jeder Tour unvollständig stehen.
    // Themen anzulegen bewirbt jetzt allein die Tour-Station „Deine Themen".
  ];
  const doneCount = steps.filter((s) => s.done || visited.includes(s.id)).length;
  const allDone = doneCount === steps.length;

  const [celebrate, setCelebrate] = useState(false);
  const [justFinished, setJustFinished] = useState(false);
  useEffect(() => {
    if (!ready || !allDone || state.celebrated || justFinished) return;
    setJustFinished(true);
    setCelebrate(true);
    setCelebrated();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, allDone, state.celebrated, justFinished]);

  if (!ready) return null;
  if (state.celebrated && !justFinished) return null;

  return (
    <Card className="relative flex flex-wrap items-center gap-3 overflow-hidden px-4 py-3" data-tour="erste-schritte">
      {celebrate && <ConfettiBurst onDone={() => setCelebrate(false)} />}
      <Mascot pose={allDone ? "celebrate" : "wave"} decorative className="h-10 w-10 shrink-0" />
      <div className="min-w-0 flex-1 basis-48">
        <p className="text-sm font-medium text-foreground">
          {allDone ? "Geschafft — du hast alles erkundet!" : "Erste Schritte mit Lotti"}
        </p>
        <div className="mt-1 flex items-center gap-2">
          <div className="h-1.5 w-full max-w-56 overflow-hidden rounded-full bg-primary/15">
            <div
              className="h-full rounded-full bg-primary transition-[width] duration-500 ease-out-strong"
              style={{ width: `${(doneCount / steps.length) * 100}%` }}
            />
          </div>
          <span className="shrink-0 text-xs font-medium tabular-nums text-muted-foreground">
            {doneCount}/{steps.length}
          </span>
        </div>
      </div>
      {allDone ? (
        <span className="inline-flex items-center gap-1 text-sm font-medium text-green-600 dark:text-green-400">
          <Check className="h-4 w-4" /> Geschafft
        </span>
      ) : (
        <div className="flex shrink-0 items-center gap-2">
          {/* Ein Knopf statt zweier: „Tour" und „Weitermachen" führten an
              verschiedene Orte — der auffälligere sprang nur stumm auf die
              nächste Seite, ohne dass Lotti auftauchte. Jetzt startet er
              immer die geführte Tour. Und beim allerersten Mal heißt er
              „Starten": „Weitermachen" behauptet einen Fortschritt, den es
              noch nicht gibt. */}
          <Button variant="secondary" size="sm" onClick={startGuidedTour} className="h-8 text-xs">
            <Play className="!size-3" />
            {visited.length === 0 ? "Tour starten" : "Weitermachen"}
            <ArrowRight className="!size-3.5" />
          </Button>
        </div>
      )}
    </Card>
  );
}
