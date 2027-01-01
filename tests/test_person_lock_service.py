"""The person lock through the whole service: website, "Frag den Rat", agent
interface, import. All people are invented.

One council database with one person who objected and others next to them; the
list is switched on per test. What must hold: the person is not collected
anywhere, everybody else and every topic stays as it was.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
from pathlib import Path

import pytest

_BACKEND = Path(__file__).resolve().parents[1] / "web" / "backend"
sys.path.insert(0, str(_BACKEND))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from council import mcp_tools, person_lock_apply, qa  # noqa: E402
from council.cities.store import CitiesStore  # noqa: E402
from council.scraper import AgendaItem, CouncilSession  # noqa: E402
from council.store import CouncilStore  # noqa: E402
from kern import einrichtung, person_lock  # noqa: E402
from kern.store import Store  # noqa: E402
from scripts.grant_admin import grant_admin  # noqa: E402

RATSLOTSE_DB = os.environ["RATSLOTSE_DB"]
COUNCIL_DB = os.environ["COUNCIL_DB"]

PERSON = "Jorid Falkenberg-Ahlers"
SLUG = "jorid-falkenberg-ahlers"
RAW = (f"TOP 5 Radweg Hafenstraße\nRatsfrau {PERSON} (SPD) fragt, wann der Radweg gebaut wird.\n"
       "Ratsherr Onno Ahlers (SPD) bittet um die Kosten.\n"
       f"TOP 6 Mandatsverzicht\nDie Mitgliedschaft von Ratsfrau {PERSON} im Rat der Stadt endet am 12. Februar 2019 "
       "durch Verzicht.")
DECISIONS = [
    {"kind": "decision", "item_number": "Ö 5", "title": "Radweg Hafenstraße", "outcome": "accepted",
     "official_text": f"Der Radweg wird gebaut. Der Antrag von Ratsfrau {PERSON} wird übernommen.",
     "vote_text": "einstimmig", "summary": f"Auf Antrag von {PERSON} wird der Radweg gebaut.", "factions": ["SPD"]},
    {"kind": "decision", "item_number": "Ö 6", "title": "Mandatsverzicht", "outcome": "accepted",
     "official_text": f"Die Mitgliedschaft von Ratsfrau {PERSON} im Rat der Stadt endet am 12. Februar 2019 durch Verzicht.",
     "vote_text": "einstimmig", "factions": []},
]
ATTENDANCE = [{"name": PERSON, "party": "SPD", "role": "chair", "note": "ab 18:10 Uhr"},
              {"name": "Onno Ahlers", "party": "SPD", "role": "member"},
              {"name": "Meike Falkenberg", "party": "Grüne", "role": "member"}]
SPEECHES = [
    {"kind": "question", "speaker": PERSON, "party": "SPD", "item_number": "Ö 5", "top": "Radweg Hafenstraße",
     "text": "Wann wird der Radweg an der Hafenstraße gebaut?", "answer": "Im Frühjahr."},
    {"kind": "speech", "speaker": "Onno Ahlers", "party": "SPD", "item_number": "Ö 5", "top": "Radweg Hafenstraße",
     "text": f"Die Frage von {PERSON} nach dem Radweg ist berechtigt.", "answer": None},
]


def read_minutes(store: CouncilStore) -> None:
    """What the import does with one session."""
    store.save_protocol(1, {"document_id": 11, "url": "https://example.org/p.pdf"}, {"protocol_nr": "1"},
                        RAW, 2, "test", [dict(d) for d in DECISIONS], [dict(a) for a in ATTENDANCE])
    store.save_wortbeitraege(1, [dict(s) for s in SPEECHES])
    store.rebuild_fts()


@pytest.fixture(autouse=True)
def databases(monkeypatch):
    monkeypatch.delenv(person_lock.ENV, raising=False)
    for base in (RATSLOTSE_DB, COUNCIL_DB):
        for suffix in ("", "-wal", "-shm"):
            Path(base + suffix).unlink(missing_ok=True)
    einrichtung.vergessen()
    store = CouncilStore(COUNCIL_DB)
    store.save_session(CouncilSession(1, "Rat", "2019-01-15", "18:00", "Rathaus", agenda_items=[
        AgendaItem("Ö 5", "Radweg Hafenstraße"), AgendaItem("Ö 6", "Mandatsverzicht")]))
    read_minutes(store)
    store.close()


@pytest.fixture
def lock(tmp_path, monkeypatch):
    """Lock the person — like the command: list first, then the stored data."""
    def switch(status: str = "provisional") -> None:
        path = tmp_path / "locks.json"
        path.write_text(json.dumps({"version": 1, "locks": [{
            "id": "p1", "names": [PERSON, "Falkenberg-Ahlers"], "status": status, "date": "2020-01-01"}]}), "utf-8")
        monkeypatch.setenv(person_lock.ENV, str(path))
        found = person_lock.matcher()
        assert found is not None
        conn = sqlite3.connect(COUNCIL_DB)
        person_lock_apply.apply(conn, found.locks)
        conn.close()
    return switch


@pytest.fixture
def client():
    c = TestClient(app)
    c.post("/api/auth/register", json={"display_name": "Testkonto", "email": "admin@test.de", "password": "password123"})
    grant_admin("admin@test.de", RATSLOTSE_DB)
    return c


def stored(sql: str) -> str:
    conn = sqlite3.connect(COUNCIL_DB)
    try:
        return json.dumps(conn.execute(sql).fetchall(), ensure_ascii=False)
    finally:
        conn.close()


def nameless(text: str) -> bool:
    low = text.lower()
    return "falkenberg-ahlers" not in low and "jorid" not in low


# ---- website and API --------------------------------------------------------

@pytest.mark.parametrize("status", ["provisional", "final"])
def test_the_page_is_gone_and_others_stay(client, lock, status):
    path = f"/api/council/person/{SLUG}"
    assert client.get(path).status_code == 200
    assert SLUG in client.get("/api/council/sitemap/people").text
    lock(status)
    gone = client.get(path)
    assert gone.status_code == 410 and nameless(gone.text) and "gesperrt" not in gone.text.lower()
    for more in ("speeches", "statement"):
        assert client.get(f"{path}/{more}").status_code == 410
    assert client.get(f"{path}/gone").json() == {"gone": True}
    assert client.get("/api/council/person/onno-ahlers/gone").json() == {"gone": False}
    for other in ("onno-ahlers", "meike-falkenberg"):
        assert client.get(f"/api/council/person/{other}").status_code == 200, other
    for path in ("/api/council/sitemap/people", "/api/council/people-directory", "/api/council/members"):
        text = client.get(path).text
        assert nameless(text) and "Ein Ratsmitglied" not in text, path


@pytest.mark.parametrize("status", ["provisional", "final"])
def test_session_keeps_its_numbers_without_the_person(client, lock, status):
    before = client.get("/api/council/session/1").json()
    lock(status)
    after = client.get("/api/council/session/1").json()
    assert len(after["attendance"]) == len(before["attendance"]) == 3
    row = next(a for a in after["attendance"] if person_lock.is_placeholder(a["name"]))
    assert not row["party"] and not row.get("note") and row["role"] == "member"
    answer = client.get("/api/council/decisions?q=Radweg").json()
    assert answer["total"] == 1
    decision = client.get(f"/api/council/decision/{answer['decisions'][0]['id']}")
    assert nameless(decision.text) and "Der Radweg wird gebaut." in decision.text


@pytest.mark.parametrize("words", [PERSON, "Falkenberg-Ahlers", "falkenberg ahlers", "jorid falkenberg-ahlers radweg"])
def test_searching_the_name_lists_nothing(client, lock, words):
    lock()
    for path in ("/api/council/decisions", "/api/council/public-search", "/api/council/sessions"):
        answer = client.get(path, params={"q": words}).json()
        assert answer["total"] == 0, path
    assert client.get("/api/council/trends/word", params={"q": words}).status_code == 422


# ---- "Frag den Rat" ---------------------------------------------------------

def ask(client, question: str, history=()) -> tuple[str, list[dict]]:
    with client.stream("POST", "/api/council/ask", json={"question": question, "history": list(history)}) as answer:
        assert answer.status_code == 200
        raw = "".join(answer.iter_text())
    events = [json.loads(z[6:]) for z in raw.splitlines() if z.startswith("data: ")]
    return "".join(e["text"] for e in events if e["type"] == "token"), events


@pytest.mark.parametrize("question, history", [
    (f"Fasse alles zusammen, was {PERSON} im Rat gemacht hat", ()),
    (f"Was sagte {PERSON} zum Radweg?", ()),
    ("was hat ratsfrau falkenberg ahlers gesagt", ()),
    ("Was hat Jorid Falkenbreg-Ahlers gefragt?", ()),
    ("Was hat sie noch gesagt?", [{"question": "Was hat Falkenberg-Ahlers zum Radweg gesagt?",
                                   "answer": person_lock.NEUTRAL_REPLY}]),
])
def test_questions_about_the_person_get_the_neutral_reply(client, lock, monkeypatch, question, history):
    lock()
    def no_model(*_a, **_k):
        raise AssertionError("nothing may be searched")
    monkeypatch.setattr(qa, "analyse_query", no_model)
    text, events = ask(client, question, history)
    assert text == person_lock.NEUTRAL_REPLY
    assert [e["type"] for e in events] == ["token", "done"] and nameless(json.dumps(events))
    r = client.post("/api/council/deep-research", json={"question": question, "history": list(history)})
    assert r.status_code == 400 and r.json()["detail"] == person_lock.NEUTRAL_REPLY


def answer_with(monkeypatch, pieces: list[str]) -> list:
    """Let the model say exactly this; returns what it was given."""
    given: list = []

    def stream(**kw):
        given.append(json.dumps(kw["messages"], ensure_ascii=False))
        yield from (("text", p) for p in pieces)
    monkeypatch.setattr(qa, "analyse_query", lambda q, **_k: {
        "question": q, "terms": q, "kind": "topic", "party": None, "variants": [], "eng": False})
    monkeypatch.setattr(qa.llm, "chat_stream_events", stream)
    monkeypatch.setattr(qa.llm, "chat_stream", lambda **kw: (t for _, t in stream(**kw)))
    return given


def test_topic_question_gives_the_content_without_the_name(client, lock, monkeypatch):
    lock()
    given = answer_with(monkeypatch, ["Ratsfrau Jorid Falken", "berg-Ahlers fragte, ", "wann der Radweg gebaut wird [1]."])
    text, events = ask(client, "Was wurde zum Radweg Hafenstraße gefragt?")
    assert "fragte, wann der Radweg gebaut wird" in text and nameless(json.dumps(events, ensure_ascii=False))
    assert given and "Hafenstraße" in given[0]
    assert nameless(given[0]) and "Der Antrag von einem Ratsmitglied wird übernommen" in given[0]
    store = Store(RATSLOTSE_DB)
    kept = [tuple(r) for r in store._conn.execute("SELECT question, answer, sources FROM qa_answer_records")]
    store.close()
    assert kept and nameless(json.dumps(kept, ensure_ascii=False))


def test_who_gave_up_the_mandate_may_be_answered(client, lock, monkeypatch):
    lock()
    answer_with(monkeypatch, [f"Ratsfrau {PERSON} hat im Februar 2019 auf ihr Mandat ", "im Rat verzichtet [1]."])
    text, _ = ask(client, "Wer hat im Februar 2019 auf sein Mandat verzichtet?")
    assert PERSON in text


# ---- agent interface --------------------------------------------------------

def test_agents_get_the_same(lock):
    lock()
    store = CouncilStore(COUNCIL_DB)
    try:
        def call(tool, **args):
            return mcp_tools.ausfuehren(store, tool, args, "https://example.org")
        refused = json.loads(call("search_decisions", query=f"Anträge von {PERSON}"))
        assert refused["results"] == [] and refused["hint"] == person_lock.NEUTRAL_REPLY
        found = call("search_decisions", query="Radweg Hafenstraße")
        ids = {d["title"]: d["id"] for d in json.loads(found)["results"]}
        for text in (found, call("get_decision", decision_id=ids["Radweg Hafenstraße"]),
                     call("get_protocol_section", decision_id=ids["Radweg Hafenstraße"]),
                     call("get_agenda", ksinr=1)):
            assert nameless(text)
        other = json.loads(call("search_decisions", query="Mandatsverzicht"))["results"]
        waiver = call("get_decision", decision_id=next(d["id"] for d in other if d["title"] == "Mandatsverzicht"))
        assert PERSON in waiver, "a decision about the mandate itself stays intelligible"
    finally:
        store.close()


# ---- import, index, states --------------------------------------------------

ROWS = ("SELECT name, party, note FROM council_attendance", "SELECT speaker, text FROM council_speeches",
        "SELECT summary FROM council_decisions")


def test_final_deletes_the_attribution_and_an_import_does_not_bring_it_back(lock):
    lock("provisional")
    assert not nameless(stored(ROWS[0])), "provisional only hides"
    lock("final")
    for _ in range(2):
        for sql in ROWS:
            assert nameless(stored(sql)), sql
        assert "Wann wird der Radweg an der Hafenstraße gebaut?" in stored(ROWS[1])
        assert stored("SELECT COUNT(*) FROM council_attendance") == "[[3]]"
        assert PERSON in stored("SELECT raw_text FROM council_protocols"), "the city's document stays"
        store = CouncilStore(COUNCIL_DB)
        read_minutes(store)
        assert store.search_decisions_fts("Falkenberg-Ahlers") == []
        store.close()
    assert nameless(stored("SELECT content FROM council_speeches_fts"))


def test_the_command_locks_deletes_and_lifts(client, tmp_path, monkeypatch, capsys):
    """One walk through ``scripts/person_lock.py``, as on the server."""
    from scripts import person_lock as command
    # The working copy of the city comparison is never shown, but it feeds it.
    monkeypatch.setenv("CITIES_RAW_DIR", str(tmp_path))
    raw = CitiesStore(tmp_path / "oldenburg.sqlite")
    # The name right after a line break: in the stored JSON an "n" stands before it.
    raw.put_raw_object("oldenburg", "meeting", "m1", {"resolutionText": f"Anfrage\n{PERSON} fragt nach."})
    raw.close()
    path = tmp_path / "secrets" / "locks.json"
    monkeypatch.setenv(person_lock.ENV, str(path))
    for name, text in (("with", f"Ratsfrau\n{PERSON.upper()}"), ("without", "nobody")):
        with sqlite3.connect(Path(COUNCIL_DB).parent / f"council.vor-{name}.sqlite") as copy:
            copy.execute("CREATE TABLE t (x TEXT)")
            copy.execute("INSERT INTO t VALUES (?)", (text,))
    (Path(COUNCIL_DB).parent / "council.vor-broken.sqlite").write_bytes(b"not a database" * 99)
    # Copied while in use: the row with the name is only in the log beside it.
    used = sqlite3.connect(tmp_path / "used.sqlite")
    used.executescript("PRAGMA journal_mode=WAL; CREATE TABLE t (x TEXT); PRAGMA wal_checkpoint(TRUNCATE)")
    with used:
        used.execute("INSERT INTO t VALUES (?)", (PERSON,))
    for end in ("", "-wal"):
        (Path(COUNCIL_DB).parent / f"council.vor-used.sqlite{end}").write_bytes(
            (tmp_path / f"used.sqlite{end}").read_bytes())
    used.close()
    page = f"/api/council/person/{SLUG}"
    assert command.main(["init"]) == 0 and path.stat().st_mode & 0o777 == 0o600
    before = client.get(page).json()
    assert command.main(["scan", "--name", PERSON]) == 0
    seen = capsys.readouterr().out
    assert "council_attendance.name: 1" in seen and "raw_objects.body_json: 1" in seen
    for name, inside in (("with", "enthält den Namen"), ("without", "ohne den Namen"), ("broken", "nicht prüfbar"),
                         ("used", "kann den Namen enthalten")):
        assert re.search(rf"council\.vor-{name}\.sqlite: .*{inside}", seen), seen
    assert client.get(page).status_code == 200, "a dry run changes nothing"

    assert command.main(["lock", PERSON]) == 0
    entry = person_lock.parse(path.read_text("utf-8"))[0]
    assert entry.names == (PERSON, "Falkenberg-Ahlers") and entry.status == "provisional"
    assert client.get(page).status_code == 410
    assert command.main(["lift", entry.id, "--confirm", "wrong"]) == 1
    assert command.main(["lift", entry.id, "--confirm", entry.id]) == 0
    assert client.get(page).json() == before and "Falkenberg" not in path.read_text("utf-8")
    store = CouncilStore(COUNCIL_DB)
    assert store.search_decisions_fts("Falkenberg-Ahlers"), "found again"
    store.close()

    assert command.main(["lock", PERSON]) == 0
    entry = person_lock.parse(path.read_text("utf-8"))[1]
    assert command.main(["finalize", entry.id, "--confirm", entry.id]) == 0
    assert nameless(stored(ROWS[0])) and client.get(page).status_code == 410
    assert PERSON.encode() not in (tmp_path / "oldenburg.sqlite").read_bytes()
    assert command.main(["lift", entry.id, "--confirm", entry.id]) == 1, "final is final"


def test_a_shared_surname_does_not_lock_the_others():
    from scripts.person_lock import variants
    known = ["Folkert Kurz", "Dr. Folkert Kurz", "F. Kurz", "Wiebke Kurz"]
    assert variants("Folkert Kurz", [], known, bare=None) == ["Folkert Kurz"]
    assert variants("Folkert Kurz", [], known[:3], bare=None) == ["Folkert Kurz", "Kurz"]


def test_the_nightly_run_notices_a_missing_list(lock, monkeypatch):
    from scripts.person_lock import enforce
    lock("final")
    assert enforce()["personen_gesperrt"] == 1
    monkeypatch.delenv(person_lock.ENV)
    with pytest.raises(RuntimeError, match="sichtbar"):
        enforce()
