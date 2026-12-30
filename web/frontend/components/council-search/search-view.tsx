"use client";

import { ChevronLeft, ChevronRight, SlidersHorizontal, X } from "lucide-react";
import { useEffect, useState } from "react";
import { AbrufFehler } from "@/components/abruf-fehler";
import { Aufklapp } from "@/components/aufklapp";
import { BeschlussVorschau } from "@/components/beschluss-vorschau";
import { FilterFields, SORTS, activeFilters } from "@/components/council-search/filters";
import { FragZeile, ThemenseiteKarte, TrefferZahl, WeitereThemen } from "@/components/council-search/head-parts";
import { MatterCard, type MatterHit } from "@/components/council-search/matter-card";
import { SearchBox } from "@/components/council-search/search-box";
import { useDecisionSearch, type DecisionSearch } from "@/components/council-search/use-decision-search";
import { ChipPopover } from "@/components/filter-chips";
import { GrosseThemen } from "@/components/grosse-themen";
import { Button, CardListSkeleton, EmptyState, Pagination } from "@/components/ui";
import { highlightQueryFor } from "@/lib/frage-erkennung";
import { decisionHref } from "@/lib/routes";
import { reportUiEvent } from "@/lib/ui-events";
import { merkeSuchtreffer, zuletztGeoeffnet } from "@/lib/use-suchkontext";
import { useVorschauPlatz } from "@/lib/use-ultra";
import { cn } from "@/lib/utils";

/** List and preview, and above them topic page and „Frag den Rat", which end
 *  where the two columns end. */
const SPALTEN = "grid grid-cols-[minmax(0,1fr)_minmax(0,27rem)] gap-5 weit:grid-cols-[minmax(0,1fr)_minmax(0,35rem)]";

const NEUESTE = "date_desc";

const de = (n: number) => n.toLocaleString("de-DE");

/** The search by matter (flag `suche-vorgaenge`): the topic page first, one
 *  way to „Frag den Rat", then one card per matter. */
export function SearchView({ committees }: { committees: string[] }) {
  const s = useDecisionSearch({ grouped: true });
  const {
    suchadresse, q, query, setQ, setUrlParam, setUrlParams, mode, isReport, outcome, party, showSubvotes, topicId, topicName, topicCapped,
    decisions, total, totalLabel, noun, mattersTotal, otherCategoryTotal, correctedQuery, topicHits, topicPage,
    loading, ladeFehler, sort, setSort, page, totalPages, changePage, toList, listRef, frageHinweis, activeFilterCount,
  } = s;
  const [filterOffen, setFilterOffen] = useState(false);
  // Counts how often the filters were left for the list: a new key shuts them
  // at once, without the movement, so the jump to the list lands where it should.
  const [filterRunde, setFilterRunde] = useState(0);
  // The box cuts off what sticks out while it opens (300 ms). After that it must
  // not: the calendar of the period opens over its lower edge.
  const [filterFrei, setFilterFrei] = useState(false);
  useEffect(() => {
    if (!filterOffen) { setFilterFrei(false); return; }
    const id = window.setTimeout(() => setFilterFrei(true), 350);
    return () => window.clearTimeout(id);
  }, [filterOffen]);
  const platz = useVorschauPlatz();
  const [gewaehlt, setGewaehlt] = useState<number | null>(null);
  const hits = decisions as unknown as MatterHit[];
  // The hit someone just came back from.
  const zuletzt = hits.length > 0 ? zuletztGeoeffnet(suchadresse) : null;
  // The chosen decision, else the one opened last, else what the first card
  // leads to. One that is no longer in the list after a new search is skipped.
  const vorschauId = platz && hits.length > 0
    ? ([gewaehlt, zuletzt].find((id) => id != null && hits.some((h) => h.stations.some((st) => st.id === id))) ?? hits[0].id)
    : null;

  const filter = activeFilters(s).map((f) => f.key !== "district" ? f : {
    ...f, label: `Ortsbezug: ${s.districts.find((o) => o.place_id === s.districtValue)?.name ?? s.district}`,
  });
  const gefiltert = activeFilterCount > 0 || !!party || !!topicId;
  const alleAb = () => setUrlParams({
    cat: "", outcome: "", field: "", committee: "", district: "", location: "", location_name: "",
    date_from: "", date_to: "", party: "", topic: "",
  });

  const matters = mattersTotal ?? total;
  const plus = topicCapped ? "+" : "";
  // Under an own topic the same number is called what the topic's card calls it
  // („Alle 8 Beschlüsse"), see `noun`.
  const vorgaenge = topicId && total === matters ? `${totalLabel} ${noun}`
    : `${de(matters)}${plus} ${matters === 1 && !plus ? "Vorgang" : "Vorgänge"}`;
  // A second number only under a filter, and where some matter was decided
  // twice. Words alone choose the matter: its card shows every station, also
  // those without the word, and nobody could count up to that number.
  const beratungen = total === matters || !gefiltert ? null
    : `${de(total)}${plus} ${isReport ? "Berichte" : mode === "vote" || topicId ? "Beschlüsse" : "Beratungen"}`;
  const leer = !loading && !ladeFehler && decisions.length === 0;
  const gemeldet = () => { if (query) reportUiEvent("search_hit_opened"); };
  const hervorheben = highlightQueryFor(query, correctedQuery);
  const hrefFor = (id: number) => `${decisionHref(id)}&suche=${encodeURIComponent(`${suchadresse}#beschluss-${id}`)}`;
  /** The way back leads to the station itself, or to its card if the line is folded away. */
  const ausVorschau = (link: HTMLAnchorElement, id: number) => {
    gemeldet();
    const karte = hits.find((h) => h.stations.some((st) => st.id === id));
    merkeSuchtreffer(suchadresse, link,
      document.getElementById(`beschluss-${id}`) ?? document.getElementById(`beschluss-${karte?.id}`) ?? undefined);
  };

  const zaehlzeile = (
    <div className="mb-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
      <TrefferZahl vorgaenge={vorgaenge} beratungen={beratungen}
        zusatz={correctedQuery && query ? `Treffer für „${correctedQuery}“` : undefined} />
      {otherCategoryTotal > 0 && query && mode !== "all" && <AndereArt s={s} />}
      <div className="ml-auto flex items-center gap-1 [&>button]:h-11 maus:[&>button]:h-8">
        <ChipPopover ghost clearable={false} label="Sortierung" value={sort} options={SORTS}
          onChange={(v) => setSort(v === NEUESTE ? "" : v)} />
        <Blaettern page={page} totalPages={totalPages} onChange={(p) => changePage(p, false)} />
      </div>
    </div>
  );

  return (
    <div>
      <div className="mt-3">
        <SearchBox
          large
          withHistory
          tour="beschluss-suche"
          placeholder={isReport ? "Berichte durchsuchen" : "Suchen, z. B. Kita"}
          value={q}
          onChange={setQ}
          action={
            <button type="button" onClick={() => setFilterOffen(!filterOffen)}
              aria-expanded={filterOffen} aria-controls="suche-filter"
              aria-label={activeFilterCount > 0 ? `Filter, ${activeFilterCount} aktiv` : "Filter"}
              className={cn("relative flex h-11 w-11 items-center justify-center gap-2 rounded-xl text-sm font-medium transition-colors md:h-9 md:w-[6.5rem] md:rounded-[10px] md:hover:bg-accent",
                filterOffen || activeFilterCount > 0 ? "text-primary" : "text-muted-foreground md:text-foreground",
                filterOffen && "md:bg-accent")}>
              <SlidersHorizontal className="h-[18px] w-[18px] md:h-4 md:w-4" aria-hidden />
              <span className="hidden md:inline">Filter</span>
              {activeFilterCount > 0 && (
                <span aria-hidden className="absolute right-0.5 top-0.5 flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-primary px-1 text-xs font-semibold leading-none text-primary-foreground md:static">
                  {activeFilterCount}
                </span>
              )}
            </button>
          }
        />
      </div>

      <div id="suche-filter">
        <Aufklapp key={filterRunde} offen={filterOffen} className={filterOffen && filterFrei ? "[&>div]:overflow-visible" : undefined}>
          <div className="mt-2 rounded-xl border border-border bg-card p-4">
            <FilterFields s={s} committees={committees} touch />
            <Button className="mt-4 h-11 w-full md:h-10 md:w-auto" onClick={() => { setFilterOffen(false); setFilterRunde(filterRunde + 1); toList("instant"); }}>
              {loading ? "Treffer anzeigen" : `${vorgaenge} anzeigen`}
            </Button>
          </div>
        </Aufklapp>
      </div>

      <AktiveFilter filter={[
        party && { key: "party", label: `Anträge von ${party}`, clear: () => setUrlParam("party", "") },
        topicId && { key: "topic", label: `Thema: ${topicName || `#${topicId}`}`, clear: () => setUrlParam("topic", "") },
        showSubvotes && { key: "subvotes", label: "Mit Änderungsanträgen", clear: () => setUrlParam("subvotes", "") },
        ...filter,
      ].filter((f): f is Filter => !!f)} />

      {/* An empty field has nothing to ask about; the way to „Frag den Rat" is
          in the menu then. */}
      {(query || topicPage || leer) && (
        <div className={cn("mt-4", topicPage && (vorschauId != null ? SPALTEN
          : "grid gap-2.5 breit:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] breit:gap-5"))}>
          {topicPage && <ThemenseiteKarte seite={topicPage} onOpen={gemeldet} className={frageHinweis ? "order-last breit:order-none" : undefined} />}
          <FragZeile query={query} betont={frageHinweis || leer}
            onFrage={frageHinweis ? () => reportUiEvent("search_question_taken") : undefined} />
        </div>
      )}
      <WeitereThemen topics={topicHits} query={correctedQuery || query} mitSeite={!!topicPage} onOpen={gemeldet} className="mt-2" />

      {!query && !gefiltert && page === 1 && <GrosseThemen className="mt-6" />}

      <div
        ref={listRef}
        tabIndex={-1}
        aria-busy={loading || undefined}
        className={cn("mt-5 scroll-mt-[calc(env(safe-area-inset-top)+4.75rem)] outline-none lg:scroll-mt-6", loading && decisions.length > 0 && "liste-laedt")}
      >
        {loading && decisions.length === 0 ? (
          <CardListSkeleton rows={5} />
        ) : ladeFehler && decisions.length === 0 ? (
          <AbrufFehler error={ladeFehler} was="Die Beschlussliste" onRetry={s.nochmalLaden} />
        ) : decisions.length === 0 ? (
          <EmptyState
            mascot="search"
            title={query ? `Zu „${query}“ habe ich nichts gefunden.` : "Mit diesen Filtern habe ich nichts gefunden."}
            hint={gefiltert ? "Mit weniger Filtern klappt es oft."
              : "Ein anderes oder kürzeres Wort hilft oft weiter."}
            action={gefiltert || (otherCategoryTotal > 0 && query) ? (
              <div className="flex flex-wrap items-center justify-center gap-2">
                {otherCategoryTotal > 0 && query && <AndereArt s={s} />}
                {gefiltert && <Button variant="secondary" className="h-11" onClick={alleAb}>Alle Filter entfernen</Button>}
              </div>
            ) : undefined}
          />
        ) : (
          <>
            <p className="sr-only" role="status" aria-live="polite">
              {loading ? "Treffer werden geladen"
                : `${vorgaenge}${beratungen ? `, ${beratungen}` : ""}${query ? ` zu ${query}` : ""}`
                  + (totalPages > 1 ? `, Seite ${page} von ${totalPages}` : "")}
            </p>
            {zaehlzeile}
            <div className={vorschauId != null ? cn(SPALTEN, "items-start") : undefined}>
              <div className="min-w-0">
                <div className="space-y-2.5">
                  {hits.map((d, i) => (
                    <MatterCard
                      key={d.id}
                      d={d}
                      query={hervorheben}
                      rang={i}
                      hrefFor={hrefFor}
                      onOpen={(link) => { gemeldet(); merkeSuchtreffer(suchadresse, link); }}
                      onVorschau={vorschauId != null ? (id) => { gemeldet(); setGewaehlt(id); } : undefined}
                      zuletzt={zuletzt}
                      gewaehlt={vorschauId != null && d.stations.some((st) => st.id === vorschauId) ? vorschauId : null}
                      mitFrage
                    />
                  ))}
                </div>
                <Pagination page={page} totalPages={totalPages} onChange={changePage} className="pt-4" />
              </div>
              {vorschauId != null && (
                <BeschlussVorschau key={vorschauId} id={vorschauId}
                  href={hrefFor(vorschauId)} onOeffnen={(link) => ausVorschau(link, vorschauId)}
                  className="sticky top-6 max-h-[calc(100dvh-3rem)] overflow-y-auto" />
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}

/** The hits of the other kind, when the list shows only decisions or only reports. */
function AndereArt({ s }: { s: DecisionSearch }) {
  const n = s.otherCategoryTotal;
  const wort = s.isReport ? (n === 1 ? "Beschluss" : "Beschlüsse") : (n === 1 ? "Bericht" : "Berichte");
  return (
    <Button variant="secondary" size="sm" className="order-last min-h-11 maus:min-h-8 sm:order-none"
      onClick={() => s.setUrlParams({ cat: "", outcome: "" })}>
      Auch {de(n)} {wort} zeigen
    </Button>
  );
}

/** The page and one step either way. Every single page stands below the list. */
function Blaettern({ page, totalPages, onChange }: { page: number; totalPages: number; onChange: (p: number) => void }) {
  if (totalPages <= 1) return null;
  const knopf = "relative flex h-8 w-8 items-center justify-center rounded-md transition-colors after:absolute after:-inset-y-1.5 after:inset-x-0 after:content-[''] hover:bg-accent hover:text-foreground disabled:pointer-events-none disabled:opacity-40";
  return (
    <nav aria-label="Seiten der Liste, oben" className="hidden items-center text-xs text-muted-foreground md:flex">
      <span className="mr-1 border-l border-border pl-3 tabular-nums">Seite {de(page)} von {de(totalPages)}</span>
      <button type="button" className={knopf} disabled={page <= 1} onClick={() => onChange(page - 1)} aria-label="Vorherige Seite">
        <ChevronLeft className="h-4 w-4" aria-hidden />
      </button>
      <button type="button" className={knopf} disabled={page >= totalPages} onClick={() => onChange(page + 1)} aria-label="Nächste Seite">
        <ChevronRight className="h-4 w-4" aria-hidden />
      </button>
    </nav>
  );
}

type Filter = { key: string; label: string; clear: () => void };

/** What narrows the list, each with one tap to take it off. */
function AktiveFilter({ filter }: { filter: Filter[] }) {
  if (!filter.length) return null;
  return (
    <div className="mt-1 flex flex-wrap gap-x-1.5 md:mt-2">
      {filter.map((f) => (
        <button key={f.key} type="button" onClick={f.clear} aria-label={`Filter „${f.label}“ entfernen`}
          className="group flex min-h-11 max-w-full items-center maus:min-h-9">
          <span className="inline-flex min-w-0 items-center gap-1.5 rounded-full bg-primary/10 py-1.5 pl-3 pr-2.5 text-meta font-medium leading-none text-primary transition-colors group-hover:bg-primary/15">
            <span className="truncate leading-normal">{f.label}</span>
            <X className="h-3.5 w-3.5 shrink-0" aria-hidden />
          </span>
        </button>
      ))}
    </div>
  );
}
