"""Music and sound effects for the clips of the „Neu bei Ratslotse“ card.

Everything here is synthesized with NumPy: no samples, no licence, the same
result on every run. The tune is written for the clip and not laid under it:
the first bar lasts as long as the intro, the tempo is chosen so that the last
chord falls on „So findest du es“, and a step's sound is a note of the chord
that is playing at that moment. A finished track would have to be faded out
in the middle of a phrase.

Input is the timeline that ``release_clips.py`` saves next to the storyboard:
when a step begins, when something is clicked, every keystroke. Changing the
sound therefore never needs a new recording.
"""
from __future__ import annotations

import math
import wave
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

RATE = 48_000
#: Beats per minute the tempo stays close to.
TEMPO = 104.0
#: The effects carry the clip, the music only lies under them. In the first
#: sample both were equally loud, and that was too much music (Tim, 27.12.2026);
#: 0.45 was still a little loud (28.12.), so the music got another 6 dB softer.
MUSIC_LEVEL = 0.225
EFFECTS_LEVEL = 1.35
#: Lifts the whole track. Left alone when the music got softer, so that the
#: effects keep their loudness; the clips now measure about −23 LUFS.
MASTER = 1.7

C4 = 261.626
#: Two four-bar phrases in C major: (bass, chord) in semitones above C4.
PHRASE_A = [(-12, (4, 7, 11, 14)), (-15, (0, 4, 7, 12)), (-19, (0, 5, 9, 16)), (-17, (2, 5, 9, 14))]
PHRASE_B = [(-20, (2, 7, 11, 14)), (-15, (0, 4, 7, 12)), (-22, (0, 5, 9, 14)), (-17, (2, 7, 11, 17))]
FINAL = (-12, (0, 4, 7, 9, 14))
#: The motif of the Instagram films (E, G, C), so that both sound related.
MOTIF = (16, 19, 24)


def hertz(halbton: float) -> float:
    return C4 * 2 ** (halbton / 12)


def times(seconds: float) -> np.ndarray:
    return np.arange(max(1, round(seconds * RATE))) / RATE


def band(signal: np.ndarray, low: float, high: float) -> np.ndarray:
    """Soft band filter in the frequency domain."""
    f = np.fft.rfftfreq(len(signal), 1 / RATE)
    gain = 1 / np.sqrt(1 + (f / high) ** 6)
    if low > 0:
        gain *= 1 - 1 / np.sqrt(1 + (f / low) ** 6)
    return np.fft.irfft(np.fft.rfft(signal) * gain, len(signal))


# -- Instruments ------------------------------------------------------------

def marimba(hz: float, seconds: float = 0.9) -> np.ndarray:
    t = times(seconds)
    decay = 0.30 * (440 / hz) ** 0.35
    tone = np.sin(2 * np.pi * hz * t) * np.exp(-t / decay)
    tone += 0.22 * np.sin(2 * np.pi * 3.93 * hz * t) * np.exp(-t / (decay * 0.28))
    tone += 0.05 * np.sin(2 * np.pi * 9.2 * hz * t) * np.exp(-t / 0.018)
    return tone * (1 - np.exp(-t / 0.0016))


def piano(hz: float, seconds: float) -> np.ndarray:
    """Soft electric piano: two operators, the brightness fades faster than the tone."""
    t = times(seconds + 0.35)
    index = 1.1 * np.exp(-t / 0.35) + 0.12
    tone = np.sin(2 * np.pi * hz * t + index * np.sin(2 * np.pi * hz * t))
    tone += 0.10 * np.sin(2 * np.pi * 2 * hz * t + 0.4) * np.exp(-t / 0.5)
    env = (1 - np.exp(-t / 0.006)) * np.exp(-t / 1.5)
    env *= np.clip((seconds + 0.35 - t) / 0.35, 0, 1) ** 1.5
    return tone * env


def bass(hz: float, seconds: float) -> np.ndarray:
    t = times(seconds + 0.08)
    tone = np.sin(2 * np.pi * hz * t) + 0.32 * np.sin(4 * np.pi * hz * t) * np.exp(-t / 0.22)
    tone += 0.10 * np.sin(6 * np.pi * hz * t) * np.exp(-t / 0.08)
    return tone * (1 - np.exp(-t / 0.007)) * np.exp(-t / 0.75) * np.clip((seconds + 0.08 - t) / 0.08, 0, 1)


def pad(hz: float, seconds: float, rng: np.random.Generator) -> np.ndarray:
    t = times(seconds + 0.9)
    tone = np.zeros(len(t))
    for detune in (-0.0024, 0.0, 0.0027):
        phase = rng.uniform(0, 2 * np.pi)
        for k in range(1, 5):
            tone += np.sin(2 * np.pi * hz * (1 + detune) * k * t + phase * k) / k ** 1.9
    env = np.clip(t / 0.5, 0, 1) ** 1.4 * np.clip((seconds + 0.9 - t) / 0.9, 0, 1) ** 1.4
    return tone * env / 3


def kick() -> np.ndarray:
    t = times(0.22)
    phase = 2 * np.pi * np.cumsum(52 + 70 * np.exp(-t / 0.022)) / RATE
    return np.sin(phase) * np.exp(-t / 0.075) * (1 - np.exp(-t / 0.002))


def shaker(rng: np.random.Generator, seconds: float = 0.07) -> np.ndarray:
    t = times(seconds)
    env = np.clip(t / 0.012, 0, 1) * np.exp(-t / 0.024)
    return band(rng.normal(0, 1, len(t)), 5200, 11_000) * env


def snap(rng: np.random.Generator) -> np.ndarray:
    t = times(0.16)
    noise = band(rng.normal(0, 1, len(t)), 1100, 3600)
    env = np.exp(-t / 0.030) + 0.7 * np.exp(-np.abs(t - 0.011) / 0.004)
    return noise * env


# -- Sound effects ----------------------------------------------------------

def click(rng: np.random.Generator) -> np.ndarray:
    """A mouse button: down, and a little later and softer up."""
    def tick(hz: float) -> np.ndarray:
        t = times(0.045)
        body = np.sin(2 * np.pi * hz * t) * np.exp(-t / 0.008) * (1 - np.exp(-t / 0.0012))
        return body + 0.35 * band(rng.normal(0, 1, len(t)), 900, 3400) * np.exp(-t / 0.005)
    out = np.zeros(round(0.14 * RATE))
    down, up = tick(880), 0.5 * tick(1170)
    out[:len(down)] += down
    start = round(0.075 * RATE)
    out[start:start + len(up)] += up
    return out


def key(rng: np.random.Generator) -> np.ndarray:
    t = times(0.05)
    hz = rng.uniform(280, 420)
    tone = 0.8 * np.sin(2 * np.pi * hz * t) * np.exp(-t / 0.009)
    return tone + 0.7 * band(rng.normal(0, 1, len(t)), 900, 3600) * np.exp(-t / 0.005)


def whoosh(rng: np.random.Generator, seconds: float = 0.55, rising: bool = True) -> np.ndarray:
    """Air: noise whose colour moves, assembled from overlapping grains."""
    n = round(seconds * RATE)
    noise = rng.normal(0, 1, n)
    out = np.zeros(n)
    steps = 12
    u = np.linspace(0, 1, n)
    for i in range(steps):
        mitte = i / (steps - 1)
        hz = 420 * (5.5 ** (mitte if rising else 1 - mitte))
        weight = np.clip(1 - np.abs(u - mitte) * (steps - 1), 0, 1)
        out += band(noise, hz * 0.6, hz * 1.7) * weight
    return out * np.sin(np.pi * u ** 0.8) ** 2


def bloom(chord: tuple[float, ...]) -> np.ndarray:
    """The magnifier opens: the notes of the chord, quickly one after another."""
    out = np.zeros(round(1.1 * RATE))
    for i, hz in enumerate(chord):
        note = marimba(hz, 0.8) * (0.7 + 0.1 * i)
        start = round(i * 0.045 * RATE)
        out[start:start + len(note)] += note
    return out


def chirp(notes: list[tuple[float, float, float]]) -> np.ndarray:
    """Lotti says something short: (start, from Hz, to Hz) per syllable."""
    out = np.zeros(round((notes[-1][0] + 0.25) * RATE))
    for start, f0, f1 in notes:
        n = round(0.12 * RATE)
        t, u = np.arange(n) / RATE, np.linspace(0, 1, n)
        f = f0 + (f1 - f0) * (3 * u * u - 2 * u ** 3)
        f *= 1 + 0.008 * np.sin(2 * np.pi * 17 * t)
        phase = 2 * np.pi * np.cumsum(f) / RATE
        tone = np.sin(phase + 0.12 * np.sin(phase * 0.51)) + 0.13 * np.sin(2 * phase + 0.3)
        a = round(start * RATE)
        out[a:a + n] += tone * np.sin(np.pi * u) ** 1.8
    return out


# -- Mix --------------------------------------------------------------------

@dataclass
class Track:
    seconds: float
    dry: np.ndarray = field(init=False)
    wet: np.ndarray = field(init=False)

    def __post_init__(self) -> None:
        n = round(self.seconds * RATE)
        self.dry = np.zeros((n, 2))
        self.wet = np.zeros((n, 2))

    def add(self, sound: np.ndarray, at: float, gain: float, pan: float = 0.0, room: float = 0.0) -> None:
        start = round(at * RATE)
        if start < 0:
            sound, start = sound[-start:], 0
        count = min(len(sound), len(self.dry) - start)
        if count <= 0:
            return
        stereo = np.stack([sound[:count] * math.cos((pan + 1) * math.pi / 4),
                           sound[:count] * math.sin((pan + 1) * math.pi / 4)], axis=1) * gain * math.sqrt(2)
        self.dry[start:start + count] += stereo
        if room:
            self.wet[start:start + count] += stereo * room

    def render(self, rng: np.random.Generator) -> np.ndarray:
        """Dry signal plus a small wooden room."""
        t = times(1.3)
        out = self.dry.copy()
        n = len(out) + len(t)
        for side in (0, 1):
            impulse = band(rng.normal(0, 1, len(t)), 250, 4200) * np.exp(-t / 0.28) * np.clip(t / 0.012, 0, 1)
            impulse /= math.sqrt(float(np.sum(impulse ** 2)))
            tail = np.fft.irfft(np.fft.rfft(self.wet[:, side], n) * np.fft.rfft(impulse, n), n)
            out[:, side] += tail[:len(out)]
        return out


@dataclass(frozen=True)
class Bars:
    """The grid: bar 0 is the intro, then ``count`` bars up to the last chord."""
    intro: float
    count: int
    length: float

    @classmethod
    def fit(cls, intro: float, end: float) -> Bars:
        count = max(4, round((end - intro) / (240 / TEMPO)))
        return cls(intro, count, (end - intro) / count)

    def at(self, bar: int, beat: float = 0.0) -> float:
        return self.intro + (bar + beat / 4) * self.length

    def chord(self, bar: int) -> tuple[int, tuple[int, ...]]:
        if bar >= self.count:
            return FINAL
        if bar < 0:
            return PHRASE_A[0]
        return (PHRASE_A if (bar // 4) % 2 == 0 else PHRASE_B)[bar % 4]

    def chord_at(self, t: float) -> tuple[int, tuple[int, ...]]:
        return self.chord(math.floor((t - self.intro) / self.length + 1e-6))


def music(timeline: dict, rng: np.random.Generator) -> np.ndarray:
    bars = Bars.fit(timeline["intro"], timeline["outro"] + 0.25)
    beat = bars.length / 4
    track = Track(timeline["duration"])
    human = lambda: float(rng.normal(0, 0.004))  # noqa: E731

    # Opener: a run up the dominant, which the title answers.
    opener = timeline.get("opener", 0.0)
    if opener:
        root, chord = PHRASE_B[3]
        for note in chord:
            track.add(pad(hertz(note - 12), opener, rng), 0.0, 0.026, room=0.5)
        for i, note in enumerate(chord):
            track.add(marimba(hertz(note + 12), 0.9), 0.06 + i * (opener - 0.1) / len(chord), 0.10 + 0.012 * i,
                      pan=0.2 - 0.1 * i, room=0.5)
        track.add(bass(hertz(root), opener * 0.8), 0.06, 0.08)
    # Intro: the motif over a chord that opens.
    for hz in PHRASE_A[0][1]:
        track.add(pad(hertz(hz - 12), bars.intro - opener, rng), opener + 0.05, 0.030, room=0.5)
    for i, note in enumerate(MOTIF):
        track.add(marimba(hertz(note), 1.4), opener + 0.32 + i * beat / 2, 0.16, pan=-0.15 + 0.15 * i, room=0.6)

    pattern = [0, 2, 1, 3, 2, 1, 3, 2]      # which chord note on which eighth
    for bar in range(bars.count):
        root, chord = bars.chord(bar)
        first, last = bar == 0, bar == bars.count - 1
        for note in chord:
            track.add(pad(hertz(note - 12), bars.length, rng), bars.at(bar), 0.017, room=0.4)
        # Piano: the chord on one, answered on the „and“ of two.
        for i, note in enumerate(chord):
            track.add(piano(hertz(note), beat * 1.3), bars.at(bar) + i * 0.007 + human(), 0.046, pan=0.25, room=0.35)
            if not last:
                track.add(piano(hertz(note), beat * 0.7), bars.at(bar, 2.58) + i * 0.005 + human(), 0.026,
                          pan=0.25, room=0.35)
        for at, length, gain in ((0, 1.4, 0.105), (2, 0.8, 0.080), (3.55, 0.4, 0.060)):
            track.add(bass(hertz(root if at < 3 else root + 7), beat * length), bars.at(bar, at), gain)
        for eighth, index in enumerate(pattern):
            if (first and eighth % 2) or (eighth in (3, 6) and bar % 2):
                continue
            swing = 0.08 if eighth % 2 else 0.0
            accent = 1.0 if eighth % 4 == 0 else 0.72
            track.add(marimba(hertz(chord[index] + 12)), bars.at(bar, eighth / 2 + swing) + human(),
                      0.095 * accent * float(rng.uniform(0.85, 1.1)), pan=-0.3 + 0.08 * index, room=0.45)
        if bar % 4 == 3 and not last:       # the motif answers at the end of a phrase
            for i, note in enumerate(MOTIF):
                track.add(marimba(hertz(note), 1.2), bars.at(bar, 2.5 + i / 2), 0.100, pan=0.1, room=0.7)
        if not first:
            for at in (0, 2):
                track.add(kick(), bars.at(bar, at), 0.13)
            for at in (1, 3):
                track.add(snap(rng), bars.at(bar, at) + human(), 0.075, pan=0.1, room=0.35)
        for eighth in range(8):
            swing = 0.08 if eighth % 2 else 0.0
            track.add(shaker(rng), bars.at(bar, eighth / 2 + swing) + human(),
                      0.075 if eighth % 2 else 0.042, pan=-0.35, room=0.1)

    # The last chord rings out under „So findest du es“.
    end = bars.at(bars.count)
    rest = timeline["duration"] - end
    for i, note in enumerate(FINAL[1]):
        track.add(piano(hertz(note), rest), end + i * 0.03, 0.055, pan=0.2, room=0.6)
        track.add(pad(hertz(note - 12), max(0.4, rest - 0.9), rng), end, 0.022, room=0.5)
    track.add(bass(hertz(FINAL[0]), rest), end, 0.12)
    track.add(kick(), end, 0.12)
    for i, note in enumerate(MOTIF):
        track.add(marimba(hertz(note), 1.6), end + i * beat / 2, 0.13, pan=-0.1 + 0.1 * i, room=0.7)
    return track.render(rng)


def effects(timeline: dict, rng: np.random.Generator) -> np.ndarray:
    bars = Bars.fit(timeline["intro"], timeline["outro"] + 0.25)
    track = Track(timeline["duration"])
    # Lotti says hello, and goodbye at the end.
    opener = timeline.get("opener", 0.0)
    if opener:                              # the first picture leaves for the title
        track.add(whoosh(rng, 0.55, rising=False), opener - 0.25, 0.110, room=0.2)
    track.add(chirp([(0.0, 700, 930), (0.15, 880, 1180), (0.32, 1050, 860)]), opener + 0.10, 0.075, pan=-0.35, room=0.3)
    track.add(chirp([(0.0, 820, 1060), (0.16, 980, 1240)]), timeline["outro"] + 1.55, 0.065, pan=-0.3, room=0.3)
    # The window comes in, and goes.
    track.add(whoosh(rng, 0.7), timeline["intro"] - 0.6, 0.120, room=0.2)
    track.add(whoosh(rng, 0.6, rising=False), timeline["outro"] - 0.05, 0.100, room=0.2)
    for i, t in enumerate(timeline["steps"]):
        chord = bars.chord_at(t)[1]
        track.add(marimba(hertz(chord[i % 2] + 24), 0.7), t, 0.090, pan=0.0, room=0.5)
    for t in timeline["taps"]:
        track.add(click(rng), t - 0.02, 0.36)
    # A click may report its new address twice within a blink.
    for t in [t for i, t in enumerate(timeline["pages"]) if i == 0 or t - timeline["pages"][i - 1] > 0.3]:
        track.add(whoosh(rng, 0.38), t - 0.06, 0.150, room=0.15)
    for t in timeline["keys"]:
        track.add(key(rng), t, 0.135 * float(rng.uniform(0.75, 1.1)), pan=float(rng.uniform(-0.1, 0.1)))
    for t in timeline["lupen"]:
        track.add(bloom(tuple(hertz(n + 12) for n in bars.chord_at(t)[1])), t, 0.050, pan=0.15, room=0.6)
    return track.render(rng)


def duck(bed: np.ndarray, front: np.ndarray, depth: float = 0.55) -> np.ndarray:
    """The music steps back while a sound effect plays."""
    level = np.abs(front).max(axis=1)
    block = RATE // 100
    n = math.ceil(len(level) / block)
    peaks = np.pad(level, (0, n * block - len(level))).reshape(n, block).max(axis=1)
    held = np.zeros(n)
    value = 0.0
    for i, p in enumerate(peaks):
        value = max(float(p), value * 0.94)
        held[i] = value
    gain = 1 - depth * np.clip(held / 0.12, 0, 1)
    curve = np.interp(np.arange(len(level)), np.arange(n) * block + block / 2, gain)
    return bed * curve[:, None]


def soundtrack(timeline: dict, seed: int = 4) -> np.ndarray:
    """The finished track as float stereo, peak below −2 dBFS."""
    rng = np.random.default_rng(seed)
    front = effects(timeline, rng) * EFFECTS_LEVEL
    mix = duck(music(timeline, rng) * MUSIC_LEVEL, front) + front
    n = len(mix)
    t = np.arange(n) / RATE
    mix *= (np.clip(t / 0.02, 0, 1) * np.clip((n / RATE - t) / 0.5, 0, 1))[:, None]
    mix = np.tanh(mix * MASTER * 1.1) / 1.1
    return mix * min(1.0, 0.79 / float(np.abs(mix).max()))


def write_wav(path: Path, sound: np.ndarray) -> None:
    with wave.open(str(path), "wb") as datei:
        datei.setnchannels(2)
        datei.setsampwidth(2)
        datei.setframerate(RATE)
        datei.writeframes((np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())
