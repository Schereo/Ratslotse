"""Recherchen und Antwortkopien gehören zum Gesprächsverlauf — auch beim Löschen und bei der Frist.

Befund 03.10.2026: ``deep_research_jobs`` hielt Frage und Bericht jeder
gründlichen Recherche unbegrenzt mit dem Konto fest, auch wenn das Konto dem
Speichern von Gesprächen nie zugestimmt hatte; „Alle Gespräche löschen" meldete
``deleted: 0`` und ließ sie stehen.
"""
from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timedelta
from pathlib import Path

from kern.store import Store

ROOT = Path(__file__).resolve().parents[1]


def _konto(store: Store, email: str, speichern: int | None) -> int:
    uid = store.create_web_user(email, "x" * 60)
    if speichern is not None:
        store.set_qa_speichern(uid, bool(speichern))
    return uid


def _alt(store: Store, job_id: str, tage: int) -> None:
    stempel = (datetime.utcnow() - timedelta(days=tage)).isoformat(timespec="seconds")
    with store._conn:
        store._conn.execute("UPDATE deep_research_jobs SET created = ?, updated = ? WHERE id = ?",
                            (stempel, stempel, job_id))


def _job(store: Store, uid: int, frage: str, status: str = "fertig", tage: int = 0) -> str:
    job = store.deep_job_anlegen(uid, frage)
    store.deep_job_update(job, status, bericht=f"Bericht zu {frage}", quellen_json="{}")
    if tage:
        _alt(store, job, tage)
    return job


def _gespraech(store: Store, uid: int, frage: str, job_id: str) -> int:
    gid = store.qa_gespraech_start(uid, frage)
    assert gid is not None
    store.qa_turn_speichern(gid, uid, frage, "Bericht", json.dumps({"deep_job_id": job_id}))
    return gid


def _ids(store: Store) -> set[str]:
    return {r[0] for r in store._conn.execute("SELECT id FROM deep_research_jobs")}


def test_frist_loescht_nur_ohne_einwilligung_und_erst_nach_sieben_tagen(tmp_path):
    store = Store(tmp_path / "r.sqlite")
    ohne = _konto(store, "ohne@example.org", 0)
    nie_gefragt = _konto(store, "nie@example.org", None)
    mit = _konto(store, "mit@example.org", 1)

    alt_ohne = _job(store, ohne, "Stadion?", tage=8)
    alt_nie = _job(store, nie_gefragt, "Radwege?", tage=8)
    frisch_ohne = _job(store, ohne, "Kitas?", tage=6)
    # With consent the report stays as long as its conversation shows it.
    alt_mit = _job(store, mit, "Bäder?", tage=30)
    _gespraech(store, mit, "Bäder?", alt_mit)
    gestrandet = _job(store, mit, "Gespräch schon weg?", tage=30)
    laeuft = _job(store, ohne, "Läuft noch?", status="laeuft", tage=8)

    assert store.deep_jobs_frist_abgelaufen() == 3
    assert gestrandet not in _ids(store)
    assert _ids(store) == {frisch_ohne, alt_mit, laeuft}
    assert alt_ohne not in _ids(store) and alt_nie not in _ids(store)
    # Ein zweiter Lauf findet nichts mehr.
    assert store.deep_jobs_frist_abgelaufen() == 0
    store.close()


def test_alle_loeschen_raeumt_recherchen_ohne_das_kontingent_zurueckzugeben(tmp_path):
    store = Store(tmp_path / "r.sqlite")
    uid = _konto(store, "nutzerin@example.org", 1)
    andere = _konto(store, "andere@example.org", 1)
    gestern = _job(store, uid, "Gestern?", tage=2)
    heute = _job(store, uid, "Heute?")
    laeuft = _job(store, uid, "Läuft?", status="laeuft")
    fremd = _job(store, andere, "Fremd?")
    vorher = store.deep_jobs_heute(uid)

    assert store.deep_jobs_inhalt_loeschen(uid) == 2
    assert gestern not in _ids(store)
    zeile = store._conn.execute(
        "SELECT question, report, sources, seen FROM deep_research_jobs WHERE id = ?",
        (heute,)).fetchone()
    assert tuple(zeile) == ("", None, None, 1)
    # Die leere Zeile zählt weiter: Löschen gibt keine Recherche zurück.
    assert store.deep_jobs_heute(uid) == vorher
    # Laufender Job und fremdes Konto bleiben unberührt.
    assert store.deep_job_get(laeuft, uid)["question"] == "Läuft?"
    assert store.deep_job_get(fremd, andere)["report"] == "Bericht zu Fremd?"
    # Zweiter Klick: nichts mehr zu tun.
    assert store.deep_jobs_inhalt_loeschen(uid) == 0
    store.close()


def test_ein_gespraech_loeschen_nimmt_seinen_bericht_mit(tmp_path):
    """Until 12/2026 question and report outlived the deleted conversation for good."""
    store = Store(tmp_path / "r.sqlite")
    uid = _konto(store, "nutzerin@example.org", 1)
    andere = _konto(store, "andere@example.org", 1)
    gestern, heute = _job(store, uid, "Gestern?", tage=2), _job(store, uid, "Heute?")
    bleibt, fremd = _job(store, uid, "Bleibt?", tage=2), _job(store, andere, "Fremd?", tage=2)
    g_gestern, g_heute = _gespraech(store, uid, "Gestern?", gestern), _gespraech(store, uid, "Heute?", heute)
    _gespraech(store, uid, "Bleibt?", bleibt)
    g_fremd = _gespraech(store, andere, "Fremd?", fremd)
    vorher = store.deep_jobs_heute(uid)

    assert store.qa_gespraech_loeschen(g_fremd, uid) is False
    assert store.qa_gespraech_loeschen(g_gestern, uid) and store.qa_gespraech_loeschen(g_heute, uid)
    assert _ids(store) == {heute, bleibt, fremd}
    assert store.deep_job_get(heute, uid)["question"] == ""
    assert store.deep_job_get(heute, uid)["report"] is None
    assert store.deep_job_get(fremd, andere)["report"] == "Bericht zu Fremd?"
    assert store.deep_jobs_heute(uid) == vorher
    store.close()


def test_cron_setzt_die_frist_durch(tmp_path, monkeypatch):
    pfad = tmp_path / "r.sqlite"
    store = Store(pfad)
    _job(store, _konto(store, "ohne@example.org", 0), "Alt?", tage=9)
    store.close()
    monkeypatch.setenv("RATSLOTSE_DB", str(pfad))
    spec = importlib.util.spec_from_file_location("speicherfristen_test",
                                                  ROOT / "scripts" / "speicherfristen.py")
    assert spec and spec.loader
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    assert modul.main() == {"recherchen_geloescht": 1, "antwortkopien_geloescht": 0}


def _copy(store: Store, uid: int, question: str, *, hours: int, conversation: int | None = None) -> str:
    record = store.qa_answer_record_save(uid, question, "Antwort", [], {})
    if conversation is not None:
        assert store.qa_turn_speichern(conversation, uid, question, "Antwort", json.dumps({"answer_id": record}))
    stamp = (datetime.utcnow() - timedelta(hours=hours)).isoformat(timespec="seconds")
    with store._conn:
        store._conn.execute("UPDATE qa_answer_records SET created_at = ? WHERE id = ?", (stamp, record))
    return record


def test_answer_copies_live_as_long_as_their_conversation(tmp_path):
    """The consent card says that nothing is kept without saving; until
    24.12.2026 the copy for the share button stayed for 90 days all the same."""
    store = Store(tmp_path / "r.sqlite")
    declined = _konto(store, "ohne@example.org", 0)
    saves = _konto(store, "mit@example.org", 1)
    one, two = (store.qa_gespraech_start(saves, t) for t in ("Eins", "Zwei"))

    fresh = _copy(store, declined, "Stadion?", hours=0)
    kept = _copy(store, saves, "Kitas?", hours=24 * 30, conversation=one)
    other = _copy(store, saves, "Bäder?", hours=24 * 30, conversation=two)
    too_old = _copy(store, saves, "Alt?", hours=24 * 91, conversation=one)
    late = _copy(store, declined, "Radwege?", hours=25)
    loose = _copy(store, saves, "Ohne Gespräch?", hours=25)
    # Someone else's turn that names the copy does not keep it alive.
    store.qa_turn_speichern(one, saves, "Fremd?", "Antwort", json.dumps({"answer_id": late}))

    store.qa_answer_records_expired()  # every save above has already run it, too
    assert not any(store.qa_answer_record_get(r, u) for r, u in ((too_old, saves), (late, declined), (loose, saves)))
    assert store.qa_answer_record_get(fresh, declined)

    # Deleting a conversation takes its copies along, and only those.
    assert store.qa_gespraech_loeschen(one, saves)
    assert store.qa_answer_record_get(kept, saves) is None
    assert store.qa_answer_record_get(other, saves)
    store.qa_gespraeche_loeschen(saves)
    assert store.qa_answer_record_get(other, saves) is None
    assert store.qa_answer_record_get(fresh, declined)
    store.close()
