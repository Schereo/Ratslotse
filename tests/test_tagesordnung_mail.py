"""The agenda mail: complete, never twice, and never stopped by a model.

What can go wrong silently here: an item missing from the mail (nobody notices
what is not there), three trifles crowned "Das Wichtigste", a report shown as a
vote, and a failing model call or a broken context that costs the whole mail.
The layout itself is checked by looking at it, not here.
"""
from __future__ import annotations

import importlib.util
from datetime import date, timedelta
from pathlib import Path

import pytest

from council import tagesordnung_mail
from council.mail_bausteine import sitzung_laden
from council.store import CouncilStore


@pytest.fixture
def store(tmp_path):
    s = CouncilStore(tmp_path / "council.sqlite")
    yield s
    s.close()


@pytest.fixture
def skript(monkeypatch):
    """``scripts/check_committees.py`` without model calls."""
    pfad = Path(__file__).resolve().parent.parent / "scripts" / "check_committees.py"
    spec = importlib.util.spec_from_file_location("check_committees_mail", pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    import council.impact
    monkeypatch.setattr(modul.social_text, "schreibe_fehlende", lambda *a, **kw: (0, 0))
    monkeypatch.setattr(council.impact, "rate_agenda_batch", lambda *a, **kw: [])
    return modul


def _sitzung(store, ksinr=1, tage=7):
    tag = (date.today() + timedelta(days=tage)).isoformat()
    store._conn.execute(
        "INSERT OR REPLACE INTO council_sessions (ksinr, committee, session_date, "
        "session_time, location, fetched_at) VALUES (?, 'Ausschuss für Stadtgrün', ?, "
        "'17:00', 'Alte Fleiwa', 'x')", (ksinr, tag))
    store._conn.commit()


def _punkt(store, ksinr, nummer, title, kvonr=None):
    store._conn.execute(
        "INSERT INTO council_agenda_items (ksinr, item_number, title, is_public, kvonr) "
        "VALUES (?, ?, ?, 1, ?)", (ksinr, nummer, title, kvonr))
    if kvonr:
        store._conn.execute(
            "INSERT OR REPLACE INTO council_templates (kvonr, template_number, title, raw_text, "
            "fetched_at) VALUES (?, '26/0592', ?, 'Sachverhalt: 8,6 Hektar.', 'x')",
            (kvonr, title))
    store._conn.commit()


#: The agenda of Tim's finding on 03.09.2026, cut down to what matters.
_TOPS = [
    ("Ö 5", "Bericht: Altarm an der Haaren", "Der Ausschuss erhält einen Bericht zum Altarm.", 20),
    ("Ö 6", "Beratungsangebot für Wohnungseigentümergemeinschaften",
     "Vorgestellt wird ein Beratungsangebot.", 25),
    ("Ö 7", "Förderprogramm 2026 Klimaschutz im Altbau",
     "Der Ausschuss informiert sich über den Stand des Förderprogramms.", 35),
    ("Ö 8.1.2", "Antrag der CDU-Fraktion: Baumschutzsatzung aussetzen",
     "Die CDU beantragt, die Baumschutzsatzung auszusetzen.", 80),
    ("Ö 8.3", "Antrag der CDU-Fraktion: Ehemaliger Schießstand",
     "Die CDU beantragt Ermittlungen zu Materialien auf dem Schießstand.", 70),
    ("Ö 8.6", "Kastanien-Miniermotte", "Der Ausschuss befasst sich mit der Miniermotte.", 30),
]


def _tagesordnung(store, werte: dict[str, int] | None = None):
    _sitzung(store)
    for nummer, title, _satz, wert in _TOPS:
        _punkt(store, 1, nummer, title)
        if werte is None or nummer in werte:
            store.save_agenda_impact(1, nummer, wert if werte is None else werte[nummer], "x")
    return sitzung_laden(store, 1), [{"number": n, "text": satz} for n, _t, satz, _w in _TOPS]


def _wo(html: str, nummer: str) -> int:
    assert html.count(f">{nummer}</td>") == 1, f"{nummer} steht {html.count(f'>{nummer}</td>')}-mal in der Mail"
    return html.index(f">{nummer}</td>")


def test_jeder_punkt_genau_einmal_das_wichtigste_zuerst(store):
    """At most three above the threshold, in agenda order — 80, 70 and 35 here."""
    html, push = tagesordnung_mail.neu(*_tagesordnung(store), store)
    stellen = {n: _wo(html, n) for n, *_ in _TOPS}
    assert stellen["Ö 7"] < stellen["Ö 8.1.2"] < stellen["Ö 8.3"] < min(
        stellen["Ö 5"], stellen["Ö 6"], stellen["Ö 8.6"])
    assert "Das Wichtigste" in html and "<b>6 inhaltliche Punkte</b>" in html
    assert push.startswith("Förderprogramm 2026")
    assert "\n" not in html                      # the shell renders pre-wrap


@pytest.mark.parametrize("werte", [{}, {n: 15 for n, *_ in _TOPS}], ids=["unbewertet", "nur Routine"])
def test_ohne_gewicht_keine_hervorhebung(store, werte):
    """No rating, no ranking — and no three crowned trifles either."""
    html, _ = tagesordnung_mail.neu(*_tagesordnung(store, werte), store)
    assert "Das Wichtigste" not in html
    for n, *_ in _TOPS:
        _wo(html, n)


def test_wo_die_daten_schweigen_steht_keine_behauptung(store):
    """An item without a known kind is not a "Bericht · keine Abstimmung"."""
    _sitzung(store)
    for n in range(5, 11):
        _punkt(store, 1, f"Ö {n}", f"Sache {n}")
    html, _ = tagesordnung_mail.neu(
        sitzung_laden(store, 1), [{"number": f"Ö {n}", "text": None} for n in range(5, 11)], store)
    assert "keine Abstimmung" not in html and "Wird entschieden" not in html


def test_kaputter_kontext_kostet_die_mail_nichts(store, monkeypatch):
    s, punkte = _tagesordnung(store)
    echt = tagesordnung_mail.themen_mail.kontext_laden

    def kaputt(session, nummern, st, **kw):
        if st is not None:
            raise RuntimeError("database is locked")
        return echt(session, nummern, st, **kw)

    monkeypatch.setattr(tagesordnung_mail.themen_mail, "kontext_laden", kaputt)
    html, _ = tagesordnung_mail.neu(s, punkte, store)
    for n, *_ in _TOPS:
        _wo(html, n)


def test_der_dringlichkeitsantrag_heisst_in_der_mail_wie_er_heisst(store):
    """"DZT 1" is a number we assign ourselves; nobody finds it in the council
    information system."""
    _sitzung(store)
    _punkt(store, 1, "DZT 1", "Dringlichkeitsantrag: Untersuchung der Flugplatzbäke")
    html, push = tagesordnung_mail.neu(
        sitzung_laden(store, 1), [{"number": "DZT 1", "text": "Beantragt ist eine Untersuchung."}], store)
    sichtbar = html.replace("top=DZT%201", "")
    assert "DZT 1" not in sichtbar and "DZT 1" not in push
    assert "Dringlichkeitsantrag" in html


def test_gespeicherte_saetze_brauchen_kein_modell(store, skript):
    """Any stored block — also the finished HTML from before 12/2026 — means:
    written for this state. '' is "formalities only", None is not written yet,
    and sentences of another agenda state are none."""
    _sitzung(store)
    assert skript._gespeicherte_punkte(store, 1, "h1") is None
    store.save_summary(1, "h1", "")
    assert skript._gespeicherte_punkte(store, 1, "h1") == []
    store.save_summary(1, "h2", "<div class='rl-top'>alter Block</div>")
    store.save_item_summaries(1, "h2", [{"number": "Ö 5", "summary": "Satz."}])
    assert skript._gespeicherte_punkte(store, 1, "h2") == [{"number": "Ö 5", "summary": "Satz."}]
    store.save_summary(1, "h3", "<div class='rl-top'>alter Block</div>")
    assert skript._gespeicherte_punkte(store, 1, "h3") is None


def test_ein_fehlschlag_der_modelle_haelt_die_mail_nicht_auf(store, skript, monkeypatch):
    """Card texts and ratings are extras: when they fail, the sentences still go
    out. When the sentences fail, nothing is stored, so the next run retries."""
    import council.impact

    def kaputt(*a, **kw):
        raise RuntimeError("OpenRouter 502")

    s, _ = _tagesordnung(store, {})
    monkeypatch.setattr(skript.social_text, "schreibe_fehlende", kaputt)
    monkeypatch.setattr(council.impact, "rate_agenda_batch", kaputt)
    monkeypatch.setattr(skript, "summarize_agenda_items",
                        lambda **kw: [{"number": "Ö 5", "summary": "Satz."}])
    assert skript._punkte_schreiben(store, s, "h1") == [{"number": "Ö 5", "summary": "Satz."}]

    monkeypatch.setattr(skript, "summarize_agenda_items", kaputt)
    assert skript._punkte_schreiben(store, s, "h2") is None
    assert store.get_cached_summary(1, "h2") is None


def test_eine_sitzung_gezielt_und_ohne_zeitfenster(store):
    """Mit ``ksinr`` zählt nur diese Sitzung — und ihr Termin darf weiter als
    die drei Wochen des Nachtlaufs entfernt liegen: Tagesordnungen erscheinen
    manchmal früher, und die Mail geht trotzdem sofort raus."""
    _sitzung(store, ksinr=1, tage=60)
    _sitzung(store, ksinr=2, tage=3)
    _punkt(store, 1, "Ö 5", "Bebauungsplan 837", kvonr=101)
    _punkt(store, 2, "Ö 5", "Ein Punkt der anderen Sitzung", kvonr=102)

    offen = store.agenda_items_needing_social_text(ksinr=1)
    assert [(p["ksinr"], p["item_number"]) for p in offen] == [(1, "Ö 5")]
    # Der Nachtlauf sieht die Sitzung in 60 Tagen weiterhin nicht.
    assert [p["ksinr"] for p in store.agenda_items_needing_social_text()] == [2]


def test_die_bewertung_der_mail_holt_nur_diese_sitzung_und_ohne_zeitfenster(store):
    """Der Tranchen-Lauf schaut 21 Tage voraus; die Mail geht raus, sobald die
    Tagesordnung erscheint — und die kann früher da sein."""
    _sitzung(store, ksinr=1, tage=60)
    _sitzung(store, ksinr=2, tage=3)
    _punkt(store, 1, "Ö 5", "Ein inhaltlicher Punkt dieser Sitzung")
    _punkt(store, 2, "Ö 5", "Ein Punkt der anderen Sitzung")

    offen = store.agenda_items_needing_impact(ksinr=1)
    assert [(p["ksinr"], p["item_number"]) for p in offen] == [(1, "Ö 5")]
    assert [p["ksinr"] for p in store.agenda_items_needing_impact()] == [2]
    # Auch mit Deckel bleibt der Sitzungs-Filter stehen (der Deckel hängt an
    # denselben Parametern wie die Sitzung).
    assert [p["ksinr"] for p in store.agenda_items_needing_impact(limit=5, ksinr=1)] == [1]


def test_widmung_und_dringlichkeit_gelten_auch_in_der_mail(store):
    """Dieselben lesezeitigen Korrekturen wie auf der Wochen-Karte — sonst
    hieße ein Punkt an zwei Stellen verschieden wichtig."""
    _sitzung(store)
    _punkt(store, 1, "Ö 5", "Widmung der Straße Im Technologiepark")
    _punkt(store, 1, "DZT 1", "Dringlichkeitsantrag der Fraktion")
    store.save_agenda_impact(1, "Ö 5", 70, "hoch bewertet")
    store.save_agenda_impact(1, "DZT 1", 30, "niedrig bewertet")

    wichtig = store.agenda_wichtigkeit(1)
    assert wichtig["Ö 5"] <= 15
    assert wichtig["DZT 1"] > 30
