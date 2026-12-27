"""Title and description of a person page for search engines, AI searches and
link previews (``/council/preview/person/{slug}``).

An answer engine quotes the title and the first sentence it finds. Until
12/2026 both said "Ratsmitglied in Oldenburg · 781 Sitzungen · 14 Gremien" —
also for people who had left the council, and with counts that answer nobody's
question. Now they say who this is, and in which tense.
"""
from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .antworten import CouncilYears, ElectedMember, SharePreview

_SOURCE = "aus den Ratsprotokollen, mit Links zu den Beschlüssen."


def _speeches(n: int) -> str:
    if not n:
        return ""
    count = f"{n:,}".replace(",", ".")
    return f"{count} {'Wortbeitrag' if n == 1 else 'Wortbeiträge'} {_SOURCE}"


def _since(years: Sequence[CouncilYears], term: int) -> str:
    """Start of the time in the council that is still running. Somebody new,
    or back after a break, started in November."""
    return f"{years[-1]['first']}" if years and years[-1]["last"] is None else f"November {term}"


def _offices(memberships: list[dict]) -> str:
    """"Vorsitz: Sozialausschuss." — the committee's full name after a colon,
    so no article has to fit it."""
    chairs: list[str] = []
    deputies: list[str] = []
    for m in memberships:
        role = (m.get("role") or "").casefold()
        if m.get("valid_until") or "vorsitz" not in role:
            continue
        (deputies if "stellv" in role or "stv." in role else chairs).append(m["committee"])
    return " ".join(f"{title}: {'; '.join(names)}." for title, names in
                    (("Vorsitz", chairs), ("Stellvertretender Vorsitz", deputies)) if names)


def council_preview(name: str, *, person: dict | None, seat: ElectedMember | None,
                    term_start: str | None) -> SharePreview:
    """``seat``: the person as elected into the council, if they were;
    ``term_start``: since when that council is in office, ``None`` before."""
    person = person or {}
    memberships = (person.get("ris") or {}).get("memberships") or []
    council = [m for m in memberships if m["committee"] == "Rat"]
    in_office = bool(seat) if term_start else any(not m["valid_until"] for m in council)
    group = person.get("party")
    if seat:
        left = (seat.get("affiliation") or {}).get("label")
        group = left.split(" (")[0] if left else seat["list_short"]
    card = f"{name} ({group})" if group else name
    speeches = _speeches(person.get("speeches_total") or 0)

    if in_office:
        since = None
        if seat and term_start:
            since = _since(seat["council_years"], int(term_start[:4]))
        elif council:
            since = min(str(m["valid_from"] or "")[:4] for m in council if not m["valid_until"])
        lead = f"{card} sitzt{f' seit {since}' if since else ''} im Rat der Stadt Oldenburg."
        return {"title": card, "page_title": f"{card} · Ratsmitglied in Oldenburg | Ratslotse",
                "description": " ".join(filter(None, (lead, _offices(memberships), speeches)))}
    if seat:
        lead = f"{card} ist in den Rat der Stadt Oldenburg gewählt."
        return {"title": card, "page_title": f"{card} · gewählt in den Rat der Stadt Oldenburg | Ratslotse",
                "description": " ".join(filter(None, (lead, speeches)))}
    attended = next((c for c in person.get("committees") or [] if c["committee"] == "Rat"), None)
    until = max([str(m["valid_until"])[:4] for m in council if m["valid_until"]]
                or [str(attended["last"])[:4] if attended else ""])
    if not until:
        lead = f"{card} gehörte früher dem Rat der Stadt Oldenburg an."
        return {"title": card, "page_title": f"{card} · früher im Rat der Stadt Oldenburg | Ratslotse",
                "description": " ".join(filter(None, (lead, speeches)))}
    return {"title": card, "page_title": f"{card} · bis {until} im Rat der Stadt Oldenburg | Ratslotse",
            "description": " ".join(filter(None, (
                f"{card} gehörte bis {until} dem Rat der Stadt Oldenburg an.", speeches)))}


def advisory_preview(person: dict) -> SharePreview:
    """Associations, advisory boards, experts: not for search engines
    (``noindex``), but their links are shared like any other.

    The years are those of the minutes, as on the page: minutes lag by weeks,
    so nothing here says whether somebody still sits there today."""
    card = f"{person['name']} ({person['party']})" if person.get("party") else person["name"]
    first, last = (str(person.get(k) or "")[:4] for k in ("active_from", "active_to"))
    years = first if first == last else f"{first} bis {last}"
    where = "in einem Ausschuss" if len(person.get("committees") or []) == 1 else "in Ausschüssen"
    lead = f"{card}: laut Protokollen {years + ' ' if years else ''}beratend {where} der Stadt Oldenburg."
    return {"title": card,
            "page_title": f"{card} · beratend {where}{', ' + years if years else ''} | Ratslotse",
            "description": " ".join(filter(None, (lead, _speeches(person.get("speeches_total") or 0))))}


def administration_preview(person: dict) -> SharePreview:
    """An office in the administration. The years are those of the protocols,
    not an official term — hence "in den Protokollen"."""
    name, role = person["name"], person["role"]
    speeches = _speeches(person.get("speeches_total") or 0)
    if person.get("aktiv"):
        lead, card = f"{name} ist {role} der Stadt Oldenburg.", f"{name} ({role})"
    else:
        until = str(person.get("bis") or "")[:4]
        lead = f"{name} war {role} der Stadt Oldenburg" + (f", in den Protokollen bis {until}." if until else ".")
        card = f"{name} (früher {role})"
    return {"title": card, "page_title": f"{card} · Stadt Oldenburg | Ratslotse",
            "description": " ".join(filter(None, (lead, speeches)))}


def in_force(term_start: str | None) -> str | None:
    """The start of the elected council's term, once it has begun."""
    return term_start if term_start and term_start <= date.today().isoformat() else None
