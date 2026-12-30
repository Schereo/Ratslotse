"""What keeps the council busy over time: the counting behind the page "Trends".

Everything here is counted, nothing is generated. The base is the **agenda**:
it exists for every session since 2006, including the last weeks for which
there are no minutes yet. Debates, votes and the length of an evening come
from the minutes.

**Why a list of topics by hand** (:data:`TOPICS`). Counting which words appear
more often puts "Beschluss", "Bericht" and the names of new committees on top.
And one topic has several names: the contaminated soil at the Fliegerhorst runs
as "Flugplatzbäke", "Altlasten" and "Grundwassermonitoring". A new topic is one
line in the list; the page shows it only when it moves.

**How a topic counts as growing** (:func:`movement`). Compared with two
expectations at once — the average of the last two years and the same six
months a year ago, both per session. A budget that comes every autumn does not
grow, and a half-year with fewer sessions does not shrink everything.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from typing import Any

from council.course import strip_applicant, strip_result
from council.faction_motions import read_title
from council.topic_page import HIGHLIGHT_MIN_SCORE, is_routine, matters, score, split_sentences, subject_area

#: 2006 holds 70 sessions, every later year around 100 and more: the Ratsinfo
#: began in the middle of it. A curve would start with a rise that never was.
FIRST_YEAR = 2007
#: Half-years a small curve shows, the current one included.
WINDOWS = 10


@dataclass(frozen=True)
class Topic:
    label: str
    pattern: re.Pattern[str]
    #: Key of ``council.topics.POLICY_FIELDS``: the colour on the page.
    field: str


def _topics(lines: str) -> tuple[Topic, ...]:
    out: list[Topic] = []
    field = ""
    for line in lines.strip().splitlines():
        if line.startswith("["):
            field = line.strip("[]")
            continue
        label, pattern = line.split("|", 1)
        out.append(Topic(label.strip(), re.compile(pattern.strip()), field))
    return tuple(out)


#: ``label | pattern`` on the lower-case agenda title, below the policy field
#: they belong to. The label is what the page shows and what "Thema folgen"
#: creates.
TOPICS = _topics(r"""
[klima_umwelt]
Altlasten | altlast|flugplatzbäke|schießanlage|grundwassermonitoring|\bpfas|\bpak-
Baumschutz | baumschutz|baumfäll|ersatzpflanz
Windenergie | windenergie|windkraft|windpark
Solarenergie | solar|photovoltaik
Wärmewende | wärmeplan|wärmewende|fernwärme|geothermie|wärmenetz
Klimaschutz | klimaschutz|klimaneutral|klimaanpassung
Hochwasser und Starkregen | hochwasser|starkregen|überflut|regenwasser
Moore und Naturschutz | \bmoor|naturschutz|landschaftsschutz|artenschutz|biodivers
Müll | abfallgebühr|abfallwirtschaftskonzept|müll(?!er)|recyclinghof|wertstoff|stadtsauber
Verpackungssteuer | verpackungssteuer|mehrweg
Tierschutz | tierschutz|tierheim|stadttauben
[verkehr]
Radverkehr | radverkehr|fahrrad|radweg|radschnellweg
Nahverkehr | \böpnv|\bbus(?!ch)|\bvbn|nahverkehr|stadtbahn|deutschlandticket
Bahnübergänge | bahnübergang|bahnübergänge|bahnstrecke|eisenbahn
Tempo 30 | tempo[ -]?30|tempolimit|geschwindigkeitsbegrenz
Parken | parkgebühr|parkraum|parkplatz|parkplätze|parkhaus|bewohnerpark|\bparken|\bp ?\+ ?r\b
Cäcilienbrücke | cäcilienbrücke
Straßennamen | straßenbenennung|straßenumbenennung|straßenname|umbenennung
Straßenbau | straßenausbau|straßenbau|straßensanierung|fahrbahn
[bauen_wohnen]
Fliegerhorst | fliegerhorst
Wohnungsbau | wohnungsbau|wohnraum|wohnungsgesellschaft|bau-?turbo|sozialwohnung|mietspiegel
Bebauungspläne | bebauungsplan|bebauungspläne
Innenstadt | innenstadt|fußgängerzone|wallring
Bahnhofsviertel | bahnhofsviertel|bahnhofsvorplatz|bahnhofsquartier
Pferdemarkt | pferdemarkt
Stadthafen | \w*hafen\b(?<!schafen)
[bildung]
Kitas | \bkitas?\b|kindertages|kindergart|kindergärt|krippe
Schulbau | schulbau|raumprogramm|(?:neubau|erweiterung|sanierung|umbau)\b.*(?:schule|gymnasium)\b|(?:schule|gymnasium)\b.*(?:neubau|erweiterung|sanierung|umbau)\b
Ganztagsschule | ganztag
Schulessen | schulverpflegung|mittagsverpflegung|mensa\b|mensen\b|schulessen
Universität | universität|universitätsmedizin
[soziales_gesundheit]
Klinikum | klinikum
Obdachlosigkeit | obdach|wohnungslos
Inklusion | inklusion|behinder|barrierefrei|teilhabe
Pflege | pflegest|pflegeheim|pflegebed|pflegepl[aä]tz|pflegekr|altenpflege|kurzzeitpflege|bündnis pflege
Armut | armut|oldenburg-pass|sozialpass|schuldnerberat
Jugendarbeit | jugendzentr|jugendarbeit|freizeitstätte|jugendparlament|jugendbeteil
Drogen und Sucht | drogen|sucht\b|suchthilf|lachgas
Gewaltschutz | gewaltschutz|istanbul|frauenhaus|häusliche gewalt
Corona | corona|covid
[kultur_sport]
Stadion | stadion(?!straße)
Spielplätze | spielpl|spielleit
Sportstätten | sporthalle|sportplatz|sportanlage|turnhalle|sportstätte|kunstrasen
Bäder | schwimmbad|hallenbad|freibad|bäderbetr|flötenteichbad|olantis
Museen | museum|museen|kunsthaus
Weser-Ems-Halle | weser-ems[- ]halle
Partnerstädte | partnerstadt|städtepartner|partnerstädte
[finanzen]
Haushalt | haushaltsplan|haushaltssatzung|haushalt 20|haushaltsentwurf
Haushaltssicherung | haushaltssicherung|haushaltskonsolid|konsolidierung
Grundsteuer und Gewerbesteuer | grundsteuer|gewerbesteuer
[wirtschaft]
Gewerbeflächen | gewerbegebiet|gewerbefläche|meditech|industriegebiet
[sicherheit_ordnung]
Feuerwehr | feuerwehr|rettungsdienst|leitstelle
Sicherheit | sicherheitspartner|ordnungsdienst|videoüberw|kriminal|waffenverbot
Katastrophenschutz | katastrophenschutz|bevölkerungsschutz|sirenen
[verwaltung_digital]
Digitale Verwaltung | digitalisierungsstrategie|smart city|online-dienst|künstliche intelligenz|it-strategie
Bürgerbeteiligung | bürgerbeteil|einwohnerbefrag|bürgerhaushalt
[migration_integration]
Flüchtlinge | flüchtling|geflüchtet|asyl|gemeinschaftsunterk
""")

#: Items about the council itself. After an election a new committee introduces
#: itself, appoints members and reports to the council — none of that is a topic.
_FORMAL = re.compile(
    r"ausschuss.{0,60} vom \d|^bildung de|^besetzung|beratende mitglieder|berufung|^wahl |"
    r"^vorstellung de[sr] (?:dezernat|amt)|niederschrift|protokoll|^genehmigung de|"
    r"^einwohnerfrage|^mitteilungen|^anfragen")


def is_formal(title: str) -> bool:
    return bool(_FORMAL.search(title.lower()))


@lru_cache(maxsize=8192)
def topics_of(title: str) -> tuple[Topic, ...]:
    """The topics an agenda title belongs to. The budget goes through every
    committee as "Teilhaushalt 09 Amt für Klimaschutz und Mobilität": that is
    the budget, not climate protection. Remembered: sixty patterns for each of
    6,000 titles are a fifth of a second, and the titles hardly change."""
    low = title.lower()
    budget = low.startswith("haushalt 20")
    return tuple(t for t in TOPICS if t.pattern.search(low) and (not budget or t.label == "Haushalt"))


def months_back(day: date, months: int) -> date:
    """The same day ``months`` earlier; 31st becomes the 28th where there is none."""
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    return date(year, month + 1, min(day.day, 28) if day.day > 28 else day.day)


def windows(today: date) -> list[tuple[str, str]]:
    """The last :data:`WINDOWS` half-years, oldest first, as ``(after, until)``."""
    edges = [months_back(today, 6 * i).isoformat() for i in range(WINDOWS, 0, -1)] + [today.isoformat()]
    return list(zip(edges, edges[1:], strict=False))


#: Below this a topic is an exception, not a trend.
_MIN_RISING, _MIN_FALLING = 3, 4


def movement(counts: Sequence[int], sessions: Sequence[int]) -> float:
    """How far the current half-year is off what was to be expected.

    Positive: more often than both the last two years and the same months a
    year ago. Negative: less often than both. Zero: in between, or too few to
    tell. ``counts`` and ``sessions`` are aligned with :func:`windows`; the
    result is in standard deviations of a counted number, so 1 of 3 weighs less
    than 4 of 12."""
    now, held = counts[-1], sessions[-1]
    before = sum(sessions[-5:-1])
    if not held or not before or not sessions[-3]:
        return 0.0
    usual = sum(counts[-5:-1]) / before * held
    year_ago = counts[-3] / sessions[-3] * held
    high, low = max(usual, year_ago), min(usual, year_ago)
    if now > high and now >= _MIN_RISING and now > counts[-3]:
        return (now - high) / math.sqrt(high + 1)
    if now < low and low >= _MIN_FALLING - 1 and max(counts[-5:-1]) >= _MIN_FALLING and now < counts[-3]:
        return (now - low) / math.sqrt(low + 1)
    return 0.0


# --- Titles ------------------------------------------------------------------

_TASK = re.compile(
    r"\s+[-–]\s*(?:Beschluss(?:antrag)?|Berichtsantrag|Antrag|Bericht|Feststellungsbeschluss|"
    r"Satzungsbeschluss|Aufstellungsbeschluss|mündlicher Bericht|Sachstand)\b[^-–]*$", re.IGNORECASE)
#: What a land-use plan and a budget drag behind their name in every title.
_TAIL = re.compile(
    r"\s+mit örtlichen Bauvorschriften.*$|\s+mit der mittelfristigen .*$|"
    r"\s+[-–]\s*(?:Grundzüge der Planung|Prüfung der (?:Stellungnahmen|Abwägungsvorschläge)|"
    r"Information vor der).*$", re.IGNORECASE)


def short_title(title: str) -> str:
    """An agenda title without mover, day, task and result."""
    motion = read_title(title)
    text = motion.subject if motion else strip_applicant(strip_result(" ".join((title or "").split())))
    text = _TAIL.sub("", text)
    for _ in range(2):
        text = _TASK.sub("", text).strip(" -–:")
    return text or title


def subject_key(short: str) -> str:
    """The same matter under two dashes or in other capitals is one matter."""
    return short.replace("–", "-").lower()


def main_rows(rows: Iterable[dict], limit: int = 1) -> list[dict]:
    """What a pile of agenda items is about: the subjects that stand there most
    often, among equals the first, each with its first row. Without the items
    that only say "Anfragen und Anregungen"."""
    seen: Counter[str] = Counter()
    first: dict[str, dict] = {}
    for row in rows:
        if is_formal(row["title"]):
            continue
        key = subject_key(short_title(row["title"]))
        seen[key] += 1
        first.setdefault(key, row)
    return [first[key] for key, _ in seen.most_common(limit)]


# --- What was decided last ----------------------------------------------------

#: The newest matters of a field that are looked at, and how many of them a
#: pile on the page holds.
_RECENT, PILE = 12, 4
#: A bequest carries the name of a private person in its title.
_PRIVATE = re.compile(r"vermächtnis|erbschaft", re.IGNORECASE)


_CONDITION = re.compile(r"\berst(?:,| dann,)? (?:wenn|sobald)\b|\bnur\b[^.]{0,12}\bwenn\b|\bvorbehalt", re.IGNORECASE)


def lead_and_condition(summary: str) -> tuple[str, str | None]:
    """The first sentence of a short version, and the one that says it only
    holds if something else happens ("Die Bürgschaft gilt erst, wenn die EU
    zustimmt"): without it the first would promise too much."""
    lead, rest = split_sentences(summary, 1)
    while rest:
        sentence, rest = split_sentences(rest, 1)
        if _CONDITION.search(sentence):
            return lead, sentence
    return lead, None


#: What a sentence can consist of without saying what it is about.
_FILLER = frozenset(
    "der die das den dem des ein eine einen er sie es und in zu zum für über hat haben wird soll sollen ist "
    "rat stadtrat stadt oldenburg ausschuss verwaltung stadtverwaltung beauftragt beauftragte beschlossen beschloss "
    "entschieden zugestimmt geben machen erstellen erarbeiten prüfen "
    "plan konzept gutachten wissenschaftliches auftrag antrag vorschlag bericht".split())


def says_nothing(sentence: str) -> bool:
    """"Die Stadtverwaltung soll einen Plan machen": a plan for what?"""
    return all(w in _FILLER for w in re.findall(r"\w+", sentence.lower()))


def topic_labels(d: dict[str, Any]) -> set[str]:
    return {t.label for t in topics_of(d["title"])}


def piles(decisions: list[dict[str, Any]], matter_of: Mapping[int, int]) -> dict[str, list[dict[str, Any]]]:
    """``policy field ->`` the decisions of its latest matters that weigh most,
    the heaviest first; the field with the heaviest one first.

    A matter counts once and in one field, with its last decision: the council's,
    not the committee's. Three extensions of the same kind of ban or two
    decisions on the hospital would fill a pile with one story: of every kind
    and topic only one, and no two piles with the same topic on top. Only what
    has a short version, the page is made of its sentences."""
    by_id = {d["id"]: d for d in decisions}
    recent: dict[str, list[dict[str, Any]]] = {}
    for m in matters(decisions, matter_of):
        d = by_id[m["decision_ids"][-1]]
        pile = recent.setdefault(m["field"] or "sonstiges", [])
        if (len(pile) < _RECENT and d["simple_summary"]
                and not (is_formal(d["title"]) or is_routine(d["title"]) or _PRIVATE.search(d["title"]))):
            pile.append(d)
    out: dict[str, list[dict[str, Any]]] = {}
    for field, rows in recent.items():
        seen: set[str] = set()
        chosen: list[dict[str, Any]] = []
        for d in sorted(rows, key=lambda d: (score(d), d["session_date"]), reverse=True):
            title = short_title(d["title"])
            told = {subject_area(title), re.split(r"\d", title, maxsplit=1)[0].lower(), *topic_labels(d)}
            if score(d) >= HIGHLIGHT_MIN_SCORE and not told & seen and len(chosen) < PILE:
                seen |= told
                chosen.append(d)
        if chosen and field != "sonstiges":
            out[field] = chosen
    on_top: set[str] = set()
    for field in sorted(out, key=lambda f: -score(out[f][0])):
        out[field].sort(key=lambda d: bool(topic_labels(d) & on_top))
        on_top |= topic_labels(out[field][0])
    return dict(sorted(out.items(), key=lambda p: -score(p[1][0])))


# --- One word over twenty years ------------------------------------------------

_FOLD = str.maketrans("äöüÄÖÜ", "aouAOU")
_TOKEN = re.compile(r"[^\W_]+(?:-[^\W_]+)*")
#: What a search may consist of: letters, digits, space and hyphen.
_WORD = re.compile(r"[^\W_][\w .+-]*", re.UNICODE)
MAX_WORD = 40

#: Short words that begin another word: "Hund" is not in "hundert", "Baum" not
#: in "Baumaßnahme".
_FALSE_FRIENDS = {
    "hund": ("hundert", "hundsmuhl"),
    "baum": ("baumaß", "baumann", "baumarkt", "baumaterial", "baumeister", "baumittel", "baumust"),
    "bus": ("busch", "buss", "busin"),
    "rad": ("radio", "radik", "radiu"),
}
#: In every other sentence of the minutes. The page says so instead of counting.
_STOPWORDS = frozenset(
    "der die das den dem des und oder ein eine einer eines einem einen ist sind war wird werden wurde "
    "nicht auch mit von vom zum zur für auf aus bei nach über unter dass sie er es wir ich man sich "
    "als wie was wer im in an am zu so ob nur noch sei seien habe haben hat kann können soll "
    "beschluss antrag bericht vorlage stadt oldenburg ausschuss rat verwaltung".split())


def fold(text: str) -> str:
    return text.translate(_FOLD).lower()


def _stem(word: str, original: str) -> str:
    """The word without its plural: "Flüchtlinge" also finds the
    "Flüchtlingsunterkunft". "-er" only goes together with an umlaut
    ("Räder"), otherwise "Theater" would lose its end."""
    endings = ("en", "e", "s") if original.lower() == word else ("en", "er", "e", "s")
    for end in endings:
        if word.endswith(end) and len(word) - len(end) >= 4:
            return word[:-len(end)]
    return word


@dataclass(frozen=True)
class Word:
    """A searched word and what counts as its occurrence."""
    text: str
    #: For ``LIKE`` and ``GLOB`` together: find at least every occurrence. The
    #: first is quick and coarse, the second reads only what it leaves.
    like: str
    glob: str
    folded: str
    stem: str
    phrase: re.Pattern[str] | None

    def forms(self, text: str) -> list[str]:
        """The words in ``text`` that count, as written there."""
        if self.phrase:
            return [m.group() for m in self.phrase.finditer(text.translate(_FOLD))]
        return [t for t in _TOKEN.findall(text) if self._counts(t)]

    def _whole(self) -> bool:
        """Up to three letters only count as a word of their own."""
        return not self.phrase and len(self.folded) <= 3 and self.folded not in _FALSE_FRIENDS

    def _counts(self, token: str) -> bool:
        low = fold(token)
        parts = low.split("-")
        noun = token[0].isupper()
        if self._whole():
            # With its umlaut: "Öl" is not the "OL" on a number plate.
            return self.text.lower() in token.lower().split("-")
        if len(self.folded) <= 3 and not noun:
            return self.folded in parts
        if any(p.startswith(self.stem) for p in parts):
            wrong = _FALSE_FRIENDS.get(self.stem, ())
            return (len(self.stem) > 4 or noun) and not any(p.startswith(w) for p in parts for w in wrong)
        # Inside a compound only in nouns: "Stadthafen", not "anregen" for "Regen".
        # A word with a hyphen starts where a part starts: "Shuttle-Bus" is no "E-Bus".
        within, edge = (f"-{low}", "-") if "-" in self.folded else (low, "")
        return noun and len(self.folded) > 4 and (
            edge + self.folded in within or (len(self.stem) > 4 and edge + self.stem in within))


def _like(text: str) -> str:
    """Vowels that may carry an umlaut as ``_`` (SQLite folds only ASCII)."""
    return re.sub(r"[aou]", "_", re.sub(r"([\\%_])", r"\\\1", text))


#: Around a short word: "Öl" stands alone, not in "völlig".
_EDGE = "[^0-9A-Za-zÄÖÜäöüß]"


def _glob(text: str) -> str:
    """The folded letters as a pattern that names every way to write them:
    "auto" is ``[aAäÄ][uUüÜ][tT][oOöÖ]``. The ``LIKE`` alone ("%__t_%") fits
    every title; until 12/2026 "Auto" and "Sauna" were turned away as words
    that stand everywhere."""
    with_umlaut = {"a": "aAäÄ", "o": "oOöÖ", "u": "uUüÜ"}
    return "".join("[" + with_umlaut.get(c, c + (c.upper() if len(c.upper()) == 1 else "")) + "]" for c in text)


def parse_word(raw: str) -> Word | None:
    """The search behind an input, ``None`` if it is none (empty, signs only,
    a word every text contains)."""
    text = " ".join(raw.split())
    if not 2 <= len(text) <= MAX_WORD or not _WORD.fullmatch(text) or text.lower() in _STOPWORDS:
        return None
    words = text.split()
    if len(words) == 1:
        folded = fold(text)
        stem = _stem(folded, text)
        letters = _glob(stem)
        if len(folded) <= 3 and folded not in _FALSE_FRIENDS:
            letters = f"{_EDGE}{letters}{_EDGE}"
        return Word(text, f"%{_like(stem)}%", f"*{letters}*", folded, stem, None)
    parts = [_stem(fold(w), w) for w in words]
    pattern = r"[\s-]+".join(re.escape(p) + ("" if p[-1].isdigit() else r"\w*") for p in parts)
    return Word(text, "%" + "%".join(_like(p) for p in parts) + "%", "*" + "*".join(_glob(p) for p in parts) + "*", fold(text), " ".join(parts),
                re.compile(rf"(?<!\w){pattern}(?!\d)", re.IGNORECASE))


def other_forms(word: Word, texts: Iterable[str], limit: int = 4) -> list[str]:
    """What else was counted besides the word itself, most frequent first."""
    seen: Counter[str] = Counter()
    written: dict[str, str] = {}
    for t in texts:
        for f in set(word.forms(t)):
            seen[f.lower()] += 1
            written.setdefault(f.lower(), f)
    own = word.text.lower()
    return [] if word.phrase else [written[k] for k, _ in seen.most_common(limit + 1) if k != own][:limit]


def field_of(word: str) -> str | None:
    """The policy field a searched word belongs to, ``None`` if it is open.
    "Oldenburg" or "Kosten" belong to none."""
    known = {w.lower(): field for _, w, field in NEW_WORDS}
    topic = next((t for t in TOPICS if t.pattern.search(word.lower())), None)
    return known.get(word.lower()) or (topic.field if topic else None)


#: Start points of the word search.
SUGGESTIONS = ("Innenstadt", "Klimaschutz", "Corona", "Stadion", "Hafen")

#: One word per year that was never said in the council before, read by hand
#: from the words new in the minutes of each year (22.12.2026; every one
#: checked: no hit in an earlier year), each with its policy field. A new year
#: needs a new line.
NEW_WORDS: tuple[tuple[int, str, str], ...] = (
    (2014, "Willkommenskultur", "migration_integration"),
    (2015, "Erstaufnahmeeinrichtung", "migration_integration"),
    (2016, "Gesundheitskarte", "soziales_gesundheit"),
    (2017, "Bäderstrategie", "kultur_sport"),
    (2018, "Ernährungsrat", "klima_umwelt"),
    (2019, "Fridays for Future", "klima_umwelt"),
    (2020, "Corona", "soziales_gesundheit"),
    (2021, "Impfquote", "soziales_gesundheit"),
    (2022, "Energiekrise", "klima_umwelt"),
    (2023, "Deutschlandticket", "verkehr"),
    (2024, "Bezahlkarte", "migration_integration"),
    (2025, "Bau-Turbo", "bauen_wohnen"),
    (2026, "Wanderwald", "klima_umwelt"),
)


# --- One word takes the place of another ----------------------------------------

@dataclass(frozen=True)
class Spelling:
    """A word as the page writes it, and how to find it in a text. `sure` is in
    every hit: looking for plain letters first is ten times faster than the pattern."""
    text: str
    sure: str
    pattern: re.Pattern[str]

    def stands_in(self, text: str) -> bool:
        return self.sure in text and bool(self.pattern.search(text))


def _spelling(text: str, sure: str, pattern: str) -> Spelling:
    return Spelling(text, sure, re.compile(rf"\b{pattern}"))


#: Two words for much the same thing, the second of which took over. Read by
#: hand (27.12.2026) from the original text of the minutes. Not taken: "Bürger"
#: and "Einwohner" (how questions are recorded, not how people speak),
#: "Radfahrer" and "Radfahrende" (it turned back), "Energiewende" and
#: "Wärmewende" (a handful of minutes a year).
WORD_CHANGES: tuple[tuple[Spelling, Spelling], ...] = (
    (_spelling("behindertengerecht", "ehindertengerecht", "[bB]ehindertengerecht"),
     _spelling("barrierefrei", "arrierefrei", "[bB]arrierefrei")),
    (_spelling("Hauptschule", "Hauptschul", "Hauptschul"), _spelling("Oberschule", "Oberschul", "Oberschul")),
    (_spelling("Internet", "Internet", "Internet"), _spelling("digital", "igital", "[dD]igital")),
    (_spelling("Lehrer", "Lehrer", r"Lehrer(?:n|s|in|innen)?\b"), _spelling("Lehrkräfte", "Lehrkr", "Lehrkr[aä]ft")),
    (_spelling("Studenten", "Student", r"Student(?:en|in|innen)?\b"),
     _spelling("Studierende", "Studierende", "Studierende")),
    (_spelling("Mitarbeiter", "Mitarbeiter", r"Mitarbeiter(?:n|s|in|innen)?\b"),
     _spelling("Mitarbeitende", "Mitarbeitende", "Mitarbeitende")),
)
_BROKEN_WORD = re.compile(r"-\s?\n(?=[a-zäöü])")


def count_changes(minutes: Iterable[tuple[int, str]], years: Sequence[int]) -> list[tuple[list[int], list[int]]]:
    """Per pair of :data:`WORD_CHANGES` in how many minutes of each year the
    two words stand. Minutes, not mentions: "Mitarbeiterinnen und Mitarbeiter"
    says it twice, and one long debate would make a year."""
    seen: Counter[tuple[str, int]] = Counter()
    for year, text in minutes:
        whole = _BROKEN_WORD.sub("", text)
        seen.update((word.text, year) for pair in WORD_CHANGES for word in pair if word.stands_in(whole))
    return [([seen[before.text, y] for y in years], [seen[after.text, y] for y in years]) for before, after in WORD_CHANGES]


def ahead_since(before: Sequence[int], after: Sequence[int]) -> int | None:
    """Index of the year from which on the new word was never behind again,
    ``None`` while it still is."""
    since = None
    for i in range(len(after) - 1, -1, -1):
        if after[i] < before[i]:
            break
        if after[i] > before[i]:
            since = i
    return since


# --- Council and committee ------------------------------------------------------

def council_and_committee(decisions: Iterable[dict[str, Any]]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Per template the last word of a committee before the council's, and the
    council's own, oldest first. ``decisions`` carry ``template``, ``committee``,
    ``day`` and ``id``; templates that only one of the two voted on are left out."""
    by_template: dict[str, list[dict[str, Any]]] = {}
    for d in decisions:
        by_template.setdefault(d["template"], []).append(d)

    def when(d: dict[str, Any]) -> tuple[str, int]:
        return d["day"], d["id"]
    out: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for rows in by_template.values():
        council = max((d for d in rows if d["committee"] == "Rat"), key=when, default=None)
        committee = council and max((d for d in rows if d["committee"] != "Rat" and d["day"] <= council["day"]),
                                    key=when, default=None)
        if council and committee:
            out.append((committee, council))
    return sorted(out, key=lambda pair: when(pair[1]))


@dataclass(frozen=True)
class SecondTry:
    """A matter the council rejected and later adopted. Both decisions as
    ``(session, item number)``: their ids change when minutes are read again."""
    title: str
    note: str
    rejected: tuple[int, str]
    accepted: tuple[int, str]


#: Read by hand from all 95 rejections of the council (27.12.2026), the newest first.
SECOND_TRIES: tuple[SecondTry, ...] = (
    SecondTry("Öffentliche Toiletten", "Beschlossen ist ein Konzept für die Stadtteile, für Spielplätze eine Prüfung.",
              (4299, "12.3"), (4695, "14.11")),
    SecondTry("Satzung gegen Zweckentfremdung von Wohnungen", "Beide Male ging es um den Auftrag für einen Entwurf.",
              (3179, "11.2"), (4513, "17.6")),
    SecondTry("Pflegeeinrichtung an der Schinkelstraße", "Der erste Plan sah auch Wohnungen und Gewerbe vor.",
              (2737, "7.1"), (3180, "14.1")),
    SecondTry("Straßenausbaubeiträge abschaffen", "Seitdem zahlen Anlieger nicht mehr für den Ausbau ihrer Straße.",
              (2277, "12.3"), (3175, "7.1")),
    SecondTry("Bettensteuer aufheben", "Im November 2012 kam sie neu, im April 2013 fiel sie endgültig.",
              (1756, "6.3"), (1757, "9.9")),
)


# --- The evening of a session -------------------------------------------------

_CLOCK = re.compile(r"(\d{1,2})[:.](\d{2})")
#: Sessions that only swear somebody in or repeat a vote are over in minutes.
MIN_EVENING = 30


def minutes_between(start: str | None, end: str | None) -> int | None:
    a, b = _CLOCK.search(start or ""), _CLOCK.search(end or "")
    if not a or not b:
        return None
    n = int(b[1]) * 60 + int(b[2]) - int(a[1]) * 60 - int(a[2])
    return n + 24 * 60 if n < 0 else n
