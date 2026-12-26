"""Search the budget's task list with everyday words.

The budget plan names its tasks ("Produkte") the way the administration does:
the registry office is „Personenstandswesen“, the city archive „Archivierung“,
and there is no task called „Schwimmbad“ at all — the pools belong to a
municipal company. :func:`search_tasks` therefore looks in four places and says
where it found something, so that a hit never looks arbitrary:

1. the name of the task, with the reader's own word or with the plan's word for
   it (:data:`EVERYDAY_WORDS`),
2. the responsible office,
3. the description — the latest one the plans carry: about 15 of 89 tasks have
   none in the 2027 draft but had one the year before,
4. the grants of the same plan, which name what the tasks do not: the state
   theatre, the animal shelter, the women's shelter.

Everything here is a pure function of the rows; the queries are in
``store_haushalt.py``. Matching happens in Python instead of SQL because
SQLite's ``LIKE`` only folds ASCII: „öpnv“ would not find „ÖPNV“.
"""
from __future__ import annotations

import re
from typing import NamedTuple

__all__ = ["EVERYDAY_WORDS", "EverydayWord", "search_tasks"]


class EverydayWord(NamedTuple):
    #: Beginnings of what people type. „kindergart“ covers „Kindergarten“.
    stems: tuple[str, ...]
    #: Parts of task names in the plan.
    tasks: tuple[str, ...] = ()
    #: Keys of the municipal companies responsible (``council_companies``).
    companies: tuple[str, ...] = ()
    #: Offices, for the everyday names of whole departments („Jugendamt“).
    offices: tuple[str, ...] = ()


#: Everyday word → the plan's word. Only entries where the plan's own text does
#: not contain the everyday word; what the descriptions say is found anyway.
EVERYDAY_WORDS: tuple[EverydayWord, ...] = (
    EverydayWord(("kita", "kindergart", "kindergärt", "krippe", "hort", "tagesmutter",
                  "tagespflege", "kinderbetreuung"), ("Kindertagesbetreuung",)),
    EverydayWord(("grundschul", "oberschul", "gesamtschul", "realschul", "hauptschul",
                  "förderschul", "berufsschul", "gymnasi", "schulgebäude", "schulhof",
                  "schulessen", "mensa", "klassenraum"), ("Betrieb von Schulen",)),
    EverydayWord(("standesamt", "heirat", "hochzeit", "trauung", "eheschließ",
                  "geburtsurkund", "sterbeurkund"), ("Personenstandswesen",)),
    EverydayWord(("personalausweis", "ausweis", "reisepass", "führerschein", "ummeld",
                  "meldebescheinig", "einwohnermeldeamt", "zulassungsstelle", "autozulassung"),
                 ("Einwohnerangelegenheiten",)),
    EverydayWord(("bürgerbüro", "bürgeramt"),
                 ("Bürger- und Behördenservice", "Einwohnerangelegenheiten")),
    EverydayWord(("ausländerbehörde", "visum", "aufenthaltserlaubnis"), ("Ausländer-",)),
    EverydayWord(("krankenwagen", "rettungswagen", "sanitäter"), ("Rettungsdienst",)),
    EverydayWord(("notruf", "leitstelle"), ("Rettungsdienst",), ("gol",)),
    EverydayWord(("hochwasser", "sirene", "zivilschutz", "bevölkerungsschutz"),
                 ("Brand- und Katastrophenschutz",)),
    EverydayWord(("bürgergeld", "hartz", "arbeitslos"),
                 ("Grundsicherung für Arbeitsuchende", "Jobcenter")),
    EverydayWord(("obdachlos", "wohnungslos", "notunterkunft", "räumung"), ("Wohnungssicherung",)),
    EverydayWord(("behinder", "inklusion", "schulbegleit"), ("Eingliederungshilfe",)),
    EverydayWord(("altersarmut", "grundrente"), ("GSi Alter",)),
    EverydayWord(("senior", "altenheim", "pflegeheim", "altenpflege"),
                 ("Offene Altenarbeit", "Hilfe zur Pflege")),
    EverydayWord(("flüchtling", "geflüchtet", "asyl"),
                 ("Hilfen für Asylbewerber", "anerkannte Flüchtlinge")),
    EverydayWord(("kinderheim", "pflegekind", "pflegefamil", "heimerziehung"),
                 ("Erzieherische Hilfen",)),
    EverydayWord(("jugendzentrum", "jugendtreff", "jugendclub", "freizeitstätte",
                  "schulsozialarbeit"), ("Hilfen für junge Menschen",)),
    EverydayWord(("straße", "gehweg", "fußweg", "brücke", "ampel", "schlagloch", "laterne",
                  "straßenbeleuchtung", "parkplatz", "parkplätz"), ("Verkehrsflächen",)),
    EverydayWord(("radweg", "fahrrad", "radverkehr"), ("Verkehrsflächen", "Verkehrsplanung")),
    EverydayWord(("bus", "busse", "buslinie", "bushaltestelle", "nahverkehr", "öpnv"),
                 ("Verkehrsplanung",), ("vwg",)),
    EverydayWord(("blitzer", "knöllchen", "strafzettel", "falschpark", "bußgeld",
                  "geschwindigkeitskontrolle"), ("Sicherheits- und Ordnungsangelegenheiten",)),
    EverydayWord(("grünanlage", "stadtgrün", "bäume", "baumpflege", "wald", "rasen"),
                 ("öffentlichem Grün",)),
    EverydayWord(("museum", "museen", "ausstellung"), ("Kulturgutvermittlung", "Kulturgutbewahrung")),
    EverydayWord(("bücherei", "stadtbibliothek"), ("Medien und Informationen",)),
    EverydayWord(("archiv", "stadtarchiv", "stadtgeschichte"), ("Archivierung",)),
    EverydayWord(("kunst", "künstler"), ("Künstlerförderung",)),
    EverydayWord(("beerdigung", "grab", "urnengrab"), ("Friedhofs",)),
    EverydayWord(("kramermarkt", "weihnachtsmarkt", "lambertimarkt", "flohmarkt"), ("BgA Märkte",)),
    EverydayWord(("solar", "energiewende", "co2"), ("Klimaschutz",)),
    EverydayWord(("baugenehmigung", "bauantrag"), ("Bauordnung",)),
    EverydayWord(("bebauungsplan", "b-plan", "neubaugebiet", "baugebiet"), ("Bebauungsplanung",)),
    EverydayWord(("sozialwohnung", "wohnungsbau", "miete"), ("Wohnraumförderung",), ("gsg",)),
    EverydayWord(("lebensmittelkontrolle", "tierarzt", "veterinäramt", "tierseuche"),
                 ("Veterinärwesen",)),
    EverydayWord(("sucht", "drogen", "depression"), ("Sozialpsychiatrie",)),
    EverydayWord(("pension",), ("Personalrückstellungen",)),
    EverydayWord(("stadtrat", "ratssitzung", "fraktion"), ("Ratsarbeit",)),
    EverydayWord(("steuer", "gewerbesteuer", "grundsteuer", "hundesteuer", "zinsen",
                  "schulden", "kämmerei", "stadtkasse"), ("Rechnungswesen",)),
    EverydayWord(("landkarte", "stadtplan", "luftbild"), ("Geoinformation",)),
    EverydayWord(("hotline", "115", "callcenter"), ("ServiceCenter",)),
    EverydayWord(("start-up", "startup", "gründer", "existenzgründ"),
                 ("Wirtschaftsförderung",), ("tgo",)),
    # Tasks a municipal company does; the city budget has no line of its own.
    EverydayWord(("schwimm", "bäder", "freibad", "hallenbad", "olantis", "sauna",
                  "flötenteichbad"), (), ("bbgo", "bbo")),
    EverydayWord(("müll", "abfall", "sperrmüll", "restmüll", "biotonne", "altpapier",
                  "recycling", "wertstoffhof"), (), ("awb",)),
    EverydayWord(("krankenhaus", "klinik", "klinikum"), (), ("klinikum",)),
    EverydayWord(("volkshochschul", "vhs"), (), ("vhs",)),
    EverydayWord(("weser-ems-halle", "weser-ems", "messehalle"), (), ("weh",)),
    EverydayWord(("stadion",), (), ("stadion",)),
    EverydayWord(("touris", "stadtmarketing"), (), ("otm",)),
    EverydayWord(("hochbau", "schulbau", "rathaus"), (), ("egh",)),
    EverydayWord(("straßenreinigung", "kehrmaschine"), (), ("awb",)),
    EverydayWord(("trinkwasser", "wasserversorgung"), (), ("vwg",)),
    # Whole departments by their everyday name.
    EverydayWord(("jugendamt",), offices=("Amt für Jugend und Familie",)),
    EverydayWord(("sozialamt",), offices=("Amt für Teilhabe und Soziales",)),
    EverydayWord(("schulamt", "sportamt"), offices=("Amt für Schule, Bildung und Sport",)),
    EverydayWord(("kulturamt",), offices=("Amt für Kultur und Museen",)),
    EverydayWord(("umweltamt", "bauamt"), offices=("Amt für Umweltschutz und Bauordnung",)),
    EverydayWord(("tiefbauamt", "straßenbauamt"), offices=("Amt für Verkehr und Straßenbau",)),
    EverydayWord(("personalamt",), offices=("Amt für Personal- und Verwaltungsmanagement",)),
)

#: How the grants list names a company — for what the city pays it.
_COMPANY_IN_GRANTS = {
    "bbgo": "Ausgleichsleistung Bäderbetriebsgesellschaft",
    "klinikum": "Ausgleichsleistung Klinikum",
    "vwg": "Ausgleichsleistung Verkehr- und Wasser",
    "weh": "Ausgleichsleistung Weser-Ems Halle",
    "otm": "Ausgleichsleistung Oldenburg Tourismus und Marketing",
    "gol": "Ausgleichsleistung Großleitstelle",
    "vhs": "Ausgleichsleistung VHS",
    "stadion": "Stadion Oldenburg GmbH",
}

#: Words that say nothing about the task: „Was kostet die Feuerwehr?“
_FILLERS = frozenset(
    "was wie viel viele wofür kostet kosten zahlt gibt die der das den dem des ein eine einen "
    "für und in im von vom zu zum zur am an aus bei mit stadt oldenburg geld uns wir".split())

_SUFFIXES = ("ung", "en", "er", "es", "e", "n", "s")
_EXCERPT = 110
#: Below this length a word has to begin a word of the text: „Sport“ is in
#: „Krankentransport“, too. Longer ones may sit inside („Staatstheater“).
_INSIDE_FROM = 6


def _fold(text: str | None) -> str:
    """Lower case, „ß“ as „ss“ — so „strasse“ finds „Straße“."""
    return (text or "").casefold()


def _words(query: str) -> list[str]:
    # One letter is in every name; „P10.111023“ stays in one piece.
    words = [w for w in (t.strip(".") for t in re.split(r"[\s,;:?!„“\"()]+", _fold(query)))
             if len(w) > 1]
    telling = [w for w in words if w not in _FILLERS]
    return (telling or words)[:6]


def _everyday(word: str) -> list[EverydayWord]:
    """Entries a typed word means. The longest beginning wins:
    „Straßenreinigung“ is not „Straße“."""
    def fit(entry: EverydayWord) -> int:
        return max((len(s) for s in map(_fold, entry.stems)
                    if word == s or (len(s) >= 4 and word.startswith(s))), default=0)
    fits = [(fit(e), e) for e in EVERYDAY_WORDS]
    best = max(n for n, _ in fits)
    return [e for n, e in fits if n == best and best > 0]


def _everyday_unfinished(word: str) -> list[EverydayWord]:
    """Entries a word on its way means: „schwi…“, from four letters on."""
    return [e for e in EVERYDAY_WORDS
            if len(word) >= 4 and any(_fold(s).startswith(word) for s in e.stems)]


def _contains(text: str | None, word: str) -> bool:
    folded = _fold(text)
    if len(word) >= _INSIDE_FROM:
        return word in folded
    return re.search(rf"(?<!\w){re.escape(word)}", folded) is not None


def _excerpt(text: str, needle: str) -> str:
    """The words around the first hit, cut at word boundaries."""
    words = text.split()
    at = next((i for i, w in enumerate(words) if _contains(w, needle)), 0)
    start = end = at
    length = len(words[at]) if words else 0
    while (start > 0 or end < len(words) - 1) and length < _EXCERPT:
        # Twice as much after the hit as before it: German puts what follows.
        if start > 0 and ((at - start) * 2 <= end - at or end == len(words) - 1):
            start -= 1
            length += len(words[start]) + 1
        elif end < len(words) - 1:
            end += 1
            length += len(words[end]) + 1
        else:
            break
    body = " ".join(words[start:end + 1]).strip(" -·,;")
    return f"{'… ' if start > 0 else ''}{body}{' …' if end < len(words) - 1 else ''}"


def _base_number(grant_product_no: str | None) -> str:
    """„281002“ or „210000.211“ → „P10.281002“ (the sub-number is a service of the task)."""
    return "P10." + (grant_product_no or "").split(".")[0]


def _find(row: dict, word: str, entries: list[EverydayWord], grants: list[dict]) -> dict | None:
    """Where one word hits one task: ``rank`` (0 best) plus the evidence."""
    name = _fold(row["product_name"])
    if word in name or word in _fold(row["product_no"]):
        return {"rank": 0}
    if any(_fold(t) in name for e in entries for t in e.tasks):
        return {"rank": 0, "plan_word": row["product_name"]}
    if word in _fold(row["office"]):
        return {"rank": 1}
    if any(row["office"] == o for e in entries for o in e.offices):
        return {"rank": 1, "plan_word": row["office"]}
    text, year = row["short_description"], None
    if not text and row.get("earlier_description"):
        text, year = row["earlier_description"]["text"], row["earlier_description"]["year"]
    if text and _contains(text, word):
        return {"rank": 2, "evidence": {
            "kind": "description", "text": _excerpt(text, word), "amount": None, "year": year}}
    hits = [g for g in grants if _contains(g["description"], word)]
    if hits:
        best = max(hits, key=lambda g: g["amount"] or 0)
        return {"rank": 3, "evidence": {
            "kind": "grant", "text": best["description"], "amount": best["amount"], "year": None}}
    return None


def _paid_to(company: str, grants: list[dict]) -> float | None:
    label = _COMPANY_IN_GRANTS.get(company)
    if label is None:
        return None
    return sum(g["amount"] or 0 for g in grants
               if (g["description"] or "").startswith(label)) or None


def search_tasks(rows: list[dict], grants: list[dict], query: str,
                 ) -> tuple[list[dict], dict]:
    """Tasks that match every word of ``query`` — best evidence first, the
    given order (by cost) within the same evidence.

    Each returned row carries ``evidence`` when the hit is not visible in its
    name or office. The second value says what else the query meant:
    ``plan_words`` (what the plan calls it), ``companies`` (key and what the
    city pays the company, ``None`` if the plan lists nothing) and
    ``other_grants`` (hits in grants whose task is not in ``rows``)."""
    by_task: dict[str, list[dict]] = {}
    for g in grants:
        if g["amount"]:
            by_task.setdefault(_base_number(g["product_no"]), []).append(g)
    known = {r["product_no"] for r in rows}

    def hits_for(word: str, entries: list[EverydayWord]) -> dict[str, dict]:
        out = {}
        for r in rows:
            if (hit := _find(r, word, entries, by_task.get(r["product_no"], []))):
                out[r["product_no"]] = hit
        return out

    def other_grants(word: str) -> list[dict]:
        return [g for number, gs in by_task.items() if number not in known
                for g in gs if _contains(g["description"], word)]

    found: list[dict[str, dict]] = []
    loose: list[list[dict]] = []
    companies: list[str] = []
    for word in _words(query):
        entries = _everyday(word)
        hits, extra = hits_for(word, entries), other_grants(word)
        if not hits and not entries:
            entries = _everyday_unfinished(word)
            hits = hits_for(word, entries)
        companies += [c for e in entries for c in e.companies if c not in companies]
        # „Radwege“, „Theatern“: without its ending, but only if nothing fits as typed.
        if not hits and not extra and not entries and len(word) >= 6:
            for suffix in _SUFFIXES:
                if word.endswith(suffix) and len(word) - len(suffix) >= 4:
                    stem = word[:-len(suffix)]
                    hits, extra = hits_for(stem, entries), other_grants(stem)
                    if hits or extra:
                        break
        found.append(hits)
        loose.append(extra)
    if not found:
        return [], {"plan_words": [], "companies": [], "other_grants": []}

    ranked: list[tuple[int, int, dict]] = []
    plan_names: list[str] = []
    for i, r in enumerate(rows):
        per_word = [h.get(r["product_no"]) for h in found]
        if any(h is None for h in per_word):
            continue
        hits_of_row = [h for h in per_word if h is not None]
        evidence = next((h["evidence"] for h in hits_of_row if h.get("evidence")), None)
        ranked.append((max(h["rank"] for h in hits_of_row), i, {**r, "evidence": evidence}))
        plan_names += [h["plan_word"] for h in hits_of_row
                       if h.get("plan_word") and h["plan_word"] not in plan_names]
    ranked.sort(key=lambda t: (t[0], t[1]))
    grants_left = [g for g in loose[0] if all(g in extra for extra in loose[1:])]
    grants_left.sort(key=lambda g: -(g["amount"] or 0))
    return [r for _, _, r in ranked], {
        "plan_words": plan_names, "other_grants": grants_left[:5],
        "companies": [{"key": c, "amount": _paid_to(c, grants)} for c in companies]}
