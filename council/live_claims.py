"""Live fact-checking watcher for council livestream recordings.

Runs as a decoupled background worker beside ``council.livetracker.LiveTracker``:
``on_window`` enqueues each transcript window without blocking or raising, and
a single daemon worker thread drains the queue using its own SQLite connection.

Pipeline per window (at least 40 chars of text with an active item):
    ``claim_check.gate`` (threshold 0.1; falls back to ``is_candidate`` on failure)
    → ``claim_check.detect`` → parallel ``claim_check.check`` (max 4 workers)
    → ``store.add_live_claim``.
"""
from __future__ import annotations

import collections
import difflib
import logging
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from council import claim_check, item_brief, livetracker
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
#: Maximum queued windows before the oldest pending window is dropped.
MAX_QUEUE = 40
#: Minimum interval between full brief refreshes during a running session.
BRIEF_REFRESH_SECONDS = 600.0
#: Maximum concurrent ``claim_check.check`` calls per window.
CHECK_WORKERS = 4
#: Seconds after a speaker announcement during which opening thanks/salutations
#: are ignored so a speaker who opens with "Vielen Dank, Herr Vorsitzender"
#: keeps their name.
FLOOR_GRACE_SECONDS = 30.0

#: Signs that the current speaker may have finished or the floor moved on:
#: - closing/acknowledging thanks ("Vielen/Besten/Herzlichen Dank", or a
#:   standalone "Danke" / "Dankeschön" sentence);
#: - the chair calling the next speaker ("Jetzt wäre/hat sich … dran/gemeldet",
#:   "danach kommt/wäre/ist", "bitte schön");
#: - a new opening salutation ("Sehr geehrter Herr (Rats)Vorsitzender /
#:   Oberbürgermeister").
FLOOR_CHANGE_RE = re.compile(
    r"\b(?:vielen|besten|herzlichen|schönen)\s+dank\b"
    r"|(?:^|[.!?]\s*)danke(?:\s*schön)?\s*(?:[.!?]|$)"
    r"|\bjetzt\s+(?:wäre|ist|kommt|hat\s+sich)\b[^.?!]{0,60}\b(?:dran|gemeldet)\b"
    r"|\bdanach\s+(?:kommt|wäre|ist)\b"
    r"|\bbitte\s+schön\b"
    r"|\bsehr\s+geehrte[r]?\s+(?:herr|frau)\s+(?:rats)?vorsitzende[r]?\b"
    r"|\bsehr\s+geehrte[r]?\s+(?:herr|frau)\s+oberbürgermeister(?:in)?\b",
    re.IGNORECASE,
)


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


class FloorTracker:
    """Track whether the currently named speaker still holds the floor.

    A name holds from its announcement (``announced_at``) until the first sign
    in ``FLOOR_CHANGE_RE`` occurring at least ``grace_seconds`` after the
    announcement. Attribution is per quote: a sign before the quote clears the
    name; a sign after it does not. When a quote cannot be located while a sign
    is present in the window, the name is omitted.
    """

    def __init__(self, grace_seconds: float = FLOOR_GRACE_SECONDS) -> None:
        self._grace = float(grace_seconds)
        self._speaker: str | None = None
        self._party: str | None = None
        self._announced_at: float | None = None
        self._cleared: bool = False
        self._cleared_keys: set[tuple[str, int]] = set()

    def begin_window(
        self,
        speaker: str | None,
        party: str | None,
        announced_at: float | None,
        window_start: float,
    ) -> None:
        """Synchronize speaker state at the start of a window."""
        spk = (speaker or "").strip() or None
        pty = (party or "").strip() or None
        if spk is None:
            self._speaker = None
            self._party = None
            self._announced_at = None
            self._cleared = False
            return

        if announced_at is not None:
            ann = float(announced_at)
        elif self._speaker == spk and self._announced_at is not None:
            ann = self._announced_at
        else:
            ann = float(window_start)

        key = (spk, int(round(ann)))
        prev_key = (
            (self._speaker, int(round(self._announced_at)))
            if self._speaker is not None and self._announced_at is not None
            else None
        )
        self._speaker = spk
        self._party = pty
        self._announced_at = ann
        if key in self._cleared_keys:
            self._cleared = True
        elif key != prev_key:
            self._cleared = False

    def _first_sign_offset(self, segments: list[tuple[float, str]]) -> tuple[str, int | None]:
        """Build joined window text and return ``(text, first_sign_char_offset)``."""
        cutoff = (self._announced_at if self._announced_at is not None else 0.0) + self._grace
        parts: list[str] = []
        offset = 0
        sign_pos: int | None = None
        for seg_t, body in segments:
            cleaned = str(body or "").strip()
            if not cleaned:
                continue
            if parts:
                offset += 1  # newline separator
            if sign_pos is None and float(seg_t) >= cutoff:
                m = FLOOR_CHANGE_RE.search(cleaned)
                if m is not None:
                    sign_pos = offset + m.start()
            parts.append(cleaned)
            offset += len(cleaned)
        return "\n".join(parts), sign_pos

    def attribute_quote(
        self,
        segments: list[tuple[float, str]],
        quote: str,
    ) -> tuple[str | None, str | None]:
        """Return ``(speaker, party)`` for a single claim's quote in this window."""
        if self._speaker is None or self._cleared:
            return None, None
        window_text, sign_pos = self._first_sign_offset(segments)
        if sign_pos is None:
            return self._speaker, self._party
        quote_pos = _find_quote_offset(quote, window_text)
        if quote_pos is None or sign_pos < quote_pos:
            return None, None
        return self._speaker, self._party

    def end_window(self, segments: list[tuple[float, str]]) -> None:
        """Advance floor state after a window so signs clear the speaker for later windows."""
        if self._speaker is None or self._cleared:
            return
        _, sign_pos = self._first_sign_offset(segments)
        if sign_pos is not None:
            self._cleared = True
            if self._announced_at is not None:
                self._cleared_keys.add((self._speaker, int(round(self._announced_at))))


def window_attribution(
    before_item: str | None,
    after_item: str | None,
    before_speaker: str | None,
    after_speaker: str | None,
    before_party: str | None,
    after_party: str | None,
) -> tuple[str | None, str | None, str | None]:
    """Choose safe ``(item, speaker, party)`` for claims spoken inside a window.

    - If the agenda item changed during the window, keep the item that was
      running before the window (if there was one).
    - If the speaker differs before vs. after the window (including ``None`` →
      name or name → ``None``), omit speaker and party rather than risk
      attributing a statement to the wrong person.
    """
    b_item = livetracker.norm_top(before_item)
    a_item = livetracker.norm_top(after_item)
    item = b_item if (b_item and b_item != a_item) else a_item

    b_spk = (before_speaker or "").strip() or None
    a_spk = (after_speaker or "").strip() or None
    if not b_spk or b_spk != a_spk:
        return item, None, None

    b_party = (before_party or "").strip() or None
    a_party = (after_party or "").strip() or None
    party = b_party if b_party == a_party else None
    return item, b_spk, party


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

        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._queue: collections.deque[dict[str, Any]] = collections.deque()
        self._tail: collections.deque[str] = collections.deque(maxlen=2)
        self._closing = False
        self._cost_start = float(llm.session_cost().get("usd") or 0.0)
        self._cost_warned = False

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
        new_segments: list[tuple[float, str]],
        item_number: str | None,
        speaker: str | None,
        party: str | None,
        *,
        speaker_since: float | None = None,
    ) -> None:
        """Enqueue one transcript window for background checking. Never blocks or raises."""
        try:
            segs = [
                (float(ts), str(body).strip())
                for ts, body in (new_segments or [])
                if str(body or "").strip()
            ]
            texts = [body for _, body in segs]
            window_text = "\n".join(texts)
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
                    "segments": segs,
                    "text": window_text,
                    "context_before": context_before,
                    "item_number": item_number,
                    "speaker": speaker,
                    "party": party,
                    "speaker_since": float(speaker_since) if speaker_since is not None else None,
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
        spent = max(0.0, float(llm.session_cost().get("usd") or 0.0) - self._cost_start)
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
        floor = FloorTracker()
        last_brief_build = 0.0

        try:
            store = CouncilStore(self._store_path, einmal=True)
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
                        floor,
                    )
                except Exception:  # noqa: BLE001 — never kill worker on a single window
                    log.exception(
                        "Session %s: live fact check error in window %.0f–%.0f s",
                        self.ksinr,
                        win.get("t_from", 0.0),
                        win.get("t_to", 0.0),
                    )
                    self._inc("errors")
        finally:
            if store is not None:
                try:
                    store.close()
                except Exception:  # noqa: BLE001
                    log.exception("Session %s: failed to close ClaimWatch store", self.ksinr)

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
        floor: FloorTracker,
    ) -> tuple[dict[str, dict[str, Any]], float]:
        self._inc("windows")
        segments: list[tuple[float, str]] = win.get("segments") or []
        floor.begin_window(
            win.get("speaker"),
            win.get("party"),
            win.get("speaker_since"),
            float(win.get("t_from") or 0.0),
        )
        try:
            text = str(win.get("text") or "").strip()
            norm_item = livetracker.norm_top(win.get("item_number"))
            if not norm_item or len(text) < MIN_WINDOW_CHARS:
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

            claims = claim_check.detect(
                text,
                context_before=str(win.get("context_before") or ""),
                item_title=item_title,
                model=self._detect_model,
            )
            self._inc("detect_calls")
            self._spent_usd()
            if not claims:
                return briefs, last_brief_build

            fresh_claims: list[dict[str, Any]] = []
            for claim in claims:
                qk = live_claim_quote_key(claim.get("quote"))
                if not qk or qk in seen_keys:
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
                futures = [pool.submit(_check_one, c) for c in fresh_claims]
                for fut in futures:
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
                    claim_speaker, claim_party = floor.attribute_quote(segments, claim["quote"])
                    row = {
                        "at_seconds": int(win.get("t_from") or 0),
                        "item_number": norm_item,
                        "speaker": claim_speaker,
                        "party": claim_party,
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
                        inserted = store.add_live_claim(self.ksinr, row)
                        if not inserted:
                            continue
                    self._record_verdict(str(res["verdict"]), res.get("guard"))

            self._spent_usd()
            return briefs, last_brief_build
        finally:
            floor.end_window(segments)
