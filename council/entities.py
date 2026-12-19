"""Extract named entities (projects, places, organizations) from decisions via LLM.

One pass over a *batch* of decisions returns, per decision, the proper names of
recurring projects, places/structures and organizations. After a slug-based grouping
these become the basis for entity ("Themen-") pages that aggregate everything about
e.g. "Fliegerhorst", "Klinikum Oldenburg" or "Huntebrücke".
"""
from __future__ import annotations

import json
import logging
import os
import re

from council import outcome_note
from kern import llm

MODEL = os.environ.get("COUNCIL_ENTITY_MODEL", "deepseek/deepseek-v4-pro")

logger = logging.getLogger("council.entities")

KINDS = ("project", "place", "organisation")

_NER_SYSTEM = """Du extrahierst aus Stadtrats-Beschlüssen die EIGENNAMEN, die als Schlagwort für eine Themen-Seite taugen — wiederkehrende Projekte, Orte/Bauwerke/Quartiere und Organisationen, mit denen sich der Rat befasst.

Pro Eintrag:
- "name": kürzeste kanonische Form (»Fliegerhorst«, nicht »ehemaliger Fliegerhorst«; »Klinikum Oldenburg«, nicht »Klinikum Oldenburg AöR«; »Weser-Ems-Halle«; »Nadorster Straße«)
- "kind": "project" | "place" | "organisation"

Regeln:
- Nur konkrete Eigennamen, die das Thema des Beschlusses sind. KEINE generischen Begriffe (Stadt, Rat, Verwaltung, Haushalt, Beschluss, Ausschuss, Bericht, Antrag, Satzung).
- Lasse Rechtsformen (GmbH, AöR, e.V., KG, Beteiligungs-GmbH) und Ortszusätze (Oldenburg, Stadt) weg, wenn der Kern eindeutig bleibt: »Weser-Ems-Halle« (nicht »Weser-Ems Halle Oldenburg Beteiligungs-GmbH«), »Klinikum Oldenburg«.
- KEINE Neben-Organisationen wie Wirtschaftsprüfer, Treuhänder oder Gutachter — nur der eigentliche Gegenstand.
- KEINE Partei-/Fraktionsnamen und keine Personennamen.
- Höchstens 4 je Beschluss; leere Liste, wenn keiner passt.
- Gib für JEDE vorgelegte id genau ein Ergebnis mit exakt dieser id zurück.

Antworte mit NUR JSON: {"results": [{"id": <id>, "entities": [{"name": "...", "kind": "..."}]}]}"""


def _render(decisions: list[dict]) -> str:
    lines = []
    for d in decisions:
        title = (d.get("title") or "").strip()
        official_text = " ".join((d.get("official_text") or "").split())[:300]
        lines.append(f'- id {d["id"]}: {title} — {official_text}')
    return "\n".join(lines)


def _strip_fences(content: str) -> str:
    c = content.strip()
    if c.startswith("```"):
        c = c.strip("`").strip()
        if c.lower().startswith("json"):
            c = c[4:].strip()
    return c


# Legal-form / city tokens dropped from the grouping key so "Weser-Ems-Halle … GmbH"
# and "Weser-Ems-Halle" collapse to one entity.
_SLUG_DROP = {"gmbh", "aoer", "ev", "kg", "mbh", "co", "oldenburg", "oldb"}


def slug(name: str) -> str:
    """Grouping/URL key: lowercase, umlauts folded, legal-form/city noise removed."""
    s = name.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    tokens = [t for t in re.split(r"[^a-z0-9]+", s) if t and t not in _SLUG_DROP]
    return "-".join(tokens)


_KIND_DE = {"place": "Ort / Straße / Gebiet", "organisation": "Organisation",
            "project": "Projekt"}

#: Das Ergebnis vor jeder Beschlusszeile. Die nicht gefassten heißen wie in
#: den Prompts von Kurzfassung und Einzeiler (``outcome_note.LABEL``).
_ERGEBNIS_ZEILE = {
    "accepted": "angenommen",
    "noted": "zur Kenntnis genommen",
    **{o: outcome_note.LABEL[o] for o in outcome_note.NOT_ADOPTED},
}

_DESCRIBE_SYSTEM = """Du schreibst eine kurze, sachliche Einordnung für eine Themen-Seite im Oldenburger Ratsinformationssystem.

Schreibe 2–4 Sätze auf Deutsch:
- Was ist das Thema? Bei Orten/Straßen/Gebieten: wo es ungefähr liegt und was es besonders oder kommunalpolitisch relevant macht. Bei Organisationen: was sie ist/tut. Bei Projekten: worum es geht.
- Warum beschäftigt es den Stadtrat — der rote Faden der Beschlüsse.
- Das Ergebnis in eckigen Klammern gilt, auch wenn der Satz dahinter anders klingt: Was ABGELEHNT, VERTAGT oder OHNE BESCHLUSS ist, wurde NICHT beschlossen — nenne es als abgelehnt bzw. offen, nie als Beschluss, Auftrag oder Umsetzung.

Strikt nur gesichertes Wissen: stütze dich auf die vorgelegten Beschlüsse und allgemein bekannte, unstrittige Fakten über Oldenburg. Wenn du etwas nicht sicher weißt, lass es weg — KEINE Spekulation, keine erfundenen Zahlen, Jahre oder Adressen. Neutral, ohne Wertung. Beginne direkt mit der Sache (kein „Diese Seite…", kein „X ist ein Thema…")."""


def describe(name: str, kind: str, decisions: list[dict], model: str = MODEL) -> str | None:
    """A short, grounded description of an entity for its Themen page. Strictly based on
    the decisions + safe general knowledge (the prompt forbids speculation). Returns
    None on failure so the caller can skip it."""
    lines = []
    for d in decisions[:40]:
        t = (d.get("title") or "").strip()
        s = " ".join((d.get("summary") or "").split())[:160]
        dt = (d.get("session_date") or "")[:10]
        # Das Ergebnis je Zeile (outcome_note, wie Kurzfassung und Einzeiler):
        # Ohne es las das Modell abgelehnte Anträge als Beschlüsse — bei den
        # 20 Themen des dev-Abzugs, deren Beschlüsse alle scheiterten, nannten
        # 11–12 Beschreibungen keine Ablehnung oder erzählten von einem
        # Beschluss (23.09.2026, eval/run_ergebnis_texte.py --textart themen).
        # Der Einzeiler `s` kann aus der Zeit davor stammen und selbst falsch sein.
        ergebnis = _ERGEBNIS_ZEILE.get(str(d.get("outcome") or ""), "Ergebnis unbekannt")
        lines.append(f"- {dt} [{ergebnis}]: {t}{' — ' + s if s else ''}")
    user = (f"Thema: „{name}“ ({_KIND_DE.get(kind, kind)})\n\n"
            f"Beschlüsse des Stadtrats zu diesem Thema (neueste zuerst):\n" + "\n".join(lines))
    extra: dict = {"extra_body": {"reasoning": {"enabled": False}}} if "deepseek" in model else {}
    try:
        resp = llm.chat_complete(
            model=model, _feature="entity_description", temperature=0.3, max_tokens=400,
            messages=[{"role": "system", "content": _DESCRIBE_SYSTEM},
                      {"role": "user", "content": user}],
            _tarif="flex", _geduld=True, _ersatz=llm.ersatz_fuer(model), **extra,
        )
        return " ".join((resp.choices[0].message.content or "").split()).strip() or None
    except Exception:  # noqa: BLE001
        logger.warning("describe failed for %s", name, exc_info=True)
        return None


def extract_batch(decisions: list[dict], model: str = MODEL):
    """One LLM call over a batch → ``(results_by_id, usage)`` with
    id -> ``[{"name", "kind"}]``. Retries once; raises if nothing usable."""
    user = f"BESCHLÜSSE:\n{_render(decisions)}"
    extra: dict = {"extra_body": {"reasoning": {"enabled": False}}} if "deepseek" in model else {}
    valid_ids = {d["id"] for d in decisions}
    last_err: Exception = ValueError("no response")
    for _ in range(2):
        resp = llm.chat_complete(
            model=model, _feature="entity_ner", temperature=0, response_format={"type": "json_object"},
            max_tokens=4000,
            messages=[{"role": "system", "content": _NER_SYSTEM},
                      {"role": "user", "content": user}],
            _tarif="flex", _geduld=True, _ersatz=llm.ersatz_fuer(model), **extra,
        )
        content = _strip_fences(resp.choices[0].message.content or "")
        if not content:
            last_err = ValueError("empty LLM response")
            continue
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            last_err = exc
            continue
        out: dict[int, list] = {}
        for r in data.get("results", []):
            try:
                rid = int(r["id"])
            except (KeyError, TypeError, ValueError):
                continue
            if rid not in valid_ids:
                continue
            ents = []
            for e in (r.get("entities") or [])[:4]:
                name = (e.get("name") or "").strip()
                kind = e.get("kind") if e.get("kind") in KINDS else "project"
                if len(name) >= 3 and slug(name):
                    ents.append({"name": name, "kind": kind})
            out[rid] = ents
        if out:
            return out, resp.usage
        last_err = ValueError("no valid results")
    raise last_err
