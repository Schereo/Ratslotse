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

from council import qa, report_facts, report_table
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


def _de(iso: Any) -> str:
    """ISO date → TT.MM.JJJJ (data blocks carry ISO, the text speaks German)."""
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", _s(iso, 10))
    return f"{m.group(3)}.{m.group(2)}.{m.group(1)}" if m else _s(iso, 20)


_STATUS_WORT = {"geplant": "geplant", "laeuft": "läuft", "aussteht": "steht aus",
                "protokoll_aus": "Protokoll steht noch aus", "ohne_ergebnis": "kein Ergebnis verzeichnet"}


def _md_procedure(titel: str, daten: dict) -> str:
    """Filled from the database (``report_facts.procedure``). No ``[id]``: the
    stations' decisions need not be among the report's sources."""
    from council.ergebnisse import ERGEBNIS_WORT
    kopf = " · ".join(t for t in (_s(daten.get("kennung"), 60), _s(daten.get("titel"), 160)) if t)
    if _s(daten.get("amt"), 120):
        kopf += f" — federführend: {_s(daten.get('amt'), 120)}"
    out = [kopf] if kopf else []
    for z in _zeilen(daten, "stationen"):
        datum = _de(z.get("datum"))
        wer = _s(z.get("schritt"), 120)
        if z.get("gremium") and z.get("gremium") != z.get("schritt"):
            wer += f" ({_s(z.get('gremium'), 120)})"
        if z.get("ergebnis"):
            stand = ERGEBNIS_WORT.get(_s(z.get("ergebnis")), "erledigt")
            if _s(z.get("abstimmung")):
                stand += f", {_s(z.get('abstimmung'))}"
        elif z.get("status") == "erledigt":
            stand = "erledigt"
        elif z.get("status") == "laeuft":
            stand = ""
        else:
            stand = _STATUS_WORT.get(_s(z.get("status")), "")
        if z.get("oeffentlich") is False:
            stand += " (nicht öffentlich)"
        if z.get("fenster_von") and z.get("fenster_bis"):
            stand += (f"; öffentliche Beteiligung vom {_de(z['fenster_von'])} bis {_de(z['fenster_bis'])}"
                      + (" (läuft)" if z.get("status") == "laeuft" else ""))
        out.append("- " + (f"**{datum}** — " if datum else "") + wer + (f": {stand.lstrip('; ')}" if stand else ""))
    return _kopf(titel or "Verfahrensstand") + "\n".join(out)


def _md_vote(titel: str, daten: dict) -> str:
    from council.ergebnisse import ERGEBNIS_WORT
    teile = [ERGEBNIS_WORT.get(_s(daten.get("ergebnis")), "")]
    teile += [_s(daten.get("abstimmung"))] + [_s(z) for z in daten.get("zaehlung") or []]
    satz = ", ".join(t for t in teile if t)
    wo = ", ".join(t for t in (_s(daten.get("gremium"), 120), _de(daten.get("datum"))) if t)
    out = [f"**{_s(daten.get('titel'), 300)}**" + (f" ({wo})" if wo else "") + f": {satz}"
           + _beleg(daten.get("beleg"))]
    if daten.get("antrag_von"):
        out.append(f"Antrag von: {', '.join(_s(a, 80) for a in daten['antrag_von'])}")
    for z in _zeilen(daten, "teilabstimmungen"):
        erg = ", ".join(t for t in (ERGEBNIS_WORT.get(_s(z.get("ergebnis")), ""), _s(z.get("abstimmung"))) if t)
        out.append(f"- {_s(z.get('titel'), 200)}" + (f": {erg}" if erg else ""))
    return _kopf(titel or "Abstimmung") + "\n".join(out)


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
    #: Length cap the writer gets — keeps the report short (Tim, 03.12.2026:
    #: "kurze Sätze, nicht so extrem lang").
    budget: str = "so kurz wie möglich"


COMPONENTS: dict[str, Component] = {c.key: c for c in (
    Component("answer", "Die direkte Antwort auf die Frage in ein bis drei Sätzen.",
              '{"text": "1–3 Sätze, Kernantwort zuerst, mit Belegen"}', _md_text, titled=False, budget="höchstens 3 kurze Sätze"),
    Component("verdict", "Ja/Nein-Frage: das Urteil vorneweg, mit einem Satz Begründung. "
              "`offen` nur, wenn eine Entscheidung noch aussteht; wurde nichts beschlossen, "
              "heißt das Urteil `nein`.",
              '{"urteil": "ja" | "nein" | "teilweise" | "offen", "text": "ein Satz Begründung mit Beleg"}',
              _md_verdict, titled=False, budget="ein kurzer Satz"),
    Component("figures", "Ein bis vier Kennzahlen, die die Frage beantworten (Betrag, Hebesatz, "
              "Anzahl, Fläche) — jede mit Stand und Beleg.",
              '{"zahlen": [{"wert": "57,3 Mio. €", "was": "wofür die Zahl steht", '
              '"stand": "Monat/Jahr", "beleg": "[id] oder Quelle"}]}', _md_figures,
              budget="höchstens 4 Zahlen, je Erklärung höchstens 8 Wörter"),
    Component("timeline", "Ein Verlauf über die Zeit: Stationen mit Datum, älteste zuerst.",
              '{"stationen": [{"datum": "TT.MM.JJJJ", "text": "was geschah", "beleg": "[id] oder Quelle"}]}',
              _md_timeline, budget="höchstens 8 Stationen, je ein kurzer Satz"),
    Component("agenda", "Eine Sitzung: was zu jedem Tagesordnungspunkt entschieden wurde.",
              '{"punkte": [{"titel": "Tagesordnungspunkt", "ergebnis": "beschlossen | abgelehnt | '
              'vertagt | zur Kenntnis genommen | …", "text": "worum es ging, ein Satz", "beleg": "[id]"}]}',
              _md_agenda, budget="je Tagesordnungspunkt ein kurzer Satz"),
    Component("positions", "Wer wo steht: Fraktionen, Gruppen oder Personen mit ihrer Haltung "
              "und ihrem wichtigsten Argument.",
              '{"positionen": [{"wer": "Fraktion oder Person", "haltung": "dafür | dagegen | '
              'gespalten | offen | gewandelt", "text": "Kernargument", "beleg": "[id] oder Quelle"}]}',
              _md_positions, budget="höchstens 6 Einträge, je ein kurzer Satz"),
    # The next two fill themselves from the database (council/report_facts.py):
    # the model names only the decision, so dates, results and votes cannot be
    # invented or mixed up.
    Component("procedure", "Wo ein Vorhaben im Verfahren steht: jede Beratung einer Vorlage "
              "(Ausschuss, Verwaltungsausschuss, Rat) mit Ergebnis und den geplanten Terminen — "
              "bei einem Bebauungsplan die Verfahrensschritte bis zum Inkrafttreten. Füllt sich "
              "aus der Datenbank: nenne nur einen Beschluss zur Vorlage oder zum Plan.",
              '{"beleg": "[id] eines Beschlusses zur Vorlage oder zum Bebauungsplan", '
              '"vorlage": "Vorlagennummer wie 26/0844, nur wenn es noch keinen Beschluss gibt"}', _md_procedure,
              budget="nur der Beleg, sonst nichts"),
    Component("vote", "Wie über einen Beschluss abgestimmt wurde — Ergebnis, einstimmig oder "
              "mehrheitlich, Gegenstimmen, Enthaltungen, Änderungsanträge —, wenn die Abstimmung "
              "zur Frage gehört. Füllt sich aus der Datenbank: nenne nur den Beschluss.",
              '{"beleg": "[id] des Beschlusses"}', _md_vote, budget="nur der Beleg, sonst nichts"),
    Component("table", "Werte zum Vergleichen in Zeilen und Spalten (Jahre, Varianten, Plan und Ist).",
              '{"spalten": ["…", "…"], "zeilen": [["…", "…"]], "beleg": "[id] oder Quelle"}', _md_table,
              budget="höchstens 8 Zeilen"),
    Component("section", "Ein Abschnitt Fließtext oder Liste zu einem Aspekt, der in keinen "
              "anderen Baustein passt.",
              '{"text": "Markdown: Absätze und Spiegelstriche, keine Überschriften"}', _md_text,
              budget="höchstens 80 Wörter"),
    Component("next_steps", "Was als Nächstes ansteht oder noch offen ist, mit Datum, wo eins bekannt "
              "ist — nicht für eine Vorlage, deren Termine schon `procedure` zeigt.",
              '{"punkte": [{"datum": "TT.MM.JJJJ oder leer", "text": "was ansteht", "beleg": "[id] oder Quelle"}]}',
              _md_steps, budget="höchstens 4 Punkte, je ein kurzer Satz"),
    Component("gap", "Was du zu einem naheliegenden Aspekt der Frage NICHT gefunden hast.",
              '{"text": "ein Satz in der Ich-Form: „… habe ich nicht gefunden“"}', _md_text,
              budget="ein Satz"),
)}

#: Was zuerst stehen darf: die Antwort auf die Frage.
FIRST = ("answer", "verdict")


def toolbox(full: bool = False) -> str:
    """Der Baukasten, wie ihn der Planer liest — ``full`` mit Datenform und
    Umfang, für den Einzelaufruf, der plant und schreibt."""
    if not full:
        return "\n".join(f"- `{c.key}`: {c.use}" for c in COMPONENTS.values())
    return "\n".join(f"- `{c.key}`: {c.use} Umfang: {c.budget}.\n  daten: {c.data}"
                     for c in COMPONENTS.values())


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


def _thinking(model: str, feature: str, effort: str | None) -> dict:
    """Reasoning setting: an explicit ``effort`` (measurement variants) wins
    over the measured default in ``llm.WEB_DENKAUFWAND``."""
    if effort:
        return {"extra_body": {"reasoning": {"effort": effort}}}
    return llm.web_denk_extra(model, feature)


def _call(model: str, feature: str, prompt: str, max_tokens: int,
          effort: str | None = None) -> dict:
    # One branch per feature: the cost guard wants the `_feature` name literally.
    messages = [{"role": "user", "content": prompt}]
    if feature == "deep_plan":
        resp = llm.chat_complete(model=model, _feature="deep_plan", temperature=0.2,
                                 max_tokens=max_tokens, timeout=qa.DEEP_FRIST_S,
                                 response_format={"type": "json_object"}, messages=messages,
                                 **_thinking(model, feature, effort))
    elif feature == "deep_oneshot":
        resp = llm.chat_complete(model=model, _feature="deep_oneshot", temperature=0.2,
                                 max_tokens=max_tokens, timeout=qa.DEEP_FRIST_S,
                                 response_format={"type": "json_object"}, messages=messages,
                                 **_thinking(model, feature, effort))
    else:
        resp = llm.chat_complete(model=model, _feature="deep_block", temperature=0.2,
                                 max_tokens=max_tokens, timeout=qa.DEEP_FRIST_S,
                                 response_format={"type": "json_object"}, messages=messages,
                                 **_thinking(model, feature, effort))
    return _json(resp.choices[0].message.content or "")


def plan(question: str, material: dict[str, str], model: str, effort: str | None = None) -> dict:
    """Die Form des Berichts — oder ``{}``, wenn kein brauchbarer Plan entstand."""
    prompt = prompts.render("deep_plan", question=question.strip()[:300], heute=qa._heute(),
                            baukasten=toolbox(), **material)
    try:
        p = clean_plan(_call(model, "deep_plan", prompt, 2500, effort))
    except Exception:  # noqa: BLE001 — ohne Plan schreibt der Bericht wie bisher
        _log.warning("deep: Planung scheiterte", exc_info=True)
        return {}
    return p if p["bausteine"] else {}


def write_block(question: str, material: dict[str, str], p: dict, nr: int, model: str,
                effort: str | None = None) -> dict:
    """Einen Baustein schreiben: ``{"typ", "titel", "daten"}`` — ``daten`` leer, wenn nichts kam."""
    b = p["bausteine"][nr]
    comp = COMPONENTS[b["typ"]]
    prompt = prompts.render(
        "deep_block", question=question.strip()[:300], heute=qa._heute(), plan=_plan_text(p),
        nummer=str(nr + 1), typ=b["typ"], titel=f" „{b['titel']}“" if b["titel"] else "",
        auftrag=b["auftrag"] or "—", belege=", ".join(b["belege"]) or "—",
        zweck=comp.use, daten=comp.data, umfang=comp.budget, **material)
    daten = _call(model, "deep_block", prompt, 3000, effort).get("daten")
    return {"typ": b["typ"], "titel": b["titel"], "daten": daten if isinstance(daten, dict) else {}}


#: Wörter, mit denen ein Begründungssatz das Urteil wiederholt: Das Urteil
#: steht als eigenes Wort vorn („Ja.“); „Ja, der Rat debattierte …“ darunter
#: las sich als „Ja. Ja, der Rat …“ (Recherche Plus, 05.12.2026).
_URTEIL_WORT = {
    "ja": re.compile(r"^\s*ja\b[\s,.:;!–—-]*", re.I),
    "nein": re.compile(r"^\s*nein\b[\s,.:;!–—-]*", re.I),
    "teilweise": re.compile(r"^\s*teilweise\b[\s,.:;!–—-]*", re.I),
    "offen": re.compile(r"^\s*(?:noch\s+)?offen\b[\s,.:;!–—-]*", re.I),
}


def urteil_entdoppeln(blocks: list[dict]) -> None:
    """Beginnt die Begründung eines Urteils mit dem Urteilswort, fällt es dort
    weg, und der Satz beginnt groß. Wirkt auf die Daten, also auf Web, App und
    Markdown-Fassung zugleich."""
    for b in blocks:
        d = b.get("daten") if b.get("typ") == "verdict" else None
        if not isinstance(d, dict) or not isinstance(d.get("text"), str):
            continue
        muster = _URTEIL_WORT.get(str(d.get("urteil") or "").strip().lower())
        rest = muster.sub("", d["text"], count=1) if muster else d["text"]
        if rest != d["text"]:
            d["text"] = rest[:1].upper() + rest[1:]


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


def procedures_block(procs: list[dict]) -> str:
    """The Verfahrensstand from the database as material: what the
    ``procedure`` block will show, so the text neither contradicts it nor
    reports it as missing (measured 04.12.2026: a running participation for
    plan 847 came out as „nicht dokumentiert“ right under the block showing it)."""
    if not procs:
        return ""
    teile = [_md_procedure("", p).removeprefix("## Verfahrensstand\n") for p in procs]
    return ("\nVERFAHRENSSTAND AUS DER DATENBANK (gilt; der Baustein `procedure` zeigt ihn — "
            "nicht als fehlend melden, nicht mit [id]):\n" + "\n\n".join(teile) + "\n")


def write(question: str, candidates: list[dict], *, model: str | None = None,
          effort: str | None = None, oneshot: bool = False, block_model: str | None = None,
          conn: Any = None, **unterlagen: Any) -> Result | None:
    """Planen, alle Bausteine gleichzeitig schreiben, zusammensetzen.

    ``unterlagen`` sind dieselben Argumente wie bei :func:`qa.deep_bericht_prompt`.
    ``None`` heißt: kein Plan — der Aufrufer schreibt den Bericht wie bisher.
    ``oneshot``: plan and write in ONE call (:func:`write_oneshot`) instead of
    a planner plus one call per block. ``effort`` overrides the reasoning
    effort (measurement variants). ``block_model``: a different (cheaper)
    model for the blocks — a large model plans, a small one fills in; the
    blocks then keep their measured default effort.
    """
    model = MODEL or model or qa.DEEP_MODEL
    material = qa.deep_unterlagen(question, candidates, **unterlagen)
    if conn is not None:
        material["planungen"] += procedures_block(report_facts.procedures_for(conn, candidates))
    if oneshot:
        return write_oneshot(question, material, model, effort, conn=conn)
    p = plan(question, material, model, effort)
    if not p:
        return None
    errors: list[str] = []

    def eins(nr: int) -> dict:
        try:
            return write_block(question, material, p, nr, block_model or model,
                               None if block_model else effort)
        except Exception as exc:  # noqa: BLE001 — ein Baustein reißt nicht den Bericht
            _log.warning("deep: Baustein %d (%s) scheiterte", nr + 1, p["bausteine"][nr]["typ"],
                         exc_info=True)
            errors.append(f"{p['bausteine'][nr]['typ']}: {type(exc).__name__}")
            return {"typ": p["bausteine"][nr]["typ"], "titel": p["bausteine"][nr]["titel"], "daten": {}}

    with ThreadPoolExecutor(max_workers=len(p["bausteine"])) as pool:
        blocks = list(pool.map(eins, range(len(p["bausteine"]))))
    urteil_entdoppeln(blocks)
    report_table.enrich(blocks)
    if conn is not None:
        report_facts.fill(blocks, conn)
    markdown = to_markdown(blocks)
    if not markdown:
        return None
    geplant = {m for b in p["bausteine"] for x in b["belege"] for m in _ID.findall(x)}
    return Result(plan=p, blocks=blocks, markdown=markdown,
                  cited=len(geplant & set(_ID.findall(markdown))), planned=len(geplant),
                  errors=errors)


def write_oneshot(question: str, material: dict[str, str], model: str,
                  effort: str | None = None, conn: Any = None) -> Result | None:
    """Plan and write all blocks in a single call.

    The planner-plus-blocks path needs two rounds (plan, then blocks in
    parallel) and sends the material once per block. One call that picks the
    blocks and fills them at the same time is as fast as the old report —
    whether it is as good is what the measurement variant ``einzug`` answers.
    """
    prompt = prompts.render("deep_oneshot", question=question.strip()[:300], heute=qa._heute(),
                            baukasten=toolbox(full=True), **material)
    try:
        raw = _call(model, "deep_oneshot", prompt, 6000, effort)
    except Exception:  # noqa: BLE001 — without an answer the old report is written
        _log.warning("deep: one-shot report failed", exc_info=True)
        return None
    p = clean_plan(raw)
    # clean_plan keeps type and title; the data comes from the same entries.
    roh = [b for b in raw.get("bausteine") or [] if isinstance(b, dict) and b.get("typ") in COMPONENTS]
    daten = {i: b.get("daten") for i, b in enumerate(roh)}
    blocks, j = [], 0
    for b in p["bausteine"]:
        while j < len(roh) and roh[j]["typ"] != b["typ"]:
            j += 1
        d = daten.get(j) if j < len(roh) else None
        j += 1
        blocks.append({"typ": b["typ"], "titel": b["titel"], "daten": d if isinstance(d, dict) else {}})
    urteil_entdoppeln(blocks)
    report_table.enrich(blocks)
    if conn is not None:
        report_facts.fill(blocks, conn)
    markdown = to_markdown(blocks)
    if not markdown:
        return None
    return Result(plan=p, blocks=blocks, markdown=markdown,
                  cited=len(set(_ID.findall(markdown))), planned=0)

