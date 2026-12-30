"""Suchtext der Beschluss-Liste → SQL-Bedingung.

Bis 10/2026 suchte die Liste die ganze Eingabe als EINE Zeichenkette
(``LIKE '%<Eingabe>%'``). „PAK-Belastung“ fand den Ratsbeschluss vom
31.08.2026, „PAK Belastung“ fand nichts — und ein Nutzer schloss daraus, der
Beschluss fehle. Jetzt wird jedes Wort einzeln verlangt (UND), egal in welchem
der drei Felder es steht; Bindestrich, Leerzeichen und Satzzeichen trennen
gleichermaßen. Wer einen Wortlaut braucht, setzt ihn in Anführungszeichen.

Warum LIKE und nicht die FTS-Tabelle ``council_decisions_fts``: Die indiziert
auch den Vorlagen-Volltext, die Liste hat aber immer nur Titel, Beschlusstext
und Kurzfassung durchsucht — mit FTS bekäme „Radweg“ plötzlich jeden Beschluss,
dessen Vorlage das Wort irgendwo auf Seite 12 erwähnt, und die Zählung im Kopf
der Liste spränge. FTS findet außerdem nur ganze Wörter (bzw. Präfixe); das
Deutsche verlangt aber Teilwörter: „Straße“ muss „Fliegerhorststraße“ finden.
Die MCP-Suche nimmt bewusst FTS (Relevanz-Ranking, ODER) — dort sortiert die
Relevanz, hier das Datum.
"""
from __future__ import annotations

import difflib
import itertools
import math
import re
import sqlite3
from collections.abc import Callable

from kern.dbfehler import tabelle_fehlt

# Wörter, unter denen ein Gegenstand in den Unterlagen anders heißt als im
# Sprachgebrauch. Jede Gruppe gilt in beide Richtungen; Schreibung wie nach
# fold() (klein, ss statt ß).
SYNONYM_GROUPS: tuple[frozenset[str], ...] = (
    # Die Stadt führt die Straße seit dem B-Plan N-777 G als
    # „Entlastungsstraße“ (gemessen 21.10.2026: alle 33 Beschlüsse mit dem
    # Wort betreffen den Fliegerhorst); gesprochen und in Anfragen von 2023/24
    # heißt sie „Fliegerhorststraße“. Ohne die Gruppe endete die Suche nach
    # dem gängigen Namen 2024.
    frozenset({"fliegerhorststrasse", "entlastungsstrasse"}),
    # Echte Null-Treffer-Suchbegriffe aus der Nutzungsanalyse (12/2026):
    # Bürger suchen umgangssprachlich, die Stadt nutzt amtliche Begriffe.
    frozenset({"bplan", "b-plan", "bebauungsplan"}),
    frozenset({"nachtbürgermeister", "nachtbürgermeisterin", "nachtkultur"}),
    frozenset({"beerdigung", "bestattung", "friedhof", "friedhöfe", "krematorium"}),
    frozenset({"zweitsprache", "sprachförderung", "sprachbildung"}),
    frozenset({"gutschein", "wertgutschein", "bezahlkarte"}),
    frozenset({"ehnernviertel", "ehnernstrasse"}),
    frozenset({"kita", "kindertagesstätte", "kindertagesbetreuung", "kindertagespflege"}),
    frozenset({"gebühr", "gebühren", "elternbeitrag", "elternbeiträge"}),
    frozenset({"finanzausschuss", "finanzen und beteiligungen"}),
)

# Mehrwort-Ausdrücke, die in den Ratsunterlagen unter einem anderen Fachwort
# stehen. Werden VOR der Wortzerlegung durch ihre Gruppe ersetzt, damit z. B.
# „deutsch als zweitsprache“ nicht am fehlenden Einzelwort „deutsch“ scheitert.
PHRASE_SYNONYMS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("deutsch als zweitsprache", ("deutsch als zweitsprache", "sprachförderung", "sprachbildung")),
)

_PHRASE = re.compile(r'"([^"]+)"')
_WORD = re.compile(r"[^\W_]+")
_EDGE = re.compile(r"^[^\w]+|[^\w]+$")
# Füllwörter, die der Rückfall (``relaxed``) überspringt. Kommen sie aus einem
# eingefügten Titel, zählen sie sonst als Begriffe mit — und „der“ steckt als
# Teilwort in fast jedem Text.
_STOPWORDS = frozenset(
    "der die das des dem den ein eine einer eines einem einen und oder in im am an "
    "auf aus bei mit nach von vom zu zum zur für über unter vor bis ist sind wird "
    "werden wurde sowie als auch nicht".split())
# Endungen, die der Rückfall abschneidet: „Schießstandes“ findet dann
# „Schießstand“, „festgestellten“ „festgestellt“. Nur an langen Wörtern, und
# weil LIKE ein Teilwort sucht, findet der Stamm die längere Form weiter.
_SUFFIXES = ("es", "en", "er", "em", "e", "s", "n")
_STEM_MIN = 7
# Die TOP-Nummer vorn an einem eingefügten Tagesordnungspunkt: „Ö 10.5“,
# „TOP 7“, „DZT 1“, „N 3.1“. Sie steht in keinem durchsuchten Feld.
_AGENDA_NUMBER = re.compile(r"^\s*(?:(?:top|ö|n|dzt)\s*)?\d+(?:\.\d+)*\.?(?=\s)", re.IGNORECASE)
# „Vorlage 26/0622“: das Wort vor einer Vorlagennummer. Es steht in fast jedem
# Beschluss nur zufällig, die Nummer allein trifft genau den gemeinten.
_TEMPLATE_WORD = re.compile(
    r"\b(?:beschluss|rats)?vorlagen?(?:[\s-]*(?:nummer|nr\.?))?:?\s+(?=\d{2}/\d{3,4}\b)", re.IGNORECASE)
# Umlaute, wie sie ohne deutsche Tastatur getippt werden. „eue“, „aue“ und
# „que“ sind keine („neue“, „Bauer“, „Quelle“).
_TRANSCRIBED = re.compile(r"(?<![aeq])ue|ae|oe")
_TO_UMLAUT = {"ae": "ä", "oe": "ö", "ue": "ü"}
# Der Rückfall verlangt drei Viertel der Begriffe.
_RELAXED_SHARE = 0.75
# Ab so vielen „ss“ in einem Wort nur noch die zwei reinen Schreibungen statt
# aller Mischungen — sonst wüchse die Abfrage mit 2^n.
_MAX_SS_MIX = 3


def fold(text: str) -> str:
    """Die Schreibung, in der Suchbegriffe verglichen werden."""
    return text.lower().replace("ß", "ss")


def _stem(word: str) -> str:
    if len(word) < _STEM_MIN:
        return word
    for suffix in _SUFFIXES:
        if word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def search_terms(query: str, relaxed: bool = False) -> list[tuple[str, ...]]:
    """Die Begriffe einer Eingabe; jeder ist ein Tupel von Alternativen
    (ein Synonym erweitert ihn), und jeder Begriff muss vorkommen.

    - ``"…"`` bleibt ein Wortlaut.
    - Ein Stück mit Ziffer bleibt ganz: „26/0459“, „31.08.“, „N-777“ —
      zerlegt träfe „26“ jeden Beschluss von 2026.
    - Einzelne Buchstaben fallen weg, solange etwas anderes übrig bleibt;
      aus „N-777 G“ würde sonst ein „g“, das fast alles trifft.
    """
    query = _TEMPLATE_WORD.sub("", query)
    if relaxed:
        query = _AGENDA_NUMBER.sub("", query)
    raw: list[str] = [fold(p).strip() for p in _PHRASE.findall(query)]
    rest = _PHRASE.sub(" ", query)
    phrase_groups: list[tuple[str, ...]] = []
    rest_folded = fold(rest)
    for phrase, alts in PHRASE_SYNONYMS:
        if phrase in rest_folded:
            rest_folded = rest_folded.replace(phrase, " ")
            phrase_groups.append(alts)
    words: list[str] = []
    for chunk in rest_folded.split():
        if any(ch.isdigit() for ch in chunk):
            literal = _EDGE.sub("", chunk)
            if literal:
                raw.append(literal)
        else:
            words += _WORD.findall(chunk)
    longer = [w for w in words if len(w) > 1]
    words = longer if (longer or raw or phrase_groups) else words
    if relaxed:
        content = [w for w in words if w not in _STOPWORDS]
        words = [_stem(w) for w in (content or words)]
    raw += words
    terms: list[tuple[str, ...]] = list(phrase_groups)
    for term in raw:
        if not term:
            continue
        group = next((g for g in SYNONYM_GROUPS
                      if term in g or (relaxed and term in {_stem(x) for x in g})), None)
        alternatives = (term, *sorted(group - {term})) if group else (term,)
        if alternatives not in terms:
            terms.append(alternatives)
    return terms


def with_umlauts(query: str) -> str:
    """„Caecilienbruecke“ → „Cäcilienbrücke“; unverändert, wenn nichts zu tun ist."""
    def umlaut(m: re.Match[str]) -> str:
        letter = _TO_UMLAUT[m.group().lower()]
        return letter.upper() if m.group()[0].isupper() else letter
    return re.sub(_TRANSCRIBED.pattern, umlaut, query, flags=re.IGNORECASE)


def spellings(term: str) -> list[str]:
    """Die Schreibungen, unter denen ein gefalteter Begriff im Text stehen
    kann. SQLite-LIKE faltet nur ASCII — „änderung“ fände „Änderung“ nicht,
    „strasse“ nicht „Straße“. Statt den Text in SQL umzuschreiben (gemessen
    dreimal so langsam: ``replace`` über jeden Beschlusstext), bekommt der
    Begriff seine Varianten: jedes „ss“ auch als „ß“, ein Umlaut am Anfang
    auch groß."""
    parts = term.split("ss")
    if len(parts) == 1:
        forms = [term]
    elif len(parts) - 1 <= _MAX_SS_MIX:
        forms = ["".join(itertools.chain.from_iterable(zip(parts, seps))) + parts[-1]
                 for seps in itertools.product(("ss", "ß"), repeat=len(parts) - 1)]
    else:
        forms = [term, term.replace("ss", "ß")]
    if term[:1] in "äöü":
        forms += [f[0].upper() + f[1:] for f in forms]
    return forms


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# Die Vorlagennummer gehört dazu: „22/0257“ ist eine der Eingaben, mit der
# Leute einen Beschluss suchen, und sie steht oft in keinem der Texte.
_FIELDS = ("d.title", "d.official_text", "d.summary", "d.template_number")


def text_filter(query: str, relaxed: bool = False) -> tuple[str, list[str]] | None:
    """SQL-Bedingung (auf Alias ``d`` = council_decisions) samt Parametern,
    oder None, wenn die Eingabe keinen Suchbegriff enthält.

    Jeder Begriff darf in einem anderen Feld stehen als der
    nächste — gesucht wird je Begriff in allen.

    ``relaxed`` ist der Rückfall, wenn die strenge Suche nichts findet: Wer
    einen TOP aus dem Protokoll einfügt, bringt Wörter mit, die bei uns nicht
    stehen — „Ö 10.5“, „- Beschlussantrag“, oder der Titel ist bei uns kürzer
    (gemessen am 21.10.2026: der PAK-Beschluss endet auf Prod „… im Bereich“,
    im Protokoll geht er weiter). Dann reichen drei Viertel der Begriffe, ohne
    Füllwörter und mit abgeschnittenen Endungen."""
    terms = search_terms(query, relaxed=relaxed)
    if not terms:
        return None
    clauses: list[str] = []
    params: list[str] = []
    for alternatives in terms:
        likes = [f"%{_escape_like(s)}%" for a in alternatives for s in spellings(a)]
        clauses.append("(" + " OR ".join(
            f"{field} LIKE ? ESCAPE '\\'" for _ in likes for field in _FIELDS) + ")")
        params += [like for like in likes for _ in _FIELDS]
    if relaxed and len(clauses) > 2:
        # Ein erfüllter Begriff zählt in SQLite als 1 — die Summe ist die
        # Zahl der getroffenen Begriffe. coalesce, weil ein leeres Feld
        # (summary, template_number) den Vergleich zu NULL macht, und NULL in
        # einer Summe macht die ganze Summe NULL: Der Rückfall fand so nichts.
        need = math.ceil(_RELAXED_SHARE * len(clauses))
        return "(" + " + ".join(f"coalesce({c}, 0)" for c in clauses) + f") >= {need}", params
    return "(" + " AND ".join(clauses) + ")", params


def has_relaxed_fallback(query: str) -> bool:
    """Ob der Rückfall etwas anderes suchen würde als die strenge Suche."""
    if not query:
        return False
    relaxed = text_filter(query, relaxed=True)
    return relaxed is not None and relaxed != text_filter(query)


def count_rows(conn, where: str, params: list) -> int:
    """Zahl der Beschlüsse zu einer WHERE-Klausel aus ``_decision_where``."""
    row = conn.execute(
        f"""SELECT COUNT(*) FROM council_decisions d
            JOIN council_sessions cs ON cs.ksinr = d.ksinr {where}""",
        params,
    ).fetchone()
    return row[0] if row else 0


# ---- Questions instead of keywords (the public search, `/suche`) ----------
# Agents and people type whole questions into the search: „Was hat der Rat zum
# Stadion beschlossen" found ONE decision on 07.12.2026, „Stadion" 189 —
# every word of the question had to stand in the text, „hat" and „beschlossen"
# included. These words say nothing about WHICH decision is meant: question
# words, auxiliary verbs, the council itself, the city (everything here is
# Oldenburg) and the verbs of deciding. Only for the public search; the search
# of the app takes what it is given.
_FRAGE_WOERTER = frozenset(fold(w) for w in (
    "was wer wen wem wessen wie wann wo woher wohin warum wieso weshalb welche welcher welches "
    "welchen gibt gab es hat haben hatte hatten habe hast habt du ist sind war waren wird werden wurde "
    "wurden worden sein kann können konnte soll sollen sollte will wollen darf "
    "mir mich ich wir uns sie ihr man etwas alles schon noch bisher zuletzt aktuell derzeit "
    "eigentlich bitte denn dazu darüber davon dafür dagegen hier dort so mal einfach nochmal "
    "passiert passiertes neue neuen neues neuer alten alte altes ehemaligen ehemalige "
    "rat rats stadtrat stadtrats ratsmitglieder ausschuss ausschüsse stadt oldenburg "
    "oldenburger oldenburgs beschlossen beschließen beschlossene beschluss beschlüsse "
    "entschieden entscheiden entscheidung entscheidungen abgestimmt abstimmung "
    "kostet gekostet teuer gesagt sagen gemacht machen geplant planen vor gegen gestimmt stimmen stimmte zugestimmt".split()))
# The fillers of the relaxed search count too (`der`, `zum`, `über` …).
_FRAGE_WOERTER = _FRAGE_WOERTER | _STOPWORDS

_QUESTION_START = re.compile(
    r"^\s*(?:was|wer|wen|wem|wie|wann|wo|woher|wohin|warum|wieso|weshalb|welch\w*|"
    r"gibt\s+es|gab\s+es|hast\s+du|habt\s+ihr|hat\s+(?:der|die|das)|"
    r"kann|können|darf|wurde|wurden|wird|werden|ist\s+|sind\s+)\b",
    re.IGNORECASE,
)


def is_question(query: str) -> bool:
    """Sieht die Eingabe wie eine ganze Frage aus (Fragezeichen oder
    Frageanfang mit mindestens drei Wörtern)?"""
    q = " ".join((query or "").split())
    if not q:
        return False
    if q.endswith("?"):
        return len(q.split()) >= 2
    return len(q.split()) >= 3 and bool(_QUESTION_START.match(q))


def keywords_of_question(query: str) -> str:
    """The words of a question that say what it is about: „Was hat der Rat zum
    Stadion beschlossen?" → „Stadion". Quoted phrases and pieces with a digit
    stay untouched (`"Bahnhof Süd"`, `26/0459`, `N-777`). If nothing is left —
    the question consisted of question words only — the input stays as it is.
    """
    phrases = _PHRASE.findall(query)
    kept: list[str] = [f'"{p}"' for p in phrases]
    for chunk in _PHRASE.sub(" ", query).split():
        if any(ch.isdigit() for ch in chunk):
            kept.append(chunk)
            continue
        word = _EDGE.sub("", chunk)
        if word and fold(word) not in _FRAGE_WOERTER:
            kept.append(word)
    return " ".join(kept) if kept else " ".join(query.split())


#: Up to this length a word has to stand alone: "Müll" begins "Müllersweg",
#: "Bus" begins "Busch".
_WHOLE_WORD_MAX = 4
_UMLAUTS = str.maketrans("äöü", "aou")


def content_words(text: str) -> list[str]:
    """The words of ``text`` that say what it is about, folded — without
    question words, fillers, the council and the city. ``[]`` if nothing is
    left ("der", "Rat")."""
    return [w for w in _WORD.findall(fold(text)) if w not in _FRAGE_WOERTER and len(w) > 1]


def begins_word(word: str, text_words: list[str]) -> bool:
    """Whether a folded ``word`` begins one of ``text_words``; a short one has
    to be the word. Inflection and umlauts do not count ("Bahnübergang" finds
    "Bahnübergänge")."""
    if len(word) <= _WHOLE_WORD_MAX:
        return word in text_words
    stem = _stem(word).translate(_UMLAUTS)
    return any(w.translate(_UMLAUTS).startswith(stem) for w in text_words)


def title_hits_first(rows: list[dict], query: str) -> list[dict]:
    """The same rows, those first whose title carries the words — at the start
    or the end of a word, where a compound has them ("Stadthafen"). The search
    looks into the middle of words and into the whole resolution: "Bus" found
    building plans at Krusenbusch, "Fliegerhorst" a motion that names it once.
    A short word that only begins another counts half ("Müllersweg")."""
    words = content_words(query)

    def hits(row: dict) -> float:
        title = _WORD.findall(fold(row.get("title") or ""))
        return sum(1.0 if begins_word(w, title) or any(t.endswith(w) for t in title)
                   else 0.5 if any(t.startswith(w) for t in title) else 0.0 for w in words)
    return sorted(rows, key=lambda row: -hits(row))


def fts_and_match(query: str) -> str | None:
    """Strenge UND-FTS5-Anfrage als Null-Treffer-Rückfall für den
    Vorlagen-Volltext (z. B. ``edeka lager`` → EDEKA-Lagerhallen in der
    Vorlage). Bleibt leer bei Anführungszeichen (exakter Wortlaut) oder wenn
    keine tragfähigen Wörter übrig bleiben."""
    if not query or '"' in query:
        return None
    base = keywords_of_question(query) if is_question(query) else query
    words = [w for w in re.findall(r"[0-9a-zäöü]+", fold(base))
             if len(w) >= 3 and w not in _STOPWORDS and not w.isdigit()]
    words = list(dict.fromkeys(words))[:6]
    if not words:
        return None
    parts = [f"{_stem(w)}*" if len(w) >= 5 else w for w in words]
    return " AND ".join(parts)


_VOCAB_CACHE: dict[int, tuple[int, dict[str, str]]] = {}


def suggest_typo_correction(conn, query: str) -> str | None:
    """Bei exakt einem längeren Wort ohne Treffer (z. B. ``Flierghorst`` →
    ``Fliegerhorst``) gegen das bekannte Oldenburger Entitäten- und
    Ortsvokabular prüfen. Läuft nur als letzter Null-Treffer-Rückfall."""
    q = " ".join((query or "").split())
    if not q or " " in q or '"' in q or any(ch.isdigit() for ch in q):
        return None
    word = fold(_EDGE.sub("", q))
    if len(word) < 6 or not word.isalpha():
        return None
    key = id(conn)
    try:
        n_ent = conn.execute("SELECT COUNT(*) FROM council_entities").fetchone()[0]
    except sqlite3.OperationalError as fehler:
        if not tabelle_fehlt(fehler):
            raise
        return None
    cached = _VOCAB_CACHE.get(key)
    if cached is None or cached[0] != n_ent:
        vocab_map: dict[str, str] = {}
        for sql in (
            "SELECT name FROM council_entities WHERE name IS NOT NULL",
            "SELECT name FROM council_locations WHERE name IS NOT NULL",
        ):
            try:
                for (name,) in conn.execute(sql).fetchall():
                    for tok in _WORD.findall(name or ""):
                        ft = fold(tok)
                        if len(ft) >= 6 and ft.isalpha():
                            vocab_map.setdefault(ft, tok)
            except sqlite3.OperationalError as fehler:
                if not tabelle_fehlt(fehler):
                    raise
        if len(_VOCAB_CACHE) > 8:
            _VOCAB_CACHE.clear()
        _VOCAB_CACHE[key] = (n_ent, vocab_map)
    vocab_map = _VOCAB_CACHE[key][1]
    if not vocab_map or word in vocab_map:
        return None
    matches = difflib.get_close_matches(word, list(vocab_map.keys()), n=1, cutoff=0.82)
    return vocab_map[matches[0]] if matches else None


_JOINED_STREET = re.compile(r"\b([A-ZÄÖÜa-zäöü]{2,}er)(?:stra(?:ß|ss)e|str\.)", re.IGNORECASE)


def split_street(conn, query: str) -> str:
    """„Cloppenburgerstraße“ → „Cloppenburger Straße“, if that is a street we
    know and the joined one is not („Kaiserstraße“ stays)."""
    def split(m: re.Match[str]) -> str:
        first = m[1][0].upper() + m[1][1:].lower()
        try:
            names = {r[0] for r in conn.execute(
                "SELECT name FROM council_locations WHERE name IN (?, ?)", (f"{first} Straße", f"{first}straße"))}
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            names = set()
        return f"{first} Straße" if names == {f"{first} Straße"} else m[0]
    return _JOINED_STREET.sub(split, query or "")


def _fts_ids(conn, match: str, limit: int = 200) -> list[int]:
    try:
        rows = conn.execute(
            "SELECT rowid FROM council_decisions_fts WHERE council_decisions_fts MATCH ? "
            "ORDER BY rank LIMIT ?",
            (match, limit),
        ).fetchall()
        return [int(r[0]) for r in rows]
    except sqlite3.OperationalError as fehler:
        if not tabelle_fehlt(fehler) and "fts5" not in str(fehler).lower():
            raise
        return []


def resolve_search_where(
    conn,
    where_for: Callable[[str, bool], tuple[str, list]],
    query: str,
) -> tuple[str, list, int, str | None]:
    """Gemeinsame Kaskade für ``search_decisions`` und ``count_decisions``,
    damit Trefferzahl und Trefferliste niemals auseinanderlaufen:

    0. „Cloppenburgerstraße“ als „Cloppenburger Straße“ gelesen — vorweg, weil
       ein, zwei Titel mit derselben Schreibweise die Kaskade sonst beenden.
    1. Strenge LIKE-Suche (inkl. Synonyme & Mehrwort-Synonyme).
    2. Bei 0 Treffern: ae/oe/ue als Umlaut gelesen, dann Fragewörter
       streichen (falls Frage) bzw. entspannte LIKE-Suche (3/4 der Begriffe,
       ohne Füllwörter, mit Stammkürzung).
    3. Bei 0 Treffern: strenge UND-FTS5-Suche im Vorlagen-Volltext, danach
       Schritt 2 und 3 mit ae/oe/ue als Umlaut.
    4. Bei 0 Treffern und einem einzelnen Wort ≥ 6 Zeichen: Tippfehler-Rückfall
       gegen bekannte Oldenburger Entitäten/Orte.
    """
    street = split_street(conn, query)
    if street != (query or ""):
        w, p, n, corrected = resolve_search_where(conn, where_for, street)
        if n:
            # Plus the few titles that write it joined themselves.
            joined, joined_p = where_for(query, False)
            w, p = f"WHERE ({w.removeprefix('WHERE ')}) OR ({joined.removeprefix('WHERE ')})", [*p, *joined_p]
            return w, p, count_rows(conn, w, p), corrected or street

    where0, params0 = where_for(query, False)
    n = count_rows(conn, where0, params0)
    if n or not (query or "").strip():
        return where0, params0, n, None

    # Ohne Umlaute getippt: „Gebuehren“ steht in keinem Text, „Gebühren“ schon.
    umlauts = with_umlauts(query)
    if umlauts != query:
        w, p = where_for(umlauts, False)
        n = count_rows(conn, w, p)
        if n:
            return w, p, n, umlauts

    # Schritt 2: Frage → Stichwörter, sonst entspannte Suche.
    if is_question(query):
        kw = keywords_of_question(query)
        if kw and kw != query:
            for relaxed in (False, True):
                w, p = where_for(kw, relaxed)
                n = count_rows(conn, w, p)
                if n:
                    return w, p, n, None
    if has_relaxed_fallback(query):
        w, p = where_for(query, True)
        n = count_rows(conn, w, p)
        if n:
            return w, p, n, None

    # Schritt 3: Strenge UND-FTS5-Suche über den Vorlagen-Volltext.
    match = fts_and_match(query)
    if match:
        ids = _fts_ids(conn, match)
        if ids:
            base_w, base_p = where_for("", False)
            ph = ",".join("?" * len(ids))
            fts_w = f"{base_w} AND d.id IN ({ph})" if base_w else f"WHERE d.id IN ({ph})"
            fts_p = [*base_p, *ids]
            n = count_rows(conn, fts_w, fts_p)
            if n:
                return fts_w, fts_p, n, None

    # „Baeume faellen“: also the spelling with umlauts may need the relaxed search.
    if umlauts != query:
        w, p, n, _ = resolve_search_where(conn, where_for, umlauts)
        if n:
            return w, p, n, umlauts

    # Schritt 4: Einzelwort-Tippfehler („Flierghorst“ → „fliegerhorst“).
    corrected = suggest_typo_correction(conn, query)
    if corrected:
        for relaxed in (False, True):
            w, p = where_for(corrected, relaxed)
            n = count_rows(conn, w, p)
            if n:
                return w, p, n, corrected

    return where0, params0, 0, None
