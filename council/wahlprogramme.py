"""Die Wahlprogramme zur Ratswahl 2026 als Lesestoff: je Liste Abschnitte mit
Seitenzahl, dazu Sitze und Quelle.

Die Texte liegen im Repo (``kommunalwahl/programme/<slug>.txt``, ausgewertet
für den Wahlprogramm-Vergleich, Belegkette in ``quellen/manifest.json``). Hier
wird nur gelesen und geschnitten — für „Was die Wahlprogramme dazu sagen" auf
der Punkt-Seite (``council/programm_bezug.py``).

Gezeigt werden nur Listen, die im Rat sitzen UND ein Programm haben: Wer nicht
abstimmt, dessen Programm ordnet keinen Tagesordnungspunkt ein.
"""
from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

WURZEL = Path(__file__).resolve().parent.parent / "kommunalwahl"
#: Ziel-Länge eines Abschnitts: lang genug für eine Forderung samt Begründung,
#: kurz genug, dass fünf je Liste in einen Prompt passen.
ABSCHNITT_ZEICHEN = 800
_SEITE = re.compile(r"=+ \[Seite (\d+)\] =+")
_SATZENDE = re.compile(r"(?<=[.!?:;])\s+")


@lru_cache(maxsize=1)
def lists() -> tuple[dict, ...]:
    """Die Listen im Rat mit Programm, nach Sitzen: ``slug``, ``label``,
    ``seats``, ``title`` und ``url`` des Programms, ``paged`` (hat Seitenzahlen)."""
    wahl = json.loads((WURZEL / "referenz-2026" / "ratswahl-2026.json").read_text())
    quellen = {p["slug"]: p for p in json.loads((WURZEL / "quellen" / "manifest.json").read_text())["programme"]}
    sitze: dict[str, int] = {}
    for s in wahl["sitzverteilung"]:
        sitze[s["party"]] = sitze.get(s["party"], 0) + 1
    aus = []
    for p in wahl["parteien"]:
        q = quellen.get(p["slug"])
        if not sitze.get(p["label"]) or not q or not (WURZEL / "programme" / f"{p['slug']}.txt").exists():
            continue
        aus.append({"slug": p["slug"], "label": p["label"], "seats": sitze[p["label"]],
                    "title": q.get("titel") or f"Wahlprogramm {p['label']}", "url": q.get("url"),
                    "paged": q.get("format") == "pdf"})
    aus.sort(key=lambda x: (-x["seats"], x["label"]))
    return tuple(aus)


def _absaetze(text: str) -> list[str]:
    """Absätze eines Seitentexts — ohne Navigationsreste einer Webseite
    („Facebook", „Seite auswählen") und ohne Zeilen eines Inhaltsverzeichnisses."""
    aus = []
    for roh in re.split(r"\n\s*\n", text):
        a = re.sub(r"\s+", " ", roh).strip()
        if not a or re.search(r"\.{6,}", a):
            continue
        if len(a) < 30 and not re.search(r"[.!?:]$", a):
            continue
        aus.append(a)
    return aus


def _schneiden(absaetze: list[str]) -> list[str]:
    """Absätze zu Abschnitten von etwa ``ABSCHNITT_ZEICHEN`` fügen; ein
    überlanger Absatz wird an Satzenden geteilt. Es geht kein Text verloren —
    ein Zitat muss sich später wörtlich wiederfinden lassen."""
    stuecke: list[str] = []
    for a in absaetze:
        if len(a) <= ABSCHNITT_ZEICHEN * 1.5:
            stuecke.append(a)
            continue
        puffer = ""
        for satz in _SATZENDE.split(a):
            if puffer and len(puffer) + len(satz) > ABSCHNITT_ZEICHEN:
                stuecke.append(puffer)
                puffer = satz
            else:
                puffer = f"{puffer} {satz}".strip()
        if puffer:
            stuecke.append(puffer)
    aus: list[str] = []
    puffer = ""
    for s in stuecke:
        if puffer and len(puffer) + len(s) > ABSCHNITT_ZEICHEN:
            aus.append(puffer)
            puffer = s
        else:
            puffer = f"{puffer} {s}".strip()
    if puffer:
        aus.append(puffer)
    return [a for a in aus if len(a) >= 80]


@lru_cache(maxsize=32)
def passages(slug: str) -> tuple[dict, ...]:
    """Die Abschnitte eines Programms: ``idx``, ``page`` (``None`` bei einer
    Webseite), ``text``."""
    text = (WURZEL / "programme" / f"{slug}.txt").read_text()
    teile = _SEITE.split(text)
    seiten: list[tuple[int | None, str]] = []
    if len(teile) > 1:
        seiten = [(int(teile[i]), teile[i + 1]) for i in range(1, len(teile), 2)]
    else:
        seiten = [(None, text)]
    aus = []
    for seite, inhalt in seiten:
        for stueck in _schneiden(_absaetze(inhalt)):
            aus.append({"idx": len(aus), "page": seite, "text": stueck})
    return tuple(aus)


def text_hash(slug: str) -> str:
    return hashlib.sha256((WURZEL / "programme" / f"{slug}.txt").read_bytes()).hexdigest()[:16]


def norm(text: str | None) -> str:
    """Für den Zitat-Vergleich: Leerraum egal, Groß- und Kleinschreibung egal."""
    return re.sub(r"\s+", " ", text or "").strip().lower()


def find_quote(slug: str, quote: str) -> dict | None:
    """Der Abschnitt, in dem ``quote`` wörtlich steht — oder ``None``."""
    q = norm(quote)
    if len(q) < 20:
        return None
    return next((p for p in passages(slug) if q in norm(p["text"])), None)


# --- Disputes: what the programmes contradict each other on --------------------

Stance = Literal["for", "partly", "against"]

#: Lists whose seat belongs to a group with other lists since 11/2026.
_IN_GRUPPE = frozenset({"buergerbuendnis", "echt-oldenburg"})


def squeeze(text: str) -> str:
    """For checking a quote against a PDF text: letters, digits and signs only.
    The extraction breaks words at line ends ("bezahl- baren") and puts spaces
    into others ("vorhan denen"); neither changes what a programme says."""
    return re.sub(r"[\s\-–­]+", "", text or "").lower()


def page_text(slug: str, page: int | None) -> str:
    """The whole text of one programme page — or of the programme, where it has
    no pages (a website)."""
    teile = _SEITE.split((WURZEL / "programme" / f"{slug}.txt").read_text(encoding="utf-8"))
    if page is None or len(teile) < 2:
        return " ".join(teile)
    return " ".join(teile[i + 1] for i in range(1, len(teile), 2) if int(teile[i]) == page)


@lru_cache(maxsize=1)
def disputes() -> tuple[dict, ...]:
    """The questions the programmes of the council's lists answer differently
    (``kommunalwahl/streitfragen.json``), each position with its list's name,
    the literal passage and the address of the programme. ``silent`` names the
    lists whose programme says nothing explicit about the question; ``decision``
    is what the council has already decided on it (or ``None``).

    Lists that joined a group in the council (Bürger Bündnis and Echt Oldenburg
    in "Zukunft Oldenburg") are left out on both sides: their programme is not
    that of the group."""
    bekannt = {p["slug"]: p for p in lists() if p["slug"] not in _IN_GRUPPE}
    fragen = json.loads((WURZEL / "streitfragen.json").read_text(encoding="utf-8"))["fragen"]
    aus = []
    for f in fragen:
        positionen = []
        for p in f["positions"]:
            liste = bekannt.get(p["slug"])
            if liste is None:
                continue
            url = liste["url"]
            if url and p["page"] and liste["paged"]:
                url = f"{url}#page={p['page']}"
            positionen.append({"slug": p["slug"], "label": liste["label"], "stance": p["stance"],
                               "quote": p["quote"], "page": p["page"], "program_url": url})
        reihe = list(bekannt)   # by seats, like every list of the factions
        positionen.sort(key=lambda p: reihe.index(p["slug"]))
        sagen = {p["slug"] for p in positionen}
        aus.append({"key": f["key"], "question": f["question"], "decision": f.get("decision"),
                    "positions": positionen,
                    "silent": [p["label"] for s, p in bekannt.items() if s not in sagen]})
    return tuple(aus)
