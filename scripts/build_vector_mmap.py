#!/usr/bin/env python3
"""Materialize shared read-only FP32 mmap vector snapshots from ``council.sqlite``.

Writes immutable, content-addressed files (``<channel>.<gen>.f32``,
``<channel>.<gen>.meta.json``, and ``<channel>.<gen>.idx.i32`` for chunk
channels) to ``VECTOR_MMAP_DIR`` (or ``--out``) and records the deterministic
generation token in ``council_vector_generations``.

Usage::

    python scripts/build_vector_mmap.py
    python scripts/build_vector_mmap.py --db data/council.sqlite --out /var/lib/ratslotse/vectors
    python scripts/build_vector_mmap.py --channels decisions,vorlagen
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from council import vector_mmap  # noqa: E402

DEFAULT_DB = Path(os.environ.get("COUNCIL_DB") or ROOT / "data" / "council.sqlite")


def _parse_channels(raw: str | None) -> tuple[str, ...] | None:
    if not raw or not raw.strip():
        return None
    parts = tuple(p.strip() for p in raw.split(",") if p.strip())
    unknown = [p for p in parts if p not in vector_mmap.CHANNELS]
    if unknown:
        raise SystemExit(
            f"Unbekannte Kanäle: {', '.join(unknown)} "
            f"(erlaubt: {', '.join(vector_mmap.CHANNELS)})"
        )
    return parts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB,
        help="Pfad zu council.sqlite (Standard: COUNCIL_DB oder data/council.sqlite)",
    )
    ap.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Zielverzeichnis für die mmap-Dateien (Standard: VECTOR_MMAP_DIR)",
    )
    ap.add_argument(
        "--channels",
        default=None,
        help=f"Kommagetrennte Teilmenge der Kanäle ({','.join(vector_mmap.CHANNELS)})",
    )
    ap.add_argument(
        "--keep",
        type=int,
        default=2,
        help="So viele Generationen je Kanal behalten (Standard: 2)",
    )
    args = ap.parse_args(argv)

    out_dir = args.out or vector_mmap.configured_dir()
    if out_dir is None:
        print(
            "Fehler: Zielverzeichnis fehlt (--out oder VECTOR_MMAP_DIR setzen).",
            file=sys.stderr,
        )
        return 2

    channels = _parse_channels(args.channels)
    results = vector_mmap.build_all(
        args.db,
        out_dir,
        channels=channels,
        keep_generations=args.keep,
    )
    total_bytes = 0
    for r in results:
        b = int(r["bytes"])
        total_bytes += b
        mb = b / (1024 * 1024)
        status = "skipped" if r["skipped"] else "written"
        print(
            f"{r['channel']:14s} rows={r['rows']:7d} dim={r['dim']:4d} "
            f"bytes={b:10d} ({mb:6.2f} MiB) gen={r['generation']} [{status}]",
            flush=True,
        )
    print(
        f"Gesamt: {len(results)} Kanäle, {total_bytes / (1024 * 1024):.2f} MiB in {out_dir}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
