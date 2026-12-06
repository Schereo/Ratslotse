#!/usr/bin/env python3
"""Spielplatz-Bewertungen der Stadt aus dem Anhang zur Spielleitplanung 2026 einlesen.

Quelle: Anlage 306889 („Entwurf Anhang Spielplatzleitplanung“, 30 S.) zur Vorlage 26/0255, Anhang
14.1 „Bewertung der Spielplätze nach Typen“, S. 3–6. Dazu Anhang 14.4 („Flächenanalyse“, S. 18–19)
als Gegenprobe und — für die Bewertungsregeln — Anlage 306888 (Gesamttext, Kapitel 6.5, S. 22–24).
Der Rat hat die Spielleitplanung am 01.06.2026 beschlossen (Beschluss 20962); die Anlagenliste der
Vorlage kennt nur diese Entwurfs-Fassungen, deshalb heißt die Quelle überall „Entwurf“.

Geschrieben wird ``council/spielplaetze.json`` (eingecheckt). Gelesen wird die Tabelle Zeile für Zeile;
**eine Zeile, deren Probe nicht aufgeht, wird nicht übernommen, sondern gemeldet**:

1. Die fünf Kriterien-Punkte (Größe, Geräte, Erlebnis, Altersgruppe, Inklusion) ergeben die Summe.
   Bei Schulhöfen steht sie in der Spalte „Punktzahl Schulen“, in „Punktzahl gesamt“ steht dann der
   Wert nach Abschlag (``round(0,8 × Summe)``, so gemessen — die Planung erklärt den Faktor nicht).
2. Der Typ folgt aus „Punktzahl gesamt“: 15–18 Stadtteil-, 12–14 Stadtviertel-, 9–11 Quartiers-,
   2–8 Nachbarschaftsspielplatz (Gesamttext 6.5).
3. Jede Kriterien-Punktzahl folgt aus der Rohzahl daneben (Größe, Geräte, Erlebniseigenschaften).
4. Der Unterbezirk gehört zu einem der 55 statistischen Unterbezirke (Open Data der Stadt), und je
   Unterbezirk stimmen Zahl und Fläche der Spielplätze mit der Flächenanalyse (14.4) überein.

Spielpunkte, Ballspielflächen und Outdoorfitness werden nicht bewertet (Gesamttext 6.5); sie tragen
nur, was in ihrer Zeile steht.

Die Unterbezirke haben in den Open Data keine Namen, nur Nummern und Umrisse. Deshalb wird je
Unterbezirk der Flächenanteil in jedem Ortsbereich von Ratslotse gerechnet (Umrisse der Stadt,
Lizenz ODbL) — keine geratene Zuordnung, sondern ein gemessener Anteil.

    python scripts/spielplaetze.py            # lesen, prüfen, schreiben
    python scripts/spielplaetze.py --trocken  # lesen und prüfen, nichts schreiben
    python scripts/spielplaetze.py --pruefen  # eingecheckte Datei prüfen (ohne PDF und Netz)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL))
sys.path.insert(0, str(WURZEL / "scripts"))

from council import geo, places, spielplaetze  # noqa: E402

CACHE = Path.home() / ".cache" / "ratslotse" / "plan-quellen"
USER_AGENT = "Ratslotse/1.0 (+https://ratslotse.de; Pläne der Stadt)"
UB_URL = "https://opendata.oldenburg.de/sites/default/files/FD402_Unterbezirke_WGS84.json"
UB_FILE = CACHE / "opendata" / "FD402_Unterbezirke_WGS84.json"

#: Anlage 306889, Anhang 14.1 steht auf diesen Seiten (1-basiert), Anhang 14.4 auf diesen.
TABLE_PAGES = (3, 6)
AREA_PAGES = (18, 19)

NUMBER = re.compile(r"^\d+(?:\.\d{3})*$")
ROW = re.compile(r"^([A-F]\d{2}) (\d{2}) (.+)$")


def number(token: str) -> int:
    return int(token.replace(".", ""))


def points_for_area(m2: int) -> int:
    """Gesamttext 6.5: ≥ 10.000 = 4, ab 6.000 = 3, ab 3.000 = 2, ab 500 = 1, darunter 0. Die Planung
    schreibt „≤ 500 = 0“ und „500 – 2.999 = 1“; die Tabelle wertet 500 m² (B01, D23) mit 1."""
    return 4 if m2 >= 10_000 else 3 if m2 >= 6_000 else 2 if m2 >= 3_000 else 1 if m2 >= 500 else 0


def points_for_devices(n: int) -> int:
    """„mehr als 15 = 4“ — die Tabelle wertet 15 Geräte (B05, A12) mit 4."""
    return 4 if n >= 15 else 3 if n >= 10 else 2 if n >= 5 else 1 if n >= 1 else 0


def points_for_experiences(n: int) -> int:
    return 4 if n >= 20 else 3 if n >= 13 else 2 if n >= 7 else 1 if n >= 1 else 0


def type_for_score(score: int) -> str | None:
    for low, name in spielplaetze.SCORE_TYPES:
        if score >= low:
            return name
    return None


# ── Text ────────────────────────────────────────────────────────────────────

def holen(document_id: int) -> Path:
    from plan_massnahmen import holen as _holen
    return _holen(document_id)


def pages(document_id: int) -> list[str]:
    import pypdf
    return [p.extract_text() or "" for p in pypdf.PdfReader(str(holen(document_id))).pages]


def parse_row(code: str, subdistrict: int, rest: str) -> dict | str:
    """Eine Tabellenzeile → Felder, oder der Grund, warum sie nicht lesbar ist."""
    kind = next((t for t in spielplaetze.TYPE_ORDER if rest.endswith(t)), None)
    if kind is None:
        return "Typ am Zeilenende nicht erkannt"
    tokens = rest[: -len(kind)].split()
    nums: list[int] = []
    while tokens and NUMBER.match(tokens[-1]):
        nums.insert(0, number(tokens.pop()))
    name = " ".join(tokens).strip()
    if not name:
        return "ohne Bezeichnung"
    row: dict = {"code": code, "subdistrict": subdistrict, "name": name, "type": kind,
                 "scored": kind in spielplaetze.SCORED_TYPES}
    if row["scored"]:
        if len(nums) not in (9, 10):
            return f"{len(nums)} Zahlen statt 9 oder 10"
        area, p_area, devices, p_dev, exp, p_exp, p_age, p_inc = nums[:8]
        row.update(area_m2=area, area_points=p_area, devices=devices, device_points=p_dev,
                   experiences=exp, experience_points=p_exp, age_points=p_age, inclusion_points=p_inc)
        if len(nums) == 10:
            row["school_score"], row["score"] = nums[8], nums[9]
        else:
            row["school_score"], row["score"] = None, nums[8]
        return row
    # Ballspielfläche, Outdoorfitness, Spielpunkt: unbewertet, Zahlen sind selten und stehen in
    # Spalten, die sich nur an der Lage (nicht am Text) erkennen lassen. Gemessen am Layout der
    # Seiten: eine einzelne 0 steht in „Kriterien Größe“ (D13, D27, F40: Trimmpfad ohne Fläche), jede
    # andere einzelne Zahl in „Größe in m²“ (A13, E26 …).
    row.update(area_m2=None, area_points=None, devices=None, device_points=None, experiences=None,
               experience_points=None, age_points=None, inclusion_points=None, school_score=None, score=None)
    if len(nums) == 2:
        row["area_m2"], row["area_points"] = nums
    elif len(nums) == 1:
        if nums[0] == 0:
            row["area_points"] = 0
        elif nums[0] >= 100:
            row["area_m2"] = nums[0]
        else:
            return f"einzelne Zahl {nums[0]} nicht zuzuordnen"
    elif len(nums) > 2:
        return f"{len(nums)} Zahlen bei einem unbewerteten Typ"
    return row


def read_rows(doc_pages: list[str]) -> tuple[list[dict], list[dict]]:
    """(übernommen vorläufig, abgewiesen) — abgewiesen sind Zeilen, die nicht lesbar sind."""
    rows, rejected = [], []
    first, last = TABLE_PAGES
    for number_, text in enumerate(doc_pages[first - 1:last], first):
        for line in text.splitlines():
            line = " ".join(line.split())
            m = ROW.match(line)
            if not m:
                continue
            parsed = parse_row(m.group(1), int(m.group(2)), m.group(3))
            if isinstance(parsed, str):
                rejected.append({"code": m.group(1), "page": number_, "line": line, "reason": parsed})
            else:
                parsed["page"] = number_
                rows.append(parsed)
    return rows, rejected


def read_area_table(doc_pages: list[str]) -> dict[int, dict]:
    """Anhang 14.4: je Unterbezirk Bezirk, Zahl der Spielplätze und Ist-Fläche (m²)."""
    out: dict[int, dict] = {}
    for text in doc_pages[AREA_PAGES[0] - 1: AREA_PAGES[1]]:
        for line in text.splitlines():
            m = re.match(r"^([A-F])(?: \(B\))? (\d{2}) (\d+) (\d[\d.]*) (\d[\d.]*) (-|\d[\d.]*) ", " ".join(line.split()) + " ")
            if m:
                ist = 0 if m.group(6) == "-" else number(m.group(6))
                out[int(m.group(2))] = {"letter": m.group(1), "count": int(m.group(3)), "area_m2": ist}
    return out


# ── Proben ──────────────────────────────────────────────────────────────────

def probe_row(row: dict) -> list[str]:
    """Die Proben 1–3 für eine bewertete Zeile; leer = in Ordnung."""
    if not row["scored"]:
        return []
    bad = []
    parts = (row["area_points"], row["device_points"], row["experience_points"], row["age_points"],
             row["inclusion_points"])
    total = sum(parts)
    school = row["school_score"]
    if school is None:
        if total != row["score"]:
            bad.append(f"Summe der Kriterien {total} ≠ Punktzahl {row['score']}")
    else:
        if total != school:
            bad.append(f"Summe der Kriterien {total} ≠ Punktzahl Schulen {school}")
        if row["score"] != int(0.8 * school + 0.5):
            bad.append(f"Punktzahl gesamt {row['score']} ≠ 0,8 × {school} gerundet")
    if type_for_score(row["score"]) != row["type"]:
        bad.append(f"Punktzahl {row['score']} ergibt {type_for_score(row['score'])}, die Tabelle sagt {row['type']}")
    for label, raw, given, rule in (("Größe", row["area_m2"], row["area_points"], points_for_area),
                                    ("Geräte", row["devices"], row["device_points"], points_for_devices),
                                    ("Erlebnis", row["experiences"], row["experience_points"], points_for_experiences)):
        if rule(raw) != given:
            bad.append(f"{label}: {raw} ergibt {rule(raw)} Punkte, die Tabelle sagt {given}")
    if not 1 <= row["age_points"] <= 4:
        bad.append(f"Altersgruppe {row['age_points']} außerhalb 1–4")
    if not 0 <= row["inclusion_points"] <= 2:
        bad.append(f"Inklusion {row['inclusion_points']} außerhalb 0–2")
    return bad


def probe_subdistricts(rows: list[dict], area_table: dict[int, dict], known: set[int]) -> list[str]:
    """Probe 4: Unterbezirk bekannt; Zahl und Fläche je Unterbezirk wie in Anhang 14.4 (dort zählen
    Spielplätze, Schulhöfe und Ballspielflächen, nicht Spielpunkte und Outdoorfitness)."""
    bad = []
    for r in rows:
        if r["subdistrict"] not in known:
            bad.append(f"{r['code']}: Unterbezirk {r['subdistrict']} gibt es nicht")
    counted = [r for r in rows if r["type"] not in ("Spielpunkt", "Outdoorfitness")]
    for ub, ref in sorted(area_table.items()):
        mine = [r for r in counted if r["subdistrict"] == ub]
        area = sum(r["area_m2"] or 0 for r in mine)
        if len(mine) != ref["count"] or area != ref["area_m2"]:
            bad.append(f"Unterbezirk {ub}: Tabelle 14.1 hat {len(mine)} Plätze mit {area} m², "
                       f"Anhang 14.4 nennt {ref['count']} mit {ref['area_m2']} m² "
                       f"({', '.join(r['code'] for r in mine)})")
        letters = {r["code"][0] for r in rows if r["subdistrict"] == ub}
        if letters - {ref["letter"]}:
            bad.append(f"Unterbezirk {ub}: Buchstabe {sorted(letters)} ≠ {ref['letter']} in 14.4")
    return bad


# ── Unterbezirke ────────────────────────────────────────────────────────────

def _ub_polygons() -> dict[int, tuple[int, list]]:
    if not UB_FILE.exists():
        UB_FILE.parent.mkdir(parents=True, exist_ok=True)
        time.sleep(1)
        req = urllib.request.Request(UB_URL, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=60) as r:
            UB_FILE.write_bytes(r.read())
    out = {}
    for f in json.loads(UB_FILE.read_text(encoding="utf-8"))["features"]:
        p, g = f["properties"], f["geometry"]
        out[int(p["Unterbezir"])] = (int(p["Stadtbezir"]),
                                     [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"])
    return out


def _in_ring(lon: float, lat: float, ring: list) -> bool:
    inside, j = False, len(ring) - 1
    for i in range(len(ring)):
        (xi, yi), (xj, yj) = ring[i][:2], ring[j][:2]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def subdistrict_shares(polys: list, step_lon: float = 0.0004, step_lat: float = 0.00028) -> dict[str, float]:
    """Flächenanteil eines Unterbezirks je Ortsbereich — Raster aus rund 30-m-Zellen. Der Rest liegt
    außerhalb der Ortsbereichs-Umrisse."""
    xs = [p[0] for poly in polys for ring in poly for p in ring]
    ys = [p[1] for poly in polys for ring in poly for p in ring]
    by_name = {p.name: p.id for p in places.primary_places()}
    votes: dict[str, int] = {}
    cells = 0
    x = min(xs) + step_lon / 2
    while x < max(xs):
        y = min(ys) + step_lat / 2
        while y < max(ys):
            if any(_in_ring(x, y, poly[0]) and not any(_in_ring(x, y, h) for h in poly[1:]) for poly in polys):
                cells += 1
                name = geo.ortsbereich_for(y, x)
                if name in by_name:
                    votes[by_name[name]] = votes.get(by_name[name], 0) + 1
            y += step_lat
        x += step_lon
    return {k: round(v / cells, 2) for k, v in sorted(votes.items(), key=lambda kv: -kv[1]) if v / cells >= 0.02}


# ── Schreiben und Prüfen ────────────────────────────────────────────────────

def build(today: str | None = None) -> tuple[dict, list[dict], list[str]]:
    doc_pages = pages(spielplaetze.DOCUMENT["document_id"])
    rows, rejected = read_rows(doc_pages)
    kept = []
    for row in rows:
        bad = probe_row(row)
        if bad:
            rejected.append({"code": row["code"], "page": row["page"], "line": row["name"], "reason": "; ".join(bad)})
        else:
            kept.append(row)
    area_table = read_area_table(doc_pages)
    polygons = _ub_polygons()
    warnings = probe_subdistricts(kept, area_table, set(polygons))
    sub = {}
    for ub in sorted({r["subdistrict"] for r in kept}):
        district, polys = polygons[ub]
        sub[str(ub)] = {"letter": area_table.get(ub, {}).get("letter"), "statistical_district": district,
                        "places": subdistrict_shares(polys)}
    data = {
        "plan": "spielleitplanung", "generated": today or dt.date.today().isoformat(),
        "method": ("Tabelle Zeile für Zeile aus dem Text der Anlage gelesen (scripts/spielplaetze.py); jede Zeile besteht "
                   "vier Proben, sonst steht sie unter „rejected“. Anteile der Unterbezirke an den Ortsbereichen: "
                   "Raster über die Umrisse der Stadt."),
        "document": dict(spielplaetze.DOCUMENT), "rules_document": dict(spielplaetze.RULES_DOCUMENT),
        "subdistrict_source": dict(spielplaetze.SUBDISTRICT_SOURCE),
        "subdistricts": sub, "playgrounds": kept, "rejected": rejected,
    }
    return data, rejected, warnings


def check(data: dict) -> list[str]:
    """Die Proben gegen die eingecheckte Datei — ohne PDF und ohne Netz."""
    problems = []
    primary = {p.id for p in places.primary_places()}
    rows = data.get("playgrounds", [])
    codes = [r["code"] for r in rows]
    if len(set(codes)) != len(codes):
        problems.append(f"doppelte Nummern: {[c for c, n in Counter(codes).items() if n > 1]}")
    if data.get("rejected"):
        problems.append(f"{len(data['rejected'])} abgewiesene Zeilen stehen in der Datei: "
                        f"{[r['code'] for r in data['rejected']]}")
    for r in rows:
        problems += [f"{r['code']}: {p}" for p in probe_row(r)]
        if r["type"] not in spielplaetze.TYPE_ORDER:
            problems.append(f"{r['code']}: Typ {r['type']}")
        if str(r["subdistrict"]) not in data["subdistricts"]:
            problems.append(f"{r['code']}: Unterbezirk {r['subdistrict']} fehlt")
        if not TABLE_PAGES[0] <= r["page"] <= TABLE_PAGES[1]:
            problems.append(f"{r['code']}: Seite {r['page']}")
        if r["code"][0] != data["subdistricts"].get(str(r["subdistrict"]), {}).get("letter"):
            problems.append(f"{r['code']}: Buchstabe passt nicht zum Unterbezirk {r['subdistrict']}")
    for ub, entry in data["subdistricts"].items():
        if not set(entry["places"]) <= primary:
            problems.append(f"Unterbezirk {ub}: unbekannter Ortsbereich")
        if not 0.5 <= sum(entry["places"].values()) <= 1.02:
            problems.append(f"Unterbezirk {ub}: Anteile ergeben {sum(entry['places'].values()):.2f}")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--pruefen", action="store_true")
    ap.add_argument("--trocken", action="store_true")
    args = ap.parse_args(argv)
    if args.pruefen:
        problems = check(spielplaetze.data())
        print("\n".join(problems) or f"✓ {len(spielplaetze.data()['playgrounds'])} Zeilen passen")
        return 1 if problems else 0
    data, rejected, warnings = build()
    types = Counter(r["type"] for r in data["playgrounds"])
    print(f"gelesen: {len(data['playgrounds']) + len(rejected)}, übernommen: {len(data['playgrounds'])}, "
          f"abgewiesen: {len(rejected)}")
    for t in spielplaetze.TYPE_ORDER:
        print(f"   {t:25s} {types.get(t, 0)}")
    for r in rejected:
        print(f"ABGEWIESEN {r['code']} (S. {r['page']}): {r['reason']}  [{r['line']}]")
    for w in warnings:
        print("GEGENPROBE", w)
    problems = check({**data, "rejected": []})
    if problems or warnings:
        print("\n".join(problems))
        return 1
    if args.trocken:
        return 0
    spielplaetze.FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"geschrieben: {spielplaetze.FILE.relative_to(WURZEL)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
