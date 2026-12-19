"""Die Testsuite in Teile schneiden — für die CI (``pytest --shard i/n``).

**Warum.** Die Suite ist rechengebunden: rund 10.700 Tests, auf zehn Kernen
knapp eine Minute, auf den vier Kernen eines CI-Läufers deutlich länger. Kein
einzelner Test ist der Engpass, also hilft nur mehr Rechner — mehrere Läufer,
jeder mit einem gleich schweren Teil der DATEIEN.

**Ganze Dateien, nie einzelne Tests.** Modul-Fixtures und die Reihenfolge
innerhalb einer Datei bleiben damit, wie sie sind.

**Nach gemessener Dauer (LPT), mit CRC32-Fallback.** Alle vorhandenen
``tests/test_*.py`` werden deterministisch nach ``tests/pytest-durations.json``
(absteigend, dann Dateiname) auf den jeweils leichtesten Teil verteilt. Neue
Dateien ohne Eintrag erhalten den Median als Startgewicht, sodass sie nie
ausfallen. Synthetische Dateinamen (nur in Unit-Tests) fallen auf ``crc32``
zurück.

**Die Wächter laufen weiter ALLE.** Geschnitten wird die Menge der Dateien,
nicht nach „was hat sich geändert": Viele Tests hier lesen quer durchs Repo
(Frontend-Quelltext, Workflows, Doku) und hängen an keiner Python-Datei, die
ein Auswahl-Werkzeug sehen könnte.
"""
from __future__ import annotations

import functools
import json
import statistics
import zlib
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
DURATIONS_FILE = TESTS_DIR / "pytest-durations.json"


def parse_shard(spec: str) -> tuple[int, int]:
    """``"2/3"`` → ``(2, 3)``. Wirft bei allem, was kein Teil von n ist."""
    try:
        index, total = (int(part) for part in spec.split("/"))
    except ValueError:
        raise ValueError(f"--shard erwartet i/n, etwa 1/2 — nicht {spec!r}") from None
    if total < 1 or not 1 <= index <= total:
        raise ValueError(f"--shard {spec}: der Teil muss zwischen 1 und {total} liegen")
    return index, total


@functools.cache
def _weights() -> tuple[dict[str, float], float]:
    try:
        raw = json.loads(DURATIONS_FILE.read_text(encoding="utf-8")).get("seconds", {})
        weights = {str(k): float(v) for k, v in raw.items()}
    except (OSError, ValueError, TypeError):
        return {}, 0.2
    fallback = statistics.median(weights.values()) if weights else 0.2
    return weights, float(fallback)


@functools.cache
def _plan(total: int) -> dict[str, int]:
    weights, fallback = _weights()
    files = sorted(f"tests/{p.name}" for p in TESTS_DIR.glob("test_*.py"))
    loads = [0.0] * total
    mapping: dict[str, int] = {}
    for test_file in sorted(files, key=lambda f: (-weights.get(f, fallback), f)):
        idx = min(range(total), key=lambda i: (loads[i], i))
        mapping[test_file] = idx + 1
        loads[idx] += weights.get(test_file, fallback)
    return mapping


def shard_of(test_file: str, total: int) -> int:
    """Der Teil (ab 1), in dem diese Testdatei läuft.

    Deterministisch über alle Prozesse und Worker: Dateien auf der Platte
    kommen aus dem LPT-Plan, synthetische Namen fallen auf ``crc32`` zurück.
    """
    assigned = _plan(total).get(test_file)
    if assigned is not None:
        return assigned
    return zlib.crc32(test_file.encode("utf-8")) % total + 1
