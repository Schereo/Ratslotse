#!/usr/bin/env python3
"""Save and restore file AND directory mtimes keyed by SHA-256 for CI incremental builds.

Git checkouts assign fresh modification times to every tracked file and folder,
which forces SwiftPM and Xcode (especially ``actool`` on ``Assets.xcassets``) to
recompile unchanged inputs even when build artifacts are restored from cache.
Storing ``{"files": {rel: [sha256, mtime_ns]}, "dirs": {rel: [tree_sha256, mtime_ns]}}``
inside the cached directory lets the next CI run restore mtimes ONLY for files
and directories whose content tree is byte-identical, while modified inputs keep
their new checkout mtime.

Backwards-compatible with the legacy flat ``{rel: [sha256, mtime_ns]}`` manifest
format on ``restore``.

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


def _has_skipped_part(path: Path, base: Path) -> bool:
    try:
        rel_parts = path.relative_to(base).parts
    except ValueError:
        return True
    return any(part in SKIP_DIRS for part in rel_parts)


def save(manifest_path: Path, dirs: list[Path]) -> int:
    root = Path.cwd().resolve()
    manifest_resolved = manifest_path.resolve()
    files: dict[str, list[str | int]] = {}
    dirs_map: dict[str, list[str | int]] = {}

    for base in dirs:
        base_resolved = base.resolve()
        if not base_resolved.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base_resolved, topdown=False):
            cur = Path(dirpath)
            if _has_skipped_part(cur, base_resolved):
                continue
            try:
                cur_rel = cur.relative_to(root).as_posix()
            except ValueError:
                continue

            entries: list[str] = []
            for name in sorted(filenames):
                file_path = cur / name
                if file_path.resolve() == manifest_resolved:
                    continue
                if file_path.is_symlink() or not file_path.is_file():
                    continue
                rel = f"{cur_rel}/{name}" if cur_rel != "." else name
                digest = _sha256(file_path)
                st = file_path.stat()
                files[rel] = [digest, st.st_mtime_ns]
                entries.append(f"F:{name}:{digest}\n")

            for dname in sorted(dirnames):
                if dname in SKIP_DIRS:
                    continue
                sub = cur / dname
                if sub.is_symlink() or not sub.is_dir():
                    continue
                sub_rel = f"{cur_rel}/{dname}" if cur_rel != "." else dname
                sub_entry = dirs_map.get(sub_rel)
                if sub_entry is not None:
                    entries.append(f"D:{dname}:{sub_entry[0]}\n")

            tree_hash = hashlib.sha256("".join(entries).encode("utf-8")).hexdigest()
            dirs_map[cur_rel] = [tree_hash, cur.stat().st_mtime_ns]

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps({"files": files, "dirs": dirs_map}, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"mtimes gespeichert: {len(files)} Dateien, {len(dirs_map)} Ordner -> {manifest_path}")
    return 0


def restore(manifest_path: Path) -> int:
    if not manifest_path.is_file():
        print(f"Kein mtime-Manifest unter {manifest_path} — übersprungen.")
        return 0
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and isinstance(raw.get("files"), dict):
        saved_files: dict[str, list[str | int]] = raw["files"]
        saved_dirs: dict[str, list[str | int]] = raw.get("dirs", {})
    else:
        saved_files = raw
        saved_dirs = {}

    restored_files = 0
    changed_files = 0
    missing_files = 0
    live_file_sha: dict[str, str] = {}

    for rel, pair in saved_files.items():
        expected_sha, mtime_ns = str(pair[0]), int(pair[1])
        target = Path(rel)
        if target.is_symlink() or not target.is_file():
            missing_files += 1
            continue
        actual_sha = _sha256(target)
        live_file_sha[rel] = actual_sha
        if actual_sha == expected_sha:
            os.utime(target, ns=(mtime_ns, mtime_ns))
            restored_files += 1
        else:
            changed_files += 1

    restored_dirs = 0
    changed_dirs = 0
    missing_dirs = 0
    live_dir_sha: dict[str, str] = {}

    if saved_dirs:
        for rel in sorted(saved_dirs, key=lambda r: (r.count("/"), r), reverse=True):
            pair = saved_dirs[rel]
            expected_hash, mtime_ns = str(pair[0]), int(pair[1])
            target = Path(rel)
            if target.is_symlink() or not target.is_dir():
                missing_dirs += 1
                continue

            entries: list[str] = []
            try:
                children = sorted(os.scandir(target), key=lambda e: e.name)
            except OSError:
                changed_dirs += 1
                continue
            for entry in children:
                name = entry.name
                if entry.is_symlink():
                    continue
                child_rel = f"{rel}/{name}" if rel != "." else name
                if entry.is_file():
                    digest = live_file_sha.get(child_rel)
                    if digest is None:
                        digest = _sha256(Path(entry.path))
                        live_file_sha[child_rel] = digest
                    entries.append(f"F:{name}:{digest}\n")
                elif entry.is_dir():
                    if name in SKIP_DIRS:
                        continue
                    sub_hash = live_dir_sha.get(child_rel)
                    if sub_hash is not None:
                        entries.append(f"D:{name}:{sub_hash}\n")
                    else:
                        # Unknown new subdirectory -> force hash mismatch.
                        entries.append(f"D:{name}:UNKNOWN\n")

            actual_hash = hashlib.sha256("".join(entries).encode("utf-8")).hexdigest()
            live_dir_sha[rel] = actual_hash
            if actual_hash == expected_hash:
                os.utime(target, ns=(mtime_ns, mtime_ns))
                restored_dirs += 1
            else:
                changed_dirs += 1

    if saved_dirs:
        print(
            f"mtimes wiederhergestellt: {restored_files} Dateien unverändert ({changed_files} geändert, {missing_files} fehlend), "
            f"{restored_dirs} Ordner unverändert ({changed_dirs} geändert, {missing_dirs} fehlend)."
        )
    else:
        print(
            f"mtimes wiederhergestellt: {restored_files} unverändert, {changed_files} geändert, {missing_files} fehlend."
        )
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
