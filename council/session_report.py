"""What a stored evening report shows — the same for the mail and for the page.

``council/session_highlight.py`` writes and checks the texts; this module
lays them out: the chosen entries, every other entry in agenda order, and what
only the code knows — items that were decided but have no entry (the fact
check struck it, or the draft left it out), and items the council took off the
agenda that evening. The mail (``session_highlight_mail.py``) and the card on
"Heute" (``/api/council/session-report``) both read :func:`layout`, so the two
cannot tell different stories about one evening.

Party names are found here as well (:func:`party_parts`): the mail and the
page both put the party's dot before the name, and a second pattern in
TypeScript would drift from this one.
"""
from __future__ import annotations

import re

from . import session_highlight, videos

#: The suffix the council information system puts on a title ("- Beschluss",
#: "- Berichtsantrag") and the origin in brackets ("(FDP-Fraktion vom
#: 12.11.2026)"). Neither helps in a list of what was not dealt with.
_TITLE_TAIL = re.compile(r"\s+-\s+[\wäöüÄÖÜß]+$")
_TITLE_ORIGIN = re.compile(r"\s*\([^()]*\bvom \d{2}\.\d{2}\.\d{4}\)")

#: Party → dot colour, in the spelling a text uses. The dots of the design
#: language (DESIGNSPRACHE.md, "Parteifarben") as in ``parteiDot``
#: (``components/qa-bausteine.tsx``); a group without a brand colour gets the
#: neutral dot. "Für Oldenburg" is left out on purpose: in a transcript text
#: it is as often the city as the group. Case matters — "die linke Spur" is
#: no party.
PARTIES: tuple[tuple[str, str], ...] = (
    (r"Bündnis 90/Die Grünen|Grünen?", "#3d8f29"),
    (r"(?:Die )?Linken?", "#e6007e"),
    (r"SPD", "#e3000f"),
    (r"CDU", "#1a1a1a"),
    (r"BSW", "#7d254f"),
    (r"AfD", "#009ee0"),
    (r"Volt", "#502379"),
    (r"FDP", "#ffe000"),
    (r"Zukunft Oldenburg", "#94a5b8"),
)
#: Not inside a word on the left, and no lower-case letter on the right
#: ("SPD-Fraktion" yes, "Voltmeter" no).
PARTY = re.compile(
    r"(?<![\wäöüÄÖÜß])(?:" + "|".join(f"(?P<p{i}>{pattern})" for i, (pattern, _) in enumerate(PARTIES))
    + r")(?![a-zäöüß])")


def party_colour(m: re.Match) -> str:
    """The dot colour of one match of :data:`PARTY`."""
    return next(c for i, (_, c) in enumerate(PARTIES) if m.group(f"p{i}"))


def party_parts(text: str) -> list[dict]:
    """A text cut at its party names: ``[{"text": "Die ", "party": False},
    {"text": "SPD", "party": True}, …]`` — joined, the parts are the text."""
    parts: list[dict] = []
    at = 0
    for m in PARTY.finditer(text):
        if m.start() > at:
            parts.append({"text": text[at:m.start()], "party": False})
        parts.append({"text": m.group(0), "party": True})
        at = m.end()
    if at < len(text):
        parts.append({"text": text[at:], "party": False})
    return parts


def item_text(report: dict | None, item_number: str) -> str | None:
    """What the report says about one item of the agenda ("Ö 12.1") — for its
    own page and for the questions asked there. The short version of an item is
    written from the template: On 21.12.2026 the council passed five cents of
    parking fees, and the page still said ten."""
    nr = videos.strip_prefix(item_number)
    return next((p["text"] for p in (report or {}).get("items") or [] if p["item_number"] == nr), None)


def short_title(title: str | None, limit: int = 90) -> str:
    """An agenda title without its tail, cut at a word."""
    t = _TITLE_ORIGIN.sub("", _TITLE_TAIL.sub("", " ".join((title or "").split())))
    if len(t) <= limit:
        return t
    return t[:limit].rsplit(" ", 1)[0].rstrip(" ,;:–-") + " …"


def layout(report: dict, agenda: list[dict], results: list[dict], changes: list[dict]) -> dict:
    """The report of one session, laid out.

    ``report`` is what ``session_highlight.build`` returns and the store keeps
    (``headline`` and ``items`` with their ``rank``); ``agenda``, ``results``
    and ``changes`` come from the store as they are (``agenda_items``,
    ``get_video_results``, ``live_agenda_changes``).

    Returns ``headline``, ``chosen`` (the short version, by rank), ``more``
    (every other entry in agenda order, plus the items that were decided but
    have no entry — their text is the result alone) and ``off`` (taken off the
    agenda that evening). An entry is ``item_number`` as on the agenda
    ("Ö 8.2"), ``label``, ``text`` and, where the stream gave one, ``result``
    (the row of ``council_video_results``). An ``off`` row is ``item_number``,
    ``title`` and ``change``, the stored change itself.
    """
    public = {videos.strip_prefix(a["item_number"]): a for a in agenda if a.get("is_public")}
    result = {r["item_number"]: r for r in results}

    def entry(nr: str, label: str, text: str) -> dict:
        e = {"item_number": public[nr]["item_number"], "label": label, "text": text}
        if nr in result:
            e["result"] = result[nr]
        return e

    def head(p: dict) -> str:
        return p.get("label") or short_title(public[p["item_number"]]["title"])

    items = [p for p in report["items"] if p["item_number"] in public]
    chosen = sorted((p for p in items if p.get("rank")), key=lambda p: p["rank"])
    rest = [p for p in items if not p.get("rank")]

    # Decided, but without an entry: say at least that, from the result alone.
    # Routine (quorum, minutes) has no sentence in the agenda either and stays out.
    written = {p["item_number"] for p in items}
    changed = {videos.strip_prefix(c["item_number"]) for c in changes}
    bare = [nr for nr in result if nr in public and nr not in written and nr not in changed
            and (public[nr].get("summary") or public[nr].get("social_text"))]
    more = sorted(
        [(p["item_number"], head(p), p["text"]) for p in rest]
        + [(nr, short_title(public[nr]["title"]), session_highlight.result_sentence(result[nr])) for nr in bare],
        key=lambda e: session_highlight._order(e[0]))

    off = sorted(
        (c for c in changes if videos.strip_prefix(c["item_number"]) in public
         and videos.strip_prefix(c["item_number"]) not in written),
        key=lambda c: session_highlight._order(videos.strip_prefix(c["item_number"])))

    return {
        "headline": report.get("headline") or " und ".join(p["label"] for p in chosen[:2] if p.get("label")),
        "chosen": [entry(p["item_number"], head(p), p["text"]) for p in chosen],
        "more": [entry(nr, label, text) for nr, label, text in more],
        "off": [{"item_number": public[videos.strip_prefix(c["item_number"])]["item_number"],
                 "title": short_title(public[videos.strip_prefix(c["item_number"])]["title"]),
                 "change": c} for c in off],
    }
