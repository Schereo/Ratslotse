"""Classify council decisions into policy fields (Themenfelder).

One LLM pass over a *batch* of decisions returns, per decision, a single policy
field, free-form tags, a summary and optional search metadata. This is
owner-agnostic (like ``protocols.py``) and forms the foundation for topic filtering,
party-by-topic analysis and goal tracking.
"""
from __future__ import annotations

import json
import logging
import os
import re

from council import outcome_note
from council.kontaktdaten import maskieren
from kern import llm, prompts
from kern.foreign_text import defuse

MODEL = os.environ.get("COUNCIL_TOPIC_MODEL", "deepseek/deepseek-v4-pro")

logger = logging.getLogger("council.topics")

# Closed taxonomy: key -> (German label, description fed to the LLM).
POLICY_FIELDS: dict[str, tuple[str, str]] = {
    "verkehr": ("Verkehr & Mobilität", "Straßen, Radverkehr, ÖPNV, Parken, Brücken, Verkehrsplanung"),
    "klima_umwelt": ("Klima, Umwelt & Energie", "Klimaschutz, Energie, Grünflächen, Natur-/Gewässerschutz, Abfall"),
    "bauen_wohnen": ("Bauen, Stadtentwicklung & Wohnen", "Bebauungspläne, Wohnungsbau, Quartiere, Flächennutzung, Sanierung"),
    "soziales_gesundheit": ("Soziales & Gesundheit", "Pflege, Senioren, Inklusion, Gesundheit, Wohlfahrt, Teilhabe"),
    "bildung": ("Bildung, Kita & Schule", "Schulen, Kitas, Kinderbetreuung, Volkshochschule, Bildungsangebote"),
    "finanzen": ("Finanzen & Haushalt", "Haushalt, Steuern, Gebühren, Förderungen, städtische Beteiligungen, Vergaben"),
    "kultur_sport": ("Kultur, Sport & Freizeit", "Kultur, Museen, Sport, Vereine, Spielplätze, Veranstaltungen, Tourismus"),
    "wirtschaft": ("Wirtschaft & Arbeit", "Wirtschaftsförderung, Gewerbe, Einzelhandel, Märkte, Arbeitsmarkt"),
    "sicherheit_ordnung": ("Sicherheit & Ordnung", "Feuerwehr, Ordnungsamt, Brand-/Katastrophenschutz, öffentliche Sicherheit"),
    "verwaltung_digital": ("Verwaltung, Digitales & Organisation", "Interne Organisation, Personal, IT/Digitalisierung, Satzungen, Gremien, Wahlen"),
    "migration_integration": ("Migration & Integration", "Geflüchtete, Unterbringung, Integration, Migrationsberatung"),
    "sonstiges": ("Sonstiges", "Passt in keines der übrigen Felder"),
}

FIELD_KEYS = list(POLICY_FIELDS)

_PROMPT = prompts.get("topic_classification")


def _strip_fences(content: str) -> str:
    """Strip a ```json … ``` markdown fence the model sometimes adds."""
    c = content.strip()
    if c.startswith("```"):
        c = c.strip("`").strip()
        if c.lower().startswith("json"):
            c = c[4:].strip()
    return c


# Bis 11/2026 bekam das Modell nur die ersten 400 Zeichen. Ein Auftrag, den
# ein Änderungsantrag hinten anfügt, fiel damit weg: 19134 (Rat, 15.04.2024)
# beauftragt erst eine Wirtschaftlichkeitsanalyse und DANACH die Erweiterung
# des EGH um eine Wohnungsgesellschaft — der Satz hieß nur „Beauftragung einer
# Wirtschaftlichkeitsanalyse …", und Frag den Rat, das `summary` vor
# `official_text` liest, antwortete, die Gesellschaft sei nur geprüft worden.
# Sehr lange Texte (Satzungen, Abschlüsse) behalten Anfang UND Ende.
TEXT_KOPF = 1400
TEXT_ENDE = 600


def _beschlusstext(official_text: str | None) -> str:
    text = " ".join((official_text or "").split())
    if len(text) <= TEXT_KOPF + TEXT_ENDE:
        return text
    return f"{text[:TEXT_KOPF]} … {text[-TEXT_ENDE:]}"


def _render_items(decisions: list[dict]) -> str:
    lines = []
    for d in decisions:
        title = (d.get("title") or "").strip()
        official_text = _beschlusstext(d.get("official_text"))
        committee = d.get("committee") or ""
        line = f'- id {d["id"]}: [{committee}] {title}\n  Beschluss: {official_text}'
        outcome = d.get("outcome")
        if outcome in outcome_note.NOT_ADOPTED:
            raw = " ".join((d.get("raw_result") or "").split())[:200]
            line += f"\n  Ergebnis: {outcome_note.LABEL[outcome]}" + (f" ({raw})" if raw else "")
        elif not official_text and d.get("raw_result"):
            # Aus der Tagesordnung abgeleitet (Sitzung ohne Protokoll, scripts/decisions_from_agenda.py):
            # Ohne diese Zeile kannte das Modell nur den Titel und schrieb zu „zur Kenntnis
            # genommen“ „… wurde beschlossen“ — 40 von 637 solcher Punkte (04.12.2026).
            line += f"\n  Ergebnis laut Tagesordnung: {' '.join(d['raw_result'].split())[:200]}"
        line += f"\n  Sitzung: {d.get('session_date') or 'ohne Datum'}"
        if outcome in ("accepted", "noted"):
            line += " – " + ("angenommen" if outcome == "accepted" else "zur Kenntnis genommen")
            if committee and committee != "Rat":
                line += f" im {committee} (nicht im Rat)"
        if d.get("kind") == "subvote":
            line += " (Teilabstimmung)"
        lines.append(line)
    return "\n".join(lines)


_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")
_INVALID_COPY = re.compile(r"[<>@]|https?://|www\.|\[Kontaktdaten entfernt\]", re.I)
_ADOPTION = re.compile(r"\b(beschlossen|beschließt|angenommen|genehmigt|zugestimmt|bewilligt)\b", re.I)


def search_metadata(row: dict, result: dict) -> dict:
    """Reject the pair together, without losing the underlying classification."""
    title = result.get("seo_title")
    description = result.get("seo_description")
    if not isinstance(title, str) or not isinstance(description, str):
        return {}

    title = " ".join(title.split())
    description = " ".join(description.split())
    # Prefer conventional units over cutting a sentence mid-claim.
    if len(description) > 160:
        description = re.sub(r"(?<=\d) (?:Euro|EUR)\b", " €", description)
        description = re.sub(r"€ (?:je|pro) (?:Quadratmeter|m²)(?!\w)", " €/m²", description)
    if len(title) < 10:
        return {}
    if not re.search(r"\bOldenburg\b", title, re.I):
        title = f"Oldenburg – {title}"
    if len(title) > 65 or not 20 <= len(description) <= 160:
        return {}

    if any(_INVALID_COPY.search(text) or maskieren(text) != text for text in (title, description)):
        return {}

    outcome = row.get("outcome")
    if row.get("kind") == "subvote" or outcome not in ("accepted", "noted", *outcome_note.NOT_ADOPTED):
        return {}

    for text in (title, description):
        if not outcome_note.states_outcome(outcome, text):
            return {}
        if outcome == "noted" and (_ADOPTION.search(text) or
                                   outcome_note.states_outcome("rejected", text) or
                                   re.search(r"\b(vertagt|verwiesen|zurückgestellt)\b", text, re.I)):
            return {}

    if "aufstellungsbeschluss" in (row.get("title") or "").casefold():
        # Opening the planning procedure does not replace existing plans.
        if any(re.search(r"\b(ersetzt|in Kraft|genehmigt|rechtskräftig)\b", text, re.I)
               for text in (title, description)):
            return {}

    # A forecast must not become a firm deadline. Apply this to each snippet
    # independently because search engines may show just the title.
    report = row.get("report_text") or ""
    if "voraussichtlich" in report.casefold():
        for text in (title, description):
            if re.search(r"\b20\d{2}\b", text) and not re.search(
                    r"\b(voraussichtlich|soll(?:en)?|geplant|erwartet)\b", text, re.I):
                return {}

    # Match each number against this item alone, never its neighbours in the batch.
    source_text = " ".join((row.get("title") or "", _beschlusstext(row.get("official_text")),
                            row.get("session_date") or "", report))
    allowed_numbers = set(_NUMBER_RE.findall(source_text))
    generated_numbers = set(_NUMBER_RE.findall(f"{title} {description}"))
    if not generated_numbers.issubset(allowed_numbers):
        return {}

    return {"seo_title": title, "seo_description": description}


def classify_batch(decisions: list[dict], model: str = MODEL):
    """Classify a batch of decisions in one LLM call.

    Returns ``(results_by_id, usage)`` where ``results_by_id`` maps decision id ->
    field, tags, summary and optional search metadata. Retries once on an empty/unparseable reply;
    raises if it still yields nothing usable so the caller can mark/skip the batch.
    """
    fields = "\n".join(f"- {k}: {v[1]}" for k, v in POLICY_FIELDS.items())
    reports = []
    for row in decisions:
        if row.get("outcome") == "noted" and row.get("report_text"):
            report, _ = defuse(row["report_text"])
            reports.append(f'id {row["id"]}: {" ".join(report.split())}')
    system = prompts.render("topic_classification", fields=fields)
    user = f"EINTRÄGE:\n{_render_items(decisions)}"
    if reports:
        user += ("\n\nBerichtsauszüge nur für die Vorschau, NICHT für summary, field oder tags:\n"
                 + "\n".join(reports))
    extra: dict = {}
    if "deepseek" in model:
        extra = {"extra_body": {"reasoning": {"enabled": False}}}
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": user}]
    sources = {d["id"]: d for d in decisions}
    last_err: Exception = ValueError("no response")
    for _ in range(2):
        resp = llm.chat_complete(
            model=model, _feature="topic_classification", temperature=0, response_format={"type": "json_object"},
            max_tokens=max(4000, 250 * len(decisions)), messages=messages,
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
        # Das Modell antwortet bisweilen mit der nackten Liste statt
        # {"results": [...]}. `data.get` warf dann einen AttributeError, den
        # niemand fing — und der ganze Stapel ging verloren (Nachlauf
        # „Gilt als behandelt“, 01.10.2026: 23 Themen-Sätze geleert).
        results = (data.get("results", []) if isinstance(data, dict)
                   else data if isinstance(data, list) else [])
        out: dict[int, dict] = {}
        for r in results:
            if not isinstance(r, dict):
                continue
            try:
                rid = int(r["id"])
            except (KeyError, TypeError, ValueError):
                continue
            if rid not in sources:
                continue
            field = r.get("field")
            if field not in POLICY_FIELDS:
                field = "sonstiges"
            tags = r.get("tags") or []
            if not isinstance(tags, list):
                tags = []
            tags = [str(t).strip() for t in tags if str(t).strip()][:3]
            summary = (r.get("summary") or "").strip()[:200] or None
            # Ein abgelehnter Antrag, dessen Satz ihn als beschlossen darstellt,
            # ist schlimmer als gar kein Satz: Frag den Rat liest `summary`.
            # An seine Stelle tritt der schlichte Satz aus Titel und Ergebnis.
            source = sources[rid]
            if not outcome_note.states_outcome(source.get("outcome"), summary):
                summary = outcome_note.plain_summary(source.get("title"), source.get("outcome"))
            if summary:
                summary = outcome_note.name_committee(source.get("committee"), summary)
            out[rid] = {"field": field, "tags": tags, "summary": summary,
                        **search_metadata(source, r)}
        if out:
            return out, resp.usage
        last_err = ValueError("no valid results")
    raise last_err
