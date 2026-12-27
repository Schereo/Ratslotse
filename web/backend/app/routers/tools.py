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

from council.store import CouncilStore
from kern.store import Store

from .. import majorities, own_committees, session_folder, session_preparation
from ..antworten import MajorityCalculator, SessionFolder, SessionFolders, SessionPreparation, ToolCommittees
from ..deps import get_council_store, get_store, require_permission
from ..schemas import CouncilPersonChoice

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
    council member this account belongs to."""
    return own_committees.own_committees(store, user, date.today())


@router.get("/preparation")
def preparation(
    user: dict = Depends(require_tools),
    store: CouncilStore = Depends(get_council_store),
) -> SessionPreparation:
    """The coming sessions of one's own committees, to prepare for."""
    return session_preparation.build(store, user, date.today())


@router.get("/session-folders")
def session_folders(
    user: dict = Depends(require_tools),
    store: CouncilStore = Depends(get_council_store),
) -> SessionFolders:
    """The sessions to choose from, those of one's own committees first."""
    return session_folder.choices(store, user, date.today())


@router.get("/session-folders/{ksinr}")
def one_session_folder(
    ksinr: int,
    _user: dict = Depends(require_tools),
    store: CouncilStore = Depends(get_council_store),
) -> SessionFolder:
    """A session with everything known about its items, to read or print."""
    folder = session_folder.build(store, ksinr)
    if not folder:
        raise HTTPException(status_code=404, detail="Zu dieser Sitzung gibt es noch keine Tagesordnung.")
    return folder


@router.put("/person")
def choose_person(
    choice: CouncilPersonChoice,
    user: dict = Depends(require_tools),
    accounts: Store = Depends(get_store),
    store: CouncilStore = Depends(get_council_store),
) -> ToolCommittees:
    """Which council member this account is or works for; ``null`` takes it
    back. It only sorts the committees, it grants nothing."""
    person = own_committees.person_id(store, choice.slug)
    accounts.set_council_person(user["id"], person)
    return own_committees.own_committees(store, {**user, "council_person_id": person}, date.today())
