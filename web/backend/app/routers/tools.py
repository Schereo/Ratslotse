"""Werkzeuge für die Ratsarbeit — nur mit dem Recht ``council_tools``.

Ein eigener Bereich, den nur Ratsmitglieder (und Admins) sehen (Tims Wunsch
22.11.2026). Erstes Werkzeug: der Mehrheitsrechner über Rat, Verwaltungs-
ausschuss und Fachausschüsse; gerechnet wird in ``app/majorities.py``.

**Die Sperre sitzt hier**, nicht im Browser: Jede Route unter
``/api/tools`` verlangt das Recht, und ``tests/test_werkzeuge.py`` hält das
für jede künftige Route fest.
"""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from council.store import CouncilStore
from kern.store import Store

from .. import majorities, own_committees
from ..antworten import MajorityCalculator, ToolCommittees
from ..deps import get_council_store, get_store, require_permission

router = APIRouter(prefix="/api/tools", tags=["tools"])
require_tools = require_permission("council_tools")


def _keys(raw: str | None) -> list[str]:
    return [k.strip() for k in (raw or "").split(",") if k.strip()][:30]


@router.get("/majorities")
def majority_calculator(
    body: str | None = Query(None, max_length=120, description="Gremium (Schlüssel aus `bodies`); "
                             "ohne Angabe der Rat."),
    include: str | None = Query(None, max_length=400,
                                description="Kommagetrennte Blöcke, die dabei sein sollen."),
    exclude: str | None = Query(None, max_length=400,
                                description="Kommagetrennte Blöcke, die nicht dabei sein sollen."),
    _user: dict = Depends(require_tools),
    store: CouncilStore = Depends(get_council_store),
) -> MajorityCalculator:
    """Sitze je Fraktion, Mehrheitsschwelle und jede Kombination, die mit der
    Auswahl eine Mehrheit ergibt."""
    return majorities.calculate(store.committee_seats(), body, _keys(include), _keys(exclude))


@router.get("/committees")
def tool_committees(
    user: dict = Depends(require_tools),
    store: CouncilStore = Depends(get_council_store),
) -> ToolCommittees:
    """Every committee with its size and next session — first those of the
    council member this account has chosen."""
    return own_committees.own_committees(store, user.get("council_person_id"), date.today())


class CouncilPersonChoice(BaseModel):
    slug: str | None = Field(default=None, max_length=120)


@router.put("/person")
def choose_person(
    choice: CouncilPersonChoice,
    user: dict = Depends(require_tools),
    accounts: Store = Depends(get_store),
    store: CouncilStore = Depends(get_council_store),
) -> ToolCommittees:
    """Which council member this account is or works for; ``null`` takes it
    back. It only sorts the committees, it grants nothing."""
    person = own_committees.person_id(store, choice.slug) if choice.slug else None
    if choice.slug and person is None:
        raise HTTPException(status_code=404, detail="Dieses Ratsmitglied gibt es nicht.")
    accounts.set_council_person(user["id"], person)
    return own_committees.own_committees(store, person, date.today())
