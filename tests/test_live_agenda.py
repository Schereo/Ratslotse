"""council/live_agenda.py — Änderungen der Tagesordnung live: welche Zitate
einen Punkt nennen, was die Prüfung verwirft, wann gefragt wird, wie es in
die vorläufigen Ergebnisse kommt (Modell gemockt).

Die Zitate stammen aus echten Transkripten (Gladia 30.11.2026, YouTube
16.03./01.06./29.06.2026) — samt der Eigenheiten der Spracherkennung:
„1410" für 14.10, „61 bis 63", „Tagesordnungspunkt" statt „Tagesordnung"."""
from __future__ import annotations

from datetime import datetime, UTC
from types import SimpleNamespace
from unittest import mock

from council import live_agenda, livetracker
from council.scraper import AgendaItem, CouncilSession
from council.store import CouncilStore

ITEMS = [{"item_number": f"Ö {n}", "title": t, "is_public": 1} for n, t in [
    ("2", "Genehmigung der Tagesordnung (öffentlicher Teil)"),
    ("6.1", "Stadion: Stadionneubau Maastrichter Straße - Beschluss"),
    ("6.2", "Ausfallbürgschaft der Stadt Oldenburg für die Stadion GmbH"),
    ("6.3", "Stadion: Grundstücksübertragungen - Beschluss"),
    ("9.2", "Wahl des Kreisjägermeisters und der weiteren Mitglieder des Jagdbeirates - Beschluss"),
    ("10", "Anträge der Fraktionen, Gruppen und Ratsmitglieder"),
    ("10.1", "Zuteilung des stv. Ausschussvorsitz (AfD-Fraktion) - Feststellungsbeschluss"),
    ("10.2", "Feststellungsbeschluss zur Besetzung der Verbandsversammlung des Sparkassenzweckverbandes (Fraktion Bündnis 90/Die Grünen)"),
    ("10.4", "Änderung der Geschäftsordnung – Verlängerung der Ladungsfrist"),
    ("10.6", "Einheitliche Folgenabschätzung für Anträge und Beschlussvorlagen"),
    ("14", "Anträge der Fraktionen"),
    ("14.3", "Zuschuss an Werkstattfilm für Aufarbeitung und Digitalisierung"),
    ("14.9", "Mehrfache Innenentwicklung in der Stadt Oldenburg"),
    ("14.10", "Änderungen der Baumschutzsatzung"),
    ("14.11", "Konzept für öffentliche Toiletten"),
    ("14.12", "Fachaufsichtsbeschwerde Zeziliabrücke"),
]] + [{"item_number": "N 19.1", "title": "gesperrte Information", "is_public": 0}]

AGENDA = live_agenda.Agenda(ITEMS)


# ------------------------------------------------------------ Agenda.named

def test_named_reads_lists_without_dots():
    """29.06.2026, YouTube: Die Erkennung lässt die Punkte weg."""
    ev = "die Tagesordnungspunkte 147, 148, 149 und 1410 abgesetzt werden"
    assert AGENDA.named(ev) == {"14.9", "14.10"}


def test_named_expands_ranges_in_agenda_order():
    """01.06.2026: „Die Tagesordnungspunkte 61 bis 63 …" """
    assert AGENDA.named("Tagesordnungspunkte 61 bis 63") == {"6.1", "6.2", "6.3"}
    assert AGENDA.named("Punkt 6.1 bis 6.3") == {"6.1", "6.2", "6.3"}


def test_named_alle_weiteren_means_the_rest_after_the_running_item():
    """01.06.2026: „Wir vertagen damit alle weiteren Tagesordnungspunkte unter
    Tagesordnungspunkt 15" — gemeint ist, was nach dem laufenden noch kommt,
    nicht, was schon beraten wurde."""
    ev = "Wir vertagen damit alle weiteren Tagesordnungspunkte unter Tagesordnungspunkt 14"
    assert AGENDA.named(ev, current="14.9", called={"14.11"}) >= {"14.9", "14.10", "14.12"}
    assert "14.3" not in AGENDA.named(ev, current="14.9")
    assert "14.11" not in AGENDA.named(ev, current="14.9", called={"14.11"})
    # Ohne „alle weiteren" nennt die Nummer nur den Kopf.
    assert AGENDA.named("Tagesordnungspunkt 14 vertagt") == {"14"}


def test_named_ignores_numbers_that_are_no_item():
    assert AGENDA.named("Wir haben 51 Ratsmitglieder, Protokoll vom 26.10.") == set()


def test_names_by_title_needs_a_distinctive_word():
    ev = "Und der Feststellungsbeschluss der Fraktion Bündnis 90 Grünen wurde auch zurückgezogen."
    assert AGENDA.names_by_title(ev, "10.2")
    # „Fraktion", „Antrag", „Oldenburg" kennzeichnen keinen Punkt.
    assert not AGENDA.names_by_title("Der Antrag der Fraktion ist zurückgezogen", "10.4")


# ------------------------------------------------------------------ verify

WINDOW = livetracker.format_window([
    (643.0, "Und zwar haben wir abgesetzte Tagesordnungspunkt. Ich fange mal von hinten an, Punkt 10.6 und 10.4."),
    (650.0, "Das sind Tagesordnungspunkt, die behandeln wir in der extra Arbeitsgruppe."),
    (655.0, "Dann haben wir den Punkt 9.2, Wahl des Kreisjägermeisters. Der wurde vertagt."),
    (663.0, "Und der Feststellungsbeschluss der Fraktion Bündnis 90 Grünen wurde auch zurückgezogen."),
])


def test_verify_keeps_what_the_chair_said():
    raw = [
        {"top": "10.6", "change": "abgesetzt", "evidence": "abgesetzte Tagesordnungspunkt. Ich fange mal von hinten an, Punkt 10.6 und 10.4"},
        {"top": "Ö 10.4", "change": "abgesetzt", "evidence": "abgesetzte Tagesordnungspunkt. Ich fange mal von hinten an, Punkt 10.6 und 10.4"},
        {"top": "9.2", "change": "vertagt", "evidence": "Dann haben wir den Punkt 9.2, Wahl des Kreisjägermeisters. Der wurde vertagt."},
        {"top": "10.2", "change": "zurückgezogen", "evidence": "Und der Feststellungsbeschluss der Fraktion Bündnis 90 Grünen wurde auch zurückgezogen."},
    ]
    got = live_agenda.verify(raw, AGENDA, WINDOW)
    assert [(c["item_number"], c["change"]) for c in got] == [
        ("10.6", "abgesetzt"), ("10.4", "abgesetzt"), ("9.2", "vertagt"), ("10.2", "zurückgezogen")]


def test_verify_drops_unbacked_claims():
    raw = [
        # Erfunden: steht nicht im Fenster.
        {"top": "6.1", "change": "abgesetzt", "evidence": "Punkt 6.1 ist abgesetzt"},
        # Belegt, nennt aber einen ANDEREN Punkt.
        {"top": "10.1", "change": "abgesetzt", "evidence": "abgesetzte Tagesordnungspunkt. Ich fange mal von hinten an, Punkt 10.6 und 10.4"},
        # Ohne Änderungswort.
        {"top": "9.2", "change": "vertagt", "evidence": "Dann haben wir den Punkt 9.2, Wahl des Kreisjägermeisters."},
        # Unbekannter Punkt, nichtöffentlicher Punkt, unbekannte Art.
        {"top": "12.7", "change": "vertagt", "evidence": "Der wurde vertagt."},
        {"top": "19.1", "change": "vertagt", "evidence": "Der wurde vertagt."},
        {"top": "9.2", "change": "verschwunden", "evidence": "Dann haben wir den Punkt 9.2, Wahl des Kreisjägermeisters. Der wurde vertagt."},
    ]
    assert live_agenda.verify(raw, AGENDA, WINDOW) == []


def test_parse_reads_fenced_and_broken_answers():
    assert live_agenda.parse('```json\n{"changes": [{"top": "9.2"}]}\n```') == [{"top": "9.2"}]
    assert live_agenda.parse('{"changes": "kaputt"}') == []
    assert live_agenda.parse('{"changes": [{"top": "9.2"') == []


def test_change_words_and_noise():
    for satz in ("wird Top 8 1 abgesetzt", "Der wurde vertagt.", "ist zurückgezogen",
                 "Die BSW-Fraktion zieht den Antrag zurück", "von der Tagesordnung genommen"):
        assert live_agenda.CHANGE_RE.search(satz), satz
    for satz in ("Wir kommen zu Punkt 9.3.", "Wer ist dafür, die Tagesordnung festzustellen?"):
        assert not live_agenda.CHANGE_RE.search(satz), satz


# -------------------------------------------------------------- AgendaWatch

class _Store:
    def __init__(self, vorher=()):
        self.rows: list[dict] = []
        self.vorher = list(vorher)

    def live_agenda_changes(self, ksinr):
        return self.vorher

    def add_live_agenda_changes(self, ksinr, changes, model):
        self.rows.extend(changes)


def _answer(content):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
                           usage=None)


ANTWORT = ('{"changes": [{"top": "9.2", "change": "vertagt", "evidence": '
           '"Dann haben wir den Punkt 9.2, Wahl des Kreisjägermeisters. Der wurde vertagt."}]}')


def test_watch_waits_for_the_sentence_to_finish_and_asks_once():
    store = _Store()
    watch = live_agenda.AgendaWatch(store, 4712, ITEMS)
    segs: list[tuple[float, str]] = []
    calls = []

    def fake(**kw):
        calls.append(kw)
        return _answer(ANTWORT)

    windows = [
        (630, 645, [(640.0, "Ruhe bitte.")]),
        (645, 660, [(655.0, "Dann haben wir den Punkt 9.2, Wahl des Kreisjägermeisters. Der wurde vertagt.")]),
        (660, 675, [(665.0, "Da sollen noch weitere Informationen eingeholt werden.")]),
        (675, 690, [(680.0, "Wer die so geänderte Tagesordnung feststellen möchte …")]),
    ]
    with mock.patch.object(live_agenda.llm, "chat_complete", fake):
        for t_from, t_to, new in windows:
            segs.extend(new)
            watch.on_window(t_from, t_to, new, segs, False, "rat", "2")
    assert len(calls) == 1
    assert "Wahl des Kreisjägermeisters" in calls[0]["messages"][1]["content"]
    assert [(r["item_number"], r["change"], r["at_seconds"]) for r in store.rows] == [("9.2", "vertagt", 655)]


def test_watch_stays_quiet_off_air_and_knows_earlier_runs():
    calls = []

    def fake(**kw):
        calls.append(kw)
        return _answer(ANTWORT)

    satz = [(655.0, "Dann haben wir den Punkt 9.2, Wahl des Kreisjägermeisters. Der wurde vertagt.")]
    with mock.patch.object(live_agenda.llm, "chat_complete", fake):
        # Ersatzprogramm (Vortrag, Kinder-Uni): kein Aufruf.
        watch = live_agenda.AgendaWatch(_Store(), 4712, ITEMS)
        watch.on_window(645, 660, satz, satz, True, "anderes")
        assert calls == []
        # Ein Neustart des Recorders meldet nicht doppelt.
        store = _Store(vorher=[{"item_number": "9.2", "change": "vertagt"}])
        watch = live_agenda.AgendaWatch(store, 4712, ITEMS)
        watch.on_window(645, 660, satz, satz, True, "rat")
        assert len(calls) == 1 and store.rows == []


# ------------------------------------------------ Store, Tracker und Anzeige

def _council_store(tmp_path) -> CouncilStore:
    store = CouncilStore(tmp_path / "council.sqlite")
    store.save_session(CouncilSession(
        ksinr=4712, committee="Rat", session_date="2026-11-30", session_time="18:00",
        location="PFL", agenda_items=[AgendaItem(item_number=i["item_number"], title=i["title"])
                                      for i in ITEMS if i["is_public"]]))
    return store


def test_store_keeps_the_first_report_per_item(tmp_path):
    store = _council_store(tmp_path)
    try:
        store.add_live_agenda_changes(4712, [{"item_number": "9.2", "change": "vertagt",
                                              "evidence": "Der wurde vertagt.", "at_seconds": 655}], "m")
        store.add_live_agenda_changes(4712, [{"item_number": "9.2", "change": "abgesetzt",
                                              "evidence": "anders", "at_seconds": 900}], "m")
        rows = store.live_agenda_changes(4712)
        assert [(r["item_number"], r["change"], r["at_seconds"]) for r in rows] == [("9.2", "vertagt", 655)]
        # Ein neuer Lauf des Trackers räumt sie NICHT weg.
        store.clear_live_state(4712)
        assert len(store.live_agenda_changes(4712)) == 1
    finally:
        store.close()


def test_tracker_passes_windows_on_and_survives_a_broken_watch(tmp_path):
    store = _council_store(tmp_path)
    try:
        start = datetime(2026, 11, 30, 17, 0, tzinfo=UTC)
        tracker = livetracker.LiveTracker(store, 4712, chunk_seconds=15, started_at=start, people=[])
        answers = iter([
            '{"transitions": [], "top": null, "phase": "unklar", "broadcast": "rat"}',
            '{"transitions": [], "top": null, "phase": "unklar", "broadcast": "rat"}',
            ANTWORT,
        ])

        def fake(**kw):
            return _answer(next(answers))

        satz = (655.0, "Dann haben wir den Punkt 9.2, Wahl des Kreisjägermeisters. Der wurde vertagt.")
        with mock.patch.object(livetracker.llm, "chat_complete", fake):
            tracker.on_window(645, 660, [satz], False)
            tracker.on_window(660, 675, [(670.0, "Weitere Informationen.")], False)
        assert [r["item_number"] for r in store.live_agenda_changes(4712)] == ["9.2"]

        # Wirft die Prüfung, läuft der Tracker weiter.
        with mock.patch.object(tracker.agenda_watch, "on_window", side_effect=RuntimeError("kaputt")), \
             mock.patch.object(livetracker.llm, "chat_complete",
                               lambda **kw: _answer('{"transitions": [], "broadcast": "rat"}')):
            tracker.on_window(675, 690, [(680.0, "Gut.")], False)
    finally:
        store.close()


def test_als_videoergebnisse_fills_only_items_without_a_result():
    changes = [
        {"id": 1, "ksinr": 4712, "item_number": "9.2", "change": "vertagt",
         "evidence": "Der wurde vertagt.", "at_seconds": 655, "model": "m", "created_at": "2026-11-30T18:11:00"},
        {"id": 2, "ksinr": 4712, "item_number": "10.2", "change": "zurückgezogen",
         "evidence": "wurde auch zurückgezogen", "at_seconds": 663, "model": "m", "created_at": "2026-11-30T18:11:05"},
    ]
    video = [{"item_number": "10.2", "outcome": "removed"}]
    got = live_agenda.als_videoergebnisse(changes, video)
    assert len(got) == 1
    r = got[0]
    assert (r["item_number"], r["outcome"], r["video_id"], r["quote"]) == ("9.2", "postponed", "", "Der wurde vertagt.")
    assert r["id"] < 0 and r["model"] == "live:m"
    # Zurückgezogen zeigt die Anzeige wie abgesetzt: heute nicht dran.
    assert live_agenda.als_videoergebnisse(changes[1:], [])[0]["outcome"] == "removed"
