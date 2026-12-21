"""What a topic page was written from: the reading register of its dossier.

For a curated dossier every attachment of its base files and every debate on
it was read and noted in ``council/themenakten_sichtung/<key>.json`` — per
attachment what stands on which pages, per debate who took which position.
The page states the size of that reading at its foot ("Grundlage dieser
Seite") and lists both, folded.

The notes are summaries written by a model and checked by script (every
attachment's outline covers its pages, every quoted passage stands in its
source); the page marks them as generated. The counts are computed here from
the entries on every request and stored nowhere, so the foot can only name
what the register really holds. ``gelesen`` of an attachment is the number of
its pages that carry a text layer and are covered by the outline — a scanned
page counts as not read. ``doppelt`` are those of them whose text an older
attachment of the dossier already carried (the same report hangs at several
templates, or inside a larger file): read, but counted once at the foot.
"""
from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any
from urllib.parse import quote

from council import ris

_DIR = Path(__file__).parent / "themenakten_sichtung"


@cache
def register(key: str) -> dict[str, Any] | None:
    """The register of a dossier as it lies in the repo, or ``None``."""
    datei = _DIR / f"{key}.json"
    if not datei.is_file():
        return None
    return json.loads(datei.read_text(encoding="utf-8"))


def _public_entries(
    store: Any, key: str, public_templates: set[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[int, str]]:
    """The entries a guest may see: an attachment only while one of its
    templates is public on the page, a debate only with public minutes."""
    reg = register(key)
    if reg is None:
        return [], [], {}
    anlagen = [a for a in reg["anlagen"] if public_templates.intersection(a["vorlagen"])]
    urls: dict[int, str] = (
        store.protokoll_urls_fuer(sorted({int(d["ksinr"]) for d in reg["debatten"]}))
        if hasattr(store, "protokoll_urls_fuer") else {}
    )
    debatten = [d for d in reg["debatten"] if urls.get(int(d["ksinr"]))]
    return anlagen, debatten, urls


def counts(store: Any, key: str, public_templates: set[str]) -> dict[str, int] | None:
    """The size of the reading, or ``None`` for a dossier without a register."""
    anlagen, debatten, _ = _public_entries(store, key, public_templates)
    if not anlagen and not debatten:
        return None
    seiten = sum(int(a["seiten"]) for a in anlagen)
    gelesen = sum(int(a["gelesen"]) for a in anlagen)
    doppelt = sum(int(a["doppelt"]) for a in anlagen)
    return {
        "debatten": len(debatten),
        "sitzungen": len({int(d["ksinr"]) for d in debatten}),
        "gremien": len({d["gremium"] for d in debatten}),
        "wortbeitraege": sum(int(d["beitraege"]) for d in debatten),
        "anlagen": len(anlagen),
        "seiten": seiten,
        "seiten_gelesen": gelesen - doppelt,
        "seiten_doppelt": doppelt,
        "seiten_ohne_text": seiten - gelesen,
    }


def lists(store: Any, key: str, public_templates: set[str]) -> dict[str, list[dict[str, Any]]]:
    """Both lists, ready to render: debates newest first, attachments largest
    first; every entry with the address where it can be read."""
    anlagen, debatten, urls = _public_entries(store, key, public_templates)
    out_debatten: list[dict[str, Any]] = []
    for d in debatten:
        ksinr = int(d["ksinr"])
        protokoll = urls[ksinr] + (f"#page={int(d['seite'])}" if d.get("seite") else "")
        out_debatten.append({
            "id": f"{ksinr}-{d['top'] or 'ohne'}",
            "date": d["datum"],
            "committee": d["gremium"],
            "title": d["titel"],
            "beitraege": int(d["beitraege"]),
            "worum": d["worum"],
            "positionen": [{"fraktion": p["fraktion"], "satz": p["satz"]} for p in d["positionen"]],
            "ergebnis": d["ergebnis"] or None,
            "href": (f"/council/punkt?ksinr={ksinr}&top={quote(d['punkt'], safe='')}" if d.get("punkt")
                     else f"/council/sitzung?ksinr={ksinr}"),
            "protokoll_href": protokoll,
            "seite": int(d["seite"]) or None,
        })
    out_anlagen: list[dict[str, Any]] = []
    for a in anlagen:
        href = ris.file_url(int(a["document_id"]))
        vorlagen = [v for v in a["vorlagen"] if v in public_templates]
        out_anlagen.append({
            "id": int(a["document_id"]),
            "title": a["titel"],
            "art": a["art"] or None,
            "urheber": a["urheber"] or None,
            "vorlage": vorlagen[0] if vorlagen else None,
            "seiten": int(a["seiten"]),
            "gelesen": int(a["gelesen"]),
            "worum": a["worum"],
            "href": href,
            "abschnitte": [
                {"von": int(g["von"]), "bis": int(g["bis"]), "thema": g["thema"], "inhalt": g["inhalt"],
                 "href": f"{href}#page={int(g['von'])}"}
                for g in a["gliederung"]
            ],
        })
    return {"debatten": out_debatten, "anlagen": out_anlagen}
