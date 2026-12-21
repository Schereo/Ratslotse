"""Live fact check (Slice 2): migration, duplicate protection, permissions, ClaimWatch."""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "web" / "backend"))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from council import claim_check, item_brief, live_claims  # noqa: E402
from council.store import CouncilStore  # noqa: E402
from kern import llm  # noqa: E402
from kern.store import Store  # noqa: E402

RATSLOTSE_DB = os.environ["RATSLOTSE_DB"]
COUNCIL_DB = os.environ["COUNCIL_DB"]
SCHEMA_SNAPSHOT = ROOT / "tests" / "schema_staende" / "dev-council.sql"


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
        assert store.add_live_claim(4712, row) is True
        # Same quote with changed whitespace/casing must be refused.
        dup = {**row, "at_seconds": 150, "quote": "  die   gebühr steigt auf 100,20 euro. "}
        assert store.add_live_claim(4712, dup) is False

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
        ("get", "/api/council/session/4712/claims", None),
        ("get", "/api/council/session/4712/briefs", None),
        ("post", f"/api/council/claims/{claim_id}/review", {"review": "ok"}),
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
    r_claims = api_client.get("/api/council/session/4712/claims")
    assert r_claims.status_code == 200
    assert r_claims.json()["summary"]["total"] == 1
    assert r_claims.json()["summary"]["verdicts"]["matches"] == 1

    r_briefs = api_client.get("/api/council/session/4712/briefs")
    assert r_briefs.status_code == 200
    assert r_briefs.json()["ksinr"] == 4712

    r_rev = api_client.post(f"/api/council/claims/{claim_id}/review", json={"review": "false_alarm"})
    assert r_rev.status_code == 200
    assert r_rev.json() == {"id": claim_id, "review": "false_alarm"}
    assert api_client.get("/api/council/session/4712/claims").json()["summary"]["false_alarms"] == 1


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
    watch.on_window(0, 30, [(5.0, "Die Gebühr für die 60-Liter-Tonne beträgt künftig 100 Euro im Jahr.")], "8.2", "A", "SPD")
    watch.on_window(30, 60, [(35.0, "Die Gebühr für die 60-Liter-Tonne steigt um mehr als 20 Prozent.")], "8.2", "A", "SPD")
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
    watch.on_window(0, 30, [(5.0, "Die Kosten für die Tonne liegen im nächsten Jahr bei 100 Euro.")], "8.2", "A", "SPD")
    watch.on_window(30, 60, [(35.0, "Der jährliche Beitrag für den Haushalt beträgt 75 Euro im Jahr.")], "8.2", "A", "SPD")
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
    watch.on_window(0, 30, [(5.0, "Die Grundgebühr für alle Haushalte steigt im Jahr 2027 auf 75 Euro.")], "8.2", "A", "SPD")
    watch.on_window(30, 60, [(35.0, "Die Grundgebühr für alle Haushalte steigt im Jahr 2027 auf 75 Euro.")], "8.2", "A", "SPD")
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
    watch.on_window(0, 30, [(5.0, "Vielen Dank für die gute Zusammenarbeit in diesem Ausschuss heute Abend.")], "8.2", "A", "SPD")
    # >= 40 chars with a number → passes fallback
    watch.on_window(30, 60, [(35.0, "Die Grundgebühr für alle Haushalte steigt im Jahr 2027 auf 75 Euro.")], "8.2", "A", "SPD")
    watch.close(timeout=10)

    assert watch.stats["gate_dropped"] == 1
    assert len(detected_texts) == 1
    assert "75 Euro" in detected_texts[0]


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        # Same item and speaker across window → keep all.
        (("8.2", "8.2", "Anna", "Anna", "SPD", "SPD"), ("8.2", "Anna", "SPD")),
        # Item changed inside window → keep item before, drop changed speaker.
        (("8.2", "8.3", "Anna", "Ben", "SPD", "CDU"), ("8.2", None, None)),
        # Item changed with no item before → use new item, drop speaker change.
        ((None, "8.1", None, "Anna", None, "SPD"), ("8.1", None, None)),
        # Floor changed from None → speaker inside same item → omit speaker.
        (("8.2", "8.2", None, "Anna", None, "SPD"), ("8.2", None, None)),
        # Floor changed from speaker A → speaker B inside same item → omit speaker.
        (("8.2", "8.2", "Anna", "Ben", "SPD", "CDU"), ("8.2", None, None)),
        # Floor ended (speaker → None) inside same item → omit speaker.
        (("8.2", "8.2", "Anna", None, "SPD", None), ("8.2", None, None)),
    ],
)
def test_window_attribution_never_names_wrong_person(args, expected):
    assert live_claims.window_attribution(*args) == expected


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


def test_floor_tracker_real_4715_cases_and_opening_thanks():
    """Real session 4715 cases (Ellberg → Nzume, Drügemöller → Volt) plus opening thanks."""
    floor = live_claims.FloorTracker()

    # 1. Ellberg announced at t=5589 (19:57:12); opening signs within 30 s must not clear him.
    w1 = [
        (5589.0, "Ja, besten Dank. Jetzt hat sich Herr Ellberg gemeldet. Bitte schön, Herr Ellberg."),
        (5596.0, "Danach kommt Frau Nzume."),
        (5602.0, "Sehr geehrter Herr Oberbürgermeister, Herr Ratsvorsitzender, liebe Kolleginnen."),
        (5624.0, "In Variante 1 soll der Preis um 25 Cent steigen und in Variante 2 geht es um 10 Cent."),
    ]
    floor.begin_window("Bernhard Ellberg", "SPD", 5589.0, 5589.0)
    assert floor.attribute_quote(w1, "um 25 Cent steigen") == ("Bernhard Ellberg", "SPD")
    floor.end_window(w1)

    # Quote BEFORE closing thanks keeps Ellberg; closing thanks clears him for later quotes/windows.
    w2 = [
        (5728.0, "Die Stadt subventioniert die Mittagsverpflegung bereits heute mit rund 50 Cent pro Essen."),
        (5742.0, "Setzen Sie heute ein Zeichen und stimmen Sie gegen eine Erhöhung. Herzlichen Dank."),
        (5753.0, "Vielen Dank."),
        (5755.0, "Tumme bitte. Und danach wäre dann Frau Boldt dran."),
    ]
    floor.begin_window("Bernhard Ellberg", "SPD", 5589.0, 5728.0)
    assert floor.attribute_quote(w2, "rund 50 Cent pro Essen") == ("Bernhard Ellberg", "SPD")
    floor.end_window(w2)

    # Next window: tracker still carries "Bernhard Ellberg" (same announced_at=5589),
    # but the floor was cleared — Nzume's claim must NOT be attributed to Ellberg.
    w3 = [
        (5772.0, "Wir, Bündnis 90 Grünen, werden der vorgeschlagenen Erhöhung zustimmen."),
        (5789.0, "Eine Erhöhung um 10 Prozent ist eine moderate Erhöhung."),
    ]
    floor.begin_window("Bernhard Ellberg", "SPD", 5589.0, 5772.0)
    assert floor.attribute_quote(w3, "Eine Erhöhung um 10 Prozent") == (None, None)
    floor.end_window(w3)

    # 2. TOP 11.1: Drügemöller announced at t=9272; Volt speaker after "Danke." / "Bitte schön." /
    # "Sehr geehrter Herr Vorsitzender" inside the same window must NOT be attributed to Drügemöller.
    w_11_1 = [
        (9626.0, "Danke."),
        (9629.0, "Vielen Dank."),
        (9633.0, "Bitte schön."),
        (9642.0, "Sehr geehrter Herr Vorsitzender, liebe Kolleginnen, wir von Volt werden zustimmen."),
        (9658.0, "Vorher war es 1 Euro, jetzt geht es aufs 4 Euro."),
    ]
    floor.begin_window("Ruth Regina Drügemöller", "Bündnis 90/Die Grünen", 9272.0, 9626.0)
    assert floor.attribute_quote(w_11_1, "Vorher war es 1 Euro, jetzt geht es aufs 4 Euro.") == (None, None)
    floor.end_window(w_11_1)

    # 3. Speaker who opens with "Vielen Dank, Herr Vorsitzender" within 30 s keeps their name.
    w_open = [
        (100.0, "Bitte schön, Frau Beispiel."),
        (106.0, "Vielen Dank, Herr Vorsitzender. Ich komme direkt zur Vorlage."),
    ]
    floor.begin_window("Anna Beispiel", "CDU", 100.0, 100.0)
    floor.end_window(w_open)

    w_body = [
        (145.0, "Die Kosten liegen laut Vorlage bei 2,4 Millionen Euro."),
    ]
    floor.begin_window("Anna Beispiel", "CDU", 100.0, 145.0)
    assert floor.attribute_quote(w_body, "bei 2,4 Millionen Euro") == ("Anna Beispiel", "CDU")
    floor.end_window(w_body)
