"""Live fact check (Slice 2): migration, duplicate protection, permissions, ClaimWatch."""
from __future__ import annotations

import os
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "web" / "backend"))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from council import claim_check, item_brief, live_claims  # noqa: E402
from council.live_floor import Passage  # noqa: E402
from council.store import CouncilStore  # noqa: E402
from kern import llm  # noqa: E402
from kern.store import Store  # noqa: E402

RATSLOTSE_DB = os.environ["RATSLOTSE_DB"]
COUNCIL_DB = os.environ["COUNCIL_DB"]
SCHEMA_SNAPSHOT = ROOT / "tests" / "schema_staende" / "dev-council.sql"


def _passages(segments):
    return [Passage(t, body) for t, body in segments]


# --------------------------------------------------- Migration & deduplication

def test_migration_creates_table_and_refuses_duplicate_quote(tmp_path):
    """Grown database gets ``council_live_claims``; duplicate quote is rejected."""
    db_path = tmp_path / "grown-council.sqlite"
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(SCHEMA_SNAPSHOT.read_text(encoding="utf-8"))
        conn.commit()
    finally:
        conn.close()

    store = CouncilStore(db_path)
    try:
        cols = {r[1] for r in store._conn.execute("PRAGMA table_info(council_live_claims)")}
        expected = {
            "id", "ksinr", "at_seconds", "item_number", "speaker", "party",
            "quote", "quote_key", "statement", "kind", "verdict", "guard",
            "note", "source", "verdict_ms", "model", "created_at",
            "review", "reviewed_at",
        }
        assert expected <= cols

        row = {
            "at_seconds": 120,
            "item_number": "Ö 8.2",
            "speaker": "Max Beispiel",
            "party": "SPD",
            "quote": "Die Gebühr steigt auf 100,20 Euro.",
            "statement": "Die Gebühr steigt auf 100,20 Euro.",
            "kind": "amount",
            "verdict": "matches",
            "guard": None,
            "note": "In der Satzung stehen 100,20 €.",
            "source": {
                "document_id": 316027,
                "label": "Gebührenbedarfsberechnung",
                "url": "https://example.org/doc/316027",
                "page": 3,
                "quote": "100,20 €",
                "scope": "referenced",
            },
            "verdict_ms": 2100,
            "model": "test-model",
        }
        assert store.add_live_claim(4712, row)
        # Same quote with changed whitespace/casing must be refused.
        dup = {**row, "at_seconds": 150, "quote": "  die   gebühr steigt auf 100,20 euro. "}
        assert store.add_live_claim(4712, dup) is None

        stored = store.live_claims(4712)
        assert len(stored) == 1
        assert stored[0]["item_number"] == "8.2"
        assert stored[0]["source"]["document_id"] == 316027
        assert store.review_live_claim(stored[0]["id"], "ok") is True
        assert store.live_claims(4712)[0]["review"] == "ok"
        assert store.review_live_claim(stored[0]["id"], None) is True
        assert store.live_claims(4712)[0]["review"] is None
    finally:
        store.close()


# --------------------------------------------------------------- Permissions

@pytest.fixture
def api_client():
    for base in (RATSLOTSE_DB, COUNCIL_DB):
        for suffix in ("", "-wal", "-shm"):
            Path(base + suffix).unlink(missing_ok=True)
    Store(RATSLOTSE_DB).close()
    CouncilStore(COUNCIL_DB).close()
    return TestClient(app)


def test_live_claim_endpoints_permissions_and_flag(api_client, monkeypatch):
    """401 unauthenticated, 403 normal user, 404 admin when flag off, 200 when flag on."""
    council = CouncilStore(COUNCIL_DB)
    try:
        council._conn.execute(
            "INSERT INTO council_sessions (ksinr, committee, session_date, session_time, location, fetched_at) "
            "VALUES (4712, 'Rat', '2026-11-30', '18:00', '', '')")
        council._conn.commit()
        council.add_live_claim(4712, {
            "at_seconds": 300,
            "item_number": "8.2",
            "speaker": "Anna Beispiel",
            "party": "Grüne",
            "quote": "Der Zuschuss beträgt 310.000 Euro.",
            "statement": "Der Zuschuss beträgt 310.000 Euro.",
            "kind": "amount",
            "verdict": "matches",
            "note": "Im Wirtschaftsplan stehen 310.000 €.",
            "source": {"document_id": 1, "label": "Plan", "url": "https://example.org/1",
                       "page": 2, "quote": "310.000 €", "scope": "sibling"},
            "verdict_ms": 1800,
            "model": "test-model",
        })
        claim_id = council.live_claims(4712)[0]["id"]
    finally:
        council.close()

    endpoints = [
        ("get", "/api/admin/fact-check/sessions", None),
        ("get", "/api/admin/fact-check/4712", None),
        ("get", "/api/admin/fact-check/4712/documents", None),
        ("post", f"/api/admin/fact-check/claims/{claim_id}/review", {"review": "ok"}),
        ("get", "/api/admin/fact-check/4712/speakers", None),
        ("post", "/api/admin/fact-check/4712/speaker", {"kind": "guest"}),
    ]

    # 1. Unauthenticated → 401
    monkeypatch.setenv("FEATURE_FLAGS", "live-faktencheck")
    for method, url, payload in endpoints:
        resp = getattr(api_client, method)(url, json=payload) if payload is not None else getattr(api_client, method)(url)
        assert resp.status_code == 401, f"{method} {url} without auth"

    # 2. Normal user → 403
    reg = api_client.post("/api/auth/register", json={
        "display_name": "Normal",
        "email": "normal@example.org",
        "password": "password123",
    })
    assert reg.status_code == 201
    for method, url, payload in endpoints:
        resp = getattr(api_client, method)(url, json=payload) if payload is not None else getattr(api_client, method)(url)
        assert resp.status_code == 403, f"{method} {url} for normal user"

    # 3. Promote to admin, flag OFF → 404
    store = Store(RATSLOTSE_DB)
    try:
        uid = store.get_web_user_by_email("normal@example.org")["id"]
        store.set_web_user_roles(uid, ["admin"])
    finally:
        store.close()

    monkeypatch.setenv("FEATURE_FLAGS", "")
    for method, url, payload in endpoints:
        resp = getattr(api_client, method)(url, json=payload) if payload is not None else getattr(api_client, method)(url)
        assert resp.status_code == 404, f"{method} {url} with flag off"

    # 4. Admin with flag ON → 200
    monkeypatch.setenv("FEATURE_FLAGS", "live-faktencheck")
    assert api_client.get("/api/admin/fact-check/sessions").json()["default_ksinr"] == 4712
    view = api_client.get("/api/admin/fact-check/4712")
    assert view.status_code == 200
    assert view.json()["counts"] == {"differs": 0, "partly": 0, "matches": 1, "not_found": 0}
    [claim] = view.json()["claims"]
    # The figure is marked in what was said and in the passage it was checked against.
    assert [claim["quote"][a:b] for a, b in claim["quote_marks"]] == ["310.000 Euro"]
    assert [claim["source"]["passage"][a:b] for a, b in claim["source"]["marks"]] == ["310.000 €"]
    assert api_client.get("/api/admin/fact-check/4712/documents").json() == {"ksinr": 4712, "items": []}
    assert api_client.get("/api/admin/fact-check/999999").status_code == 404
    # Nobody can be set as the speaker of a session that is not running.
    assert view.json()["floor"] is None
    assert api_client.post("/api/admin/fact-check/4712/speaker", json={"kind": "chair"}).status_code == 409

    r_rev = api_client.post(f"/api/admin/fact-check/claims/{claim_id}/review", json={"review": "false_alarm"})
    assert r_rev.json() == {"id": claim_id, "review": "false_alarm"}
    assert api_client.get("/api/admin/fact-check/4712").json()["false_alarms"] == 1


def test_the_speaker_can_be_set_while_the_session_runs(api_client, monkeypatch):
    monkeypatch.setenv("FEATURE_FLAGS", "live-faktencheck")
    api_client.post("/api/auth/register", json={
        "display_name": "Chef", "email": "chef@example.org", "password": "password123"})
    store = Store(RATSLOTSE_DB)
    try:
        store.set_web_user_roles(store.get_web_user_by_email("chef@example.org")["id"], ["admin"])
    finally:
        store.close()
    now = datetime.now().astimezone()
    council = CouncilStore(COUNCIL_DB)
    try:
        council._conn.execute(
            "INSERT INTO council_sessions (ksinr, committee, session_date, session_time, location, fetched_at) "
            "VALUES (4720, 'Rat', ?, '18:00', '', '')", (now.date().isoformat(),))
        council._conn.commit()
        at = now.isoformat(timespec="seconds")
        council.save_live_claim_run(4720, started_at=at, updated_at=at, windows=1, errors=0, usd=0.0,
                                    capped=False, finished=False)
        council.save_live_state(4720, {
            "item_number": "5", "item_title": "Einwohnerfragestunde", "block_start": None, "phase": "aussprache",
            "speaker": None, "party": None, "evidence": None, "since": at, "as_of": at, "finished": False}, "test")
        council.save_live_floor(
            4720, kind="unknown", speaker=None, party=None, since=at, by_hand=False,
            queue=["Zoe Beispiel"], people=[{"name": "Zoe Beispiel", "party": "SPD"}, {"name": "Anna Muster", "party": "CDU"}])
    finally:
        council.close()
    url = "/api/admin/fact-check/4720"
    assert api_client.get(url).json()["floor"]["kind"] == "unknown"
    listed = api_client.get(f"{url}/speakers").json()
    assert [p["name"] for p in listed["people"]] == ["Zoe Beispiel", "Anna Muster"]
    assert [p["name"] for p in listed["suggested"]] == ["Zoe Beispiel"]
    assert api_client.post(f"{url}/speaker", json={"kind": "member", "name": "Fremde Person"}).status_code == 422
    done = api_client.post(f"{url}/speaker", json={"kind": "member", "name": "Anna Muster"})
    assert done.status_code == 200
    # Shown at once, before the recorder has taken it over.
    floor = api_client.get(url).json()["floor"]
    assert (floor["speaker"], floor["party"], floor["by_hand"]) == ("Anna Muster", "CDU", True)


# --------------------------------------------------------------- ClaimWatch

def _empty_briefs(_store, _ksinr):
    return {"8.2": {"number": "8.2", "title": "Gebührensatzung", "documents": [], "missing": [], "numbers": []}}


def test_claim_watch_cost_limit_stops_model_calls(tmp_path, monkeypatch):
    db_path = tmp_path / "council.sqlite"
    CouncilStore(db_path).close()

    spent = {"usd": 0.0}
    detect_calls = 0

    def fake_cost():
        return {"usd": spent["usd"]}

    def fake_gate(*_args, **_kwargs):
        return 0.9

    def fake_detect(*_args, **_kwargs):
        nonlocal detect_calls
        detect_calls += 1
        spent["usd"] += 1.0  # hits max_usd=0.5 after the first window
        return []

    monkeypatch.setattr(item_brief, "build_session", _empty_briefs)
    monkeypatch.setattr(llm, "session_cost", fake_cost)
    monkeypatch.setattr(claim_check, "gate", fake_gate)
    monkeypatch.setattr(claim_check, "detect", fake_detect)

    watch = live_claims.ClaimWatch(db_path, 4712, max_usd=0.5)
    watch.on_window(0, 30, _passages([(5.0, "Die Gebühr für die 60-Liter-Tonne beträgt künftig 100 Euro im Jahr.")]), "8.2")
    watch.on_window(30, 60, _passages([(35.0, "Die Gebühr für die 60-Liter-Tonne steigt um mehr als 20 Prozent.")]), "8.2")
    watch.close(timeout=10)

    assert detect_calls == 1
    assert watch.stats["windows"] == 2
    assert watch.stats["detect_calls"] == 1


def test_claim_watch_survives_raising_detect(tmp_path, monkeypatch):
    db_path = tmp_path / "council.sqlite"
    CouncilStore(db_path).close()

    calls = {"n": 0}

    def fake_detect(*_args, **_kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("boom")
        return [{
            "quote": "Der Beitrag beträgt 75 Euro.",
            "statement": "Der Beitrag beträgt 75 Euro.",
            "kind": "amount",
        }]

    def fake_check(*_args, **_kwargs):
        return {"verdict": "matches", "guard": None, "source": None,
                "note": "Steht in der Vorlage.", "model": "fake", "latency_ms": 10}

    monkeypatch.setattr(item_brief, "build_session", _empty_briefs)
    monkeypatch.setattr(llm, "session_cost", lambda: {"usd": 0.0})
    monkeypatch.setattr(claim_check, "gate", lambda *a, **kw: 0.9)
    monkeypatch.setattr(claim_check, "detect", fake_detect)
    monkeypatch.setattr(claim_check, "check", fake_check)

    watch = live_claims.ClaimWatch(db_path, 4712, max_usd=10.0)
    watch.on_window(0, 30, _passages([(5.0, "Die Kosten für die Tonne liegen im nächsten Jahr bei 100 Euro.")]), "8.2")
    watch.on_window(30, 60, _passages([(35.0, "Der jährliche Beitrag für den Haushalt beträgt 75 Euro im Jahr.")]), "8.2")
    watch.close(timeout=10)

    assert watch.stats["errors"] == 1
    assert watch.stats["claims"] == 1
    store = CouncilStore(db_path)
    try:
        assert len(store.live_claims(4712)) == 1
    finally:
        store.close()


def test_claim_watch_skips_duplicate_quote_before_check(tmp_path, monkeypatch):
    db_path = tmp_path / "council.sqlite"
    CouncilStore(db_path).close()

    check_calls = 0

    def fake_detect(*_args, **_kwargs):
        return [{
            "quote": "Die Grundgebühr steigt auf 75 Euro.",
            "statement": "Die Grundgebühr steigt auf 75 Euro.",
            "kind": "amount",
        }]

    def fake_check(*_args, **_kwargs):
        nonlocal check_calls
        check_calls += 1
        return {"verdict": "matches", "guard": None, "source": None,
                "note": "Steht in der Vorlage.", "model": "fake", "latency_ms": 10}

    monkeypatch.setattr(item_brief, "build_session", _empty_briefs)
    monkeypatch.setattr(llm, "session_cost", lambda: {"usd": 0.0})
    monkeypatch.setattr(claim_check, "gate", lambda *a, **kw: 0.9)
    monkeypatch.setattr(claim_check, "detect", fake_detect)
    monkeypatch.setattr(claim_check, "check", fake_check)

    watch = live_claims.ClaimWatch(db_path, 4712, max_usd=10.0)
    watch.on_window(0, 30, _passages([(5.0, "Die Grundgebühr für alle Haushalte steigt im Jahr 2027 auf 75 Euro.")]), "8.2")
    watch.on_window(30, 60, _passages([(35.0, "Die Grundgebühr für alle Haushalte steigt im Jahr 2027 auf 75 Euro.")]), "8.2")
    watch.close(timeout=10)

    assert check_calls == 1
    assert watch.stats["claims"] == 1


def test_claim_watch_gate_failure_falls_back_to_is_candidate(tmp_path, monkeypatch):
    db_path = tmp_path / "council.sqlite"
    CouncilStore(db_path).close()

    detected_texts: list[str] = []

    def fake_detect(text, **_kwargs):
        detected_texts.append(text)
        return []

    monkeypatch.setattr(item_brief, "build_session", _empty_briefs)
    monkeypatch.setattr(llm, "session_cost", lambda: {"usd": 0.0})
    monkeypatch.setattr(claim_check, "gate", lambda *a, **kw: None)
    monkeypatch.setattr(claim_check, "detect", fake_detect)

    watch = live_claims.ClaimWatch(db_path, 4712, max_usd=10.0)
    # >= 40 chars without any number or keyword signal → dropped by fallback
    watch.on_window(0, 30, _passages([(5.0, "Vielen Dank für die gute Zusammenarbeit in diesem Ausschuss heute Abend.")]), "8.2")
    # >= 40 chars with a number → passes fallback
    watch.on_window(30, 60, _passages([(35.0, "Die Grundgebühr für alle Haushalte steigt im Jahr 2027 auf 75 Euro.")]), "8.2")
    watch.close(timeout=10)

    assert watch.stats["gate_dropped"] == 1
    assert len(detected_texts) == 1
    assert "75 Euro" in detected_texts[0]


def test_falsify_exact_once_and_scoring():
    sys.path.insert(0, str(ROOT / "eval"))
    import run_live_claims as rl  # noqa: PLC0415

    entries = [
        {"clock": "19:45:00", "clock_s": 71100, "at_seconds": 100, "text": "Die Gebühr steigt von 50 auf 75 Euro."},
        {"clock": "19:46:00", "clock_s": 71160, "at_seconds": 160, "text": "Und noch einmal 25 Euro und 25 Euro."},
    ]
    cases = [{"ksinr": 4712, "find": "von 50 auf 75 Euro", "replace": "von 50 auf 85 Euro", "correct": "75 Euro"}]
    mod, applied = rl.apply_falsifications(entries, cases, from_s=71000, to_s=71200)
    assert len(applied) == 1
    assert "von 50 auf 85 Euro" in mod[0]["text"]
    assert "von 50 auf 75 Euro" in entries[0]["text"]  # original not mutated

    # Missing needle → ValueError
    with pytest.raises(ValueError, match="occurred 0 times"):
        rl.apply_falsifications(entries, [{"ksinr": 4712, "find": "nicht da", "replace": "x"}], from_s=71000, to_s=71200)
    # Duplicate needle → ValueError
    with pytest.raises(ValueError, match="occurred 2 times"):
        rl.apply_falsifications(entries, [{"ksinr": 4712, "find": "25 Euro", "replace": "35 Euro"}], from_s=71000, to_s=71200)

    # Scoring counts falsified_differs and flags unexpected differs
    rows = [
        {"clock": "19:45:00", "item": "8.2", "quote": "steigt von 50 auf 85 Euro.", "statement": "s1", "verdict": "differs", "note": ""},
        {"clock": "19:46:00", "item": "8.2", "quote": "irgendwas unverfälschtes", "statement": "s2", "verdict": "differs", "note": ""},
    ]
    res = rl.evaluate_falsified(rows, cases)
    assert res["falsified_differs"] == 1
    assert res["total"] == 1
    assert len(res["unexpected_differs"]) == 1
    assert res["unexpected_differs"][0]["statement"] == "s2"


def test_claims_are_renamed_when_the_thanks_correct_the_speaker(tmp_path, monkeypatch):
    """21.12.2026: "Bitte schön, Herr Bernhardt" was heard, Nicolai Beerheide spoke."""
    from council.live_floor import ChairFloor, Person  # noqa: PLC0415

    db_path = tmp_path / "council.sqlite"
    CouncilStore(db_path).close()
    monkeypatch.setattr(item_brief, "build_session", lambda *a, **k: {})
    monkeypatch.setattr(claim_check, "gate", lambda *a, **k: 0.9)
    monkeypatch.setattr(claim_check, "detect", lambda text, **k: [
        {"quote": "Der Zuschuss steigt auf 40 Millionen Euro", "statement": "s", "kind": "number"}
    ] if "40 Millionen" in text else [])
    monkeypatch.setattr(claim_check, "check", lambda *a, **k: {"verdict": "not_found"})
    floor = ChairFloor([Person("Kurt Bernhardt", "Bündnis 90/Die Grünen", "Herr", chair=True),
                        Person("Lidia Bernhardt", "AfD", "Frau"),
                        Person("Nicolai Beerheide", "Bündnis 90/Die Grünen", "Herr")])
    watch = live_claims.ClaimWatch(db_path, 4715)
    watch.on_window(0, 60, floor.feed([
        (0.0, "Gibt es dort Redebedarf? Bitte schön, Herr Bernhardt."),
        (50.0, "Der Zuschuss steigt auf 40 Millionen Euro, das ist uns zu viel."),
    ]), "8.8")
    watch.on_window(60, 160, floor.feed([(150.0, "Besten Dank, Herr Beerheide.")]), "8.8")
    watch.close(timeout=10)

    store = CouncilStore(db_path)
    try:
        claim = store.live_claims(4715)[0]
    finally:
        store.close()
    assert (claim["speaker"], claim["party"], claim["at_seconds"]) == (
        "Nicolai Beerheide", "Bündnis 90/Die Grünen", 50)


def test_the_cost_cap_holds_for_the_session_not_for_each_start(tmp_path, monkeypatch):
    """A recorder that restarts all evening must not get a fresh budget each time."""
    path = tmp_path / "council.sqlite"
    store = CouncilStore(path)
    store.save_live_claim_run(4712, started_at="2026-11-30T18:00:00+01:00",
                              updated_at="2026-11-30T19:00:00+01:00", windows=200, errors=1,
                              usd=2.99, capped=False, finished=False)
    monkeypatch.setattr(live_claims.item_brief, "build_session", lambda *_: {})
    monkeypatch.setattr(live_claims.llm, "session_cost", lambda: {"usd": 0.0})
    watch = live_claims.ClaimWatch(path, 4712, max_usd=3.0)
    deadline = time.monotonic() + 5
    while watch._before["windows"] != 200 and time.monotonic() < deadline:
        time.sleep(0.01)
    monkeypatch.setattr(live_claims.llm, "session_cost", lambda: {"usd": 0.02})
    assert watch._cost_exceeded()
    watch.close()
    run = store.live_claim_run(4712)
    assert (run["windows"], run["capped"], run["finished"]) == (200, True, True)
    store.close()
