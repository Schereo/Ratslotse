"""Die Wirkungsmessung (``kern/wirkung.py``): Register, Zahlen, Erinnerung.

Ein Zähler, der im Register steht, aber nirgends geschrieben wird, steht
dauerhaft auf 0 und sieht aus wie „wirkt nicht" — dieselbe Falle wie bei den
Ereignissen (``tests/test_ereignisse.py``). Und die Anteile sind Zahlen, nach
denen entschieden wird, ob ein Feature bleibt.
"""
from __future__ import annotations

from datetime import date

from kern import seitenaufrufe, wirkung
from kern.store import Store
from kern.traffic import BOT_PAGES


def test_das_register_zeigt_nur_auf_was_es_gibt():
    bekannt = {key for key, _ in Store.EREIGNISSE}
    for m in wirkung.MESSUNGEN.values():
        date.fromisoformat(m.pruefen_am)
        for t in m.trichter:
            fehlt = [k for k in t.schritte if k not in bekannt]
            assert not fehlt, f"{m.key}: {fehlt} stehen nicht in Store.EREIGNISSE"
            assert len(t.schritte) >= 2, f"{m.key}: ein Trichter braucht Nenner und Schritt"
        assert m.trichter or m.ergebnis or m.seiten or m.crawler_seiten, f"{m.key}: misst nichts"
        fremd = [r for r in m.seiten if r not in seitenaufrufe.ROUTEN]
        assert not fremd, f"{m.key}: {fremd} stehen nicht in kern/seitenaufrufe.py — sie zählen nie"
        fremd = [c for c in m.crawler_seiten if c not in BOT_PAGES]
        assert not fremd, f"{m.key}: {fremd} sind keine Seitenart in kern/traffic.BOT_PAGES"
        if m.ergebnis:
            assert m.ergebnis in Store.WIRKUNG_ERGEBNISSE, f"{m.key}: Ergebnis {m.ergebnis!r} fehlt"
    benutzt = {m.ergebnis for m in wirkung.MESSUNGEN.values() if m.ergebnis}
    assert set(Store.WIRKUNG_ERGEBNISSE) <= benutzt, "Ergebnis-Abfrage ohne Messung"


def test_trichter_zaehlt_konten_ohne_betreiber(tmp_path):
    """Zwei Konten sehen die Frage, eines sagt Ja; das Admin-Konto klickt
    dreimal Ja und zählt nicht mit. Ergebnis: 1 von 2, also 50 %."""
    store = Store(str(tmp_path / "ratslotse.sqlite"))
    try:
        a = store.create_web_user("a@example.org", "x", "user", "active", email_verified=True)
        b = store.create_web_user("b@example.org", "x", "user", "active", email_verified=True)
        chef = store.create_web_user("chef@example.org", "x", "admin", "active", email_verified=True)
        for uid in (a, b, chef):
            store.record_activity(uid, "setup_mail_shown", "web")
        store.record_activity(a, "setup_mail_yes", "web")
        store.record_activity(a, "setup_mail_yes", "web")  # zweimal geklickt: ein Konto
        store.record_activity(chef, "setup_mail_yes", "web", anzahl=3)

        messung = next(m for m in store.wirkung(30)["measurements"] if m["key"] == "zustellweg-frage")
        gezeigt, ja, nein = messung["funnels"][0]["steps"]
        assert (gezeigt["users"], ja["users"], nein["users"]) == (2, 1, 0)
        assert ja["share"] == 0.5
        assert gezeigt["share"] is None
    finally:
        store.close()


def test_der_herzschlag_erinnert_am_tag_und_dann_woechentlich():
    m = wirkung.Messung(key="x", titel="X", frage="?", ziel="!", pruefen_am="2027-01-18",
                        ergebnis="stumme_konten")
    tage = {d: wirkung.erinnern(m, date(2027, 1, d)) for d in (17, 18, 19, 24, 25, 26)}
    assert tage == {17: False, 18: True, 19: False, 24: False, 25: True, 26: False}
