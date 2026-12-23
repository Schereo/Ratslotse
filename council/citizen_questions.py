"""Labels for the questions residents hand in for question time.

The council information system names these files as it likes: „Einwohnerfrage 1",
„EWF … (003) geschwärzt", sometimes with the surname of the person who asks.
That label never enters the database: the scraper replaces it with
„Einwohnerfrage 2" (``neutral``), so every reader — page, app, MCP server,
search, change mail — is safe without knowing about it. Where the text is at
hand, the page adds the subject from the form's own line „Betreff der Frage"
(``label_questions``).

The text of the file is kept the same way: the head of the form carries the
name, in half of them in clear, so only subject and questions are stored
(``without_sender``). The city's own page has the original."""

from __future__ import annotations

import re
import unicodedata

from council import kontaktdaten

#: The item itself, not a motion about it („Ablauf Einwohnerfragestunde
#: (CDU-Fraktion …) - Beschlussantrag").
QUESTION_TIME_RE = re.compile(r"^\s*Einwohner(?:[*:_]?innen)?frage(?:stunde|n)\b", re.IGNORECASE)
_NUMBER_RE = re.compile(r"\b(?:Einwohnerfragen?|EW|EWF)\s*(?:EW\s*)?(\d{1,2})\b", re.IGNORECASE)
_SUBJECT_LINE_RE = re.compile(r"^[ \t]*Betreff(?: der Frage)?[ \t]*:(.*)$", re.IGNORECASE)
#: What follows the subject on the form: the question, the letter, the next
#: field („Straße, Hausnummer:") — any line with a colon near its start.
_NEXT_RE = re.compile(r"^(?:\d{1,2}\. ?)?Frage\b|^Sehr geehrte|^[^:]{1,40}:(?: |$)", re.IGNORECASE)
_INLINE_QUESTION_RE = re.compile(r"\b\d{1,2}\. ?Frage\b.*$", re.IGNORECASE)
_PERSON_RE = re.compile(r"\b(?:Herrn?|Frau|Familie|Eheleute)\s+(?:Dr\.\s+)?[A-ZÄÖÜ]"
                        r"|(?i:stra(?:ß|ss)e|str\.|allee|weg|platz|ring|damm|gasse|ufer|chaussee|tredde)\s*\d")
#: The name on the form, often two lines below its field. The city puts
#: „Einwohnerfrage 1" there but has forgotten to (2 of 11 forms in 2026); a
#: subject that repeats the name is dropped.
_NAME_LINE_RE = re.compile(r"^(?:Vor- und Nachname|Vorname|Nachname|Name)\b[^:]{0,20}:(.*)$", re.IGNORECASE)
SUBJECT_MAX = 120
#: The labels ``neutral`` and ``label_questions`` write.
_LABEL_RE = re.compile(r"^Einwohnerfrage(?: \d{1,2})?(?::|$)")
#: Where the form's head ends: „1. Frage:".
_FIRST_QUESTION_RE = re.compile(r"^[ \t]*(?:\d{1,2}\.[ \t]*)?Frage[ \t]*:", re.IGNORECASE | re.MULTILINE)
_CLOSING_RE = re.compile(r"^.*(?:\b(?:freundliche|beste|viele|herzliche|liebe|schöne)[mnrs]?\s+Gr(?:u|ü|ue)(?:ß|ss)|"
                         r"\bHochachtungsvoll\b|\bMfG\b)[\s\S]*\Z", re.IGNORECASE | re.MULTILINE)

#: Words in a name field that also stand in any question.
_NO_NAME = frozenset({"einwohnerfrage", "von", "vom", "van", "der", "die", "den", "dem", "de", "zu", "zur", "und",
                      "frau", "herr", "herrn", "dr", "prof"})


def _words(text: str) -> set[str]:
    return {w.casefold() for w in re.findall(r"[^\W\d_]{3,}", text)}


def _name_lines(lines: list[str]) -> list[str]:
    """What stands in the name fields of the form."""
    out = []
    for i, field in enumerate(lines):
        n = _NAME_LINE_RE.match(field)
        if n:
            out.append(n.group(1) or next((x for x in lines[i + 1:i + 4] if x), ""))
    return out


def _fold(text: str) -> str:
    text = text.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), ("ı", "i"), ("ł", "l"), ("ø", "o"), ("đ", "d")):
        text = text.replace(a, b)
    return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))


def subject(text: str | None) -> str | None:
    """The subject of a question, or ``None``: line by line, and rather nothing
    than a line that could carry a name or an address."""
    lines = [" ".join(line.split()) for line in (text or "")[:4000].splitlines()]
    for i, line in enumerate(lines):
        m = _SUBJECT_LINE_RE.match(line)
        if not m:
            continue
        parts = [m.group(1).strip()]
        for following in lines[i + 1:i + 6]:
            if (not following and any(parts)) or _NEXT_RE.match(following):
                break
            parts.append(following)
        raw = "\n".join(p for p in parts if p)
        found = _INLINE_QUESTION_RE.sub("", " ".join(raw.split())).strip()
        names = _words(" ".join(_name_lines(lines))) - {"einwohnerfrage"}
        if kontaktdaten.enthaelt_kontaktdaten(raw) or kontaktdaten.PLATZHALTER in found or _PERSON_RE.search(found) \
                or names & _words(found):
            return None
        return found if 3 <= len(found) <= SUBJECT_MAX else None
    return None


def is_question(label: str | None) -> bool:
    """Whether a file with this label is a resident's question."""
    return bool(_LABEL_RE.match(label or ""))


def without_sender(text: str | None) -> str:
    """Subject and questions of the form, without the head that names who
    asks and without a closing. Empty where the form's „1. Frage:" is missing —
    a free letter can name its sender anywhere — and where the name from the
    head still stands in what is left."""
    text = unicodedata.normalize("NFC", text or "")
    m = _FIRST_QUESTION_RE.search(text)
    if not m:
        return ""
    s = subject(text)
    questions = _CLOSING_RE.sub("", text[m.start():]).strip()
    # The subject passes its own, coarser check; this one covers both.
    rest = _fold(f"{s or ''}\n{questions}")
    lines = [" ".join(line.split()) for line in text[:m.start()].splitlines()]
    name = set(re.findall(r"[^\W\d_]{2,}", _fold(" ".join(_name_lines(lines))))) - _NO_NAME
    if any(re.search(rf"\b{w}(?:['’]?s)?\b", rest) for w in name):
        return ""
    return (f"Betreff: {s}\n" if s else "") + questions


def neutral(files: list[dict]) -> list[dict]:
    """The files in the order of their numbers, named „Einwohnerfrage 2" —
    the city's number where every file has its own, else counted."""
    def number(f: dict) -> int:
        m = _NUMBER_RE.search(f.get("label") or "")
        return int(m.group(1)) if m else 99

    ordered = sorted(files, key=number)
    given = [number(f) for f in ordered]
    numbers = given if 99 not in given and len(set(given)) == len(given) else range(1, len(files) + 1)
    return [{**f, "label": "Einwohnerfrage" if len(files) == 1 and n == 1 else f"Einwohnerfrage {n}"}
            for n, f in zip(numbers, ordered, strict=True)]


def label_questions(files: list[dict], texts: dict[str, str | None]) -> list[dict]:
    """``neutral`` plus the subject: „Einwohnerfrage 2: Lärmschutz am
    Schlossplatz". ``texts``: url → stored text."""
    out = []
    for f in neutral(files):
        s = subject(texts.get(f.get("url") or ""))
        out.append({**f, "label": f"{f['label']}: {s}"} if s else f)
    return out


def neutral_items(stored: object) -> object:
    """Rename the files of question times inside a stored agenda
    (``agenda_snapshots.items_json``) or a diff of two
    (``agenda_changes.diff_json``), wherever an item sits in it."""
    if isinstance(stored, list):
        return [neutral_items(x) for x in stored]
    if not isinstance(stored, dict):
        return stored
    files = stored.get("anlagen")
    if isinstance(files, list) and files and QUESTION_TIME_RE.match(str(stored.get("title") or "")):
        return {**stored, "anlagen": neutral([f for f in files if isinstance(f, dict)])}
    return {k: neutral_items(v) for k, v in stored.items()}
