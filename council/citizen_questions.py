"""Labels for the questions residents hand in for question time.

The council information system names these files as it likes: „Einwohnerfrage 1",
„EWF … (003) geschwärzt", sometimes with the surname of the person who asks.
The page shows the subject of the question instead, taken from the form's own
line „Betreff der Frage" — never a name, and never the raw file label, because
a label alone does not say whether it holds a subject or a name."""

from __future__ import annotations

import re

_SUBJECT_RE = re.compile(
    r"Betreff(?:\s+der\s+Frage)?\s*:\s*(.+?)\s*(?=\n\s*\n|\n?\s*\d{1,2}\.\s*Frage\b|\n\s*Frage\b|\n\s*Sehr geehrte|\Z)",
    re.IGNORECASE | re.DOTALL)
_NUMBER_RE = re.compile(r"\b(?:Einwohnerfragen?|EW|EWF)\s*(?:EW\s*)?(\d{1,2})\b", re.IGNORECASE)
SUBJECT_MAX = 120


def subject(text: str | None) -> str | None:
    """The subject line of the form, or ``None``."""
    m = _SUBJECT_RE.search(text or "")
    s = " ".join(m.group(1).split()) if m else ""
    return s if 3 <= len(s) <= SUBJECT_MAX else None


def label_questions(files: list[dict], texts: dict[str, str | None]) -> list[dict]:
    """The files of a question time in the order of their numbers, labelled
    „Einwohnerfrage 2: Lärmschutz am Schlossplatz" — without a readable text
    just „Einwohnerfrage 2". ``texts``: url → stored text."""
    def number(f: dict) -> int | None:
        m = _NUMBER_RE.search(f["label"] or "")
        return int(m.group(1)) if m else None

    ordered = sorted(files, key=lambda f: number(f) or 99)
    out = []
    for n, f in enumerate(ordered, 1):
        head = "Einwohnerfrage" if len(files) == 1 else f"Einwohnerfrage {n}"
        s = subject(texts.get(f["url"]))
        out.append({**f, "label": f"{head}: {s}" if s else head})
    return out
