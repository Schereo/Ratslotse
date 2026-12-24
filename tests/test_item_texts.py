"""Texts written per agenda item stay with their item when the agenda is
renumbered (``CouncilStore._texts_follow_items``). On 28.09.2026 an urgent
motion moved the council's agenda by one after the last run of the models:
from then on the page explained donations with the building department's
statutes, and „wichtig" sat on the wrong items."""
from council.scraper import AgendaItem, CouncilSession
from council.store import CouncilStore

BEFORE = [
    ("Ö 5", "Einwohnerfragestunde", ""),
    ("Ö 6", "Ausschuss für Finanzen und Beteiligungen vom 02.09.2026", ""),
    ("Ö 6.1", "Annahme von Zuwendungen durch den Rat - Beschluss", "26/0536"),
    ("Ö 6.2", "Vorschlagsliste ehrenamtliche Richter", "26/0846"),
    ("Ö 7.1", "1. Änderungssatzung der Betriebssatzung", "26/0653"),
    ("Ö 7.2", "Tempo 30 vor Schulen (SPD-Fraktion vom 01.08.2026)", ""),
    ("Ö 7.3", "Zurückgezogener Antrag", "26/0999"),
]
AFTER = [
    ("Ö 5", "Änderung der Fraktionsgröße", "26/1111"),
    ("Ö 6", "Einwohnerfragestunde", ""),
    ("Ö 7", "Ausschuss für Finanzen und Beteiligungen vom 02.09.2026", ""),
    ("Ö 7.1", "Annahme von Zuwendungen durch den Rat - Beschluss Beschluss: ungeändert beschlossen", "26/0536"),
    ("Ö 7.2", "Vorschlagsliste ehrenamtliche Richter - überarbeitet", "26/0846/1"),
    ("Ö 8.1", "1. Änderungssatzung der Betriebssatzung Beschluss: ungeändert beschlossen", "26/0653"),
    ("Ö 8.2", "Tempo 30 vor Schulen (SPD-Fraktion vom 01.08.2026) Beschluss: abgelehnt", ""),
]


def _save(store, items):
    store.save_session(CouncilSession(4705, "Rat", "2026-09-28", "18:00", "PFL", agenda_items=[
        AgendaItem(item_number=n, title=t, template_number=tn, kvonr=None, is_public=True) for n, t, tn in items]))


def _texts(store, table="agenda_item_impact", column="reason"):
    return dict(tuple(r) for r in store._conn.execute(
        f"SELECT item_number, {column} FROM {table} WHERE ksinr = 4705"))


def test_texts_follow_their_items(tmp_path):
    store = CouncilStore(tmp_path / "council.sqlite")
    _save(store, BEFORE)
    with store._conn as conn:
        for number, title, _ in BEFORE:
            conn.execute("INSERT INTO agenda_item_impact VALUES (4705, ?, 50, ?, '2026-09-27')", (number, title))
            conn.execute("INSERT INTO agenda_item_summaries VALUES (4705, ?, ?, 'h', '2026-09-27')", (number, title))

    _save(store, AFTER)

    expected = {
        "Ö 6": "Einwohnerfragestunde", "Ö 7": BEFORE[1][1], "Ö 7.1": BEFORE[2][1], "Ö 7.2": BEFORE[3][1],
        "Ö 8.1": BEFORE[4][1], "Ö 8.2": BEFORE[5][1],
    }
    # Nothing sits on the new item, and the withdrawn motion's text is gone.
    assert _texts(store) == expected
    assert _texts(store, "agenda_item_summaries", "summary") == expected


def test_a_page_read_halfway_costs_no_text(tmp_path):
    store = CouncilStore(tmp_path / "council.sqlite")
    _save(store, BEFORE)
    with store._conn as conn:
        for number, title, _ in BEFORE:
            conn.execute("INSERT INTO agenda_item_impact VALUES (4705, ?, 50, ?, '2026-09-27')", (number, title))

    _save(store, BEFORE[:2])
    _save(store, BEFORE)

    assert _texts(store) == {number: title for number, title, _ in BEFORE}
