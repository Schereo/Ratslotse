"use client";

import { BeschlussVorschau, istVorschauKlick } from "@/components/beschluss-vorschau";
import { useWeit } from "@/lib/use-ultra";
import { Fragment, useEffect, useMemo, useRef, useState, useCallback, Suspense } from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import { useSearchParams, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink, ArrowRight, ChevronDown, ChevronRight, SlidersHorizontal, Users, Sparkles, Split, X, CalendarPlus, Paperclip, MapPin } from "lucide-react";
import { AbrufFehler } from "@/components/abruf-fehler";
import { api, qs, ApiError } from "@/lib/api";
import { reportUiEvent } from "@/lib/ui-events";
import { fragenHref, decisionHref, ortHref, punktHref, sitzungHref } from "@/lib/routes";
import { ownPageItems, type SessionCourse } from "@/lib/course";
import { STAFFEL, staffelStil } from "@/components/staffel";
import { Aufklapp } from "@/components/aufklapp";
import { useDebounce } from "@/lib/use-debounce";
import { offerIcs } from "@/lib/ics";
import {
  AgendaAenderung, AgendaRowItem, CouncilSession, SessionDetail, AgendaItem, CouncilDecision, VideoResult,
} from "@/lib/types";
import { VideoResultChip, VideoResultsNotice } from "@/components/video-result";
import {
  Badge, Button, Card, CardListSkeleton, EmptyState, PageHeader, Pagination, Segmented, Select,
  Sheet, SheetContent, SheetTitle, SheetTrigger, Spinner, formatDate, toast,
} from "@/components/ui";
import { OutcomeBadge, OutcomeDot, ImportanceBadge, normalizeParty, PartyAttendanceBadge } from "@/components/decision-ui";
import { CommitteeName } from "@/components/committee-name";
import { shortCommittee, committeeIcon } from "@/lib/committees";
import { isLiveNow, isStadtrat, liveItemKeys, liveSpeakerText, liveStateFresh, LIVE_REFRESH_MS } from "@/lib/live";
import { reportBadgeEvent } from "@/components/badges";
import { SitzungspauseBanner } from "@/components/sitzungspause-banner";
import { CardFooter, subvoteLabel } from "@/components/council-search/decision-parts";
import { FilterChip, FilterChipRow, FilterFields, activeFilters } from "@/components/council-search/filters";
import { SearchBox } from "@/components/council-search/search-box";
import { SearchView } from "@/components/council-search/search-view";
import { TopicHitCard } from "@/components/council-search/topic-hits";
import { PAGE_SIZE, useDecisionSearch } from "@/components/council-search/use-decision-search";
import { AnalysisTab } from "@/components/council-analysis";
import { FrageChips, frageLink } from "@/components/frage-chips";
import { chipMerken } from "@/lib/chip-frage";
import { highlightQueryFor } from "@/lib/frage-erkennung";
import { Highlight } from "@/components/highlight";
import { GrosseThemen } from "@/components/grosse-themen";
import { useConfigPending, useFeature } from "@/lib/features";
import { Skeleton, TableSkeleton } from "@/components/ui/skeleton";
import { cn, relativerTag, wochentagKurz } from "@/lib/utils";
import { useHeute } from "@/lib/use-heute";
import { usePrefetchRoute } from "@/lib/route-prefetch";
import { useMerker } from "@/lib/use-merker";
import { merkeSuchtreffer } from "@/lib/use-suchkontext";
import { BookmarkButton } from "@/components/bookmark-button";
import { ShareButton } from "@/components/share-button";
import {
  AenderungenSection, AgendaRow, AttendanceSection, DringlichkeitsBlock, agendaNumber,
  CalendarButton, DateTile, LiveChip, ergebnisseJeTop, hasAgendaChildren, itemMatches, rolleZu, sessionUrl, topDomId, topKey,
  useTopSprung, videoKey,
  useTopsAusLink,
} from "@/components/tagesordnung";

/* Themen kommt erst, wenn der Reiter offen ist: Statisch eingebunden lud und
   parste die Suche — der Standard-Reiter — den Code aller Reiter mit (11/2026:
   rund 17 KB gzip). Die Analyse teilt sich selbst auf (council-analysis.tsx). */
const EntitiesTab = dynamic(
  () => import("@/components/council-entities").then((m) => m.EntitiesTab),
  { loading: () => <div className="mt-4"><TableSkeleton rows={8} cols={3} /></div> },
);

type Scope = "all" | "upcoming" | "recent";
type Tab = "sessions" | "decisions" | "themen" | "analysis";


function DecisionCard({ d, query, rang = 0, suchadresse, onVorschau, gewaehlt = false }: {
  d: CouncilDecision; query: string; rang?: number; suchadresse: string;
  /** Breite Schirme: Ein schlichter Klick zeigt den Treffer in der Vorschau
   *  daneben (components/beschluss-vorschau.tsx) statt auf der ganzen Seite. */
  onVorschau?: (id: number) => void;
  gewaehlt?: boolean;
}) {
  const isSub = d.kind === "subvote";
  const sub = d.subvote_summary;
  const locationMatches = d.location_matches ?? [];
  // Bis zu 50 Treffer je Seite, jeder mit eigener `suche=`-Adresse: nicht
  // jeden einzeln vorladen, sondern die Route einmal (lib/route-prefetch.ts).
  usePrefetchRoute(decisionHref(d.id));
  const primaryLocation = locationMatches[0];
  const locationProfileId = primaryLocation?.place_id ?? primaryLocation?.local_area_id;
  const router = useRouter();
  const sp = useSearchParams();
  // 5a/I-08: aus der Trefferkarte direkt ins Ratsgespräch — die Frage steht
  // vorbefüllt im Composer, gesendet wird bewusst erst per Hand.
  const dazuFragen = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    router.push(fragenHref({ q: `Erzähl mir mehr zu „${d.title ?? ""}".` }));
  };
  return (
    // Die Treffer laufen der Reihe nach ein, statt als Block dazustehen — bei
    // einer neuen Suche oder einer neuen Seite montiert React sie ohnehin neu
    // (`key` ist die Beschluss-ID), die Bewegung läuft also genau dann, wenn
    // sich die Liste wirklich ändert.
    <Link
      id={`beschluss-${d.id}`}
      href={`${decisionHref(d.id)}&suche=${encodeURIComponent(`${suchadresse}#beschluss-${d.id}`)}`}
      prefetch={false}
      onClick={(e) => {
        if (query) reportUiEvent("search_hit_opened");
        if (onVorschau && istVorschauKlick(e)) {
          e.preventDefault();
          onVorschau(d.id);
          return;
        }
        merkeSuchtreffer(suchadresse, e.currentTarget);
      }}
      aria-current={gewaehlt || undefined}
      className={cn("block rounded-xl", STAFFEL)} style={staffelStil(rang)}
    >
      {/* Design 22a: drei feste Zonen statt verstreuter Elemente — Statuszeile
          (Ergebnis-Punkt + „Wichtig" zusammen, Chevron rechts; Gremium·Datum·TOP
          als ruhige zweite Zeile) → Titel + 2-Zeilen-Auszug → Fußzeile
          (Abstimmung + Antrag links, Betrag als betonter rechter Anker). Subvote
          bleibt ohne Akzent-Border (RL-102), nur „Teilabstimmung"-Zeile + Tönung. */}
      {/* The selection frame sits on the card, not on the link: the card lifts on
          hover, and a frame around the link would stay behind. */}
      <Card className={cn(
        "card-interactive group overflow-hidden p-0",
        isSub && "bg-muted/30",
        gewaehlt && "border-primary ring-1 ring-primary hover:border-primary",
      )}>
        <div className="p-4">
          {/* Zone 1 — Statuszeile */}
          <div className="flex items-start justify-between gap-3">
            <div className="flex min-w-0 flex-wrap items-center gap-x-2.5 gap-y-1">
              <OutcomeDot outcome={d.outcome} />
              {!isSub && <ImportanceBadge score={d.importance} />}
            </div>
            <span className="flex shrink-0 items-center gap-1">
              <button type="button" onClick={dazuFragen} title="Im Ratsgespräch dazu fragen"
                aria-label={`Im Ratsgespräch zu „${d.title ?? ""}" fragen`}
                className="rounded-md p-1 text-muted-foreground opacity-60 transition-opacity hover:bg-muted hover:text-primary focus:opacity-100 sm:opacity-0 sm:group-hover:opacity-100">
                <Sparkles className="h-4 w-4" aria-hidden />
              </button>
              <ChevronRight className="mt-0.5 h-5 w-5 shrink-0 text-muted-foreground/40 transition-transform group-hover:translate-x-0.5 group-hover:text-primary" />
            </span>
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            {isSub
              ? `Teilabstimmung · TOP ${d.parent_item}`
              : `${shortCommittee(d.committee)} · ${formatDate(d.session_date)}${d.item_number ? ` · TOP ${d.item_number}` : ""}`}
          </p>

          {/* Zone 2 — Titel + Auszug */}
          <h2 className="mt-2 hyphens-auto font-medium text-foreground">
            <Highlight text={d.title ?? ""} query={query} />
          </h2>
          {d.official_text && (
            <p className="mt-1 line-clamp-2 text-sm leading-relaxed text-muted-foreground">
              <Highlight text={d.official_text} query={query} />
            </p>
          )}
          {primaryLocation && (
            <div className="mt-3 flex items-start gap-2 rounded-lg bg-primary/5 px-2.5 py-2 text-xs">
              <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" aria-hidden />
              <div className="min-w-0">
                <p className="text-foreground">
                  <span className="font-medium">Ortsbezug:</span>{" "}
                  {locationMatches.slice(0, 2).map((match) => match.name).join(", ")}
                  {locationMatches.length > 2 ? ` +${locationMatches.length - 2}` : ""}
                  <span className="text-muted-foreground"> · {primaryLocation.district}</span>
                  {locationProfileId && (
                    <button type="button" onClick={(event) => {
                      event.preventDefault(); event.stopPropagation(); router.push(ortHref(locationProfileId));
                    }} className="ml-1 font-medium text-primary hover:underline">
                      Ortsprofil
                    </button>
                  )}
                </p>
                <p className="mt-0.5 line-clamp-1 text-muted-foreground">
                  Fundstelle: „{primaryLocation.evidence}“
                </p>
              </div>
            </div>
          )}

          {/* Zone 3 — Fußzeile */}
          <CardFooter d={d} />
        </div>

        {/* Design 23a: Änderungsanträge hängen als Kontext-Unterzeile am
            Ursprungsbeschluss, statt als eigene Treffer zu erscheinen. */}
        {sub && sub.count > 0 && (
          <div className="flex items-center gap-2 border-t border-border bg-muted/30 px-4 py-2.5 text-sm text-muted-foreground">
            <Split className="h-3.5 w-3.5 shrink-0 -scale-x-100" />
            <span className="min-w-0 flex-1 truncate">{subvoteLabel(sub)}</span>
            <ChevronRight className="h-4 w-4 shrink-0 text-muted-foreground/40" />
          </div>
        )}
      </Card>
    </Link>
  );
}

function DecisionsTab({ committees }: { committees: string[] }) {
  const s = useDecisionSearch({ grouped: false });
  const {
    suchadresse, q, query, setQ, setUrlParam, setUrlParams, mode, isReport, outcome, field, party, committee,
    district, topicId, topicName, activeFilterCount, decisions, total, totalLabel, noun, otherCategoryTotal,
    correctedQuery, topicHits, loading, ladeFehler, page, totalPages, changePage, listRef, frageHinweis,
  } = s;
  const router = useRouter();
  const [filtersOpen, setFiltersOpen] = useState(false);
  // Vorschau-Spalte ab `weit`: der gewählte Treffer, sonst der erste. Ein
  // gewählter, der nach neuem Suchen nicht mehr in der Liste steht, fällt
  // still auf den ersten zurück.
  const weit = useWeit();
  const [gewaehlt, setGewaehlt] = useState<number | null>(null);
  const vorschauId = weit && decisions.length > 0
    ? (decisions.some((d) => d.id === gewaehlt) ? gewaehlt : decisions[0].id)
    : null;
  // The same event as in the new list (`suche-vorgaenge`), so the two compare.
  const trefferGeoeffnet = () => { if (query) reportUiEvent("search_hit_opened"); };

  return (
    <div>
      {/* RL-501: großes Suchfeld über der Liste, Filter als Chip-Zeile
          (Desktop: Popover-Chips; mobil bleibt das Bottom-Sheet). */}
      <div className="mt-3">
        <SearchBox
          large
          withHistory
          tour="beschluss-suche"
          placeholder={isReport ? "Berichte durchsuchen…" : "Suchen (z. B. Haushalt, Radwege)…"}
          value={q}
          onChange={(v) => { setQ(v); }}
        />
      </div>

      <FilterChipRow s={s} committees={committees} />

      <div className="mt-3 md:hidden">
        <Sheet open={filtersOpen} onOpenChange={setFiltersOpen}>
          <SheetTrigger asChild>
            <Button variant="secondary" size="sm" className="w-full">
              <SlidersHorizontal /> Filter & Sortierung{activeFilterCount > 0 ? ` (${activeFilterCount})` : ""}
            </Button>
          </SheetTrigger>
          <SheetContent side="bottom" className="p-5">
            <SheetTitle>Filter & Sortierung</SheetTitle>
            <p className="pb-4 pr-8 font-display text-lg font-semibold text-foreground" aria-hidden>
              Filter & Sortierung
            </p>
            <FilterFields s={s} committees={committees} />
            <Button className="mt-5 w-full" onClick={() => setFiltersOpen(false)}>
              {loading ? "Ergebnisse anzeigen" : `${totalLabel} ${noun} anzeigen`}
            </Button>
          </SheetContent>
        </Sheet>
        {activeFilterCount > 0 && (
          <div className="mt-2.5 flex flex-wrap gap-1.5">
            {activeFilters(s).map((f) => <FilterChip key={f.key} label={f.label} onClear={f.clear} />)}
          </div>
        )}
      </div>

      {/* Ganze Fragen direkt an „Frag den Rat“ durchreichen statt sie ungelenk
          in „Was wurde zu ‚…‘ entschieden?“ einzupacken (Nutzungsanalyse 12/2026). */}
      {frageHinweis ? (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-primary/25 bg-primary/[0.04] px-4 py-3">
          <div className="flex min-w-0 items-start gap-2.5">
            <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-signal-ink" aria-hidden />
            <div className="min-w-0">
              <p className="text-sm font-medium text-foreground">
                Klingt nach einer Frage — „Frag den Rat“ antwortet direkt mit Quellen.
              </p>
              <p className="mt-0.5 text-xs text-muted-foreground [overflow-wrap:anywhere]">
                „{query}“
              </p>
            </div>
          </div>
          <Link
            href={frageLink(query)}
            prefetch={false}
            onClick={() => { chipMerken(query); reportUiEvent("search_question_taken"); }}
            className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-lg bg-signal px-3.5 text-sm font-medium text-signal-foreground transition-opacity hover:opacity-90 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
          >
            <Sparkles className="h-4 w-4" aria-hidden />
            Frag den Rat
          </Link>
        </div>
      ) : (
        <FrageChips className="mt-4" fragen={query.trim()
          ? [`Was wurde zu „${query.trim()}“ entschieden?`, `Was hat der Rat zuletzt zu ${query.trim()} beschlossen?`]
          : ["Was hat der Rat zuletzt beschlossen?", "Welche Beschlüsse betreffen Familien in Oldenburg?"]} />
      )}

      {party && (
        <div className="mt-4 flex items-center gap-2 text-sm">
          <span className="text-muted-foreground">Anträge von:</span>
          <button
            type="button"
            onClick={() => setUrlParam("party", "")}
            className="inline-flex items-center gap-1 rounded-md bg-primary px-2.5 py-1 text-xs font-medium text-primary-foreground transition-opacity hover:opacity-90"
          >
            {party} <X className="h-3 w-3" />
          </button>
        </div>
      )}

      {/* Vor der ersten Eingabe: die gestalteten Themenseiten, die sonst nur
          findet, wer ihren Namen schon kennt. Mit Suche oder Filter weg. */}
      {!query && !party && !topicId && activeFilterCount === 0 && page === 1 && <GrosseThemen className="mt-6" />}

      {/* `aria-busy` statt eines Skeletts: Solange schon Treffer dastehen,
          bleiben sie stehen und werden nur leiser (s. `.liste-laedt` in
          globals.css) — sonst springt die Seitenhöhe beim Blättern zweimal.
          Das Skelett bleibt für den Fall, dass es nichts zu halten gibt. */}
      <div
        ref={listRef}
        tabIndex={-1}
        aria-busy={loading || undefined}
        className={cn("mt-6 outline-none", loading && decisions.length > 0 && "liste-laedt")}
      >
        {loading && decisions.length === 0 ? (
          <CardListSkeleton rows={5} />
        ) : ladeFehler && decisions.length === 0 ? (
          <AbrufFehler error={ladeFehler} was="Die Beschlussliste" onRetry={s.nochmalLaden} />
        ) : decisions.length === 0 ? (
          <EmptyState
            mascot="search"
            title={mode === "all" ? "Keine Beschlüsse oder Berichte gefunden" : isReport ? "Keine Berichte gefunden" : "Keine Beschlüsse gefunden"}
            hint={
              otherCategoryTotal > 0 && query
                ? `In ${isReport ? "den Beschlüssen" : "Berichten & Mitteilungen"} gibt es ${otherCategoryTotal} ${otherCategoryTotal === 1 ? (isReport ? "Treffer" : "Bericht") : (isReport ? "Treffer" : "Berichte")} zu „${query}“. Oder frag den Rat direkt.`
                : "Probiere andere Suchbegriffe oder Filter. Oder frag den Rat — dort werden auch ähnlich formulierte Beschlüsse gefunden."
            }
            action={
              <div className="flex flex-wrap items-center justify-center gap-2">
                {otherCategoryTotal > 0 && query && (
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => setUrlParams({ cat: "", outcome: "" })}
                  >
                    {isReport
                      ? `${otherCategoryTotal} ${otherCategoryTotal === 1 ? "Beschluss" : "Beschlüsse"} anzeigen`
                      : `Auch ${otherCategoryTotal} ${otherCategoryTotal === 1 ? "Bericht" : "Berichte"} anzeigen`}
                  </Button>
                )}
                <Button
                  variant="signal"
                  size="sm"
                  onClick={() => {
                    if (query) chipMerken(query);
                    router.push(query ? frageLink(query) : fragenHref());
                  }}
                >
                  <Sparkles /> Frag den Rat
                </Button>
              </div>
            }
          />
        ) : (
          // Ab `weit` steht der gewählte Treffer als Vorschau daneben (Tims
          // Entscheidung 24.09.2026, docs/plan-breite-schirme.md PR 7) —
          // vorher liefen die Trefferzeilen bei 21:9 über 1.500 px, und jeder
          // Blick in einen Beschluss hieß: Seite wechseln, zurück, suchen.
          <div className={vorschauId != null ? "grid grid-cols-[minmax(0,1fr)_minmax(0,560px)] items-start gap-6" : undefined}>
          <div className="min-w-0 space-y-2.5">
            {/* Design 29a (P7): Sehende sehen die Zahl — beim Filtern oder
                Blättern wechselte die Liste für Vorleseprogramme lautlos.
                Dieselbe Bauform wie die KI-Antwort (council-qa.tsx): eine
                unsichtbare Zeile, die die Änderung ansagt. */}
            <p className="sr-only" role="status" aria-live="polite">
              {loading
                ? "Vorgänge werden geladen"
                : `${totalLabel} ${noun} gefunden${query ? ` zu ${query}` : ""}`
                  + (totalPages > 1 ? `, Seite ${page} von ${totalPages}` : "")}
            </p>
            {/* RL-F07: Trefferzeile gleitet bei Filterwechsel neu ein (key-Remount). */}
            <div className="flex flex-wrap items-center gap-2">
              <p key={`${total}|${query}|${outcome}|${field}|${committee}|${district}`} className="animate-fade-up text-sm font-medium text-muted-foreground">
                {totalLabel} {noun}
                {query && <> zu <strong className="font-semibold text-foreground">{correctedQuery || query}</strong></>}
              </p>
              {correctedQuery && query && (
                <span className="text-xs text-muted-foreground">
                  (statt „{query}“)
                </span>
              )}
              {otherCategoryTotal > 0 && query && mode !== "all" && (
                <button
                  type="button"
                  onClick={() => setUrlParams({ cat: "", outcome: "" })}
                  className="inline-flex min-h-6 items-center gap-1 rounded-full border border-primary/30 bg-primary/[0.05] px-2.5 py-0.5 text-xs font-medium text-primary transition-colors hover:bg-primary/[0.1]"
                >
                  {mode === "vote"
                    ? `+ ${otherCategoryTotal} ${otherCategoryTotal === 1 ? "Bericht" : "Berichte"} anzeigen`
                    : `+ ${otherCategoryTotal} ${otherCategoryTotal === 1 ? "Beschluss" : "Beschlüsse"} anzeigen`}
                </button>
              )}
              {/* Design 28a/S4: sichtbar und abwählbar — sonst wüsste niemand,
                  warum die Liste kürzer ist als sonst. */}
              {topicId && (
                <button
                  type="button"
                  onClick={() => setUrlParam("topic", "")}
                  className="inline-flex items-center gap-1.5 rounded-full bg-primary/10 px-2.5 py-1 text-xs font-medium text-primary transition-colors hover:bg-primary/15"
                >
                  Thema: {topicName || `#${topicId}`}
                  <X className="h-3 w-3" aria-hidden />
                  <span className="sr-only">Themenfilter entfernen</span>
                </button>
              )}
              {/* Blättern klein am rechten Rand der Zählerzeile (Tims Wunsch
                  12.08.) — die große, mittige Leiste oben wirkte wie ein
                  eigener Inhaltsblock. Unten bleibt sie in voller Größe. */}
              <Pagination compact page={page} totalPages={totalPages}
                onChange={(p) => changePage(p, false)} className="ml-auto" />
            </div>
            {topicHits.map((t) => <TopicHitCard key={t.slug} hit={t} onOpen={trefferGeoeffnet} />)}
            {decisions.map((d, i) => <DecisionCard key={d.id} d={d} query={highlightQueryFor(query, correctedQuery)} rang={i} suchadresse={suchadresse}
              onVorschau={vorschauId != null ? setGewaehlt : undefined} gewaehlt={d.id === vorschauId} />)}
            <Pagination page={page} totalPages={totalPages} onChange={changePage} className="pt-2" />
          </div>
          {vorschauId != null && (
            <BeschlussVorschau key={vorschauId} id={vorschauId} onOeffnen={trefferGeoeffnet} className="sticky top-6" />
          )}
          </div>
        )}
      </div>
    </div>
  );
}

/** Jahres-Trenner in der Sitzungsliste.
 *
 *  Die Liste reicht bis 2018 zurück, die Kachel zeigt aber nur „JUN 29". Wer
 *  weit scrollte, sah irgendwann wieder Juni und konnte nicht sagen, ob das
 *  dieses Jahr ist oder 2021. Der Trenner steht am Kopf jeder Gruppe — auch
 *  ganz oben, damit die Antwort nie erst nach dem ersten Wechsel kommt. */
/** Derselbe In-Seiten-Link wie auf der Wochenkarte: Die Liste klappt die
 *  Sitzung auf und hebt den Punkt hervor (`targetKsinr`/`flashTop`). */
function topHref(ksinr: number, itemNumber: string) {
  return `/council?tab=sessions&ksinr=${ksinr}` +
    (itemNumber ? `&top=${encodeURIComponent(itemNumber)}` : "");
}

/** Die wichtigsten Punkte einer Sitzung in der zugeklappten Karte — vom
 *  Server bewertet (`CouncilStore.sitzungs_highlights`, dieselbe Schwelle wie
 *  die Wochenkarte). Ein hervorgehobener Punkt (`top`) trägt seinen Grund;
 *  ein Treffer zum eigenen Thema den Themennamen in Signal-Orange. */
function SessionHighlights({ punkte, ksinr, onOpen }: {
  punkte: NonNullable<CouncilSession["highlights"]>; ksinr: number;
  /** Also called when the link leads to the address already open — then the
   *  address does not change and nobody else would open the agenda. */
  onOpen: (itemNumber: string) => void;
}) {
  return (
    <ul className="space-y-1 border-t border-border px-3 pb-3 pt-2.5">
      {punkte.map((p) => (
        <li key={p.item_number}>
          <Link
            href={topHref(ksinr, p.item_number)}
            onClick={(e) => { if (!e.metaKey && !e.ctrlKey && !e.shiftKey) onOpen(p.item_number); }}
            className={cn(
              "flex items-start gap-2.5 rounded-lg px-2 py-1.5 transition-colors hover:bg-accent/60",
              p.top && "border border-primary/[0.12] bg-primary/[0.04] hover:bg-primary/[0.07]",
            )}
          >
            <span className={cn(
              "mt-[7px] h-1.5 w-1.5 shrink-0 rounded-full",
              p.topic_name ? "bg-signal" : p.top ? "bg-primary" : "bg-muted-foreground/50",
            )} />
            <span className="min-w-0 flex-1">
              {(p.topic_name || p.top) && (
                <span className={cn(
                  "mb-0.5 block font-mono text-[9px] font-semibold uppercase tracking-[0.11em]",
                  p.topic_name ? "text-signal-ink" : "text-primary",
                )}>
                  {p.topic_name ? `Dein Thema · ${p.topic_name}` : p.dringlich ? "Dringlichkeitsantrag" : "Wichtiger Punkt"}
                </span>
              )}
              <span className={cn("block text-[13px] leading-snug text-foreground", p.top && "font-semibold")}>
                {p.titel_kurz || p.title}
              </span>
              {p.top && p.wichtig_grund && (
                <span className="mt-0.5 block text-[11.5px] leading-relaxed text-muted-foreground">{p.wichtig_grund}</span>
              )}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

/** Das Lucide-Zeichen des Gremiums als kleine getönte Kachel. */
function CommitteeGlyph({ name }: { name: string }) {
  const Icon = committeeIcon(name);
  return (
    <span aria-hidden className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-primary/[0.09] text-primary">
      <Icon className="h-3.5 w-3.5" strokeWidth={2} />
    </span>
  );
}

function YearDivider({ year }: { year: string }) {
  return (
    <div className="flex items-center gap-3 pt-2 first:pt-0">
      <span className="font-mono text-xs font-medium uppercase tracking-[0.14em] text-muted-foreground">{year}</span>
      <span className="h-px flex-1 bg-border" aria-hidden />
    </div>
  );
}


function SessionsTab({ committees }: { committees: string[] }) {
  const heute = useHeute();
  // Wege aus der Liste auf die eigenen Seiten (Tims Befund 11.11.2026: ohne
  // geteilten Link fand man weder die Sitzungs- noch die Punkt-Seite).
  const sitzungKurs = useFeature("sitzung-kurs");
  const punktSeite = useFeature("punkt-seite");
  // Lokales Datum als ISO-Tag für String-Vergleiche mit session_date —
  // `heute` selbst ist ein Date, und "2026-08-19" >= Date wäre stets false.
  const heuteTag = heute
    ? `${heute.getFullYear()}-${String(heute.getMonth() + 1).padStart(2, "0")}-${String(heute.getDate()).padStart(2, "0")}`
    : null;
  // Filter überleben den Tab-Wechsel (Tims iOS-Befund 12.08.): Wer sucht und
  // kurz woanders nachsieht, will nicht neu tippen.
  const [q, merkeQ] = useMerker("sitzungen:q", "");
  const [committee, merkeCommittee] = useMerker("sitzungen:committee", "");
  // RL-F06: ?ksinr=… (Deep-Link von „Heute") — Sitzung aufklappen, sanft
  // hinscrollen und kurz aufblitzen lassen (wie der Fußnoten-Flash der KI).
  const deepSp = useSearchParams();
  const sitzungsRouter = useRouter();
  const targetKsinr = Number(deepSp.get("ksinr") || 0);
  // Von „Zurück zu den Sitzungen“ (`sitzungslisteHref`): in der Liste bleiben,
  // auch wenn die Sitzung nicht im gezeigten Zeitraum steht.
  const bleiben = deepSp.get("bleiben") === "1";
  // The target already reached, not a plain "done": every highlight below a
  // session is a link with a NEW ?ksinr=/?top= on this same page.
  const deepLink = `${targetKsinr}|${deepSp.get("top") ?? ""}`;
  const deepLinkDone = useRef<string | null>(null);
  const landung = useRef<(() => void) | null>(null);
  const [flashKsinr, setFlashKsinr] = useState<number | null>(null);
  const [scope, merkeScope] = useMerker<Scope>("sitzungen:zeitraum", "upcoming");
  const listRef = useRef<HTMLDivElement>(null);
  const [sessions, setSessions] = useState<CouncilSession[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useMerker("sitzungen:seite", 1);
  const [loading, setLoading] = useState(true);
  const [ladeFehler, setLadeFehler] = useState<unknown>(null);
  // Zählt die Abrufe: Nur der jüngste darf die Liste setzen. Ohne das konnte
  // eine langsame Antwort für den alten Filter den neuen überschreiben.
  const abrufNr = useRef(0);
  const hatSitzungen = useRef(false);
  hatSitzungen.current = sessions.length > 0;
  const [hasSearched, setHasSearched] = useState(false);
  // Aufgeklappte Sitzungen überleben den Tab-Wechsel (Tims Wunsch 12.08.):
  // Wer eine Tagesordnung offen hat und kurz woanders nachsieht, findet sie
  // beim Zurückkommen offen vor — die Details holt der Effekt unten nach.
  const [expanded, setExpanded] = useMerker<Record<number, boolean>>("sitzungen:offen", {});
  const [detail, setDetail] = useState<Record<number, SessionDetail>>({});
  const [detailLoading, setDetailLoading] = useState<Record<number, boolean>>({});
  const debouncedQ = useDebounce(q, 350);
  // RL-U04: Leerzustand und Pause-Banner sollen miteinander reden — dieselbe
  // Query wie im Banner (React Query dedupliziert, staleTime 1 h).
  const { data: pause } = useQuery({
    queryKey: ["sitzungspause"],
    queryFn: () => api.get<{ active: boolean }>("/council/session-break"),
    staleTime: 60 * 60 * 1000,
  });

  const load = useCallback(async () => {
    setLoading(true);
    setHasSearched(true);
    // Kein Zuklappen mehr beim bloßen Nachladen: Der Effekt läuft auch beim
    // Betreten der Seite, und damit war die gemerkte offene Tagesordnung
    // sofort wieder zu (Tims Wunsch 12.08.). Beim Ändern von Suche, Filter
    // oder Seite räumt der Effekt darunter auf — dort ist es richtig, weil
    // die Liste dann andere Sitzungen zeigt.
    const nr = ++abrufNr.current;
    setLadeFehler(null);
    try {
      const effectiveScope = q || committee ? "all" : scope;
      const data = await api.get<{ sessions: CouncilSession[]; total: number }>(
        `/council/sessions${qs({
          q, committee, scope: effectiveScope,
          limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE,
        })}`,
      );
      if (nr !== abrufNr.current) return;
      setSessions(data.sessions);
      setTotal(data.total);
    } catch (err) {
      if (nr !== abrufNr.current) return;
      setLadeFehler(err);
      if (hatSitzungen.current) toast.error(err instanceof ApiError ? err.message : "Laden fehlgeschlagen.");
    } finally {
      if (nr === abrufNr.current) setLoading(false);
    }
  }, [q, committee, scope, page]);

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debouncedQ, committee, scope, page]);

  // Jede Änderung an Suche, Ausschuss oder Zeitraum beginnt wieder auf Seite 1 —
  // sonst landet man im Nichts, wenn die neue Menge kürzer ist als die alte.
  // Dabei klappt auch alles zu: Die Liste zeigt danach andere Sitzungen.
  // An der Handlung und nicht am geänderten Wert: `useMerker` holt den
  // gemerkten Zeitraum erst nach dem Mount, und ein Effekt hielt das bis
  // 12/2026 für einen Filterwechsel — nach „Zurück“ war die Tagesordnung zu.
  const vonVorn = () => { setPage(1); setExpanded({}); };
  const setQ = (wert: string) => { if (wert !== q) vonVorn(); merkeQ(wert); };
  const setCommittee = (wert: string) => { if (wert !== committee) vonVorn(); merkeCommittee(wert); };
  const setScope = (wert: Scope) => { if (wert !== scope) vonVorn(); merkeScope(wert); };

  useEffect(() => {
    if (!targetKsinr || deepLinkDone.current === deepLink || loading || !hasSearched) return;
    const s = sessions.find((x) => x.ksinr === targetKsinr);
    if (!s) {
      // Die Liste zeigt den gemerkten Zeitraum (meist „Anstehend") — eine
      // vergangene Sitzung steht dort nicht, und der Link landete bis 10/2026
      // auf einer Liste ohne sie: nichts klappte auf, nichts scrollte (vom
      // „Zurück" eines Beschlusses und aus Ergebnis-Mails). Dann auf die
      // eigene Seite der Sitzung, die es für jede gibt.
      deepLinkDone.current = deepLink;
      if (!bleiben) sitzungsRouter.replace(sitzungHref(targetKsinr, topsAusLink));
      return;
    }
    deepLinkDone.current = deepLink;
    landung.current?.(); // an earlier target may still be scrolling or flashing
    // AUFKLAPPEN, nicht umschalten: Steht die Tagesordnung schon offen (etwa
    // weil sie den Tab-Wechsel überlebt hat, #447), machte `toggle` sie zu —
    // der Sprung landete dann auf einer geschlossenen Karte, und `?top=` fand
    // seine Zeile nie (im Browser reproduziert 12.08.).
    if (!expanded[targetKsinr]) void toggle(s);
    // Der Sprung an den Kopf der Karte — nur ohne `?top=`: Mit Punkt rollt
    // `useTopSprung` unten gleich zur Zeile (und zur Karte, wenn es den Punkt
    // nicht mehr gibt); zwei Bewegungen liefen sonst gegeneinander.
    const abbrechen = topsAusLink.length ? null : rolleZu(`session-${targetKsinr}`, { block: "start" });
    setFlashKsinr(targetKsinr);
    // 2,2 s statt 1,6: Gerollt wird erst, wenn die Tagesordnung aufgefahren
    // ist — der Ring soll bei der Ankunft noch stehen.
    const t = setTimeout(() => setFlashKsinr(null), 2200);
    // BEWUSST kein Aufräumen als Rückgabe dieses Effekts: `toggle` oben
    // ändert `expanded`, der Effekt läuft deshalb sofort noch einmal — und
    // sein Aufräumen nahm bis 12/2026 Sprung und Ring-Ende gleich wieder mit.
    // Der Link auf eine Sitzung rollte nirgendwohin, und der Ring blieb für
    // immer stehen. Abgeräumt wird beim Verlassen (Effekt darunter).
    landung.current = () => { abbrechen?.(); clearTimeout(t); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [targetKsinr, deepLink, loading, sessions, expanded]);
  useEffect(() => () => landung.current?.(), []);

  /* ?top=… — der Tagesordnungspunkt aus einem geteilten Link oder einer
   *  Benachrichtigung. Am Sitzungs*kopf* zu landen reicht dafür nicht: Die
   *  Tagesordnung steht weiter unten in der aufgeklappten Karte, und man
   *  musste den Punkt selbst suchen. Sobald die Punkte geladen sind, geht es
   *  deshalb zur gemeldeten Zeile — die Mechanik dafür teilt sich diese
   *  Ansicht mit der eigenständigen Sitzungs-Seite
   *  (components/tagesordnung.tsx). */
  const topsAusLink = useTopsAusLink(deepSp.get("top"));
  const flashTop = useTopSprung(targetKsinr, topsAusLink, Boolean(detail[targetKsinr]), false, `session-${targetKsinr}`);

  const toggle = async (s: CouncilSession) => {
    const ksinr = s.ksinr;
    if (ksinr == null) return; // terminierte Sitzung ohne Tagesordnung
    const willExpand = !expanded[ksinr];
    setExpanded({ ...expanded, [ksinr]: willExpand });
    if (willExpand) reportBadgeEvent("sitzung"); // RL-U12: Sitzungsgast
    if (willExpand && !detail[ksinr]) {
      setDetailLoading((prev) => ({ ...prev, [ksinr]: true }));
      try {
        const d = await api.get<SessionDetail>(`/council/session/${ksinr}`);
        setDetail((prev) => ({ ...prev, [ksinr]: d }));
      } catch {
        toast.error("Sitzung konnte nicht geladen werden.");
        setExpanded({ ...expanded, [ksinr]: false });
      } finally {
        setDetailLoading((prev) => ({ ...prev, [ksinr]: false }));
      }
    }
  };

  // Highlight clicked, agenda closed by hand, same highlight clicked again: the
  // address stays the same, so the effect above has nothing to react to.
  const reopenTarget = (s: CouncilSession, itemNumber: string) => {
    if (s.ksinr == null || deepLink !== `${s.ksinr}|${itemNumber}`) return;
    void toggle(s);
    landung.current?.();
    landung.current = rolleZu(topDomId(s.ksinr, itemNumber),
      { block: "center", ersatz: `session-${s.ksinr}` });
  };

  // Wiederhergestellte offene Sitzungen brauchen ihre Tagesordnung nach —
  // gemerkt ist nur, WAS offen war, nicht der Inhalt.
  useEffect(() => {
    for (const [k, offen] of Object.entries(expanded)) {
      const ksinr = Number(k);
      if (!offen || detail[ksinr] || detailLoading[ksinr]) continue;
      setDetailLoading((prev) => ({ ...prev, [ksinr]: true }));
      api.get<SessionDetail>(`/council/session/${ksinr}`)
        .then((d) => setDetail((prev) => ({ ...prev, [ksinr]: d })))
        .catch(() => { /* stumm: die Karte zeigt dann nur den Kopf */ })
        .finally(() => setDetailLoading((prev) => ({ ...prev, [ksinr]: false })));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [expanded]);

  // Eine offene Tagesordnung der laufenden Ratssitzung holt ihr Detail alle
  // 20 s nach — im Takt der Live-Karte (components/live-banner.tsx). Sonst
  // stand die rote Marke am TOP vom Aufklappen, bis jemand neu lud. Nur
  // übertragene Sitzungen (Stadtrat), und nur bei sichtbarem Tab.
  const laufendOffen = sessions
    .filter((s) => s.ksinr != null && expanded[s.ksinr] && isStadtrat(s.committee) && isLiveNow(s))
    .map((s) => s.ksinr as number)
    .join(",");
  useEffect(() => {
    if (!laufendOffen) return;
    const id = setInterval(() => {
      if (document.visibilityState !== "visible") return;
      for (const ksinr of laufendOffen.split(",").map(Number)) {
        api.get<SessionDetail>(`/council/session/${ksinr}`)
          .then((d) => setDetail((prev) => ({ ...prev, [ksinr]: d })))
          .catch(() => { /* stumm: der alte Stand bleibt stehen */ });
      }
    }, LIVE_REFRESH_MS);
    return () => clearInterval(id);
  }, [laufendOffen]);


  const query = q.trim();
  const totalPages = Math.ceil(total / PAGE_SIZE);

  // Wie in der Beschluss-Suche (RL-U02): Seitenwechsel führt zurück an den
  // Listenanfang und setzt den Fokus dorthin — sonst steht man nach dem Klick
  // auf „2" mitten in der neuen Liste, weil der Knopf ganz unten liegt.
  // `springen` nur für die UNTERE Leiste: Von dort führt der Weg zurück an den
  // Listenanfang. Die obere Leiste steht schon dort — dieselbe Bewegung
  // verschob die Seite bei jedem Klick um ein paar Pixel (Tims Befund 12.08.:
  // „immer im Wechsel hoch und runter"), weil scrollIntoView den Listenkopf
  // unter den klebenden Seitenkopf zieht. Der Fokus wandert weiterhin auf die
  // Liste, damit Vorleseprogramme den Wechsel mitbekommen.
  const changePage = (p: number, springen = true) => {
    setPage(p);
    requestAnimationFrame(() => {
      if (springen) {
        const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        listRef.current?.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
      }
      listRef.current?.focus({ preventScroll: true });
    });
  };

  return (
    <div>
      {/* RL-801/402: kompakter Pause-Hinweis direkt über der Liste. */}
      <SitzungspauseBanner compact className="mt-4" />
      <Card className="mt-4 p-4">
        <div className="space-y-3">
          <SearchBox placeholder="In Tagesordnungen suchen …" value={q} onChange={setQ} />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Select aria-label="Ausschuss" value={committee} onChange={(e) => setCommittee(e.target.value)}>
              <option value="">Alle Ausschüsse</option>
              {committees.map((c) => <option key={c} value={c} title={c}>{shortCommittee(c)}</option>)}
            </Select>
            <Segmented
              tone="primary"
              value={q || committee ? undefined : scope}
              onChange={(s) => { setScope(s); setQ(""); setCommittee(""); }}
              options={[
                { value: "upcoming", label: "Anstehend" },
                { value: "recent", label: "Vergangen" },
                { value: "all", label: "Alle" },
              ]}
            />
          </div>
        </div>
      </Card>

      <div
        ref={listRef}
        tabIndex={-1}
        aria-busy={loading || undefined}
        className={cn("mt-6 outline-none", loading && sessions.length > 0 && "liste-laedt")}
      >
        {loading && sessions.length === 0 ? (
          <CardListSkeleton rows={5} />
        ) : ladeFehler && sessions.length === 0 ? (
          <AbrufFehler error={ladeFehler} was="Die Sitzungsliste" onRetry={() => void load()} />
        ) : sessions.length === 0 ? (
          // RL-U04: In der Sitzungspause ist „Anstehend" leer, das Banner darüber
          // nennt den Grund — der Leerzustand greift ihn auf, statt generisch
          // „keine Sitzungen" zu behaupten.
          pause?.active && scope === "upcoming" && !q && !committee ? (
            <EmptyState
              mascot="sleep"
              title="Sitzungspause — der Rat tagt gerade nicht"
              hint="Sobald das Ratsinformationssystem neue Termine veröffentlicht, erscheinen sie hier."
              action={
                <Button variant="secondary" size="sm" onClick={() => setScope("recent")}>
                  Vergangene Sitzungen ansehen
                </Button>
              }
            />
          ) : (
            <EmptyState mascot="search" title={hasSearched ? "Keine Sitzungen gefunden" : "Noch keine Sitzungen vorhanden"} hint={hasSearched ? "Versuche andere Suchbegriffe oder Filter." : undefined} />
          )
        ) : (
          <div className="space-y-3">
            {/* Die Gesamtzahl, nicht die der Seite: Der Bestand reicht bis 2018
                zurück; „100 Sitzungen" las sich vorher wie das Ende der Welt. */}
            <p className="sr-only" role="status" aria-live="polite">
              {`${total} ${total === 1 ? "Sitzung" : "Sitzungen"} gefunden`
                + (totalPages > 1 ? `, Seite ${page} von ${totalPages}` : "")}
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <p aria-hidden className="text-sm font-medium text-muted-foreground">
                {total.toLocaleString("de-DE")} {total === 1 ? "Sitzung" : "Sitzungen"}
              </p>
              {/* Blättern klein rechts in der Zählerzeile — siehe Beschluss-
                  Suche. Der „Seite X von Y"-Text wäre damit doppelt; für
                  Vorleseprogramme steht er weiter in der sr-only-Zeile. */}
              <Pagination compact page={page} totalPages={totalPages}
                onChange={(p) => changePage(p, false)} className="ml-auto" />
            </div>
            {sessions.map((s, i) => {
              // Jahres-Trenner, sobald sich das Jahr ändert — und immer über
              // dem ersten Eintrag, damit die Einordnung nicht erst nach dem
              // ersten Wechsel kommt (eine Seite kann komplett in einem Jahr
              // liegen).
              const year = s.session_date.slice(0, 4);
              const jahrWechsel = i === 0 || year !== sessions[i - 1].session_date.slice(0, 4);
              const trenner = jahrWechsel ? <YearDivider year={year} /> : null;

              // Terminierte Sitzung aus dem RIS-Kalender: noch keine
              // Tagesordnung veröffentlicht → nichts zum Aufklappen/Verlinken.
              if (s.ksinr == null) {
                return (
                  <Fragment key={`${s.committee}|${s.session_date}|${s.session_time}`}>
                  {trenner}
                  <Card className={cn("p-4", STAFFEL)} style={staffelStil(i)}>
                    {/* Mobil wandert die Badge unter den Text — sonst quetscht
                        sie den Gremiumsnamen auf „Ausschuss …" zusammen. */}
                    <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between sm:gap-3">
                      <div className="flex min-w-0 items-center gap-3">
                        <DateTile iso={s.session_date} />
                        <div className="min-w-0">
                          <CommitteeName name={s.committee} className="font-display text-base font-bold text-foreground" />
                          <p className="mt-0.5 truncate text-sm text-muted-foreground">
                            {/* Auch bei Terminen ohne Tagesordnung: Der
                                Wochentag gehört vor die Uhrzeit. */}
                            {(() => {
                              const r = relativerTag(s.session_date, heute);
                              if (r) return `${r[0].toUpperCase()}${r.slice(1)} · `;
                              const w = wochentagKurz(s.session_date);
                              return w ? `${w} · ` : "";
                            })()}
                            {s.session_time ? `${s.session_time} Uhr` : "Uhrzeit folgt"}
                            {s.location && ` · ${s.location}`}
                          </p>
                        </div>
                      </div>
                      <div className="ml-[62px] flex shrink-0 items-center gap-2 self-start sm:ml-0 sm:self-auto">
                        {isLiveNow(s) && <LiveChip />}
                        <Badge>Tagesordnung folgt</Badge>
                        {/* In DERSELBEN Zeile wie die Badge (Tims Befund
                            12.08.): Als eigene Reihe darunter brach der Link
                            die Gleichmäßigkeit der Karten — rechts sitzt bei
                            den Schwester-Karten schließlich auch die Aktion.
                            Und gerade hier lohnt der Kalender am meisten: Der
                            Termin steht, die Tagesordnung kommt erst noch. */}
                        <CalendarButton session={s} />
                      </div>
                    </div>
                  </Card>
                  </Fragment>
                );
              }
              const isExpanded = !!expanded[s.ksinr];
              const matched = s.matched_items ?? [];
              const d = detail[s.ksinr];
              const { outcomeByItem, decisionByItem, videoByItem } = ergebnisseJeTop(d);
              const eigeneSeite = punktSeite
                ? ownPageItems((d as (typeof d & { course?: SessionCourse }) | undefined)?.course)
                : new Set<string>();
              const videoCount = Object.keys(videoByItem).length;
              // RL-902: TOPs, die zu eigenen Themen passen (TOP → Themenname).
              const myByItem: Record<string, string> = {};
              for (const m of s.my_topic_items ?? []) myByItem[m.item_number] ??= m.topic_name;
              const myCount = Object.keys(myByItem).length;
              // Der Live-Stand aus der Übertragung hängt an der Liste UND am
              // Detail — das Detail ist jünger, wenn es nachgeladen wurde.
              // Beendet oder 20 Minuten still: nichts mehr hervorheben.
              const liveState = d?.live_state ?? s.live_state;
              const liveKeys = liveState && liveStateFresh(liveState) && isLiveNow(s)
                ? liveItemKeys(liveState, (d?.agenda_items ?? []).map((it) => videoKey(it.item_number)))
                : new Set<string>();
              // Der Sprecher steht an dem Punkt, der gerade aufgerufen ist —
              // bei einem Block am letzten, nicht an jeder Zeile des Blocks.
              const liveSpeaker = liveKeys.size > 0 && liveState ? liveSpeakerText(liveState) : null;
              return (
                <Fragment key={s.ksinr}>
                {trenner}
                <Card
                  id={`session-${s.ksinr}`}
                  className={cn(
                    "overflow-hidden p-0 transition-shadow",
                    STAFFEL,
                    flashKsinr === s.ksinr && "ring-2 ring-primary",
                  )}
                  style={staffelStil(i)}
                >
                  {sitzungKurs && s.ksinr != null ? (
                    /* Tims Wunsch 11.11.2026: Der Weg zur Sitzung steht groß im
                       Kopf — dort soll geklickt werden. Die linke Fläche und der
                       Knopf führen auf die Seite der Sitzung; aufgeklappt wird
                       über die TOPs rechts (und „Ganze Tagesordnung anzeigen" unten). */
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-2 p-4">
                      <Link href={sitzungHref(s.ksinr)} prefetch={false}
                        className="group flex min-w-0 basis-full items-center gap-3 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:basis-0 sm:flex-1">
                      <DateTile iso={s.session_date} />
                      <div className="min-w-0">
                        {/* Das Zeichen des Gremiums vor dem Namen — dieselbe
                            Tabelle wie im Onboarding und in der App, damit
                            man die Karte erkennt, bevor man sie liest. */}
                        <span className="flex min-w-0 items-center gap-2">
                          <CommitteeGlyph name={s.committee} />
                          <CommitteeName name={s.committee} className="font-display text-base font-bold text-foreground" />
                        </span>
                        {/* „Morgen · 17:00 Uhr" statt nur der Uhrzeit — die
                            Kachel links nennt den Tag, der Kopf benennt die
                            Nähe (Tims Wunsch 12.08.). */}
                        <p className="mt-0.5 truncate text-sm text-muted-foreground">
                          {/* „Heute/Morgen" schlägt den Wochentag — sonst steht
                              er vorn (Tims Wunsch 15.08.): Die Kachel nennt nur
                              Monat und Zahl, ob das ein Montag oder Samstag ist,
                              musste man selbst nachrechnen. */}
                          {(() => {
                            const r = relativerTag(s.session_date, heute);
                            if (r) return `${r[0].toUpperCase()}${r.slice(1)} · `;
                            const w = wochentagKurz(s.session_date);
                            return w ? `${w} · ` : "";
                          })()}
                          {s.session_time} Uhr{s.location && ` · ${s.location}`}
                        </p>
                      </div>
                      </Link>
                      {/* Telefon: eine zweite Zeile unter dem Namen, eingerückt
                          bis zum Text (Kachel 50 px + Abstand) — neben dem Namen
                          blieb ihm sonst kaum Platz. */}
                      <div className="flex w-full items-center gap-2 pl-[62px] sm:w-auto sm:shrink-0 sm:pl-0">
                      {isLiveNow(s) && <LiveChip />}
                      {myCount > 0 && (
                        <span className="hidden rounded-full bg-signal/10 px-2 py-0.5 text-[11px] font-semibold text-signal-ink sm:inline-flex">
                          {myCount} zu deinen Themen
                        </span>
                      )}
                        <Link href={sitzungHref(s.ksinr)} prefetch={false}
                          className="inline-flex h-10 items-center gap-1.5 rounded-full bg-primary px-4 text-sm font-semibold text-primary-foreground shadow-sm transition-colors hover:bg-primary/90">
                          Zur Sitzung <ArrowRight className="h-4 w-4" aria-hidden />
                        </Link>
                        <button type="button" onClick={() => toggle(s)} aria-expanded={isExpanded}
                          aria-label={isExpanded ? "Tagesordnung zuklappen" : `Tagesordnung aufklappen (${s.n_items} TOPs)`}
                          className="ml-auto inline-flex min-h-11 items-center gap-2 rounded-full pl-1 pr-2 transition-colors hover:bg-muted/60 sm:ml-0">
                          <Badge color="blue">{s.n_items} {s.n_items === 1 ? "TOP" : "TOPs"}</Badge>
                      {/* Solange die Tagesordnung geholt wird, steht hier ein
                              Spinner statt des Pfeils — und der Bereich fährt erst
                              auf, wenn sie da ist (s. `offen` unten). Vorher klappte
                              er sofort auf Spinner-Höhe auf und sprang beim
                              Eintreffen der Punkte ein zweites Mal: gemessen von
                              118 auf 1.262 px in einem Bild. Ein Fortschritt an der
                              Stelle, die man gerade angetippt hat, ist die
                              ehrlichere Antwort (Designsprache § 6). */}
                          {detailLoading[s.ksinr] ? (
                            <span
                              aria-label="Tagesordnung wird geladen"
                              role="status"
                              className="h-5 w-5 animate-spin rounded-full border-2 border-muted border-t-primary [animation-duration:600ms]"
                            />
                          ) : (
                            <ChevronDown className={cn("h-5 w-5 text-muted-foreground transition-transform duration-weg ease-out-strong", isExpanded && "rotate-180 text-primary")} />
                          )}
                        </button>
                      </div>
                    </div>
                  ) : (
                  <button type="button" onClick={() => toggle(s)} className="group flex w-full items-center justify-between gap-3 p-4 text-left transition-colors hover:bg-muted/40">
                    <div className="flex min-w-0 items-center gap-3">
                      <DateTile iso={s.session_date} />
                      <div className="min-w-0">
                        {/* Das Zeichen des Gremiums vor dem Namen — dieselbe
                            Tabelle wie im Onboarding und in der App, damit
                            man die Karte erkennt, bevor man sie liest. */}
                        <span className="flex min-w-0 items-center gap-2">
                          <CommitteeGlyph name={s.committee} />
                          <CommitteeName name={s.committee} className="font-display text-base font-bold text-foreground" />
                        </span>
                        {/* „Morgen · 17:00 Uhr" statt nur der Uhrzeit — die
                            Kachel links nennt den Tag, der Kopf benennt die
                            Nähe (Tims Wunsch 12.08.). */}
                        <p className="mt-0.5 truncate text-sm text-muted-foreground">
                          {/* „Heute/Morgen" schlägt den Wochentag — sonst steht
                              er vorn (Tims Wunsch 15.08.): Die Kachel nennt nur
                              Monat und Zahl, ob das ein Montag oder Samstag ist,
                              musste man selbst nachrechnen. */}
                          {(() => {
                            const r = relativerTag(s.session_date, heute);
                            if (r) return `${r[0].toUpperCase()}${r.slice(1)} · `;
                            const w = wochentagKurz(s.session_date);
                            return w ? `${w} · ` : "";
                          })()}
                          {s.session_time} Uhr{s.location && ` · ${s.location}`}
                        </p>
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      {isLiveNow(s) && <LiveChip />}
                      {myCount > 0 && (
                        <span className="hidden rounded-full bg-signal/10 px-2 py-0.5 text-[11px] font-semibold text-signal-ink sm:inline-flex">
                          {myCount} zu deinen Themen
                        </span>
                      )}
                      <Badge color="blue">{s.n_items} {s.n_items === 1 ? "TOP" : "TOPs"}</Badge>
                      {/* Solange die Tagesordnung geholt wird, steht hier ein
                          Spinner statt des Pfeils — und der Bereich fährt erst
                          auf, wenn sie da ist (s. `offen` unten). Vorher klappte
                          er sofort auf Spinner-Höhe auf und sprang beim
                          Eintreffen der Punkte ein zweites Mal: gemessen von
                          118 auf 1.262 px in einem Bild. Ein Fortschritt an der
                          Stelle, die man gerade angetippt hat, ist die
                          ehrlichere Antwort (Designsprache § 6). */}
                      {detailLoading[s.ksinr] ? (
                        <span
                          aria-label="Tagesordnung wird geladen"
                          role="status"
                          className="h-5 w-5 animate-spin rounded-full border-2 border-muted border-t-primary [animation-duration:600ms]"
                        />
                      ) : (
                        <ChevronDown className={cn("h-5 w-5 text-muted-foreground/50 transition-transform duration-weg ease-out-strong", isExpanded && "rotate-180 text-primary")} />
                      )}
                    </div>
                  </button>
                  )}

                  {/* Die wichtigsten Punkte schon in der zugeklappten Karte —
                      dieselbe Bewertung wie „Diese Woche im Rat", jetzt für
                      jede Sitzung (Tims Frage 04.09.2026). Aufgeklappt zeigt
                      die Liste ohnehin alles, bei einer Suche die Treffer. */}
                  {!isExpanded && !query && (s.highlights?.length ?? 0) > 0 && (
                    <SessionHighlights punkte={s.highlights!} ksinr={s.ksinr}
                      onOpen={(itemNumber) => reopenTarget(s, itemNumber)} />
                  )}
                  {/* Fährt auf und zu, statt zu erscheinen und zu verschwinden.
                      Der Rahmen oben gehört an den inneren Kasten: Am Wrapper
                      stünde er auch im zugefahrenen Zustand als Strich unter
                      der Karte. */}
                  <Aufklapp offen={!!(query || (isExpanded && !detailLoading[s.ksinr]))}>
                    <div className="border-t border-border px-4 pb-4 pt-3">
                      {isExpanded ? (
                        detailLoading[s.ksinr] ? (
                          <div className="py-2"><Spinner /></div>
                        ) : (
                          <>
                            {/* Nur bei anstehenden Sitzungen: Nach der Sitzung
                                ist die Änderungs-Historie Verwaltungsrauschen. */}
                            {heuteTag != null && s.session_date >= heuteTag
                              && (d?.agenda_changes?.length ?? 0) > 0 && (
                              <AenderungenSection aenderungen={d!.agenda_changes!} ksinr={s.ksinr} />
                            )}
                            {/* Vorbehalts-Hinweis EINMAL über der Liste — der
                                Disclaimer hat einen festen Ort, statt an jedem
                                Chip zu kleben (Ehrlichkeit als Designprinzip). */}
                            {videoCount > 0 && (
                              <VideoResultsNotice count={videoCount}
                                videoId={Object.values(videoByItem)[0].video_id} />
                            )}
                            {/* Der Dringlichkeitsantrag zuerst, und außerhalb
                                der Liste: Er hat keine Ö-Nummer und steht in
                                der amtlichen Tagesordnung nicht (s.
                                DringlichkeitsBlock). */}
                            <DringlichkeitsBlock
                              items={(d?.agenda_items ?? []).filter((it) => it.dringlich)}
                              ksinr={s.ksinr ?? undefined}
                              videoByItem={videoByItem} />
                            <ul className="space-y-0.5">
                              {(d?.agenda_items ?? []).filter((it) => !it.dringlich).map((it, i) => (
                                <AgendaRow key={i} it={it} query={query}
                                  ksinr={s.ksinr ?? undefined}
                                  bookmarkable={!hasAgendaChildren(it, d?.agenda_items ?? [])}
                                  outcome={it.is_public ? outcomeByItem[topKey(it.item_number)] : undefined}
                                  decisionId={it.is_public ? decisionByItem[topKey(it.item_number)] : undefined}
                                  pageHref={s.ksinr != null && eigeneSeite.has(it.item_number) ? punktHref(s.ksinr, it.item_number) : undefined}
                                  videoResult={it.is_public ? videoByItem[videoKey(it.item_number)] : undefined}
                                  myTopic={myByItem[it.item_number]}
                                  live={liveKeys.has(videoKey(it.item_number))}
                                  liveSpeaker={videoKey(it.item_number) === liveState?.item_number ? liveSpeaker : null}
                                  domId={s.ksinr != null ? topDomId(s.ksinr, it.item_number) : undefined}
                                  flash={s.ksinr != null && flashTop === topDomId(s.ksinr, it.item_number)} />
                              ))}
                            </ul>
                            {d && <AttendanceSection detail={d} />}
                          </>
                        )
                      ) : query ? (
                        matched.length > 0 ? (
                          <>
                            <p className="mb-1 px-2 text-xs font-medium text-muted-foreground">{matched.length} Treffer in der Tagesordnung</p>
                            <ul className="space-y-0.5">{matched.map((it, i) => <AgendaRow key={i} it={it} query={query} ksinr={s.ksinr ?? undefined} bookmarkable={Boolean(d) && !hasAgendaChildren(it, d?.agenda_items ?? [])} myTopic={myByItem[it.item_number]} />)}</ul>
                          </>
                        ) : (
                          <p className="px-2 text-sm text-muted-foreground">Kein Tagesordnungspunkt enthält „{query}" — Treffer im Ausschussnamen.</p>
                        )
                      ) : null}

                      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 px-2">
                        <button type="button" onClick={() => toggle(s)} className="text-sm font-medium text-primary hover:underline">
                          {isExpanded ? "Weniger anzeigen" : "Ganze Tagesordnung anzeigen"}
                        </button>
                        <CalendarButton session={s} agenda={(d?.agenda_items ?? []).map((it) => `${it.item_number} ${it.title}`)} />
                        <BookmarkButton target={{ kind: "session", ksinr: s.ksinr }} />
                        {/* Teilen führt auf die eigenständige Sitzungs-Seite,
                            nicht auf diese Liste: Der Link soll auch ohne Konto
                            aufgehen (s. lib/routes.ts sitzungHref). Je TOP gibt
                            es denselben Knopf an der Zeile. */}
                        <ShareButton still path={sitzungHref(s.ksinr)}
                          title={`${s.committee} am ${formatDate(s.session_date)}`} />
                        <a href={sessionUrl(s.ksinr)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-primary">
                          Ratsinfo <ExternalLink className="h-3.5 w-3.5" />
                        </a>
                      </div>
                    </div>
                  </Aufklapp>
                </Card>
                </Fragment>
              );
            })}
            <Pagination page={page} totalPages={totalPages} onChange={changePage} />
          </div>
        )}
      </div>
    </div>
  );
}

/** Brücke in die Fragen-Seite (Split 12.08.): ersetzt den früheren
 *  Suchen/Fragen-Umschalter im Seitenkopf. QaTab, Gespräche-Knopf und der
 *  Modus-Scroll-Tausch sind mit auf die eigene Seite /fragen umgezogen —
 *  Fragen ist das Headliner-Feature und wohnt nicht mehr als Modus in der
 *  Suche. */
function FragenBruecke() {
  return (
    <Button asChild variant="signal" size="sm">
      <Link href={fragenHref()}>
        <Sparkles /> Fragen
      </Link>
    </Button>
  );
}

// Navigation between these views now lives in the left sidebar (Ratsinfo section),
// so the page only needs a per-view title/description instead of an in-page tab bar.
const TAB_META: Record<Exclude<Tab, "analysis">, { title: string; description: string }> = {
  decisions: { title: "Suche", description: "Beschlüsse und Berichte des Stadtrats durchsuchen — nach Stichwort, Ausschuss, Ergebnis und Zeitraum." },
  sessions: { title: "Sitzungen", description: "Sitzungen und Tagesordnungen von Rat und Ausschüssen." },
  // Bis 10/2026 „Themen" — genau wie „Meine Themen" (Tab-Leiste: „Themen"),
  // aber etwas anderes: Hier stehen die Orte, Projekte und Organisationen,
  // die in Beschlüssen vorkommen (gemessen: 527 / 241 / 232).
  themen: { title: "Orte, Projekte & Organisationen", description: "Was den Rat beschäftigt — als Liste; verortet liegt es auf der Stadtkarte unter „Mein Viertel“." },
};

/** The search: one card per matter with the flag `suche-vorgaenge`, else one
 *  per decision. Until the flags are here only the frame both share stands. */
function DecisionSearchPage({ committees }: { committees: string[] }) {
  const isPending = useConfigPending();
  const nachVorgang = useFeature("suche-vorgaenge");
  const meta = TAB_META.decisions;
  if (isPending) {
    return (
      <div aria-busy>
        <PageHeader title={meta.title} />
        <Skeleton className="mt-2 h-4 w-full max-w-md" />
        <Skeleton className="mt-4 h-12 w-full rounded-[14px]" />
        <div className="mt-6"><CardListSkeleton rows={5} /></div>
      </div>
    );
  }
  if (nachVorgang) {
    return (
      <div>
        <PageHeader title={meta.title} description="Beschlüsse und Berichte des Stadtrats und seiner Ausschüsse seit 2006." />
        <SearchView committees={committees} />
      </div>
    );
  }
  return (
    <div>
      <PageHeader title={meta.title} description={meta.description} action={<FragenBruecke />} />
      <DecisionsTab committees={committees} />
    </div>
  );
}

function CouncilInner() {
  const searchParams = useSearchParams();
  const router = useRouter();
  // Tab lives in the URL (?tab=…) so the browser back button from a decision detail
  // page returns to the right tab. The combined search is the default landing.
  const param = searchParams.get("tab");
  const tab: Tab =
    param === "ask" ? "decisions"                              // QA is now the "KI-Frage" mode of Suche
    : param === "trends" || param === "goals" ? "analysis"     // now Analyse sub-tabs
    : param === "sessions" || param === "themen" || param === "analysis" ? param
    : "decisions";
  const [committees, setCommittees] = useState<string[]>([]);

  // Keep old links working by redirecting them to their new home. Seit dem
  // Split (12.08.) gilt das vor allem für den früheren Fragen-Modus: Links
  // aus Mails, Push, geteilten Snapshots und Lesezeichen tragen
  // ?mode=fragen (bzw. das ältere tab=ask) — sie landen auf /fragen, die
  // Fracht (q, share) reist mit.
  const umleitungZuFragen = searchParams.get("mode") === "fragen" || param === "ask";
  useEffect(() => {
    if (umleitungZuFragen) {
      const q = searchParams.get("q") ?? undefined;
      const share = searchParams.get("share") ?? undefined;
      router.replace(fragenHref({ q, share }), { scroll: false });
    }
    else if (param === "goals") router.replace("/council?tab=analysis&sub=ziele", { scroll: false });
    else if (param === "trends") router.replace("/council?tab=analysis&sub=trends", { scroll: false });
  }, [umleitungZuFragen, param, searchParams, router]);

  useEffect(() => {
    api.get<{ committees: string[] }>("/council/committees").then((d) => setCommittees(d.committees)).catch(() => {});
  }, []);

  // Während der Umleitung nichts rendern: Die Suche synchronisiert ihre
  // Filter in die URL und überschrieb sonst den Alt-Link, BEVOR der
  // Redirect lief — q und share (Composer-Vorbefüllung, geteilte Antwort)
  // gingen dabei verloren (im Browser gemessen, nicht geraten).
  if (umleitungZuFragen) return null;
  if (tab === "analysis") return <AnalysisTab />;
  if (tab === "decisions") return <DecisionSearchPage committees={committees} />;
  const meta = TAB_META[tab];
  return (
    <div>
      {/* Design 9a: Die mobile Ansichtsleiste (28a/S3) ist wieder weg — ihre
          Ziele stecken jetzt in der Tab-Bar (Sitzungen) bzw. im „Mehr"-Sheet
          (Mein Viertel, Analyse). Drei Nav-Ebenen übereinander (Burger → Pills →
          Suchen/Fragen) waren der Kern von Tims Mobil-Befund. */}
      <PageHeader
        title={meta.title}
        description={meta.description}
      />
      {tab === "sessions" ? <SessionsTab committees={committees} /> : <EntitiesTab />}
    </div>
  );
}

export default function CouncilPage() {
  return (
    <Suspense>
      <CouncilInner />
    </Suspense>
  );
}
