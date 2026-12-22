"""The live fact check of a council session (admin area, flag ``live-faktencheck``).

``council/live_claims.py`` checks what is said against the documents of the
running item and stores one row per claim; this router reads them for
``/admin/faktencheck``. **Admins only**, every route: the verdicts are automatic,
name people and have not been read by anybody yet.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Literal, cast

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from council import agenda_diff, claim_check, item_brief, live, livetracker
from council.store import CouncilStore
from kern import features

from ..antworten import (
    FactCheckClaim,
    FactCheckDocument,
    FactCheckDocuments,
    FactCheckItem,
    FactCheckReview,
    FactCheckRun,
    FactCheckSessions,
    FactCheckSessionRow,
    FactCheckSource,
    FactCheckView,
)
from ..deps import get_council_store, require_admin

VERDICTS = ("differs", "partly", "matches", "not_found")
#: Nothing heard for this long: the recording has probably broken off. Shorter
#: breaks are part of a session.
SILENT_AFTER = timedelta(minutes=20)


def _require_flag() -> None:
    if not features.an("live-faktencheck"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Live-Faktencheck ist nicht aktiviert.")


router = APIRouter(prefix="/api/admin/fact-check", tags=["admin"],
                   dependencies=[Depends(_require_flag)])


class ReviewIn(BaseModel):
    review: Literal["ok", "false_alarm"] | None = None


def run_state(run: dict[str, Any] | None, session_date: str, now: datetime,
              ) -> Literal["upcoming", "running", "silent", "finished"]:
    """Where the check of a session stands, from its last sign of life."""
    if session_date > now.date().isoformat():
        return "upcoming"
    if run is None:
        return "upcoming" if session_date == now.date().isoformat() else "finished"
    if run["finished"]:
        return "finished"
    heard = datetime.fromisoformat(run["updated_at"])
    if now - heard <= SILENT_AFTER:
        return "running"
    return "silent" if session_date == now.date().isoformat() else "finished"


def _titles(store: CouncilStore, ksinr: int) -> dict[str, str]:
    """Item number → the plain headline where there is one ("Straßenreinigung und
    Abfallgebühren 2027"), else the official title without " - Beschluss"."""
    plain = store.agenda_social_headlines(ksinr)
    return {number: plain.get(item["item_number"]) or agenda_diff.behandlung_teilen(item["title"])[0]
            for item in store.agenda_items(ksinr)
            if (number := livetracker.norm_top(item["item_number"]))}


def _claim(row: dict[str, Any]) -> FactCheckClaim:
    verdict = row["verdict"] if row.get("verdict") in VERDICTS else "not_found"
    source: FactCheckSource | None = None
    said_marks: list[list[int]] = []
    if isinstance(src := row.get("source"), dict):
        passage = claim_check.passage_text(str(src.get("quote") or ""))
        said_marks, marks = claim_check.figure_marks(verdict, row["quote"], passage, row.get("note") or "")
        source = {
            "document_id": src.get("document_id"),
            "label": str(src.get("label") or "Unterlage"),
            "url": src.get("url"),
            "page": src.get("page"),
            "passage": passage,
            "marks": marks,
        }
    return cast("FactCheckClaim", {
        "id": int(row["id"]),
        "said_at": row.get("said_at") or row["created_at"],
        "item_number": row.get("item_number"),
        "speaker": row.get("speaker"),
        "party": row.get("party"),
        "quote": row["quote"],
        "quote_marks": said_marks,
        "statement": row["statement"],
        "verdict": verdict,
        "guard": row.get("guard"),
        "note": row.get("note") or None,
        "source": source,
        "seconds": round(row["verdict_ms"] / 1000, 1) if row.get("verdict_ms") is not None else None,
        "review": row.get("review"),
    })


@router.get("/sessions")
def sessions(
    _admin: dict = Depends(require_admin),
    store: CouncilStore = Depends(get_council_store),
) -> FactCheckSessions:
    """The next council session and every session that has been checked, latest first."""
    now = datetime.now().astimezone()
    checked = store.live_claim_sessions()
    known = {r["ksinr"] for r in checked}
    # Only the council itself is broadcast, so only there anything can be heard.
    upcoming = next((r for r in store.upcoming_sessions(400) if live.is_council(r["committee"])), None)
    rows: list[dict[str, Any]] = [*checked]
    if upcoming and upcoming["ksinr"] and upcoming["ksinr"] not in known:
        rows.insert(0, {**upcoming, "claims": 0, "corrections": 0, "open": 0})
    out: list[FactCheckSessionRow] = [{
        "ksinr": int(r["ksinr"]),
        "committee": r["committee"],
        "session_date": r["session_date"],
        "session_time": r["session_time"],
        "state": run_state(store.live_claim_run(r["ksinr"]), r["session_date"], now),
        "claims": int(r["claims"]),
        "corrections": int(r["corrections"]),
        "open": int(r["open"]),
    } for r in rows]
    # What one wants to see on opening the page: the running session, on the
    # day itself the one about to start, otherwise the last one checked.
    today = date.today().isoformat()
    default = next((r for r in out if r["state"] in ("running", "silent")), None) or \
        next((r for r in out if r["session_date"] == today), None) or \
        next((r for r in out if r["claims"]), None) or (out[0] if out else None)
    return {
        "sessions": out,
        "default_ksinr": default["ksinr"] if default else None,
        "next_date": upcoming["session_date"] if upcoming else None,
        "next_time": upcoming["session_time"] if upcoming else None,
    }


@router.get("/{ksinr}")
def view(
    ksinr: int,
    _admin: dict = Depends(require_admin),
    store: CouncilStore = Depends(get_council_store),
) -> FactCheckView:
    """Everything checked in one session, newest first, and how the check is doing."""
    session = store.get_session(ksinr)
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sitzung nicht gefunden.")
    now = datetime.now().astimezone()
    stored = store.live_claim_run(ksinr)
    state = run_state(stored, session["session_date"], now)
    claims = [_claim(r) for r in store.live_claims(ksinr)]
    on_air = store.get_live_state(ksinr) if state == "running" else None
    if on_air and on_air["finished"]:
        on_air = None
    wanted = {c["item_number"] for c in claims} | ({on_air["item_number"]} if on_air else set())
    run: FactCheckRun = {
        "state": state,
        "heard_at": stored["updated_at"] if stored else None,
        "capped": bool(stored and stored["capped"]),
    }
    return {
        "ksinr": ksinr,
        "committee": session["committee"],
        "session_date": session["session_date"],
        "session_time": session["session_time"],
        "run": run,
        "live": cast("Any", on_air),
        "titles": {n: title for n, title in _titles(store, ksinr).items() if n in wanted},
        "claims": claims,
        "counts": {v: sum(c["verdict"] == v for c in claims) for v in VERDICTS},
        "false_alarms": sum(c["review"] == "false_alarm" for c in claims),
    }


@router.get("/{ksinr}/documents")
def documents(
    ksinr: int,
    _admin: dict = Depends(require_admin),
    store: CouncilStore = Depends(get_council_store),
) -> FactCheckDocuments:
    """What lies ready per agenda item before anybody speaks — names only, no text."""
    items: list[FactCheckItem] = []
    titles = _titles(store, ksinr)
    for number, brief in item_brief.build_session(store, ksinr).items():
        docs: list[FactCheckDocument] = [{
            "document_id": int(d["document_id"]),
            "label": str(d.get("label") or "Unterlage"),
            "url": d.get("url"),
            "pages": d.get("n_pages"),
            "own": d.get("scope") == "item",
        } for d in brief.get("documents") or []]
        if docs or brief.get("missing"):
            items.append({
                "number": str(brief.get("number") or number),
                "title": titles.get(number) or str(brief.get("title") or ""),
                "documents": docs,
                "missing": list(brief.get("missing") or []),
            })
    return {"ksinr": ksinr, "items": items}


@router.post("/claims/{claim_id}/review")
def review(
    claim_id: int,
    body: ReviewIn,
    _admin: dict = Depends(require_admin),
    store: CouncilStore = Depends(get_council_store),
) -> FactCheckReview:
    """Record or clear what an admin thinks of a verdict (``ok`` | ``false_alarm`` | null)."""
    if not store.review_live_claim(claim_id, body.review):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aussage nicht gefunden.")
    return {"id": claim_id, "review": body.review}
