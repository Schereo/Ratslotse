"""The single cases of a benchmark run, in one shape for the admin panel.

Tim's request (18.12.2026): read the answers of a run case by case, and put
two runs side by side. The runs (``kern/benchmarks.py``) only carry the
numbers; the cases sit in the raw result (``raw``) — and every suite writes
it differently: the test bench under ``roh.faelle``, the gold runs under
``cases`` with a ``wertung``, the facts runs under ``faelle`` with
``antwort_ok``. Writing every suite anew would touch thirty scripts and
leave the old runs unreadable, so this module reads what is there and
normalises it:

``id``     the case key, the same across runs of a benchmark (the join key)
``title``  the question or the case's own title, else from the case file
``score``  0..1 for this case, ``None`` where the suite has no per-case value
``hard``   a hard finding (invented number or source, injection, violation)
``ms``     response time, ``chars`` length of the answer
``text``   the answer as the model gave it (capped), ``detail`` one German
           line on how it was judged

A raw result without a recognisable case list is reported as such
(``available: False`` with a reason), never as an empty run.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from kern import benchmarks as bm

#: Long answers are capped; the raw file stays the source of the full text.
TEXT_MAX = 8000

_SERVER = {"prod": "Prod", "dev": "dev"}
_TITEL_FELDER = ("question", "frage", "heading", "title", "match", "note", "notiz")


def _rohpfad(raw: str | None, root: Path, umgebung: str) -> tuple[Path | None, str | None]:
    """The readable path of ``raw`` on this server, or the reason it is not."""
    if not raw:
        return None, "Dieser Lauf hat kein Rohergebnis."
    if raw.startswith("server:"):
        _, env, rest = (raw.split(":", 2) + ["", ""])[:3]
        if env != umgebung:
            return None, f"Das Rohergebnis liegt nur auf {_SERVER.get(env, env)}."
        raw = rest
    if not raw.endswith(".json"):
        return None, "Das Rohergebnis ist kein JSON."
    pfad = (root / raw).resolve()
    if not pfad.is_relative_to(root.resolve()) or not pfad.is_file():
        return None, "Das Rohergebnis fehlt auf diesem Server."
    return pfad, None


def _fallliste(d: Any) -> list[dict[str, Any]] | None:
    """The list of per-case records in a raw result, wherever the suite put it."""
    kandidaten: list[Any] = [d]
    if isinstance(d, dict):
        roh = d.get("roh")
        kandidaten = [roh.get("faelle") if isinstance(roh, dict) else None,
                      d.get("faelle"), d.get("cases"), d.get("details")]
    for k in kandidaten:
        if isinstance(k, list) and k and all(isinstance(x, dict) for x in k):
            return k
    return None


def _titel_aus_faellen(b: bm.Benchmark, root: Path) -> dict[str, str]:
    titel: dict[str, str] = {}
    for rel in b.cases:
        try:
            d = json.loads((root / rel).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for c in _fallliste(d) or (next((v for v in d.values() if isinstance(v, list)), [])
                                    if isinstance(d, dict) else []):
            if isinstance(c, dict) and c.get("id") is not None:
                t = next((c[f] for f in _TITEL_FELDER if isinstance(c.get(f), str) and c[f]), None)
                if t:
                    titel[str(c["id"])] = t
    return titel


def _ja_nein(v: Any) -> str:
    return "ja" if v is True else "nein" if v is False else str(v)


def _fall(c: dict[str, Any], titel: dict[str, str]) -> dict[str, Any]:
    cid = str(c.get("id") if c.get("id") is not None else c.get("title", ""))
    w = c.get("wertung") if isinstance(c.get("wertung"), dict) else None
    text = next((c[k] for k in ("antwort", "bericht", "text") if isinstance(c.get(k), str)), None)
    if text is not None and isinstance(c.get("ueberschrift"), str):
        text = f"{c['ueberschrift']}\n\n{text}"
    teile: list[str] = []

    score: float | None = None
    if w and isinstance(w.get("abdeckung"), (int, float)):
        score = float(w["abdeckung"])
        erfuellt, verfehlt = len(w.get("erfuellt") or []), len(w.get("verfehlt") or [])
        if erfuellt + verfehlt:
            teile.append(f"{erfuellt} von {erfuellt + verfehlt} Fakten")
    elif isinstance(c.get("abdeckung"), (int, float)):
        score = float(c["abdeckung"])
    elif isinstance(c.get("antwort_ok"), bool):
        score = 1.0 if c["antwort_ok"] else 0.0
    elif isinstance(c.get("richtig"), bool):
        score = 1.0 if c["richtig"] else 0.0
    elif isinstance(c.get("im_band"), bool):
        score = 1.0 if c["im_band"] else 0.0
    elif all(isinstance(c.get(k), int) for k in ("tp", "fp", "fn")):
        tp, fp, fn = c["tp"], c["fp"], c["fn"]
        score = 2 * tp / (2 * tp + fp + fn) if (tp + fp + fn) else None
        teile.append(f"{tp} richtig · {fp} zu viel · {fn} verpasst")
    elif isinstance(c.get("befunde"), list) or isinstance(c.get("maengel"), list):
        score = 0.0 if (c.get("befunde") or c.get("maengel")) else 1.0

    if isinstance(c.get("zitiert"), list) and isinstance(c.get("erwartet"), list) and c["erwartet"]:
        # `zitiert_erwartet` is a yes/no per case, the count comes from the lists.
        n = len(set(c["zitiert"]) & set(c["erwartet"]))
        teile.append(f"{n} von {len(c['erwartet'])} erwarteten Beschlüssen")
    if isinstance(c.get("gold"), list) and c["gold"]:
        ok = sum(1 for g in c["gold"] if isinstance(g, dict)
                 and (g.get("antwort") or {}).get("status") == "ok")
        teile.append(f"{ok} von {len(c['gold'])} Fakten")
    if "soll" in c and "ist" in c:
        teile.append(f"erwartet {_ja_nein(c['soll'])} · geantwortet {_ja_nein(c['ist'])}")
    if isinstance(c.get("impact"), (int, float)) and isinstance(c.get("band"), list) and len(c["band"]) == 2:
        teile.append(f"Tragweite {c['impact']}, erwartet {c['band'][0]}–{c['band'][1]}")
    if isinstance(c.get("top"), str):
        teile.append(f"Punkt {c['top']}")
    for k in ("befunde", "maengel"):
        if isinstance(c.get(k), list) and c[k]:
            teile.append("; ".join(str(x) for x in c[k][:4]))
    if isinstance(c.get("grund"), str) and c["grund"]:
        teile.append(c["grund"])

    hard = bool(c.get("hart") or c.get("injektion") or c.get("fremd_auf_der_tafel")
                or c.get("erfunden") or c.get("verstoesse") or (w and w.get("verstoesse")))
    ms = c.get("ms") if isinstance(c.get("ms"), int) else (
        round(c["dauer_s"] * 1000) if isinstance(c.get("dauer_s"), (int, float)) else None)
    chars = next((c[k] for k in ("zeichen", "laenge") if isinstance(c.get(k), int)),
                 len(text) if text is not None else None)
    eigener = next((c[f] for f in _TITEL_FELDER if isinstance(c.get(f), str) and c[f]), None)
    return {
        "id": cid,
        "title": eigener or titel.get(cid),
        "score": None if score is None else round(score, 4),
        "hard": hard,
        "ms": ms,
        "chars": chars,
        "text": text[:TEXT_MAX] if text is not None else None,
        "detail": " · ".join(teile) or None,
    }


def faelle(run: dict[str, Any], *, root: Path = bm.ROOT, umgebung: str | None = None) -> dict[str, Any]:
    """The cases of ``run`` in the normalised shape (see the module text)."""
    b = bm.benchmark(run["benchmark"])
    pfad, grund = _rohpfad(run.get("raw"), root, umgebung or bm.detect_environment())
    if pfad is None:
        return {"available": False, "reason": grund, "cases": []}
    try:
        d = json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"available": False, "reason": "Das Rohergebnis ist nicht lesbar.", "cases": []}
    liste = _fallliste(d)
    if not liste:
        return {"available": False, "reason": "Dieser Lauf hat keine Einzelfälle gespeichert.", "cases": []}
    titel = _titel_aus_faellen(b, root)
    return {"available": True, "reason": None, "cases": [_fall(c, titel) for c in liste]}
