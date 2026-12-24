#!/usr/bin/env python3
"""Who spoke when: ``council/live_floor.py`` against hand labels. No model, no cost.

    python eval/run_live_speakers.py [--ksinr 4715] [--transcripts data/transkripte]

Replays the stored transcripts (``data/transkripte``, written by the recorder on
prod, not part of the repo) and compares the name at every second of a labelled
speech (``eval/cases_live_speakers.json``) with the hand label:

- **live** — the name known at that moment, as the live card shows it;
- **later** — the name after the chair's thanks, as stored claims carry it.

``wrong`` is the number that matters: it puts words into somebody's mouth.
Speeches of residents and of members the transcript does not name count under
``unnamed people``; any name there is wrong.

Baseline of 22.12.2026, the live card as it was logged on prod (right / wrong / none):
21.12. 59 / 11 / 30 %, 30.11. 52 / 11 / 37 %, 02.11. 48 / 7 / 46 %. The rules were written
against the first two; 02.11. was labelled before it was run and scored 74 / 8 / 18 % on the
first try, before its mistakes were fixed too. The next session is the next honest test.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from council import live_floor  # noqa: E402
from council.store import CouncilStore  # noqa: E402

CASES = ROOT / "eval" / "cases_live_speakers.json"
LINE_RE = re.compile(r"\[(\d\d:\d\d:\d\d)\] (.*)")


def seconds(clock: str) -> int:
    h, m, s = (int(x) for x in clock.split(":"))
    return h * 3600 + m * 60 + s


def read(path: Path) -> list[tuple[float, str]]:
    found = (LINE_RE.match(line) for line in path.read_text(encoding="utf-8").splitlines())
    return [(float(seconds(m[1])), m[2]) for m in found if m]


def score(turns: list[list[str]], segments: list[tuple[float, str]], names: list[str | None]) -> dict:
    total: collections.Counter[str] = collections.Counter()
    unnamed: collections.Counter[str] = collections.Counter()
    misses: list[tuple[str, str, dict]] = []
    for start, end, label in turns:
        a, b = seconds(start), seconds(end)
        missed: collections.Counter[str] = collections.Counter()
        for i, (t, _) in enumerate(segments):
            if not a <= t < b:
                continue
            until = segments[i + 1][0] if i + 1 < len(segments) else t + 5
            span, name = int(min(until, b) - t), names[i]
            if label in ("guest", "other"):
                unnamed["named" if name else "none"] += span
                ok = name is None
            else:
                kind = "none" if name is None else "right" if name == label else "wrong"
                total[kind] += span
                ok = kind == "right"
            if not ok:
                missed[name or "–"] += span
        if missed:
            misses.append((start, label, dict(missed)))
    return {"seconds": dict(total), "unnamed_people": dict(unnamed), "misses": misses}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ksinr", help="only this session")
    ap.add_argument("--db", type=Path, default=ROOT / "data" / "council.sqlite")
    ap.add_argument("--transcripts", type=Path, default=ROOT / "data" / "transkripte")
    ap.add_argument("--roster-of", type=int, help="take the directory valid for this session instead")
    ap.add_argument("--by-hand", type=float, metavar="SECONDS",
                    help="somebody watching corrects every wrong or missing name this long after the speech began")
    args = ap.parse_args()

    sessions = json.loads(CASES.read_text(encoding="utf-8"))["sessions"]
    store = CouncilStore(args.db, einmal=True)
    try:
        for ksinr, case in sessions.items():
            if args.ksinr and ksinr != args.ksinr:
                continue
            path = args.transcripts / case["transcript"]
            if not path.exists():
                print(f"{ksinr}: {path} missing — copy it from prod (data/transkripte)")
                continue
            # The first sessions of the term had no list of their own; the newest one fits all three.
            rows = store.council_roster_before(args.roster_of or 4715)
            floor = live_floor.ChairFloor(live_floor.directory(store, rows))
            segments = read(path)
            live: list[str | None] = []
            people = {p.name: p for p in floor.people}
            due = [(seconds(a) + args.by_hand, seconds(b), label) for a, b, label in case["turns"]
                   if label != "other"] if args.by_hand is not None else []
            by_hand = 0
            for segment in segments:
                while due and due[0][0] <= segment[0]:
                    at, end, label = due.pop(0)
                    wanted = people.get(label)
                    if at < end and floor.current.speaker != (wanted and wanted.name):
                        floor.set_by_hand(at, "member" if wanted else "guest", wanted)
                        by_hand += 1
                floor.feed([segment])
                live.append(floor.current.speaker)
            later = [floor.at(t).speaker for t, _ in segments]
            for mode, names in (("live", live), ("later", later)):
                res = score(case["turns"], segments, names)
                n = sum(res["seconds"].values()) or 1
                share = {k: f"{100 * res['seconds'].get(k, 0) / n:.1f} %" for k in ("right", "wrong", "none")}
                print(f"{ksinr} {mode:5} {share}  unnamed people: {res['unnamed_people']}")
                if mode == "live":
                    for start, label, missed in res["misses"]:
                        print(f"      {start} {label}: {missed}")
            print(f"      {floor.stats}" + (f", {by_hand} set by hand" if args.by_hand is not None else ""))
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
