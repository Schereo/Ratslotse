"""Der Bericht der Gründlichen Recherche aus Bausteinen.

Ein Planer liest Frage und Unterlagen und entscheidet, WIE die Antwort
aussehen soll: welche Bausteine aus dem Baukasten (:data:`COMPONENTS`), in
welcher Reihenfolge, mit welchen Belegen. Danach wird jeder Baustein einzeln
geschrieben, alle gleichzeitig, und zwar als Daten, nicht als Fließtext. Aus
den Daten entsteht der Markdown-Text, den App, Mail, Gespräch und Richter
lesen. Ein Client, der einen Baustein darstellen kann (eine Zeitleiste, eine
Kennzahl), nimmt stattdessen die Daten.

Warum: Bis 12/2026 bekam jede Frage dieselbe Form — Überblick, dann
Beschlusslage · Kosten · Debatte · Wie es weitergeht, 400 bis 800 Wörter.
Nur 6 der 23 Gold-Fragen sind aber „Wie ist der Stand?"-Fragen. Eine
Ja/Nein- oder Zahlenfrage ging in dieser Form unter, eine Sitzungsfrage
wurde nach Themen statt nach Tagesordnungspunkten erzählt.

Ein neuer Baustein ist ein Eintrag in :data:`COMPONENTS`: wann der Planer ihn
nimmt, welche Daten er trägt und wie er als Markdown aussieht. Der Planer
bekommt den Baukasten aus dieser Liste, ein neuer Eintrag steht ihm also
sofort zur Wahl. Soll er besonders aussehen, kommt eine Komponente im
Frontend dazu; bis dahin zeigt jeder Client die Markdown-Fassung.
"""
from __future__ import annotations

import json
import logging
import os
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from council import qa
from kern import llm, prompts

_log = logging.getLogger(__name__)

#: Das Modell von Planer und Bausteinen; leer = das Modell des Berichts.
MODEL = os.environ.get("COUNCIL_DEEP_PLAN_MODEL", "").strip()
#: So viele Bausteine höchstens — ein Bericht, kein Dossier.
MAX_BLOCKS = 8


# --------------------------------------------------------------------------- #
# Der Baukasten
# --------------------------------------------------------------------------- #

def _s(wert: Any, limit: int = 1200) -> str:
    """Ein Feld aus der Modellantwort als bereinigter Text."""
    if wert is None:
        return ""
    if isinstance(wert, list):
        wert = " ".join(_s(w, limit) for w in wert)
    return " ".join(str(wert).split())[:limit]


def _beleg(wert: Any, zeile: str = "") -> str:
    """Der Beleg hinter einer Zeile: ``[123]`` bleibt, alles andere in Klammern —
    außer die Zeile nennt ihre Quelle schon („Laut Protokoll …“)."""
    text = _s(wert, 200)
    if not text:
        return ""
    if re.fullmatch(r"\d{2,7}", text):
        text = f"[{text}]"
    if re.fullmatch(r"(\[(?:\d+|A\d+)\][ ,]*)+", text):
        # Was die Zeile schon zitiert, steht nicht noch einmal dahinter.
        fehlt = [m for m in re.findall(r"\[(?:\d+|A\d+)\]", text) if m not in zeile]
        return (" " + " ".join(fehlt)) if fehlt else ""
    if "laut " in zeile.lower():
        return ""
    return f" ({text})"


def _zeilen(daten: dict, feld: str) -> list[dict]:
    rows = daten.get(feld)
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def _kopf(titel: str) -> str:
    return f"## {titel}\n" if titel else ""


def _md_text(titel: str, daten: dict) -> str:
    return _kopf(titel) + _s(daten.get("text"), 6000)


def _md_verdict(titel: str, daten: dict) -> str:
    label = {"ja": "Ja.", "nein": "Nein.", "teilweise": "Teilweise.",
             "offen": "Noch offen."}.get(_s(daten.get("urteil")).lower(), "")
    text = _s(daten.get("text"), 1500)
    return f"**{label}** {text}".strip() if label else text


def _md_figures(titel: str, daten: dict) -> str:
    out = []
    for z in _zeilen(daten, "zahlen"):
        stand = _s(z.get("stand"), 60)
        out.append(f"- **{_s(z.get('wert'), 80)}** — {_s(z.get('was'), 300)}"
                   + (f" (Stand {stand})" if stand else "") + _beleg(z.get("beleg")))
    return _kopf(titel) + "\n".join(out)


def _md_timeline(titel: str, daten: dict) -> str:
    out = [f"- **{_s(z.get('datum'), 40)}** — {_s(z.get('text'), 600)}{_beleg(z.get('beleg'), _s(z.get('text')))}"
           for z in _zeilen(daten, "stationen")]
    return _kopf(titel) + "\n".join(out)


def _md_agenda(titel: str, daten: dict) -> str:
    out = []
    for z in _zeilen(daten, "punkte"):
        ergebnis = _s(z.get("ergebnis"), 60)
        out.append(f"- **{_s(z.get('titel'), 200)}**" + (f" — {ergebnis}" if ergebnis else "")
                   + f": {_s(z.get('text'), 600)}{_beleg(z.get('beleg'), _s(z.get('text')))}")
    return _kopf(titel) + "\n".join(out)


def _md_positions(titel: str, daten: dict) -> str:
    out = []
    for z in _zeilen(daten, "positionen"):
        haltung = _s(z.get("haltung"), 40)
        out.append(f"- **{_s(z.get('wer'), 80)}**" + (f" ({haltung})" if haltung else "")
                   + f": {_s(z.get('text'), 600)}{_beleg(z.get('beleg'), _s(z.get('text')))}")
    return _kopf(titel) + "\n".join(out)


def _md_quotes(titel: str, daten: dict) -> str:
    out = []
    for z in _zeilen(daten, "zitate"):
        wer = ", ".join(t for t in (_s(z.get("wer"), 80), _s(z.get("datum"), 40)) if t)
        out.append(f"> „{_s(z.get('zitat'), 600)}“\n> — {wer}{_beleg(z.get('beleg'))}")
    return _kopf(titel) + "\n\n".join(out)


def _md_table(titel: str, daten: dict) -> str:
    spalten = [_s(c, 60) for c in daten.get("spalten") or [] if _s(c, 60)]
    zeilen = [r for r in daten.get("zeilen") or [] if isinstance(r, list)]
    if not spalten or not zeilen:
        return ""
    zelle = lambda w: _s(w, 120).replace("|", "/")  # noqa: E731
    out = ["| " + " | ".join(spalten) + " |", "|" + "---|" * len(spalten)]
    out += ["| " + " | ".join(zelle(r[i]) if i < len(r) else "" for i in range(len(spalten))) + " |"
            for r in zeilen]
    beleg = _beleg(daten.get("beleg"))
    return _kopf(titel) + "\n".join(out) + (f"\n\nQuelle:{beleg}" if beleg else "")


def _md_steps(titel: str, daten: dict) -> str:
    out = []
    for z in _zeilen(daten, "punkte"):
        datum = _s(z.get("datum"), 40)
        out.append("- " + (f"**{datum}** — " if datum else "") + _s(z.get("text"), 500)
                   + _beleg(z.get("beleg"), _s(z.get("text"))))
    return _kopf(titel or "Wie es weitergeht") + "\n".join(out)


@dataclass(frozen=True)
class Component:
    key: str
    #: Wann der Planer ihn nimmt — steht so im Baukasten seines Prompts.
    use: str
    #: Die Form der Daten als JSON-Skizze — steht so im Prompt des Schreibers.
    data: str
    #: Die Markdown-Fassung: (Titel, Daten) → Text.
    render: Callable[[str, dict], str]
    #: Braucht eine Überschrift (alles außer der Antwort ganz oben).
    titled: bool = True


COMPONENTS: dict[str, Component] = {c.key: c for c in (
    Component("answer", "Die direkte Antwort auf die Frage in ein bis drei Sätzen.",
              '{"text": "1–3 Sätze, Kernantwort zuerst, mit Belegen"}', _md_text, titled=False),
    Component("verdict", "Ja/Nein-Frage: das Urteil vorneweg, mit einem Satz Begründung.",
              '{"urteil": "ja" | "nein" | "teilweise" | "offen", "text": "ein Satz Begründung mit Beleg"}',
              _md_verdict, titled=False),
    Component("figures", "Ein bis vier Kennzahlen, die die Frage beantworten (Betrag, Hebesatz, "
              "Anzahl, Fläche) — jede mit Stand und Beleg.",
              '{"zahlen": [{"wert": "57,3 Mio. €", "was": "wofür die Zahl steht", '
              '"stand": "Monat/Jahr", "beleg": "[id] oder Quelle"}]}', _md_figures),
    Component("timeline", "Ein Verlauf über die Zeit: Stationen mit Datum, älteste zuerst.",
              '{"stationen": [{"datum": "TT.MM.JJJJ", "text": "was geschah", "beleg": "[id] oder Quelle"}]}',
              _md_timeline),
    Component("agenda", "Eine Sitzung: was zu jedem Tagesordnungspunkt entschieden wurde.",
              '{"punkte": [{"titel": "Tagesordnungspunkt", "ergebnis": "beschlossen | abgelehnt | '
              'vertagt | zur Kenntnis genommen | …", "text": "worum es ging, ein Satz", "beleg": "[id]"}]}',
              _md_agenda),
    Component("positions", "Wer wo steht: Fraktionen, Gruppen oder Personen mit ihrer Haltung "
              "und ihrem wichtigsten Argument.",
              '{"positionen": [{"wer": "Fraktion oder Person", "haltung": "dafür | dagegen | '
              'gespalten | offen | gewandelt", "text": "Kernargument", "beleg": "[id] oder Quelle"}]}',
              _md_positions),
    Component("quotes", "Wörtliche Aussagen aus Wortbeiträgen, wenn der Wortlaut zählt.",
              '{"zitate": [{"wer": "Name (Fraktion)", "datum": "TT.MM.JJJJ", "zitat": "wörtlich '
              'aus dem Wortbeitrag", "beleg": "Quelle"}]}', _md_quotes),
    Component("table", "Werte zum Vergleichen in Zeilen und Spalten (Jahre, Varianten, Plan und Ist).",
              '{"spalten": ["…", "…"], "zeilen": [["…", "…"]], "beleg": "[id] oder Quelle"}', _md_table),
    Component("section", "Ein Abschnitt Fließtext oder Liste zu einem Aspekt, der in keinen "
              "anderen Baustein passt.",
              '{"text": "Markdown: Absätze und Spiegelstriche, keine Überschriften"}', _md_text),
    Component("next_steps", "Was als Nächstes ansteht oder noch offen ist, mit Datum, wo eins bekannt ist.",
              '{"punkte": [{"datum": "TT.MM.JJJJ oder leer", "text": "was ansteht", "beleg": "[id] oder Quelle"}]}',
              _md_steps),
    Component("gap", "Was die Unterlagen zu einem naheliegenden Aspekt der Frage NICHT hergeben.",
              '{"text": "ein bis zwei Sätze, was fehlt"}', _md_text),
)}

#: Was zuerst stehen darf: die Antwort auf die Frage.
FIRST = ("answer", "verdict")


def toolbox() -> str:
    """Der Baukasten, wie ihn der Planer liest."""
    return "\n".join(f"- `{c.key}`: {c.use}" for c in COMPONENTS.values())


# --------------------------------------------------------------------------- #
# Planen und Schreiben
# --------------------------------------------------------------------------- #

@dataclass
class Result:
    plan: dict
    blocks: list[dict]
    markdown: str
    #: Wie viele der geplanten Beschluss-Belege im Text stehen (``[id]``).
    cited: int = 0
    planned: int = 0
    errors: list[str] = field(default_factory=list)


def _json(text: str) -> dict:
    data = json.loads(qa._strip_fences(text or ""))
    return data if isinstance(data, dict) else {}


def clean_plan(raw: dict) -> dict:
    """Den Plan des Modells in eine Form bringen, die nicht bricht.

    Unbekannte Bausteine fallen weg, die Zahl ist gedeckelt, und ganz oben
    steht immer eine Antwort — fehlt sie, kommt ``answer`` davor.
    """
    blocks = []
    for b in raw.get("bausteine") or []:
        if not isinstance(b, dict) or b.get("typ") not in COMPONENTS:
            continue
        roh = b.get("belege")
        belege: list = roh if isinstance(roh, list) else []
        blocks.append({"typ": b["typ"],
                       "titel": _s(b.get("titel"), 120) if COMPONENTS[b["typ"]].titled else "",
                       "auftrag": _s(b.get("auftrag"), 600),
                       "belege": [_s(x, 120) for x in belege if _s(x, 120)][:30]})
    if blocks and blocks[0]["typ"] not in FIRST:
        blocks.insert(0, {"typ": "answer", "titel": "", "auftrag": "Beantworte die Frage direkt.",
                          "belege": []})
    # Nur EINE Antwort oben: eine zweite wäre eine Wiederholung.
    blocks = [b for i, b in enumerate(blocks) if i == 0 or b["typ"] not in FIRST]
    return {"form": _s(raw.get("form"), 60), "warum": _s(raw.get("warum"), 300),
            "bausteine": blocks[:MAX_BLOCKS]}


def _plan_text(plan: dict) -> str:
    """Der Plan, wie ihn jeder Baustein-Schreiber liest."""
    return "\n".join(f"{i}. `{b['typ']}`" + (f" „{b['titel']}“" if b["titel"] else "")
                     + f": {b['auftrag']}" for i, b in enumerate(plan["bausteine"], 1))


def _call(model: str, feature: str, prompt: str, max_tokens: int) -> dict:
    if feature == "deep_plan":
        resp = llm.chat_complete(model=model, _feature="deep_plan", temperature=0.2,
                                 max_tokens=max_tokens, timeout=qa.DEEP_FRIST_S,
                                 response_format={"type": "json_object"},
                                 messages=[{"role": "user", "content": prompt}],
                                 **llm.web_denk_extra(model, "deep_plan"))
    else:
        resp = llm.chat_complete(model=model, _feature="deep_block", temperature=0.2,
                                 max_tokens=max_tokens, timeout=qa.DEEP_FRIST_S,
                                 response_format={"type": "json_object"},
                                 messages=[{"role": "user", "content": prompt}],
                                 **llm.web_denk_extra(model, "deep_block"))
    return _json(resp.choices[0].message.content or "")


def plan(question: str, material: dict[str, str], model: str) -> dict:
    """Die Form des Berichts — oder ``{}``, wenn kein brauchbarer Plan entstand."""
    prompt = prompts.render("deep_plan", question=question.strip()[:300], heute=qa._heute(),
                            baukasten=toolbox(), **material)
    try:
        p = clean_plan(_call(model, "deep_plan", prompt, 2500))
    except Exception:  # noqa: BLE001 — ohne Plan schreibt der Bericht wie bisher
        _log.warning("deep: Planung scheiterte", exc_info=True)
        return {}
    return p if p["bausteine"] else {}


def write_block(question: str, material: dict[str, str], p: dict, nr: int, model: str) -> dict:
    """Einen Baustein schreiben: ``{"typ", "titel", "daten"}`` — ``daten`` leer, wenn nichts kam."""
    b = p["bausteine"][nr]
    comp = COMPONENTS[b["typ"]]
    prompt = prompts.render(
        "deep_block", question=question.strip()[:300], heute=qa._heute(), plan=_plan_text(p),
        nummer=str(nr + 1), typ=b["typ"], titel=f" „{b['titel']}“" if b["titel"] else "",
        auftrag=b["auftrag"] or "—", belege=", ".join(b["belege"]) or "—",
        zweck=comp.use, daten=comp.data, **material)
    daten = _call(model, "deep_block", prompt, 3000).get("daten")
    return {"typ": b["typ"], "titel": b["titel"], "daten": daten if isinstance(daten, dict) else {}}


def to_markdown(blocks: list[dict]) -> str:
    teile = []
    for b in blocks:
        comp = COMPONENTS.get(b.get("typ") or "")
        if comp is None or not b.get("daten"):
            continue
        text = comp.render(b.get("titel") or "", b["daten"]).strip()
        if text and text != f"## {b.get('titel')}":
            teile.append(text)
    return "\n\n".join(teile)


_ID = re.compile(r"\[(\d{2,7})\]")


def write(question: str, candidates: list[dict], *, model: str | None = None,
          **unterlagen: Any) -> Result | None:
    """Planen, alle Bausteine gleichzeitig schreiben, zusammensetzen.

    ``unterlagen`` sind dieselben Argumente wie bei :func:`qa.deep_bericht_prompt`.
    ``None`` heißt: kein Plan — der Aufrufer schreibt den Bericht wie bisher.
    """
    model = MODEL or model or qa.DEEP_MODEL
    material = qa.deep_unterlagen(question, candidates, **unterlagen)
    p = plan(question, material, model)
    if not p:
        return None
    errors: list[str] = []

    def eins(nr: int) -> dict:
        try:
            return write_block(question, material, p, nr, model)
        except Exception as exc:  # noqa: BLE001 — ein Baustein reißt nicht den Bericht
            _log.warning("deep: Baustein %d (%s) scheiterte", nr + 1, p["bausteine"][nr]["typ"],
                         exc_info=True)
            errors.append(f"{p['bausteine'][nr]['typ']}: {type(exc).__name__}")
            return {"typ": p["bausteine"][nr]["typ"], "titel": p["bausteine"][nr]["titel"], "daten": {}}

    with ThreadPoolExecutor(max_workers=len(p["bausteine"])) as pool:
        blocks = list(pool.map(eins, range(len(p["bausteine"]))))
    markdown = to_markdown(blocks)
    if not markdown:
        return None
    geplant = {m for b in p["bausteine"] for x in b["belege"] for m in _ID.findall(x)}
    return Result(plan=p, blocks=blocks, markdown=markdown,
                  cited=len(geplant & set(_ID.findall(markdown))), planned=len(geplant),
                  errors=errors)
