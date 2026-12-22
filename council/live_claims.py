"""Live fact-checking watcher for council livestream recordings.

Runs as a decoupled background worker beside ``council.livetracker.LiveTracker``:
``on_window`` enqueues each transcript window without blocking or raising, and
a single daemon worker thread drains the queue using its own SQLite connection.

Pipeline per window (at least 40 chars of text with an active item):
    ``claim_check.gate`` (threshold 0.1; falls back to ``is_candidate`` on failure)
    → ``claim_check.detect`` → parallel ``claim_check.check`` (max 4 workers)
    → ``store.add_live_claim``.

Who said it comes from ``council.live_floor``: every claim remembers the passage
it was made in, and when the chair's thanks correct that turn, the stored claim
is renamed (``_rename``).
"""
from __future__ import annotations

import collections
import difflib
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from council import claim_check, item_brief, livetracker
from council.live_floor import Passage
from council.store import CouncilStore
from council.store_wortbeitraege import live_claim_quote_key
from kern import llm

log = logging.getLogger(__name__)

#: Default per-session USD cost cap for live fact checking.
MAX_USD = float(os.environ.get("COUNCIL_CLAIM_MAX_USD", "3"))
#: Minimum Decisions-API gate score to proceed to claim detection.
GATE_THRESHOLD = claim_check.GATE_DEFAULT_THRESHOLD
#: Minimum text length (characters) before a window is sent to the gate.
MIN_WINDOW_CHARS = claim_check.MIN_WINDOW_CHARS
#: Utterances before the window that detection sees to resolve "das" and "dort".
CONTEXT_UTTERANCES = 4
#: A sentence cut off at the end of a window goes on in the next, unless this much time passed.
CARRY_SECONDS = 30.0
#: Maximum queued windows before the oldest pending window is dropped.
MAX_QUEUE = 40
#: Minimum interval between full brief refreshes during a running session.
BRIEF_REFRESH_SECONDS = 600.0
#: Maximum concurrent ``claim_check.check`` calls per window.
CHECK_WORKERS = 4


def _norm_with_map(text: str) -> tuple[str, list[int]]:
    chars: list[str] = []
    positions: list[int] = []
    in_space = True
    for idx, ch in enumerate(text or ""):
        if ch.isspace():
            if not in_space:
                chars.append(" ")
                positions.append(idx)
                in_space = True
        else:
            chars.append(ch.lower())
            positions.append(idx)
            in_space = False
    if chars and chars[-1] == " ":
        chars.pop()
        positions.pop()
    return "".join(chars), positions


def _find_quote_offset(quote: str, window_text: str) -> int | None:
    """Return the character start offset of ``quote`` in ``window_text``, or ``None``."""
    needle, _ = _norm_with_map(quote)
    if not needle:
        return None
    hay, hay_map = _norm_with_map(window_text)
    if not hay:
        return None
    idx = hay.find(needle)
    if idx >= 0:
        return hay_map[idx]
    match = difflib.SequenceMatcher(None, hay, needle, autojunk=False).find_longest_match(
        0, len(hay), 0, len(needle)
    )
    if match.size >= 0.85 * len(needle):
        return hay_map[match.a]
    return None


def locate(quote: str, passages: list[Passage]) -> tuple[Passage, int] | None:
    """The passage a quote begins in, and the offset inside it.

    Without a hit the window decides only if one turn covers all of it — a quote
    that cannot be placed must not be given to whoever happened to speak last.
    """
    if not passages:
        return None
    joined, starts = "", []
    for p in passages:
        starts.append(len(joined))
        joined += p.text + "\n"
    found = _find_quote_offset(quote, joined)
    if found is None:
        turns = {id(turn) for p in passages for _, turn in p.turns}
        return (passages[0], 0) if len(turns) == 1 else None
    i = max(i for i, start in enumerate(starts) if start <= found)
    return passages[i], found - starts[i]


def _from_chair(places: list[tuple[Passage, int]]) -> bool:
    """Whether all these places fall into the chair's own words: titles read aloud,
    votes counted, breaks announced. Measured on three sessions: of 327,000 characters
    of speeches three greeting lines were taken for the chair's."""
    turns = [p.turn_at(offset) for p, offset in places]
    return bool(turns) and all(t is not None and t.kind == "chair" for t in turns)


@dataclass
class _Named:
    """A stored claim and the place its speaker is read from."""

    claim_id: int
    passage: Passage
    offset: int
    speaker: str | None


class ClaimWatch:
    """Background live fact-check worker for a single council session."""

    def __init__(
        self,
        store_path: str | Path,
        ksinr: int,
        *,
        max_usd: float = MAX_USD,
        gate_threshold: float = GATE_THRESHOLD,
        gate_model: str | None = None,
        detect_model: str | None = None,
        check_model: str | None = None,
        check_effort: str | None = None,
        confirm_model: str | None = None,
        confirm_effort: str | None = None,
        max_queue: int = MAX_QUEUE,
        dry: bool = False,
        started_at: datetime | None = None,
    ) -> None:
        self._store_path = Path(store_path)
        self.ksinr = int(ksinr)
        self._max_usd = float(max_usd)
        self._gate_threshold = float(gate_threshold)
        self._max_queue = int(max_queue)
        self._gate_model = gate_model or claim_check.GATE_MODEL
        self._detect_model = detect_model or claim_check.DETECT_MODEL
        self._check_model = check_model or claim_check.CHECK_MODEL
        self._check_effort = (
            claim_check.CHECK_EFFORT if check_effort is None else check_effort
        )
        self._confirm_model = confirm_model or claim_check.CONFIRM_MODEL
        self._confirm_effort = (
            claim_check.CONFIRM_EFFORT if confirm_effort is None else confirm_effort
        )
        self._dry = bool(dry)
        #: Moment of second 0; every claim gets the clock time it was said at.
        self._started_at = started_at or datetime.now().astimezone()
        #: What earlier starts of the recorder have already spent and counted.
        self._before: dict[str, Any] = {"windows": 0, "errors": 0, "usd": 0.0}

        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._queue: collections.deque[dict[str, Any]] = collections.deque()
        self._tail: collections.deque[str] = collections.deque(maxlen=CONTEXT_UTTERANCES)
        self._closing = False
        self._cost_start = float(llm.session_cost().get("usd") or 0.0)
        self._cost_warned = False
        #: Claims whose speaker may still change: the chair's thanks name the
        #: person only after the speech (``council/live_floor.py``).
        self._named: list[_Named] = []
        #: Last utterance of the window before, if its sentence went on (worker thread only).
        self._carried: Passage | None = None
        #: Set to a dict to keep every full check result by claim id (replays only).
        self.results: dict[int, dict[str, Any]] | None = None

        self._stats: dict[str, Any] = {
            "windows": 0,
            "candidates": 0,
            "gate_dropped": 0,
            "detect_calls": 0,
            "claims": 0,
            "verdicts": {},
            "guards": {},
            "usd": 0.0,
            "errors": 0,
            "dropped_windows": 0,
            "renamed": 0,
            "chair": 0,
        }

        self._thread = threading.Thread(
            target=self._run,
            daemon=True,
            name=f"claim-watch-{self.ksinr}",
        )
        self._thread.start()

    @property
    def stats(self) -> dict[str, Any]:
        """Return a thread-safe snapshot of the watch counters."""
        with self._lock:
            return {
                **self._stats,
                "verdicts": dict(self._stats["verdicts"]),
                "guards": dict(self._stats["guards"]),
            }

    def on_window(
        self,
        t_from: float,
        t_to: float,
        passages: list[Passage],
        item_number: str | None,
    ) -> None:
        """Enqueue one transcript window for background checking. Never blocks or raises."""
        try:
            passages = [p for p in passages or [] if p.text.strip()]
            texts = [p.text.strip() for p in passages]
            with self._cond:
                if self._closing:
                    return
                context_before = "\n".join(self._tail)
                for line in texts:
                    self._tail.append(line)
                if self._max_queue > 0 and len(self._queue) >= self._max_queue:
                    self._queue.popleft()
                    self._stats["dropped_windows"] += 1
                self._queue.append({
                    "t_from": float(t_from),
                    "t_to": float(t_to),
                    "enqueued_at": time.monotonic(),
                    "passages": passages,
                    "context_before": context_before,
                    "item_number": item_number,
                })
                self._cond.notify()
        except Exception:  # noqa: BLE001 — never disturb live tracking or recording
            log.exception("Session %s: failed to enqueue window for live fact check", self.ksinr)
            with self._lock:
                self._stats["errors"] += 1

    def close(self, timeout: float = 30) -> None:
        """Signal shutdown and wait up to ``timeout`` seconds for pending windows to drain."""
        with self._cond:
            self._closing = True
            self._cond.notify_all()
        self._thread.join(max(0.0, float(timeout)))
        if self._thread.is_alive():
            log.warning(
                "Session %s: live fact check worker still running after %.0f s",
                self.ksinr,
                timeout,
            )

    # -------------------------------------------------------------- Worker

    def _next_window(self) -> dict[str, Any] | None:
        with self._cond:
            while not self._queue and not self._closing:
                self._cond.wait()
            if self._queue:
                return self._queue.popleft()
            return None

    def _inc(self, key: str, delta: int = 1) -> None:
        with self._lock:
            self._stats[key] = int(self._stats.get(key, 0)) + delta

    def _record_verdict(self, verdict: str, guard: str | None) -> None:
        with self._lock:
            self._stats["claims"] += 1
            verdicts = self._stats["verdicts"]
            verdicts[verdict] = verdicts.get(verdict, 0) + 1
            if guard:
                guards = self._stats["guards"]
                guards[guard] = guards.get(guard, 0) + 1

    def _spent_usd(self) -> float:
        spent = self._before["usd"] + max(
            0.0, float(llm.session_cost().get("usd") or 0.0) - self._cost_start)
        with self._lock:
            self._stats["usd"] = round(spent, 6)
        return spent

    def _cost_exceeded(self) -> bool:
        spent = self._spent_usd()
        if spent >= self._max_usd:
            if not self._cost_warned:
                self._cost_warned = True
                log.warning(
                    "Session %s: live fact check reached cost limit ($%.2f / $%.2f) — "
                    "stopping model calls",
                    self.ksinr,
                    spent,
                    self._max_usd,
                )
            return True
        return False

    def _run(self) -> None:
        store: CouncilStore | None = None
        briefs: dict[str, dict[str, Any]] = {}
        seen_keys: set[str] = set()
        missing_checked: set[str] = set()
        last_brief_build = 0.0

        try:
            store = CouncilStore(self._store_path, einmal=True)
            self._before = store.live_claim_run(self.ksinr) or self._before
            self._save_run(store)
            seen_keys = store.live_claim_quote_keys(self.ksinr)
            briefs = item_brief.build_session(store, self.ksinr)
            last_brief_build = time.monotonic()
        except Exception:  # noqa: BLE001 — keep draining even if startup init failed
            log.exception("Session %s: live fact check worker failed during startup", self.ksinr)
            self._inc("errors")

        try:
            while True:
                win = self._next_window()
                if win is None:
                    return
                try:
                    briefs, last_brief_build = self._process_window(
                        store,
                        win,
                        briefs,
                        last_brief_build,
                        seen_keys,
                        missing_checked,
                    )
                except Exception:  # noqa: BLE001 — never kill worker on a single window
                    log.exception(
                        "Session %s: live fact check error in window %.0f–%.0f s",
                        self.ksinr,
                        win.get("t_from", 0.0),
                        win.get("t_to", 0.0),
                    )
                    self._inc("errors")
                if store is not None:
                    self._save_run(store)
        finally:
            if store is not None:
                self._rename(store)
                self._save_run(store, finished=True)
                try:
                    store.close()
                except Exception:  # noqa: BLE001
                    log.exception("Session %s: failed to close ClaimWatch store", self.ksinr)

    def _save_run(self, store: CouncilStore, finished: bool = False) -> None:
        """Tell the page that the check is alive, and whether the cost cap stopped it."""
        try:
            stats = self.stats
            store.save_live_claim_run(
                self.ksinr,
                started_at=self._started_at.isoformat(timespec="seconds"),
                updated_at=datetime.now().astimezone().isoformat(timespec="seconds"),
                windows=self._before["windows"] + stats["windows"],
                errors=self._before["errors"] + stats["errors"],
                usd=round(self._spent_usd(), 4),
                capped=self._cost_warned,
                finished=finished,
            )
        except Exception:  # noqa: BLE001 — a status line, not the check itself
            log.exception("Session %s: state of the live fact check could not be stored", self.ksinr)

    def _refresh_briefs(
        self,
        store: CouncilStore | None,
        norm_item: str | None,
        briefs: dict[str, dict[str, Any]],
        last_brief_build: float,
        missing_checked: set[str],
    ) -> tuple[dict[str, dict[str, Any]], float]:
        if store is None:
            return briefs, last_brief_build
        now = time.monotonic()
        due_periodic = (now - last_brief_build) >= BRIEF_REFRESH_SECONDS
        missing_item = bool(norm_item) and norm_item not in briefs and norm_item not in missing_checked
        if due_periodic or missing_item:
            briefs = item_brief.build_session(store, self.ksinr)
            last_brief_build = now
            if due_periodic:
                missing_checked.clear()
            if norm_item and norm_item not in briefs:
                missing_checked.add(norm_item)
        return briefs, last_brief_build

    def _process_window(
        self,
        store: CouncilStore | None,
        win: dict[str, Any],
        briefs: dict[str, dict[str, Any]],
        last_brief_build: float,
        seen_keys: set[str],
        missing_checked: set[str],
    ) -> tuple[dict[str, dict[str, Any]], float]:
        self._inc("windows")
        passages: list[Passage] = win.get("passages") or []
        carried, self._carried = self._carried, None
        if carried and passages and passages[0].seconds - carried.seconds <= CARRY_SECONDS:
            passages = [carried, *passages]
        else:
            carried = None
        try:
            text = "\n".join(p.text.strip() for p in passages)
            norm_item = livetracker.norm_top(win.get("item_number"))
            if not norm_item or len(text) < MIN_WINDOW_CHARS:
                return briefs, last_brief_build
            if _from_chair([(p, offset) for p in passages for offset in (0, len(p.text))]):
                self._inc("chair")
                return briefs, last_brief_build
            self._inc("candidates")

            if self._dry:
                return briefs, last_brief_build
            if self._cost_exceeded():
                return briefs, last_brief_build

            briefs, last_brief_build = self._refresh_briefs(
                store, norm_item, briefs, last_brief_build, missing_checked
            )
            brief = briefs.get(norm_item)
            item_title = brief["title"] if brief else None

            t_enqueued = float(win.get("enqueued_at") or time.monotonic())
            gate_score = claim_check.gate(text, item_title=item_title, model=self._gate_model)
            self._spent_usd()
            if gate_score is None:
                # Fallback to the cheap keyword/number filter only when the gate failed.
                if not claim_check.is_candidate(text):
                    self._inc("gate_dropped")
                    return briefs, last_brief_build
            elif gate_score < self._gate_threshold:
                self._inc("gate_dropped")
                return briefs, last_brief_build

            if self._cost_exceeded():
                return briefs, last_brief_build

            cut_off: list[str] = []
            claims = claim_check.detect(
                text,
                context_before=str(win.get("context_before") or ""),
                item_title=item_title,
                model=self._detect_model,
                cut_off=cut_off,
            )
            # The recognition puts full stops where somebody breathes. A sentence
            # that goes on is read again together with its second half.
            if any(p and p[0] is passages[-1] for p in (locate(q, passages) for q in cut_off)):
                self._carried = passages[-1]
            self._inc("detect_calls")
            self._spent_usd()
            if not claims:
                return briefs, last_brief_build

            fresh_claims: list[dict[str, Any]] = []
            for claim in claims:
                qk = live_claim_quote_key(claim.get("quote"))
                if not qk or qk in seen_keys:
                    continue
                if carried and _find_quote_offset(claim["quote"], carried.text) is not None:
                    continue  # stood in the last window already, complete or not
                place = locate(claim["quote"], passages)
                if place and _from_chair([place]):
                    continue
                seen_keys.add(qk)
                fresh_claims.append(claim)
            if not fresh_claims:
                return briefs, last_brief_build
            if self._cost_exceeded():
                return briefs, last_brief_build

            def _check_one(
                claim: dict[str, Any],
                win_brief: dict[str, Any] | None = brief,
                win_t0: float = t_enqueued,
                win_text: str = text,
            ) -> tuple[dict[str, Any], dict[str, Any], int]:
                enriched = claim if claim.get("context") else {**claim, "context": win_text}
                res = claim_check.check(
                    enriched,
                    win_brief,
                    model=self._check_model,
                    confirm_model=self._confirm_model,
                    effort=self._check_effort,
                    confirm_effort=self._confirm_effort,
                )
                verdict_ms = round((time.monotonic() - win_t0) * 1000)
                return enriched, res, verdict_ms

            with ThreadPoolExecutor(max_workers=min(CHECK_WORKERS, len(fresh_claims))) as pool:
                # Whatever is ready first is stored first: a correction never waits
                # for a slower check from the same window.
                for fut in as_completed([pool.submit(_check_one, c) for c in fresh_claims]):
                    try:
                        claim, res, verdict_ms = fut.result()
                    except Exception:  # noqa: BLE001
                        log.exception(
                            "Session %s: live fact check failed on one claim in TOP %s",
                            self.ksinr,
                            norm_item,
                        )
                        self._inc("errors")
                        continue
                    place = locate(claim["quote"], passages)
                    turn = place[0].turn_at(place[1]) if place else None
                    speaker = turn.speaker if turn else None
                    at = float(place[0].seconds if place else win.get("t_from") or 0)
                    row = {
                        "at_seconds": int(at),
                        "said_at": (self._started_at + timedelta(seconds=at)).isoformat(timespec="seconds"),
                        "item_number": norm_item,
                        "speaker": speaker,
                        "party": turn.party if turn else None,
                        "quote": claim["quote"],
                        "statement": claim["statement"],
                        "kind": claim["kind"],
                        "verdict": res["verdict"],
                        "guard": res.get("guard"),
                        "note": res.get("note"),
                        "source": res.get("source"),
                        "verdict_ms": verdict_ms,
                        "model": res.get("model"),
                    }
                    if store is not None:
                        claim_id = store.add_live_claim(self.ksinr, row)
                        if claim_id is None:
                            continue
                        if self.results is not None:
                            self.results[claim_id] = res
                        if place and turn:
                            self._named.append(_Named(claim_id, *place, speaker))
                    self._record_verdict(str(res["verdict"]), res.get("guard"))

            self._spent_usd()
            return briefs, last_brief_build
        finally:
            if store is not None:
                self._rename(store)

    def _rename(self, store: CouncilStore) -> None:
        """Carry corrected names over to claims already stored."""
        try:
            for named in self._named:
                turn = named.passage.turn_at(named.offset)
                if turn is not None and turn.speaker != named.speaker:
                    store.set_live_claim_speaker(named.claim_id, turn.speaker, turn.party)
                    named.speaker = turn.speaker
                    self._inc("renamed")
        except Exception:  # noqa: BLE001 — a name is an addition to the check
            log.exception("Session %s: corrected speakers could not be stored", self.ksinr)
            self._inc("errors")
