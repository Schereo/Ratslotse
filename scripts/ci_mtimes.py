#!/usr/bin/env python3
"""Save and restore source file mtimes keyed by SHA-256 for CI incremental builds.

Git checkouts assign fresh modification times to every tracked file, which forces
SwiftPM and Xcode to recompile unchanged files even when build artifacts are
restored from cache. Storing ``{rel_path: [sha256_hex, st_mtime_ns]}`` inside
the cached directory lets the next CI run restore mtimes ONLY for files whose
content is byte-identical, while modified files keep their new checkout mtime.

Usage:
    python3 scripts/ci_mtimes.py save <manifest.json> <dir1> [dir2 ...]
    python3 scripts/ci_mtimes.py restore <manifest.json>
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

SKIP_DIRS = {".build", ".derivedData", ".git", "xcuserdata", "__pycache__"}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def save(manifest_path: Path, dirs: list[Path]) -> int:
    root = Path.cwd().resolve()
    manifest_resolved = manifest_path.resolve()
    entries: dict[str, list[str | int]] = {}
    for base in dirs:
        base_resolved = base.resolve()
        if not base_resolved.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base_resolved):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            cur = Path(dirpath)
            for name in sorted(filenames):
                file_path = cur / name
                if file_path.resolve() == manifest_resolved:
                    continue
                if file_path.is_symlink() or not file_path.is_file():
                    continue
                try:
                    rel = file_path.resolve().relative_to(root).as_posix()
                except ValueError:
                    continue
                st = file_path.stat()
                entries[rel] = [_sha256(file_path), st.st_mtime_ns]

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(entries, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"mtimes gespeichert: {len(entries)} Dateien -> {manifest_path}")
    return 0


def restore(manifest_path: Path) -> int:
    if not manifest_path.is_file():
        print(f"Kein mtime-Manifest unter {manifest_path} — übersprungen.")
        return 0
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    restored = 0
    changed = 0
    missing = 0
    for rel, pair in raw.items():
        expected_sha, mtime_ns = pair
        target = Path(rel)
        if target.is_symlink() or not target.is_file():
            missing += 1
            continue
        if _sha256(target) == expected_sha:
            os.utime(target, ns=(int(mtime_ns), int(mtime_ns)))
            restored += 1
        else:
            changed += 1
    print(f"mtimes wiederhergestellt: {restored} unverändert, {changed} geändert, {missing} fehlend.")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) >= 4 and argv[1] == "save":
        return save(Path(argv[2]), [Path(p) for p in argv[3:]])
    if len(argv) == 3 and argv[1] == "restore":
        return restore(Path(argv[2]))
    print(__doc__ or "", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
