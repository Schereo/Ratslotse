#!/usr/bin/env python3
"""Die Clips für „Neu bei Ratslotse" — aus Drehbüchern, für jede Ausgabe neu.

Jedes Highlight der Karte (``kern/releases.py``) bringt einen kleinen Clip
mit, in dem man sieht, wie man das Feature bedient: Der Zeiger fährt hin, der
Klick ist markiert, das Bild zoomt auf die Stelle. Dieses Skript macht aus
einem Drehbuch den fertigen Clip samt Standbild — und legt beides dort ab, wo
die Registry es erwartet (``web/frontend/public/neuigkeiten/<version>/``).

Die Aufrufe, in dieser Reihenfolge beim Release::

    scripts/release_clips.py skeleton 2.3.0                 # Drehbuch-Gerüst aus der Registry
    scripts/release_clips.py web 2.3.0 [--only teilen]      # Browser-Clips aufnehmen + schneiden
    scripts/release_clips.py ios 2.3.0 teilen --segment a.mov:X:Y …   # iPhone-Aufnahmen zusammensetzen
    scripts/release_clips.py ton 4.0.0 [--only sitzung]     # nur Musik und Geräusche neu
    scripts/release_clips.py check 2.3.0                    # jedes Video hat ein Drehbuch, jedes Drehbuch ein Video

**Browser:** ``web/frontend/scripts/release-clip.mjs`` spielt das Drehbuch aus
``web/frontend/release-clips/<version>.mjs`` in Chrome ab (Playwright,
Zeigerbahn mitgeschrieben) und liefert Bilder in doppelter Pixeldichte mit Uhrzeit
sowie je Klick Uhrzeit und Ort. Hier werden die Bilder ab ``begin()`` zu
einem Video mit 30 fps gelegt, von ``highlight_clip.py`` gezoomt und als
MP4 + WebP-Standbild abgelegt. Voraussetzung: Frontend und
Backend laufen lokal mit echten Daten (``scripts/dev.py start``,
``scripts/lokale_daten.py``, ``scripts/saat_konten.py``).

**iPhone:** Der Simulator kennt keinen Zeiger und ``simctl recordVideo`` keine
Tipps — je Beat wird EINE Aufnahme gemacht (Tipp auslösen, drei Sekunden
laufen lassen). Dieses Skript findet in jeder den ersten Bildwechsel (die
Reaktion auf den Tipp), schneidet darum herum und legt die Stücke aneinander;
die Nähte liegen auf identischen Standbildern. Der Tippunkt kommt als Rohpixel
mit (``DATEI:X:Y``). Das Rezept dazu steht in RECIPES.md („Cutting a release").

**Seit 3.0.0: Remotion** (``web/clips/``, einmal ``npm ci`` dort). Ein
Drehbuch mit ``titel`` wird nicht mehr gezoomt, sondern geschnitten wie ein
kleines Erklärvideo — Tims Befund 07.10.2026: Die Clips fingen mittendrin an
und zoomten so nah, dass man weder den Weg noch den Zusammenhang sah. Jetzt:
Intro mit „So kommst du hin“, die Aufnahme im Browserfenster mit Adresszeile
(Schreibtisch-Layout, 1280×800, Seitenleiste im Bild), höchstens 1,25× Zoom,
Spotlight auf dem Ziel, eine Lupe für die Pointe (``lupe()``), ein Hinweis je
Schritt (``say()``) neben der Stelle, an der etwas passiert, Wartezeiten
herausgeschnitten (``ohne()``), Outro „So findest du es“. Dazu ein Titelbild je Clip (``<name>-titel.webp``) für die
Kachel der Karte. App-Clips: ``ios … --schritt TEXT`` je Segment, Telefon-Rahmen.

**Seit 4.0.0: Ton** (``clip_sound.py``). Die Musik wird gerechnet, die
Geräusche sind Aufnahmen aus ``clip_sounds/`` und liegen genau auf Klicks,
Tippen und Seitenwechseln. Wann die passieren, steht nach dem Schnitt in
``release-clips/<version>/<name>.json``;
``ton`` legt daraus eine neue Tonspur unter das vorhandene Bild.

Warum Drehbücher als Code und nicht eine Aufnahme-App: Das Drehbuch löst den
Klick selbst aus und **kennt** Zeit und Ort. Eine App müsste beides aus der
Mausbewegung raten — und beim nächsten Release ginge alles von vorn los.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kern import releases  # noqa: E402
from scripts import clip_sound  # noqa: E402
from scripts.highlight_clip import Beat, Timing, polish  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "web" / "frontend"
STORYBOARDS = FRONTEND / "release-clips"
MEDIA = FRONTEND / "public" / "neuigkeiten"
RECORDER = FRONTEND / "scripts" / "release-clip.mjs"
CLIPS = ROOT / "web" / "clips"          # das Remotion-Projekt
LOTTI = FRONTEND / "public" / "lotti"

#: Zoom-Takt je Oberfläche. Der Halt ist kurz, weil die Pointe (Toast,
#: Teilen-Blatt) meist AUSSERHALB des Ausschnitts liegt und erst beim
#: Zurückfahren sichtbar wird; die Rückfahrt ist deshalb die längere Phase.
WEB_TIMING = Timing(zoom=1.6, lead=0.55, hold=0.5, release=0.9)
IOS_TIMING = Timing(zoom=1.5, lead=0.55, hold=0.6, release=0.9)
WEB_WIDTH = 1400        # Ausgabebreite der Browser-Clips
IOS_HEIGHT = 1400       # Ausgabehöhe der iPhone-Clips (volles Telefon)
TAIL = 2.5              # eingefrorener Schluss in Sekunden
REACTION = 0.4          # der Tipp liegt so weit VOR dem ersten Bildwechsel (wie VORLAUF im Recorder)
BEFORE, AFTER = 1.5, 2.5  # Schnittfenster um den Bildwechsel eines iPhone-Beats
BEFORE_NOTE = 1.0          # the same with notes: there the picture waits before the tap anyway
CHANGE_THRESHOLD = 6.0  # mittlere Graustufen-Differenz, ab der ein Bild „anders" ist
#: Zweiter Anlauf für kleine Reaktionen: Eine Sprechblase mit einer Zeile
#: Text (3.0.0: die Frage an Lotti) bewegt im ganzen Telefonbild im Mittel
#: kaum zwei Graustufen — unter 6 bliebe der Tipp „ohne Wirkung“.
SMALL_CHANGE_THRESHOLD = 1.5
#: Ab dieser mittleren Graustufen-Differenz zu beiden Nachbarn „blitzt“ ein
#: Bild auf (``flicker_frames``). Gemessen 08.11.2026: Das kleinste echte
#: Flackern der alten 3.0.0-Clips lag bei 10 (ein weißer Kasten über dem
#: Outro); in sauberen Clips kommt das ähnlichste Muster auf 0,01.
FLICKER_JUMP = 4.0

#: Ein Drehbuch-Eintrag steht in ``release-clips/<version>.mjs`` als Schlüssel
#: mit zwei Leerzeichen Einzug: ``  teilen: {`` — mit Bindestrich in
#: Anführungszeichen (``  'viertel-mobil': {``). Der Name ist der Dateistamm
#: des Mediums in der Registry.
STORYBOARD_KEY = re.compile(r"^  '?([\w-]+)'?:\s*\{", re.MULTILINE)


# --------------------------------------------------------------------------
# Reine Funktionen (getestet in tests/test_release_clips.py)
# --------------------------------------------------------------------------

def storyboard_names(version: str) -> list[str]:
    """Die Namen der Drehbücher einer Ausgabe — leer, wenn es die Datei nicht gibt."""
    datei = STORYBOARDS / f"{version}.mjs"
    if not datei.exists():
        return []
    return STORYBOARD_KEY.findall(datei.read_text(encoding="utf-8"))


def web_video_names(release: releases.Release) -> list[str]:
    """Die Dateistämme der Browser-Clips eines Releases — das sind die Namen,
    die ein Drehbuch tragen muss."""
    return [Path(m.src).stem for h in release.highlights for m in (h.media, h.media_narrow)
            if m is not None and m.kind == "video"]


def clip_start(frames: list[tuple[float, Path]], begin: float | None) -> float:
    """Die Uhrzeit, ab der der Clip zählt: ``begin()`` — oder das erste Bild."""
    return begin if begin is not None else frames[0][0]


def frame_plan(frames: list[tuple[float, Path]], begin: float | None, end: float) -> list[tuple[Path, float]]:
    """Welches Bild wie lange steht — ``(Datei, Sekunden)``, ab ``begin``.

    Der Screencast liefert nur Bildwechsel mit Uhrzeit. Das Bild, das bei
    ``begin`` gerade zu sehen war, ist das letzte davor; es eröffnet den
    Clip. Jedes Bild steht bis zum nächsten, das letzte bis ``end``.
    """
    start = clip_start(frames, begin)
    davor = [f for f in frames if f[0] <= start]
    # Bilder nach ``end`` (der Recorder sammelt noch 300 ms nach) bleiben draußen.
    danach = [f for f in frames if start < f[0] < end]
    reihe = ([davor[-1]] if davor else []) + danach
    plan: list[tuple[Path, float]] = []
    for i, (t, datei) in enumerate(reihe):
        naechste = min(reihe[i + 1][0], end) if i + 1 < len(reihe) else end
        dauer = naechste - max(t, start)
        if dauer > 0:
            plan.append((datei, dauer))
    return plan


def beat_times(start: float, beats: Iterable[float]) -> list[float]:
    """Uhrzeiten der Klicks → Sekunden im Clip."""
    return [t - start for t in beats]


def first_change(frames: Iterable[Image.Image], threshold: float = CHANGE_THRESHOLD) -> int | None:
    """Index des ersten Bildes, das sich vom ERSTEN deutlich unterscheidet.

    Der Vergleich geht immer gegen das Ausgangsbild, nicht gegen den
    Vorgänger: Ein langsam aufblendendes Teilen-Blatt ändert je Bild nur
    wenig, gegen den Anfang aber bald genug.
    """
    basis: Image.Image | None = None
    for i, bild in enumerate(frames):
        grau = bild.convert("L")
        if basis is None:
            basis = grau
            continue
        mittel = ImageStat.Stat(ImageChops.difference(grau, basis)).mean[0]
        if mittel > threshold:
            return i
    return None


def _abstand(a: Image.Image, b: Image.Image) -> float:
    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0]


def flicker_frames(frames: Sequence[Image.Image], jump: float = FLICKER_JUMP) -> list[int]:
    """Bilder, die aufblitzen: weit weg von BEIDEN Nachbarn, die sich
    untereinander gleichen (A-B-A).

    Kein Inhalt der Seite tut das in 1/30 s — ein Schnitt, eine Animation,
    eine neue Seite bleiben stehen. Gefunden hat das Tim in den 3.0.0-Clips
    (08.11.2026): einzelne Bilder ganz weiß, halb schwarz oder als Kachelmuster
    aus kleinen Kopien, sieben von elf Clips betroffen.
    """
    grau = [f.convert("L") for f in frames]
    treffer: list[int] = []
    for i in range(1, len(grau) - 1):
        vor, nach = _abstand(grau[i - 1], grau[i]), _abstand(grau[i], grau[i + 1])
        if min(vor, nach) > jump and _abstand(grau[i - 1], grau[i + 1]) < min(vor, nach) / 4:
            treffer.append(i)
    return treffer


def video_frames(video: Path, width: int = 96) -> list[Image.Image]:
    """Jedes Bild eines Videos, klein und in Graustufen — für Vergleiche."""
    w, h = (int(x) for x in subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height",
         "-of", "csv=p=0", str(video)], capture_output=True, text=True, check=True).stdout.strip().split(",")[:2])
    hoehe = max(2, round(h * width / w / 2) * 2)
    roh = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"scale={width}:{hoehe}",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    n = width * hoehe
    return [Image.frombytes("L", (width, hoehe), roh[i:i + n]) for i in range(0, len(roh) - n + 1, n)]


# --------------------------------------------------------------------------
# ffmpeg-Handgriffe
# --------------------------------------------------------------------------

def ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True)


def duration(pfad: Path) -> float:
    aus = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(pfad)],
        capture_output=True, text=True, check=True).stdout
    return float(aus.strip())


def normalize(quelle: Path, ziel: Path, start: float = 0.0, length: float | None = None,
              crop: tuple[int, int] | None = None) -> None:
    """Auf feste 30 fps, verlustarm, optional zugeschnitten (Zeit und Bild).

    Sowohl Playwright (webm) als auch ``simctl recordVideo`` liefern Bilder
    mit krummen Zeitstempeln — der Simulator schreibt sogar nur bei
    Bildwechseln. Erst auf 30 fps ist eine Sekunde eine Sekunde. ``crop``
    nimmt die obere linke Ecke in der genannten Größe; die Klickpunkte
    bleiben dabei gültig.
    """
    zeit = ["-ss", f"{start:.3f}"] if start > 0 else []
    laenge = ["-t", f"{length:.3f}"] if length is not None else []
    filter_ = "fps=30" + (f",crop={crop[0]}:{crop[1]}:0:0" if crop else "")
    ffmpeg(*zeit, "-i", str(quelle), *laenge, "-vf", filter_,
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-an", str(ziel))


def change_time(video: Path, threshold: float = CHANGE_THRESHOLD) -> float | None:
    """Sekunde des ersten Bildwechsels in einem (normalisierten) Video."""
    with tempfile.TemporaryDirectory() as tmp:
        ffmpeg("-i", str(video), "-vf", "fps=10,scale=120:-1", f"{tmp}/f%04d.png")
        bilder = sorted(Path(tmp).glob("f*.png"))
        index = first_change((Image.open(b) for b in bilder), threshold)
    return None if index is None else index / 10


def pad_to(video: Path, seconds: float) -> None:
    """Das letzte Bild stehen lassen, bis ``seconds`` voll sind.

    ``simctl recordVideo`` schreibt nur bei Bildwechseln: Nach dem Aufklappen
    einer Karte endet die Aufnahme, egal wie lange man wartet — das Stück
    wäre kürzer als sein Fenster, und die Pointe bliebe einen Wimpernschlag.
    """
    fehlt = seconds - duration(video)
    if fehlt <= 0.05:
        return
    voll = video.with_name(video.stem + "-voll.mp4")
    ffmpeg("-i", str(video), "-vf", f"tpad=stop_mode=clone:stop_duration={fehlt:.3f},fps=30",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-an", str(voll))
    voll.replace(video)


def motion_spans(video: Path, threshold: float = 1.5, gap: float = 0.5) -> list[tuple[float, float]]:
    """Wann bewegt sich etwas? ``[(von, bis), …]`` in Sekunden.

    Bild gegen Vorgänger, zehnmal je Sekunde; Lücken bis ``gap`` werden
    überbrückt. Für ein Stück ohne Tipp (Blättern) zählt nur das: Die
    Simulator-Aufnahme dehnt stehende Zeit auf ein Vielfaches, und zwischen
    zwei Wischern wartete das Werkzeug ohnehin Sekunden.
    """
    with tempfile.TemporaryDirectory() as tmp:
        ffmpeg("-i", str(video), "-vf", "fps=10,scale=120:-1", f"{tmp}/f%04d.png")
        vorher: Image.Image | None = None
        spans: list[list[float]] = []
        for i, datei in enumerate(sorted(Path(tmp).glob("f*.png"))):
            grau = Image.open(datei).convert("L")
            if vorher is not None and ImageStat.Stat(ImageChops.difference(grau, vorher)).mean[0] > threshold:
                t = i / 10
                if spans and t - spans[-1][1] <= gap:
                    spans[-1][1] = t
                else:
                    spans.append([t, t])
            vorher = grau
    return [(a, b) for a, b in spans]


def concat_with_tail(teile: list[Path], ziel: Path, tail: float = TAIL) -> None:
    """Stücke aneinanderlegen und das letzte Bild einfrieren."""
    eingaben = [arg for t in teile for arg in ("-i", str(t))]
    kette = "".join(f"[{i}:v]" for i in range(len(teile)))
    kette += (f"concat=n={len(teile)}:v=1:a=0[z];"
              f"[z]tpad=stop_mode=clone:stop_duration={tail},fps=30[out]")
    ffmpeg(*eingaben, "-filter_complex", kette, "-map", "[out]",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-an", str(ziel))


def finish(roh: Path, beats: list[Beat], timing: Timing, mp4: Path, webp: Path,
           *, width: int | None = None, height: int | None = None) -> int:
    """Zoom + Tipp, dann auf Zielgröße, dann das Standbild. Gibt die Bildzahl zurück."""
    mp4.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        voll = Path(tmp) / "voll.mp4"
        n = polish(roh, voll, beats, timing, crf=18)
        skala = f"scale={width}:-2" if width else f"scale=-2:{height}"
        ffmpeg("-i", str(voll), "-vf", skala,
               "-c:v", "libx264", "-profile:v", "main", "-pix_fmt", "yuv420p",
               "-crf", "26", "-movflags", "+faststart", "-an", str(mp4))
        standbild = Path(tmp) / "poster.png"
        ffmpeg("-i", str(mp4), "-frames:v", "1", str(standbild))
        Image.open(standbild).convert("RGB").save(webp, "WEBP", quality=82, method=6)
    return n


# --------------------------------------------------------------------------
# Browser
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Recording:
    """Was der Recorder abliefert: Bilder mit Uhrzeit, Marken mit derselben Uhr."""
    width: int
    height: int
    frames: list[tuple[float, Path]]                 # (Uhrzeit des Bildwechsels, Datei)
    begin: float | None
    end: float
    beats: list[tuple[float, float, float, bool]]    # (Uhrzeit, x, y, Tipp?)
    #: Das ganze Manifest — Schritte, Umrisse, Navigationen und die Angaben
    #: des Drehbuchs (Titel, Weg …) braucht nur der Remotion-Schnitt.
    manifest: dict | None = None


def record_web(version: str, name: str, base: str, out: Path) -> Recording:
    """Das Drehbuch in Chrome abspielen; der Recorder schreibt ein Manifest."""
    lauf = subprocess.run(
        ["node", str(RECORDER), version, name, "--out", str(out), "--base", base],
        cwd=FRONTEND, capture_output=True, text=True)
    if lauf.returncode:
        raise SystemExit(f"Aufnahme „{name}“ gescheitert:\n{lauf.stderr.strip()}")
    zeile = lauf.stdout.strip().splitlines()[-1]
    daten = json.loads(Path(json.loads(zeile)["manifest"]).read_text(encoding="utf-8"))
    if not daten["frames"]:
        raise SystemExit(f"Aufnahme „{name}“: kein einziges Bild — läuft das Frontend unter {base}?")
    return Recording(
        width=int(daten["width"]), height=int(daten["height"]),
        frames=[(float(f["t"]), Path(f["file"])) for f in daten["frames"]],
        begin=daten.get("begin"), end=float(daten["end"]),
        beats=[(float(b["t"]), float(b["x"]), float(b["y"]), bool(b.get("tap", True)))
               for b in daten["beats"]],
        manifest=daten,
    )


def assemble(plan: list[tuple[Path, float]], ziel: Path, crop: tuple[int, int] | None = None) -> None:
    """Aus Standbildern mit Dauer ein Video mit 30 fps — über ffmpegs
    concat-Demuxer, der je Bild eine ``duration`` versteht."""
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as liste:
        liste.write("ffconcat version 1.0\n")
        for datei, dauer in plan:
            liste.write(f"file '{datei}'\nduration {dauer:.4f}\n")
        # Das letzte Bild noch einmal nennen, sonst gilt seine Dauer nicht.
        liste.write(f"file '{plan[-1][0]}'\n")
        pfad = liste.name
    filter_ = "fps=30" + (f",crop={crop[0]}:{crop[1]}:0:0" if crop else "")
    ffmpeg("-f", "concat", "-safe", "0", "-i", pfad, "-vf", filter_,
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-an", str(ziel))
    Path(pfad).unlink(missing_ok=True)


# --------------------------------------------------------------------------
# Remotion: Intro mit dem Weg, Fenster mit Adresse, Spotlight, Hinweise
# --------------------------------------------------------------------------
#
# Ein Drehbuch, das `titel` trägt, wird NICHT mehr gezoomt (highlight_clip.py),
# sondern in web/clips/ (Remotion) geschnitten. Tims Befund 07.10.2026: Die
# Clips fingen mittendrin an und zoomten so nah, dass man weder sah, wie man
# hinkommt, noch den Zusammenhang. Die Zeitachse (Klicks samt Umriss des
# Ziels, `say()`-Schritte, Seitenwechsel) kommt aus dem Recorder; nichts
# wird geraten.

def cut_spans(manifest: dict | None) -> list[tuple[float, float, float]]:
    """``(from, to, seconds left)``: ``ohne()`` leaves nothing of a wait,
    ``raffe()`` a time lapse."""
    return [(c["a"], c["b"], c.get("auf", 0.0)) for c in (manifest or {}).get("cuts", [])]


def cut_mapper(cuts: list[tuple[float, float, float]]):
    """Uhrzeit → Uhrzeit im Clip: ohne die herausgeschnittenen Spannen
    (``ohne()``), die gerafften (``raffe()``) entsprechend kürzer."""
    def abbilden(t: float) -> float:
        return t - sum(max(0.0, min(t, b) - a) * (1 - auf / (b - a)) for a, b, auf in cuts)
    return abbilden


def cut_plan(frames: list[tuple[float, Path]], begin: float | None, end: float,
             cuts: list[tuple[float, float, float]]) -> list[tuple[Path, float]]:
    """Wie ``frame_plan``, aber ohne die Spannen in ``cuts``: Jedes Bild steht
    so lange, wie von seiner Zeit NICHT herausgeschnitten ist."""
    start = clip_start(frames, begin)
    davor = [f for f in frames if f[0] <= start]
    danach = [f for f in frames if start < f[0] < end]
    reihe = ([davor[-1]] if davor else []) + danach
    abbilden = cut_mapper(cuts)
    plan: list[tuple[Path, float]] = []
    for i, (t, datei) in enumerate(reihe):
        von = max(t, start)
        bis = min(reihe[i + 1][0], end) if i + 1 < len(reihe) else end
        dauer = abbilden(bis) - abbilden(von)
        if dauer > 0.0005:
            plan.append((datei, dauer))
    return plan


def remotion_timeline(aufnahme: Recording) -> dict:
    """Die Zeitachse für Remotion — Sekunden ab ``begin()``, ohne die
    herausgeschnittenen Wartezeiten."""
    m = aufnahme.manifest or {}
    start = clip_start(aufnahme.frames, aufnahme.begin)
    abbilden = cut_mapper(cut_spans(m))
    rel = lambda t: round(abbilden(t) - abbilden(start), 3)  # noqa: E731
    davor = [n["url"] for n in m.get("navigations", []) if n["t"] <= start]
    return {
        "width": aufnahme.width, "height": aufnahme.height,
        "duration": rel(aufnahme.end),
        "beats": [{**b, "t": rel(b["t"])} for b in m.get("beats", [])],
        "steps": [{"t": rel(x["t"]), "text": x["text"]} for x in m.get("steps", [])],
        "navigations": [{"t": rel(n["t"]), "url": n["url"]}
                        for n in m.get("navigations", []) if n["t"] > start],
        "startUrl": davor[-1] if davor else "",
        # The good second that also opens the clip (`opener()`), if marked.
        **({"opener": {**m["opener"], "t": rel(m["opener"]["t"])}} if m.get("opener") else {}),
        **({"cover": rel(m["cover"])} if m.get("cover") else {}),
        # Der Zeiger kommt nicht mehr mit der Aufnahme, Remotion zeichnet ihn
        # aus seiner Bahn (web/clips/src/Zeiger.tsx).
        "pointer": [{"t": rel(p["t"]), "x": round(p["x"], 1), "y": round(p["y"], 1)}
                    for p in m.get("pointer", [])],
        "presses": [{"a": rel(p["a"]), "b": rel(p["b"])} for p in m.get("presses", [])],
        "keys": [rel(t) for t in m.get("keys", [])],
        # Where the note of each step stands (web/clips/src/Hinweis.tsx).
        "orte": [{**o, "t": rel(o["t"]), "bis": rel(o["bis"])} for o in m.get("orte", [])],
        # A time lapse carries a badge (web/clips/src/Raffer.tsx).
        "raffer": [{"von": rel(c["a"]), "bis": rel(c["b"]), **({"box": c["box"]} if c.get("box") else {})}
                   for c in m.get("cuts", []) if c.get("auf")],
    }


# --------------------------------------------------------------------------
# The notes: arrive, read, then click
# --------------------------------------------------------------------------
#
# Until 28.12.2026 a note stood there as soon as its step began, one to three
# seconds before pointer and camera reached the place, and the click came 0.4 s
# after that. Now a note pops up when everything has arrived. Where the
# recording leaves too little time to read it, the picture stands still.

#: Seconds until the eye has found a note, and characters read per second from
#: then on (subtitles for adults run at 13 to 17). No note is shorter than MIN.
NOTE_FIND, NOTE_SPEED, NOTE_MIN = 0.7, 15.0, 1.8
#: Read first, then watch: so long before somebody starts to type.
NOTE_LEAD = 0.9
#: A magnified card wants to be read as well.
NOTE_CARD = 1.0
#: The card has unfolded (``Lupen`` in web/clips/src/WebClip.tsx).
CARD_IN = 0.35
#: How long before a beat the camera sets off, and when it rests again after a
#: click (``huelle`` in WebClip.tsx). On the phone it stands still.
CAMERA_LEAD = {"WebClip": 0.7, "HochClip": 0.0}
CAMERA_REST = {"WebClip": 1.4, "HochClip": 0.0}
#: The camera holds a look for so long.
LOOK = 1.8


def reading_time(text: str) -> float:
    return round(max(NOTE_MIN, NOTE_FIND + len(text) / NOTE_SPEED), 3)


def pointer_arrival(pointer: list[dict], box: dict, da: float, weg: float) -> float | None:
    """When the pointer is still elsewhere at ``da`` but gets into the box
    before ``weg``: that moment. None if it is there already or never comes
    (a place that is only looked at)."""
    def drin(p: dict) -> bool:
        return box["x"] <= p["x"] <= box["x"] + box["w"] and box["y"] <= p["y"] <= box["y"] + box["h"]
    vorher = [p for p in pointer if p["t"] <= da]
    if vorher and drin(vorher[-1]):
        return None
    return next((p["t"] for p in pointer if da < p["t"] < weg and drin(p)), None)


def place_notes(zeitachse: dict, komposition: str) -> tuple[dict, list[tuple[float, float]]]:
    """One note per step, at its first place that is not ``stumm``: from the
    arrival until the next movement, but at least ``reading_time``.

    Returns the timeline with ``hinweise`` and all times moved, and the halts
    ``(at, seconds)`` that ``hold`` puts into the recording."""
    beats, orte, steps = zeitachse["beats"], zeitachse["orte"], zeitachse["steps"]
    lead, rest = CAMERA_LEAD[komposition], CAMERA_REST[komposition]
    halte: list[tuple[float, float]] = []
    roh: list[dict] = []
    verlaengert: dict[int, float] = {}   # beat → seconds it lasts longer

    for i, step in enumerate(steps):
        ende = steps[i + 1]["t"] if i + 1 < len(steps) else zeitachse["duration"]
        meine = [o for o in orte if step["t"] - 0.05 <= o["t"] < ende]
        ort = next((o for o in meine if not o.get("stumm")), None)
        braucht = reading_time(step["text"])
        if ort is None:   # scrolling through the app: no place, but still time to read
            da, weg, halt_bei, beat = step["t"], ende, step["t"], None
        else:
            t = ort["t"]
            beat = next((k for k, b in enumerate(beats) if abs(b["t"] - t) < 0.02), None)
            danach = [b for b in beats if b["t"] > t + 0.02 and not b.get("lupe")]
            aufbruch = min([ende] + [b["t"] - lead if lead else b["t"] + 0.1 for b in danach])
            if beat is not None and beats[beat]["tap"]:
                da, weg, halt_bei = t, t + 0.1, t
            elif beat is not None and beats[beat].get("lupe"):
                da, weg, halt_bei = t + CARD_IN, t + beats[beat]["lupe"], t + CARD_IN + 0.3
                braucht += NOTE_CARD
            elif beat is not None:
                da, weg, halt_bei = t, min(t + LOOK, aufbruch), t
            elif ort.get("fest"):
                da = max([t] + [b["t"] + rest for b in beats if b["tap"] and b["t"] < t])
                weg, halt_bei = aufbruch, da + 0.3
                zeiger = pointer_arrival(zeitachse.get("pointer", []), ort["box"], da, aufbruch) if lead else None
                if zeiger is not None:
                    da = zeiger
                if zeiger is not None or ort.get("vor"):   # something is about to move here: read first, then watch
                    halt_bei, braucht = da if zeiger is not None else da + 0.15, max(braucht, weg - da + NOTE_LEAD)
            else:   # typing
                da, halt_bei = t, t
                weg, ort = aufbruch, {**ort, "fest": True}
                braucht = max(braucht, weg - da + NOTE_LEAD)
        # A pointer on its way must not crawl through the halt.
        weg_zeiger = zeitachse.get("pointer", [])
        for p, q in zip(weg_zeiger, weg_zeiger[1:]):
            if p["t"] < halt_bei < q["t"] and (p["x"], p["y"]) != (q["x"], q["y"]):
                halt_bei = p["t"] - 0.001
        halt = round(max(0.0, braucht - (weg - da)), 3)
        if halt:
            halte.append((round(halt_bei, 3), halt))
            if beat is not None:
                verlaengert[beat] = halt
        seite = [n["t"] for n in zeitachse["navigations"]]
        frei = [o for o in meine if ort is not None and o is not ort
                and not any(min(o["t"], ort["t"]) < n < max(o["t"], ort["t"]) for n in seite)]
        roh.append({"nr": i + 1, "text": step["text"], "da": da, "weg": weg,
                    **({"ort": ort, "frei": frei} if ort is not None else {})})

    def ab(t: float) -> float:      # what happens at a halt waits for its end …
        return round(t + sum(d for bei, d in halte if t >= bei - 0.0005), 3)

    def bis(t: float) -> float:     # … and who has just arrived stands there from its beginning.
        return round(t + sum(d for bei, d in halte if t > bei + 0.0005), 3)

    def beat_neu(k: int, b: dict) -> dict:
        mehr = verlaengert.get(k)
        if not mehr:
            return {**b, "t": ab(b["t"])}
        return {**b, "t": ab(b["t"]), **({"lupe": round(b["lupe"] + mehr, 3)} if b.get("lupe") else {"halt": mehr})}

    neu = {
        **zeitachse, "duration": ab(zeitachse["duration"]),
        "beats": [beat_neu(k, b) for k, b in enumerate(beats)],
        "steps": [{**x, "t": ab(x["t"])} for x in steps],
        "navigations": [{**n, "t": ab(n["t"])} for n in zeitachse["navigations"]],
        "raffer": [{**r, "von": ab(r["von"]), "bis": ab(r["bis"])} for r in zeitachse.get("raffer", [])],
        "hinweise": [{**{k: v for k, v in h.items() if k not in ("da", "weg")}, "von": bis(h["da"]), "bis": ab(h["weg"])}
                     for h in roh],
    }
    del neu["orte"]
    if "pointer" in zeitachse:
        neu["pointer"] = [{**p, "t": bis(p["t"])} for p in zeitachse["pointer"]]
        neu["presses"] = [{"a": ab(p["a"]), "b": ab(p["b"])} for p in zeitachse["presses"]]
        neu["keys"] = [ab(t) for t in zeitachse["keys"]]
    if zeitachse.get("opener"):
        neu["opener"] = {**zeitachse["opener"], "t": ab(zeitachse["opener"]["t"])}
    if zeitachse.get("cover"):
        neu["cover"] = ab(zeitachse["cover"])
    return neu, halte


def hold(video: Path, halte: list[tuple[float, float]]) -> None:
    """Let the recording stand still at these moments: later pictures move
    back, and ``fps`` fills the gap with the last one before it."""
    if not halte:
        return
    neu = video.with_name(f"{video.stem}-halt.mp4")
    schub = "+".join(f"gte(T,{bei - 0.001:.3f})*{d:.3f}" for bei, d in halte)
    ffmpeg("-i", str(video), "-vf", f"setpts='PTS+({schub})/TB',fps=30", "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "16", "-pix_fmt", "yuv420p", "-an", str(neu))
    neu.replace(video)


#: Intro und Outro der Kompositionen in Sekunden (``INTRO``/``OUTRO`` in
#: web/clips/src/WebClip.tsx und HochClip.tsx). ``save_timeline`` hält sie
#: gegen die fertige Länge: Wer sie dort ändert, merkt es hier.
INTRO = {"WebClip": 2.2, "HochClip": 2.4}
OUTRO = 2.6
#: A clip with a marked ``opener`` starts with that picture, so much before the
#: title (``OPENER`` in web/clips/src/Bausteine.tsx).
OPENER = 1.2


def poster_frame(zeitachse: dict) -> int:
    """The still before playing: the first picture of the clip if it has an
    opener (the player starts by itself, and a title card before it would only
    flash), otherwise the title card."""
    return 0 if zeitachse.get("opener") else 45


def timeline_path(version: str, name: str) -> Path:
    return STORYBOARDS / version / f"{name}.json"


def save_timeline(version: str, name: str, komposition: str, zeitachse: dict, mp4: Path) -> None:
    """Was wann im fertigen Clip passiert, für den Ton (``release_clips.py ton``):
    Musik und Geräusche lassen sich so ändern, ohne neu aufzunehmen."""
    opener = OPENER if zeitachse.get("opener") else 0.0
    intro, laenge = round(INTRO[komposition] + opener, 3), duration(mp4)
    if abs(laenge - (intro + zeitachse["duration"] + OUTRO)) > 0.1:
        raise SystemExit(f"{mp4.name}: {laenge:.2f} s, erwartet {intro + zeitachse['duration'] + OUTRO:.2f} s — "
                         "stimmen INTRO/OUTRO hier noch mit web/clips/src überein?")
    ab = lambda t: round(t + intro, 3)  # noqa: E731
    daten = {
        "duration": round(laenge, 3), "opener": opener, "intro": intro, "outro": ab(zeitachse["duration"]),
        "steps": [ab(x["t"]) for x in zeitachse["steps"]],
        "taps": [ab(b["t"]) for b in zeitachse["beats"] if b.get("tap")],
        "lupen": [ab(b["t"]) for b in zeitachse["beats"] if b.get("lupe")],
        "pages": [ab(n["t"]) for n in zeitachse.get("navigations", [])],
        "keys": [ab(t) for t in zeitachse.get("keys", [])],
        "finger": komposition == "HochClip",
        "hinweise": [{"von": ab(h["von"]), "bis": ab(h["bis"]), "text": h["text"]} for h in zeitachse.get("hinweise", [])],
    }
    ziel = timeline_path(version, name)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(json.dumps(daten, indent=1) + "\n", encoding="utf-8")
    add_sound(mp4, daten)


def has_sound(video: Path) -> bool:
    aus = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_name",
                          "-of", "csv=p=0", str(video)], capture_output=True, text=True, check=True).stdout
    return bool(aus.strip())


def add_sound(mp4: Path, zeitachse: dict) -> None:
    """Musik und Geräusche unter das fertige Video legen (``clip_sound.py``).
    Das Bild wird kopiert, nicht neu gerechnet; eine alte Tonspur fällt weg."""
    with tempfile.TemporaryDirectory() as tmp:
        ton, neu = Path(tmp) / "ton.wav", Path(tmp) / mp4.name
        clip_sound.write_wav(ton, clip_sound.soundtrack(zeitachse))
        ffmpeg("-i", str(mp4), "-i", str(ton), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
               "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(neu))
        shutil.move(neu, mp4)


def remotion_meta(version: str, meta: dict) -> dict:
    """Die Angaben des Drehbuchs fürs Intro/Outro, mit Vorgaben."""
    major, minor, _ = releases.version_key(version)
    return {
        "kicker": meta.get("kicker") or f"Neu in Ratslotse {major}.{minor}",
        "titel": meta["titel"],
        "untertitel": meta.get("untertitel", ""),
        "weg": list(meta.get("weg", [])),
        "app": list(meta.get("app", [])),
        "farbe": meta.get("farbe", "primary"),
        "lotti": meta.get("lotti", "standbild-winkt.png"),
    }


#: The app is not in the App Store yet (28.12.2026). Until then no clip for the
#: browser says where to find something "in der App": people would look for an
#: app that does not exist for them (Tim). The app's own clip keeps its path.
APP_IN_STORE = False


def browser_meta(meta: dict) -> dict:
    return meta if APP_IN_STORE else {**meta, "app": []}


#: Ausgabegröße je Komposition (Faktor auf die Komposition) und Qualität.
#: Bis 10/2026 renderte alles mit ``--scale=0.8`` — der Browser-Clip also
#: 1280×720, darin die 1280 px breite Seite verkleinert auf rund 1000 px, und
#: das aus einer Aufnahme in einfacher Pixeldichte. Text stand bei rund 10
#: Pixeln und sah auf jedem Retina-Schirm verwaschen aus (Tims Befund
#: 11.10.2026). Jetzt: 1920×1080 aus einer 2×-Aufnahme, hochkant die volle
#: Breite von 1080. Die Unschärfe kam aus der Auflösung, nicht aus der
#: Kompression: Derselbe Lotti-Clip mit CRF 20 (14 MB) und 27 (5,7 MB) war im
#: Bildvergleich nicht zu unterscheiden. CRF bleibt deshalb 26; ``slow`` holt
#: bei gleicher Qualität noch etwas Größe zurück.
SKALA = {"WebClip": 1.2, "HochClip": 1.0}
CRF = 26
X264_PRESET = "slow"

#: Remotion rendert mit seiner eigenen Headless-Shell. Bis 11/2026 lief es
#: mit dem installierten Chrome, weil die Shell am 11.10.2026 bei „Waiting
#: for root component to load" hängen blieb; am 08.11.2026 lud sie frisch
#: herunter und lief — doppelt so schnell. Aus derselben Zeit stammen
#: einzelne kaputte Bilder in den 3.0.0-Clips (weiß, halb schwarz, als
#: Kachelmuster); ein Nachbau mit beiden Browsern blieb sauber, der Fehler
#: tritt also nicht bei jedem Lauf auf. Deshalb prüft ``remotion`` jedes
#: fertige Video auf aufblitzende Bilder und rendert neu, bevor es aufgibt.
FLICKER_RETRIES = 3


def remotion(komposition: str, props: dict, ziel: Path, oeffentlich: Path, *,
             still: bool = False, frame: int | None = None) -> None:
    """Eine Komposition aus web/clips rendern (``npx remotion render|still``)."""
    datei = oeffentlich.parent / f"props-{komposition}.json"
    datei.write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")
    befehl = ["npx", "remotion", "still" if still else "render", "src/index.ts", komposition, str(ziel),
              f"--public-dir={oeffentlich}", f"--props={datei}", "--log=error"]
    if not still:
        befehl += ["--codec=h264", f"--crf={CRF}", f"--x264-preset={X264_PRESET}",
                   "--pixel-format=yuv420p", f"--scale={SKALA.get(komposition, 1.0)}"]
    if frame is not None:
        befehl.append(f"--frame={frame}")
    for versuch in range(1, FLICKER_RETRIES + 1):
        lauf = subprocess.run(befehl, cwd=CLIPS, capture_output=True, text=True)
        if lauf.returncode:
            raise SystemExit(f"Remotion ({komposition}) gescheitert:\n{lauf.stderr.strip()[-2000:]}")
        if still:
            return
        blitze = flicker_frames(video_frames(ziel))
        if not blitze:
            return
        print(f"  ! {ziel.name}: Bild {', '.join(map(str, blitze))} blitzt auf — Versuch {versuch} von "
              f"{FLICKER_RETRIES}", flush=True)
    raise SystemExit(f"{ziel.name} flackert nach {FLICKER_RETRIES} Versuchen noch (Bild "
                     f"{', '.join(map(str, blitze))}). Liegt es schon in der Aufnahme? "
                     f"Prüfen: scripts/release_clips.py check <version>")


def steady_recording(roh: Path, name: str) -> None:
    """Blitzt schon in der Aufnahme ein Bild auf, hilft kein neuer Schnitt —
    dann lieber gleich mit dem Befund aufhören als nach drei Renderläufen."""
    blitze = flicker_frames(video_frames(roh))
    if blitze:
        raise SystemExit(f"Aufnahme „{name}“: Bild {', '.join(map(str, blitze))} (bei 30 fps) blitzt schon "
                         f"in der Seite auf — noch einmal aufnehmen.")


def schnitt_remotion(version: str, name: str, aufnahme: Recording, ziel: Path, tmp: Path) -> float:
    """Aufnahme → ``<name>.mp4`` + ``<name>.webp`` (Standbild) + ``<name>-titel.webp``
    (Titelbild der Kachel). Gibt die Länge des Clips in Sekunden zurück."""
    if not (CLIPS / "node_modules").exists():
        raise SystemExit(f"Remotion fehlt — einmal `npm ci` in {CLIPS}.")
    oeffentlich = tmp / "public"
    oeffentlich.mkdir()
    schnitte = cut_spans(aufnahme.manifest)
    plan = cut_plan(aufnahme.frames, aufnahme.begin, aufnahme.end, schnitte)
    assemble(plan, oeffentlich / "roh.mp4")
    zeitachse, halte = place_notes(remotion_timeline(aufnahme), "WebClip")
    hold(oeffentlich / "roh.mp4", halte)
    steady_recording(oeffentlich / "roh.mp4", name)
    ffmpeg("-sseof", "-0.1", "-i", str(oeffentlich / "roh.mp4"), "-frames:v", "1", "-update", "1",
           str(oeffentlich / "letztes-bild.png"))
    meta = browser_meta(remotion_meta(version, (aufnahme.manifest or {}).get("meta", {})))
    titel_lotti = (aufnahme.manifest or {}).get("meta", {}).get("titelbild_lotti", "standbild-zeigt-links.png")
    for bild in {meta["lotti"], titel_lotti}:
        shutil.copy(LOTTI / bild, oeffentlich / bild)
    ziel.mkdir(parents=True, exist_ok=True)
    mp4 = ziel / f"{name}.mp4"
    remotion("WebClip", {**meta, "video": "roh.mp4", "letztesBild": "letztes-bild.png", "timeline": zeitachse},
             mp4, oeffentlich)
    save_timeline(version, name, "WebClip", zeitachse, mp4)
    # Standbild: steht vor dem Abspielen und bei reduzierter Bewegung statt
    # des Clips (``poster_frame``).
    png = tmp / "standbild.png"
    remotion("WebClip", {**meta, "video": "roh.mp4", "letztesBild": "letztes-bild.png", "timeline": zeitachse},
             png, oeffentlich, still=True, frame=poster_frame(zeitachse))
    Image.open(png).convert("RGB").save(ziel / f"{name}.webp", "WEBP", quality=82, method=6)
    # Titelbild: ein Bild aus der Aufnahme (Vorgabe: das letzte — dort steht,
    # worauf es hinauslief), gerahmt, in der Farbe des Highlights.
    # `cover()` marks it in the storyboard, `titelbild` names it in seconds.
    bei = zeitachse.get("cover") or (aufnahme.manifest or {}).get("meta", {}).get("titelbild")
    quelle = "letztes-bild.png"
    if bei is not None:
        quelle = "titel-quelle.png"
        ffmpeg("-ss", f"{float(bei):.2f}", "-i", str(oeffentlich / "roh.mp4"), "-frames:v", "1", "-update", "1",
               str(oeffentlich / quelle))
    png = tmp / "titel.png"
    remotion("Titelbild", {**meta, "lotti": titel_lotti, "bild": quelle,
                           "breite": aufnahme.width, "hoehe": aufnahme.height}, png, oeffentlich, still=True)
    Image.open(png).convert("RGB").save(ziel / f"{name}-titel.webp", "WEBP", quality=82, method=6)
    return duration(mp4)


def schnitt_remotion_hoch(version: str, name: str, aufnahme: Recording, ziel: Path, tmp: Path) -> float:
    """Telefon-Aufnahme (Drehbuch mit ``mobil``) → ``<name>.mp4`` + ``<name>.webp``
    im Hochformat, randlos (``HochClip``). Kein eigenes Titelbild: Die Kachel
    zeigt dasselbe wie am Schreibtisch."""
    if not (CLIPS / "node_modules").exists():
        raise SystemExit(f"Remotion fehlt — einmal `npm ci` in {CLIPS}.")
    oeffentlich = tmp / "public"
    oeffentlich.mkdir()
    schnitte = cut_spans(aufnahme.manifest)
    plan = cut_plan(aufnahme.frames, aufnahme.begin, aufnahme.end, schnitte)
    assemble(plan, oeffentlich / "roh.mp4")
    zeitachse, halte = place_notes(remotion_timeline(aufnahme), "HochClip")
    hold(oeffentlich / "roh.mp4", halte)
    steady_recording(oeffentlich / "roh.mp4", name)
    ffmpeg("-sseof", "-0.1", "-i", str(oeffentlich / "roh.mp4"), "-frames:v", "1", "-update", "1",
           str(oeffentlich / "letztes-bild.png"))
    meta = {**browser_meta(remotion_meta(version, (aufnahme.manifest or {}).get("meta", {}))), "ort": "browser"}
    shutil.copy(LOTTI / meta["lotti"], oeffentlich / meta["lotti"])
    props = {**meta, "video": "roh.mp4", "letztesBild": "letztes-bild.png", "timeline": zeitachse}
    ziel.mkdir(parents=True, exist_ok=True)
    mp4 = ziel / f"{name}.mp4"
    remotion("HochClip", props, mp4, oeffentlich)
    save_timeline(version, name, "HochClip", props["timeline"], mp4)
    png = tmp / "standbild.png"
    remotion("HochClip", props, png, oeffentlich, still=True, frame=poster_frame(props["timeline"]))
    Image.open(png).convert("RGB").save(ziel / f"{name}.webp", "WEBP", quality=82, method=6)
    return duration(mp4)


def storyboard_meta(version: str, name: str) -> dict:
    """Die Angaben eines Drehbuchs (Titel, Weg, Farbe …) ohne Aufnahme — für
    die App-Clips, die dieselbe Hülle bekommen wie die Browser-Clips."""
    skript = ("const m = await import(process.argv[1]); const d = m.default[process.argv[2]] ?? {};"
              "console.log(JSON.stringify(Object.fromEntries(Object.entries(d).filter(([, v]) => typeof v !== 'function'))));")
    lauf = subprocess.run(["node", "--input-type=module", "-e", skript,
                           (STORYBOARDS / f"{version}.mjs").as_uri(), name],
                          capture_output=True, text=True, cwd=FRONTEND)
    if lauf.returncode:
        return {}
    return json.loads(lauf.stdout.strip() or "{}")


def cmd_web(args: argparse.Namespace) -> int:
    version: str = args.version
    release = releases.get(version)
    if release is None:
        print(f"Kein Release {version} in kern/releases.py.", file=sys.stderr)
        return 2
    namen = storyboard_names(version)
    if not namen:
        print(f"Kein Drehbuch unter {STORYBOARDS / (version + '.mjs')} — "
              f"`scripts/release_clips.py skeleton {version}` legt eines an.", file=sys.stderr)
        return 2
    if args.only:
        fehlend = [n for n in args.only if n not in namen]
        if fehlend:
            print(f"Unbekannte Drehbücher: {', '.join(fehlend)} (vorhanden: {', '.join(namen)})",
                  file=sys.stderr)
            return 2
        namen = [n for n in namen if n in args.only]

    ziel = MEDIA / version
    for name in namen:
        print(f"● {name} … aufnehmen", flush=True)
        with tempfile.TemporaryDirectory() as tmp:
            aufnahme = record_web(version, name, args.base, Path(tmp))
            if (aufnahme.manifest or {}).get("meta", {}).get("mobil"):
                sekunden = schnitt_remotion_hoch(version, name, aufnahme, ziel, Path(tmp))
                groesse = (ziel / f"{name}.mp4").stat().st_size // 1024
                print(f"  ✓ {name}.mp4 ({sekunden:.1f} s, {groesse} KB, Remotion hoch) + {name}.webp")
                continue
            if (aufnahme.manifest or {}).get("meta", {}).get("titel"):
                sekunden = schnitt_remotion(version, name, aufnahme, ziel, Path(tmp))
                groesse = (ziel / f"{name}.mp4").stat().st_size // 1024
                print(f"  ✓ {name}.mp4 ({sekunden:.1f} s, {groesse} KB, Remotion) + {name}.webp + {name}-titel.webp")
                continue
            # Der Zoom-Schnitt von 2.2.0: Der Zeiger kam damals mit der
            # Seite, seit 11/2026 zeichnet ihn nur noch Remotion.
            print(f"  ! {name}: ohne `titel` kein Remotion-Schnitt — und damit kein Zeiger im Clip", flush=True)
            start = clip_start(aufnahme.frames, aufnahme.begin)
            plan = frame_plan(aufnahme.frames, aufnahme.begin, aufnahme.end)
            roh = Path(tmp) / "roh.mp4"
            # Oben 16:9 — unten steht bei 980 px die Tab-Leiste der App.
            assemble(plan, roh, crop=(aufnahme.width, aufnahme.width * 9 // 16))
            zeiten = beat_times(start, [t for t, _, _, _ in aufnahme.beats])
            beats = [Beat(t, x, y, tap) for t, (_, x, y, tap) in zip(zeiten, aufnahme.beats)]
            n = finish(roh, beats, WEB_TIMING, ziel / f"{name}.mp4", ziel / f"{name}.webp",
                       width=WEB_WIDTH)
        groesse = (ziel / f"{name}.mp4").stat().st_size // 1024
        takte = ", ".join(f"{b.t:.1f}s" for b in beats) or "keine Beats"
        print(f"  ✓ {name}.mp4 ({n} Bilder, {groesse} KB, Beats: {takte}) + {name}.webp")
    return 0


# --------------------------------------------------------------------------
# iPhone
# --------------------------------------------------------------------------

def _segment(text: str) -> tuple[Path, float | None, float | None]:
    """``DATEI:X:Y`` ist ein Tipp; ``DATEI`` allein ein Stück ohne Tipp (Blättern)."""
    if text.endswith((".mov", ".mp4")):
        return Path(text), None, None
    try:
        datei, x, y = text.rsplit(":", 2)
        return Path(datei), float(x), float(y)
    except ValueError as e:
        raise argparse.ArgumentTypeError(f"--segment erwartet DATEI:X:Y oder DATEI, nicht {text!r}") from e


def _ort(text: str) -> tuple[int, dict]:
    try:
        wann, x, y, w, h, *seite = text.split(":")
        if seite not in ([], ["oben"], ["unten"]):
            raise ValueError(text)
        i, _, nach = wann.partition("+")
        return int(i), {"nach": float(nach or 0.05),
                        "box": {"x": float(x), "y": float(y), "w": float(w), "h": float(h)},
                        **({"seite": seite[0]} if seite else {})}
    except ValueError as e:
        raise argparse.ArgumentTypeError("--ort erwartet SEGMENT[+SEKUNDEN]:X:Y:BREITE:HÖHE[:oben|:unten], "
                                         f"nicht {text!r}") from e


#: Half the edge of the place a finger covers, in pixels of the recording.
FINGER = 70.0


def _point(text: str) -> tuple[float, float]:
    try:
        x, y = text.split(":")
        return float(x), float(y)
    except ValueError as e:
        raise argparse.ArgumentTypeError(f"--focus erwartet X:Y, nicht {text!r}") from e


def schnitt_remotion_ios(version: str, name: str, roh: Path, beats: list[Beat], starts: list[float],
                         schritte: list[str], meta_roh: dict, tmp: Path, opener: float | None = None,
                         orte: dict[int, dict] | None = None) -> float:
    """Die zusammengesetzte iPhone-Aufnahme → ``<name>-ios.mp4`` + ``-ios.webp``.
    Schritt i beginnt mit Segment i."""
    orte = orte or {}
    stueck = lambda b: max(k for k, von in enumerate(starts) if von <= b.t)  # noqa: E731
    oeffentlich = tmp / "public-ios"
    oeffentlich.mkdir()
    shutil.copy(roh, oeffentlich / "roh.mp4")
    ffmpeg("-sseof", "-0.1", "-i", str(roh), "-frames:v", "1", "-update", "1", str(oeffentlich / "letztes-bild.png"))
    breite, hoehe = Image.open(oeffentlich / "letztes-bild.png").size
    meta = remotion_meta(version, meta_roh)
    shutil.copy(LOTTI / meta["lotti"], oeffentlich / meta["lotti"])
    zeitachse = {
        "width": breite, "height": hoehe, "duration": round(duration(roh), 3),
        "beats": [{"t": round(b.t, 3), "x": b.x, "y": b.y, "tap": b.tap, "box": None} for b in beats],
        # Ein leerer Schritt (`--schritt ""`) lässt den vorigen Hinweis
        # stehen — für einen Schritt, der über zwei Aufnahmen läuft.
        "steps": [{"t": round(starts[i], 3), "text": text} for i, text in enumerate(schritte)
                  if i < len(starts) and text],
        "navigations": [], "startUrl": "",
        # The note of a step stands next to its tap, or where `--ort` says.
        "orte": sorted([{"t": round(b.t, 3), "bis": round(b.t + 0.3, 3), **({"stumm": True} if stueck(b) in orte else {}),
                         "box": {"x": b.x - FINGER, "y": b.y - FINGER, "w": 2 * FINGER, "h": 2 * FINGER}}
                        for b in beats if b.tap]
                       + [{"t": round(starts[i] + ort["nach"], 3), "bis": round(starts[i] + ort["nach"], 3), "fest": True,
                           # A piece without a tap starts to scroll after 0.3 s (`cmd_ios`).
                           **({"vor": True} if ort["nach"] < 0.15 and i not in map(stueck, beats) else {}),
                           **{k: v for k, v in ort.items() if k != "nach"}} for i, ort in orte.items()],
                       key=lambda o: o["t"]),
        **({"opener": {"t": opener, "box": None}} if opener is not None else {}),
    }
    zeitachse, halte = place_notes(zeitachse, "HochClip")
    hold(oeffentlich / "roh.mp4", halte)
    ziel = MEDIA / version
    ziel.mkdir(parents=True, exist_ok=True)
    mp4 = ziel / f"{name}-ios.mp4"
    # Randlos (HochClip), wie die Telefon-Fassung fürs Web: Im Spieler steht
    # der Clip ohnehin nur so breit wie das Telefon — ein Rahmen darin hätte
    # den Inhalt noch einmal halbiert (ein Telefon-Rahmen, bis 08.10.2026).
    props = {**meta, "ort": "app", "video": "roh.mp4", "letztesBild": "letztes-bild.png", "timeline": zeitachse}
    remotion("HochClip", props, mp4, oeffentlich)
    save_timeline(version, f"{name}-ios", "HochClip", zeitachse, mp4)
    png = tmp / "standbild-ios.png"
    remotion("HochClip", props, png, oeffentlich, still=True, frame=poster_frame(zeitachse))
    Image.open(png).convert("RGB").save(ziel / f"{name}-ios.webp", "WEBP", quality=82, method=6)
    return duration(mp4)


def cmd_ios(args: argparse.Namespace) -> int:
    version: str = args.version
    if releases.get(version) is None:
        print(f"Kein Release {version} in kern/releases.py.", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory() as tmp:
        stuecke: list[Path] = []
        beats: list[Beat] = []
        offset = 0.0
        starts: list[float] = []   # wo jedes Segment im Clip beginnt (Hinweise)
        meta = storyboard_meta(version, args.name)
        vor = BEFORE_NOTE if meta.get("titel") else BEFORE
        for i, (datei, x, y) in enumerate(args.segment):
            starts.append(offset)
            norm = Path(tmp) / f"norm{i}.mp4"
            normalize(datei, norm)
            teil = Path(tmp) / f"teil{i}.mp4"
            if x is None or y is None:
                # Ohne Tipp (Blättern): nur die Bewegung, jede Spanne mit
                # etwas Luft davor und danach. Was dazwischen steht, ist
                # dasselbe Standbild — der Schnitt ist unsichtbar.
                spannen = motion_spans(norm)
                if not spannen:
                    # Gar keine Bewegung: ein Standbild zum Lesen (3.0.0:
                    # Lottis Antwort kam schon im Stück davor und soll mit
                    # eigenem Hinweis stehen bleiben).
                    # Der Simulator schreibt ein stilles Bild kaum mit — die
                    # Datei ist dann Bruchteile einer Sekunde lang.
                    normalize(norm, teil, start=0.0, length=min(3.0, duration(norm)))
                    pad_to(teil, 3.0)
                    stuecke.append(teil)
                    offset += duration(teil)
                    continue
                for j, (von, bis) in enumerate(spannen):
                    stueck = Path(tmp) / f"teil{i}-{j}.mp4"
                    anfang = max(0.0, von - 0.3)
                    normalize(norm, stueck, start=anfang, length=(bis - anfang) + 0.6)
                    stuecke.append(stueck)
                    offset += duration(stueck)
                continue
            else:
                wechsel = change_time(norm)
                if wechsel is None:
                    wechsel = change_time(norm, SMALL_CHANGE_THRESHOLD)
                if wechsel is None:
                    print(f"{datei}: kein Bildwechsel gefunden — hat der Tipp etwas ausgelöst?", file=sys.stderr)
                    return 1
                start = max(0.0, wechsel - vor)
                normalize(norm, teil, start=start, length=(wechsel - start) + AFTER)
                pad_to(teil, (wechsel - start) + AFTER)
                beats.append(Beat(offset + (wechsel - start) - REACTION, x, y))
            stuecke.append(teil)
            offset += duration(teil)
        tail = max(args.tail, 2.0 if args.focus else 0.0)
        if args.focus:
            # Der Schluss-Blick: Zoom auf die Stelle, um die es am Ende geht
            # (etwa „Läuft gerade“ an einer Zeile) — Anfahrt im letzten Bild,
            # Halt und Rückfahrt im eingefrorenen Schluss.
            beats.append(Beat(offset - 0.3, args.focus[0], args.focus[1], tap=False))
        roh = Path(tmp) / "roh.mp4"
        if meta.get("titel"):
            # Remotion: Telefon-Rahmen, Intro mit dem Weg in der App,
            # Hinweis je Segment (`--schritt`), Outro.
            concat_with_tail(stuecke, roh, 0.6)
            sekunden = schnitt_remotion_ios(version, args.name, roh, beats, starts, args.schritt or [], meta, Path(tmp),
                                             opener=args.opener, orte=dict(args.ort or []))
            print(f"✓ {args.name}-ios.mp4 ({sekunden:.1f} s, Remotion) + {args.name}-ios.webp")
            return 0
        concat_with_tail(stuecke, roh, tail)
        ziel = MEDIA / version
        n = finish(roh, beats, IOS_TIMING, ziel / f"{args.name}-ios.mp4", ziel / f"{args.name}-ios.webp",
                   height=IOS_HEIGHT)
    groesse = (ziel / f"{args.name}-ios.mp4").stat().st_size // 1024
    takte = ", ".join(f"{b.t:.1f}s" for b in beats)
    print(f"✓ {args.name}-ios.mp4 ({n} Bilder, {groesse} KB, Beats: {takte}) + {args.name}-ios.webp")
    return 0


# --------------------------------------------------------------------------
# Gerüst und Prüfung
# --------------------------------------------------------------------------

def _slug(highlight: releases.Highlight) -> str:
    if highlight.media is not None:
        return Path(highlight.media.src).stem
    return re.sub(r"[^a-z0-9]+", "-", highlight.title.lower()).strip("-")[:24]


def skeleton(release: releases.Release) -> str:
    """Ein Drehbuch-Gerüst: je Highlight ein Eintrag mit Titel und Ziel-Pfad."""
    teile = [
        f"// Drehbücher für die Clips von Ratslotse {release.version} — eines je Highlight\n"
        f"// aus kern/releases.py. Aufnahme: python scripts/release_clips.py web {release.version}\n"
        "//\n"
        "// Ein Drehbuch bekommt die Bühne (`stage`) und spielt darauf eine kurze\n"
        "// Szene: erst Aufbau (Seite öffnen, Zustand herstellen), dann `begin()`,\n"
        "// dann die Klicks. Alles vor `begin()` wird weggeschnitten; jeder `click()`\n"
        "// wird zum Zoom-Beat. Was `stage` kann, steht in scripts/release-clip.mjs.\n"
        "export default {\n"
    ]
    for h in release.highlights:
        if h.only == releases.NUR_NATIVE:
            continue
        teile.append(
            f"  {_slug(h)}: {{\n"
            f"    // {h.title}\n"
            f"    async run({{ goto, begin, click, pause }}) {{\n"
            f"      await goto({h.url!r});\n"
            f"      await pause(0.8);\n"
            f"      await begin();\n"
            f"      await pause(0.5);\n"
            f"      // await click('button:has-text(\"…\")');\n"
            f"      await pause(2.5);\n"
            f"    }},\n"
            f"  }},\n"
        )
    teile.append("};\n")
    return "".join(teile)


def cmd_skeleton(args: argparse.Namespace) -> int:
    release = releases.get(args.version)
    if release is None:
        print(f"Kein Release {args.version} in kern/releases.py — erst den Eintrag anlegen "
              f"(`scripts/changelog_schnitt.py {args.version} --highlights` schlägt ihn vor).",
              file=sys.stderr)
        return 2
    datei = STORYBOARDS / f"{args.version}.mjs"
    if datei.exists() and not args.force:
        print(f"{datei} gibt es schon (--force überschreibt).", file=sys.stderr)
        return 1
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text(skeleton(release), encoding="utf-8")
    print(f"✓ {datei.relative_to(ROOT)} — {len(storyboard_names(args.version))} Drehbuch-Einträge")
    return 0


def missing_and_stale(release: releases.Release) -> tuple[list[str], list[str]]:
    """Clips ohne Drehbuch und Drehbücher ohne Clip — beide Richtungen."""
    videos = set(web_video_names(release))
    buecher = set(storyboard_names(release.version))
    return sorted(videos - buecher), sorted(buecher - videos)


def cmd_ton(args: argparse.Namespace) -> int:
    """Den Ton aller Clips eines Release neu legen — ohne neue Aufnahme."""
    zeiten = sorted((STORYBOARDS / args.version).glob("*.json"))
    if args.only:
        zeiten = [z for z in zeiten if z.stem in args.only]
    if not zeiten:
        print(f"Keine Zeitachse unter {STORYBOARDS / args.version} — die schreibt `web` bzw. `ios` beim Aufnehmen.",
              file=sys.stderr)
        return 2
    for zeit in zeiten:
        mp4 = MEDIA / args.version / f"{zeit.stem}.mp4"
        add_sound(mp4, json.loads(zeit.read_text(encoding="utf-8")))
        print(f"  ♪ {mp4.name}")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    release = releases.get(args.version)
    if release is None:
        print(f"Kein Release {args.version} in kern/releases.py.", file=sys.stderr)
        return 2
    fehlend, verwaist = missing_and_stale(release)
    for name in fehlend:
        print(f"✗ {name}.mp4 steht in der Registry, hat aber kein Drehbuch in "
              f"release-clips/{release.version}.mjs")
    for name in verwaist:
        print(f"✗ Drehbuch „{name}“ hat kein Video in kern/releases.py ({release.version})")
    if not fehlend and not verwaist:
        print(f"✓ {release.version}: {len(web_video_names(release))} Clips, jeder mit Drehbuch")
    flackert = flickering_videos(release)
    for datei, blitze in flackert.items():
        stamm = Path(datei).stem
        abhilfe = (f"scripts/release_clips.py ios {release.version} {stamm.removesuffix('-ios')} --segment …"
                   if stamm.endswith("-ios") else f"scripts/release_clips.py web {release.version} --only {stamm}")
        print(f"✗ {datei}: Bild {', '.join(map(str, blitze))} blitzt auf (weicht von beiden Nachbarn ab, "
              f"die sich gleichen) — neu schneiden: {abhilfe}")
    if not flackert:
        print(f"✓ {release.version}: kein Video blitzt auf")
    zu_kurz = hasty_notes(release.version)
    for zeile in zu_kurz:
        print(f"✗ {zeile}")
    if not zu_kurz:
        print(f"✓ {release.version}: jeder Hinweis steht lang genug zum Lesen")
    falscher_ton = sound_mismatches(release)
    for zeile in falscher_ton:
        print(f"✗ {zeile}")
    if not falscher_ton:
        print(f"✓ {release.version}: Ton wie in der Registry")
    return 1 if (fehlend or verwaist or flackert or falscher_ton or zu_kurz) else 0


def hasty_notes(version: str) -> list[str]:
    """Notes in the finished clips that leave before they can be read."""
    befund: list[str] = []
    for zeit in sorted((STORYBOARDS / version).glob("*.json")):
        for h in json.loads(zeit.read_text(encoding="utf-8")).get("hinweise", []):
            steht, braucht = h["bis"] - h["von"], reading_time(h["text"])
            if steht < braucht - 0.02:
                befund.append(f"{zeit.stem}: „{h['text']}“ steht {steht:.1f} s, zum Lesen braucht es {braucht:.1f} s")
    return befund


def sound_mismatches(release: releases.Release) -> list[str]:
    """Clips, deren Tonspur nicht zu ``Media.sound`` passt. Ein Ton-Knopf über
    einem stummen Video tut nichts, und Ton ohne Knopf lässt sich nicht abstellen."""
    befund: list[str] = []
    for h in release.highlights:
        for m in (h.media, h.media_narrow, h.media_ios):
            if m is None or m.kind != "video":
                continue
            datei = FRONTEND / "public" / m.src.lstrip("/")
            if datei.exists() and has_sound(datei) != m.sound:
                befund.append(f"{m.src}: Datei {'mit' if not m.sound else 'ohne'} Ton, in kern/releases.py "
                              f"steht sound={m.sound}")
    return befund


def flickering_videos(release: releases.Release) -> dict[str, list[int]]:
    """Jedes Video der Karte (Browser und App), das aufblitzende Bilder hat."""
    befund: dict[str, list[int]] = {}
    for h in release.highlights:
        for m in (h.media, h.media_narrow, h.media_ios):
            if m is None or m.kind != "video":
                continue
            datei = FRONTEND / "public" / m.src.lstrip("/")
            if datei.exists() and (blitze := flicker_frames(video_frames(datei))):
                befund[m.src] = blitze
    return befund


def main() -> int:
    if shutil.which("ffmpeg") is None:
        print("ffmpeg fehlt (brew install ffmpeg).", file=sys.stderr)
        return 2
    p = argparse.ArgumentParser(description="Clips für „Neu bei Ratslotse“ aufnehmen und schneiden")
    sub = p.add_subparsers(dest="befehl", required=True)

    w = sub.add_parser("web", help="Browser-Clips nach Drehbuch aufnehmen und ablegen")
    w.add_argument("version")
    w.add_argument("--only", nargs="+", metavar="NAME", help="nur diese Drehbücher")
    w.add_argument("--base", default="http://localhost:3000", help="laufendes Frontend")
    w.set_defaults(func=cmd_web)

    i = sub.add_parser("ios", help="iPhone-Aufnahmen (eine je Beat) zusammensetzen")
    i.add_argument("version")
    i.add_argument("name", help="Dateistamm des Highlights, z. B. teilen → teilen-ios.mp4")
    i.add_argument("--segment", type=_segment, action="append", required=True, metavar="DATEI[:X:Y]",
                   help="eine Aufnahme je Stück, in Reihenfolge: mit Tippunkt in Rohpixeln (Beat) "
                        "oder ohne (Blättern); mehrfach")
    i.add_argument("--focus", type=_point, metavar="X:Y",
                   help="Schluss-Blick: Zoom ohne Tipp auf diese Stelle im letzten Bild")
    i.add_argument("--opener", type=float, metavar="SEKUNDE",
                   help="dieser Moment der Aufnahme (ohne Intro) steht auch ganz am Anfang, vor dem Titel")
    i.add_argument("--tail", type=float, default=TAIL, help="eingefrorener Schluss in Sekunden")
    i.add_argument("--ort", action="append", type=_ort, metavar="SEGMENT[+SEKUNDEN]:X:Y:BREITE:HÖHE[:oben|:unten]",
                   help="wo der Hinweis eines Segments ohne Tipp steht (Segmente ab 0, Pixel der Aufnahme); "
                        "bei einem Tipp steht er von selbst daneben")
    i.add_argument("--schritt", action="append", metavar="TEXT",
                   help="Hinweis je Segment, in derselben Reihenfolge (nur Remotion-Schnitt); "
                        "leer = der vorige läuft weiter")
    i.set_defaults(func=cmd_ios)

    t = sub.add_parser("ton", help="Musik und Geräusche neu rechnen, ohne neu aufzunehmen")
    t.add_argument("version")
    t.add_argument("--only", nargs="+", metavar="NAME", help="nur diese Videos (Dateistamm)")
    t.set_defaults(func=cmd_ton)

    s = sub.add_parser("skeleton", help="Drehbuch-Gerüst aus kern/releases.py anlegen")
    s.add_argument("version")
    s.add_argument("--force", action="store_true")
    s.set_defaults(func=cmd_skeleton)

    c = sub.add_parser("check", help="Registry und Drehbücher gegeneinander halten")
    c.add_argument("version")
    c.set_defaults(func=cmd_check)

    args = p.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
