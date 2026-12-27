"""What the start page shows of the council (flag ``startseite-suche``).

Three things, all only from what guests can open anyway:

* ``points`` — the items that mattered in the latest council meetings, with
  the state of each: the result from the minutes, the preliminary one from the
  recording, or none yet.
* ``keywords`` — the words under the search field: what the agendas of the
  last weeks were about, weighed by how far an item reaches.
* ``topic_named`` — the one topic page the preview under that field shows.

Everything is picked here, not in the browser: the page is delivered as
finished HTML, and the app can take the same answer later.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from kern import features

from . import city_topics, mail_bausteine, outcome_note, session_report, videos
from .decision_search import begins_word, content_words

#: How many items the page shows.
POINTS = 3
#: So many council meetings back at most. A meeting that only set up its own
#: committees fills no row — the one before it usually does.
MEETINGS = 6

#: Keywords under the field, and the days their agendas reach back. The second
#: window is for the summer break, when sixty days hold next to nothing.
KEYWORDS = 5
KEYWORD_DAYS = (60, 150)

#: Words people type, with the pattern that finds them in an agenda title. The
#: list is by hand: titles say "Verordnung über Parkgebühren" and "Budget des
#: Amtes 53", and only a person knows which of the two is a word to search for.
#: Which of them stand on the page, the agendas decide. On a tie the earlier
#: one wins.
_WORDS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (label, re.compile(pattern, re.IGNORECASE)) for label, pattern in (
        ("Stadion", r"stadion"),
        ("Fliegerhorst", r"fliegerhorst"),
        ("Haushalt", r"\bhaushalt(?!sjahr)|nachtragshaushalt"),
        ("Schulen", r"(?<!hoch)(?<!fach)(?<!musik)schul(?!d)(?!ung)|gymnasium|\bigs\b"),
        ("Kitas", r"\bkitas?\b|kindertages|kindergart|krippe"),
        ("Parkgebühren", r"parkgebühr"),
        ("Grundsteuer", r"grundsteuer"),
        ("Klinikum", r"klinikum"),
        ("Schwimmbäder", r"bäderbetrieb|schwimmb|hallenbad|freibad|flötenteich|\bolantis\b"),
        ("Radwege", r"radweg|radverkehr|fahrradstraße|radschnell"),
        ("Innenstadt", r"innenstadt|fußgängerzone|schlossplatz"),
        ("Wohnungsbau", r"wohnungsbau|wohnraum|sozialwohnung"),
        ("Klimaschutz", r"klimaschutz|klimaneutral|klimaanpassung"),
        ("Bäume", r"\bbaum(?:schutz|fäll|pflanz)?|\bbäume"),
        ("Straßenreinigung", r"straßenreinigung"),
        ("Abfall", r"abfallentsorgung|abfallgebühr|müll"),
        ("Spielplätze", r"spielpl[aä]tz"),
        ("Feuerwehr", r"feuerwehr|feuerwache"),
        ("Theater", r"theater"),
        ("Busse", r"\bbuss?e?\b|busverkehr|\bvwg\b|nahverkehr"),
        ("Cäcilienbrücke", r"cäcilienbrücke"),
        ("Bahnübergänge", r"bahnübergang|bahnübergänge"),
        ("Weser-Ems-Hallen", r"weser-ems.?halle"),
    ))

#: On the council's own agenda a committee opens a section of its own
#: ("Ausschuss für Finanzen und Beteiligungen") — a heading, not a matter.
_SECTION = re.compile(r"^\s*(?:Betriebsausschuss|Ausschuss|\w+ausschuss)\b", re.IGNORECASE)

#: What an item without a rating counts. Not nothing: a word that is on ten
#: agendas matters more than one that is on none.
_UNRATED = 10

#: The picture for the sign an item carries on the session page
#: (``course.icon``) — for titles none of the city topics speaks of.
_PICTURE_BY_SIGN = {
    "money": "gremien/finance",
    "parking": "gremien/traffic", "sign": "gremien/traffic", "speed": "gremien/traffic",
    "closure": "gremien/traffic", "bus": "themen/transit", "ticket": "themen/transit",
    "bike": "themen/cycling", "route": "themen/roads",
    "airfield": "themen/airfield", "plan": "gremien/planning", "building": "gremien/buildings",
    "renovation": "gremien/buildings", "housing": "themen/housing",
    "daycare": "themen/childcare", "school": "themen/schools", "sport": "gremien/sport",
    "culture": "themen/culture", "social": "gremien/social", "waste": "themen/waste",
    "water": "themen/climate", "energy": "themen/heat", "greenery": "themen/green",
    "environment": "gremien/green",
}


def picture(title: str | None, sign: str | None) -> str:
    """The illustration for an item, as a path in the frontend's ``public/``."""
    topic = city_topics.match_question(title or "")
    if topic:
        return f"/themen/{topic.key}.webp"
    return f"/{_PICTURE_BY_SIGN.get(sign or '', 'gremien/council')}.webp"


def _meetings(store: Any, today: date) -> list[dict]:
    """The latest council meetings with an agenda, newest first. Today's counts
    once a result is there: until then it is a meeting ahead, not behind."""
    return [dict(r) for r in store._conn.execute(
        "SELECT s.ksinr, s.committee, s.session_date FROM council_sessions s "
        "WHERE s.committee = 'Rat' AND s.session_date <= ? "
        "  AND EXISTS (SELECT 1 FROM council_agenda_items a WHERE a.ksinr = s.ksinr) "
        "ORDER BY s.session_date DESC, s.ksinr DESC LIMIT ?", (today.isoformat(), MEETINGS))]


def _first_sentence(text: str | None) -> str | None:
    sentences = mail_bausteine.saetze(text or "")
    return mail_bausteine.euro_format(sentences[0]) if sentences else None


def _headline(store: Any, item: dict, plain: str | None, *, outcome: str | None,
              decision: dict | None, live: dict | None, label: str | None) -> str:
    """The title of an item: the plain headline where it still holds.

    It was written from the proposal, before the vote. What was turned down
    keeps its official title, and so does what was passed in another form:
    "Fünf beratende Mitglieder in sieben Fachausschüssen" stood beside a
    decision for four (Rat, 02.11.2026). ``label`` is from the evening report
    and knows how it went.
    """
    from .qa import amended_state  # noqa: PLC0415 — a heavy module for one question

    if live and label:
        return mail_bausteine.euro_format(label)
    changed = (decision and amended_state(store, decision)) or (live and "geändert" in (live.get("quote") or ""))
    if plain and not changed and outcome not in outcome_note.NOT_ADOPTED:
        return mail_bausteine.euro_format(plain)
    return str(item["short_title"])


def _report_label(report: dict | None, item_number: str) -> str | None:
    nr = videos.strip_prefix(item_number)
    return next((p.get("label") for p in (report or {}).get("items") or [] if p["item_number"] == nr), None)


def points(store: Any, *, today: date | None = None, limit: int = POINTS) -> list[dict[str, Any]]:
    """The items that mattered in the latest council meetings — the same ones
    the session page calls important (``session_course``).

    An item taken off the agenda is left out: nothing was talked about. The
    sentence below a title always knows the result (``council/AGENTS.md``):
    without a result it is the reason the session page gives, with one it comes
    from the minutes or the evening report, or there is none.
    """
    today = today or date.today()
    out: list[dict[str, Any]] = []
    for meeting in _meetings(store, today):
        ksinr = int(meeting["ksinr"])
        course = store.session_course(ksinr)
        if not course:
            continue
        minutes = store.has_protocol(ksinr)
        headlines = store.agenda_social_headlines(ksinr)
        report = store.get_session_report(ksinr) if features.an("sitzungsbericht") else None
        for nr, item in course["items"].items():
            if not item.get("important"):
                continue
            decision = store.decision_of_item(ksinr, nr, item["short_title"]) if minutes else None
            live = None if minutes else store.preliminary_result(ksinr, nr)
            outcome = (decision or live or {}).get("outcome")
            # "Result to follow" is only true while the minutes are out and the
            # meeting is over.
            open_end = minutes or meeting["session_date"] == today.isoformat()
            if outcome == "removed" or (outcome is None and open_end):
                continue
            title = _headline(store, item, headlines.get(nr), outcome=outcome, decision=decision,
                              live=live, label=_report_label(report, nr))
            if decision:
                plain = store.get_decision(decision["id"]) or {}
                sentence = _first_sentence(plain.get("simple_summary"))
            elif live:
                sentence = _first_sentence(session_report.item_text(report, nr))
            else:
                sentence = _first_sentence(item.get("important_reason"))
            out.append({
                "ksinr": ksinr, "item_number": nr, "own_page": bool(item.get("own_page")),
                "title": title, "sentence": sentence,
                "committee": meeting["committee"], "session_date": meeting["session_date"],
                "outcome": outcome, "preliminary": live is not None,
                "image": picture(item["short_title"], item.get("icon")),
            })
            if len(out) == limit:
                return out
    return out


def keywords(store: Any, *, today: date | None = None, limit: int = KEYWORDS) -> list[str]:
    """What the agendas of the last weeks were about, as words to search for.

    A word weighs as much as the three widest-reaching items it stands for —
    all of them would only count how often a word is used, and the budget
    would lead for ever. Only words that find a decision count.
    """
    today = today or date.today()
    found: list[str] = []
    for days in KEYWORD_DAYS:
        rows = store._conn.execute(
            "SELECT a.title, i.impact FROM council_agenda_items a "
            "JOIN council_sessions s ON s.ksinr = a.ksinr "
            "LEFT JOIN agenda_item_impact i ON i.ksinr = a.ksinr AND i.item_number = a.item_number "
            "WHERE a.is_public = 1 AND s.session_date BETWEEN ? AND ?",
            ((today - timedelta(days=days)).isoformat(), today.isoformat())).fetchall()
        # The same matter stands on several agendas on its way to the council.
        reach: dict[str, int] = {}
        for r in rows:
            title = " ".join((r["title"] or "").split())
            if title and not _SECTION.match(title):
                reach[title] = max(reach.get(title, 0), r["impact"] if r["impact"] is not None else _UNRATED)
        weight = {label: sum(sorted((v for t, v in reach.items() if rx.search(t)), reverse=True)[:3])
                  for label, rx in _WORDS}
        ranked = sorted((label for label, w in weight.items() if w), key=lambda label: -weight[label])
        found = []
        for label in ranked:
            if store.count_decisions(label, "", "", "", "", "", "", ""):
                found.append(label)
            if len(found) == limit:
                return found
    return found


#: Words of a name that no topic goes by: "Straße" is no question about the
#: Stadionneubau Maastrichter Straße. Together with another word they count.
_NAMES_NOTHING = frozenset({"strasse", "neubau"})


def topic_named(store: Any, searched: str) -> dict[str, Any] | None:
    """The topic page the words of a search name, or none.

    The list above the hits of ``/suche`` takes every topic with the letters in
    its name; one row on its own has to be right: "Bus" stood above
    Krusenbusch, "Rat" above Behindertenbeirat. So every word has to begin a
    word of the name. A curated page comes first, by its title or as the whole
    of an alias. Of the other topics the one called so, or the only one whose
    name begins or ends with the words ("Alter Stadthafen"): "Kita" is part of
    five names and means none of them.
    """
    from . import themenakten  # noqa: PLC0415 — a heavy module for one question

    words = content_words(searched)
    if not any(w not in _NAMES_NOTHING and not w.isdigit() for w in words):
        return None

    def carries(name: str) -> bool:
        parts = content_words(name)
        return all(begins_word(w, parts) for w in words)

    def called_so(name: str) -> bool:
        return content_words(name) == words

    if features.an("themenseiten"):
        for dossier in themenakten.THEMENAKTEN.values():
            if (carries(dossier.title) or any(map(called_so, dossier.aliases))) and store.has_curated_dossier(dossier.key):
                slug = themenakten.dossier_page_slug(dossier)
                return {"slug": slug, "name": dossier.title, "kind": "project",
                        "n": store.dossier_decision_stats(dossier.key)["n"]}
    named = [t for t in store.topics_by_name(searched, limit=100) if carries(t["name"])]
    for topic in named:
        if called_so(topic["name"]):
            return topic
    if len(named) == 1:
        parts = content_words(named[0]["name"])
        if begins_word(words[0], parts[:1]) or begins_word(words[-1], parts[-1:]):
            return named[0]
    return None


def landing(store: Any, *, today: date | None = None) -> dict[str, Any]:
    return {"points": points(store, today=today), "keywords": keywords(store, today=today)}
