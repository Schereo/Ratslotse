"""The evening report of a council session as a notification: mail and push.

Nothing is written here, only set: the texts come checked from
``council/session_highlight.py``. The mail carries both versions — the chosen
entries on top ("Das Wichtigste"), every other entry below in agenda order
("Weitere Punkte") — and what only the code knows: items that were decided
but have no entry (the fact check struck it, or the draft left it out), and
items the council took off the agenda that evening.

**What was decided is marked, not only told** (Tim, 21.12.2026: "besser
markieren, was angenommen wurde und was nicht"). Every entry whose item has a
preliminary result carries it as a marker under its heading, in the colours of
the design language: a filled badge in the short list on top, dot and word in
the long one below ("badge or dot depends on the length of the list"). An
entry without a recorded result carries none — a report, a question time, or
a vote the reading of the stream did not catch. And because all of it is
preliminary, the mail says so before the first entry, in the words of the
notice on the session page (``components/video-result.tsx``).

**Parties carry their colour** (Tim, same day): a dot before the name, as
everywhere in the app — the design language allows party colours as dots and
small tags only, never as areas, so the name itself stays text.

The chosen entries are **not** repeated in the lower list. The agenda mail
does repeat its highlighted items (``tagesordnung_mail.aufzaehlung``), but
there an item is one line; here it is two sentences, and four of them twice
make the mail longer without saying more.
"""
from __future__ import annotations

import re
from html import escape

from kern import digest_email, notify

from . import ris, session_highlight, tagesordnung_mail, videos
from .ergebnisse import VOTE_WORT, datum_lang, sitzung_href

#: The suffix the council information system puts on a title ("- Beschluss",
#: "- Berichtsantrag") and the origin in brackets ("(FDP-Fraktion vom
#: 12.11.2026)"). Neither helps in a list of what was not dealt with.
_TITLE_TAIL = re.compile(r"\s+-\s+[\wäöüÄÖÜß]+$")
_TITLE_ORIGIN = re.compile(r"\s*\([^()]*\bvom \d{2}\.\d{2}\.\d{4}\)")

#: The grey of the quiet lines, as in ``kern.digest_email``.
_GREY = "#64748b"
_MONO = '"SF Mono",SFMono-Regular,Consolas,"Liberation Mono",Menlo,monospace'

#: Outcome → word, badge background, badge border, text, dot. The semantic
#: tints of the design language (DESIGNSPRACHE.md, "Semantik") and the dots of
#: ``components/video-result.tsx`` — the mail and the session page must not
#: drift apart.
_RESULT: dict[str, tuple[str, str, str, str, str]] = {
    "accepted": ("Angenommen", "#dcfce7", "#bbf7d0", "#15803d", "#22c55e"),
    "rejected": ("Abgelehnt", "#fef2f2", "#fecaca", "#b91c1c", "#ef4444"),
    "postponed": ("Vertagt", "#fffbeb", "#fde68a", "#92400e", "#f59e0b"),
    "noted": ("Zur Kenntnis", "#eaf1f6", "#d5e2ec", "#586a7e", "#3b82f6"),
    "removed": ("Abgesetzt", "#f1f5f9", "#e2e8f0", "#64748b", "#94a3b8"),
    "withdrawn": ("Zurückgezogen", "#f1f5f9", "#e2e8f0", "#64748b", "#94a3b8"),
}
#: Party → dot colour, in the spelling a text uses. The dots of the design
#: language (DESIGNSPRACHE.md, "Parteifarben") as in ``parteiDot``
#: (``components/qa-bausteine.tsx``); a group without a brand colour gets the
#: neutral dot. "Für Oldenburg" is left out on purpose: in a transcript text
#: it is as often the city as the group. Case matters — "die linke Spur" is
#: no party.
_PARTIES: tuple[tuple[str, str], ...] = (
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
_PARTY = re.compile(
    r"(?<![\wäöüÄÖÜß])(?:" + "|".join(f"(?P<p{i}>{pattern})" for i, (pattern, _) in enumerate(_PARTIES))
    + r")(?![a-zäöüß])")
#: Yellow on white needs an edge (the inset ring of the design language; a
#: border, because mail clients drop ``box-shadow``).
_LIGHT = {"#ffe000"}

#: What the live reading of the agenda calls a change → the outcome above.
_CHANGE = {"abgesetzt": "removed", "vertagt": "postponed", "zurückgezogen": "withdrawn"}


def short_title(title: str | None, limit: int = 90) -> str:
    """An agenda title without its tail, cut at a word."""
    t = _TITLE_ORIGIN.sub("", _TITLE_TAIL.sub("", " ".join((title or "").split())))
    if len(t) <= limit:
        return t
    return t[:limit].rsplit(" ", 1)[0].rstrip(" ,;:–-") + " …"


def _votes(r: dict) -> str:
    """"mehrheitlich · 5 dagegen · 9 Enthaltungen" — only what was heard."""
    parts = [VOTE_WORT[r["vote"]]] if r.get("vote") in VOTE_WORT else []
    if r.get("no_votes"):
        parts.append(f"{r['no_votes']} dagegen")
    if r.get("abstentions"):
        parts.append(f"{r['abstentions']} Enthaltung{'en' if r['abstentions'] != 1 else ''}")
    return " · ".join(parts)


def marker(outcome: str, detail: str = "", *, filled: bool) -> str:
    """The result of an item as a badge (``filled``) or as dot and word."""
    word, back, border, colour, dot = _RESULT.get(outcome, _RESULT["noted"])
    quiet = f" <span style='color:{_GREY};font-size:12px'>{escape(detail)}</span>" if detail else ""
    if filled:
        return (f"<span style='display:inline-block;background:{back};border:1px solid {border};"
                f"color:{colour};border-radius:9999px;padding:0 9px;font-size:11px;font-weight:600;"
                f"line-height:1.7'>{word}</span>{quiet}")
    return (f"<span style='display:inline-block;width:7px;height:7px;border-radius:9999px;"
            f"background:{dot};margin-right:6px;vertical-align:1px'></span>"
            f"<span style='color:{colour};font-size:12px;font-weight:600'>{word}</span>{quiet}")


def parties_marked(escaped: str) -> str:
    """Put the party's dot before every party name in an already escaped
    text."""
    def dot(m: re.Match) -> str:
        colour = next(c for i, (_, c) in enumerate(_PARTIES) if m.group(f"p{i}"))
        size, edge = ("6px", "border:1px solid rgba(0,0,0,.2);") if colour in _LIGHT else ("8px", "")
        return (f"<span style='display:inline-block;width:{size};height:{size};border-radius:9999px;"
                f"background:{colour};{edge}margin-right:4px;vertical-align:1px'></span>{m.group(0)}")
    return _PARTY.sub(dot, escaped)


def _entry(ksinr: int, mark: str, head: str, text: str, result: dict | None, *, filled: bool) -> str:
    """One entry: what it is about in bold, the agenda item as a quiet link
    behind it, the result as a marker, the text below. The breaks are
    ``\n`` — the shell renders with ``white-space:pre-wrap``."""
    link = (f" <a href=\"{digest_email.absolut(sitzung_href(ksinr, [mark]))}\" "
            f"style='color:{_GREY};font-size:12px;text-decoration:none;white-space:nowrap'>"
            f"{escape(mark)}</a>")
    line = f"\n{marker(result['outcome'], _votes(result), filled=filled)}" if result else ""
    return (f"<div class='{tagesordnung_mail.TOP_MARKE}' style='margin:0 0 14px'>"
            f"<b>{escape(head)}</b>{link}{line}\n{parties_marked(escape(text, quote=False))}</div>")


def notice() -> str:
    """The reservation, once and before the first entry — as on the session
    page, where it stands above the agenda and not at every chip."""
    return (
        "<div style='margin-top:14px;padding:10px 12px;border:1px dashed #cbd5e1;"
        "border-radius:10px;background:#f8fafc'>"
        f"<div style='font-family:{_MONO};font-size:10px;letter-spacing:.11em;"
        f"text-transform:uppercase;color:{_GREY}'>Vorläufig · aus der Live-Übertragung</div>"
        f"<div style='margin-top:4px;font-size:12.5px;line-height:1.55;color:{_GREY}'>"
        "Texte und Ergebnisse hat eine KI aus der O1-Übertragung der Sitzung geschrieben — "
        "ohne Gewähr, das amtliche Protokoll folgt.</div></div>")


def compose(session: dict, report: dict, agenda: list[dict], results: list[dict],
            changes: list[dict], *, subscribed: bool = False) -> tuple[str, str, str, str]:
    """Title, HTML body, tap target and push text of the evening report.

    ``report`` is what ``session_highlight.build`` returns (``headline`` and
    ``items`` with their ``rank``); ``agenda``, ``results`` and ``changes``
    come from the store as they are (``agenda_items``, ``get_video_results``,
    ``live_agenda_changes``). ``subscribed`` adds the line that says why the
    mail came.
    """
    ksinr = int(session["ksinr"])
    public = {videos.strip_prefix(a["item_number"]): a for a in agenda if a.get("is_public")}

    def mark(nr: str) -> str:
        return public[nr]["item_number"] if nr in public else nr

    result = {r["item_number"]: r for r in results}
    items = [p for p in report["items"] if p["item_number"] in public]
    chosen = sorted((p for p in items if p.get("rank")), key=lambda p: p["rank"])
    rest = [p for p in items if not p.get("rank")]
    headline = report.get("headline") or " und ".join(p["label"] for p in chosen[:2] if p.get("label"))

    def head(p: dict) -> str:
        return p.get("label") or short_title(public[p["item_number"]]["title"])

    parts = [
        f"<div style='font-size:19px;font-weight:700;line-height:1.3'>{escape(headline)}</div>",
        digest_email.meta(f"{session['committee']} · {datum_lang(session['session_date'])}"),
        notice(),
        digest_email.abschnitt("Das Wichtigste"),
        "".join(_entry(ksinr, mark(p["item_number"]), head(p), p["text"], result.get(p["item_number"]),
                       filled=True) for p in chosen),
    ]

    # Decided, but without an entry: say at least that, from the result alone.
    # Routine (quorum, minutes) has no sentence in the agenda either and stays out.
    written = {p["item_number"] for p in items}
    changed = {videos.strip_prefix(c["item_number"]) for c in changes}
    bare = [nr for nr in result if nr in public and nr not in written and nr not in changed
            and (public[nr].get("summary") or public[nr].get("social_text"))]
    lower = sorted(
        [(p["item_number"], head(p), p["text"]) for p in rest]
        + [(nr, short_title(public[nr]["title"]), session_highlight.result_sentence(result[nr])) for nr in bare],
        key=lambda e: session_highlight._order(e[0]))
    if lower:
        parts.append(digest_email.abschnitt("Weitere Punkte", str(len(lower))))
        parts.append("".join(_entry(ksinr, mark(nr), title, text, result.get(nr), filled=False)
                             for nr, title, text in lower))

    off = [c for c in changes if videos.strip_prefix(c["item_number"]) in public
           and videos.strip_prefix(c["item_number"]) not in written]
    if off:
        off.sort(key=lambda c: session_highlight._order(videos.strip_prefix(c["item_number"])))
        parts.append(digest_email.abschnitt("Nicht behandelt", str(len(off))))
        parts.append("".join(
            f"<div style='margin:0 0 10px'>{marker(_CHANGE.get(str(c['change']), 'removed'), filled=False)}\n"
            f"{escape(short_title(public[videos.strip_prefix(c['item_number'])]['title']))}</div>"
            for c in off))

    parts.append(digest_email.knopf(sitzung_href(ksinr), "Zur Sitzung"))
    parts.append(digest_email.nebenlink(ris.session_url(ksinr), "Im Ratsinformationssystem öffnen"))
    if subscribed:
        parts.append(digest_email.gremium_abo_begruendung(str(session["committee"])))

    title = f"Aus dem {session['committee']}: {headline}"
    push = " ".join(f"{head(p)}: {p['text']}" for p in chosen)
    # No line breaks between the blocks: the shell renders with white-space:pre-wrap.
    return title, "".join(parts), sitzung_href(ksinr), push if len(push) <= 180 else push[:179].rstrip() + "…"


def notify_subscribers(council_store, ratslotse_store, ksinr: int) -> int:
    """Queue the stored report of one session for everybody who subscribed to
    its committee. Returns how many were queued.

    Once per account and session (``evening_notices_sent``): the recorder may
    be started twice, and the ops script may be run after it. The marker is
    only set when ``notify.einreihen`` returns an id — an account with the
    reason switched off leaves none and gets the report if it is run again
    after switching it on. A report with fewer than ``MIN_POINTS`` chosen
    entries is no report (``session_highlight.write``) and is not sent.
    """
    session = council_store.get_session(int(ksinr))
    report = council_store.get_session_report(int(ksinr))
    if not session or not report:
        return 0
    if sum(1 for p in report["items"] if p.get("rank")) < session_highlight.MIN_POINTS:
        return 0
    title, html, url, push = compose(
        {**session, "ksinr": int(ksinr)}, report, council_store.agenda_items(int(ksinr)),
        council_store.get_video_results(int(ksinr)), council_store.live_agenda_changes(int(ksinr)),
        subscribed=True)
    queued = 0
    for owner_id in ratslotse_store.owners_subscribed_to(session["committee"]):
        if ratslotse_store.evening_notice_sent(notify.N9_SITZUNGSBERICHT, str(ksinr), owner_id):
            continue
        if notify.einreihen(ratslotse_store, owner_id, notify.N9_SITZUNGSBERICHT, title, html, url,
                            push_text=push):
            ratslotse_store.mark_evening_notice(notify.N9_SITZUNGSBERICHT, str(ksinr), owner_id)
            queued += 1
    return queued
