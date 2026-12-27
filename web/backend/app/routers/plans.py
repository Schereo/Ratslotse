"""Pläne der Stadt (docs/plan-ziele-plaene.md): Übersicht und Detailseite.

Gebaut wird beides in ``council/plan_pages.py`` — hier steht nur der Zugang.
Angemeldet wie die alte Ziel-Seite (``/council/goals``), die bis zum
App-Build mit „Pläne“ daneben stehen bleibt (Plan § 4). Der Schalter
``plaene`` regelt nur die Oberfläche; die Daten sind nicht geheim.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from council import plan_pages
from council.store import CouncilStore
from kern.store import Store

from .. import response_cache
from ..antworten import PlanBudget, PlanDetail, PlanGeoJson, Plans
from ..clients import client_kind
from ..deps import get_council_store, get_store, require_active

router = APIRouter(prefix="/api/council", tags=["council"])


@router.get("/plans", response_model=Plans)
def plans_overview(request: Request, user: dict = Depends(require_active),
                   store: CouncilStore = Depends(get_council_store),
                   ratslotse: Store = Depends(get_store)) -> Response:
    """Alle Pläne im Register: laufend, in Arbeit, abgelaufen oder abgelöst."""
    ratslotse.record_activity(user["id"], "plans", client_kind(request))
    return response_cache.cached_json("council.plans", [store], Plans, lambda: plan_pages.overview(store))


@router.get("/plan/{key}")
def plan_detail(key: str, request: Request, user: dict = Depends(require_active),
                store: CouncilStore = Depends(get_council_store),
                ratslotse: Store = Depends(get_store)) -> PlanDetail:
    """Ein Plan mit Beschluss, Laufzeit, Berichten und den Beschlüssen dazu."""
    out = plan_pages.detail(store, key)
    if out is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Plan nicht gefunden.")
    ratslotse.record_activity(user["id"], "plan_opened", client_kind(request))
    return out  # type: ignore[return-value]


@router.get("/plan/{key}/geojson")
def plan_geojson(key: str, response: Response, _user: dict = Depends(require_active),
                 store: CouncilStore = Depends(get_council_store)) -> PlanGeoJson:
    """Abschnitte und Gebiete, die der Plan selbst festlegt, als GeoJSON zum Herunterladen."""
    plan = plan_pages.register.PLANS.get(key)
    out = plan_pages.geojson_export(store, plan) if plan else None
    if out is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Zu diesem Plan gibt es keine Geodaten.")
    response.headers["Content-Disposition"] = f'attachment; filename="{key}.geojson"'
    return out  # type: ignore[return-value]


@router.get("/budget/plan/{key}")
def plan_budget(key: str, store: CouncilStore = Depends(get_council_store)) -> PlanBudget:
    """Haushaltsposten, deren eigener Text den Plan nennt — öffentlich wie der
    ganze Haushalt (seit 12/2026; die Route liegt unter /api/council/budget)."""
    plan = plan_pages.register.PLANS.get(key)
    if plan is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Plan nicht gefunden.")
    return plan_pages.budget_block(store, plan)  # type: ignore[return-value]
