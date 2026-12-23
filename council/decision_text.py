"""The exact wording of a decision, taken from the minutes instead of the model.

The model that reads the minutes writes ``official_text`` "sinngemäß gekürzt".
The page called that "Amtlicher Wortlaut". Measured on 23.12.2026 over 8,518
adopted decisions: 1,066 were a shorter version of a text that stands in the
minutes in full, behind "Beschluss:". With it, 92 of 100 are verbatim.

``from_minutes`` returns that text; ``exact`` puts it into freshly extracted
decisions, ``scripts/fix_decision_wording.py`` into the stock. Where the
minutes have no such text (a report that was noted, a postponed item) the
model's sentence stays, and ``official_text_exact`` (``verbatim_check``) tells
the page to call it a summary.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable

from council.ernte import join_hyphenated
from council.haushaltsdebatte import saeubern
from council.kontaktdaten import enthaelt_kontaktdaten

#: "Beschluss:" on a line of its own or before the text, "Geänderter Beschluss:".
_START_RE = re.compile(
    r"^[ \t]*(?:(?:Ge|Abge)änderter[ \t]+|Neuer[ \t]+)?Beschluss(?:empfehlung)?[ \t]*:[ \t]*", re.MULTILINE)
#: The result of the vote, the next heading, the next field.
_END_RE = re.compile(
    r"^[ \t]*(?:"
    r"[-–—][ \t]*(?:einstimmig|mehrheitlich|bei|mit|ohne|vertagt|zurückgestellt|abgelehnt|angenommen|zur Kenntnis|"
    r"zurückgezogen|verwiesen|abgesetzt|(?:un)?geändert|genehmigt|die Beschlüsse|gilt als|in den[^\n]{0,60}verwiesen|"
    r"\d+[ \t]Ja\b|Nummer[ \t]\d)"
    r"|(?:einstimmig|mehrheitlich)\b[^\n]{0,80}$"
    r"|(?:Abstimmung(?:sergebnis)?|Beschluss(?:empfehlung|vorschlag|[ \t]+[IVX]+)?|Begründung|Protokollnotiz|Anmerkung|Hinweis)[ \t]*:"
    r"|(?:\d\.[ \t]*)?Einverständnis zum Umlaufverfahren|Danach erfolgte? die Abstimmung"
    r"|(?-i:Beschlossen|Genehmigt|Angenommen|Abgelehnt)[ \t]+(?:bei|mit)\b|(?-i:Bei)[ \t]+\w+[ \t]+(?:Enthaltung|Gegenstimme)"
    r"|Dafür[ \t]+\d|\d+[ \t]+(?:Ja|Nein)\b"
    r"|(?:-[ \t]*)?(?-i:Der|Dem|Dieser|Diesem)[ \t]+(?:so[ \t]+geänderten?[ \t]+)?(?:(?:Änderungs|Ergänzungs)?antrag|Beschluss|"
    r"Be-?\s?schlussvorschlag|(?:Tages)?ordnungspunkt)\b[^.]{0,80}?\b(?:wird|gilt)\b[^.]{0,80}?"
    r"(?:angenommen|abgelehnt|zugestimmt|stattgegeben|gefolgt|behandelt)"
    r"|(?-i:Die[ \t]+Ausschussmitglieder|Der[ \t]+Ausschuss)[ \t]+(?:stimm|beschließt[ \t]+den[ \t]+Geschäftsordnungsantrag)"
    r")", re.MULTILINE | re.IGNORECASE)
_NEXT_ITEM = r"^[ \t]*(?:zu|TOP)[ \t]+(?!{nr}\b)\d{{1,2}}(?:\.\d{{1,2}}){{0,2}}\b"
#: Somebody speaks: the block runs into the discussion. A name alone is no sign,
#: decisions appoint people.
_SPEECH_RE = re.compile(
    r"\b(?:Rats(?:herr|frau|vorsitzende[rn]?)|Ausschussvorsitzende[rn]?|Oberbürgermeister|Stadtr(?:at|ätin)|Herr|Frau)\s+"
    r"(?:(?:Dr|Prof)\.\s+)*[A-ZÄÖÜ][\w-]+(?:\s+[A-ZÄÖÜ][\w-]+)?\s+(?:erklärt|erläutert|führt|fragt|bittet|berichtet|"
    r"weist|stellt|teilt|betont|merkt|regt|begrüßt|beantragt|bedankt|dankt|sieht|hält|möchte|verlässt|schlägt|spricht|"
    r"lässt|antwortet|ergänzt|erkundigt|informiert|verweist|signalisiert|nimmt|zieht|kritisiert|befürwortet)\b")
#: The block took in more than the decision: the vote, or the next committee.
_SPOILED_RE = re.compile(r"(?:einstimmig|mehrheitlich)\s*[-–—]|\b(?:Ja|Nein)-Stimmen|\d zu \d+ Stimmen|Handzeichen|abgestimmt\b|:$", re.IGNORECASE)
#: Home addresses and dates of birth of people elected or honoured: the minutes
#: print them, a page of ours does not repeat them.
_PRIVATE_RE = re.compile(r"\b\d{5}\s+[A-ZÄÖÜ][a-zäöü]|\bwohnhaft\b|\b(?:geboren|verstorben)\s+am\b|\bgeb\.\s*(?:am\s*)?\d")
_LOOP_RE = re.compile(r"(.{30,120}?)\1\1", re.DOTALL)
#: Bullets of the symbol fonts, which no browser can draw.
_BULLET_RE = re.compile(r"[\uf000-\uf0ff●]")
_SENTENCE_END_RE = re.compile(r"(?<!i\.V\.m)(?<!i\. V\. m)[.;!?“\"]$")
_POINT_RE = re.compile(r"(?:\d{1,2}[.)]|[a-z]\)|\([a-z\d]\)|•)\s+\S")
#: "Rad-/und Fußweg": here the hyphen at the end of the line stays.
_COMPOUND_RE = re.compile(r"-[ \t]*\r?\n[ \t]*(?=(?:und|oder|bzw|sowie)\b)")
#: "wenn möglich -von": ``saeubern`` would join this like "FDP -Fraktion".
_DASH_RE = re.compile(r"(\w[ \t]+)-(?=[a-zäöüß\d])")
_KEEP = "\u2060"
#: Share of the stored text's words the block must contain; less where the item
#: has only this one block, and least where that block was adopted (all 14 texts
#: this adds were read, and right).
_OVERLAP, _OVERLAP_ONLY, _OVERLAP_ADOPTED = 0.8, 0.6, 0.3
_MAX = 8_000
#: A verbatim text is replaced only by one that is clearly longer.
_LONGER = 1.1


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", saeubern(text or "")).lower()
    return re.sub(r"[^a-z0-9äöüß]", "", text)


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-zäöüß]{5,}|\d+(?:[.,]\d+)*", saeubern(text).lower()))


def verbatim_check(minutes: str | None) -> Callable[[str | None], bool]:
    """A check for one session: whether a text stands in its minutes word for
    word, apart from line breaks, page footers and punctuation."""
    full = _norm(minutes or "")

    def check(official_text: str | None) -> bool:
        text = _norm(official_text or "")
        return len(text) >= 15 and text in full

    return check


def _paragraphs(block: str) -> str:
    """Line breaks of the page out, those of the text in: before a numbered
    point or a bullet, and after an empty line that ends a sentence."""
    out: list[str] = []
    gap = False
    for line in block.replace(_KEEP, "").splitlines():
        line = " ".join(_BULLET_RE.sub("• ", line).split())
        if not line:
            gap = True
            continue
        if out and not _POINT_RE.match(line) and not (gap and _SENTENCE_END_RE.search(out[-1])):
            out[-1] += " " + line
        else:
            out.append(line)
        gap = False
    return join_hyphenated("\n".join(out))


def _is_table(block: str) -> bool:
    """Columns of names, dates or bodies: run together they say nothing, the
    model's sentence does. A sentence the PDF broke up ("mit Erträgen von",
    "320.900 EUR") goes on in lower case."""
    lines = [line.strip() for line in block.splitlines() if line.strip()]
    entries = sum(len(line) < 40 and line[0].isupper() for line in lines)
    return len(lines) >= 8 and entries > 0.4 * len(lines)


def _blocks(minutes: str, item_number: str) -> list[str]:
    nr = re.escape(item_number)
    out = []
    for head in re.finditer(rf"^[ \t]*(?:zu|TOP)[ \t]+(?:Ö[ \t]*)?{nr}(?![.\d])", minutes, re.MULTILINE):
        following = re.compile(_NEXT_ITEM.format(nr=nr), re.MULTILINE).search(minutes, head.end())
        section = minutes[head.end():following.start() if following else len(minutes)]
        for start in _START_RE.finditer(section):
            end = _END_RE.search(section, start.end())
            block = section[start.end():end.start() if end else len(section)]
            if not _is_table(block):
                out.append(_paragraphs(block))
    return [b for b in out if b]


def from_minutes(minutes: str | None, item_number: str | None, stored: str | None,
                 outcome: str | None = None) -> str | None:
    """The decision as the minutes print it, or ``None`` — rather nothing than
    a block that belongs to another vote or runs into the discussion."""
    nr = (item_number or "").replace("Ö", "").strip()
    known = _words(stored or "")
    if not minutes or not re.fullmatch(r"\d{1,2}(?:\.\d{1,2}){0,2}", nr) or len(known) < 3:
        return None
    best, share = None, 0.0
    blocks = _blocks(saeubern(_DASH_RE.sub(rf"\1{_KEEP}-", _COMPOUND_RE.sub("- ", minutes))), nr)
    for block in blocks:
        s = len(known & _words(block)) / len(known)
        if s > share:
            best, share = block, s
    needed = _OVERLAP if len(blocks) != 1 else _OVERLAP_ADOPTED if outcome == "accepted" else _OVERLAP_ONLY
    if best is None or share < needed or len(best) > _MAX:
        return None
    best = best.rstrip(" -–—")
    # Shorter than the model's text: the end rule cut too early. Unless the
    # model ran in circles.
    if len(_norm(best)) < 0.95 * len(_norm(stored or "")) and not _LOOP_RE.search(stored or ""):
        return None
    if any(pattern.search(best) for pattern in (_SPEECH_RE, _SPOILED_RE, _PRIVATE_RE)) or enthaelt_kontaktdaten(best):
        return None
    return best


def exact(decisions: list[dict], minutes: str) -> list[dict]:
    """The decisions, each with the wording of the minutes where they print
    more than ``official_text`` already holds."""
    verbatim = verbatim_check(minutes)
    out = []
    for d in decisions:
        stored = d.get("official_text")
        text = from_minutes(minutes, d.get("item_number"), stored, d.get("outcome"))
        if text and verbatim(stored) and len(_norm(text)) <= len(_norm(stored or "")) * _LONGER:
            text = None
        out.append({**d, "official_text": text} if text else d)
    return out
