"""Wortbeiträge aus Sitzungsprotokollen extrahieren (Task 16).

Die Substanz der Ratsdebatten — Redebeiträge, „Anfragen und Anregungen",
Einwohnerfragestunde, Zusagen der Verwaltung — steht NICHT in den
Beschlusstexten (dort oft nur „wird zur Kenntnis genommen"), sondern im
Fließtext der Protokolle. Ein LLM-Pass je Protokoll macht sie durchsuchbar;
der Fliegerhorst-Fall (14 einschlägige Beschlüsse, Substanz unauffindbar)
ist der Beleg, warum.

Kein Re-Download: Es wird der gespeicherte ``raw_text`` gelesen. Lange
Protokolle laufen in überlappenden Fenstern durch dasselbe Prompt; Dubletten
an den Nahtstellen werden über (sprecher, text-Anfang) zusammengelegt.
"""
from __future__ import annotations

import json
import re
import os

from kern import llm, prompts
from council.protocols import _strip_fences

# Default Flash, nicht das Protokoll-Modell: im A/B auf ksinr 4066 lieferte
# gemini-2.5-flash MEHR Beiträge als deepseek-v4-pro (84 vs. 64, Fliegerhorst
# 12 vs. 5) bei 8× Tempo (58 s vs. 483 s) und geringeren Kosten.
#
# Gemini 2.5 Flash läuft bei OpenRouter am 20.10.2026 aus. Prüfstand
# `wortbeitraege` (16 Abschnitte, je zwei Läufe, 23.09.2026). Mit dem alten
# Prompt lagen alle Nachfolger klar darunter (3.1 Flash Lite 86,6 %, 3.5 Flash
# Lite 88,7 %, 3 Flash Preview 91,1 % gegen 97,8 %) — nicht, weil sie
# Redner*innen übersahen, sondern weil sie Wortmeldungen einer Person
# zusammenlegten und Antworten ins answer-Feld der Frage steckten (s. Prompt
# `speeches_extract`). Mit dem neuen Prompt: 2.5 Flash 99,6 %, 3.5 Flash Lite
# 99,3 % ± 0,6 (im Rauschen), 3.1 Flash Lite 99,1 % ± 0,2 (formal −0,5 Pp,
# rund ein Beitrag von 250), 3 Flash Preview 98,5 %. 3.5 Flash Lite kostet
# je Aufruf etwa so viel wie 2.5 Flash (0,50–0,53 statt 0,56–0,57 ct) und
# braucht 5,8–6,0 s statt 9,2–9,6 s (p50).
# 3.1 Flash Lite wäre halb so teuer (0,30 ct). Stand: docs/modell-pruefstand.md.
#
# 30.09.2026: GPT-6 Luna. Die Abschnitts-Suite sah den Fehler nicht, an dem
# der Bestand litt — Antworten der Verwaltung im answer-Feld der Frage davor
# (ksinr 4664, 1.620 Mal im Bestand); das passiert erst in langen Fenstern.
# Die Suite `wortbeitraege-protokolle` misst ganze Niederschriften: Luna
# 89,8/89,6 % F1, Verwaltung zu 93 % erfasst, 0 Antworten im falschen Feld;
# 3.5 Flash Lite 86,9 % (zweimal), 79–82 %, 22–31 falsch abgelegt. GPT-6 Sol
# (88,3 %), Sonnet 5.5 (84,8 %) und 3.8 Flash (81,1 %) kosten 12- bis 40-mal
# so viel und sind nicht besser. An den Abschnitten gleichauf (99,4/99,2 %).
# Luna kostet ein Viertel (0,9 statt 3,8 ct für 4664), braucht aber rund
# 55 s je Fenster statt 18 s — im Cron egal. Kein ZDR-Endpunkt, hier auch
# nicht nötig (`speeches` trägt keine Nutzereingabe, kern/llm.py).
MODEL = os.environ.get("COUNCIL_WORTBEITRAG_MODEL", "openai/gpt-6-luna")

FENSTER = 48_000       # Zeichen je LLM-Fenster
UEBERLAPP = 3_000      # nur noch für einen TOP, der allein kein Fenster füllt
ARTEN = {"speech", "inquiry", "citizen_question", "pledge"}
#: Nur bei diesen Arten darf answer gefüllt sein (so sagt es der Prompt).
MIT_ANTWORT = {"inquiry", "citizen_question"}
# Ab dieser Fensterlänge ist ein leeres Ergebnis fast sicher ein Provider-
# Aussetzer (ein ganzes Sitzungsprotokoll ohne einen einzigen Wortbeitrag
# gibt es praktisch nicht) → einmal neu versuchen. Kleine Restfenster am
# Protokollende dürfen dagegen ehrlich leer sein.
LEER_VERDAECHTIG_AB = 20_000


#: Kopfzeile eines Tagesordnungspunkts im Protokoll-Rumpf: „zu 7 Spielleitplanung",
#: „zu Ö 11.8 …". Steht in 848 von 852 Protokollen (gemessen 30.09.2026).
_TOP_KOPF = re.compile(r"(?m)^[ \t]*zu\s+(?:[ÖN]\s*)?(\d{1,2}(?:\.\d{1,2}){0,2})\b[ \t]*(.*)$")


#: The longest title in the minutes takes seven lines, then comes the empty one.
_TITLE_LINES = 8


def _hart_teilen(text: str) -> list[str]:
    teile = []
    start = 0
    while start < len(text):
        teile.append(text[start:start + FENSTER])
        start += FENSTER - UEBERLAPP
    return teile


def _fenster(text: str) -> list[str]:
    """Fenster an TOP-Grenzen, ohne Überlappung.

    Bis 09/2026 lief das Protokoll in festen 48k-Stücken mit 3k Überlappung
    durch. Die Beiträge aus der Naht kamen dann zweimal — und weil das Modell
    dieselbe Wortmeldung im zweiten Fenster anders paraphrasiert („Ratsherr
    Beerheide weist darauf hin, dass …" gegen „Bei solchen Finanzierungen ist
    Vorsicht geboten"), griff die Dublettenprüfung nicht (ksinr 4664: zwölf
    Doppelte zu TOP 11.7/11.8). An einer TOP-Kopfzeile beginnt keine
    Wortmeldung mitten im Satz, also braucht es dort keine Überlappung.
    Nur ein einzelner TOP, der allein kein Fenster füllt, wird hart geteilt.
    """
    if len(text) <= FENSTER:
        return [text]
    grenzen = [0] + [m.start() for m in _TOP_KOPF.finditer(text) if m.start() > 0] + [len(text)]
    teile: list[str] = []
    start = 0
    for a, b in zip(grenzen, grenzen[1:]):
        if b - start <= FENSTER:
            continue  # der Abschnitt passt noch ins laufende Fenster
        if a > start:
            teile.append(text[start:a])
            start = a
        if b - a > FENSTER:
            teile.extend(_hart_teilen(text[a:b]))
            start = b
    if start < len(text):
        teile.append(text[start:])
    return teile


def _title_below(text: str) -> str:
    """The title when ``zu 7`` stands alone on its line, as PyMuPDF reads the
    minutes since 12/2026: the lines below, up to the empty one. Where that
    never comes, or the lines are a sentence, the title is missing and the
    debate begins — then nothing rather than a sentence as a title."""
    title = ""
    for line in map(str.strip, text.split("\n")[:_TITLE_LINES]):
        if not line or line.startswith("Vorlage:") or _TOP_KOPF.match(line):
            break
        # „Olden-" + „burg", but not „Hude -" + „Oldenburg".
        hyphenated = title[-1:] == "-" and title[-2:-1].isalpha() and line[0].islower()
        title = title[:-1] + line if hyphenated else f"{title} {line}".strip()
    else:
        return ""
    return "" if ", dass " in title else title


def titles_by_number(text: str) -> dict[str, str]:
    """TOP-Nummer → „Nummer Titel" aus den Kopfzeilen des Protokolls.

    Das Modell schreibt ``top`` mal als „7 Spielleitplanung - Beschluss", mal
    nur als „7" (Gemini 3.5 Flash Lite im ersten Fenster von ksinr 4664 fast
    durchweg). Eine bloße Nummer sagt in der KI-Frage („zu „7““) und auf der
    Personenseite nichts; die Überschrift steht aber im Protokoll."""
    titel: dict[str, str] = {}
    for m in _TOP_KOPF.finditer(text or ""):
        rest = m.group(2).strip()
        if not rest and not text[:m.start()].rstrip("\n").rpartition("\n")[2].strip():
            rest = _title_below(text[m.end() + 1:m.end() + 1 + 800])
        elif rest.endswith("-"):  # Silbentrennung am Zeilenende: „Vorstel-" + „lung …"
            folgezeile = text[m.end() + 1:].split("\n", 1)[0].strip()
            rest = rest[:-1] + folgezeile
        if rest:
            titel.setdefault(m.group(1), f"{m.group(1)} {rest}")
    return titel


def with_title(top: str | None, titel: dict[str, str]) -> str | None:
    t = re.sub(r"^zu\s+", "", (top or "").strip(), flags=re.I)
    if re.fullmatch(r"(?:[ÖN]\s*)?\d{1,2}(?:\.\d{1,2}){0,2}\.?", t):
        nummer = re.sub(r"^[ÖN]\s*", "", t).rstrip(".")
        return titel.get(nummer, t)
    return t or None


#: Wer in einer als answer mitgelieferten Antwort spricht: „Herr Sprenger
#: antwortet, dass …", „Stadtbaurätin Schacht erläutert …".
_ANTWORT_SPRECHER = re.compile(
    r"^((?:Herr|Frau|Stadtbaurätin|Stadtbaurat|Stadträtin|Stadtrat|Erste Stadträtin|"
    r"Erster Stadtrat|Oberbürgermeister(?:in)?)\s+(?:(?:Prof|Dr)\.\s*)*"
    r"[A-ZÄÖÜ][\w\-äöüß]+)\s+[a-zäöüß]")


def _array_bergen(content: str) -> list | None:
    """Abgeschnittenes JSON-Array bis zum letzten vollständigen Objekt retten
    (Modelle laufen bei langen Protokollen ins Token-Limit). None wenn nichts
    Brauchbares übrig bleibt."""
    cut = content.rfind("},")
    if cut == -1:
        return None
    try:
        data = json.loads(content[:cut + 1] + "]")
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, list) and data else None


def _ein_fenster(text: str, model: str) -> list[dict]:
    extra: dict = {}
    if "deepseek" in model:
        # Reasoning frisst dort das Output-Budget und liefert null content.
        # (Bei Gemini gemessen wirkungslos — Flag dort bewusst weggelassen.)
        extra = {"extra_body": {"reasoning": {"enabled": False}}}
    messages = [{"role": "system", "content": prompts.render("speeches_extract")},
                {"role": "user", "content": f"PROTOKOLL-AUSSCHNITT:\n{text}"}]
    last_err: Exception = ValueError("no response")
    for versuch in range(2):
        resp = llm.chat_complete(
            model=model, _feature="speeches", temperature=0,
            _allow_empty_response=True, _tarif="flex", _geduld=True,
            _ersatz=llm.ersatz_fuer(model, lange_ausgabe=True),
            max_tokens=16000, messages=messages, **extra,
        )
        # Dieser Batch-Pfad behält zwei lokale Versuche: Das Protokoll bleibt
        # bei dauerhaft leerer Providerantwort für den nächsten Lauf offen.
        choices = getattr(resp, "choices", None) or []
        content = _strip_fences(choices[0].message.content or "") if choices else ""
        if content:
            try:
                data = json.loads(content)
                # Manche Modelle wickeln das Array in ein Objekt.
                if isinstance(data, dict):
                    data = next((v for v in data.values() if isinstance(v, list)), [])
                if not isinstance(data, list):
                    data = []
                if not data and len(text) >= LEER_VERDAECHTIG_AB and versuch == 0:
                    # Valides [] auf ein volles Fenster: fast sicher ein
                    # Aussetzer (ksinr 4417 lieferte real 80 Beiträge).
                    last_err = ValueError("empty array for large window")
                    continue
                return data
            except json.JSONDecodeError as exc:
                if versuch == 1:
                    # Letzter Versuch abgeschnitten: lieber die vollständigen
                    # Objekte retten als das ganze Fenster zu verlieren.
                    gerettet = _array_bergen(content)
                    if gerettet is not None:
                        return gerettet
                last_err = exc
        else:
            last_err = ValueError("empty LLM response")
    raise last_err


def extract_wortbeitraege(raw_text: str, model: str = MODEL) -> list[dict]:
    """Alle Beiträge eines Protokolls, Fenster-übergreifend dedupliziert und
    auf das erwartete Schema geprüft (unbekannte Arten → 'rede')."""
    gesehen: set[tuple] = set()
    contributions: list[dict] = []
    titel = titles_by_number(raw_text or "")
    for part in _fenster(raw_text or ""):
        for r in _ein_fenster(part, model):
            if not isinstance(r, dict):
                continue
            text = str(r.get("text") or "").strip()
            if len(text) < 15:
                continue
            key = (str(r.get("speaker") or "").strip().lower(), text[:80].lower())
            if key in gesehen:
                continue
            gesehen.add(key)
            art = str(r.get("kind") or "speech").strip().lower()

            # `r=r` bindet die Zeile dieser Runde — siehe konzernabschluss.py.
            def field(name: str, max_len: int | None = None, r=r) -> str | None:
                value = str(r.get(name) or "").strip()
                if max_len and len(value) > max_len:
                    # NIE mitten im Wort abschneiden: Aus „Fraktion Bündnis
                    # Vernunft und Gerechtigkeit Oldenburg" wurde bei hartem
                    # Schnitt „…und Gerechtigk" — genau so stand es in einer
                    # KI-Antwort (Befund 12.08.). Lieber am letzten Leerzeichen
                    # kappen; die Grenzen sind ohnehin nur ein Schutz gegen
                    # Ausreißer, keine inhaltliche Vorgabe.
                    schnitt = value[:max_len]
                    leer = schnitt.rfind(" ")
                    value = (schnitt[:leer] if leer > max_len * 0.6 else schnitt).rstrip(" ,;-/")
                return value or None

            art = art if art in ARTEN else "speech"
            top = with_title(field("top", 120), titel)
            answer = field("answer")
            contributions.append({
                "kind": art,
                "top": top,
                "speaker": field("speaker", 80),
                # 40 war zu knapp: „BUND für Umwelt und Naturschutz
                # Deutschland, Kreisgruppe Stadt Oldenburg" hat 72 Zeichen.
                "party": field("party", 120),
                "text": text,
                "answer": answer if art in MIT_ANTWORT else None,
            })
            if answer and art not in MIT_ANTWORT and len(answer) >= 15:
                # Die Antwort der Verwaltung im answer-Feld der Rede davor:
                # So lieferte der Prompt bis 09/2026 rund 1.600 Mal. Die Suche
                # bettet nur ``text`` ein, der Kontext kappt answer auf 300
                # Zeichen — Sprengers und Pienings Begründung zum Schlossplatz
                # (ksinr 4664, TOP 7) war damit unauffindbar. Also ein eigener
                # Eintrag, wie es der Prompt inzwischen verlangt.
                m = _ANTWORT_SPRECHER.match(answer)
                contributions.append({
                    "kind": "speech", "top": top,
                    "speaker": m.group(1) if m else "Verwaltung",
                    "party": None, "text": answer, "answer": None,
                })
    return contributions


# ---- Seitengenaue Fundstellen (Tims Wunsch 18.08.) -------------------------
# Die Extraktion paraphrasiert („dicht am Wortlaut", aber kein Zitat) — der
# TEXT eines Beitrags lässt sich im PDF nicht wörtlich wiederfinden. Der
# SPRECHER schon: Namen stehen exakt wie im Protokoll. Der Name ist deshalb
# der Anker, markante Wörter der Paraphrase entscheiden zwischen mehreren
# Anker-Seiten (der Name steht auch in der Anwesenheitsliste). Gefaltet wird
# auf [a-z0-9äöüß] — das macht das Matching immun gegen die Trennungs-
# Artefakte der PDF-Textschicht („Ratjen -Damerau", „Neua u s-richtung").


#: Mindest-Zahl gemeinsamer Wörter, damit eine Anker-Seite als Fundstelle
#: gilt — darunter (und bei Gleichstand) lieber kein #page als ein falsches.
_SEITE_MIN_TREFFER = 2


def _seiten_falte(s: str) -> str:
    return re.sub(r"[^a-z0-9äöüß]", "", (s or "").lower())


def _anker(speaker: str | None) -> str | None:
    """Der Nachname als Suchanker — das letzte Namenswort ohne Titel/Anrede,
    gefaltet. Zu kurze Namen (< 4 Zeichen) ankern nicht zuverlässig."""
    toks = [t for t in re.split(r"[^0-9A-Za-zÄÖÜäöüß]+", speaker or "")
            if t and t.lower() not in {"dr", "prof", "dipl", "ing", "med",
                                       "herr", "frau", "ratsherr", "ratsfrau"}]
    if not toks:
        return None
    kandidat = _seiten_falte(toks[-1])
    return kandidat if len(kandidat) >= 4 else None


def _beste_seite(speaker: str | None, text: str, seiten_norm: list[str]) -> int | None:
    """1-basierte PDF-Seite des Beitrags — oder None, wenn nicht eindeutig."""
    anker = _anker(speaker)
    if not anker:
        return None
    kandidaten = [i for i, s in enumerate(seiten_norm) if anker in s]
    if not kandidaten:
        return None
    if len(kandidaten) == 1:
        return kandidaten[0] + 1
    # Mehrere Seiten nennen den Namen (Anwesenheitsliste!) — die markanten
    # Wörter der Paraphrase entscheiden. Die Folgeseite zählt halb mit, weil
    # Beiträge über den Seitenumbruch laufen.
    woerter = list(dict.fromkeys(
        w for w in re.findall(r"[0-9a-zäöüß]{5,}", (text or "").lower())))[:30]
    if not woerter:
        return None
    scores: list[tuple[float, int]] = []
    for i in kandidaten:
        naechste = seiten_norm[i + 1] if i + 1 < len(seiten_norm) else ""
        s = sum(1.0 for w in woerter if _seiten_falte(w) in seiten_norm[i])
        s += sum(0.5 for w in woerter if _seiten_falte(w) in naechste)
        scores.append((s, i))
    scores.sort(reverse=True)
    best_score, best_i = scores[0]
    if best_score < _SEITE_MIN_TREFFER:
        return None
    if len(scores) > 1 and scores[1][0] == best_score:
        return None  # Gleichstand — lieber kein Sprung als ein falscher
    return best_i + 1


def seiten_aufloesen(store, ksinr: int) -> int:
    """Fundstellen-Seiten für alle Beiträge eines Protokolls nachtragen.
    Läuft nach der Extraktion (und im Backfill); ohne gespeicherte
    Seiten-Offsets (Altbestand) passiert schlicht nichts."""
    grundlage = store.protokoll_seiten_grundlage(ksinr)
    if grundlage is None:
        return 0
    raw, offsets = grundlage
    seiten_norm = [_seiten_falte(raw[offsets[i]: offsets[i + 1] if i + 1 < len(offsets) else len(raw)])
                   for i in range(len(offsets))]
    gesetzt = 0
    for wb in store.wortbeitraege_ohne_seite(ksinr):
        page = _beste_seite(wb.get("speaker"), wb.get("text") or "", seiten_norm)
        if page is not None:
            store.set_wortbeitrag_seite(wb["id"], page)
            gesetzt += 1
    return gesetzt
