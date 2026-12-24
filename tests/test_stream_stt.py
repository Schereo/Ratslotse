"""council/stream_stt.py — Streaming-Transkription: Wortliste, Nachrichten,
Fenster, Ablauf mit gefälschtem Websocket (kein Netz, kein ffmpeg)."""
from __future__ import annotations

import io
import json
import threading
from types import SimpleNamespace
from unittest import mock

import pytest

from council import livestream, stream_stt
from scripts import record_council_livestream


@pytest.fixture(autouse=True)
def _schlussformel_sofort(monkeypatch):
    monkeypatch.setattr(livestream, "CLOSING_MIN_SECONDS", 0)


def test_vocabulary_takes_surnames_and_parties_once():
    people = [{"name": "Christoph Baak"}, {"name": "Susanne Drügemöller"}, {"name": "Christoph Baak"}, {"name": ""}]
    vocab = stream_stt.vocabulary(people)
    assert vocab[:2] == ["Baak", "Drügemöller"]
    assert "BSW" in vocab and vocab.count("Baak") == 1


def test_session_config_is_german_pcm_with_vocabulary():
    cfg = stream_stt.session_config(["Baak"])
    assert cfg["language_config"]["languages"] == ["de"]
    assert (cfg["encoding"], cfg["sample_rate"], cfg["channels"]) == ("wav/pcm", 16000, 1)
    assert cfg["realtime_processing"]["custom_vocabulary"] is True
    assert cfg["realtime_processing"]["custom_vocabulary_config"]["vocabulary"] == ["Baak"]
    assert cfg["messages_config"]["receive_partial_transcripts"] is False
    assert stream_stt.session_config([])["realtime_processing"]["custom_vocabulary"] is False


def test_parse_transcript_only_takes_final_utterances():
    final = json.dumps({"type": "transcript", "data": {"is_final": True, "utterance": {
        "text": " Herr Paul, dann Herr Bark. ", "start": 132.0, "end": 133.1}}})
    assert stream_stt.parse_transcript(final) == (132.0, 133.1, "Herr Paul, dann Herr Bark.")
    partial = json.dumps({"type": "transcript", "data": {"is_final": False, "utterance": {"text": "Herr", "start": 132.0}}})
    assert stream_stt.parse_transcript(partial) is None
    assert stream_stt.parse_transcript(json.dumps({"type": "end_session"})) is None
    assert stream_stt.parse_transcript("kein json") is None
    leer = json.dumps({"type": "transcript", "data": {"is_final": True, "utterance": {"text": "  ", "start": 1}}})
    assert stream_stt.parse_transcript(leer) is None


def test_windower_dispatches_after_settle_and_flushes_on_close():
    seen = []
    w = stream_stt.Windower(lambda a, b, segs, closing: seen.append((a, b, segs, closing)),
                            window_seconds=15, settle=6, trigger=None)
    w.add((3.0, "eins"))
    w.advance(15.0)
    assert seen == []            # Fenster 0–15 wartet 6 s auf Nachzügler
    w.advance(21.0)
    assert seen == [(0.0, 15.0, [(3.0, "eins")], False)]
    w.add((16.0, "zwei")); w.add((14.5, "nachzügler"))
    w.advance(50.0)              # 15–30 fällig ab 36 s, 30–45 erst ab 51 s
    assert [(a, b) for a, b, _, _ in seen] == [(0.0, 15.0), (15.0, 30.0)]
    assert seen[1][2] == [(16.0, "zwei"), (14.5, "nachzügler")]
    w.add((52.0, "schluss"))
    w.close()
    assert seen[-1] == (30.0, 50.0, [(52.0, "schluss")], True)


def test_windower_fires_at_once_when_the_chair_calls_an_item():
    """„Wir kommen zu Punkt 9.3" soll nicht auf die Fenstergrenze warten —
    dafür gibt es das Streaming überhaupt."""
    seen = []
    w = stream_stt.Windower(lambda a, b, segs, closing: seen.append((a, b, [t for _, t in segs])),
                            window_seconds=15, settle=6)
    w.advance(7.0)
    w.add((6.5, "Wir kommen zu Tagesordnungspunkt 9.3."))
    assert seen == [(0.0, 7.0, ["Wir kommen zu Tagesordnungspunkt 9.3."])]
    # Innerhalb der Sperrfrist löst eine zweite Anrede nichts aus …
    w.advance(9.0)
    w.add((8.5, "Frau Drügemöller, bitte."))
    assert len(seen) == 1
    # … danach schon; die reguläre Grenze verschiebt sich hinter das Fenster.
    w.advance(13.0)
    w.add((12.5, "Herr Paul hat das Wort."))
    assert seen[-1] == (7.0, 13.0, ["Frau Drügemöller, bitte.", "Herr Paul hat das Wort."])
    w.advance(21.5)              # nächste reguläre Grenze ist 15 s (+6 Settle)
    assert seen[-1][:2] == (13.0, 15.0)
    assert w.triggered == 2


def test_windower_survives_a_failing_tracker(caplog):
    def kaputt(a, b, segs, closing):
        raise RuntimeError("Tracker tot")
    w = stream_stt.Windower(kaputt, window_seconds=15, settle=0, trigger=None)
    with caplog.at_level("ERROR"):
        w.advance(15.0)
    assert w.dispatched == 1 and "fehlgeschlagen" in caplog.text


# ------------------------------------------------ Ablauf mit falschem Websocket

class _FakeWS:
    """Nimmt PCM-Rahmen an und meldet je 10 s Audio eine fertige Äußerung;
    auf stop_recording folgt end_session."""

    def __init__(self, script):
        self.script = script          # {audio_sekunde: text}
        self.sent_seconds = 0.0
        self._out = []
        self._cv = threading.Condition()
        self.closed = False

    def send(self, frame):
        if isinstance(frame, bytes):
            self.sent_seconds += stream_stt.FRAME_SECONDS
            for at, text in list(self.script.items()):
                if self.sent_seconds >= at:
                    self.script.pop(at)
                    self._push(json.dumps({"type": "transcript", "data": {"is_final": True, "utterance": {
                        "text": text, "start": at - 2, "end": at}}}))
        elif json.loads(frame).get("type") == "stop_recording":
            self._push(json.dumps({"type": "end_session"}))

    def _push(self, msg):
        with self._cv:
            self._out.append(msg)
            self._cv.notify_all()

    def __iter__(self):
        while True:
            with self._cv:
                while not self._out:
                    if self.closed:
                        return
                    self._cv.wait(0.05)
                msg = self._out.pop(0)
            yield msg
            if json.loads(msg).get("type") == "end_session":
                return

    def close(self):
        self.closed = True
        with self._cv:
            self._cv.notify_all()


def _pcm(seconds: float) -> SimpleNamespace:
    """ffmpeg-Ersatz: so viele Bytes Stille, wie Sekunden Audio."""
    return SimpleNamespace(stdout=io.BytesIO(b"\0" * int(seconds * stream_stt.SAMPLE_RATE * 2)),
                           poll=lambda: 0, terminate=lambda: None, wait=lambda timeout=None: 0, kill=lambda: None)


def test_record_and_transcribe_streams_windows_and_stops_at_closing(monkeypatch):
    script = {5.0: "Wir kommen zu Punkt 6.1.", 30.0: "Frau Drügemöller, bitte.",
              52.0: "Damit schließe ich die Sitzung.", 70.0: "Abspann, nie gesehen."}
    fake = _FakeWS(script)
    monkeypatch.setattr(stream_stt, "open_session", lambda vocab: "wss://fake")
    monkeypatch.setattr(stream_stt.ws_client, "connect", lambda url, **kw: fake)
    monkeypatch.setattr(stream_stt, "ffmpeg_pcm", lambda source: _pcm(120))
    windows = []
    # pace=20: 5 ms je Rahmen, damit der Leser-Thread die Schlussformel
    # sieht, bevor die Datei zu Ende gesendet ist (wie im Echtzeitbetrieb).
    segs = stream_stt.record_and_transcribe(
        on_window=lambda a, b, s, closing: windows.append(([t for _, t in s], closing)),
        source="datei.m4a", people=[{"name": "Susanne Drügemöller"}], window_seconds=15, pace=20)
    assert [t for _, t in segs] == ["Wir kommen zu Punkt 6.1.", "Frau Drügemöller, bitte.",
                                    "Damit schließe ich die Sitzung."]
    assert segs[0][0] == 3.0                     # start der Äußerung, nicht ihr Ende
    # Aufruf und Worterteilung lösen sofort aus, der Schluss kommt als
    # letztes Fenster mit closing.
    assert windows[0] == (["Wir kommen zu Punkt 6.1."], False)
    assert (["Frau Drügemöller, bitte."], False) in windows
    assert windows[-1][1] is True and "Damit schließe ich die Sitzung." in windows[-1][0]
    assert fake.sent_seconds < 70                # nach der Schlussformel wird nicht weitergesendet


def test_open_session_without_key_is_unavailable(monkeypatch):
    monkeypatch.setattr(stream_stt, "API_KEY", "")
    with pytest.raises(stream_stt.StreamUnavailable):
        stream_stt.open_session([])


def test_recorder_falls_back_to_chunks_when_streaming_is_unavailable(monkeypatch):
    monkeypatch.setattr(stream_stt, "API_KEY", "geheim")
    streaming = mock.Mock(side_effect=stream_stt.StreamUnavailable("Sitzung nicht eröffnet"))
    monkeypatch.setattr(stream_stt, "record_and_transcribe", streaming)
    tracker = SimpleNamespace(on_chunk=lambda *a: None, on_window=lambda *a: None,
                              on_segment=lambda *a: None, people=[],
                              chunk_seconds=15, session_over=threading.Event())
    with mock.patch.object(record_council_livestream, "_record_fresh", return_value=[(0.0, "x")]) as fresh:
        segs, weg = record_council_livestream._record(4702, tracker)
    assert (segs, weg) == ([(0.0, "x")], "chunks")
    assert tracker.chunk_seconds == livestream.CHUNK_SECONDS
    fresh.assert_called_once()
    # Beide Wege enden, sobald die Live-Verfolgung die Sitzung für vorbei hält.
    assert streaming.call_args.kwargs["stop"] is tracker.session_over
    assert fresh.call_args.kwargs["stop"] is tracker.session_over


def test_recorder_prefers_streaming_when_configured(monkeypatch):
    monkeypatch.setattr(stream_stt, "API_KEY", "geheim")
    monkeypatch.setattr(stream_stt, "record_and_transcribe", mock.Mock(return_value=[(1.0, "y")]))
    with mock.patch.object(record_council_livestream, "_record_fresh") as fresh:
        segs, weg = record_council_livestream._record(4702, None)
    assert (segs, weg) == ([(1.0, "y")], "gladia")
    fresh.assert_not_called()


def test_record_and_transcribe_reports_segments_at_once_and_stops_on_signal(monkeypatch):
    """Die Live-Probe im Admin-Panel will jede Äußerung sofort — und die
    Aufnahme muss von außen enden, wenn der Browser die Seite verlässt."""
    fake = _FakeWS({5.0: "Erste Äußerung.", 12.0: "Zweite Äußerung."})
    monkeypatch.setattr(stream_stt, "open_session", lambda vocab: "wss://fake")
    monkeypatch.setattr(stream_stt.ws_client, "connect", lambda url, **kw: fake)
    monkeypatch.setattr(stream_stt, "ffmpeg_pcm", lambda source: _pcm(120))
    seen = []
    stop = threading.Event()

    def on_segment(start, end, text):
        seen.append((start, end, text))
        if len(seen) == 2:
            stop.set()

    segs = stream_stt.record_and_transcribe(source="datei.m4a", people=[], pace=20,
                                            on_segment=on_segment, stop=stop)
    assert [t for _, _, t in seen] == ["Erste Äußerung.", "Zweite Äußerung."]
    assert seen[0][:2] == (3.0, 5.0)
    assert len(segs) == 2
    assert fake.sent_seconds < 60          # gestoppt, lange vor dem Ende der Datei


# ------------------------------------------- STT-Aufbewahrung: Platten-Obergrenze

class _EndlosStille:
    """ffmpeg-Ersatz, der Stille liefert, ohne den ganzen Puffer im Speicher
    zu halten — für eine 6-h-Simulation wäre ``_pcm(6*3600)`` selbst schon
    ~660 MB groß, genau die Menge, die dieser Test widerlegen soll."""

    def __init__(self, total_bytes: int, frame_bytes: int):
        self.remaining = total_bytes
        self.frame_bytes = frame_bytes
        self.stdout = self
        self.poll = lambda: 0
        self.terminate = lambda: None
        self.wait = lambda timeout=None: 0
        self.kill = lambda: None

    def read(self, n: int) -> bytes:
        take = min(n, self.remaining)
        self.remaining -= take
        return b"\0" * take


def _verzeichnisgroesse(pfad) -> int:
    return sum(f.stat().st_size for f in pfad.rglob("*") if f.is_file())


def test_retention_bounds_disk_usage_for_a_six_hour_session(tmp_path, monkeypatch):
    """Review-Befund 24.09.2026: Eine frühere Fassung schrieb den GANZEN
    Rohton mit (16 kHz·16-bit·mono ≈ 32 kB/s → ~690 MB bei 6 h), nur um am
    Ende 20 Stücke von je 30 s herauszuschneiden. Jetzt entscheidet
    ``stt_retain.planned_indices`` VOR der Aufnahme, welche Fenster
    überhaupt mitgeschrieben werden — das Verzeichnis, das kurz vor dem
    Aufräumen existiert, darf deshalb höchstens einen kleinen Bruchteil
    davon groß sein, selbst im 6-h-Fall (``COUNCIL_RECORD_MAX_HOURS``).

    Damit der Test in Sekunden statt Minuten läuft, wird nicht in
    100-ms-Rahmen (216 000 Iterationen) simuliert, sondern in 5-s-Rahmen
    (4 320, also 6 Rahmen je 30-s-Fenster) — die Auswahl-Arithmetik
    (``idx = sent // Fensterlänge``) bleibt dieselbe, nur gröber getaktet."""
    monkeypatch.setenv("RATSLOTSE_STT_AUDIO", str(tmp_path / "stt"))
    monkeypatch.setenv("COUNCIL_STT_BEHALTEN", "500")   # absichtlich zu hoch — STREAM_KEEP_CAP muss greifen
    monkeypatch.setattr(stream_stt, "FRAME_SECONDS", 5.0)
    monkeypatch.setattr(stream_stt, "FRAME_BYTES", stream_stt.SAMPLE_RATE * 2 * 5)  # 5 s Rahmen

    sechs_stunden = 6 * 3600
    gesamt_bytes = sechs_stunden * stream_stt.SAMPLE_RATE * 2   # ~691 MB ohne Auswahl
    quelle = _EndlosStille(gesamt_bytes, stream_stt.FRAME_BYTES)
    fake_ws = _FakeWS({})
    monkeypatch.setattr(stream_stt, "open_session", lambda vocab: "wss://fake")
    monkeypatch.setattr(stream_stt.ws_client, "connect", lambda url, **kw: fake_ws)
    monkeypatch.setattr(stream_stt, "ffmpeg_pcm", lambda source: quelle)

    gemessen: list[int] = []
    echtes_rmtree = stream_stt.shutil.rmtree

    def spionieren_dann_loeschen(pfad, ignore_errors=False):
        from pathlib import Path
        p = Path(pfad)
        if p.exists():
            gemessen.append(_verzeichnisgroesse(p))
        echtes_rmtree(pfad, ignore_errors=ignore_errors)

    monkeypatch.setattr(stream_stt.shutil, "rmtree", spionieren_dann_loeschen)

    segs = stream_stt.record_and_transcribe(
        source="datei.m4a", people=[], max_seconds=sechs_stunden, ksinr=4242)

    assert segs == []                       # keine Äußerungen im Test — nur die Aufbewahrung zählt
    assert gemessen, "kein Aufräumen des Aufbewahrungs-Ordners beobachtet"
    spitzenwert = max(gemessen)
    # Großzügige, aber klare Obergrenze — weit unter dem, was der ganze
    # Rohton gebraucht hätte, und unter dem 50-MB-Ziel aus dem Review.
    assert spitzenwert < 50_000_000, f"{spitzenwert} Bytes — deutlich mehr als geplant"
    assert spitzenwert < gesamt_bytes / 10


# ------------------------------------- Live-Verfolgung blockiert die Aufnahme nicht

def test_window_worker_merges_while_the_tracker_hangs():
    """Review 05.10.2026: Ein hängender Tracker-Aufruf hielt die Leseschleife
    an. Jetzt nimmt ``submit`` sofort an; was sich staut, wird zu EINEM
    Fenster verschmolzen — ohne eine Äußerung zu verlieren."""
    import time as _t

    frei = threading.Event()
    seen = []

    def haengt(a, b, segs, closing):
        if not seen and not frei.is_set():
            frei.wait(5)          # der erste Aufruf hängt, bis der Test ihn löst
        seen.append((a, b, [t for _, t in segs], closing))

    w = stream_stt.WindowWorker(haengt)
    t0 = _t.monotonic()
    w.submit(0.0, 15.0, [(1.0, "eins")], False)
    _t.sleep(0.1)                 # der Faden steckt jetzt im ersten Aufruf
    w.submit(15.0, 30.0, [(16.0, "zwei")], False)
    w.submit(30.0, 45.0, [(31.0, "drei")], False)
    w.submit(45.0, 50.0, [(46.0, "vier")], True)
    assert _t.monotonic() - t0 < 0.5      # submit wartet nie auf den Tracker
    frei.set()
    w.close(5)
    assert seen[0] == (0.0, 15.0, ["eins"], False)
    # Die drei gestauten Fenster als eines: ältester Anfang, jüngstes Ende,
    # alle Segmente, schließend.
    assert seen[1] == (15.0, 50.0, ["zwei", "drei", "vier"], True)
    assert w.merged == 2 and w.delivered == 2


def test_window_worker_survives_a_failing_tracker(caplog):
    def kaputt(a, b, segs, closing):
        raise RuntimeError("Tracker tot")
    w = stream_stt.WindowWorker(kaputt)
    with caplog.at_level("ERROR"):
        w.submit(0.0, 15.0, [], False)
        w.close(5)
    assert w.delivered == 1 and "fehlgeschlagen" in caplog.text


def test_record_and_transcribe_does_not_wait_for_a_hanging_tracker(monkeypatch):
    """Die Aufnahme läuft im Takt der Pipe weiter, auch wenn jeder
    Tracker-Aufruf hängt — vorher stand sie für die Dauer jedes Aufrufs."""
    import time as _t

    fake = _FakeWS({5.0: "Wir kommen zu Punkt 6.1.", 40.0: "Damit schließe ich die Sitzung."})
    monkeypatch.setattr(stream_stt, "open_session", lambda vocab: "wss://fake")
    monkeypatch.setattr(stream_stt.ws_client, "connect", lambda url, **kw: fake)
    monkeypatch.setattr(stream_stt, "ffmpeg_pcm", lambda source: _pcm(60))
    aufrufe = []
    gesendet_beim_ersten = []

    def haengt(a, b, segs, closing):
        if not aufrufe:
            gesendet_beim_ersten.append(fake.sent_seconds)
            _t.sleep(0.3)         # der erste Aufruf „hängt"
            gesendet_beim_ersten.append(fake.sent_seconds)
        aufrufe.append(closing)

    segs = stream_stt.record_and_transcribe(on_window=haengt, source="datei.m4a",
                                            people=[], window_seconds=15, pace=100)
    assert [t for _, t in segs] == ["Wir kommen zu Punkt 6.1.",
                                    "Damit schließe ich die Sitzung."]
    # Während der erste Aufruf hing, lief die Aufnahme weiter: Bei pace=100
    # sind 0,3 s Wartezeit 30 s Audio. Synchron stünde der Zähler still.
    assert gesendet_beim_ersten[1] - gesendet_beim_ersten[0] > 10
    # Das Schlussfenster wird trotzdem noch zugestellt.
    assert aufrufe[-1] is True
