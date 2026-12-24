"""The agenda as a mail: new (N1), changed (N1 change), the evening before (N5).

One layout for all three, built from the blocks of the topic mail: the session
as a calendar tile, up to three weighty items in full, everything else once as
a short row under what happens to it — decided, recommended, moved, reported.
Until 12/2026 each item stood there twice, first under "Das Wichtigste" and
again under "Alle Punkte", with its official title; a council agenda came to
4,200 pixels on a phone.

Nothing is generated here: sentences, headlines and ratings come from the
database (``themen_mail.kontext_laden``). Whoever wants missing ones written
first (N1) does that before calling.
"""
from __future__ import annotations

import html
import logging
from typing import Any

from council import ris, themen_mail
from council.agenda_diff import diff_zeilen
from council.dringlichkeit import ist_dringlichkeitsantrag
from council.ergebnisse import sitzung_href
from council.mail_bausteine import euro_format, kachel, saetze, titel_kurz
from council.store_sitzungen import SitzungenMixin
from council.themen_mail import ItemContext
from kern import digest_email

logger = logging.getLogger("council.tagesordnung_mail")

#: At most this many items stand at the top — the number of the week card
#: (``store_sitzungen``): four are no selection any more.
HERVOR_MAX = 3

#: Below this many items every one is shown in full; there is nothing to sort.
HERVOR_AB = 5

#: The rows below, by what happens at the session: (badge colour, one, many).
#: ``{n}`` is the count.
_GRUPPEN: dict[str, tuple[str, str, str]] = {
    "entscheidung": ("voll", "Wird entschieden", "Wird entschieden"),
    "empfehlung": ("hell", "Ausschuss empfiehlt", "Ausschuss empfiehlt"),
    "vorberatung": ("hell", "Vorberatung", "Vorberatung"),
    "antrag": ("hell", "Antrag", "{n} Anträge"),
    "offen": ("grau", "Weiterer Punkt", "{n} weitere Punkte"),
    "kenntnis": ("grau", "Zur Kenntnis", "Zur Kenntnis"),
    "bericht": ("grau", "Bericht · keine Abstimmung", "{n} Berichte · keine Abstimmung"),
}

_NACH_ABEND = {
    themen_mail._ENTSCHEIDUNG: "entscheidung",
    "Ausschuss empfiehlt": "empfehlung",
    "Vorberatung": "vorberatung",
    themen_mail._KENNTNIS: "kenntnis",
    themen_mail._BERICHT: "bericht",
}

#: Badge per kind of change (``agenda_diff.diff_zeilen``): (one, many).
_AENDERUNGEN: dict[str, tuple[str, str]] = {
    "Neu": ("Neuer Punkt", "{n} neue Punkte"),
    "Geändert": ("Neuer Titel", "{n} neue Titel"),
    "Verschoben": ("Verschoben", "Verschoben"),
    "Vorlage nachgereicht": ("Vorlage nachgereicht", "{n} Vorlagen nachgereicht"),
    "Vorlage zurückgezogen": ("Vorlage zurückgezogen", "{n} Vorlagen zurückgezogen"),
    "Andere Vorlage": ("Andere Vorlage", "{n} andere Vorlagen"),
    "Entfernt": ("Von der Tagesordnung genommen", "{n} Punkte von der Tagesordnung genommen"),
}


def hervorgehoben(wichtig: dict[str, int], nummern: list[str]) -> set[str]:
    """The numbers that stand at the top: at most three, only above the threshold.

    The threshold is the one of the week card (``CouncilStore.WICHTIG_MINDEST``)
    — the same item must not be weighty in the mail and fail on the card. An
    agenda of dedications and reports gets no highlight at all instead of three
    crowned trifles. Unrated items do not count: no rating, no ranking.
    """
    if len(nummern) < HERVOR_AB:
        return set()
    kandidaten = [n for n in nummern
                  if wichtig.get(n, 0) >= SitzungenMixin.WICHTIG_MINDEST]
    kandidaten.sort(key=lambda n: -wichtig[n])
    return set(kandidaten[:HERVOR_MAX])


def _kontext(session: Any, punkte: list[dict], store: Any) -> list[ItemContext]:
    """The items with everything stored about them, trimmed for this mail."""
    nummern = [str(p["number"]) for p in punkte]
    try:
        items = themen_mail.kontext_laden(session, nummern, store).items
    except Exception:  # noqa: BLE001 — a mail without context beats no mail
        logger.exception("Kontext für Sitzung %s fehlgeschlagen", getattr(session, "ksinr", "?"))
        items = themen_mail.kontext_laden(session, nummern, None).items
    for it, p in zip(items, punkte):
        themen_mail.satz_nachtragen(it, p.get("text"))
        # An overview of a whole evening: what the council decided earlier and
        # who argued how stands on the item page.
        it.last_decision = None
        it.dispute = None
    return items


def _gruppe(it: ItemContext) -> str:
    if it.heute == themen_mail._ENTSCHEIDUNG:
        return "entscheidung"
    if ist_dringlichkeitsantrag(it.item_number) or "antrag" in (it.type_label or "").lower():
        return "antrag"
    return _NACH_ABEND.get(it.heute or "", "offen")


def _zeile(it: ItemContext, erst: bool) -> str:
    # The headline says what it is about. Without one the row still has the
    # official title — then one sentence helps.
    unter = "" if it.headline else (saetze(it.summary or "") or [""])[0]
    nr = "" if ist_dringlichkeitsantrag(it.item_number) else it.item_number
    return digest_email.zeile(themen_mail._titel(it), href=it.href, rechts=nr,
                              unter=it.klartext or unter, erst=erst)


def _punkte_html(items: list[ItemContext], wichtig: dict[str, int]) -> str:
    """Each item exactly once: the weighty ones in full, the rest as rows."""
    if len(items) < HERVOR_AB:
        return "".join(
            themen_mail._punkt_html(it, oben=22 if i == 0 else None, auch=[], glossar_eintrag=None)
            for i, it in enumerate(items))
    oben = hervorgehoben(wichtig, [it.item_number for it in items])
    # In agenda order, not by score: a rank would claim a distance between two
    # items that the rating does not measure.
    voll = [it for it in items if it.item_number in oben]
    rest = [it for it in items if it.item_number not in oben]
    teile: list[str] = []
    if voll:
        teile.append(digest_email.gruppenkopf("Das Wichtigste"))
        teile += [themen_mail._punkt_html(it, oben=14 if i == 0 else None, auch=[], glossar_eintrag=None)
                  for i, it in enumerate(voll)]
        teile.append(digest_email.gruppenkopf(
            "Außerdem", "1 Punkt" if len(rest) == 1 else f"{len(rest)} Punkte"))
    nach: dict[str, list[ItemContext]] = {}
    for it in rest:
        nach.setdefault(_gruppe(it), []).append(it)
    for key, (farbe, einer, viele) in _GRUPPEN.items():
        if gruppe := nach.get(key):
            name = einer if len(gruppe) == 1 else viele.format(n=len(gruppe))
            teile.append(digest_email.block(
                digest_email.pille(name, farbe), [_zeile(it, i == 0) for i, it in enumerate(gruppe)]))
    return "".join(teile)


def _anzahl(items: list[ItemContext]) -> str:
    """"14 inhaltliche Punkte, 3 davon werden entschieden" — formalities are not
    listed, so the number must not pass for the length of the agenda."""
    n = len(items)
    entschieden = sum(1 for it in items if it.heute == themen_mail._ENTSCHEIDUNG)
    text = "<b>ein inhaltlicher Punkt</b>" if n == 1 else f"<b>{n} inhaltliche Punkte</b>"
    if n > 1 and entschieden == n:
        return f"{text}, alle werden entschieden"
    if n > 1 and entschieden:
        return f"{text}, {'einer' if entschieden == 1 else entschieden} davon " \
               f"{'wird' if entschieden == 1 else 'werden'} entschieden"
    return text


def wege(ksinr: int, tops: list[str] | None = None) -> str:
    """The way to the whole agenda: button into the app, council info as a quiet link."""
    return (digest_email.knopf(sitzung_href(ksinr, tops), "Ganze Tagesordnung ansehen")
            + digest_email.nebenlink(html.escape(ris.session_url(int(ksinr))),
                                     "Im Ratsinformationssystem öffnen"))


def _push(items: list[ItemContext], wichtig: dict[str, int], limit: int = 180) -> str | None:
    """The headlines, the weighty ones first — date and place are in the title."""
    oben = hervorgehoben(wichtig, [it.item_number for it in items])
    folge = sorted(items, key=lambda it: (it.item_number not in oben, _gruppe(it) == "bericht"))
    text = " ".join(euro_format(" · ".join(themen_mail._titel(it) for it in folge)).split())
    return ((text[: limit - 1].rstrip() + "…") if len(text) > limit else text) or None


def tagesordnung(session: Any, punkte: list[dict] | None, store: Any, *, intro: str,
                 im_buendel: str) -> tuple[str, str | None]:
    """Body and push text of a mail that shows an agenda.

    ``punkte``: ``[{"number", "text"}]`` in agenda order, ``text`` being the
    fallback where no card text is stored. ``[]`` = formalities only, ``None``
    = the sentences could not be written; then nothing is claimed, only linked.
    ``intro`` may hold ``{anzahl}``.
    """
    items = _kontext(session, punkte or [], store) if punkte else []
    try:
        wichtig = store.agenda_wichtigkeit(int(session.ksinr)) if items else {}
    except Exception:  # noqa: BLE001 — without ratings there is simply no highlight
        wichtig = {}
    if items:
        inhalt, push = _punkte_html(items, wichtig), _push(items, wichtig)
    elif punkte is None:
        inhalt, push = "", None
    else:
        push = "Die Tagesordnung enthält nur Formalien."
        inhalt = f"<p style='margin:16px 0 0'>{push}</p>"
    satz = intro.replace("{anzahl}", f": {_anzahl(items)}" if items else "")
    return (digest_email.einzel_absatz(satz + ".", im_buendel) + kachel(session) + inhalt
            + wege(int(session.ksinr))), push


def neu(session: Any, punkte: list[dict] | None, store: Any) -> tuple[str, str | None]:
    """N1: the agenda has been published."""
    return tagesordnung(session, punkte, store, intro="Die Tagesordnung ist da{anzahl}",
                        im_buendel="Neue Tagesordnung")


def geaendert_ohne_basis(session: Any, punkte: list[dict] | None, store: Any) -> tuple[str, str | None]:
    """N1 change where the state before is not stored: the mail says that it
    shows everything instead of passing all of it off as new."""
    return tagesordnung(
        session, punkte, store, im_buendel="Tagesordnung geändert",
        intro="Die Tagesordnung hat sich geändert. Was genau, lässt sich für diese Sitzung "
              "nicht mehr nachvollziehen; hier ist der aktuelle Stand{anzahl}")


def geaendert(session: Any, diff: dict, store: Any) -> str:
    """N1 change: what is different, grouped by the kind of change."""
    ksinr = int(session.ksinr)
    aktuell = [{"item_number": i.item_number, "title": i.title, "anlagen": i.anlagen or []}
               for i in session.agenda_items]
    try:
        kurz = store.agenda_social_headlines(ksinr)
    except Exception:  # noqa: BLE001 — official titles do as well
        kurz = {}
    gruppen: dict[str, list[dict]] = {}
    for z in diff_zeilen(diff, aktuell):
        art, _, nr = z["label"].partition(" · ")
        # "Neue Anlage" and "Neue Anlagen" differ only in how many files one
        # item got; the group counts items.
        art = art.replace("Anlage entfernt", "Anlagen entfernt").replace("Neue Anlagen", "Neue Anlage")
        gruppen.setdefault(art, []).append({**z, "nr": nr.removeprefix("TOP ")})

    teile: list[str] = []
    for art, zeilen in gruppen.items():
        n = len(zeilen)
        if art == "Neue Anlage":
            namen = ("Neue Anlage" if len(zeilen[0]["anlagen"]) == 1 else "Neue Anlagen",
                     "Neue Anlagen bei {n} Punkten")
        else:
            namen = _AENDERUNGEN.get(art, (art, art + " bei {n} Punkten"))
        farbe = {"new": "gruen", "removed": "rot"}.get(zeilen[0]["art"], "gelb")
        reihen = []
        for i, z in enumerate(zeilen):
            # A reworded title is the news itself; the headline would hide it.
            titel = (kurz.get(z["top"]) if z["top"] and art != "Geändert" else None) or titel_kurz(z["title"])
            unter = [z["detail"] or ", ".join(a["label"] for a in z["anlagen"][:3])
                     + (f" und {len(z['anlagen']) - 3} weitere" if len(z["anlagen"]) > 3 else "")]
            if z["nichtoeffentlich"]:
                unter.append("nichtöffentlich")
            reihen.append(digest_email.zeile(
                titel, href=sitzung_href(ksinr, [z["top"]]) if z["top"] else "",
                rechts=z["nr"], unter=" · ".join(u for u in unter if u), erst=i == 0))
        teile.append(digest_email.block(
            digest_email.pille(namen[0] if n == 1 else namen[1].format(n=n), farbe), reihen))
    stellen = sum(len(z) for z in gruppen.values())
    satz = ("Die Tagesordnung hat sich an <b>einer Stelle</b> geändert." if stellen == 1
            else f"Die Tagesordnung hat sich an <b>{stellen} Stellen</b> geändert.")
    return (digest_email.einzel_absatz(satz, "Tagesordnung geändert") + kachel(session)
            + "".join(teile) + wege(ksinr))
