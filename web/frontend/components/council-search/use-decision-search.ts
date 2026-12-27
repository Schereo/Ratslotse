"use client";

import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { toast } from "@/components/ui";
import type { TopicHit } from "@/components/council-search/topic-hits";
import { api, qs, ApiError } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { isQuestion } from "@/lib/frage-erkennung";
import { pushRecentSearch } from "@/lib/recent-searches";
import type { CouncilDecision, PolicyField, Topic } from "@/lib/types";
import { reportUiEvent } from "@/lib/ui-events";
import { useDebounce } from "@/lib/use-debounce";
import { useSuchparameter, useSuchposition } from "@/lib/use-suchkontext";

export const PAGE_SIZE = 50;

export type SearchTopicPage = components["schemas"]["SearchTopicPage"];

/** The state of the decision search: words and filters from the address, the
 *  hits, the pages. Both forms of the list use it — one card per decision, and
 *  one per matter (`grouped`, flag `suche-vorgaenge`). */
export function useDecisionSearch({ grouped }: { grouped: boolean }) {
  const { parameter: sp, adresse: suchadresse, bereit, setzen: setUrlParams } = useSuchparameter();
  const q = sp.get("q") ?? "";
  const committee = sp.get("committee") ?? "";
  const outcome = sp.get("outcome") ?? "";
  const sort = sp.get("sort") ?? "date_desc";
  const page = Number(sp.get("page"));
  const setUrlParam = (key: string, value: string) => setUrlParams({ [key]: value });
  const setQ = (value: string) => setUrlParam("q", value);
  const setCommittee = (value: string) => setUrlParam("committee", value);
  const setOutcome = (value: string) => setUrlParam("outcome", value);
  const setSort = (value: string) => setUrlParam("sort", value);
  const [fields, setFields] = useState<PolicyField[]>([]);
  const [districts, setDistricts] = useState<{
    place_id: string; name: string; kind: string; kind_label: string; parent_ids: string[];
    count: number; vote_count: number; report_count: number;
  }[]>([]);
  const [decisions, setDecisions] = useState<CouncilDecision[]>([]);
  const [total, setTotal] = useState(0);
  // Only when grouped: what the pages count, and the topic page on top.
  const [mattersTotal, setMattersTotal] = useState<number | null>(null);
  const [topicPage, setTopicPage] = useState<SearchTopicPage | null>(null);
  const [otherCategoryTotal, setOtherCategoryTotal] = useState(0);
  const [correctedQuery, setCorrectedQuery] = useState<string | null>(null);
  const [topicHits, setTopicHits] = useState<TopicHit[]>([]);
  const [loading, setLoading] = useState(true);
  // Kam die Liste nicht an? Dann ist „Keine Beschlüsse gefunden" eine Lüge —
  // bis 10/2026 sah ein Ausfall genau wie eine erfolglose Suche aus.
  const [ladeFehler, setLadeFehler] = useState<unknown>(null);
  const [nochmal, setNochmal] = useState(0);
  // Für die Fehlerbehandlung im Effekt: Stehen schon Treffer da?
  const hatTreffer = useRef(false);
  hatTreffer.current = decisions.length > 0;
  const [geladenFuer, setGeladenFuer] = useState("");
  useSuchposition(suchadresse, loading || !bereit || geladenFuer !== suchadresse);
  const debouncedQ = useDebounce(q, 350);

  // Design 28a/R6: erst die beruhigte Eingabe merken, nicht jeden Tastendruck.
  // Zwischenstände wie „rad" auf dem Weg zu „radwege" räumt pushRecentSearch
  // selbst wieder ab (Präfixe des neuen Begriffs fliegen raus).
  useEffect(() => { pushRecentSearch(debouncedQ); }, [debouncedQ]);

  /* Design 28a/S4: ?topic= schränkt auf die Treffer eines eigenen Themas ein —
     der Ersatz für den früheren Trefferdialog. Steht in der URL, ist also
     teilbar und überlebt Zurück; den Namen holen wir für den Chip aus der
     Themenliste, die ohnehin gecacht ist. */
  const topicId = sp.get("topic") ?? "";
  const { data: myTopics } = useQuery({
    queryKey: ["topics"],
    queryFn: () => api.get<Topic[]>("/topics"),
    enabled: !!topicId,
  });
  const myTopic = myTopics?.find((t) => String(t.id) === topicId);
  const topicName = myTopic?.name ?? "";
  /* Hat der Matching-Lauf mehr Treffer gefunden, als er speichern durfte, ist
     JEDE Zahl hier eine Untergrenze — auch eine zusätzlich gefilterte. Dann
     steht dasselbe „+" wie auf der Themen-Karte davor, statt eine Endzahl zu
     behaupten, die keine ist. */
  const topicCapped = !!topicId && !!myTopic?.decision_count_capped;

  const field = sp.get("field") ?? "";
  const party = sp.get("party") ?? "";
  const district = sp.get("district") ?? "";
  // Exakter, von einem Kartenpunkt gesetzter Beschlussort. Anders als der
  // Katalogfilter `district` meint dies genau eine Straße/ein Gebäude.
  const location = sp.get("location") ?? "";
  const locationName = sp.get("location_name") ?? location;
  // Design 23a: Änderungsanträge (subvotes) sind standardmäßig aus der Liste
  // ausgeblendet (Kontext am Ursprungsbeschluss). Rechercheure blenden sie
  // optional wieder einzeln ein.
  const showSubvotes = sp.get("subvotes") === "1";
  // Date range also lives in the URL so the Themenfeld-Rückblicke can deep-link here.
  const dateFrom = sp.get("date_from") ?? "";
  const dateTo = sp.get("date_to") ?? "";
  // Beschlüsse & Berichte (all) / nur Beschlüsse (vote) / nur Berichte (report).
  // Ohne ?cat= zeigt die Suche beides — so gehen Mitteilungen und Berichte
  // (z. B. Sachstandsberichte) nicht still unter, und auch Themen-Trefferlisten
  // behalten ihre volle Menge ohne Sonderregel.
  const catParam = sp.get("cat");
  const mode: "all" | "vote" | "report" =
    catParam === "vote" || catParam === "report" ? catParam : "all";

  useEffect(() => {
    api.get<{ fields: PolicyField[] }>("/council/fields").then((d) => setFields(d.fields)).catch(() => {});
    api.get<{ districts: {
      place_id: string; name: string; kind: string; kind_label: string; parent_ids: string[];
      count: number; vote_count: number; report_count: number;
    }[] }>("/council/districts")
      .then((d) => setDistricts(d.districts)).catch(() => {});
  }, []);

  useEffect(() => {
    setLoading(true);
    if (!bereit || q !== debouncedQ) return;
    let verworfen = false;
    setLadeFehler(null);
    api.get<{
      total: number;
      decisions: CouncilDecision[];
      other_category_total?: number;
      corrected_query?: string | null;
      topics?: TopicHit[];
      matters_total?: number;
      topic_page?: SearchTopicPage | null;
    }>(
      `/council/decisions${qs({
        q: debouncedQ, committee, category: mode === "all" ? "" : mode, sort, field, party,
        district, location, outcome: mode !== "report" ? outcome : "",
        date_from: dateFrom, date_to: dateTo, include_subvotes: showSubvotes ? "1" : "",
        topic: topicId, group: grouped ? "matter" : "", limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE,
      })}`,
    ).then((data) => {
      if (verworfen) return;
      // A link to a page there is no more (shared, or from the time when the
      // list had one entry per decision) leads to the last one. The effect
      // starts again for it; until then the list keeps loading.
      const letzte = Math.ceil((data.matters_total ?? 0) / PAGE_SIZE);
      if (!data.decisions.length && letzte > 0 && page > letzte) {
        verworfen = true;
        setUrlParams({ page: String(letzte) });
        return;
      }
      setDecisions(data.decisions);
      setTotal(data.total);
      setOtherCategoryTotal(data.other_category_total ?? 0);
      setCorrectedQuery(data.corrected_query ?? null);
      setTopicHits(data.topics ?? []);
      setMattersTotal(data.matters_total ?? null);
      setTopicPage(data.topic_page ?? null);
      setGeladenFuer(suchadresse);
    }).catch((err) => {
      if (verworfen) return;
      setLadeFehler(err);
      // Stehen schon Treffer da, bleiben sie stehen; der Toast sagt, dass
      // der neue Stand nicht kam. Ohne Treffer übernimmt die Fehlerkarte.
      if (hatTreffer.current) toast.error(err instanceof ApiError ? err.message : "Laden fehlgeschlagen.");
    }).finally(() => {
      if (!verworfen) setLoading(false);
    });
    // Eine Antwort für den vorherigen URL-Stand darf die aktuelle Liste nicht
    // überschreiben — auch beim schnellen Zurück/Vorwärts oder Filterwechsel.
    return () => { verworfen = true; };
  }, [bereit, q, debouncedQ, committee, mode, outcome, sort, field, party, district,
    location, dateFrom, dateTo, showSubvotes, page, topicId, suchadresse, nochmal, grouped, setUrlParams]);

  // RL-U02: Seitenwechsel führt zurück zum Listenanfang und setzt den Fokus
  // auf den Listen-Container (bleibt über den Ladewechsel gemountet), damit
  // Screenreader den Kontextwechsel mitbekommen.
  const listRef = useRef<HTMLDivElement>(null);
  // `springen` nur für die UNTERE Leiste: Von dort führt der Weg zurück an den
  // Listenanfang. Die obere Leiste steht schon dort — dieselbe Bewegung
  // verschob die Seite bei jedem Klick um ein paar Pixel (Tims Befund 12.08.:
  // „immer im Wechsel hoch und runter"), weil scrollIntoView den Listenkopf
  // unter den klebenden Seitenkopf zieht. Der Fokus wandert weiterhin auf die
  // Liste, damit Vorleseprogramme den Wechsel mitbekommen.
  const changePage = (p: number, springen = true) => {
    setUrlParams({ page: String(p) });
    toList(springen ? "smooth" : null);
  };
  /** Puts the reader (and the focus) at the start of the list. */
  const toList = (scroll: "smooth" | "instant" | null) => {
    requestAnimationFrame(() => {
      if (scroll) {
        const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        listRef.current?.scrollIntoView({ behavior: reduce ? "auto" : scroll, block: "start" });
      }
      listRef.current?.focus({ preventScroll: true });
    });
  };

  const query = q.trim();
  // Wirkungsmessung `suche-frage-uebergabe` (kern/wirkung.py): Einmal je
  // Seitenaufruf zählen, dass der Frage-Hinweis stand — gemessen wird in
  // Konten, ein Tippen mehr zählt also nicht doppelt.
  const frageGemeldet = useRef(false);
  const frageHinweis = isQuestion(query);
  useEffect(() => {
    if (!frageHinweis || frageGemeldet.current) return;
    frageGemeldet.current = true;
    reportUiEvent("search_question_shown");
  }, [frageHinweis]);
  const totalPages = Math.ceil((mattersTotal ?? total) / PAGE_SIZE);
  const isReport = mode === "report";
  const einer = total === 1 && !topicCapped;
  /* Unter einem eigenen Thema heißt dieselbe Menge auch hier „Beschlüsse" —
     so wie auf der Themen-Karte, in der Meldung und im Bearbeiten-Blatt. Das
     Sammelwort „Vorgänge" der freien Suche wäre zwar präziser (die Menge
     enthält auch Berichte), erzeugte aber genau das, was hier abgeschafft
     wird: dieselbe Zahl unter zwei Namen. Wer die Kategorie danach selbst
     umstellt, bekommt wieder die Wörter der Suche. */
  const noun = mode === "all"
    ? (topicId ? (einer ? "Beschluss" : "Beschlüsse") : einer ? "Vorgang" : "Vorgänge")
    : isReport ? (einer ? "Bericht" : "Berichte") : (einer ? "Beschluss" : "Beschlüsse");
  /* „40+" statt „40": s. topicCapped. Steht überall dort, wo die Zahl steht. */
  const totalLabel = `${total.toLocaleString("de-DE")}${topicCapped ? "+" : ""}`;
  const districtCount = (item: typeof districts[number]) =>
    mode === "vote" ? item.vote_count : mode === "report" ? item.report_count : item.count;
  const primaryPlaces = districts.filter((item) => item.kind === "local_area");
  const secondaryPlaces = districts.filter((item) => item.kind !== "local_area");
  const districtValue = districts.find((item) => item.place_id === district || item.name === district)?.place_id ?? district;

  // Zeitraum zählt als EIN Filter; Sortierung ist eine Einstellung, kein Filter.
  const activeFilterCount = [mode !== "all" ? mode : "", outcome, field, committee, district, location, dateFrom || dateTo].filter(Boolean).length;

  return {
    suchadresse, q, query, setQ, setUrlParam, setUrlParams,
    mode, isReport, outcome, setOutcome, sort, setSort, committee, setCommittee, field, party,
    district, districtValue, location, locationName, dateFrom, dateTo, showSubvotes,
    topicId, topicName, topicCapped,
    fields, districts, primaryPlaces, secondaryPlaces, districtCount, activeFilterCount,
    decisions, total, mattersTotal, totalLabel, noun, otherCategoryTotal, correctedQuery, topicHits, topicPage,
    loading, ladeFehler, nochmalLaden: () => setNochmal((n) => n + 1),
    page, totalPages, changePage, toList, listRef, frageHinweis,
  };
}

export type DecisionSearch = ReturnType<typeof useDecisionSearch>;
