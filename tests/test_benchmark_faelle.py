"""The case reader for benchmark runs (``kern/benchmark_faelle.py``).

It parses raw results written by thirty scripts in several shapes; the admin
panel compares two runs case by case on its output. A silent misread shows up
as a wrong "A higher / B higher" count, so the reader is held against the
checked-in raw results themselves.
"""
from __future__ import annotations

from collections import Counter

from kern import benchmark_faelle as bf
from kern import benchmarks as bm


def _lauf(benchmark: str, stempel: str) -> dict:
    return next(r for r in bm.load_runs(bm.REPO_RUNS)
                if r["benchmark"] == benchmark and r["id"].split("/")[1].startswith(stempel))


def test_jeder_lesbare_lauf_liefert_eindeutige_faelle_mit_wert_zwischen_0_und_1():
    gelesen = 0
    for r in bm.load_runs(bm.REPO_RUNS):
        if r.get("problems"):
            continue
        f = bf.faelle(r, umgebung="local")
        if not f["available"]:
            assert f["reason"] and not f["cases"], r["id"]
            continue
        gelesen += 1
        doppelt = [k for k, n in Counter(c["id"] for c in f["cases"]).items() if n > 1]
        assert not doppelt, f"{r['id']}: Fall-Ids doppelt {doppelt[:3]} — der Vergleich verbindet über die Id"
        assert all(c["score"] is None or 0 <= c["score"] <= 1 for c in f["cases"]), r["id"]
    assert gelesen > 200


def test_pruefstand_zaehlt_zitierte_erwartete_beschluesse_aus_den_listen():
    # `zitiert_erwartet` is a yes/no in this file; the count must come from the lists.
    f = bf.faelle(_lauf("ki-frage-antwort", "20261008-092354"), umgebung="local")
    stadion = next(c for c in f["cases"] if c["id"] == "stadion")
    assert stadion["score"] == 0.4286
    assert stadion["detail"] == "3 von 7 erwarteten Beschlüssen"
    assert stadion["title"] == "Was wurde zum Stadionneubau an der Maastrichter Straße beschlossen?"


def test_rohergebnis_eines_anderen_servers_wird_benannt_statt_leer_gezeigt():
    lauf = {"benchmark": "ask-gold", "raw": "server:prod:data/eval_gold/x.json"}
    assert bf.faelle(lauf, umgebung="dev") == {
        "available": False, "reason": "Das Rohergebnis liegt nur auf Prod.", "cases": []}
    lauf = {"benchmark": "ask-gold", "raw": "../../etc/passwd.json"}
    assert bf.faelle(lauf, umgebung="local")["reason"] == "Das Rohergebnis fehlt auf diesem Server."
