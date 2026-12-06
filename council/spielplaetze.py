"""Spielplatz-Bewertungen der Stadt — je Spielplatz ein Steckbrief.

Die Stadt hat für die Spielleitplanung 2026 jeden öffentlichen Spielplatz nach fünf Merkmalen
bewertet (Größe, Geräte, Erlebniseigenschaften, Altersgruppe, Inklusion) und ihn danach einem Typ
zugeordnet. Die Tabelle steht im Anhang 14.1 der Planung (Anlage 306889 zu Vorlage 26/0255); eingelesen
und gegen vier Proben gehalten von ``scripts/spielplaetze.py`` nach ``council/spielplaetze.json``
(eingecheckt).

**Die Punktzahl ist die der Stadt.** Hier wird nichts umgerechnet, gerankt oder gefärbt. Die Quelle ist
der **Entwurf** des Anhangs: Die Anlagenliste der Vorlage kennt keine andere Fassung.

**Warum nicht ``council/plan_lists/``.** Dieser Mechanismus gibt eine Tabelle Zeile für Zeile als Zellen
aus; die Plan-Seite zeigt sie ungefragt als eigene Liste. Ein Spielplatz braucht aber benannte Felder
(Punkte je Merkmal, Schul-Punktzahl, Unterbezirk), eine Zuordnung zu den Ortsbereichen und seine Proben
— und eine 170-zeilige Tabelle wäre ohne Gestaltung auf der Plan-Seite zu sehen. Vorbild ist
``council/stadterneuerung.py``: eine eigene eingecheckte Datei, die die Seiten gezielt abrufen.
"""
from __future__ import annotations

import json
import re
from functools import cache
from pathlib import Path

from council import ris

FILE = Path(__file__).resolve().parent / "spielplaetze.json"

PLAN_KEY = "spielleitplanung"
DOCUMENT = {"document_id": 306889, "template": "26/0255", "decision_id": 20962,
            "label": "Entwurf des Anhangs zur Spielleitplanung 2026", "section": "Anhang 14.1"}
RULES_DOCUMENT = {"document_id": 306888, "template": "26/0255",
                  "label": "Entwurf Gesamttext Spielleitplanung 2026", "section": "Kapitel 6.5"}
SUBDISTRICT_SOURCE = {
    "label": "Statistische Unterbezirke, Open Data der Stadt Oldenburg (ODbL)",
    "url": "https://opendata.oldenburg.de/dataset/statistische-unterbezirke"}

#: Typ nach Gesamtpunktzahl (Gesamttext 6.5), von oben nach unten.
SCORE_TYPES: tuple[tuple[int, str], ...] = (
    (15, "Stadtteilspielplatz"), (12, "Stadtviertelspielplatz"), (9, "Quartiersspielplatz"),
    (2, "Nachbarschaftsspielplatz"))
SCORED_TYPES = tuple(name for _low, name in SCORE_TYPES)
#: Die sieben Typen der Planung, größte Versorgungsfunktion zuerst.
TYPE_ORDER = SCORED_TYPES + ("Ballspielfläche", "Spielpunkt", "Outdoorfitness")

#: Ab diesem Flächenanteil gehört ein Unterbezirk zu einem Ortsbereich (wie bei den Stadterneuerungsgebieten).
SHARE_MIN = 0.3


@cache
def data() -> dict:
    if not FILE.exists():
        return {"playgrounds": [], "subdistricts": {}, "rejected": []}
    return json.loads(FILE.read_text(encoding="utf-8"))


def source_url(page: int | None = None) -> str:
    url = ris.file_url(DOCUMENT["document_id"])
    return f"{url}#page={page}" if page else url


def fold(text: str) -> str:
    text = (text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def entry(row: dict) -> dict:
    """Ein Spielplatz, wie ihn Seite, KI-Frage und MCP ausgeben: die Felder der Stadt, mit Beleg."""
    d = data()
    sub = d["subdistricts"].get(str(row["subdistrict"]), {})
    return {**row, "source_label": DOCUMENT["label"], "source_url": source_url(row["page"]),
            "subdistrict_places": dict(sub.get("places", {}))}


def all_entries() -> list[dict]:
    return [entry(r) for r in data()["playgrounds"]]


def in_place(place_id: str, share_min: float = SHARE_MIN) -> list[dict]:
    """Die Spielplätze in Unterbezirken, von deren Fläche mindestens ``share_min`` im Ortsbereich liegt.
    Der Anteil steht je Eintrag dabei (``place_share``) — er ist gemessen, nicht die Angabe der Stadt."""
    out = []
    for e in all_entries():
        share = e["subdistrict_places"].get(place_id, 0)
        if share >= share_min:
            out.append({**e, "place_share": share})
    return out


#: Zusätze in Klammern, die kein Name sind.
_NOT_NAMES = frozenset({"aussenstelle"})


@cache
def _place_keys() -> frozenset[str]:
    from council import places
    return frozenset(fold(v) for p in places.all_places() for v in (p.name, *p.aliases))


def _core_names(name: str) -> list[str]:
    """Die Namen, unter denen man einen Spielplatz fragt: ohne „GS“, getrennt an „/“, Komma und Klammern."""
    out = []
    for part in re.split(r"\s*/\s*|\(|\)|,", name):
        key = re.sub(r"^(gs|igs|kath|schule an der|schule)\s+", "", fold(part)).strip()
        # „IGS Kreyenbrück“ heißt nach dem Ort: Wer nach Kreyenbrück fragt, fragt nicht nach diesem Platz.
        if len(key) >= 6 and key not in _place_keys() and key not in _NOT_NAMES:
            out.append(key)
    return out


def find_by_name(question: str) -> list[dict]:
    """Spielplätze, deren Name in der Frage steht („Kampstraße“, „Wallschule“)."""
    q = f" {fold(question)} "
    return [e for e in all_entries() if any(f" {core} " in q for core in _core_names(e["name"]))]


#: Wörter, an denen eine Frage nach Spielplätzen zu erkennen ist (gefaltet).
_ASK = re.compile(r"\b(spielplaetze?|spielplatz\w*|spielpunkte?|spielflaeche\w*|ballspielflaeche\w*|"
                  r"outdoorfitness|bolzplaetze?|bolzplatz|spielleitplanung\w*|spielgeraet\w*)\b")
_TYPE_WORDS = (("stadtteilspielplatz", "Stadtteilspielplatz"), ("stadtviertelspielplatz", "Stadtviertelspielplatz"),
               ("quartiersspielplatz", "Quartiersspielplatz"), ("nachbarschaftsspielplatz", "Nachbarschaftsspielplatz"),
               ("ballspielflaeche", "Ballspielfläche"), ("bolzplatz", "Ballspielfläche"), ("spielpunkt", "Spielpunkt"),
               ("outdoorfitness", "Outdoorfitness"))


def playground_question(*questions: str) -> bool:
    return any(_ASK.search(fold(q or "")) for q in questions)


def _place_ids(text: str) -> list[str]:
    from council import places
    out: list[str] = []
    for p in places.find_mentions(text or "", max_n=3):
        for primary in places.primary_parents(p):
            if primary.id not in out:
                out.append(primary.id)
    return out


MAX_ROWS = 40


def search(*, name: str = "", place: str = "", type: str = "", min_inclusion: int = 0,
           limit: int = MAX_ROWS) -> dict:
    """Spielplätze nach Name, Ortsbereich, Typ und Inklusionspunkten. Ohne jede Angabe: die Zählung je Typ.

    ``place`` darf ein Ortsname sein; gemessen wird am Unterbezirk (s. :func:`in_place`)."""
    entries = all_entries()
    out: dict = {"filters": {}, "places": []}
    if name.strip():
        entries = [e for e in find_by_name(name)] or [
            e for e in entries if fold(name) and fold(name) in fold(e["name"])]
        out["filters"]["name"] = name.strip()
    place_ids = _place_ids(place) if place.strip() else []
    if place.strip():
        out["filters"]["place"] = place.strip()
        out["places"] = place_ids
        if place_ids:
            wanted = {e["code"]: e for pid in place_ids for e in in_place(pid)}
            entries = [wanted[e["code"]] for e in entries if e["code"] in wanted]
        else:
            entries = []
    if type.strip():
        key = fold(type)
        kind = next((t for w, t in _TYPE_WORDS if w in key), None)
        out["filters"]["type"] = kind or type.strip()
        entries = [e for e in entries if e["type"] == kind] if kind else []
    if min_inclusion > 0:
        out["filters"]["min_inclusion"] = min_inclusion
        entries = [e for e in entries if e["scored"] and e["inclusion_points"] >= min_inclusion]
        entries.sort(key=lambda e: (-e["inclusion_points"], e["code"]))
    if not out["filters"]:
        entries = []  # ohne Angabe nur die Zählung — 166 Zeilen gehören in keinen Kontext
    out["total"] = len(entries)
    out["matches"] = entries[: max(1, limit)]
    d = data()
    out["counts"] = {t: sum(1 for r in d["playgrounds"] if r["type"] == t) for t in TYPE_ORDER}
    out["source"] = {"label": DOCUMENT["label"], "url": source_url(), "template": DOCUMENT["template"],
                     "status": "Entwurf; die Spielleitplanung 2026 hat der Rat am 01.06.2026 beschlossen"}
    return out


def _n(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def line(e: dict) -> str:
    """Eine Zeile je Spielplatz, so wie die Stadt sie führt."""
    head = f"{e['code']} {e['name']} (Unterbezirk {e['subdistrict']}, {e['type']})"
    if not e["scored"]:
        bits = []
        if e["area_m2"] is not None:
            bits.append(f"{_n(e['area_m2'])} m²")
        bits.append("nicht bewertet (Typ ohne Punktzahl)")
        return f"- {head}: " + ", ".join(bits)
    school = (f"; Schulhof: Punktzahl Schulen {e['school_score']}, Punktzahl gesamt {e['score']} (gilt für den Typ)"
              if e["school_score"] is not None else f"; Punktzahl {e['score']} von 18")
    return (f"- {head}: Fläche {_n(e['area_m2'])} m², {e['devices']} Geräte, {e['experiences']} Erlebniseigenschaften; "
            f"Punkte je Merkmal: Größe {e['area_points']}, Geräte {e['device_points']}, "
            f"Erlebniseigenschaften {e['experience_points']}, Altersgruppe {e['age_points']}, "
            f"Inklusion {e['inclusion_points']} (von 2){school}")


def prompt_block(question: str, *questions: str) -> str:
    """Der Baustein für die KI-Frage: leer, wenn die Frage keine nach Spielplätzen ist."""
    texts = (question, *questions)
    if not playground_question(*texts) and not any(find_by_name(t) and "spielpl" in fold(t) for t in texts):
        return ""
    joined = " ".join(t for t in texts if t)
    folded = fold(joined)
    kind = next((t for w, t in _TYPE_WORDS if w in folded), "")
    place = ", ".join(_place_ids(joined))
    names = find_by_name(joined)
    res = search(name=joined if names else "", place=place, type=kind,
                 min_inclusion=1 if "inklusi" in folded or "barrierefrei" in folded else 0)
    return render(res, names_found=bool(names), place_ids=_place_ids(joined))


def render(res: dict, names_found: bool = False, place_ids: list[str] | None = None) -> str:
    from council import places
    src = res["source"]
    out = ["\nSPIELPLATZ-BEWERTUNGEN DER STADT (Quelle: " + f"{src['label']}, Anhang 14.1, {src['url']}; {src['status']}). "
           "Nie mit [id] zitieren — nenne die Quelle im Satz.",
           "Die Punktzahlen sind die der Stadt (Größe 0–4, Geräte 0–4, Erlebniseigenschaften 1–4, Altersgruppe 1–4, "
           "Inklusion 0–2; höchstens 18). Typ: 15–18 Stadtteil-, 12–14 Stadtviertel-, 9–11 Quartiers-, "
           "2–8 Nachbarschaftsspielplatz; Schulhöfe zählen mit der „Punktzahl gesamt“. Spielpunkte, Ballspielflächen "
           "und Outdoorfitness haben keine Punktzahl. Keine Rangliste daraus bilden."]
    if res["places"]:
        names = ", ".join(p.name for pid in res["places"] if (p := places.resolve(pid)))
        out.append(f"Die Stadt nennt nur die Nummer des statistischen Unterbezirks. Gezeigt sind die Spielplätze in Unterbezirken, "
                   f"von deren Fläche mindestens {int(SHARE_MIN * 100)} % im Ortsbereich {names} liegen "
                   "(Anteil von Ratslotse gemessen, kein Wort der Stadt) — am Rand kann ein Platz im Nachbarort liegen.")
    elif res["filters"].get("place"):
        out.append("Der genannte Ort ist kein Ortsbereich von Ratslotse; nach Unterbezirken kann nicht gefiltert werden.")
    if not res["matches"] and res["filters"]:
        out.append("Dazu steht in der Tabelle der Stadt kein Spielplatz.")
    for e in res["matches"]:
        extra = f" [Unterbezirk zu {int(e['place_share'] * 100)} % im Ortsbereich]" if "place_share" in e else ""
        out.append(line(e) + extra + f" — S. {e['page']}")
    if res["total"] > len(res["matches"]):
        out.append(f"… und {res['total'] - len(res['matches'])} weitere (nach Ort oder Typ eingrenzen).")
    if not res["filters"]:
        total = sum(res["counts"].values())
        out.append(f"Die Tabelle führt {total} Zeilen: " + ", ".join(f"{n} {t}" for t, n in res["counts"].items()) + ".")
    return "\n".join(out) + "\n"


def page_block(plan_key: str) -> dict | None:
    """Der Block „Spielplätze“ der Plan-Seite (``council/plan_pages.py``): jede Zeile der Stadt mit den
    Feldern, die die Seite aufklappt. ``None``: Der Plan hat keine Bewertungen."""
    if plan_key != PLAN_KEY or not data()["playgrounds"]:
        return None
    rows = data()["playgrounds"]
    items = [{
        "code": r["code"], "name": r["name"], "area": r["code"][0], "type": r["type"],
        "subdistrict": r["subdistrict"], "scored": r["scored"], "area_m2": r["area_m2"],
        "score": r["score"], "school_score": r["school_score"],
        "area_points": r["area_points"], "devices": r["devices"], "device_points": r["device_points"],
        "experiences": r["experiences"], "experience_points": r["experience_points"],
        "age_points": r["age_points"], "inclusion_points": r["inclusion_points"],
        "page": r["page"], "source_url": source_url(r["page"])} for r in rows]
    return {
        "title": "Spielplätze", "source_label": DOCUMENT["label"], "source_url": source_url(),
        "types": [{"type": t, "count": sum(1 for r in rows if r["type"] == t)} for t in TYPE_ORDER],
        "areas": [{"area": a, "count": sum(1 for r in rows if r["code"][0] == a)}
                  for a in sorted({r["code"][0] for r in rows})],
        "max_score": 18, "items": items}
