"""Texts written per agenda item stay with their item when the agenda is
renumbered (``CouncilStore._texts_follow_items``). On 28.09.2026 an urgent
motion moved the council's agenda by one after the last run of the models:
from then on the page explained donations with the building department's
statutes, and „wichtig" sat on the wrong items."""
from council import item_place
from council.scraper import AgendaItem, CouncilSession
from council.store import CouncilStore
from kern.store import Store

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
    # Dated to the move: scripts/realign_item_texts.py leaves them alone.
    assert set(_texts(store, column="created_at").values()) & {"2026-09-27"} == set()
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


def test_topic_matches_follow_their_items(tmp_path):
    """The matches lie in the accounts database. „Es ist entschieden" reports
    the result under the number a match carries: on 24.12.2026 23 of 783 on
    prod would have named another item's."""
    council, accounts = CouncilStore(tmp_path / "council.sqlite"), Store(tmp_path / "accounts.sqlite")
    _save(council, BEFORE)
    budget, schools = (accounts.add_topic(7, name, name).id for name in ("Finanzen", "Schulen"))
    accounts.replace_agenda_matches(7, 4705, "h", {budget: ["Ö 6.1", "Ö 7.1"], schools: ["Ö 7.2", "Ö 7.3"]},
                                    item_place.identities(council.agenda_items(4705)))

    _save(council, AFTER)
    item_place.follow_items(accounts, council)
    # „Ö 7.3" was withdrawn; its number belongs to nobody, so the match stays.
    expected = {budget: [(4705, "Ö 7.1"), (4705, "Ö 8.1")], schools: [(4705, "Ö 7.3"), (4705, "Ö 8.2")]}
    assert {k: sorted(v) for k, v in accounts.agenda_matches_by_topic(7).items()} == expected
    assert not any(item_place.follow_items(accounts, council).values())


def test_notes_follow_their_items(tmp_path):
    """A note is somebody's text and encrypted for its number: it moves with
    the item, keeps the key it was sealed with, and is never dropped."""
    council, accounts = CouncilStore(tmp_path / "council.sqlite"), Store(tmp_path / "accounts.sqlite")
    _save(council, BEFORE)
    agenda = item_place.identities(council.agenda_items(4705))

    def put(number, text, base=0, place=None):
        ok, row = accounts.put_note(7, "agenda_item", f"4705|{number}", "note", iv="i", ciphertext=text, key_version=1,
                                    base_version=base, place=place, item=agenda[number])
        assert ok
        return row

    first = {number: put(number, title) for number, title, _ in BEFORE if number != "Ö 5"}

    def notes():
        return {n["target_key"].split("|")[1]: (n["ciphertext"], n["sealed_key"].split("|")[1])
                for n in accounts.get_notes(7)}

    _save(council, [*AFTER, ("Ö 7.3", "Neuer Punkt auf alter Nummer", "26/2222")])
    item_place.follow_items(accounts, council)
    moved = {"Ö 7": (BEFORE[1][1], "Ö 6"), "Ö 7.1": (BEFORE[2][1], "Ö 6.1"), "Ö 7.2": (BEFORE[3][1], "Ö 6.2"),
             "Ö 8.1": (BEFORE[4][1], "Ö 7.1"), "Ö 8.2": (BEFORE[5][1], "Ö 7.2"),
             # Withdrawn, and the number belongs to another item now.
             f"Ö 7.3{item_place.GONE}": (BEFORE[6][1], "Ö 7.3")}
    assert notes() == moved
    assert not any(item_place.follow_items(accounts, council).values())

    # A page opened before that still saves under the old number.
    row = put("Ö 7.1", "weitergeschrieben", base=first["Ö 7.1"]["version"])
    assert row["target_key"] == "4705|Ö 8.1" and notes()["Ö 8.1"] == ("weitergeschrieben", "Ö 7.1")
    assert notes()["Ö 7.1"] == moved["Ö 7.1"]

    # The agenda is read again, the job has not come to the notes yet, and
    # somebody opens the page: the session's notes are settled first.
    _save(council, BEFORE)
    assert item_place.follow_notes(accounts, council, 4706) == 0
    assert item_place.follow_notes(accounts, council, 4705) == 6
    assert notes()["Ö 7.1"] == ("weitergeschrieben", "Ö 7.1")
