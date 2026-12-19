"""LLM-Kosten-Dashboard (Admin 21a): Verlauf, Monat, Hochrechnung, Budget-Ampel."""
from __future__ import annotations

import calendar
from datetime import date, timedelta, UTC

import pytest

from kern import usage


@pytest.fixture
def usage_db(tmp_path, monkeypatch):
    db = tmp_path / "ratslotse.sqlite"
    monkeypatch.setenv("RATSLOTSE_SQLITE", str(db))
    return db


def _insert(db, ts: str, feature: str, model: str, pin: int, pout: int):
    import sqlite3
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS llm_usage (id INTEGER PRIMARY KEY, ts TEXT NOT NULL "
        "DEFAULT (datetime('now')), feature TEXT NOT NULL, model TEXT, "
        "prompt_tokens INTEGER, completion_tokens INTEGER)")
    conn.execute("INSERT INTO llm_usage(ts, feature, model, prompt_tokens, completion_tokens) "
                 "VALUES (?,?,?,?,?)", (ts, feature, model, pin, pout))
    conn.commit()
    conn.close()


def test_cost_timeseries_is_gap_filled_and_ordered(usage_db):
    today = date.today()
    # Zwei Tage mit Nutzung, dazwischen eine Lücke.
    _insert(usage_db, f"{today - timedelta(days=2)} 10:00:00", "qa_antwort", "openai/gpt-4o", 1_000_000, 0)
    _insert(usage_db, f"{today} 09:00:00", "qa_antwort", "openai/gpt-4o", 0, 1_000_000)
    series = usage.cost_timeseries(days=3)
    assert [d["date"] for d in series] == [
        (today - timedelta(days=2)).isoformat(),
        (today - timedelta(days=1)).isoformat(),
        today.isoformat(),
    ]
    assert series[0]["cost"] == pytest.approx(2.5)   # 1M input × $2.50
    assert series[1]["cost"] == 0.0 and series[1]["calls"] == 0  # Lücke aufgefüllt
    assert series[2]["cost"] == pytest.approx(10.0)  # 1M output × $10.00


def test_dashboard_projection_and_budget_levels(usage_db):
    today = date.today()
    # Eine Zeile heute → Monatskosten = heutige Kosten.
    _insert(usage_db, f"{today} 08:00:00", "protokoll_extraktion", "openai/gpt-4o", 4_000_000, 0)  # $10
    d = usage.dashboard(budget_monthly=40.0)
    assert d["cost_month"] == pytest.approx(10.0)
    # Hochrechnung: 10 / heutiger-Tag × Monatstage.
    month_days = calendar.monthrange(today.year, today.month)[1]
    assert d["projected_month"] == pytest.approx(round(10.0 / today.day * month_days, 2))
    assert d["budget_pct"] == round(100 * 10.0 / 40.0)
    assert d["budget_level"] == ("ok" if d["budget_pct"] < 80 else "warn" if d["budget_pct"] < 100 else "over")
    # Feature-Aggregat bleibt erhalten.
    assert d["features"] and d["features"][0]["feature"] == "protokoll_extraktion"


def test_budget_ampel_thresholds(usage_db):
    today = date.today()
    _insert(usage_db, f"{today} 08:00:00", "qa_antwort", "openai/gpt-4o", 4_000_000, 0)  # $10
    assert usage.dashboard(budget_monthly=100.0)["budget_level"] == "ok"    # 10 %
    assert usage.dashboard(budget_monthly=12.0)["budget_level"] == "warn"   # 83 %
    assert usage.dashboard(budget_monthly=8.0)["budget_level"] == "over"    # 125 %


# ---- Echte OpenRouter-Kosten (cost_usd) vs. PRICES-Schätzung ----------------

def test_summary_bevorzugt_echte_kosten(usage_db):
    # Eine Zeile MIT echtem Kostenwert (weit unter der Schätzung) und eine
    # Alt-Zeile ohne — die Summe muss echt + geschätzt mischen.
    usage.record("qa_antwort", "openai/gpt-4o", 1_000_000, 0, cost_usd=0.5)
    usage.record("qa_antwort", "openai/gpt-4o", 1_000_000, 0)  # ohne → Schätzung 2.5
    s = usage.summary()
    f = next(x for x in s["features"] if x["feature"] == "qa_antwort")
    assert f["cost"] == pytest.approx(3.0)


def test_timeseries_bevorzugt_echte_kosten(usage_db):
    from datetime import date
    usage.record("qa_antwort", "openai/gpt-4o", 1_000_000, 0, cost_usd=0.25)
    heute = next(d for d in usage.cost_timeseries(days=1) if d["date"] == date.today().isoformat())
    assert heute["cost"] == pytest.approx(0.25)


def test_record_ohne_cost_bleibt_kompatibel(usage_db):
    usage.record("qa_antwort", "unbekanntes/modell", 100, 100)  # kein Preis, kein cost
    s = usage.summary()
    assert s["total_calls"] == 1 and s["total_cost"] == 0.0


def test_llm_session_cost_zaehler(monkeypatch):
    from types import SimpleNamespace
    from kern import llm
    monkeypatch.setattr(llm, "_session_cost", {"usd": 0.0, "calls_mit": 0, "calls_ohne": 0})
    monkeypatch.setattr("kern.usage.record", lambda *a, **k: None)
    llm._record_usage("qa_antwort", "m", SimpleNamespace(prompt_tokens=1, completion_tokens=1, cost=0.0012))
    llm._record_usage("qa_antwort", "m", SimpleNamespace(prompt_tokens=1, completion_tokens=1))
    sc = llm.session_cost()
    assert sc["usd"] == pytest.approx(0.0012)
    assert sc["calls_mit"] == 1 and sc["calls_ohne"] == 1


def test_zeitstempel_werden_als_lokale_tage_gezaehlt(usage_db):
    """Ein UTC-Zeitstempel, der lokal auf einen anderen Tag fällt, wird dem
    LOKALEN Tag zugeordnet.

    ``llm_usage.ts`` kommt aus SQLites ``datetime('now')`` und ist UTC;
    ``cost_timeseries`` vergleicht gegen ``date.today()``, also den lokalen
    Tag. Ohne Umrechnung fiel die Kostenübersicht in Deutschland jede Nacht
    zwischen 0 und 2 Uhr auf null zurück — sie suchte einen Tag, den es in den
    Daten noch nicht gab.

    Der bestehende Test dazu deckt es nur auf, wenn er zufällig in diesem
    Zeitfenster läuft (so am 17.08.2026 um 00:45). Dieser hier prüft es zu
    jeder Tageszeit, indem er den Grenzfall selbst herstellt: ein Eintrag um
    23:30 UTC, der in jeder Zeitzone östlich von Greenwich schon zum Folgetag
    gehört.
    """
    import sqlite3
    from datetime import datetime, timedelta

    usage.record("qa_antwort", "openai/gpt-4o", 1000, 0, cost_usd=0.5)

    # Den eben geschriebenen Eintrag auf 23:30 UTC von vorgestern setzen.
    utc_ts = (datetime.now(UTC) - timedelta(days=2)).replace(
        hour=23, minute=30, second=0, microsecond=0)
    conn = sqlite3.connect(usage_db)
    conn.execute("UPDATE llm_usage SET ts = ?", (utc_ts.strftime("%Y-%m-%d %H:%M:%S"),))
    conn.commit()
    conn.close()

    # Derselbe Zeitpunkt, in lokaler Zeit gelesen — das ist der Tag, unter dem
    # er erscheinen muss.
    erwartet = utc_ts.astimezone().date().isoformat()
    series = {d["date"]: d["cost"] for d in usage.cost_timeseries(days=5)}
    assert series.get(erwartet) == pytest.approx(0.5), (
        f"Eintrag von {utc_ts:%Y-%m-%d %H:%M} UTC gehört zum lokalen Tag "
        f"{erwartet}, steht aber nicht dort: {series}")


def test_seit_zaehlt_nur_das_eigene_fenster(usage_db):
    """``usage.seit`` misst EINEN Lauf, nicht die Tabelle.

    Der Modellvergleich für Lottis Erklärungen (PR 29) fährt sechs Läufe
    hintereinander gegen dieselbe Datenbank. Eine Summe über alle Zeilen
    schriebe jedem Lauf die Kosten seiner Vorgänger zu — das Modell mit den
    höchsten Kosten wäre dann immer das letzte.
    """
    import sqlite3

    usage.record("assistant_explain", "google/gemini-2.5-flash", 100, 10, cost_usd=0.001)
    # Eine Minute zurückdatieren: ``ts`` und die Marke haben Sekunden-
    # Auflösung, und im Test fällt beides sonst in dieselbe Sekunde. Im
    # Messlauf liegen Minuten dazwischen — die Grenze ist dort kein Thema.
    conn = sqlite3.connect(usage_db)
    conn.execute("UPDATE llm_usage SET ts = datetime('now', '-1 minute')")
    conn.commit()
    conn.close()

    marke = usage.jetzt_utc()
    usage.record("assistant_explain", "google/gemini-2.5-pro", 200, 20, cost_usd=0.004)
    usage.record("qa_antwort", "google/gemini-2.5-flash", 300, 30, cost_usd=0.009)

    k = usage.seit("assistant_explain", marke)
    assert k["calls"] == 1                      # der Aufruf VOR der Marke zählt nicht
    assert k["cost_usd"] == pytest.approx(0.004)
    assert k["models"] == ["google/gemini-2.5-pro"]   # das fremde Feature auch nicht
    assert k["prompt_tokens"] == 200 and k["completion_tokens"] == 20
    assert k["ohne_kosten"] == 0


def test_seit_meldet_aufrufe_ohne_kostenwert(usage_db):
    """Eine Zeile ohne ``cost_usd`` wird GEZÄHLT, nicht geschätzt.

    Der Preis aus ``PRICES`` ist ein von Hand gepflegter Wert; ihn in einen
    Modellvergleich zu mischen hieße, die eigene Tabelle zu messen statt den
    Anbieter. Deshalb meldet ``seit`` die stummen Aufrufe getrennt — der
    Bericht sagt dann „Untergrenze“ statt einer erfundenen Genauigkeit.
    """
    marke = usage.jetzt_utc()
    usage.record("assistant_explain", "neu/modell", 100, 10, cost_usd=0.002)
    usage.record("assistant_explain", "neu/modell", 100, 10)   # Provider ohne Kostenfeld

    k = usage.seit("assistant_explain", marke)
    assert k["calls"] == 2
    assert k["ohne_kosten"] == 1
    assert k["cost_usd"] == pytest.approx(0.002)


def test_summary_zeigt_kosten_je_modell(usage_db):
    """Recherche Plus (23.09.2026): `deep_report` schreibt mit Luna ODER Sol.
    Die Summe allein sagte nicht, was das Plus kostet — `by_model` schon."""
    usage.record("deep_report", "openai/gpt-6-luna", 0, 0, cost_usd=0.004)
    usage.record("deep_report", "openai/gpt-6-sol", 0, 0, cost_usd=0.056)
    usage.record("deep_report", "openai/gpt-6-sol", 0, 0, cost_usd=0.056)
    f = next(x for x in usage.summary()["features"] if x["feature"] == "deep_report")
    assert f["cost"] == pytest.approx(0.116)
    assert [(m["model"], m["calls"]) for m in f["by_model"]] == [
        ("openai/gpt-6-sol", 2), ("openai/gpt-6-luna", 1)]
    assert f["by_model"][0]["cost"] == pytest.approx(0.112)


def test_seit_summiert_cached_tokens(usage_db):
    """Prompt-Cache-Anteil fuer den Modell-Pruefstand: NULL-Zeilen zaehlen
    nicht als Cache-Angabe, echte Werte werden summiert."""
    marke = usage.jetzt_utc()
    usage.record("impact_rating", "openai/gpt-6-luna", 1000, 100, cost_usd=0.001, cached_tokens=600)
    usage.record("impact_rating", "openai/gpt-6-luna", 500, 50, cost_usd=0.001, cached_tokens=None)
    k = usage.seit("impact_rating", marke)
    assert k["prompt_tokens"] == 1500
    assert k["cached_tokens"] == 600
    assert k["mit_cache_angabe"] == 1

    marke2 = usage.jetzt_utc()
    usage.record("entity_ner", "deepseek/deepseek-v4-pro", 400, 40, cost_usd=0.001, cached_tokens=None)
    k2 = usage.seit("entity_ner", marke2)
    assert k2["cached_tokens"] == 0
    assert k2["mit_cache_angabe"] == 0
