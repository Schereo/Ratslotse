"""The evening report of a council session as a notification: mail and push.

Nothing is written here, only set: the texts come checked from
``council/session_highlight.py``, and what stands where comes from
``session_report.layout`` — the card on "Heute" reads the same layout. The
mail carries both versions — the chosen entries on top ("Das Wichtigste"),
every other entry below in agenda order ("Weitere Punkte") — and what only the
code knows: items that were decided but have no entry, and items the council
took off the agenda that evening.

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

**The first report of an account introduces itself** (Tim, same day: "kurz
erklären, was die Mail ist und warum sie kommt"): a box marked "Neu" on top
says what this mail is, why it came and where it is switched off. Every later
report comes without it (``evening_notice_ever``).

The chosen entries are **not** repeated in the lower list: an entry is two
sentences, and four of them twice make the mail longer without saying more.
"""
from __future__ import annotations

from html import escape

from kern import digest_email, notify

from . import dissent, live_agenda, ris, session_highlight, session_report
from .ergebnisse import VOTE_WORT, datum_lang, sitzung_href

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
#: Yellow on white needs an edge (the inset ring of the design language; a
#: border, because mail clients drop ``box-shadow``).
_LIGHT = {"#ffe000"}


def _votes(r: dict) -> str:
    """"mehrheitlich · 5 dagegen · 9 Enthaltungen" — only what was heard."""
    parts = [VOTE_WORT[r["vote"]]] if r.get("vote") in VOTE_WORT else []
    if r.get("no_votes"):
        parts.append(dissent.counted(r))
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
    def dot(m) -> str:
        colour = session_report.party_colour(m)
        size, edge = ("6px", "border:1px solid rgba(0,0,0,.2);") if colour in _LIGHT else ("8px", "")
        return (f"<span style='display:inline-block;width:{size};height:{size};border-radius:9999px;"
                f"background:{colour};{edge}margin-right:4px;vertical-align:1px'></span>{m.group(0)}")
    return session_report.PARTY.sub(dot, escaped)


def _entry(ksinr: int, mark: str, head: str, text: str, result: dict | None, *, filled: bool) -> str:
    """One entry: what it is about in bold, the agenda item as a quiet link
    behind it, the result as a marker, the text below. The breaks are
    ``\n`` — the shell renders with ``white-space:pre-wrap``."""
    link = (f" <a href=\"{digest_email.absolut(sitzung_href(ksinr, [mark]))}\" "
            f"style='color:{_GREY};font-size:12px;text-decoration:none;white-space:nowrap'>"
            f"{escape(mark)}</a>")
    line = f"\n{marker(result['outcome'], _votes(result), filled=filled)}" if result else ""
    return (f"<div style='margin:0 0 14px'>"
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


#: Marks the box of the first report in the HTML (a ``class`` that does
#: nothing in a mail client).
INTRO_MARKE = "rl-bericht-neu"


def intro(committee: str) -> str:
    """The box on top of an account's first report: what the mail is, why it
    came, where it is switched off."""
    # A marker of its own (kern.store.MAIL_LINKS_EIGENS): going to the switch
    # is not a visit the report brought.
    path = f"/account?von={notify.N9_SITZUNGSBERICHT}_off&zeig={notify.N9_SITZUNGSBERICHT}"
    switch = (f"<a href=\"{escape(digest_email.absolut(path))}\" "
              f"style='color:#0764a6;text-decoration:underline'>"
              f"„{escape(notify.NOTIFY_LABELS[notify.N9_SITZUNGSBERICHT][0])}“</a>")
    return (
        f"<div class='{INTRO_MARKE}' style='margin:0 0 18px;padding:12px 14px;border:1px solid #d5e2ec;"
        "border-radius:10px;background:#eaf1f6'>"
        f"<div style='font-family:{_MONO};font-size:10px;letter-spacing:.11em;"
        "text-transform:uppercase;color:#0764a6'>Neu · Bericht nach der Ratssitzung</div>"
        "<div style='margin-top:4px;font-size:13.5px;line-height:1.55;color:#0f172a'>"
        "Nach jeder Ratssitzung bekommst du ab jetzt diese Mail: oben das Wichtigste, darunter "
        "ein kurzer Text zu jedem behandelten Tagesordnungspunkt. Sie kommt am Abend der Sitzung "
        f"oder am Morgen danach, weil du das Gremium „{escape(committee)}“ abonniert hast. "
        f"Abschalten kannst du sie unter {switch} in deinen Einstellungen.</div></div>")


def compose(session: dict, report: dict, agenda: list[dict], results: list[dict],
            changes: list[dict], *, subscribed: bool = False, first: bool = False) -> tuple[str, str, str, str]:
    """Title, HTML body, tap target and push text of the evening report.

    ``report`` is what ``session_highlight.build`` returns (``headline`` and
    ``items`` with their ``rank``); ``agenda``, ``results`` and ``changes``
    come from the store as they are (``agenda_items``, ``get_video_results``,
    ``live_agenda_changes``). ``subscribed`` adds the line that says why the
    mail came, ``first`` the box that introduces the report.
    """
    ksinr = int(session["ksinr"])
    view = session_report.layout(report, agenda, results, changes)

    def entries(rows: list[dict], *, filled: bool) -> str:
        return "".join(_entry(ksinr, e["item_number"], e["label"], e["text"], e.get("result"), filled=filled)
                       for e in rows)

    parts = [
        intro(str(session["committee"])) if first else "",
        f"<div style='font-size:19px;font-weight:700;line-height:1.3'>{escape(view['headline'])}</div>",
        digest_email.meta(f"{session['committee']} · {datum_lang(session['session_date'])}"),
        notice(),
        digest_email.abschnitt("Das Wichtigste"),
        entries(view["chosen"], filled=True),
    ]
    if view["more"]:
        parts.append(digest_email.abschnitt("Weitere Punkte", str(len(view["more"]))))
        parts.append(entries(view["more"], filled=False))
    if view["off"]:
        parts.append(digest_email.abschnitt("Nicht behandelt", str(len(view["off"]))))
        parts.append("".join(
            f"<div style='margin:0 0 10px'>"
            f"{marker(live_agenda.OUTCOME.get(str(o['change']['change']), 'removed'), filled=False)}\n"
            f"{escape(o['title'])}</div>" for o in view["off"]))

    parts.append(digest_email.knopf(sitzung_href(ksinr), "Zur Sitzung"))
    parts.append(digest_email.nebenlink(ris.session_url(ksinr), "Im Ratsinformationssystem öffnen"))
    if subscribed:
        parts.append(digest_email.gremium_abo_begruendung(str(session["committee"])))

    title = f"Aus dem {session['committee']}: {view['headline']}"
    push = " ".join(f"{e['label']}: {e['text']}" for e in view["chosen"])
    # No line breaks between the blocks: the shell renders with white-space:pre-wrap.
    return title, "".join(parts), sitzung_href(ksinr), push if len(push) <= 180 else push[:179].rstrip() + "…"


def notify_subscribers(council_store, ratslotse_store, ksinr: int) -> int:
    """Queue the stored report of one session for everybody who subscribed to
    its committee. Returns how many were queued.

    Once per account and session (``evening_notices_sent``): the recorder may
    be started twice, and the ops script may be run after it. The marker is
    only set when ``notify.einreihen`` returns an id — an account with the
    reason switched off leaves none and gets the report if it is run again
    after switching it on. The same marker says whether it is an
    account's first report: that one carries the box of :func:`intro`. A report with fewer than ``MIN_POINTS`` chosen
    entries is no report (``session_highlight.write``) and is not sent.
    """
    session = council_store.get_session(int(ksinr))
    report = council_store.get_session_report(int(ksinr))
    if not session or not report:
        return 0
    if sum(1 for p in report["items"] if p.get("rank")) < session_highlight.MIN_POINTS:
        return 0
    material = ({**session, "ksinr": int(ksinr)}, report, council_store.agenda_items(int(ksinr)),
                council_store.get_video_results(int(ksinr)), council_store.live_agenda_changes(int(ksinr)))
    composed: dict[bool, tuple[str, str, str, str]] = {}
    queued = 0
    for owner_id in ratslotse_store.owners_subscribed_to(session["committee"]):
        if ratslotse_store.evening_notice_sent(notify.N9_SITZUNGSBERICHT, str(ksinr), owner_id):
            continue
        # The first report an account gets introduces itself.
        first = not ratslotse_store.evening_notice_ever(notify.N9_SITZUNGSBERICHT, owner_id)
        if first not in composed:
            composed[first] = compose(*material, subscribed=True, first=first)
        title, html, url, push = composed[first]
        if notify.einreihen(ratslotse_store, owner_id, notify.N9_SITZUNGSBERICHT, title, html, url,
                            push_text=push):
            ratslotse_store.mark_evening_notice(notify.N9_SITZUNGSBERICHT, str(ksinr), owner_id)
            queued += 1
    return queued
