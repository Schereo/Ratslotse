"""nginx compresses for the public entrance, never a stream (deploy/blaugruen/kompression.conf).

A compressing filter holds small pieces back until a block is full. On an
event stream that means Lotti's answer and the research progress arrive in
lumps or only at the end (FS-11), and no check before the merge notices it.
"""

import re
from pathlib import Path

_BLAUGRUEN = Path(__file__).resolve().parents[1] / "deploy" / "blaugruen"


def _typen(conf: str, direktive: str) -> set[str]:
    m = re.search(rf"^{direktive}\s+([^;]+);", conf, re.MULTILINE)
    assert m, f"{direktive} fehlt"
    return set(m.group(1).split())


def test_kein_stromformat_wird_komprimiert():
    conf = (_BLAUGRUEN / "kompression.conf").read_text(encoding="utf-8")
    for direktive in ("brotli_types", "gzip_types"):
        typen = _typen(conf, direktive)
        assert "text/event-stream" not in typen, (
            f"{direktive} in deploy/blaugruen/kompression.conf: text/event-stream wieder streichen")
        assert "*" not in typen, (
            f"{direktive} in deploy/blaugruen/kompression.conf: Typen einzeln nennen, ohne text/event-stream")
