"""The admin overview: week windows, the change against the week before, and
the rules that decide what stands out.

Why these are tested: the page is read as "is something wrong, and is it
better or worse than last week". A window that is off by a day, an operator
account counted as a user or a threshold that never fires would not show as
an error — the page would just say something untrue.
"""
from __future__ import annotations

import os
import sys
from datetime import date, timedelta
from pathlib import Path

from kern.store import Store

# `app` is the backend package; it is not on the path of a plain pytest run.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web" / "backend"))


def _konto(store: Store, uid: int, *, tage_her: int, role: str = "user") -> None:
    tag = date.today() - timedelta(days=tage_her)
    with store._conn:
        store._conn.execute(
            "INSERT INTO web_users (id, email, password_hash, role, status, created_at, email_verified)"
            " VALUES (?, ?, 'x', ?, 'active', ?, 1)",
            (uid, f"k{uid}@example.org", role, tag.isoformat() + "T09:00:00"))


def _aktiv(store: Store, uid: int, tage_her: int, feature: str = "session", n: int = 1) -> None:
    with store._conn:
        store._conn.execute(
            "INSERT INTO user_activity (owner_id, day, feature, client, count) VALUES (?, ?, ?, 'web', ?)",
            (uid, (date.today() - timedelta(days=tage_her)).isoformat(), feature, n))


def _direkt(store: Store, tage_her: int, n: int, route: str = "/council/sitzung") -> None:
    with store._conn:
        store._conn.execute(
            "INSERT INTO visit_sources (day, source, route, count) VALUES (?, 'direct', ?, ?)",
            ((date.today() - timedelta(days=tage_her)).isoformat(), route, n))


def test_wochen_sind_sieben_tage_bis_heute_ohne_betreiber(tmp_path):
    os.environ.pop("STATS_EXCLUDE_DOMAINS", None)
    store = Store(tmp_path / "r.sqlite")
    _konto(store, 1, tage_her=40)
    _konto(store, 2, tage_her=3)
    _konto(store, 9, tage_her=2, role="admin")
    _aktiv(store, 1, 0)                    # today: this week
    _aktiv(store, 1, 6)                    # first day of this week — same account
    _aktiv(store, 2, 7)                    # last day of the week before
    _aktiv(store, 9, 1)                    # operator: never counted
    _aktiv(store, 1, 2, "ai_question", 3)
    _aktiv(store, 9, 2, "ai_question", 50)

    w = store.admin_wochen(8)

    assert w["week_ends"][-1] == date.today().isoformat()
    assert w["week_ends"][-2] == (date.today() - timedelta(days=7)).isoformat()
    assert w["series"]["active_accounts"][-2:] == [1, 1]
    assert w["series"]["new_accounts"][-1] == 1, "the operator account from two days ago is left out"
    assert w["series"]["questions"][-1] == 3
    store.close()


def test_besuche_mit_einer_seite_ohne_verweis(tmp_path):
    """Before the first counted day there is no figure — not a zero."""
    store = Store(tmp_path / "r.sqlite")
    assert store.admin_wochen(8)["single_page_direct"] is None
    for _ in range(5):
        store.count_visit_depth("direct")
    store.count_visit_depth("direct", second=True)
    store.count_visit_depth("direct", angemeldet=True)      # signed in: not a guest
    store.count_visit_depth("other")                        # came from somewhere
    assert store.admin_wochen(8)["single_page_direct"] == 4
    store.close()


def test_ein_sprung_braucht_das_dreifache_und_mindestens_fuenfzig(tmp_path):
    store = Store(tmp_path / "r.sqlite")
    for tage_her in range(4, 20):
        _direkt(store, tage_her, 16)
    _direkt(store, 3, 47)                  # three times the usual, but below 50
    _direkt(store, 2, 60, "/dashboard")
    _direkt(store, 2, 40)
    _direkt(store, 1, 30)

    spruenge = store.admin_wochen(8)["direct_spikes"]

    assert [(s["day"], s["count"], s["usual"], s["route"], s["route_count"]) for s in spruenge] == [
        ((date.today() - timedelta(days=2)).isoformat(), 100, 16, "/dashboard", 60)]
    store.close()


def _wochen(**mehr) -> dict:
    enden = [(date(2026, 12, 19) - timedelta(days=7 * i)).isoformat() for i in range(7, -1, -1)]
    reihen = {k: [0] * 8 for k in ("active_accounts", "new_accounts", "guest_views", "questions",
                                   "answers_without_source", "mails")}
    reihen["new_accounts"] = [1, 1, 1, 3, 2, 2, 2, 4]
    return {"week_ends": enden, "series": reihen, "guest_visits": 0, "single_page_direct": None,
            "direct_spikes": [], "mails_failed": 0, "new_error_kinds": 0, **mehr}


def _llm(prozent: int) -> dict:
    return {"budget_pct": prozent, "cost_month": 38.29, "budget_monthly": 40.0, "projected_month": 65.94}


def test_veraenderung_ist_die_differenz_und_das_mittel_laesst_diese_woche_aus():
    from app import ueberblick

    kosten = [{"date": "2026-12-19", "cost": 1.0}, {"date": "2026-12-13", "cost": 0.5},
              {"date": "2026-12-12", "cost": 10.0}]
    d = ueberblick.baue(_wochen(), kosten, _llm(10), [], {}, heute=date(2026, 12, 19))

    neu = next(z for z in d["rows"] if z["key"] == "new_accounts")
    assert (neu["current"], neu["previous"], neu["change"]) == (4, 2, 2)
    assert neu["mean4"] == 2.25, "the four weeks before this one: 3, 2, 2, 2"
    geld = next(z for z in d["rows"] if z["key"] == "llm_cost")
    assert geld["values"][-2:] == [10.0, 1.5], "13.12. is the first day of the week that ends on 19.12."
    assert geld["change"] == -8.5


def test_ohne_befund_steht_die_pruefung_unter_unauffaellig():
    from app import ueberblick

    ruhig = ueberblick.baue(_wochen(), [], _llm(79), [{"state": "ok", "steps": []}], {"feedback": 0})
    assert ruhig["findings"] == [] and ruhig["open_items"] == []
    assert ruhig["quiet"] == ["Modellkosten", "Cron-Jobs", "E-Mail-Versand", "Fehlerarten",
                              "Besuche ohne Verweis"]

    laut = ueberblick.baue(
        _wochen(mails_failed=2, new_error_kinds=1, direct_spikes=[
            {"day": "2026-12-16", "count": 86, "usual": 16, "route": "/council/decision", "route_count": 30},
            {"day": "2026-12-19", "count": 154, "usual": 17, "route": "/council/sitzung", "route_count": 128}]),
        [], _llm(96),
        [{"state": "stale", "label": "Gremien & Terminplan", "steps": []},
         {"state": "ok", "label": "Protokolle", "steps": [{"status": "warn"}]},
         {"state": "pausiert", "label": "Pausiert", "steps": []}],
        {"feedback": 3, "place_candidates": 75, "quiz_reported": 0}, heute=date(2026, 12, 19))

    assert laut["quiet"] == []
    nach_key = {f["key"]: f for f in laut["findings"]}
    assert nach_key["llm_budget"]["value"] == "96 %"
    assert nach_key["llm_budget"]["detail"] == "38,29 $ von 40 $ im Dezember · Prognose 65,94 $"
    assert nach_key["jobs"]["value"] == "2", "a paused job is no finding"
    # The largest jump leads; the other day is named, not dropped.
    assert nach_key["direct_spike"]["value"] == "154"
    assert nach_key["direct_spike"]["title"] == "Besuche ohne Verweis am 19.12."
    assert "16.12." in nach_key["direct_spike"]["detail"]
    assert nach_key["direct_spike"]["route"] == "/council/sitzung"
    assert [(o["key"], o["count"]) for o in laut["open_items"]] == [("feedback", 3), ("place_candidates", 75)]
