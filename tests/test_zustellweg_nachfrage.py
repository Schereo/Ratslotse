"""Die Nachfrage „Soll Lotti dir per E-Mail Bescheid sagen?" (``Store.delivery_ask``).

Ein Tor vor Nutzern: Fragt es zu oft, drängelt Ratslotse nach einem Nein
weiter; fragt es nie, bleiben Konten mit Themen stumm — am 07.12.2026 waren das
13 von 40. Beide Fehler fallen niemandem auf, deshalb der Test.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from kern.store import Store


def _vor(stunden: int) -> str:
    return (datetime.utcnow() - timedelta(hours=stunden)).isoformat(timespec="seconds")


def _konto(store: Store, email: str, *, kanal: str = "off", eingerichtet_vor_h: int = 48) -> int:
    uid = store.create_web_user(email, "x", "user", "active", email_verified=True)
    # Derselbe Schreibweg wie die Registrierung: Vorbelegung, keine Entscheidung.
    store.set_delivery_channel(uid, kanal)
    with store._conn:
        store._conn.execute(
            "UPDATE web_users SET setup_step = 3, setup_done_at = ?, created_at = ? WHERE id = ?",
            (_vor(eingerichtet_vor_h), _vor(eingerichtet_vor_h), uid))
    return uid


def test_gefragt_wird_nur_wer_stumm_ist_und_nie_entschieden_hat(tmp_path):
    store = Store(str(tmp_path / "ratslotse.sqlite"))
    try:
        stumm = _konto(store, "stumm@example.org")
        store.add_topic(stumm, "Stadion", "Neubau des Stadions an der Maastrichter Straße")
        ohne_anlass = _konto(store, "leer@example.org")
        mit_mail = _konto(store, "mail@example.org", kanal="email")
        store.add_topic(mit_mail, "Radwege", "Ausbau der Radwege")
        frisch = _konto(store, "frisch@example.org", eingerichtet_vor_h=2)
        store.add_topic(frisch, "Kita", "Kita-Plätze und Beiträge")

        assert store.delivery_ask(stumm) == {"ask": True, "topics": 1, "committees": 0, "missed": 0}
        # Nichts, woran eine Meldung hinge — dann gibt es auch nichts zu fragen.
        assert store.delivery_ask(ohne_anlass)["ask"] is False
        assert store.delivery_ask(mit_mail)["ask"] is False
        # Der Assistent hat gerade erst gefragt.
        assert store.delivery_ask(frisch)["ask"] is False

        # Ein Nein ist eine Antwort: „off" als eigene Entscheidung, danach Ruhe.
        store.set_delivery_channel(stumm, "off")
        store.mark_delivery_decided(stumm)
        assert store.delivery_ask(stumm)["ask"] is False
    finally:
        store.close()


def test_die_spalte_kommt_auch_auf_eine_gewachsene_datenbank(tmp_path):
    """Schema UND Migration: Lokal und in CI ist die Datenbank immer frisch,
    auf dev und Prod entsteht die Spalte nur über ``_migrate``."""
    pfad = str(tmp_path / "ratslotse.sqlite")
    store = Store(pfad)
    uid = _konto(store, "alt@example.org")
    store.add_topic(uid, "Stadion", "Neubau des Stadions")
    with store._conn:
        store._conn.execute("ALTER TABLE web_users DROP COLUMN delivery_decided_at")
    store.close()

    store = Store(pfad)
    try:
        assert store.delivery_ask(uid)["ask"] is True
    finally:
        store.close()
