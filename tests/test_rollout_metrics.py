"""Regression tests for rollout visibility, search activity dedupe, and ai_answer_empty accuracy."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from council import qa  # noqa: E402
from kern import features  # noqa: E402
from kern.store import Store  # noqa: E402
from web.backend.app.routers import admin as admin_router  # noqa: E402
from web.backend.app.routers import council as council_router  # noqa: E402


def test_rollout_status_trennt_prod_dev_und_unveroeffentlicht():
    prod = features.rollout_status(roh="lotti-assistentin,mcp-server", app_release="internal")
    assert prod["stage"] == "prod"
    by_key = {a["key"]: a for a in prod["areas"]}
    assert by_key["notizen"]["state"] == "dev_only"
    assert by_key["passkeys"]["state"] == "dev_only"
    assert by_key["ios_app"]["state"] == "internal"
    assert by_key["mitschrieb"]["state"] == "dev_only"
    assert by_key["lotti"]["state"] == "live"
    assert by_key["mcp"]["state"] == "live"

    dev = features.rollout_status(roh="*", app_release="internal")
    assert dev["stage"] == "dev"
    by_dev = {a["key"]: a for a in dev["areas"]}
    assert by_dev["notizen"]["state"] == "live"
    assert by_dev["passkeys"]["state"] == "live"
    assert by_dev["ios_app"]["state"] == "internal"

    line = features.rollout_log_line(roh="lotti-assistentin", app_release="internal")
    assert "stage=prod" in line
    assert "notizen=dev_only" in line
    assert "passkeys=dev_only" in line
    assert "ios_app=internal" in line


def test_admin_events_markiert_inaktive_schalter_und_rollout(tmp_path, monkeypatch):
    monkeypatch.setenv("FEATURE_FLAGS", "lotti-assistentin")
    monkeypatch.setenv("APP_RELEASE_STATUS", "internal")
    store = Store(tmp_path / "r.sqlite")
    try:
        data = admin_router.stats_events(days=30, _admin={"id": 1}, store=store)
        assert data["rollout"]["stage"] == "prod"
        nudge = next(e for e in data["events"] if e["key"] == "assistant_nudge_shown")
        lotti = next(e for e in data["events"] if e["key"] == "assistant_explain")
        assert nudge["feature_flag"] == "lotti-anstupser"
        assert nudge["feature_active"] is False
        assert lotti["feature_flag"] == "lotti-assistentin"
        assert lotti["feature_active"] is True
    finally:
        store.close()


def test_search_activity_dedupe_ignoriert_palette_praefixe_und_blaettern(tmp_path):
    store = Store(tmp_path / "r.sqlite")
    try:
        council_router._SEARCH_RECENT.clear()  # noqa: SLF001
        for q in ("Flie", "Flieger", "Fliegerhorst"):
            council_router._record_search_activity(store, 42, q, offset=0, preview=True, client="web")
        for q in ("Flie", "Flieger", "Fliegerhorst"):
            council_router._record_search_activity(store, 42, q, offset=0, preview=False, client="web")
        council_router._record_search_activity(store, 42, "Fliegerhorst", offset=50, preview=False, client="web")
        # Ein anderes Suchthema desselben Kontos zählt aber neu:
        council_router._record_search_activity(store, 42, "Stadion", offset=0, preview=False, client="web")
        cnt = store._conn.execute(  # noqa: SLF001
            "SELECT COALESCE(SUM(count), 0) FROM user_activity WHERE owner_id = 42 AND feature = 'search'"
        ).fetchone()[0]
        assert cnt == 2
    finally:
        store.close()


def test_antwort_belegt_erkennt_haushaltsueberblick_mit_zahlen():
    geld_plan = {"facets": ["plan", "ansatz"], "haushalt": [{"area": "Summe"}], "ansatz": {"posten": []}}
    assert qa.antwort_belegt(
        "Im Haushaltsplan 2026 stehen Erträge von 752,4 Mio. € Aufwendungen von 781,0 Mio. € gegenüber.",
        [],
        geld=geld_plan,
    )
    assert not qa.antwort_belegt("Dazu geben die Unterlagen nichts her.", [], geld=geld_plan)
    assert not qa.antwort_belegt("…", [], geld=geld_plan)
