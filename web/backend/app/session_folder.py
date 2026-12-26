"""The session folder: one session as one document to prepare from.

Council members read up to thirty items and a thousand pages before a meeting,
and the item pages hold what matters about each — thirty clicks apart. The
folder puts the same facts one under the other, in the order of the agenda and
short enough to print: what is to be decided, what it costs, what motions ask
for, what is still open, what happened before, and which document to open on
which page.

Nothing here is written for the folder. Every sentence comes from the parts of
the item page (``council/store_unterlagen.py``, ``template_fields``), so the
two cannot disagree; quotes stay behind, the page number leads to them.
"""
from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from council.store import CouncilStore
from kern import features

from . import own_committees

if TYPE_CHECKING:
    from .antworten import (
        FolderAmendment, FolderDocument, FolderFacts, FolderItem, FolderSection, SessionFolder, SessionFolderChoice,
        SessionFolders,
    )

#: Without a dossier the wording of the proposal stands in; longer ones are cut
#: at a sentence, the document itself is one tap away.
PROPOSAL_MAX = 900
#: How many past sessions the choice offers while no agenda is out, and how
#: far back it looks for those of one's own committees.
RECENT, RECENT_POOL = 6, 40


def build(store: CouncilStore, ksinr: int) -> SessionFolder | None:
    session = store.get_session(ksinr)
    outlook = features.an("sitzung-vorbereitung")
    kurs = store.session_course(ksinr, outlook=outlook) if session else None
    if not session or not kurs:
        return None
    rows = {r["item_number"]: r for r in store.agenda_items(ksinr)}
    items: list[FolderItem] = []
    for stage in kurs["stages"]:
        if stage["kind"] == "closed":
            continue
        for nr in (n for cell in stage["cells"] for n in cell["items"]):
            c = kurs["items"][nr]
            items.append({
                "item_number": nr,
                "stage": stage["name"] if stage["kind"] in ("section", "motions", "urgent") else None,
                "title": rows[nr]["title"],
                "short_title": c["short_title"],
                "type_label": c["type_label"],
                "important": c["important"],
                "cost_label": c["cost_label"],
                "important_reason": c["important_reason"],
                "summary": rows[nr].get("social_text") or rows[nr].get("summary"),
                "facts": _facts(store, ksinr, nr, kurs) if c["own_page"] else None,
            })
    return {
        "ksinr": ksinr,
        "committee": session["committee"],
        "session_date": session["session_date"],
        "session_time": (session.get("session_time") or "").strip() or None,
        "location": (session.get("location") or "").strip() or None,
        "summary": kurs["summary"],
        "closed_count": kurs["closed_count"],
        "items": items,
    }


def _facts(store: CouncilStore, ksinr: int, nr: str, kurs: dict) -> FolderFacts | None:
    item = store.session_item(ksinr, nr, outlook=features.an("sitzung-vorbereitung"), kurs=kurs)
    if not item:
        return None
    fields = item["template_fields"] or {}
    dossier = store.item_dossier_view(ksinr, nr) if features.an("aus-den-unterlagen") else None
    return {
        "template_number": (item["item"].get("template_number") or "").strip() or None,
        "applicant": item["course_item"]["applicant"],
        "office": fields.get("office"),
        "proposal": None if dossier else _shorten(fields.get("proposed_decision")),
        "sections": _sections(dossier) if dossier else _cost_section(fields),
        "amendments": _amendments(store, ksinr, nr),
        "history": [
            {"ksinr": h["ksinr"], "committee": h["committee"], "session_date": h["session_date"],
             "item_number": h["item_number"], "outcome": h["outcome"], "vote": h["vote"], "text": h["text"]}
            for h in item["history"] if h["session_date"] < item["session_date"]],
        "next_stops": item["course_item"].get("next_stops") or [],
        "documents": [_document(d) for d in item["documents"] if d.get("list_no")],
    }


def _sections(dossier: dict) -> list[FolderSection]:
    return [{"key": s["key"], "title": s["title"], "none": not s["statements"],
             "statements": [{"text": a["text"], "kind": a["kind"], "date": a.get("date"),
                             "list_no": a["list_no"], "page": a["page"], "url": a["url"]} for a in s["statements"]]}
            for s in dossier["sections"]]


def _cost_section(fields: dict) -> list[FolderSection]:
    """Without a dossier the template's own line about money is all there is."""
    cost = fields.get("cost")
    if not cost:
        return []
    none = cost["status"] == "none"
    return [{"key": "costs", "title": "Was es kostet", "none": none, "statements": [] if none else [
        {"text": _shorten(cost["text"]) or "", "kind": "items", "date": None, "list_no": 1, "page": None,
         "url": fields.get("document_url")}]}]


def _amendments(store: CouncilStore, ksinr: int, nr: str) -> list[FolderAmendment]:
    if not features.an("aenderungsantraege"):
        return []
    out: list[FolderAmendment] = []
    for a in store.item_amendments(ksinr, nr):
        text = (a.get("meaning") or a.get("after") or {}).get("text")
        out.append({"applicants": a["applicants"], "label": a["label"], "doc_type": a["doc_type"], "text": text,
                    "reason": (a.get("reason") or {}).get("text"), "outcome": a["outcome"],
                    "list_no": a["list_no"], "url": a["url"]})
    return out


def _document(d: dict) -> FolderDocument:
    return {"list_no": d["list_no"], "label": d["label"], "url": d["url"], "doc_type": d.get("doc_type"),
            "pages": d.get("pages")}


def _shorten(text: str | None) -> str | None:
    text = (text or "").strip()
    if len(text) <= PROPOSAL_MAX:
        return text or None
    cut = text[:PROPOSAL_MAX]
    end = max(cut.rfind(". "), cut.rfind("\n"))
    return (cut[:end + 1] if end > PROPOSAL_MAX // 2 else cut[:cut.rfind(" ")]).rstrip() + " …"


def choices(store: CouncilStore, user: dict, today: date) -> SessionFolders:
    """Sessions with an agenda: the coming ones, one's own committees first —
    and the latest past ones, for as long as no agenda is out."""
    own = {c["name"] for c in own_committees.own_committees(store, user, today)["committees"] if c["own"]}

    def choice(s: dict) -> SessionFolderChoice:
        return {"ksinr": s["ksinr"], "committee": s["committee"], "session_date": s["session_date"],
                "session_time": s["session_time"] or None, "own": s["committee"] in own}

    def own_first(sessions: list[dict]) -> list[SessionFolderChoice]:
        # ``sorted`` is stable: inside each half the order of the dates stays.
        return sorted((choice(s) for s in sessions if s["n_items"]), key=lambda c: not c["own"])

    upcoming = own_first([s for s in store.upcoming_sessions(limit=60, today=today) if s["ksinr"]])
    return {"upcoming": upcoming, "recent": [] if upcoming else own_first(store.recent_sessions(limit=RECENT_POOL, today=today))[:RECENT]}
