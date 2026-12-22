"""Which block stays open under an answer of "Frag den Rat".

Under an answer hung everything the data had: key facts, party positions,
history, chart, amounts, outlook, map — up to seven blocks, about 5,000 px on
a phone (measured 22.12.2026 for "Wie ist der Stand beim Stadionneubau?").
Now the key facts and ONE block stay open, the one that fits the question; the
clients fold the rest into a list ("Mehr dazu").

The choice is made here, not in the clients: it depends on the wording of the
question, and web and app would drift. It is computed when an answer is
delivered AND when a stored or shared one is read, so older conversations get
it as well. A client without the field falls back to its own fixed order.
"""
from __future__ import annotations

import re

from council import qa

#: Asks who thinks what. The explicit debate words of the search
#: (``qa._EXPLICIT_DEBATE_RE``) decide which sources are read; here "Wer war
#: gegen den Stadionneubau?" counts too, which names no debate at all.
_POSITION_RE = re.compile(
    r"\b(?:fraktion(?:en)?|partei(?:en)?|meinung(?:en)?|umstritten|streit(?:et|en|punkte?)?|"
    r"kriti\w+|einw(?:ä|ae)nde|bedenken|gegenstimmen|bef(?:ü|ue)rwort\w+|argumente|positionen|"
    r"diskutier\w+|diskussion(?:en)?|debatt\w+)\b"
    # "Wer war gegen …" and "Wer stimmte dafür?" — but not "Wer ist für die
    # Finanzen zuständig?" and not "Was tut die Stadt dagegen, dass …".
    r"|\bwer\b[^.?!]{0,60}\b(?:gegen|dagegen|daf(?:ü|ue)r)\b"
    r"|\b(?:ge)?stimm(?:t|te|ten|en)\b[^.?!]{0,60}\b(?:gegen|f(?:ü|ue)r|dagegen|daf(?:ü|ue)r)\b"
    r"|\b(?:gegen|f(?:ü|ue)r|dagegen|daf(?:ü|ue)r)\b[^.?!]{0,60}\bgestimmt\b"
    r"|\b(?:steh(?:t|en)|sag(?:t|en)|denk(?:t|en)|h(?:ä|a)lt|halten)\b[^.?!]{0,40}"
    r"\b(?:spd|cdu|gr(?:ü|ue)nen?|linken?|fdp|afd|volt|bsw)\b",
    re.IGNORECASE)

#: "Welche Parteien sitzen im neuen Rat?" asks for seats, not for opinions.
_SEATS_RE = re.compile(r"\bsitz(?:t|en|e)\b", re.IGNORECASE)

#: "Zukunft Oldenburg" is a group in the council, not a question about the future.
_GROUP_NAME_RE = re.compile(r"\bzukunft\s+oldenburg\b", re.IGNORECASE)

#: Asks for a decision or its state. Then the history answers it, even if the
#: subject (Grundsteuer) also has a chart.
_DECISION_RE = re.compile(
    r"\b(?:beschl(?:oss|uss|ü|ue)\w*|entschied\w*|entscheidung\w*|abgestimmt|abstimmung\w*|"
    r"antr(?:ag|äge|aege)\w*|(?:sach)?stand|zuletzt)\b", re.IGNORECASE)

#: Asks what comes next, beyond ``qa.zukunftsfrage``.
_NEXT_RE = re.compile(
    r"\bgeht\b[^.?!]{0,60}\bweiter\b|\bsteht\b[^.?!]{0,60}\ban\b|\bn(?:ä|ae)chste[nrsm]?\b"
    r"|\bwann\s+(?:wird|werden|kommt|kommen|soll|sollen|tagt|ist|geht|beginnt|startet|steht|f(?:ä|ae)llt)\b",
    re.IGNORECASE)

#: Asks for a place. "Wo" opens the sentence: "…, wo früher das Finanzamt war"
#: names a place, and "Wo steht das Projekt?" asks how far it has come.
_WHERE_RE = re.compile(
    r"(?:^|[.?!])\W*(?:(?:und|aber)\s+)?wo\b(?!\s+steh)|\bwelche[nrms]?\s+(?:orte?n?|stra(?:ß|ss)en?|stadtteile?n?|standorte?n?)\b", re.IGNORECASE)

#: Words of an account's chart title that say nothing about its subject.
_CHART_FILLER = {"ausgaben", "einnahmen", "sonstige", "sonstiger", "stadt"}

#: From this many stations a history tells something the key facts do not.
_HISTORY_MIN = 3


def _asks_position(question: str, qtype: str | None) -> bool:
    if qtype == "party":
        return True
    return not _SEATS_RE.search(question) and bool(
        _POSITION_RE.search(question) or qa._EXPLICIT_DEBATE_RE.search(question))


def _asks_next(question: str) -> bool:
    question = _GROUP_NAME_RE.sub("", question)
    return qa.zukunftsfrage(question) or bool(_NEXT_RE.search(question))


def _chart_fits(question: str, chart: dict | None) -> bool:
    """Whether the chart is about what the question asks.

    Debt and taxes are recognised by their own words (``qa.geld_grafik``). A
    budget account was until 22.12.2026 found by any word the search had added:
    "Was kostet das neue Stadion?" came with "Straßenunterhaltung", because the
    stadium lies in the Maastrichter Straße. Stored answers still carry such
    charts.
    """
    if not chart or len(chart.get("series") or []) < 2:
        return False
    if chart.get("kind") != "budget_account":
        return True
    question = question.lower()
    words = re.findall(r"\w{5,}", (chart.get("title") or "").lower())
    # Eight letters tell "Straßenunterhaltung" from "Straße" and still find
    # "Personalkosten" for "Personalaufwendungen".
    return any(w[:8] in question for w in words if w not in _CHART_FILLER)


def _stations(extras: dict, sources: list[dict]) -> int:
    """How many stations the history has — from the file of the procedure, or
    for a history question from the cited decisions (the older time line)."""
    timeline = extras.get("timeline")
    if timeline:
        return len(timeline.get("stations") or [])
    if extras.get("qtype") == "history":
        return len({s["session_date"] for s in sources if s.get("session_date")})
    return 0


def lead_block(question: str, extras: dict, sources: list[dict]) -> str | None:
    """``"timeline"``, ``"parties"``, … — or ``None`` if none fits; then the
    list holds them all.

    ``extras`` carries what hangs under the answer (``qtype``, ``timeline``,
    ``chart``, ``debates``, ``sessions``, ``planning_procedures``), ``sources``
    the CITED decisions.
    """
    question = question or ""
    qtype = extras.get("qtype")
    stations = _stations(extras, sources)
    where = bool(_WHERE_RE.search(question))
    places = {(round(s["lat"], 4), round(s["lon"], 4)) for s in sources
              if s.get("lat") is not None and s.get("lon") is not None}
    has = {
        "agenda": any((s.get("n_agenda") or 0) > 0 for s in extras.get("sessions") or []),
        "timeline": stations >= _HISTORY_MIN,
        "chart": _chart_fits(question, extras.get("chart")),
        "money": qtype == "money" and any((s.get("amount_eur") or 0) > 0 for s in sources),
        # A question about one person: the opinions of all parties are noise.
        "parties": qtype != "person" and bool(extras.get("debates")),
        "outlook": bool(extras.get("planning_procedures")),
        "map": bool(places),
    }
    wanted = (
        ("agenda", True),
        ("parties", _asks_position(question, qtype)),
        ("chart", not _DECISION_RE.search(question)),
        ("money", True),
        ("outlook", _asks_next(question)),
        ("map", where or (qtype == "place" and len(places) >= 2)),
        # "Wo ist das Bürgerbüro?" opened with what the council once decided
        # about it.
        ("timeline", not where),
        ("outlook", True),
        # Parties, map and a short history are NO fallback: nearly every
        # subject was debated once and lies somewhere. On dev "Wie viele
        # Mitglieder hat der Rat?" opened with the opinions of the parties
        # (22.12.2026).
        ("chart", True),
        ("map", qtype == "place"),
    )
    return next((block for block, fits in wanted if fits and has[block]), None)
