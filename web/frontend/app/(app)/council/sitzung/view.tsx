"use client";

import { useEffect, useState } from "react";
import { notFound, useSearchParams } from "next/navigation";
import { ArrowLeft, CalendarDays, ExternalLink, MapPin } from "lucide-react";
import type { SessionDetail } from "@/lib/types";
import { Card, DetailSkeleton, formatDate } from "@/components/ui";
import { committeeLink, shortCommittee } from "@/lib/committees";
import { VideoResultsNotice } from "@/components/video-result";
import { BookmarkButton } from "@/components/bookmark-button";
import { NotifyButton, NotifyPanel, NotifyScope } from "@/components/bescheid";
import { ShareButton } from "@/components/share-button";
import {
  AenderungenSection, AgendaRow, AttendanceSection, CalendarButton, DringlichkeitsBlock, LiveChip,
  ergebnisseJeTop, hasAgendaChildren, sessionUrl, topDomId, topKey, useTopSprung, useTopsAusLink, videoKey,
} from "@/components/tagesordnung";
import { archivHref, sitzungHref, sitzungslisteHref } from "@/lib/routes";
import { LIVE_REFRESH_MS, isLiveNow, isStadtrat } from "@/lib/live";
import { useFetch, type Initial } from "@/lib/use-fetch";
import { istNichtGefunden } from "@/lib/api";
import { AbrufFehler } from "@/components/abruf-fehler";
import { useHeute } from "@/lib/use-heute";
import { useNow } from "@/lib/use-now";
import { sessionPhase } from "@/lib/session-page";
import Link from "next/link";
import { useZurueck } from "@/lib/zurueck";
import { useWeit } from "@/lib/use-ultra";
import { BeschlussVorschau } from "@/components/beschluss-vorschau";
import type { SessionWithCourse } from "@/components/session/agenda-context";
import { SessionPage } from "@/components/session/session-page";
import { useFeature } from "@/lib/features";

const KOPF_AKTION = "min-h-11 h-auto min-w-0 justify-start gap-2 whitespace-normal rounded-lg px-3 py-2 text-sm font-medium transition-colors duration-fluss hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring [&_svg]:h-4 [&_svg]:w-4 [&_svg]:shrink-0";

/** Eine Sitzung für sich — die Seite hinter jedem geteilten Ausschuss-Link.
 *
 *  Warum es sie neben der Sitzungsliste gibt: Wer „guck mal, was am Donnerstag
 *  drankommt" weiterreicht, schickt den Link an Leute ohne Konto. Die Liste
 *  verlangt eines (Filter, Merkliste, eigene Themen hängen daran), diese Seite
 *  nicht — sie steht in `OEFFENTLICHE_PFADE` und holt ihre Tagesordnung vom
 *  ohnehin offenen `/council/session/{ksinr}`. Ohne Anmeldung rahmt die
 *  `PublicShell` sie ein und lädt am Fuß zum Konto ein (s. app/(app)/layout.tsx).
 *
 *  Die Tagesordnung selbst ist dieselbe wie in der Liste — Zeilen, Ergebnis-
 *  Punkte und der Sprung zum verlinkten TOP kommen aus
 *  `components/tagesordnung.tsx`, damit die beiden Orte nicht auseinanderlaufen.
 */
// Keine Suspense-Grenze um den Inhalt — Begründung an DecisionDetailPage
// (council/decision/view.tsx).
export default function SitzungPage({ initial }: { initial?: Initial<SessionDetail> }) {
  return <SitzungInner initial={initial} />;
}

function SitzungInner({ initial }: { initial?: Initial<SessionDetail> }) {
  const sp = useSearchParams();
  const ksinr = Number(sp.get("ksinr") || 0);
  const tops = useTopsAusLink(sp.get("top"));
  const { zeigen: zeigeZurueck } = useZurueck();
  const heute = useHeute();
  const { data, loading, error, refetch } = useFetch<SessionDetail>(ksinr > 0 ? `/council/session/${ksinr}` : null,
    // Still: Die Seite zeigt den Fehler selbst (<AbrufFehler>) — der Toast
    // daneben sagte denselben Satz ein zweites Mal.
    { quiet: true, initial });
  // Erst hervorheben, wenn die Punkte im DOM stehen können — die Mechanik
  // dahinter (und ihre drei Fallen) steckt im Hook. Die Markierung bleibt hier
  // stehen: Der geteilte Punkt ist der Grund, warum diese Seite offen ist.
  // Führt die Tagesordnung den Punkt nicht mehr, geht es zu ihrem Anfang.
  const flashTop = useTopSprung(ksinr, tops, Boolean(data), true, "tagesordnung-titel");
  // „Zuletzt geändert": A click jumps to the item on THIS page, through
  // `?top=` — the same jump and mark as a shared link, and the address can be
  // passed on. The item already marked only needs scrolling back to.
  const springe = (top: string) => {
    if (tops[0] === top) {
      const sanft = !window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
      document.getElementById(topDomId(ksinr, top))?.scrollIntoView({ behavior: sanft ? "smooth" : "auto", block: "center" });
      return;
    }
    window.history.pushState(null, "", sitzungHref(ksinr, [top]));
  };
  // Breite Schirme: Tagesordnung links, der gewählte Beschluss rechts
  // (docs/plan-breite-schirme.md, PR 5). `null` = noch nichts gewählt; dann
  // steht der geteilte Punkt aus dem Link oder der erste mit Beschluss drin.
  const weit = useWeit();
  const [gewaehlt, setGewaehlt] = useState<number | null>(null);
  // Die neue Seite mit dem „Kurs der Sitzung" (docs/plan-sitzungsseite-kurs.md,
  // Schritt 3). Aus: die Seite wie bisher.
  const kursSeite = useFeature("sitzung-kurs");
  // Während der Sitzung kommen Ergebnisse dazu, die offene Seite holt sie nach.
  const now = useNow();
  const laeuft = kursSeite && data != null && sessionPhase(data, now) === "live";
  const takt = data && isStadtrat(data.committee) ? LIVE_REFRESH_MS : 60_000;
  useEffect(() => {
    if (!laeuft) return;
    const t = window.setInterval(() => { if (document.visibilityState !== "hidden") refetch(); }, takt);
    return () => window.clearInterval(t);
  }, [laeuft, takt, refetch]);

  if (ksinr <= 0) notFound();
  if (loading && !data) return <DetailSkeleton />;
  if (!data) {
    if (error && !istNichtGefunden(error)) return <AbrufFehler error={error} onRetry={refetch} was="Diese Sitzung" />;
    notFound();
  }

  if (kursSeite && (data as Partial<SessionWithCourse>).course && (data.agenda_items?.length ?? 0) > 0) {
    return (
      <SessionPage data={data as SessionWithCourse} ksinr={ksinr} flashTop={flashTop} tops={tops} weit={weit} onSprung={springe}
        zurueckHref={zeigeZurueck ? sitzungslisteHref(ksinr) : undefined} />
    );
  }

  const { outcomeByItem, decisionByItem, videoByItem } = ergebnisseJeTop(data);
  const videoCount = Object.keys(videoByItem).length;
  const items = data.agenda_items ?? [];
  const heuteTag = heute
    ? `${heute.getFullYear()}-${String(heute.getMonth() + 1).padStart(2, "0")}-${String(heute.getDate()).padStart(2, "0")}`
    : null;
  const kuenftig = heuteTag != null && data.session_date >= heuteTag;
  const kurzname = shortCommittee(data.committee);
  const datum = new Date(data.session_date + "T12:00:00").toLocaleDateString("de-DE", {
    weekday: "long", day: "numeric", month: "long", year: "numeric",
  });
  // Nur wo es Beschlüsse gibt, lohnt die zweite Spalte — eine anstehende
  // Sitzung hat noch keine, dort bliebe sie leer.
  const mitBeschluss = items.filter((it) => it.is_public && decisionByItem[topKey(it.item_number)] != null);
  const ausLink = tops.map((t) => decisionByItem[topKey(t)]).find((id) => id != null);
  const vorschauId = weit && mitBeschluss.length > 0
    ? (gewaehlt ?? ausLink ?? decisionByItem[topKey(mitBeschluss[0].item_number)])
    : null;

  return (
    <div className={vorschauId != null ? "mx-auto max-w-[1480px]" : "mx-auto max-w-4xl"}>
      {/* „Zurück" nur für Angemeldete: Für Gäste führt jedes Ziel entweder aus
          der Seite heraus oder an die Anmeldewand (s. lib/zurueck.ts). Das Ziel
          steht im Text, also fest die Liste statt der History: Wer von einem
          Punkt kam, landete sonst wieder auf dem Punkt (Tim, 13.11.2026). */}
      {zeigeZurueck && (
        <Link href={sitzungslisteHref(ksinr)}
          className="inline-flex min-h-11 items-center gap-2 rounded-lg text-sm text-muted-foreground transition-colors hover:text-foreground focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary">
          <ArrowLeft className="h-4 w-4 shrink-0" /> Zurück zu den Sitzungen
        </Link>
      )}

      <NotifyScope targets={{ committee: data.committee.trim() }}>
      <header aria-labelledby="sitzung-titel" className="print-keep mt-3 overflow-hidden rounded-xl border border-border bg-card shadow-sm [overflow-wrap:anywhere]">
        <div className="p-4 sm:p-5">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
            <p className="font-mono text-meta uppercase tracking-[0.06em] text-muted-foreground">Sitzung</p>
            <div className="flex flex-wrap items-center gap-2 text-meta text-muted-foreground">
              {isLiveNow(data, now) && <LiveChip />}
              <span>{items.length ? `${items.length} ${items.length === 1 ? "Tagesordnungspunkt" : "Tagesordnungspunkte"}` : "Tagesordnung folgt"}</span>
            </div>
          </div>
          <h1 id="sitzung-titel" className="font-display text-2xl font-bold leading-tight tracking-tight text-foreground [overflow-wrap:anywhere] sm:text-3xl">
            {kurzname}
          </h1>
          {/* The full name, and the way to every other session of this
              committee (the council archive, 12/2026) — for guests the only
              way on besides the decisions, and the link crawlers follow. */}
          <p className="mt-1 text-meta text-muted-foreground [overflow-wrap:anywhere]">
            {kurzname !== data.committee.trim() && <><span>{data.committee}</span> · </>}
            <Link href={archivHref({ gremium: data.committee.trim() })} prefetch={false}
              className="inline-flex min-h-6 items-center text-primary hover:underline">
              {committeeLink(data.committee)}
            </Link>
          </p>

          <dl className="mt-5 grid grid-cols-[repeat(auto-fit,minmax(min(100%,16rem),1fr))] gap-4 border-t border-border/60 pt-4 sm:gap-6">
            <div className="min-w-0">
              <dt className="mb-1 flex items-center gap-2 text-meta text-muted-foreground">
                <CalendarDays className="h-4 w-4 shrink-0" aria-hidden /> Termin
              </dt>
              <dd className="text-quelle font-medium text-foreground">
                <time dateTime={data.session_date}>{datum}</time>
                <span className="mt-0.5 block text-hinweis font-normal text-muted-foreground">
                  {data.session_time ? `${data.session_time.slice(0, 5)} Uhr` : "Uhrzeit noch nicht angegeben"}
                </span>
              </dd>
            </div>
            <div className="min-w-0">
              <dt className="mb-1 flex items-center gap-2 text-meta text-muted-foreground">
                <MapPin className="h-4 w-4 shrink-0" aria-hidden /> Ort
              </dt>
              <dd className="text-quelle text-foreground [overflow-wrap:anywhere]">
                {data.location || <span className="text-hinweis text-muted-foreground">Ort noch nicht angegeben</span>}
              </dd>
            </div>
          </dl>
        </div>
        <div role="group" aria-label="Aktionen zur Sitzung" className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,8rem),1fr))] gap-1 border-t border-border/60 bg-muted/20 p-2 print:hidden sm:flex sm:flex-wrap sm:print:hidden">
          <CalendarButton session={data} agenda={items.map((it) => `${it.item_number} ${it.title}`)} className={`${KOPF_AKTION} text-foreground`} />
          <NotifyButton look="action" align="start" className={`${KOPF_AKTION} border border-transparent text-foreground`} />
          <BookmarkButton target={{ kind: "session", ksinr }} className={KOPF_AKTION} />
          <ShareButton path={sitzungHref(ksinr)} label="Sitzung teilen" still className={`${KOPF_AKTION} text-foreground`}
            title={`${data.committee} am ${formatDate(data.session_date)}`} />
          <a href={sessionUrl(ksinr)} target="_blank" rel="noreferrer"
            className={`inline-flex items-center ${KOPF_AKTION} text-muted-foreground sm:ml-auto`}>
            Ratsinfo <ExternalLink aria-hidden />
          </a>
        </div>
        <NotifyPanel className="mx-3 mb-3" />
      </header>
      </NotifyScope>

      <div className={vorschauId != null ? "mt-5 grid grid-cols-[minmax(0,1fr)_minmax(0,560px)] items-start gap-6" : "mt-5"}>
      <Card className="p-4">
        {/* Nur bei anstehenden Sitzungen: Nach der Sitzung ist die
            Änderungs-Historie Verwaltungsrauschen. */}
        {kuenftig && (data.agenda_changes?.length ?? 0) > 0 && (
          <AenderungenSection aenderungen={data.agenda_changes!} ksinr={ksinr} onSprung={springe} />
        )}
        {videoCount > 0 && (
          <VideoResultsNotice count={videoCount} videoId={Object.values(videoByItem)[0].video_id} />
        )}
        <DringlichkeitsBlock items={items.filter((it) => it.dringlich)} ksinr={ksinr}
          videoByItem={videoByItem} />
        {items.length === 0 ? (
          <p className="py-2 text-sm text-muted-foreground">
            Für diese Sitzung liegt noch keine Tagesordnung vor. Sobald sie im
            Ratsinformationssystem steht, erscheint sie hier.
          </p>
        ) : (
          <ul className="space-y-0.5">
            {items.filter((it) => !it.dringlich).map((it, i) => (
              <AgendaRow key={i} it={it} query="" ksinr={ksinr}
                bookmarkable={!hasAgendaChildren(it, items)}
                outcome={it.is_public ? outcomeByItem[topKey(it.item_number)] : undefined}
                decisionId={it.is_public ? decisionByItem[topKey(it.item_number)] : undefined}
                videoResult={it.is_public ? videoByItem[videoKey(it.item_number)] : undefined}
                domId={topDomId(ksinr, it.item_number)}
                flash={flashTop === topDomId(ksinr, it.item_number)}
                onVorschau={vorschauId != null ? setGewaehlt : undefined}
                gewaehlt={vorschauId != null && vorschauId === decisionByItem[topKey(it.item_number)]} />
            ))}
          </ul>
        )}
        <AttendanceSection detail={data} />
      </Card>
      {vorschauId != null && (
        // Klebt, damit sie beim Scrollen durch eine lange Tagesordnung neben
        // dem Punkt bleibt. Höher als das Fenster wird sie nicht: Der
        // Wortlaut ist in der Vorschau gekappt.
        <BeschlussVorschau key={vorschauId} id={vorschauId} className="sticky top-6" />
      )}
      </div>
    </div>
  );
}
