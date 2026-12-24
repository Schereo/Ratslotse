"use client";

/* Die neue Seite einer einzelnen Sitzung (Plan `docs/plan-sitzungsseite-kurs.md`,
   Schritt 3, Schalter `sitzung-kurs`). Drei Ansichten derselben Sitzung —
   vorher, währenddessen, nachher —, ein Aufbau:

   1. Tafel (`.hh-tafel`): Kicker, Kurzname, Ort, Aktionen, der gerechnete
      Satz, der „Kurs der Sitzung", „Wichtig in dieser Sitzung".
   2. Tagesordnung als Linie mit Etappen-Bändern und Karten.
   3. Rechts „Wie es weitergeht", „Quellen" und die Etappen zum Springen
      (`stage-nav.tsx`; schmal eine Leiste über den Karten) — auf sehr
      breiten Schirmen mit Beschlüssen hat die `BeschlussVorschau` Vorrang
      (Plan 3.7) und die Karten rücken unter die Liste.

   Alles, was die heutige Seite trägt, bleibt (Plan 3.6): Zurück, Merken,
   Ratsinfo, Protokoll, LiveChip, Änderungen, Video-Hinweis, Dringliches,
   Anwesenheit, der Sprung zum geteilten Punkt (dieselben `topDomId`). */

import { LottiSatz } from "@/components/session/lotti-satz";
import { KiStern } from "@/components/ki-stern";
import Link from "next/link";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  ArrowLeft, ArrowRight, ChevronDown, ExternalLink, FolderOpen, Navigation, NotebookPen, Star,
} from "lucide-react";
import { STAGE_NAV_FROM, StageBar, StageList, stageDomId } from "@/components/session/stage-nav";
import { Course } from "@/components/session/course";
import { LottiErklaert } from "@/components/haushalt/lotti-erklaert";
import { BookmarkButton } from "@/components/bookmark-button";
import { ShareButton } from "@/components/share-button";
import { VideoResultChip, VideoResultsNotice } from "@/components/video-result";
import { BeschlussVorschau } from "@/components/beschluss-vorschau";
import {
  OUTCOME_DOT_CLS, OUTCOME_FILL_CLS, OUTCOME_RING_CLS, OUTCOME_WORD, OutcomeDot, normalizeParty, partyBrand, voteLabel,
} from "@/components/decision-ui";
import {
  AenderungenSection, AttendanceSection, CalendarButton, LiveChip, ergebnisseJeTop, kurzfassung,
  sessionUrl, topDomId, topKey, videoKey,
} from "@/components/tagesordnung";
import { Aufklapp } from "@/components/aufklapp";
import { courseIcon, COURSE_LOCK_ICON, COURSE_START_ICON } from "@/lib/course-icons";
import type { CourseItem, CourseStage, SessionCourse } from "@/lib/course";
import {
  againOnAgenda, firstSentence, formalActTitle, groupFormalActs, onwardStops, outcomeCounts, priorStations,
  roughlyIn, sessionKicker, type SessionPhase, sessionPhase, shortDay, splitNumber,
} from "@/lib/session-page";
import { archivHref, decisionHref, mappeHref, mitlesenHref, punktHref, sitzungHref } from "@/lib/routes";
import { useAuth } from "@/lib/auth";
import { darfWerkzeuge } from "@/lib/rechte";
import { localTodayISO } from "@/lib/live";
import { useNow } from "@/lib/use-now";
import { useOwnNotes } from "@/lib/own-notes";
import { useFeature } from "@/lib/features";
import { committeeLink, shortCommittee } from "@/lib/committees";
import { formatDate } from "@/components/ui";
import type { AgendaItem, DecisionOutcome, SessionDetail, VideoResult } from "@/lib/types";
import { cn } from "@/lib/utils";
import { risVorlage } from "@/lib/ris";
import { ErklaerBereich, Erklaert, SeitenBegriffe } from "@/components/session/begriffe";

export type SessionWithCourse = SessionDetail & { course: SessionCourse; live_until?: string | null };

const AKTION = "inline-flex min-h-11 items-center justify-center gap-2 rounded-[11px] border px-4 py-2 text-sm font-medium transition-colors duration-fluss focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring [&_svg]:h-4 [&_svg]:w-4 [&_svg]:shrink-0";
const AKTION_PRIMAER = cn(AKTION, "border-primary bg-primary text-primary-foreground hover:bg-primary/90");
const AKTION_SEKUNDAER = cn(AKTION, "border-border bg-card text-foreground hover:bg-accent");
const AKTION_EXTERN = cn(AKTION, "border-dashed border-border bg-card/60 text-foreground hover:bg-accent");
const KICKER = "font-mono text-meta uppercase tracking-[0.06em] text-muted-foreground";

/** Feste Texte (Plan § 4.6). */
const TEXT = {
  // Am KI-Stern statt als Zeile über der Tagesordnung (Tim, 12.11.2026).
  kiVorher: "Automatisch aus Vorlage und Antrag erstellt. Verbindlich sind die Unterlagen im Ratsinfo.",
  kiNachher: "Automatisch erstellt. Verbindlich ist das Protokoll.",
  kiBericht: "Automatisch aus der Live-Übertragung der Sitzung geschrieben. Verbindlich ist das Protokoll.",
  kiWichtig: "Automatisch eingeschätzt: welche Punkte die meisten Menschen in Oldenburg betreffen.",
  anfragen: "Fragen der Mitglieder an die Verwaltung. Ein Beschluss kommt dabei nicht heraus.",
  einwohnerfragen: "Hier können Einwohner*innen dem Ausschuss Fragen stellen.",
  widmung: "Mit einer Widmung wird eine Straße oder ein Weg offiziell zur öffentlichen Straße.",
  formalakt: "Widmung, Einziehung und Umstufung machen einen Zustand amtlich, den es meist schon gibt.",
  gesperrt: "Das Ratsinfo sperrt hier auch die Überschriften. Mehr als die Zahl der Punkte ist nicht öffentlich.",
  nichtoeffentlich: "Nichtöffentlich wird beraten, wenn das öffentliche Wohl oder berechtigte Interessen Einzelner es verlangen, zum Beispiel bei Grundstücken, Personal oder Verträgen.",
};

interface Ctx {
  data: SessionWithCourse;
  ksinr: number;
  phase: SessionPhase;
  itemsByNr: Map<string, AgendaItem>;
  course: SessionCourse;
  outcomeByItem: Record<string, DecisionOutcome | null>;
  decisionByItem: Record<string, number>;
  videoByItem: Record<string, VideoResult>;
  voteByItem: Record<string, string | null>;
  /** Nach dem Protokoll: was beschlossen wurde, in einfachen Worten — vor dem
   *  Kartentext, der die Sitzung noch ankündigt („Der Ausschuss berät …"). */
  decisionTextByItem: Record<string, string | null>;
  flashTop: string | null;
  /** Schalter `punkt-seite`: Karten ohne Beschluss führen auf die Seite des Punkts. */
  punktSeite: boolean;
  antraege: boolean;
  ausDenUnterlagen: boolean;
  /** Flag `sitzung-vorbereitung`: next stops and the date from the calendar. */
  vorbereitung: boolean;
  /** Schalter `mitlesen`: der Einstieg im Kopf (während der Sitzung als Primäraktion). */
  mitlesen: boolean;
  now: Date;
  /** Punkte mit eigener Notiz (nur dass es eine gibt, `lib/own-notes.ts`). */
  notizen: ReadonlySet<string>;
  /** Die Punkte aus dem Link (`?top=`): Karten, die sie einklappen, gehen auf. */
  tops: string[];
}

/** Wohin ein Punkt führt — nur, wo es etwas zu sehen gibt (Tims Wunsch
 *  11.11.2026): zum Beschluss, sonst zur Seite des Punkts, wenn das Backend
 *  eine verspricht (`own_page`: nicht Formalien, Fragestunde, Anfragen,
 *  Mitteilungen). */
function zielVon(ctx: Ctx, nr: string): string | null {
  const decisionId = ctx.decisionByItem[topKey(nr)];
  if (decisionId != null) return decisionHref(decisionId);
  return ctx.punktSeite && ctx.course.items[nr]?.own_page ? punktHref(ctx.ksinr, nr) : null;
}

/** Unter die Kopfzeile und die Etappen-Leiste, nicht dahinter. */
const SPRUNGZIEL = "scroll-mt-32 breit:scroll-mt-20";

export function SessionPage({ data, ksinr, flashTop, tops, weit, zurueckHref, onSprung }: {
  data: SessionWithCourse;
  ksinr: number;
  flashTop: string | null;
  /** Die Punkte aus dem Link — ihr Beschluss steht zuerst in der Vorschau. */
  tops: string[];
  /** Ab `weit` (1680 px) — dann hat die Beschluss-Vorschau rechts Vorrang. */
  weit: boolean;
  /** Ziel von „Zurück zu den Sitzungen“ — fest die Liste, nicht die History:
   *  Wer von einem Punkt kam, landete sonst wieder auf dem Punkt (Tim, 13.11.2026). */
  zurueckHref?: string;
  /** „Zuletzt geändert": jump to an item on this page (s. AenderungenSection). */
  onSprung?: (top: string) => void;
}) {
  const course = data.course;
  const now = useNow();
  const phase = sessionPhase(data, now);
  const { outcomeByItem, decisionByItem, videoByItem } = useMemo(() => ergebnisseJeTop(data), [data]);
  const { voteByItem, decisionTextByItem } = useMemo(() => {
    const votes: Record<string, string | null> = {};
    const texte: Record<string, string | null> = {};
    for (const d of data.decisions ?? []) {
      if (d.kind !== "decision" || !d.item_number) continue;
      const k = topKey(d.item_number);
      votes[k] ??= d.vote ?? null;
      texte[k] ??= d.simple_summary || d.summary || null;
    }
    return { voteByItem: votes, decisionTextByItem: texte };
  }, [data]);
  const itemsByNr = useMemo(() => new Map((data.agenda_items ?? []).map((it) => [it.item_number, it])), [data]);
  const punktSeite = useFeature("punkt-seite");
  const antraege = useFeature("aenderungsantraege");
  const ausDenUnterlagen = useFeature("aus-den-unterlagen");
  const vorbereitung = useFeature("sitzung-vorbereitung");
  const mitlesen = useFeature("mitlesen");
  const notizen = useOwnNotes(ksinr);
  const ctx: Ctx = { data, ksinr, phase, itemsByNr, course, outcomeByItem, decisionByItem, videoByItem, voteByItem, decisionTextByItem, flashTop, punktSeite, antraege, ausDenUnterlagen, vorbereitung, mitlesen, now, notizen, tops };
  const [gewaehlt, setGewaehlt] = useState<number | null>(null);
  const topsKey = tops.join(",");
  useEffect(() => { setGewaehlt(null); }, [topsKey]);
  const beschlussVon = (nr: string) => decisionByItem[topKey(nr)];
  // Der Punkt aus dem Link, sonst der erste mit Beschluss in der Reihenfolge der Tagesordnung.
  const vorgabe = [...tops, ...course.stages.flatMap((s) => s.cells.flatMap((c) => c.items))]
    .map(beschlussVon).find((id) => id != null) ?? null;
  const vorschauId = weit ? (gewaehlt ?? vorgabe) : null;
  const videoCount = Object.keys(videoByItem).length;
  const mitEtappen = course.stages.length >= STAGE_NAV_FROM;

  return (
    <SeitenBegriffe begriffe={data.terms}>
    <div className={vorschauId != null ? "mx-auto max-w-[1600px]" : "mx-auto max-w-[1240px]"}>
      {zurueckHref && (
        <Link href={zurueckHref}
          className="inline-flex min-h-11 items-center gap-2 rounded-lg text-sm text-muted-foreground transition-colors hover:text-foreground focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary">
          <ArrowLeft className="h-4 w-4 shrink-0" /> Zurück zu den Sitzungen
        </Link>
      )}

      <Board ctx={ctx} />

      {phase === "before" && (data.agenda_changes?.length ?? 0) > 0 && (
        <div className="mt-5"><AenderungenSection aenderungen={data.agenda_changes!} ksinr={ksinr} onSprung={onSprung} /></div>
      )}

      <div className={cn(
        "mt-6 grid grid-cols-[minmax(0,1fr)] items-start gap-6",
        vorschauId != null ? "breit:grid-cols-[minmax(0,1fr)_minmax(0,560px)]" : "breit:grid-cols-[minmax(0,1fr)_300px]",
      )}>
        <section aria-labelledby="tagesordnung-titel" className="min-w-0">
          <h2 id="tagesordnung-titel" className="scroll-mt-24 font-display text-xl font-bold text-foreground">Tagesordnung</h2>
          {mitEtappen && <StageBar course={course} className={cn("mt-2", vorschauId == null && "breit:hidden")} />}
          {videoCount > 0 && phase !== "protocol" && (
            <div className="mt-3">
              <VideoResultsNotice count={videoCount} videoId={Object.values(videoByItem)[0].video_id} />
            </div>
          )}
          <Track ctx={ctx} onVorschau={vorschauId != null ? setGewaehlt : undefined} gewaehltId={vorschauId} />
          <div className="mt-4"><AttendanceSection detail={data} /></div>
          {vorschauId != null && <div className="mt-6 grid gap-4 md:grid-cols-3"><SideCards ctx={ctx} /></div>}
        </section>
        {vorschauId != null ? (
          <BeschlussVorschau key={vorschauId} id={vorschauId} className="sticky top-6" />
        ) : (
          // `self-stretch`: Nur in einer Spalte so hoch wie die Tagesordnung
          // bleibt die Etappenliste beim Rollen stehen.
          <aside className="flex flex-col gap-4 breit:self-stretch" aria-label="Zur Sitzung">
            <SideCards ctx={ctx} />
            {mitEtappen && <StageList course={course} className="hidden breit:block" />}
          </aside>
        )}
      </div>
    </div>
    </SeitenBegriffe>
  );
}

/** The way into the session folder, for accounts with the council tools. */
function FolderLink({ ksinr }: { ksinr: number }) {
  const { user } = useAuth();
  if (!useFeature("sitzungsmappe") || !darfWerkzeuge(user)) return null;
  return <Link href={mappeHref(ksinr)} prefetch={false} className={AKTION_SEKUNDAER}><FolderOpen aria-hidden /> Mappe</Link>;
}

function zaehlung(course: SessionCourse): string {
  const teile = [`${course.public_count} öffentlich`];
  if (course.closed_count) teile.push(`${course.closed_count} nichtöffentlich`);
  return teile.join(" · ");
}

// ---------------------------------------------------------------------------
// 1. Tafel

function Board({ ctx }: { ctx: Ctx }) {
  const { data, ksinr, phase, course } = ctx;
  const kurzname = shortCommittee(data.committee);
  const protokollUrl = data.decisions?.find((d) => d.protocol_url)?.protocol_url ?? null;
  const items = data.agenda_items ?? [];
  const hrefFor = useMemo(() => (nr: string) => `#${topDomId(ksinr, nr)}`, [ksinr]);
  const provisional = useMemo(
    () => Object.fromEntries(Object.entries(ctx.videoByItem).map(([k, v]) => [k, v.outcome])),
    [ctx.videoByItem]);
  const results = useMemo(() => ({ outcomeByItem: ctx.outcomeByItem, provisionalByItem: provisional }),
    [ctx.outcomeByItem, provisional]);
  const alleNummern = course.stages.flatMap((s) => s.cells.flatMap((c) => c.items));
  const zaehl = phase === "protocol" ? outcomeCounts(alleNummern, ctx.outcomeByItem) : null;
  const wichtig = alleNummern.filter((nr) => course.items[nr]?.important);
  const mitlesen = ctx.mitlesen && (phase === "live" || (phase === "before" && data.session_date === localTodayISO(ctx.now)));

  return (
    <header aria-labelledby="sitzung-titel" className="print-keep hh-tafel mt-3 rounded-[18px] p-4 [overflow-wrap:anywhere] sm:p-8">
      <div className="flex flex-col gap-x-6 gap-y-4 breit:flex-row breit:items-start breit:justify-between">
        <div className="min-w-0">
          <p className={KICKER}>{sessionKicker(data, ctx.now)}</p>
          <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1">
            <h1 id="sitzung-titel" className="font-display text-[28px] font-bold leading-tight tracking-tight text-foreground sm:text-[32px]">
              {kurzname}
            </h1>
            {phase === "live" && <LiveChip />}
          </div>
          {data.location?.trim() && <p className="mt-1 text-sm text-foreground">{data.location.trim()}</p>}
          {/* Full name and the way to every other session of the committee
              (council archive) — see council/sitzung/view.tsx. */}
          <p className="mt-0.5 text-meta text-muted-foreground">
            {kurzname !== data.committee.trim() && <><span>{data.committee}</span> · </>}
            <Link href={archivHref({ gremium: data.committee.trim() })} prefetch={false}
              className="inline-flex min-h-6 items-center text-primary hover:underline">
              {committeeLink(data.committee)}
            </Link>
          </p>
        </div>
        {/* Schmal zwei je Reihe, sonst nebeneinander rechts oben. */}
        <div role="group" aria-label="Aktionen zur Sitzung"
          className="flex flex-wrap gap-2 *:grow *:basis-[calc(50%-4px)] print:hidden sm:*:grow-0 sm:*:basis-auto breit:flex-none breit:justify-end">
          {/* Mitlesen am Tag der Sitzung und währenddessen, davor der Kalender
              (Plan, Schritt 5). */}
          {mitlesen && (
            <a href={mitlesenHref(ksinr)} className={AKTION_PRIMAER}>
              <Navigation aria-hidden /> Mitlesen
            </a>
          )}
          {phase === "before" && (
            <CalendarButton session={data} agenda={items.map((it) => `${it.item_number} ${it.title}`)}
              className={mitlesen ? AKTION_SEKUNDAER : AKTION_PRIMAER} />
          )}
          {/* For preparing — once the minutes are out, the page itself says more. */}
          {phase !== "protocol" && <FolderLink ksinr={ksinr} />}
          <BookmarkButton target={{ kind: "session", ksinr }} className={AKTION_SEKUNDAER} />
          {/* Teilen ist nie die Hauptaktion: Sitzungen teilt man selten. */}
          <ShareButton path={sitzungHref(ksinr)} label="Teilen" still className={AKTION_SEKUNDAER}
            title={`${data.committee} am ${formatDate(data.session_date)}`} />
          {protokollUrl && (
            <a href={protokollUrl} target="_blank" rel="noreferrer" className={AKTION_EXTERN}>
              Protokoll <ExternalLink aria-hidden />
            </a>
          )}
          <a href={sessionUrl(ksinr)} target="_blank" rel="noreferrer" className={AKTION_EXTERN}>
            Ratsinfo <ExternalLink aria-hidden />
          </a>
        </div>
      </div>

      {course.summary && (
        // Ohne Herkunftszeile darunter (Tims Wunsch 12.11.2026).
        <LottiSatz className="mt-5" text={course.summary} />
      )}

      <div className="mt-6 border-t border-border pt-5">
        <div className="mb-2 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h2 className={KICKER}>Kurs der Sitzung</h2>
          <p className={KICKER}>{zaehlung(course)}</p>
        </div>
        <Course course={course} results={results} hrefFor={hrefFor} />
        {zaehl && zaehl.counts.length > 0 ? (
          <div className="mt-3">
            <p className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-foreground">
              {zaehl.counts.map(([o, n]) => (
                <span key={o} className="inline-flex items-center gap-1.5">
                  <span className={cn("h-2 w-2 rounded-full", OUTCOME_DOT_CLS[o])} aria-hidden />
                  <strong className="font-semibold">{n}</strong> {OUTCOME_WORD[o]}
                </span>
              ))}
            </p>
            <p className="mt-2 max-w-[46rem] text-hinweis text-muted-foreground">
              {zaehl.withResult} von {course.public_count} öffentlichen Punkten haben ein Ergebnis.
            </p>
          </div>
        ) : null}
      </div>

      {wichtig.length > 0 && (
        <div className="mt-6 border-t border-border pt-5">
          <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-4">
            <h2 className={KICKER}>Wichtig in dieser Sitzung</h2>
            <p className={KICKER}>{wichtig.length} von {course.substantive_count}</p>
          </div>
          <div className="scrollbar-none -mx-4 flex snap-x snap-mandatory scroll-px-4 gap-3 overflow-x-auto px-4 pb-1 sm:mx-0 sm:grid sm:snap-none sm:grid-cols-3 sm:overflow-visible sm:px-0">
            {wichtig.map((nr) => <ImportantCard key={nr} ctx={ctx} nr={nr} />)}
          </div>
        </div>
      )}
    </header>
  );
}

/** Was der Punkt ist (Titel) und worum es geht (ein Satz) — die ganze Karte
 *  ist der Link. Bis 23.12.2026 stand der erste Satz der Kurzfassung als
 *  Überschrift da, ohne den Titel: „Der Plan sieht ein Minus vor.“ — welcher
 *  Plan, stand nirgends. */
function ImportantCard({ ctx, nr }: { ctx: Ctx; nr: string }) {
  const item = ctx.course.items[nr];
  const agenda = ctx.itemsByNr.get(nr);
  const Icon = courseIcon(item.icon);
  const key = topKey(nr);
  const outcome = ctx.outcomeByItem[key] ?? null;
  // Bis zum Protokoll sagt der Bericht des Abends, wie es ausging; Kurzfassung
  // und Begründung kennen nur die Vorlage.
  const bericht = outcome ? null : agenda?.report_text ?? null;
  const grund = outcome || bericht ? null : item.important_reason ?? null;
  const text = grund ?? firstSentence(bericht ?? ctx.decisionTextByItem[key] ?? (agenda ? kurzfassung(agenda) : null));
  const kopf = [nr, outcome ? OUTCOME_WORD[outcome] : item.type_label].filter(Boolean).join(" · ");
  return (
    <article className="group/karte relative flex w-[78%] max-w-[300px] flex-none snap-start flex-col rounded-xl border border-border bg-card p-4 shadow-sm transition-[border-color,box-shadow] duration-weg maus:hover:border-primary/45 maus:hover:shadow-md sm:w-auto sm:max-w-none">
      <p className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.07em] text-muted-foreground">
        <span className={cn("flex h-6 w-6 flex-none items-center justify-center rounded-full",
          outcome ? OUTCOME_FILL_CLS[outcome] : "bg-primary text-primary-foreground")}>
          <Icon className="h-3.5 w-3.5" aria-hidden />
        </span>
        <span className="min-w-0 flex-1">{kopf}</span>
        <ArrowRight aria-hidden className={KARTENPFEIL} />
      </p>
      <h3 className="mt-3 text-[15px] font-semibold leading-snug text-foreground [hyphens:auto]" lang="de">
        <a href={zielVon(ctx, nr) ?? `#${topDomId(ctx.ksinr, nr)}`} title={item.short_title}
          className="line-clamp-3 after:absolute after:inset-0 after:rounded-xl focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-ring">
          {item.short_title}
        </a>
      </h3>
      {text && text !== item.short_title && (
        <p className="mt-1.5 text-hinweis text-muted-foreground">
          {text}<KiStern className="ml-1" text={bericht ? TEXT.kiBericht : grund ? TEXT.kiWichtig : outcome ? TEXT.kiNachher : TEXT.kiVorher} />
        </p>
      )}
    </article>
  );
}

/** Das Zeichen, dass eine Karte irgendwohin führt. */
const KARTENPFEIL = "h-4 w-4 flex-none text-muted-foreground transition-[transform,color] duration-fluss ease-out-strong maus:group-hover/karte:text-primary motion-safe:maus:group-hover/karte:translate-x-0.5";

// ---------------------------------------------------------------------------
// 2. Tagesordnung als Linie

function Track({ ctx, onVorschau, gewaehltId }: {
  ctx: Ctx; onVorschau?: (id: number) => void; gewaehltId: number | null;
}) {
  const { course, data } = ctx;
  const stages = course.stages;
  const offen = stages.filter((s) => s.kind !== "closed").length;
  return (
    <ol className="mt-5 [overflow-wrap:anywhere]" aria-label="Tagesordnung nach Etappen">
      <Row rail={<RailMark kind="start" />} line="solid" first>
        <p className="flex min-h-11 items-center gap-2 text-sm">
          <span className="font-mono text-meta uppercase tracking-[0.06em] text-primary">Leinen los</span>
          <span className="text-foreground">{data.session_time ? `Beginn ${data.session_time.slice(0, 5)} Uhr` : "Beginn noch nicht angegeben"}</span>
        </p>
      </Row>
      {stages.map((st, si) => (
        <StageBlock key={si} ctx={ctx} stage={st} index={si}
          lastOpen={si === offen - 1} onVorschau={onVorschau} gewaehltId={gewaehltId} />
      ))}
    </ol>
  );
}

/** Eine Zeile der Linie: links die Schiene mit Zeichen, rechts der Inhalt. */
function Row({ rail, line, first, last, children, dashedAfter }: {
  rail: ReactNode; line: "solid" | "dashed"; first?: boolean; last?: boolean; dashedAfter?: boolean;
  children: ReactNode;
}) {
  return (
    <li className="grid grid-cols-[32px_minmax(0,1fr)] gap-x-2.5 sm:grid-cols-[44px_minmax(0,1fr)] sm:gap-x-4">
      <div className="relative flex justify-center">
        {!first && <span aria-hidden className={cn("absolute left-1/2 top-0 h-6 -translate-x-1/2 border-l-2",
          line === "dashed" ? "border-dashed border-primary/30" : "border-primary/30")} />}
        {!last && <span aria-hidden className={cn("absolute bottom-0 left-1/2 top-6 -translate-x-1/2 border-l-2",
          dashedAfter || line === "dashed" ? "border-dashed border-primary/30" : "border-primary/30")} />}
        <div className="relative z-[1] mt-1">{rail}</div>
      </div>
      <div className="min-w-0 pb-3">{children}</div>
    </li>
  );
}

function RailMark({ kind, icon, important, outcome, provisional, postponed }: {
  kind: "start" | "stage" | "item" | "lock"; icon?: string; important?: boolean;
  outcome?: DecisionOutcome | null; provisional?: boolean; postponed?: boolean;
}) {
  if (kind === "start") {
    return <span className="flex h-8 w-8 items-center justify-center rounded-full bg-primary text-primary-foreground">
      <COURSE_START_ICON className="h-4 w-4" strokeWidth={2.5} aria-hidden /></span>;
  }
  if (kind === "stage") {
    return <span className="mt-2 block h-3.5 w-3.5 rounded-full border-2 border-primary bg-background" aria-hidden />;
  }
  if (kind === "lock") {
    return <span className="flex h-8 w-8 items-center justify-center rounded-full border border-dashed border-muted-foreground/55 bg-background text-muted-foreground">
      <COURSE_LOCK_ICON className="h-4 w-4" aria-hidden /></span>;
  }
  const Icon = courseIcon(icon);
  const size = important ? "h-8 w-8 sm:h-11 sm:w-11" : "h-8 w-8";
  return (
    <span className={cn("relative flex items-center justify-center rounded-full", size,
      important
        ? (outcome && !provisional ? OUTCOME_FILL_CLS[outcome] : "bg-primary text-primary-foreground")
        : cn("bg-card text-muted-foreground", outcome ? cn("border-2", ringFor(outcome)) : "border border-primary/35",
            provisional && "border-dashed"))}>
      <Icon className={important ? "h-5 w-5" : "h-4 w-4"} aria-hidden />
      {postponed && <span aria-hidden className={cn("absolute -right-0.5 -top-0.5 h-[11px] w-[11px] rounded-full border-2 border-background", OUTCOME_DOT_CLS.postponed)} />}
    </span>
  );
}

const ringFor = (o: DecisionOutcome) => OUTCOME_RING_CLS[o];

function StageBlock({ ctx, stage, index, lastOpen, onVorschau, gewaehltId }: {
  ctx: Ctx; stage: CourseStage; index: number; lastOpen: boolean;
  onVorschau?: (id: number) => void; gewaehltId: number | null;
}) {
  if (stage.kind === "closed") {
    return (
      <Row rail={<RailMark kind="lock" />} line="dashed" last>
        <div className="rounded-xl border border-dashed border-border p-4">
          <StageHead ctx={ctx} stage={stage} index={index} count={`${stage.range} · ${stage.count} ${stage.count === 1 ? "Punkt" : "Punkte"}`} bare />
          <p className="mt-2 text-hinweis text-foreground">{TEXT.gesperrt}</p>
          <LottiErklaert className="mt-3" title="Lotti erklärt's einfach" text={TEXT.nichtoeffentlich} />
        </div>
      </Row>
    );
  }
  const nummern = stage.cells.flatMap((c) => c.items);
  const zaehl = stage.kind === "motions"
    ? `${nummern.length} ${nummern.length === 1 ? "Antrag" : "Anträge"}`
    : `${stage.count} ${stage.count === 1 ? "Punkt" : "Punkte"}`;
  // Karten der Etappe: die Formalien als eine (so kommen sie vom Server),
  // gleichartige Formalakte direkt hintereinander zusammen.
  const zusammen: string[][] = stage.cells.some((c) => c.title)
    ? stage.cells.map((c) => (c.title ? c.items : [c.items[0]]))
    : groupFormalActs(stage.cells.map((c) => c.items[0]), (nr) => !!ctx.course.items[nr]?.formal_act);
  const formalLabel = stage.cells.find((c) => c.title)?.label ?? null;
  const letzteKarte = zusammen.length - 1;
  return (
    <>
      <Row rail={<RailMark kind="stage" />} line="solid">
        <StageHead ctx={ctx} stage={stage} index={index} count={zaehl} />
      </Row>
      {zusammen.map((g, gi) => {
        const formal = g.length > 1 && !!ctx.course.items[g[0]]?.formality;
        const akte = g.length > 1 && !formal;
        const erste = ctx.course.items[g[0]];
        const dashedAfter = lastOpen && gi === letzteKarte;
        return (
          <Row key={g.join("|")} line="solid" dashedAfter={dashedAfter}
            rail={<RailMark kind="item" icon={formal ? "formalities" : erste?.icon} important={!formal && !akte && erste?.important}
              outcome={formal || akte ? null : (ctx.outcomeByItem[topKey(g[0])] ?? null)}
              provisional={!formal && !akte && !ctx.outcomeByItem[topKey(g[0])] && !!ctx.videoByItem[videoKey(g[0])]}
              postponed={!formal && !akte && (erste?.postponed ?? 0) > 0} />}>
            {formal ? <FormalitiesCard ctx={ctx} nrs={g} label={formalLabel ?? g[0]} />
              : akte ? <FormalActCard ctx={ctx} nrs={g} onVorschau={onVorschau} />
              : <ItemCard ctx={ctx} nr={g[0]} onVorschau={onVorschau} gewaehlt={gewaehltId != null && ctx.decisionByItem[topKey(g[0])] === gewaehltId} />}
          </Row>
        );
      })}
    </>
  );
}

/** Das Band einer Etappe: Name, Herkunft, Zahl der Punkte. Ihre Nummer trägt
 *  die Kennung — ein Link auf „Ö 6" (nur Überschrift) landet hier. */
function StageHead({ ctx, stage, index, count, bare }: {
  ctx: Ctx; stage: CourseStage; index: number; count: string; bare?: boolean;
}) {
  const nurUeberschrift = !/–/.test(stage.range) && !ctx.course.items[stage.range];
  return (
    <div id={stageDomId(index)} className={cn(SPRUNGZIEL, !bare && "rounded-lg border border-primary/20 bg-primary/[0.07] px-4 py-2")}>
      <div id={nurUeberschrift ? topDomId(ctx.ksinr, stage.range) : undefined}
        className={cn(SPRUNGZIEL, "flex flex-wrap items-baseline justify-between gap-x-4")}>
        <h3 className="font-display text-base font-semibold leading-snug text-foreground sm:text-lg">{stage.name}</h3>
        <p className={KICKER}>{count}</p>
      </div>
      {stage.subtitle && <p className="text-meta text-muted-foreground">{stage.subtitle}</p>}
    </div>
  );
}

/** Der Aufbau einer Karte: schmal Nummer und Zeichen in einer Reihe, der Text
 *  darunter über die ganze Breite; ab `@md` die Nummer als eigene Spalte. */
const KARTE_RASTER = "@md:grid @md:grid-cols-[78px_minmax(0,1fr)] @md:items-baseline @md:gap-x-4";

/** Die große Nummer: „Ö" in Muted, die Zahl in Text (Bricolage 26). */
function BigNumber({ nr, strong }: { nr: string; strong?: boolean }) {
  const { prefix, rest } = splitNumber(nr);
  return (
    <p className="flex-none whitespace-nowrap font-display text-[22px] font-bold leading-none tabular-nums @md:text-[26px]" aria-hidden>
      {prefix && <span className="text-muted-foreground">{prefix} </span>}
      <span className={strong ? "text-primary" : "text-foreground"}>{rest}</span>
    </p>
  );
}

function Chip({ children, tone = "muted" }: { children: ReactNode; tone?: "muted" | "outline" | "primary" | "amber" }) {
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium",
      tone === "outline" && "border border-border bg-card text-foreground",
      tone === "muted" && "rounded-full border border-border bg-muted text-muted-foreground",
      tone === "primary" && "bg-primary/10 text-foreground",
      tone === "amber" && "border border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-300",
    )}>{children}</span>
  );
}

function ItemCard({ ctx, nr, onVorschau, gewaehlt }: {
  ctx: Ctx; nr: string; onVorschau?: (id: number) => void; gewaehlt: boolean;
}) {
  const item: CourseItem | undefined = ctx.course.items[nr];
  const agenda = ctx.itemsByNr.get(nr);
  if (!item || !agenda) return null;
  const key = topKey(nr);
  const outcome = ctx.outcomeByItem[key] ?? null;
  const decisionId = ctx.decisionByItem[key];
  const video = outcome ? undefined : ctx.videoByItem[videoKey(nr)];
  const vote = ctx.voteByItem[key];
  const domId = topDomId(ctx.ksinr, nr);
  const nachher = ctx.phase === "protocol";
  const offen = item.important && nachher;
  const frame = item.type === "question_time" || item.type === "inquiries" || item.type === "announcement";
  const gremium = /^rat\b/i.test(ctx.data.committee.trim()) ? "dem Rat" : "dem Ausschuss";
  // Neben „Angenommen“ stand der Vorschlag der Vorlage: 80 statt 70 Cent fürs
  // Parken, beschlossen waren 75 (Rat 21.12.2026).
  const bericht = outcome ? null : agenda.report_text ?? null;
  const text = bericht ?? (frame
    ? (item.type === "question_time" ? TEXT.einwohnerfragen.replace("dem Ausschuss", gremium)
      : item.type === "inquiries" ? TEXT.anfragen : kurzfassung(agenda))
    : (ctx.decisionTextByItem[key] ?? kurzfassung(agenda)));
  const frueher = priorStations(item.journey, ctx.ksinr, ctx.data.session_date);
  const anlagen = agenda.anlagen?.length ?? 0;
  const vorlageUrl = agenda.kvonr ? risVorlage(agenda.kvonr) : null;
  const partei = item.applicant ? normalizeParty(item.applicant) : null;
  const brand = partei ? partyBrand(partei) : null;
  // Ohne Ziel ist es eine flache Karte — und sieht auch so aus, statt beim
  // Überfahren etwas zu versprechen.
  const ziel = zielVon(ctx, nr);
  const notiz = ctx.punktSeite && ctx.notizen.has(nr);
  // Leise am Fuß statt als Chips im Kopf: Vorlage, wo es schon war, Unterlagen.
  const fuss = [
    agenda.template_number ? `Vorlage ${agenda.template_number}` : null,
    nachher || !frueher.length ? null
      : frueher.length === 1 ? `vorher ${shortCommittee(frueher[0].committee)} ${shortDay(frueher[0].session_date, ctx.data.session_date)}`
      : `vorher in ${frueher.length}\u00a0Sitzungen`,
    nachher || frame || !anlagen ? null : `${anlagen}\u00a0${anlagen === 1 ? "Unterlage" : "Unterlagen"}`,
  ].filter(Boolean).join(" · ");
  const danach = danachText(ctx, nr);

  return (
    <article id={domId}
      className={cn(SPRUNGZIEL, "@container relative rounded-xl border p-4 transition-[border-color,box-shadow] duration-weg",
        ziel
          ? "group/karte bg-card shadow-sm maus:hover:border-primary/45 maus:hover:shadow-md"
          : "border-dashed bg-card/40 shadow-none",
        item.important ? "border-primary/45 ring-1 ring-primary/20" : "border-border",
        ctx.flashTop === domId && "ring-2 ring-primary",
        gewaehlt && "ring-2 ring-primary")}>
      {ziel && (
        // Das Zeichen, dass die Karte irgendwohin führt — rechts oben, unter
        // dem Zeiger rückt es ein Stück vor.
        <ArrowRight aria-hidden className={cn("absolute right-4 top-[1.1rem]", KARTENPFEIL)} />
      )}
      <div className={KARTE_RASTER}>
        <div className={cn("flex flex-wrap items-center gap-x-3 gap-y-1.5 @md:contents", ziel && "pr-7")}>
          <BigNumber nr={nr} strong={item.important} />
          <div className={cn("flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 empty:hidden", ziel && "@md:pr-7")}>
            {outcome && (
              <span className="inline-flex items-center gap-1 text-sm">
                <OutcomeDot outcome={outcome} />
                {vote && <span className="text-sm text-muted-foreground">· {voteLabel(vote)}</span>}
              </span>
            )}
            {video && <VideoResultChip r={video} layout="inline" />}
            {item.type_label && !frame && <Chip tone="outline">{item.type_label}</Chip>}
            {item.important && (
              // Kräftig statt zartblau: der Hinweis ging neben „Entscheidung"
              // unter (Tim, 12.11.2026).
              <span className="inline-flex items-center gap-1 rounded-md bg-primary px-2 py-0.5 text-xs font-semibold text-primary-foreground">
                <Star className="h-3 w-3 fill-current" aria-hidden /> Wichtig
              </span>
            )}
            {!item.important && item.postponed > 0 && (
              <Chip tone="amber">{item.postponed === 1 ? "Schon einmal vertagt" : `${item.postponed}-mal vertagt`}</Chip>
            )}
            {ctx.antraege && item.amendments_label && (
              // Der Weg zu den Anträgen (Plan Vorlagen § 6.2) — über der
              // gestreckten Kartenfläche, damit er selbst antippbar bleibt.
              <a href={`${punktHref(ctx.ksinr, nr)}#antraege`}
                className="relative z-[1] inline-flex min-h-6 items-center gap-1 rounded-md border border-signal/40 bg-signal/[0.06] px-2 text-xs font-medium text-foreground hover:bg-signal/10">
                {item.amendments_label}
              </a>
            )}
            {ctx.ausDenUnterlagen && item.cost_label && (
              <span className="inline-flex items-center rounded-md border border-border bg-card px-2 py-0.5 text-xs font-medium text-foreground">
                {item.cost_label}
              </span>
            )}
            {agenda.dringlich && <span className={cn(KICKER, "text-signal-ink")}>Dringlichkeitsantrag</span>}
          </div>
        </div>
        <div className="mt-2 min-w-0 @md:col-start-2 @md:mt-0">
          <h4 className={cn("@md:mt-1.5 leading-snug text-foreground [hyphens:auto] [overflow-wrap:anywhere] [hyphenate-limit-chars:14_5_5]",
            ziel ? "text-[17px] font-semibold" : "text-base font-medium")} lang="de">
            {ziel ? (
              // Die ganze Karte ist der Link (Plan § 4.2) — über eine
              // gestreckte Fläche, damit Links darin bedienbar bleiben.
              <a href={ziel}
                onClick={decisionId != null && onVorschau
                  ? (e) => { if (!e.metaKey && !e.ctrlKey) { e.preventDefault(); onVorschau(decisionId); } }
                  : undefined}
                className="after:absolute after:inset-0 after:rounded-xl focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-ring">
                {item.short_title}
              </a>
            ) : item.short_title}
          </h4>
          {item.applicant && (
            <p className="mt-1 flex flex-wrap items-center gap-1.5 text-sm text-muted-foreground">
              {brand && <span className="h-2 w-2 rounded-full" style={{ backgroundColor: brand.bg }} aria-hidden />}
              <span className="font-semibold text-foreground">{item.applicant}</span>
            </p>
          )}
          {text && (!item.important || !nachher || offen) && (
            <ErklaerBereich nurKlick className="mt-2">
              <p className={cn("text-foreground", offen ? "text-lese" : "text-[15px] leading-relaxed text-foreground")}>
                {frame ? text : <Erklaert text={text} punkt={nr} />}
                {(bericht || !frame) && <KiStern className="ml-1" text={bericht ? TEXT.kiBericht : nachher ? TEXT.kiNachher : TEXT.kiVorher} />}
              </p>
            </ErklaerBereich>
          )}
          {item.important && item.important_reason && !nachher && !bericht && (
            <ErklaerBereich nurKlick className="mt-3">
              <p className="rounded-lg border-l-[3px] border-primary bg-primary/[0.07] px-3 py-2 text-hinweis text-foreground">
                <strong className="font-semibold text-primary">Warum wichtig:</strong> <Erklaert text={item.important_reason} punkt={nr} />
                <KiStern className="ml-1" text={TEXT.kiWichtig} />
              </p>
            </ErklaerBereich>
          )}
          {offen && item.journey.length > 1 && <Journey ctx={ctx} item={item} antrag={!agenda.template_number} />}
          {item.next_on_agenda && (
            <div className="mt-3 rounded-xl border border-primary/20 bg-primary/[0.06] px-3 pt-2.5 text-sm">
              <p className="text-foreground">
                Der Punkt {againOnAgenda(item.next_on_agenda, formatDate(item.next_on_agenda.session_date), ctx.now)}.
              </p>
              <a href={sitzungHref(item.next_on_agenda.ksinr, [item.next_on_agenda.item_number])}
                className="relative z-[1] inline-flex min-h-11 items-center gap-1.5 text-sm font-medium text-primary hover:underline">
                Zur Sitzung am {formatDate(item.next_on_agenda.session_date)} <ArrowRight className="h-4 w-4" aria-hidden />
              </a>
            </div>
          )}
          {agenda.anlagen && agenda.anlagen.length > 0 && frame && (
            <ul className="mt-1 flex flex-wrap gap-x-5">
              {agenda.anlagen.map((a, i) => (
                <li key={i}><a href={a.url} target="_blank" rel="noreferrer"
                  className="relative z-[1] inline-flex min-h-9 items-center gap-1.5 text-sm text-primary hover:underline">
                  {a.label} <ExternalLink className="h-3.5 w-3.5 flex-none" aria-hidden /></a></li>
              ))}
            </ul>
          )}
          {!ziel && item.type === "motion" && vorlageUrl && (
            <a href={vorlageUrl} target="_blank" rel="noreferrer"
              className="mt-1 inline-flex min-h-11 items-center gap-1.5 text-sm font-medium text-primary hover:underline">
              Antrag im Ratsinfo <ExternalLink className="h-3.5 w-3.5" aria-hidden />
            </a>
          )}
          {(fuss || danach || notiz) && (
            <p className="mt-2.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-meta text-muted-foreground">
              {(fuss || danach) && (
                <span>{fuss}{fuss && danach && " · "}{danach && <span className="font-medium text-foreground">{fuss ? danach : satzanfang(danach)}</span>}</span>
              )}
              {notiz && (
                <a href={`${punktHref(ctx.ksinr, nr)}#notiz`}
                  className="relative z-[1] inline-flex min-h-6 items-center gap-1 font-medium text-primary hover:underline">
                  <NotebookPen className="h-3.5 w-3.5" aria-hidden /> Deine Notiz
                </a>
              )}
            </p>
          )}
        </div>
      </div>
    </article>
  );
}

const satzanfang = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);

/** „danach Finanzen & Beteiligungen 03.02., Rat 22.02.“ — where the item goes
 *  next. The minutes phase names only what is still ahead. */
function danachText(ctx: Ctx, nr: string): string | null {
  const stopps = onwardStops(ctx.course.items[nr]?.next_stops, ctx.phase === "protocol", ctx.now);
  if (!stopps.length) return null;
  return `danach\u00a0${stopps.map((s) =>
    // Gremium und Tag gehören zusammen in eine Zeile.
    `${shortCommittee(s.committee)}\u00a0${shortDay(s.session_date, ctx.data.session_date)}${s.public ? "" : ", nichtöffentlich"}`).join(", ")}`;
}

function Journey({ ctx, item, antrag }: { ctx: Ctx; item: CourseItem; antrag: boolean }) {
  return (
    <div className="mt-3 border-t border-border/60 pt-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <p className={KICKER}>{antrag ? "Der Weg dieses Antrags" : "Der Weg dieser Vorlage"}</p>
        <p className={KICKER}>{item.journey.length} Stationen</p>
      </div>
      <ol className="mt-2 flex flex-wrap items-center gap-2">
        {item.journey.map((s, i) => {
          const hier = s.ksinr === ctx.ksinr;
          const o = s.outcome as DecisionOutcome | null;
          return (
            <li key={`${s.ksinr}-${i}`} className="flex items-center gap-2">
              {i > 0 && <ArrowRight className="h-3.5 w-3.5 text-muted-foreground" aria-hidden />}
              {/* `z-[1]`: über der gestreckten Kartenfläche, sonst öffnete
                  der Tipp den Beschluss der Karte statt der Station. */}
              <a href={hier ? undefined : sitzungHref(s.ksinr)}
                className={cn("relative z-[1] block rounded-lg border px-3 py-1.5 text-sm",
                  hier ? "border-primary/30 bg-primary/[0.08]" : "border-border bg-card hover:bg-accent")}>
                <span className="block font-medium text-foreground">{shortCommittee(s.committee)}</span>
                <span className="flex items-center gap-1.5 text-meta text-muted-foreground">
                  {formatDate(s.session_date)}
                  {hier ? <span className="text-primary">· diese Sitzung</span>
                    : o && <><span className={cn("h-1.5 w-1.5 rounded-full", OUTCOME_DOT_CLS[o])} aria-hidden />{OUTCOME_WORD[o]}</>}
                </span>
              </a>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

function FormalitiesCard({ ctx, nrs, label }: { ctx: Ctx; nrs: string[]; label: string }) {
  // Ein Link auf „Ö 2" meint eine Zeile IN der Karte: Sie geht dafür auf.
  const verlinkt = nrs.some((nr) => ctx.tops.includes(nr));
  const [offen, setOffen] = useState(verlinkt);
  useEffect(() => { if (verlinkt) setOffen(true); }, [verlinkt]);
  const titel = nrs.map((nr) => ctx.itemsByNr.get(nr)?.title ?? "");
  const teile: string[] = [];
  if (titel.some((t) => /beschlussf/i.test(t))) teile.push("Beschlussfähigkeit");
  if (titel.some((t) => /tagesordnung/i.test(t))) teile.push("Tagesordnung");
  const protokolle = titel.filter((t) => /protokoll/i.test(t) && /Nr\./.test(t)).length;
  if (protokolle || titel.some((t) => /protokoll/i.test(t))) teile.push(protokolle > 1 ? "Protokolle" : "Protokoll");
  // Der Anker des ersten Punkts sitzt an der Karte: Die Boje „Formalien“ führt
  // dorthin, auch solange die Karte zu ist und ihre Zeilen fehlen.
  return (
    <article id={topDomId(ctx.ksinr, nrs[0])} className={cn(SPRUNGZIEL, "@container rounded-xl border border-dashed border-border bg-card/40 px-4 py-3")}>
      <div className={KARTE_RASTER}>
        <BigNumber nr={label} />
        <div className="mt-1 flex flex-wrap items-center justify-between gap-x-4 @md:mt-0">
          <div className="min-w-0">
            <h4 className="text-base font-medium text-foreground">Formalien</h4>
            <p className="text-sm text-muted-foreground">{teile.join(", ")}</p>
          </div>
          <button type="button" onClick={() => setOffen((o) => !o)} aria-expanded={offen}
            className="-mx-2 inline-flex min-h-11 items-center gap-1 rounded-lg px-2 text-sm font-medium text-primary hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
            {nrs.length} Punkte {offen ? "verbergen" : "zeigen"}
            <ChevronDown className={cn("h-4 w-4 transition-transform duration-fluss", offen && "rotate-180")} aria-hidden />
          </button>
        </div>
      </div>
      <Aufklapp offen={offen}>
        <ul className="mt-2 divide-y divide-border/60 border-t border-border/60">
          {nrs.map((nr, i) => (
            <li key={nr} id={i > 0 ? topDomId(ctx.ksinr, nr) : undefined}
              className={cn(SPRUNGZIEL, "flex gap-3 py-2 text-sm", ctx.flashTop === topDomId(ctx.ksinr, nr) && "rounded-lg px-2 ring-2 ring-inset ring-primary")}>
              <span className="w-12 flex-none font-mono text-muted-foreground">{nr}</span>
              <span className="text-foreground">{ctx.itemsByNr.get(nr)?.title}</span>
            </li>
          ))}
        </ul>
      </Aufklapp>
    </article>
  );
}

function FormalActCard({ ctx, nrs, onVorschau }: { ctx: Ctx; nrs: string[]; onVorschau?: (id: number) => void }) {
  const titel = nrs.map((nr) => ctx.itemsByNr.get(nr)?.title ?? "");
  const erste = ctx.course.items[nrs[0]];
  const ergebnisse = nrs.map((nr) => ctx.outcomeByItem[topKey(nr)] ?? null);
  const alleGleich = ergebnisse.every((o) => o && o === ergebnisse[0]);
  // Meist gehen alle zusammen weiter; dann steht es einmal, sonst je Zeile.
  const danach = nrs.map((nr) => danachText(ctx, nr));
  const gemeinsam = danach[0] && danach.every((d) => d === danach[0]) ? danach[0] : null;
  const nurWidmung = titel.every((t) => /widmung/i.test(t)) && !titel.some((t) => /einziehung/i.test(t));
  return (
    <article className="rounded-xl border border-border bg-card p-4 shadow-sm">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        {alleGleich && ergebnisse[0] && <OutcomeDot outcome={ergebnisse[0]} />}
        {erste?.type_label && <Chip tone="outline">{erste.type_label}</Chip>}
        <span className={KICKER}>{nrs[0]} – {nrs[nrs.length - 1]} · {nrs.length} Vorlagen</span>
      </div>
      <h4 className="mt-1.5 text-[17px] font-semibold text-foreground">{formalActTitle(titel)}</h4>
      <p className="mt-1 text-sm text-muted-foreground">{nurWidmung ? TEXT.widmung : TEXT.formalakt}</p>
      {gemeinsam && <p className="mt-1.5 text-meta font-medium text-foreground">{satzanfang(gemeinsam)}</p>}
      <ul className="mt-3 divide-y divide-border/60 border-t border-border/60">
        {nrs.map((nr, i) => {
          const agenda = ctx.itemsByNr.get(nr);
          const item = ctx.course.items[nr];
          const decisionId = ctx.decisionByItem[topKey(nr)];
          const domId = topDomId(ctx.ksinr, nr);
          const ziel = zielVon(ctx, nr);
          const inhalt = (
            <>
              <span className="w-11 flex-none whitespace-nowrap font-display text-lg font-bold text-foreground sm:w-14">
                <span className="text-muted-foreground">{splitNumber(nr).prefix} </span>{splitNumber(nr).rest}
              </span>
              <span className="min-w-0 flex-1">
                <span className="block font-medium text-foreground">{item?.short_title}</span>
                {/* Schlanke Zeilen (Plan § 4.2): Vorlage und höchstens zwei Zeilen
                    Text — nach dem Protokoll, was beschlossen wurde, statt der
                    Ankündigung („Der Ausschuss berät …"). */}
                <span className="line-clamp-2 text-sm text-muted-foreground">
                  {[agenda?.template_number ? `Vorlage ${agenda.template_number}` : null, gemeinsam ? null : danach[i],
                    ctx.decisionTextByItem[topKey(nr)] ?? agenda?.report_text ?? (agenda ? kurzfassung(agenda) : null)].filter(Boolean).join(" · ")}
                </span>
              </span>
              {!alleGleich && ergebnisse[i] && <OutcomeDot outcome={ergebnisse[i]} />}
              {ziel && <ArrowRight className="mt-1.5 h-4 w-4 flex-none text-muted-foreground" aria-hidden />}
            </>
          );
          return (
            <li key={nr} id={domId} className={cn(SPRUNGZIEL, ctx.flashTop === domId && "rounded-lg ring-2 ring-primary")}>
              {ziel ? (
                <a href={ziel}
                  onClick={decisionId != null && onVorschau ? (e) => { if (!e.metaKey && !e.ctrlKey) { e.preventDefault(); onVorschau(decisionId); } } : undefined}
                  className="flex min-h-11 items-start gap-3 py-2 hover:bg-accent/50">{inhalt}</a>
              ) : (
                <div className="flex min-h-11 items-start gap-3 py-2">{inhalt}</div>
              )}
            </li>
          );
        })}
      </ul>
    </article>
  );
}

// ---------------------------------------------------------------------------
// 3. Rechte Spalte

/** Wann das Protokoll kommt — gerechnet im Backend
 *  (`council/protokoll_erwartung.py`), hier nur in Worte gefasst. */
function protokollErwartung(e: Ctx["course"]["protocol_estimate"], now: Date, terminSteht: boolean): string {
  if (!e) return "Kommt meist erst einige Wochen später.";
  const wann = roughlyIn(e.expected, now);
  if (!wann) return "Liegt noch nicht vor.";
  const satz = wann.charAt(0).toUpperCase() + wann.slice(1);
  // Steht der Termin schon daneben oder ist er vorbei, sagt der Satz nur, wann
  // das Protokoll kommt.
  if (e.basis === "next_session" && (terminSteht || e.approval_date.slice(0, 10) < localTodayISO(now))) return `${satz}.`;
  return e.basis === "next_session"
    ? `${satz}. Genehmigt wird es am ${formatDate(e.approval_date)}.`
    : `${satz}, grob geschätzt.`;
}

const SEITENKARTE = "rounded-xl border border-border bg-card p-4 shadow-sm";

function SideCards({ ctx }: { ctx: Ctx }) {
  const { data, phase, ksinr, course, now } = ctx;
  const protokollUrl = data.decisions?.find((d) => d.protocol_url)?.protocol_url ?? null;
  // The calendar knows the date before there is an agenda (and a session to
  // link to) for it.
  const next = course.next_scheduled ? { ...course.next_scheduled, ksinr: null, has_agenda: false } : course.next_session;
  const uhr = next?.session_time ? ` · ${next.session_time.slice(0, 5)} Uhr` : "";
  const termin = ctx.vorbereitung ? next : null;
  // Nur solange die Sitzung noch kommt: Danach ist es keine Ankündigung mehr.
  const genehmigt = course.protocol_estimate?.basis === "next_session"
    && course.protocol_estimate.approval_date.slice(0, 10) === termin?.session_date.slice(0, 10)
    && termin.session_date.slice(0, 10) >= localTodayISO(now);
  const punkt = "absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full";
  const vorbei = phase === "past" || phase === "live";
  return (
    <>
      <section className={SEITENKARTE} aria-labelledby="wie-weiter">
        <h2 id="wie-weiter" className={KICKER}>Wie es weitergeht</h2>
        {phase === "protocol" ? (next ? (
          <div className="mt-2 text-sm">
            <p className="text-muted-foreground">Nächste Sitzung</p>
            <p className="font-medium text-foreground">
              {formatDate(next.session_date)}{uhr}
            </p>
            {next.location && <p className="text-muted-foreground">{next.location}</p>}
            {next.ksinr != null && (
              <Link href={sitzungHref(next.ksinr)}
                className="mt-1 inline-flex min-h-11 items-center gap-1.5 font-medium text-primary hover:underline">
                {next.has_agenda ? "Zur Tagesordnung" : "Zur Sitzung"} <ArrowRight className="h-4 w-4" aria-hidden />
              </Link>
            )}
          </div>
        ) : (
          <p className="mt-2 text-sm text-muted-foreground">Die nächste Sitzung steht noch nicht im Kalender.</p>
        )) : (
          <ol className="mt-3 space-y-3 border-l-2 border-primary/30 pl-4 text-sm">
            <li className="relative">
              <span aria-hidden className={cn(punkt, vorbei ? "bg-primary" : "border-2 border-primary bg-card")} />
              <span className="block font-medium text-foreground">Sitzung</span>
              <span className="text-muted-foreground">{phase === "live" ? "Läuft gerade." : formatDate(data.session_date)}</span>
            </li>
            {termin && (
              <li className="relative">
                <span aria-hidden className={cn(punkt, "border-2 border-primary/50 bg-card")} />
                <span className="block font-medium text-foreground">Nächste Sitzung</span>
                <span className="text-muted-foreground">
                  {termin.ksinr != null
                    ? <Link href={sitzungHref(termin.ksinr)} className="textlink">{formatDate(termin.session_date)}{uhr}</Link>
                    : `${formatDate(termin.session_date)}${uhr}`}
                  {genehmigt ? ". Dort wird das Protokoll genehmigt." : ""}
                </span>
              </li>
            )}
            <li className="relative">
              <span aria-hidden className={cn(punkt, "border-2 border-primary/50 bg-card")} />
              <span className="block font-medium text-foreground">Protokoll</span>
              <span className="text-muted-foreground">{protokollErwartung(course.protocol_estimate, now, genehmigt)}</span>
            </li>
            <li className="relative">
              <span aria-hidden className={cn(punkt, "border-2 border-primary/50 bg-card")} />
              <span className="block font-medium text-foreground">Ergebnisse</span>
              <span className="text-muted-foreground">Stehen dann hier an jedem Punkt.</span>
            </li>
          </ol>
        )}
      </section>

      <section className={SEITENKARTE} aria-labelledby="quellen">
        <h2 id="quellen" className={KICKER}>Quellen</h2>
        <ul className="mt-2 space-y-2">
          {protokollUrl && <Quelle href={protokollUrl} titel="Protokoll der Sitzung" text="PDF im Ratsinfo der Stadt Oldenburg" />}
          <Quelle href={sessionUrl(ksinr)} titel="Sitzung im Ratsinfo" text="Tagesordnung, Vorlagen und Anlagen" />
        </ul>
      </section>
    </>
  );
}

function Quelle({ href, titel, text }: { href: string; titel: string; text: string }) {
  return (
    <li>
      <a href={href} target="_blank" rel="noreferrer"
        className="block rounded-lg border border-dashed border-border p-3 hover:bg-accent">
        <span className="flex items-center justify-between gap-2 text-quelle font-medium text-foreground">
          {titel} <ExternalLink className="h-4 w-4 flex-none text-muted-foreground" aria-hidden />
        </span>
        <span className="text-meta text-muted-foreground">{text}</span>
      </a>
    </li>
  );
}
