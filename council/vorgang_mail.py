"""N4: a new station in a matter someone follows.

The mail shows where the matter stands — the stations so far, the new one
marked, what is still to come — instead of one bare line with a date.
"""
from __future__ import annotations

import html
from datetime import date
from typing import Any

from council.mail_bausteine import datum, euro_format, gremium_kurz, titel_kurz
from council.themen_mail import item_href
from kern import digest_email
from kern.notify import ALLE_VORGAENGE

#: Stations before the first new one; older ones are only counted.
_MAX_FRUEHER = 4


def kennung(row: dict) -> str:
    """One station as it is stored with the follow — must match the backend
    (``routers/council.py``, ``_stations_signature``). A station counts as new
    again once its result is filled in: that is what people wait for."""
    return f"{row.get('date') or ''}|{row.get('committee') or ''}|{row.get('result') or ''}"


def _zeile(row: dict, neu: bool, heute: str) -> tuple[str, str, str]:
    tag = str(row.get("date") or "")[:10]
    name = gremium_kurz(row.get("committee")) or "Neue Station"
    # The council info system fills in how a body deals with it, not how it
    # voted; "Entscheidung" of the past is therefore not an outcome.
    art = str(row.get("result") or "").strip()
    kommt = tag >= heute
    if "entscheid" in art.lower():
        name += " entscheidet" if kommt else " · Entscheidung"
    elif art and "vorberat" not in art.lower():
        name += f" · {art}"
    return (name + (" · neu" if neu else ""), digest_email.datum_kurz(tag, heute) if tag else "",
            "jetzt" if neu else "kommt" if kommt else "war")


def _punkt(store: Any, kvonr: int, rows: list[dict]) -> tuple[str | None, str | None]:
    """``(plain-language headline, link)`` of the matter at its latest session."""
    for row in sorted((r for r in rows if r.get("ksinr")), key=lambda r: str(r.get("date")), reverse=True):
        try:
            ksinr = int(row["ksinr"])
            nr = next((a["item_number"] for a in store.agenda_items(ksinr) if a.get("kvonr") == kvonr), None)
            if nr:
                kopf = store.agenda_social_headlines(ksinr).get(nr)
                return (euro_format(kopf) if kopf else None), item_href(ksinr, nr)
        except Exception:  # noqa: BLE001 — official title and no link do as well
            return None, None
    return None, None


def vorgang(follow: dict, neu: list[str], rows: list[dict], store: Any,
            heute: date | None = None) -> tuple[str, str, str]:
    """``(title, HTML, target)`` — the target for heading, button and push: the
    item at its latest session. ``neu``: the signatures (``kennung``) not
    reported yet."""
    tag = (heute or date.today()).isoformat()
    kopf, href = _punkt(store, int(follow["kvonr"]), rows)
    nummer = str(follow.get("template_number") or "")
    titel = kopf or titel_kurz(follow.get("title")) or nummer or "Verfolgter Vorgang"

    folge = sorted(rows, key=lambda r: str(r.get("date") or "9999"))
    neue = [r for r in folge if kennung(r) in neu]
    kommend = [r for r in neue if str(r.get("date") or "")[:10] >= tag]
    erste = next((i for i, r in enumerate(folge) if kennung(r) in neu), 0)
    ab = max(0, erste - _MAX_FRUEHER)
    zeilen = [_zeile(r, kennung(r) in neu, tag) for r in folge[ab:]]
    if ab:
        zeilen.insert(0, ("eine Beratung davor" if ab == 1 else f"{ab} Beratungen davor", "", "war"))

    was = "Neuer Termin" if kommend else "Neue Station"
    if len(neue) > 1:
        was = f"{len(neue)} neue Termine" if len(kommend) == len(neue) else f"{len(neue)} neue Stationen"
    kurz = titel if len(titel) <= 80 else titel[:79].rstrip() + "…"
    betreff = f"{kurz}: " + (
        f"{gremium_kurz(kommend[0].get('committee'))} am {datum(kommend[0].get('date'))}"
        if len(kommend) == 1 and len(neue) == 1 else was[0].lower() + was[1:])
    ziel = href or ALLE_VORGAENGE
    name = html.escape(titel)
    if href:
        name = (f"<a href='{html.escape(digest_email.absolut(href))}' "
                f"style='color:#0f172a;text-decoration:none'>{digest_email.pfeil(name)}</a>")
    satz = "Zu einem Vorgang, den du verfolgst, gibt es Neues."
    return betreff, (
        digest_email.einzel_absatz(satz, "Verfolgter Vorgang")
        + digest_email.pille(was, "hell")
        + f"<div style='margin-top:8px;font-size:18px;font-weight:700;line-height:1.3'>{name}</div>"
        + (digest_email.meta(f"Vorlage {nummer}") if nummer else "")
        + digest_email.stationen(zeilen)
        + digest_email.knopf(ziel, "Vorgang ansehen")), ziel
