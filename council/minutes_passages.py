"""The wording of the minutes for one speech.

``council_speeches.text`` is an automatic summary of a speech. The minutes
themselves hold the whole passage, in indirect speech: one paragraph per
speaker, opened by the form of address ("Ratsfrau Schilling möchte …").
This module cuts those passages out of the stored text layer of the minutes
and assigns them to the stored speeches of one agenda point, so a page can
show what the minutes really say next to the summary.

Pure text work: no database, no model.
"""
from __future__ import annotations

import re

#: Page footer of the minutes ("Seite: 10/34"), alone on its line.
_PAGE_MARK = re.compile(r"(?m)^[ \t]*Seite:\s*\d+\s*/\s*\d+[ \t]*$")

#: Head of an agenda point in the minutes: "zu 6.1", "zu Ö 6.1", "zu N 3".
_POINT_HEAD = re.compile(r"(?m)^[ \t]*zu\s+(?:[ÖN]\s*)?(\d{1,2}(?:\.\d{1,2}){0,2})\b")

#: How the minutes open a speaker's paragraph.
_ADDRESS = re.compile(
    r"(?:Ratsherr|Ratsfrau|Ratsvorsitzende[r]?|Oberbürgermeister(?:in)?|Bürgermeister(?:in)?"
    r"|Erste[r]?\s+Stadtr[aä]t(?:in)?|Stadtr[aä]t(?:in)?|Stadtbaur[aä]t(?:in)?"
    r"|Beigeordnete[r]?|Herr|Frau)\s+\S")

#: The stored minutes name staff of the administration only as "Die
#: Verwaltung". A paragraph that opens like that in the indicative ("Die
#: Verwaltung schließt sich … an") is a speech of its own: it ends the
#: passage before it and starts one that belongs to ``ADMINISTRATION``. In
#: the subjunctive ("Die Verwaltung habe versäumt …") it is still the council
#: member speaking about the administration.
_ADMINISTRATION = re.compile(
    r"Die\s+Verwaltung\s+(?!(?:habe|hätte|sei|wäre|solle|sollte|müsse|müsste|werde|würde"
    r"|könne|könnte|möge|dürfe|wolle)\b)\S")

#: The speaker to pass to ``assign`` for a speech of the unnamed administration.
ADMINISTRATION = "Die Verwaltung"

#: The resolution text closes the point; what follows is not debate, even
#: where it starts like a speaker ("Herr Oberbürgermeister wird beauftragt").
_RESOLUTION = re.compile(r"Beschluss(?:vorschlag)?\s*:")

#: A vote in between ends the passage before it, not the debate.
_RESULT = re.compile(
    r"(?:-\s*(?:mehrheitlich|einstimmig)\b"
    r"|Der\s+(?:so\s+geänderte\s+)?(?:Änderungsantrag|Beschlussvorschlag|Antrag)\b[^.]{0,120}"
    r"\bwird\s+(?:angenommen|abgelehnt))")

_SENTENCE_END = re.compile(r"[.!?:…][\"“”')]?$")


def _fold(s: str) -> str:
    return re.sub(r"[^a-z0-9äöüß]", "", (s or "").lower())


def surname(speaker: str | None) -> str:
    """Last name word of a stored speaker ("Dr. Niewerth-Baumann"), folded."""
    words = [w for w in re.split(r"\s+", (speaker or "").strip()) if w]
    return _fold(words[-1]) if words else ""


def office(passage: str | None, speaker: str | None) -> str:
    """The office the minutes give a speaker of the administration: the
    words in front of the name ("Erste Stadträtin Dr. Figura …")."""
    name = (speaker or "").split()[-1:] or [""]
    m = re.match(r"(.{3,40}?)\s+(?:(?:Dr|Prof)\.\s+)*" + re.escape(name[0]) + r"\b", passage or "")
    return m.group(1).strip() if m and name[0] else ""


def _join_lines(block: str) -> str:
    """One paragraph of the text layer as running text: line breaks become
    spaces, a word divided at the line end is put together again."""
    out = ""
    for line in (ln.strip() for ln in block.splitlines()):
        if not line:
            continue
        if not out:
            out = line
        elif out.endswith("-") and len(out) > 1 and out[-2].isalpha():
            first = line.split()[0]
            if first.lower().strip(",.") in {"und", "oder", "bzw", "sowie"}:
                out += " " + line          # "Sport- und Kulturstätte"
            elif line[0].islower():
                out = out[:-1] + line      # "Redebei-" + "trägen"
            else:
                out += line                # "Weser-Ems-" + "Halle"
        else:
            out += " " + line
    return out


def point_section(raw_text: str, top: str) -> str:
    """The text of the minutes under one agenda point ("6.1"), up to the head
    of the next point. Empty when the point has no head of its own."""
    number = str(top or "").strip()
    if not number or not raw_text:
        return ""
    heads = list(_POINT_HEAD.finditer(raw_text))
    for i, m in enumerate(heads):
        if m.group(1) != number:
            continue
        end = next((h.start() for h in heads[i + 1:] if h.group(1) != number), len(raw_text))
        return raw_text[m.end():end]
    return ""


def passages(section: str) -> list[str]:
    """The speakers' passages of one section, in the order of the minutes.
    A passage starts at a paragraph that opens with a form of address and runs
    until the next one — across a page break — or until a vote; a paragraph of
    the unnamed administration is a passage of its own. The resolution text
    ends the section."""
    text = _PAGE_MARK.sub("\n", section or "")
    blocks = [_join_lines(b) for b in re.split(r"\n[ \t]*\n", text)]
    found: list[str] = []
    current: str | None = None
    for block in (b for b in blocks if b):
        if _RESOLUTION.match(block):
            break
        if _RESULT.match(block):
            if current is not None:
                found.append(current)
            current = None
        elif _ADDRESS.match(block) or _ADMINISTRATION.match(block):
            if current is not None:
                found.append(current)
            current = block
        elif current is not None:
            # A page break cuts a paragraph in two; a new paragraph of the
            # same speaker follows after a full stop.
            current += (" " if not _SENTENCE_END.search(current) else "\n\n") + block
    if current is not None:
        found.append(current)
    return found


#: The page mark with its number: it heads the page it counts.
_PAGE_NUMBER = re.compile(r"(?m)^[ \t]*Seite:\s*(\d+)\s*/\s*\d+[ \t]*$")


def page_of(raw_text: str, passage: str | None) -> int | None:
    """The page of the minutes on which a passage starts — for a speech
    stored without its page. Looks for the opening words of the passage and
    reads the last page mark above them; ``None`` when they are not found."""
    opening = (passage or "").split()[:6]
    if len(opening) < 3 or not raw_text:
        return None
    hit = re.search(r"\s+".join(re.escape(w) for w in opening), raw_text)
    if hit is None:
        return None
    marks = [int(m.group(1)) for m in _PAGE_NUMBER.finditer(raw_text, 0, hit.start())]
    return marks[-1] if marks else 1


def assign(speakers: list[str | None], found: list[str]) -> list[str | None]:
    """For each stored speech (in the order of the minutes) the passage that
    names its speaker in the opening words — or ``None``. The order decides
    between two speeches of the same person. A speech of ``ADMINISTRATION``
    gets the next passage of the unnamed administration; such a passage never
    goes to a named speaker, though it may open with a name ("Die Verwaltung
    schließt sich den Ausführungen von Ratsherrn … an")."""
    result: list[str | None] = []
    pointer = 0
    for speaker in speakers:
        name = surname(speaker)
        hit = None
        if speaker == ADMINISTRATION:
            hit = next((j for j in range(pointer, len(found))
                        if _ADMINISTRATION.match(found[j])), None)
        elif len(name) >= 3:
            hit = next((j for j in range(pointer, len(found))
                        if name in _fold(found[j][:90]) and not _ADMINISTRATION.match(found[j])), None)
        if hit is None:
            result.append(None)
            continue
        result.append(found[hit])
        pointer = hit + 1
    return result
