"""Die Clip-Pipeline für „Neu bei Ratslotse": Jeder Clip hat sein Drehbuch.

Der Wächter hält Registry (``kern/releases.py``) und Drehbücher
(``web/frontend/release-clips/<version>.mjs``) gegeneinander — in beide
Richtungen, wie ``test_api_vertrag.py``: Ein Video ohne Drehbuch lässt sich
beim nächsten Release nicht neu aufnehmen, ein Drehbuch ohne Video ist
Ballast. Dazu die reinen Rechenschritte des Schnitts, in Millisekunden statt
in Minuten Rendering.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kern import releases  # noqa: E402
from scripts import release_clips  # noqa: E402


def test_jeder_browser_clip_hat_ein_drehbuch():
    for release in releases.RELEASES:
        fehlend, _ = release_clips.missing_and_stale(release)
        assert not fehlend, (
            f"{release.version}: Clips ohne Drehbuch: {', '.join(fehlend)} — "
            f"Eintrag in web/frontend/release-clips/{release.version}.mjs anlegen "
            f"(`scripts/release_clips.py skeleton {release.version}` zeigt die Form)")


def test_kein_drehbuch_ohne_clip():
    for release in releases.RELEASES:
        _, verwaist = release_clips.missing_and_stale(release)
        assert not verwaist, (
            f"{release.version}: Drehbücher ohne Video in kern/releases.py: "
            f"{', '.join(verwaist)} — Medium auf kind=\"video\" stellen oder den Eintrag löschen")


def test_the_sound_button_matches_the_file():
    """A button over a silent clip does nothing, and sound without a button
    cannot be switched off. Needs ``ffprobe``, like the check of the length."""
    if not shutil.which("ffprobe"):
        pytest.skip("ffprobe nicht installiert")
    assert not [z for r in releases.RELEASES for z in release_clips.sound_mismatches(r)]


def test_der_drehbuch_name_ist_der_dateistamm(tmp_path, monkeypatch):
    """Die Form, auf die der Wächter sich verlässt: ``  name: {`` mit zwei
    Leerzeichen — so schreibt sie auch das Gerüst."""
    monkeypatch.setattr(release_clips, "STORYBOARDS", tmp_path)
    (tmp_path / "9.9.0.mjs").write_text(
        "export default {\n  teilen: {\n  },\n  live: {\n  },\n"
        "    // nicht: {\n};\n", encoding="utf-8")
    assert release_clips.storyboard_names("9.9.0") == ["teilen", "live"]
    assert release_clips.storyboard_names("0.0.0") == []


def test_das_geruest_traegt_jedes_web_highlight():
    release = releases.RELEASES[0]
    text = release_clips.skeleton(release)
    erwartet = [h for h in release.highlights if h.only != releases.NUR_NATIVE]
    assert text.count("async run(") == len(erwartet)
    for h in erwartet:
        assert h.title in text and repr(h.url) in text
    assert "await begin();" in text


def test_der_clip_beginnt_mit_dem_bild_das_gerade_stand(tmp_path):
    """Der Screencast liefert nur Bildwechsel. Bei begin() um 11.0 war Bild b
    (seit 10.5) zu sehen — es eröffnet den Clip und steht bis zum nächsten
    Wechsel; das letzte Bild steht bis zum Ende."""
    a, b, c, d = (tmp_path / f"{n}.jpg" for n in "abcd")
    frames = [(10.0, a), (10.5, b), (12.0, c), (12.4, d)]
    plan = release_clips.frame_plan(frames, begin=11.0, end=13.0)
    assert [f for f, _ in plan] == [b, c, d]
    assert [d_ for _, d_ in plan] == pytest.approx([1.0, 0.4, 0.6])
    # Ohne begin(): ab dem ersten Bild, ganze Länge.
    erstes = release_clips.frame_plan(frames, None, 13.0)[0]
    assert erstes[0] == a and erstes[1] == pytest.approx(0.5)
    # Ein Bild, das nach dem Ende noch eintrudelt, kommt nicht mehr vor.
    spaet = release_clips.frame_plan([(10.0, a), (14.0, b)], None, 13.0)
    assert [f for f, _ in spaet] == [a] and spaet[0][1] == pytest.approx(3.0)


def test_beat_zeiten_relativ_zum_clipanfang():
    frames = [(10.0, Path("a.jpg")), (10.5, Path("b.jpg"))]
    assert release_clips.clip_start(frames, 11.0) == 11.0
    assert release_clips.clip_start(frames, None) == 10.0
    assert release_clips.beat_times(11.0, [11.5, 12.9]) == pytest.approx([0.5, 1.9])


def test_erster_bildwechsel_gegen_das_ausgangsbild():
    """Ein langsam aufblendendes Blatt ändert je Bild wenig — gegen das
    Ausgangsbild aber bald genug. Verglichen wird deshalb mit dem ersten
    Bild, nicht mit dem Vorgänger."""
    def bild(hell: int) -> Image.Image:
        return Image.new("L", (12, 12), hell)
    frames = [bild(10), bild(11), bild(13), bild(16), bild(30), bild(30)]
    assert release_clips.first_change(frames, threshold=6.0) == 4
    assert release_clips.first_change([bild(10), bild(10)], threshold=6.0) is None
    assert release_clips.first_change([], threshold=6.0) is None


# --- Remotion-Schnitt (07.10.2026) -------------------------------------------

def _aufnahme(cuts=(), beats=(), steps=(), navs=()):
    frames = [(100.0 + i, Path(f"f{i}.jpg")) for i in range(10)]
    return release_clips.Recording(
        width=1280, height=800, frames=frames, begin=101.0, end=109.0, beats=[],
        manifest={"cuts": [{"a": a, "b": b} for a, b in cuts], "beats": list(beats),
                  "steps": list(steps), "navigations": list(navs), "meta": {}},
    )


def test_schnitte_fallen_aus_dem_plan_und_der_zeitachse():
    """Was `ohne()` abgewartet hat, steht nicht im Clip: Der Plan wird um die
    Spanne kürzer, und alles danach rückt um genau diese Spanne vor."""
    a = _aufnahme(cuts=[(103.0, 106.0)],
                  beats=[{"t": 107.0, "x": 1, "y": 2, "tap": True, "box": None}],
                  steps=[{"t": 102.0, "text": "eins"}, {"t": 106.5, "text": "zwei"}])
    plan = release_clips.cut_plan(a.frames, a.begin, a.end, [(103.0, 106.0, 0.0)])
    assert sum(d for _, d in plan) == pytest.approx(8.0 - 3.0)
    z = release_clips.remotion_timeline(a)
    assert z["duration"] == pytest.approx(5.0)
    assert z["beats"][0]["t"] == pytest.approx(3.0)     # 107 − 101 − 3
    assert [s["t"] for s in z["steps"]] == pytest.approx([1.0, 2.5])


def test_geraffte_wartezeit_bleibt_als_zeitraffer():
    a = _aufnahme(steps=[{"t": 102.0, "text": "eins"}, {"t": 107.0, "text": "zwei"}])
    a.manifest["cuts"] = [{"a": 103.0, "b": 107.0, "auf": 0.5}]
    plan = release_clips.cut_plan(a.frames, a.begin, a.end, release_clips.cut_spans(a.manifest))
    z = release_clips.remotion_timeline(a)
    assert sum(d for _, d in plan) == pytest.approx(z["duration"]) == pytest.approx(4.5)
    assert z["raffer"] == [{"von": 2.0, "bis": 2.5}]      # four seconds in half a second
    assert z["steps"][1]["t"] == pytest.approx(2.5)


def test_hinweis_kommt_nach_der_ankunft_und_steht_bis_er_gelesen_ist():
    """Arrive, read, click: the note comes when the pointer is there, the click
    waits until it has been read, and all that follows moves back by as much."""
    kiste = {"x": 0, "y": 0, "w": 10, "h": 10}
    z = {
        "duration": 9.0, "navigations": [{"t": 4.4, "url": "/b"}], "presses": [{"a": 4.0, "b": 4.16}], "keys": [],
        "steps": [{"t": 0.0, "text": "Links auf „Analyse“"}, {"t": 5.0, "text": "Wer im Ausschuss sitzt"}],
        "beats": [{"t": 4.0, "x": 5, "y": 5, "tap": True, "box": kiste}, {"t": 6.0, "x": 5, "y": 5, "tap": True, "box": kiste}],
        "orte": [{"t": 4.0, "bis": 4.4, "box": kiste}, {"t": 6.0, "bis": 6.4, "box": kiste, "stumm": True},
                 {"t": 7.5, "bis": 7.5, "box": kiste, "fest": True}],
        "pointer": [{"t": 3.0, "x": 0, "y": 0}, {"t": 3.6, "x": 5, "y": 5}, {"t": 4.0, "x": 5, "y": 5}],
    }
    neu, halte = release_clips.place_notes(z, "WebClip")
    eins, zwei = neu["hinweise"]
    assert eins["von"] == pytest.approx(4.0)                                 # not when its step begins
    assert eins["bis"] - eins["von"] >= release_clips.reading_time(eins["text"]) - 0.001
    klick = neu["beats"][0]
    assert klick["t"] - klick["halt"] == pytest.approx(4.0)                  # the camera is there since the arrival
    assert neu["presses"][0]["a"] == pytest.approx(klick["t"])
    assert neu["pointer"][-1]["t"] == pytest.approx(4.0)                     # it waits, it does not crawl
    assert zwei["von"] >= neu["beats"][1]["t"] + release_clips.CAMERA_REST["WebClip"]   # `stumm` has none
    assert zwei["bis"] - zwei["von"] >= release_clips.reading_time(zwei["text"]) - 0.001
    assert neu["duration"] == pytest.approx(9.0 + sum(d for _, d in halte))


def test_hinweis_wartet_auf_den_zeiger_der_noch_unterwegs_ist():
    zeiger = [{"t": 2.0, "x": 50, "y": 50}, {"t": 3.0, "x": 5, "y": 5}, {"t": 8.0, "x": 5, "y": 5}]
    kiste = {"x": 0, "y": 0, "w": 10, "h": 10}
    z = {"duration": 9.0, "navigations": [], "presses": [], "keys": [], "beats": [], "pointer": zeiger,
         "steps": [{"t": 0.0, "text": "Neun große Themen"}], "orte": [{"t": 1.0, "bis": 1.0, "box": kiste, "fest": True}]}
    neu, _ = release_clips.place_notes(z, "WebClip")
    assert neu["hinweise"][0]["von"] == pytest.approx(3.0)
    assert neu["pointer"][1]["t"] == pytest.approx(3.0)
    # On the phone there is no pointer to wait for, and one that never comes is not waited for.
    assert release_clips.place_notes(z, "HochClip")[0]["hinweise"][0]["von"] < 2.0
    assert release_clips.pointer_arrival(zeiger[:1], kiste, 1.0, 9.0) is None


def test_ohne_schnitt_bleibt_der_plan_wie_bisher():
    a = _aufnahme()
    alt = release_clips.frame_plan(a.frames, a.begin, a.end)
    neu = release_clips.cut_plan(a.frames, a.begin, a.end, [])
    assert [d for _, d in neu] == pytest.approx([d for _, d in alt])


def test_remotion_meta_hat_vorgaben():
    m = release_clips.remotion_meta("3.0.0", {"titel": "Mein Viertel", "weg": ["Seitenleiste", "Mein Viertel"]})
    assert m["kicker"] == "Neu in Ratslotse 3.0"
    assert m["app"] == [] and m["farbe"] == "primary"
    assert (release_clips.LOTTI / m["lotti"]).exists()


def test_jedes_remotion_drehbuch_nennt_weg_und_lotti_gibt_es():
    """Ein Drehbuch mit `titel` wird über Remotion geschnitten — dann braucht
    es den Weg (Browser und App), und die genannten Lotti-Bilder müssen
    existieren, sonst scheitert der Schnitt erst nach der Aufnahme."""
    for version in ("3.0.0",):
        for name in release_clips.storyboard_names(version):
            meta = release_clips.storyboard_meta(version, name)
            if not meta.get("titel"):
                continue
            assert meta.get("weg") and meta.get("app"), name
            for bild in (meta.get("lotti"), meta.get("titelbild_lotti")):
                if bild:
                    assert (release_clips.LOTTI / bild).exists(), (name, bild)


# --- Flackern und Zeiger (08.11.2026) ----------------------------------------

def test_ein_aufblitzendes_bild_wird_gefunden():
    """A-B-A: Ein Bild, das von beiden Nachbarn weit weg ist, während die
    sich gleichen — so sahen die kaputten Bilder der 3.0.0-Clips aus (weiß
    zwischen zwei gleichen Bildern)."""
    def bild(hell: int) -> Image.Image:
        return Image.new("L", (16, 9), hell)
    assert release_clips.flicker_frames([bild(40), bild(40), bild(255), bild(40), bild(41)]) == [2]


def test_schnitt_und_blende_blitzen_nicht():
    """Ein Seitenwechsel bleibt stehen, eine Blende wandert — beides ist kein
    Aufblitzen, auch wenn sich das Bild stark ändert."""
    def bild(hell: int) -> Image.Image:
        return Image.new("L", (16, 9), hell)
    assert release_clips.flicker_frames([bild(40), bild(40), bild(255), bild(255), bild(255)]) == []
    assert release_clips.flicker_frames([bild(v) for v in range(40, 240, 20)]) == []
    assert release_clips.flicker_frames([bild(40)]) == []


def test_zeigerbahn_und_druck_laufen_mit_den_schnitten():
    """Der Zeiger kommt nicht mehr mit der Aufnahme: Seine Stützpunkte und
    Klicks reisen in der Zeitachse an Remotion und rücken über einen
    herausgeschnittenen Ladevorgang genauso vor wie Klicks und Untertitel."""
    a = _aufnahme(cuts=[(103.0, 106.0)])
    a.manifest["pointer"] = [{"t": 102.0, "x": 10, "y": 20}, {"t": 107.0, "x": 300.25, "y": 40}]
    a.manifest["presses"] = [{"a": 107.5, "b": 107.65}]
    z = release_clips.remotion_timeline(a)
    assert [p["t"] for p in z["pointer"]] == pytest.approx([1.0, 3.0])
    assert z["pointer"][1]["x"] == pytest.approx(300.2, abs=0.06)
    assert z["presses"][0]["a"] == pytest.approx(3.5) and z["presses"][0]["b"] == pytest.approx(3.65)
