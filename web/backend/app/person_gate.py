"""The person lock at the outputs of the web service.

``kern/person_lock.py`` decides what means a locked person; this module asks it
in the places where the service takes questions and sends answers:

* :func:`blocked` — before anything is searched,
* :func:`reply` — the neutral answer as a stream, for every endpoint that
  streams,
* :func:`masked` and :class:`EventMask` — around every stream of events, so
  that a name the model knows from elsewhere does not get out either.

The texts from the databases need nothing here: the stores mask them while
reading. Nobody is locked → everything passes through untouched.
"""
from __future__ import annotations

import json
import logging
import re
from collections.abc import Generator, Iterable, Iterator, Sequence
from urllib.parse import unquote_plus

from council.store import CouncilStore
from kern import person_lock

#: A marked passage up to this length is taken as "who is that?", a longer one
#: as text that happens to contain a name.
SHORT_SELECTION = 80


def blocked(store: CouncilStore | None, question: str | None,
            history: Sequence[dict] | None = None, *, marked: str | None = None) -> bool:
    """Does the question ask about a locked person? ``marked`` is what was
    selected on the page: "Who is that?" next to a marked name."""
    def others() -> Iterable[str]:
        if store is None:
            return ()
        return [name for names in store.name_index().spellings.values() for name in names]
    marked = (marked or "").strip()
    return (person_lock.question_blocked(question, history, others)
            or (len(marked) <= SHORT_SELECTION and person_lock.question_blocked(marked, None, others)))


def _frame(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


def reply(**done: object) -> Iterator[str]:
    """The neutral answer. ``unclear`` tells the clients that nothing was
    searched: no sources, no "save as a topic", no thumbs for an empty answer.
    Nothing is stored, and without ``conversation_id`` a running conversation
    stays what it was."""
    yield _frame({"type": "token", "text": person_lock.NEUTRAL_REPLY})
    yield _frame({"type": "done", "cited": [], "unclear": True, **done})


class EventMask:
    """The events of one answer, without the names of locked people.

    The text arrives in pieces and goes through :class:`person_lock.StreamMask`;
    what that holds back follows before the last event. All other events
    (sources, steps, suggestions) are masked as a whole."""

    def __init__(self, question: str = "") -> None:
        self._mandate = person_lock.about_mandate(question)
        self._text = person_lock.StreamMask(mandate=self._mandate)

    def __call__(self, event: dict) -> list[dict]:
        if person_lock.matcher() is None:
            return [event]
        kind = event.get("type")
        if kind == "token":
            text = self._text.feed(str(event.get("text") or ""))
            return [{**event, "text": text}] if text else []
        if kind == "replace":
            # What was held back belongs to the text that goes away.
            self._text = person_lock.StreamMask(mandate=self._mandate)
        rest = self.end() if kind in ("done", "error", "abbruch", "gestoppt") else []
        return [*rest, person_lock.mask_tree(event, mandate=self._mandate)]

    def end(self) -> list[dict]:
        text = self._text.flush()
        return [{"type": "token", "text": text}] if text else []


_PERSON_PATH = re.compile(r"(?<=/)(person|elected)/[^/?]+")


class PathFilter(logging.Filter):
    """The access log without people: who was looked up is nobody's business,
    and the log would keep a name longer than the service does."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        # uvicorn: (client, method, path with query, HTTP version, status)
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            path = _PERSON_PATH.sub(r"\1/…", args[2])
            head, sep, query = path.partition("?")
            if sep and person_lock.search_blocked(unquote_plus(query)):
                path = f"{head}?…"
            record.args = (*args[:2], path, *args[3:])
        return True


def masked(frames: Generator[str, None, None] | Iterator[str], question: str = "") -> Iterator[str]:
    """A stream of SSE frames through :class:`EventMask`."""
    if person_lock.matcher() is None:
        yield from frames
        return
    mask = EventMask(question)
    try:
        for frame in frames:
            if not frame.startswith("data: "):
                yield frame
                continue
            for event in mask(json.loads(frame[len("data: "):])):
                yield _frame(event)
        for event in mask.end():
            yield _frame(event)
    finally:
        if isinstance(frames, Generator):
            frames.close()
