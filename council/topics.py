"""Classify council decisions into policy fields (Themenfelder).

One LLM pass over a *batch* of decisions returns, per decision, a single policy
field from a closed taxonomy, a few free-form tags and a one-line summary. This is
owner-agnostic (like ``protocols.py``) and forms the foundation for topic filtering,
party-by-topic analysis and goal tracking.
"""
from __future__ import annotations

import json
import logging
import os

from council import outcome_note
from kern import llm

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

_PROMPT = """Du ordnest Beschlüsse/Berichte eines Stadtrats (Oldenburg) in Themenfelder ein.

Themenfelder (Schlüssel: Beschreibung):
{fields}

Für JEDEN Eintrag liefere:
- "field": GENAU EIN Schlüssel aus der Liste (der am besten passende)
- "tags": 1-3 feinere Schlagworte (frei, deutsch, z.B. "Radverkehr", "Kita-Ausbau"); [] wenn unklar
- "summary": EIN knapper, neutraler Satz (max. 160 Zeichen), was beschlossen/berichtet wurde.
  Lies den GANZEN Beschluss: Hat er mehrere Teile (oft ein angehängter Auftrag aus einem
  Änderungsantrag, z. B. „Die Verwaltung wird mit … beauftragt"), nennt "summary" den
  folgenreichsten Teil — einen Auftrag, etwas einzurichten oder umzusetzen, vor einer
  bloßen Prüfung oder Analyse.
  Trägt ein Eintrag eine Zeile "Ergebnis:", ist "Beschluss" dort nur der VORSCHLAG:
  Dann nennt "summary" das Ergebnis ausdrücklich ("… wurde abgelehnt", "… wurde vertagt",
  "… in den Fachausschuss verwiesen", "kein Beschluss zu …") und beschreibt den Inhalt
  als Vorschlag — nie so, als sei er beschlossen.
  Ist "Beschluss" leer und steht dort "Ergebnis laut Tagesordnung:", kennst du nur den Titel
  und das Ergebnis. Dann sagt "summary", worum es ging und wie es ausging ("… zur Kenntnis
  genommen", "… beschlossen"), ohne Einzelheiten zu erfinden.

Antworte mit NUR JSON in dieser Form:
{{"results": [{{"id": <id>, "field": "<schlüssel>", "tags": ["..."], "summary": "..."}}]}}

Regeln:
- Gib für JEDE vorgelegte id genau ein Ergebnis mit exakt derselben id zurück.
- "field" MUSS einer der Schlüssel sein; im Zweifel "sonstiges".
- Erfinde nichts; fasse nur den vorgelegten Text zusammen.
- Berufung, Besetzung, Umbesetzung oder Benennung von Mitgliedern in Ausschüssen,
  Gremien, Beiräten, Aufsichtsräten oder Kommissionen → IMMER "verwaltung_digital"
  (Gremien/Wahlen), unabhängig vom Fachthema des Gremiums (eine Schulausschuss-
  Besetzung ist "verwaltung_digital", nicht "bildung"; ein Sportausschuss-Sitz
  ebenso, nicht "kultur_sport").
- Bei Förder-, Zuwendungs- oder Bewilligungsbeschlüssen richtet sich "field" nach dem
  geförderten SACHBEREICH (Jugendkulturverein → "kultur_sport", Feuerwehr →
  "sicherheit_ordnung"), NICHT nach "finanzen". "finanzen" nur, wenn der Beschluss
  selbst der Haushalt, ein Wirtschaftsplan, eine städtische Beteiligung oder eine
  Steuer/Abgabe ist.
- Rechnungs-/Bilanzdokumente — Jahresabschluss, Lagebericht, Wirtschaftsplan,
  Haushaltsplan, Jahresrechnung, Bilanz, Gesamtabschluss — gehören IMMER zu
  "finanzen", auch wenn sie eine Fach-Einrichtung betreffen: „Wirtschaftsplan des
  Abfallwirtschaftsbetriebs" → finanzen (nicht klima_umwelt); „Jahresabschluss der
  Volkshochschule" → finanzen (nicht bildung)."""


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
        lines.append(line)
    return "\n".join(lines)


def classify_batch(decisions: list[dict], model: str = MODEL):
    """Classify a batch of decisions in one LLM call.

    Returns ``(results_by_id, usage)`` where ``results_by_id`` maps decision id ->
    ``{"field", "tags", "summary"}``. Retries once on an empty/unparseable reply;
    raises if it still yields nothing usable so the caller can mark/skip the batch.
    """
    fields = "\n".join(f"- {k}: {v[1]}" for k, v in POLICY_FIELDS.items())
    system = _PROMPT.format(fields=fields)
    user = f"EINTRÄGE:\n{_render_items(decisions)}"
    extra: dict = {}
    if "deepseek" in model:
        extra = {"extra_body": {"reasoning": {"enabled": False}}}
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": user}]
    valid_ids = {d["id"] for d in decisions}
    outcomes = {d["id"]: d.get("outcome") for d in decisions}
    titel = {d["id"]: d.get("title") for d in decisions}
    last_err: Exception = ValueError("no response")
    for _ in range(2):
        resp = llm.chat_complete(
            model=model, _feature="topic_classification", temperature=0, response_format={"type": "json_object"},
            max_tokens=4000, messages=messages,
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
            if rid not in valid_ids:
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
            if not outcome_note.states_outcome(outcomes.get(rid), summary):
                summary = outcome_note.plain_summary(titel.get(rid), outcomes.get(rid))
            out[rid] = {"field": field, "tags": tags, "summary": summary}
        if out:
            return out, resp.usage
        last_err = ValueError("no valid results")
    raise last_err
