"""Argumente und Fraktionen zu einem Vorgang — die Reiter der Punkt-Seite.

Plan: ``docs/plan-punkt-argumente.md`` (Schritt 6 der Sitzungsseite).

Zwei Teile, mit Absicht verschieden gebaut:

* **Fraktionen** entstehen OHNE Modell. Die Wortbeiträge in
  ``council_speeches`` sind schon Paraphrasen aus dem Protokoll („Ratsherr
  Niederstein spricht sich gegen eine Vertagung aus …"); sie werden nur nach
  Fraktion geordnet. Was das Protokoll keiner Fraktion zuordnet, steht unter
  „Fraktion im Protokoll nicht genannt".
* **Argumente** ordnet ein Modell zu Streitpunkten mit Dafür und Dagegen. Es
  bekommt nummerierte Quellen und muss für jede Aussage die Kennung nennen.
  **Wer etwas gesagt hat, entscheidet nicht das Modell**, sondern die Quelle:
  Person, Fraktion, Gremium, Datum und Seite werden nach dem Parsen aus dem
  Wortbeitrag übernommen. Eine Aussage ohne gültige Kennung fällt weg; ein
  Streitpunkt ohne beide Seiten auch.

Die Hälfte der Wortbeiträge trägt im Protokoll keine Partei. Wo der Redner
eindeutig in der Anwesenheitsliste derselben Sitzung steht und dort für eine
Fraktion sitzt, kommt sie von dort (``fill_factions``) — ohne Modell.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from typing import Any

from kern import foreign_text, llm, prompts

from . import ris
from .impact import vorlagen_kern
from .parties import classify_faction, normalize_party, order_key, parties_in_text
from .store_personen import PersonenMixin

#: Wie die Kartentexte: GPT-6 Luna im Flex-Tarif, kein Feature mit
#: Nutzereingabe (``llm.OHNE_NUTZEREINGABE``).
MODEL = os.environ.get("COUNCIL_ARGUMENTS_MODEL", "openai/gpt-6-luna")

#: Höchstens so viele Wortbeiträge gehen ins Modell (die jüngsten zuerst
#: abgeschnitten, ältere fallen weg) — eine Ratsdebatte über den Fliegerhorst
#: hat Hunderte.
MAX_BEITRAEGE = 60
#: Zeichen aus der Vorlage (ab „Sachverhalt"/„Begründung"), in Stücken.
VORLAGE_ZEICHEN = 6_000
VORLAGE_STUECK = 1_500
#: Eine Paraphrase hat höchstens zwei Sätze; was länger ist, hat das Modell
#: nicht paraphrasiert, sondern abgeschrieben.
MAX_TEXT = 320

#: Unter dieser Menge erscheint der Reiter nicht (Plan § 6): zwei Seiten mit je
#: zwei Aussagen bzw. zwei Fraktionen mit je einer Wortmeldung.
MIN_JE_SEITE = 2
MIN_FRAKTIONEN = 2


def subject_key(template_number: str | None, title_core: str | None) -> str | None:
    """Der Vorgang hinter einem Punkt: die Vorlage, sonst der datierte Titel."""
    tn = (template_number or "").strip()
    if tn:
        return f"tn:{tn}"
    titel = (title_core or "").strip()
    return f"titel:{titel}" if titel else None


def sources_hash(speech_ids: list[int], template_number: str | None) -> str:
    roh = json.dumps([sorted(speech_ids), template_number or ""])
    return hashlib.sha256(roh.encode()).hexdigest()[:16]


def faction_of(raw: str | None) -> tuple[str | None, bool]:
    """(Anzeige, ist Fraktion) für die Partei-Angabe eines Wortbeitrags.

    Das Protokoll schreibt dieselbe Fraktion verschieden („Bündnis 90/ Die
    Grünen", „Bündnis 90/Die Grünen", „BSW-Fraktion") und führt beratende
    Mitglieder mit ihrem Verband („ADFC", „VWG"). Fraktionen und Ratsgruppen
    bekommen ihr einheitliches Label (``council/parties.py``), Verbände bleiben,
    wie sie dastehen — sind aber keine Fraktion."""
    roh = " ".join((raw or "").split())
    if not roh:
        return None, False
    c = classify_faction(roh)
    # Eine Wählergemeinschaft („WFO") kennt nur `classify_faction`.
    if c["kind"] == "group" or (c["kind"] == "party" and (
            len(parties_in_text(roh)) == 1 or normalize_party(roh) is None)):
        return c["label"], True
    # „SPD/ CDU": zwei Fraktionen gemeinsam — keiner allein zuzuschlagen.
    return roh, False


#: Amtstitel der Verwaltung vor dem Namen. In Oldenburg ist ein „Stadtrat"
#: Dezernent der Verwaltung, kein Ratsmitglied — „Stadtrat Denckmann" bekommt
#: auch dann keine Fraktion, wenn ein Ratsmitglied gleichen Namens im Saal
#: säße. „Bürgermeister" allein bleibt erlaubt: Das sind ehrenamtliche
#: Stellvertreter aus dem Rat.
ADMIN_TITLE = re.compile(
    r"(?i)^(erste[rn]?\s+)?(oberbürgermeister|stadtr(at|ätin)\b|stadtbaur|stadtkämmer|"
    r"dezernent|amtsleit|fachdienstleit|verwaltung)")

#: Wer in der Anwesenheitsliste für eine Fraktion sitzt. Verwaltung, Gäste,
#: Protokoll und beratende Mitglieder zählen nur als Namensvettern.
ROSTER_ROLES = frozenset({"member", "chair"})

#: Namenspartikel sind kein Vorname („van Ellen").
_PARTICLES = frozenset({"van", "von", "de", "der", "den", "ten", "zu", "zur", "vom"})
#: Anreden und Rollen vor dem Namen („Ausschussvorsitzender Behrens"), gefaltet.
_ANREDEN = frozenset(PersonenMixin._falte_namen(a) for a in PersonenMixin._ANREDEN)


def _name_parts(name: str) -> tuple[frozenset[str], str]:
    """(Vornamen, Nachname), gefaltet wie das Personen-Lexikon
    (``PersonenMixin``): ohne Anrede, Titel und Rolle, Bindestrich-Vornamen
    auch in ihren Teilen („Christine-Petra" passt zu „Christine")."""
    fold = PersonenMixin._falte_namen
    toks = [t for t in re.split(r"[\s.()]+", name)
            if t and t.strip("-–—").lower() not in PersonenMixin._HONORIFICS and fold(t) not in _ANREDEN]
    if not toks:
        return frozenset(), ""
    given: set[str] = set()
    for t in toks[:-1]:
        f = fold(t)
        if f in _PARTICLES:
            continue
        given.add(f)
        given.update(p for p in f.split("-") if p)
    return frozenset(given), fold(toks[-1])


def faction_from_roster(speaker: str | None, roster: list[dict]) -> str | None:
    """Die Fraktion eines Redners, den das Protokoll ohne Partei nennt — aus
    der Anwesenheitsliste DERSELBEN Sitzung, im Wortlaut der Liste.

    Die Liste ist die Fraktion zum Datum des Beitrags: Seit dem 01.11.2026
    sitzt ein neuer Rat, und wer gewechselt hat (Linke → BSW, FDP/Volt →
    Volt), steht dort mit dem Label von damals. ``council_persons`` kennt nur
    den Stand von heute.

    Zugeordnet wird nur, was eindeutig ist (Tims Oltmanns-Befund: lieber keine
    Fraktion als eine geratene):

    * Ein Amtstitel der Verwaltung vor dem Namen → keine.
    * Alle Einträge der Liste mit demselben Nachnamen zählen — auch
      Verwaltung, Gäste und Protokoll. Sitzen zwei Behrens im Saal, bekommt
      „Behrens" keine Fraktion.
    * Nennt das Protokoll einen Vornamen, muss er passen; sonst ist es eine
      andere Person.
    * Der eine Treffer sitzt als Mitglied oder Vorsitz da, und sein Label ist
      eine Fraktion oder Ratsgruppe (``faction_of``) — ein Verband nicht."""
    sp = " ".join((speaker or "").split())
    if not sp or ADMIN_TITLE.match(sp):
        return None
    entries = _roster_entries(sp, roster)
    labels = {" ".join((a.get("party") or "").split()) for a in entries}
    if len(labels) != 1 or any(a.get("role") not in ROSTER_ROLES for a in entries):
        return None
    (label,) = labels
    return label if faction_of(label)[1] else None


def _roster_entries(speaker: str, roster: list[dict]) -> list[dict]:
    """The entries of the ONE person in the attendance list this speaker can
    be — empty if nobody or more than one fits."""
    given, last = _name_parts(speaker)
    if len(last) < 2:
        return []
    people: dict[tuple[frozenset[str], str], list[dict]] = {}
    for a in roster:
        a_given, a_last = _name_parts(" ".join((a.get("name") or "").split()))
        if a_last == last:
            people.setdefault((a_given, a_last), []).append(a)
    if given:
        people = {k: v for k, v in people.items() if given & k[0]}
    return next(iter(people.values())) if len(people) == 1 else []


#: Two people in one entry („Christoph Baak, Dr. Esther Niewerth-Baumann").
_SEVERAL = re.compile(r"[,;/&]|\bund\b")


def name_from_roster(speaker: str | None, party: str | None, roster: list[dict]) -> str | None:
    """The full name of a speaker as the attendance list of the SAME session
    spells it — for the link to the person's page. The minutes mostly give the
    surname only.

    As careful as :func:`faction_from_roster`: two namesakes in the room, a
    first name that does not fit, a party the list contradicts → nobody. An
    office before the name („Stadträtin Figura") must be somebody of the
    administration."""
    sp = " ".join((speaker or "").split())
    if not sp or _SEVERAL.search(sp):
        return None
    office = ADMIN_TITLE.match(sp)
    entries = _roster_entries(sp.split(" ", 1)[-1] if office else sp, roster)
    if not entries or (office and any(a.get("role") != "administration" for a in entries)):
        return None
    said = set(classify_faction(party or "")["parties"])
    listed = {p for a in entries for p in classify_faction(a.get("party") or "")["parties"]}
    if said and listed and not said & listed:
        return None
    return entries[0]["name"]


def fill_factions(speeches: list[dict], rosters: dict[int, list[dict]]) -> int:
    """Beiträge ohne Partei bekommen die Fraktion aus der Anwesenheitsliste
    ihrer Sitzung (``faction_from_roster``); ``party_source`` sagt, woher sie
    stammt. Was das Protokoll angibt, bleibt unangetastet — auch ein Verband.
    Gibt die Zahl der ergänzten Beiträge zurück."""
    n = 0
    for s in speeches:
        if (s.get("party") or "").strip():
            continue
        label = faction_from_roster(s.get("speaker"), rosters.get(s.get("ksinr") or 0, []))
        if label:
            s["party"] = label
            s["party_source"] = "attendance"
            n += 1
    return n


def factions(speeches: list[dict]) -> list[dict]:
    """Wortmeldungen nach Fraktion — ohne Modell, älteste zuerst je Fraktion,
    Fraktionen mit den meisten Wortmeldungen oben. Nur, was das Protokoll einer
    Fraktion oder Ratsgruppe zuordnet — beim Beitrag selbst oder über die
    Anwesenheitsliste (``fill_factions``): Verwaltung, Verbände und Beiträge
    ohne Angabe stehen nur unter „Argumente"."""
    gruppen: dict[str, list[dict]] = {}
    for s in speeches:
        label, ist = faction_of(s.get("party"))
        if ist and label:
            gruppen.setdefault(label, []).append(s)
    out = [{"party": p, "statements": [_aussage(s) for s in sorted(ss, key=lambda x: (x["date"] or "", x["id"]))]}
           for p, ss in gruppen.items()]
    out.sort(key=lambda g: (-len(g["statements"]), order_key(g["party"])))
    return out


def _aussage(s: dict, text: str | None = None, ref: str | None = None) -> dict:
    """Eine Aussage mit Urheber und Fundstelle — beides aus der Quelle. ``ref``
    ist die Kennung aus der Eingabe (``W123``, ``V2``): Bei der Vorlage
    unterscheidet erst sie die Abschnitte."""
    return {
        "text": text if text is not None else s["text"],
        "speaker": s.get("speaker"),
        "party": faction_of(s.get("party"))[0],
        "body": s.get("committee"),
        "date": s.get("date"),
        "source": {"kind": s["kind"], "id": s["id"], "page": s.get("page"),
                   "ref": ref or f"W{s['id']}", "ksinr": s.get("ksinr")},
    }


def vorlage_stuecke(raw_text: str | None) -> list[str]:
    kern = vorlagen_kern(raw_text)[:VORLAGE_ZEICHEN]
    return [kern[i:i + VORLAGE_STUECK] for i in range(0, len(kern), VORLAGE_STUECK) if kern[i:i + VORLAGE_STUECK].strip()]


def build_input(title: str, speeches: list[dict], template: dict | None, outcome_note: str | None) -> tuple[str, dict[str, dict]]:
    """Der Nutzer-Text für das Modell und das Verzeichnis der Quellen.

    Kennungen: ``W<id>`` für Wortbeiträge (die Datenbank-Kennung, damit eine
    Aussage auch nach Wochen noch auf ihren Beitrag zeigt), ``V<n>`` für
    Abschnitte der Vorlage."""
    quellen: dict[str, dict] = {}
    zeilen = [f"VORGANG: {title}"]
    if outcome_note:
        zeilen.append(outcome_note)
    zeilen.append("")
    for s in speeches[-MAX_BEITRAEGE:]:
        k = f"W{s['id']}"
        quellen[k] = {**s, "kind": "speech"}
        wer = s.get("speaker") or "unbekannt"
        partei = f" ({faction_of(s.get('party'))[0]})" if s.get("party") else ""
        zeilen.append(f"[{k}] {s.get('date')} · {s.get('committee')} · {wer}{partei}: {_fremd(s.get('text'))}")
    if template:
        # Seiten aus dem Druckkopf (council/unterlagen_seiten.py): Ein [V]-Beleg
        # springt seit 11/2026 ins Vorlagen-PDF auf die Seite statt auf die
        # vo0050-Metaseite (Plan Vorlagen aufbereiten § 3.4).
        from council import unterlagen_seiten  # noqa: PLC0415

        roh = template.get("raw_text") or ""
        seiten = unterlagen_seiten.template_page_offsets(roh)
        for i, stueck in enumerate(vorlage_stuecke(roh), start=1):
            k = f"V{i}"
            pos = roh.find(stueck[:60]) if stueck else -1
            quellen[k] = {"id": template["kvonr"], "kind": "template", "speaker": None, "party": None,
                          "committee": f"Vorlage {template.get('template_number') or ''}".strip(),
                          "date": template.get("date"),
                          "page": unterlagen_seiten.page_of(seiten, pos) if pos >= 0 else None,
                          "doc_url": template.get("document_url"), "text": stueck}
            zeilen.append(f"[{k}] Vorlage der Verwaltung: {_fremd(stueck)}")
    return "\n".join(zeilen), quellen


def _fremd(text: str | None) -> str:
    """Protokoll- und Vorlagentext ist Fremdtext: Sätze, die sich an ein
    KI-System wenden, fliegen raus (``kern/foreign_text.py``)."""
    return " ".join(foreign_text.defuse(text or "")[0].split())


def parse(roh: str, quellen: dict[str, dict]) -> dict[str, Any] | None:
    """Antwort des Modells → gespeicherte Form. Verwirft jede Aussage ohne
    gültige Kennung und jeden Streitpunkt ohne beide Seiten; Urheber kommen
    aus der Quelle. ``None``, wenn die Antwort kein JSON ist."""
    roh = (roh or "").strip()
    if roh.startswith("```"):
        roh = roh.strip("`")
        roh = roh[roh.find("{"):]
    try:
        d = json.loads(roh)
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(d, dict):
        return None

    def aussagen(liste: Any) -> list[dict]:
        out = []
        gesehen = set()
        for a in liste if isinstance(liste, list) else []:
            if not isinstance(a, dict):
                continue
            k = str(a.get("source") or "").strip().strip("[]")
            text = " ".join(str(a.get("text") or "").split())
            if k not in quellen or not text or len(text) > MAX_TEXT or (k, text) in gesehen:
                continue
            gesehen.add((k, text))
            out.append(_aussage(quellen[k], text, k))
        return out

    issues = []
    roh_issues = d.get("issues")
    for i in roh_issues if isinstance(roh_issues, list) else []:
        if not isinstance(i, dict):
            continue
        frage = " ".join(str(i.get("question") or "").split())
        pro, contra = aussagen(i.get("pro")), aussagen(i.get("contra"))
        if frage and pro and contra:
            issues.append({"question": frage[:200], "pro": pro, "contra": contra})
    roh_weitere = d.get("further")
    weitere: dict = roh_weitere if isinstance(roh_weitere, dict) else {}
    return {"issues": issues[:3], "further": {"pro": aussagen(weitere.get("pro")), "contra": aussagen(weitere.get("contra"))}}


def counts(payload: dict) -> tuple[int, int]:
    """(dafür, dagegen) über Streitpunkte und weitere Argumente."""
    pro = sum(len(i["pro"]) for i in payload.get("issues", [])) + len(payload.get("further", {}).get("pro", []))
    contra = sum(len(i["contra"]) for i in payload.get("issues", [])) + len(payload.get("further", {}).get("contra", []))
    return pro, contra


def zeigen(payload: dict | None) -> bool:
    """Reicht es für den Reiter „Argumente"?"""
    if not payload:
        return False
    pro, contra = counts(payload)
    return pro >= MIN_JE_SEITE and contra >= MIN_JE_SEITE


def fraktionen_zeigen(gruppen: list[dict]) -> bool:
    return len(gruppen) >= MIN_FRAKTIONEN


def generate(title: str, speeches: list[dict], template: dict | None, outcome_note: str | None) -> dict | None:
    """Ein Modellaufruf je Vorgang. ``None`` ohne Stoff oder bei kaputter Antwort."""
    if len(speeches) < 2:
        return None
    nutzer, quellen = build_input(title, speeches, template, outcome_note)
    resp = llm.chat_complete(
        model=MODEL, response_format={"type": "json_object"},
        messages=[{"role": "system", "content": prompts.get("item_arguments_system")},
                  {"role": "user", "content": nutzer}],
        max_tokens=3_000, _feature="item_arguments", _geduld=True, _ersatz=llm.ersatz_fuer(MODEL),
        _tarif="flex")
    return parse(resp.choices[0].message.content or "", quellen)


def view(material: dict, stored: dict | None, protocol_urls: dict[int, str],
         people: dict[int, dict] | None = None) -> dict | None:
    """Was die Punkt-Seite zeigt (``SessionItemDetail.arguments``).

    Fraktionen rechnet sie jedes Mal neu aus den Wortbeiträgen (ohne Modell),
    Argumente kommen aus der Ablage. ``stale``: Seit der Auswertung sind
    Wortbeiträge dazugekommen — gezeigt wird trotzdem, denn jede Aussage
    stimmt weiter mit ihrer Quelle; der nächste Lauf rechnet nach.
    ``people``: speech id → ``{slug, name}`` where the speaker has a person
    page. Looked up on reading, not stored: pages come and spellings change.
    ``None``, wenn weder der eine noch der andere Reiter etwas zu zeigen hat."""
    gruppen = factions(material["speeches"])
    payload = (stored or {}).get("payload") or {"issues": [], "further": {"pro": [], "contra": []}}
    show_args = zeigen(payload)
    show_fr = fraktionen_zeigen(gruppen)
    if not show_args and not show_fr:
        return None
    # Argumente, die vor der Ergänzung aus der Anwesenheitsliste ausgewertet
    # wurden, tragen dort keine Partei — derselbe Beitrag stünde sonst unter
    # „Fraktionen" mit und unter „Argumente" ohne.
    party_by_speech = {s["id"]: faction_of(s.get("party"))[0] for s in material["speeches"] if s.get("party")}

    def mit_url(a: dict) -> dict:
        q = a["source"]
        if q["kind"] == "template":
            # Ältere Auswertungen kennen das PDF noch nicht — dann das der Vorlage ohne Seite.
            url = q.get("doc_url") or (material.get("template") or {}).get("document_url") or ris.template_url(q["id"])
            if q.get("doc_url") and q.get("page"):
                url = f"{url}#page={q['page']}"
        else:
            url = protocol_urls.get(q.get("ksinr") or 0)
            if url and q.get("page"):
                url = f"{url}#page={q['page']}"
        # Eine Vorlage trägt kein eigenes Datum im Bestand; das der ersten
        # Beratung (ältere Auswertungen) wäre ein anderes.
        datum = None if q["kind"] == "template" else a.get("date")
        partei = a.get("party") or (party_by_speech.get(q["id"]) if q["kind"] == "speech" else None)
        person = (people or {}).get(q["id"]) if q["kind"] == "speech" else None
        return {**a, "date": datum, "party": partei, "person": person,
                "source": {"kind": q["kind"], "id": q["id"], "page": q.get("page"), "url": url}}

    pro, contra = counts(payload)
    aktuell = sources_hash([s["id"] for s in material["speeches"]], material["template_number"])
    return {
        "subject_key": material["subject_key"],
        "show_arguments": show_args,
        "issues": [{"question": i["question"], "pro": [mit_url(a) for a in i["pro"]],
                    "contra": [mit_url(a) for a in i["contra"]]} for i in payload["issues"]] if show_args else [],
        "further": {"pro": [mit_url(a) for a in payload["further"]["pro"]],
                    "contra": [mit_url(a) for a in payload["further"]["contra"]]} if show_args
        else {"pro": [], "contra": []},
        "pro_count": pro if show_args else 0,
        "contra_count": contra if show_args else 0,
        "show_factions": show_fr,
        "factions": [{"party": g["party"], "statements": [mit_url(a) for a in g["statements"]]} for g in gruppen]
        if show_fr else [],
        "created_at": (stored or {}).get("created_at"),
        "stale": bool(stored) and stored.get("sources_hash") != aktuell,
    }


def re_nummer(item_number: str | None) -> str:
    return re.sub(r"^\D+", "", item_number or "").strip()
