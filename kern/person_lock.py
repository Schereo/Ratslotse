"""The person lock: former council members who objected to a collected profile.

A former council member can object to the processing of their data (Art. 21
GDPR) and ask for deletion (Art. 17). When a human decides to follow that,
Ratslotse stops offering a collected picture of the person: no profile, no
lists, no attribution of speeches, no summary from "Frag den Rat", the API or
the agent interface. Topics, decisions and the city's original documents stay.

**This module is the only place that decides whether a text means a locked
person.** Everything that puts text out asks here:

* :func:`text_factory` — at the database connection. Every text a store reads
  passes through it, also raw tuples and search snippets. That is the net
  below all outputs; a new endpoint cannot forget it.
* :func:`question_blocked` — before any search: does a question ask about a
  locked person, by name, with a typo, or as a follow-up ("What else did they
  say?")?
* :func:`mask`, :func:`mask_tree` and :class:`StreamMask` — on finished
  answers, including answers that arrive piece by piece.

**The list lies outside the repository** (``RATSLOTSE_PERSON_LOCKS``, a file
only the service account can read) and holds the bare minimum: id, name
variants, status, date. No name of a locked person belongs in code, tests,
commits, pull requests or docs. How a request is handled, step by step:
``docs/rules/objections.md``.

Three states (:data:`STATUSES`):

* ``provisional`` — hidden everywhere, the rows still hold the name.
* ``final`` — the attribution is deleted from the rows too
  (``council/person_lock_apply.py``); the list keeps the name variants, else
  the next import would bring the person back.
* ``lifted`` — only reachable from ``provisional``; the name variants are gone.

**Without the variable there is no lock and no cost. With it, an unreadable
list stops the start** (:class:`LockListError`): a service that runs without
knowing whom to hide would show exactly these people. While it runs, the last
list it could read stays in force.
"""
from __future__ import annotations

import functools
import json
import logging
import os
import re
import threading
import unicodedata
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_log = logging.getLogger(__name__)

ENV = "RATSLOTSE_PERSON_LOCKS"
STATUSES = ("provisional", "final", "lifted")
#: The states in which a person is hidden.
ACTIVE = ("provisional", "final")

#: What stands where the name was. Also the name of the anonymous row in
#: attendance lists — no register may take it for a person.
PLACEHOLDER = "Ein Ratsmitglied"
#: The reply to every question about a locked person, word for word (Tim,
#: 01.01.2027). It mentions neither a request nor a lock.
NEUTRAL_REPLY = ("Zu dieser Person erstelle ich keine Übersicht. "
                 "Frag mich gern zu einem Thema oder Beschluss.")


class LockListError(RuntimeError):
    """The configured lock list cannot be read — refuse to run without it."""


@dataclass(frozen=True)
class Lock:
    id: str
    names: tuple[str, ...]
    status: str
    date: str


# ---------------------------------------------------------------------------
# Folding and building the patterns
# ---------------------------------------------------------------------------

_UMLAUTS = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}
#: Where a name breaks at the end of a line ("Muster-\nfrau", also inside a
#: part of it), and the soft hyphen. `\\n` is a line break inside JSON.
_BREAK = r"(?:[-\u00ad\u2010](?:[ \t]|\\r)*(?:\n|\\n)(?:\s|\\n)*|\u00ad)?"
_SPACE = r"(?:\s|\\n)"
_HYPHEN = r"[-\u2010\u2011\u2013]"
_PARTICLES = frozenset({"von", "vom", "van", "de", "der", "den", "zu", "zum", "zur", "ter", "ten",
                        "del", "la", "le", "di", "da", "dos", "el", "al"})


def fold(text: str) -> str:
    """Lower case, umlauts written out, accents dropped."""
    text = unicodedata.normalize("NFC", text).lower()
    for a, b in _UMLAUTS.items():
        text = text.replace(a, b)
    return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))


def _letters(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", fold(text))


_DIGRAPHS = {"ae": "ä", "oe": "ö", "ue": "ü", "ss": "ß"}
_FROM_UMLAUT = {v: k for k, v in _DIGRAPHS.items()}


def _as_written(c: str) -> str:
    return "|".join((re.escape(c), re.escape(unicodedata.normalize("NFD", c)),
                     rf"\\u{ord(c):04x}", rf"\\u{ord(c.upper()[0]):04x}"))


def _units(word: str) -> list[str]:
    """One pattern per written letter; "ü", "ue" and "u" plus a combining
    mark are the same letter — also escaped inside JSON ("\\u00fc")."""
    word = unicodedata.normalize("NFC", word)
    out: list[str] = []
    i = 0
    while i < len(word):
        pair, c = word[i:i + 2].lower(), word[i].lower()
        if pair in _DIGRAPHS:
            umlaut = _DIGRAPHS[pair]
            out.append(f"(?:{pair[0]}{_BREAK}{pair[1]}|{_as_written(umlaut)})")
            i += 2
            continue
        if c in _FROM_UMLAUT:
            out.append(f"(?:{_FROM_UMLAUT[c]}|{_as_written(c)})")
        else:
            base = fold(c)
            out.append(re.escape(c) if base == c else f"(?:{re.escape(base)}|{_as_written(c)})")
        i += 1
    return out


def _name_pattern(name: str) -> str:
    """A name as it may stand in a text: any case, hyphen, space or nothing
    between its parts, broken at a line end."""
    parts = [p for p in re.split(r"[\s\-\u2010\u2011\u2013.]+", name) if p]
    joint = rf"{_SPACE}*(?:{_HYPHEN}{_SPACE}*)?"
    return joint.join(_BREAK.join(_units(p)) for p in parts)


def split_name(name: str) -> tuple[str, str]:
    """(first names, surname) of a variant; no first name → ("", surname)."""
    name = " ".join(name.split())
    if "," in name:
        last, _, first = name.partition(",")
        return first.strip(), last.strip()
    words = name.split(" ")
    while words and _TITLE_WORD.fullmatch(words[0]):
        words.pop(0)
    if len(words) < 2:
        return "", " ".join(words)
    for i, w in enumerate(words[1:], 1):
        if w.lower() in _PARTICLES:
            return " ".join(words[:i]), " ".join(words[i:])
    return " ".join(words[:-1]), words[-1]


_TITLES = (
    r"(?:Ratsherrn?|Ratsfrau|Ratsmitglied(?:e?s)?|Herrn?|Frau|RH|RF|Rh\.|Rf\.|Hr\.|Fr\.|Dr\.?|Prof\.?"
    r"|Dipl\.(?:-\w+\.?)?|med\.|jur\.|phil\.|h\.\s?c\.|MdL|MdB|Stadtrat|Stadträtin|Stadtratsmitglied"
    r"|(?:Alt-?)?(?:Ober)?[Bb]ürgermeister(?:s|in)?|Beigeordnete[rn]?|Abgeordnete[rn]?"
    r"|(?:stellv(?:ertretende[rn]?|\.)\s+)?(?:Ausschuss|Rats|Fraktions|Gruppen)?[Vv]orsitzende[rn]?"
    r"|(?:Fraktions|Gruppen)?[Ss]precher(?:s|in)?|Kolleg(?:en?|in)|Antragsteller(?:s|in)?)"
)
_TITLE_WORD = re.compile(_TITLES, re.IGNORECASE)
_LEAD = re.compile(rf"(?:(?<![\w-])(?:{_TITLES}){_SPACE}+)+$", re.IGNORECASE)
_FEMALE = re.compile(r"(?:frau|[a-zä]in|vorsitzenden|beigeordneten|abgeordneten|Fr\.)\s*$", re.IGNORECASE)
_ARTICLE = re.compile(r"(?<![\w-])(der|die|den|dem|des)\s+$", re.IGNORECASE)
_PREPOSITION = re.compile(
    r"(?<![\w-])(vom|zum|zur|beim|von|mit|bei|zu|nach|aus|seit|gegenüber|laut|gemäß|samt|nebst)\s+$",
    re.IGNORECASE)
_CONTRACTED = {"vom": "von", "zum": "zu", "zur": "zu", "beim": "bei"}
_WORD_BEFORE = re.compile(r"(?<![\w.-])([A-ZÄÖÜ][a-zäöüßéè]+(?:-[A-ZÄÖÜ][a-zäöüßéè]+)?|[A-ZÄÖÜ]\.)\s+$")
_FIRST_AFTER = re.compile(r"\s*,\s*([A-ZÄÖÜ][a-zäöüßéè]+(?:-[A-ZÄÖÜ][a-zäöüßéè]+)?)(?![\w-])")

_PLACES = (r"(?:stra(?:ß|ss)e|str\.|weg|ring|platz|allee|damm|gasse|ufer|schulen?|haus|brücke|park|hof"
           r"|stiftung|kita|halle|saal|tunnel|siedlung|quartier|viertel|kaserne|stadion|preis)")
#: "Behrens-Ring", "Behrens Ring": named after someone, not about them. After
#: a space only with a capital letter — "ist Behrens weg?" is no street.
_PLACE_AFTER = re.compile(
    rf"{_HYPHEN}\s*(?i:{_PLACES})(?!\w)|\s+(?=[A-ZÄÖÜ])(?i:{_PLACES})(?!\w)")
#: The same inside a longer hyphenated name ("Erika-Muster-Straße").
_COMPOUND_AFTER = re.compile(rf"{_HYPHEN}([A-ZÄÖÜa-zäöü][\wäöüß]*)")
_PAPER = re.compile(r"(?:antr[aä]g|anfrage|vorschl[aä]g|papier|rede|beitr[aä]g|idee|plan|initiative|liste"
                    r"|team|lager|vorsto(?:ß|ss)|frage|aussage|zitat|brief|mail)", re.IGNORECASE)

#: Common first names. A bare surname after one of them is someone else, not
#: the locked person ("Britta Muster" next to a locked "Anton Muster").
_FIRST_NAMES = frozenset(fold(n) for n in """
Achim Adam Adrian Agnes Albert Alexander Alexandra Alfred Ali Alina Andrea Andreas Andree Angela Angelika
Anika Anja Anke Ann Anna Anne Annegret Annelie Anneliese Annette Annika Antje Anton Antonia Armin Arne
Arnold Astrid August Axel Barbara Bastian Beate Ben Benedikt Benjamin Bernd Bernhard Bernward Bert Bettina
Birgit Birte Bjarne Björn Bodo Boris Brigitte Britta Bruno Burkhard Carina Carl Carla Carmen Carola
Caroline Carsten Cathrin Charlotte Christa Christel Christian Christiane Christin Christina Christine
Christoph Christopher Clara Claudia Claus Clemens Cordula Corinna Cornelia Dagmar Daniel Daniela David
Denis Dennis Detlef Detlev Diana Dieter Dietmar Dirk Dominik Dora Doris Dorothea Eckhard Edgar Edith Eduard
Egon Eike Elena Elfriede Elias Elisabeth Elke Ella Ellen Else Emil Emma Erhard Eric Erich Erik Erika Ernst
Erwin Esther Eugen Eva Evelyn Fabian Felix Ferdinand Finn Florian Frank Franz Franziska Fred Frederik
Friedhelm Friedrich Frieda Fritz Gabriela Gabriele Georg Gerald Gerd Gerda Gerhard Gerlinde Germaid Gertrud
Gisela Gregor Greta Gudrun Günter Günther Gustav Hanna Hannah Hannelore Hannes Hans Harald Harm Hartmut
Hartwig Hauke Heide Heidi Heike Heiko Heiner Heinrich Heinz Helga Helge Helmut Hendrik Henner Henning Henri
Henrik Henrike Herbert Heribert Hermann Hilde Hildegard Hilmar Holger Horst Hubert Hugo Ida Ilka Ilona Ilse
Imke Ina Ines Inga Inge Ingeborg Ingo Ingrid Insa Irene Iris Irma Irmgard Isabel Isabella Ivonne Jakob Jan
Jana Janina Jannes Jannis Jasmin Jens Jessica Joachim Jochen Johann Johanna Johannes Jonas Jonathan Jörg
Jörn Josef Josephine Judith Julia Julian Juliane Julius Jürgen Jutta Kai Karen Karin Karl Karla Karsten
Katharina Kathrin Katja Katrin Kay Kerstin Kevin Kim Kirsten Klaus Konrad Konstantin Kristin Kristina Kurt
Lara Lars Laura Lea Lena Leon Leonie Lidia Lina Linda Lisa Lothar Louis Louisa Lucas Lucia Ludwig Luisa
Lukas Lutz Magdalena Maik Maike Malte Manfred Manuel Manuela Marc Marcel Marco Marcus Mareike Maren Margarete
Margit Margret Maria Marianne Marie Marina Mario Marion Mark Marko Markus Marlene Marlies Marlis Martha
Martin Martina Marvin Mathias Mathilde Matthias Max Maximilian Meike Melanie Merle Michael Michaela Miriam
Mirko Mona Monika Moritz Nadine Nadja Natalie Nicola Nicole Niklas Nils Nina Norbert Ole Olaf Oliver Oskar
Ottilie Otto Patricia Patrick Paul Paula Peter Petra Philipp Pia Rainer Ralf Ralph Regina Reiner Reinhard
Reinhold Renate Rita Robert Robin Roland Rolf Roman Ronald Rosemarie Roswitha Rüdiger Rudi Rudolf Ruth Sabine
Sabrina Samuel Sandra Sara Sarah Sascha Sebastian Siegfried Sigrid Silja Silke Silvia Simon Simone Sina Sonja
Sophia Sophie Stefan Stefanie Steffen Stephan Stephanie Susanne Sven Svenja Sylvia Tanja Tarek Tatjana Thea
Theo Theodor Theresa Thomas Thorben Thorsten Tilo Tim Timo Tina Tobias Tom Torben Torsten Udo Ulf Ulla Ulrich
Ulrike Ursula Ute Uwe Vanessa Vera Verena Veronika Viktor Viktoria Volker Walter Waltraud Waltraut Werner
Wiebke Wilfried Wilhelm Willi Wolf Wolfgang Yasmin Yvonne
""".split())

# ---------------------------------------------------------------------------
# The mandate exception
# ---------------------------------------------------------------------------

#: A sentence about the mandate itself (giving it up, the seat passing on)
#: keeps the name: such a council decision would be unintelligible otherwise.
_MANDATE_ACT = re.compile(
    r"verzicht|niedergelegt|niederleg|\blegt\w*\b.{0,80}\bnieder\b|ausgeschieden|ausscheid|\bschied\w*\b.{0,80}\baus\b"
    r"|\bscheidet\b.{0,80}\baus\b|sitzverlust|sitzübergang|mandatsverlust|nachrück|\brückt\w*\b.{0,80}\bnach\b"
    r"|nachfolg|ersatzperson|\bendete?\b", re.IGNORECASE | re.DOTALL)
_MANDATE_OBJECT = re.compile(
    r"mandat|ratssitz|\bsitz(?:es)?\b.{0,40}\b(?:stadt)?rat(?:e?s)?\b|mitgliedschaft\b.{0,160}\brat(?:e?s)?\b"
    r"|sitzverlust|sitzübergang|aus dem (?:stadt)?rat\b", re.IGNORECASE | re.DOTALL)
#: What lies outside the mandate. We do not pass on a reason like that, so a
#: sentence with one gets no exception.
_PRIVATE = re.compile(r"gesundheit|krank|beruflich|privat|famili[äe]r|persönliche\w* gr[üu]nd|umzug|umgezogen"
                      r"|verzogen|wegzug|wohnsitz|arbeitgeber|schwanger|pflege", re.IGNORECASE)
_ABBREVIATION = re.compile(
    r"(?:\b(?:Dr|Prof|Nr|Abs|St|Hr|Fr|bzw|ca|Oldb|gem|Str|stellv|geb|vgl|ggf|inkl|Art|Dipl|med|jur|Ziff|lfd|z\.\s?B|d\.\s?h|u\.\s?a"
    r"|i\.\s?V)|\b[A-ZÄÖÜ]|\b\d{1,3})\.$")
_SENTENCE_END = re.compile(r"[.!?][\"“”)\]]*(?=\s+[\"„“(\[]?[A-ZÄÖÜ0-9*#-])|\n\s*\n|\\n\\n|[.!?][\"“”)\]]*\s*$")
_SENTENCE_MAX = 600


def about_mandate(text: str) -> bool:
    """Is this about a council mandate ending or passing on — and nothing
    private?"""
    return bool(_MANDATE_ACT.search(text) and _MANDATE_OBJECT.search(text)
                and not _PRIVATE.search(text))


def _ends(text: str, start: int, stop: int) -> Iterable[re.Match[str]]:
    for m in _SENTENCE_END.finditer(text, start, stop):
        if text[m.start()] == "." and _ABBREVIATION.search(text, max(start, m.start() - 12), m.start() + 1):
            continue
        yield m


def _sentence(text: str, a: int, b: int) -> tuple[int, int, bool]:
    """The sentence around ``text[a:b]``: start, end, and whether its end is
    really in the text."""
    lower = max(0, a - _SENTENCE_MAX)
    start = lower
    for m in _ends(text, lower, a):
        if m.end() <= a:
            start = m.end()
    for m in _ends(text, b, min(len(text), b + _SENTENCE_MAX)):
        # An end at the very end of the text may be half a word of a stream.
        return start, m.end(), m.end() < len(text)
    return start, min(len(text), b + _SENTENCE_MAX), b + _SENTENCE_MAX <= len(text)


# ---------------------------------------------------------------------------
# The matcher
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Hit:
    start: int      # of the name itself, first name included
    end: int        # genitive ending included
    lead: int       # where titles in front of it begin
    genitive: bool
    compound: bool  # "Muster-Antrag"
    lock_id: str


class _Person:
    """One surname of a locked person, with the first names seen with it."""

    def __init__(self, lock_id: str, last: str, firsts: Iterable[str], bare: bool) -> None:
        self.lock_id = lock_id
        self.last = last
        self.bare = bare
        self.firsts = tuple(dict.fromkeys(f for f in firsts if f))
        self.key = _letters(last)
        self.first_keys = frozenset(_letters(w) for f in self.firsts
                                    for w in [f, *re.split(r"[\s-]+", f)] if _letters(w))
        self.initials = frozenset(f[0] for f in self.first_keys)
        self.parts = tuple(k for k in (_letters(p) for p in re.split(r"[\s-]+", last))
                           if k and k not in _PARTICLES)
        self.pattern = re.compile(
            rf"(?<!\w)(?:{_name_pattern(last)})(?P<genitive>['’´`]?s|['’´`])?(?!\w)", re.IGNORECASE)
        names = "|".join(_name_pattern(f) for f in sorted(self.firsts, key=len, reverse=True))
        initials = "|".join(re.escape(i) for i in sorted({f[0] for f in self.firsts}))
        sep = rf"(?:{_SPACE}|[._+/-]|%20)"
        self.first_before = re.compile(
            rf"(?<!\w)(?:(?:{names}){sep}+(?:[A-ZÄÖÜ]\.\s*)?|(?:{initials})\.{_SPACE}*)$",
            re.IGNORECASE) if self.firsts else None

    def needles(self) -> tuple[bytes, ...] | None:
        """ASCII pieces, lower case: a text with none of them cannot hold the
        name, not even broken at a line end. ``None`` → always look closely."""
        words = [w for w in re.split(r"[\s-]+", self.last.lower()) if w and w not in _PARTICLES]
        if len(words) >= 2:
            pieces = [words[0], words[-1]]
        else:
            word = words[0] if words else self.last.lower()
            pieces = [word[:len(word) // 2], word[len(word) // 2:]]
        out = []
        for piece in pieces:
            runs = re.findall(r"[a-z]+", re.sub(r"ae|oe|ue|ss", " ", piece))
            longest = max(runs, key=len, default="")
            if len(longest) < 2:
                return None
            # A break may fall inside the run; keep the piece whole only if
            # the other one covers that case — it does, a name breaks once.
            out.append(longest.encode())
        return tuple(out)

    def hit(self, text: str, m: re.Match[str], *, strict_case: bool) -> Hit | None:
        start, end = m.start(), m.end()
        genitive = bool(m.group("genitive"))
        before = text[max(0, start - 90):start]
        full = self.first_before.search(before) if self.first_before else None
        if full:
            start = start - len(before) + full.start()
            before = text[max(0, start - 90):start]
        after = text[end:end + 60]
        if not genitive and _PLACE_AFTER.match(after):
            return None
        compound = False
        if c := _COMPOUND_AFTER.match(after):
            # "Muster-Schmidt" is another person, "Muster-Antrag" a paper.
            if not _PAPER.match(c.group(1)):
                return None
            compound = True
        reversed_first = None
        if not full:
            if re.search(rf"\w{_HYPHEN}$", before):
                return None  # "Schmidt-Muster"
            if (word := _WORD_BEFORE.search(before)) and not _TITLE_WORD.fullmatch(word.group(1)):
                w = word.group(1)
                if w.endswith(".") and self.initials and fold(w[0]) not in self.initials:
                    return None
                if _is_first_name(w) and _letters(w) not in self.first_keys:
                    return None
            reversed_first = _FIRST_AFTER.match(after)
            if reversed_first:
                key = _letters(reversed_first.group(1))
                if key in self.first_keys:
                    end += reversed_first.end()
                    full = reversed_first
                elif _is_first_name(reversed_first.group(1)) and not _LEAD.search(before):
                    return None
        lead = _LEAD.search(before)
        if not full:
            if not self.bare:
                return None
            written = text[m.start()]
            if strict_case and not lead and written.islower() and len(self.parts) < 2:
                return None
        return Hit(start, end, start - len(before) + lead.start() if lead else start,
                   genitive, compound, self.lock_id)


def _is_first_name(word: str) -> bool:
    return any(fold(p) in _FIRST_NAMES for p in word.split("-"))


def _json_value(text: str) -> Any | None:
    """What a stored JSON text says, if it has escapes. In the written form a
    line break is a backslash and an n — right before a name that n makes it
    part of another word, and "ü" may be written as its number."""
    if not text.startswith(("[", "{")) or "\\" not in text:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def _map_strings(value: Any, change: Callable[[str], str]) -> Any:
    if isinstance(value, str):
        return change(value)
    if isinstance(value, dict):
        return {change(k): _map_strings(v, change) for k, v in value.items()}
    if isinstance(value, list):
        return [_map_strings(v, change) for v in value]
    return value


class Matcher:
    """All locked people of one version of the list."""

    def __init__(self, locks: Sequence[Lock]) -> None:
        self.locks = tuple(x for x in locks if x.status in ACTIVE and x.names)
        self.people: list[_Person] = []
        for lock in self.locks:
            by_last: dict[str, tuple[str, list[str], bool]] = {}
            for name in lock.names:
                first, last = split_name(name)
                if len(_letters(last)) < 3:
                    raise LockListError(f"lock {lock.id}: a name variant without a usable surname")
                written, firsts, bare = by_last.get(_letters(last), (last, [], False))
                # Keep the spelling with the most parts: the pattern allows
                # leaving a hyphen out, not inventing one.
                if len(re.split(r"[\s-]+", last)) > len(re.split(r"[\s-]+", written)):
                    written = last
                by_last[_letters(last)] = (written, [*firsts, first], bare or not first)
            self.people += [_Person(lock.id, last, firsts, bare) for last, firsts, bare in by_last.values()]
        needles = [p.needles() for p in self.people]
        self.needles: tuple[bytes, ...] | None = (
            None if any(n is None for n in needles)
            else tuple(dict.fromkeys(x for n in needles for x in n or ())))

    @functools.cached_property
    def final(self) -> Matcher | None:
        """Only the people whose attribution is deleted for good."""
        final = [x for x in self.locks if x.status == "final"]
        return Matcher(final) if final else None

    # -- finding ------------------------------------------------------------

    def may_contain(self, raw: bytes) -> bool:
        if self.needles is None:
            return True
        low = raw.lower()
        return any(n in low for n in self.needles) or (raw[:1] in (b"[", b"{") and b"\\u00" in raw)

    def count(self, text: str, *, shown: bool = False) -> int:
        """How often a stored text, JSON too, names a locked person; with
        ``shown`` only where it must not."""
        find = self.shown if shown else self.hits
        value = _json_value(text)
        if value is None:
            return len(find(text))
        found: list[int] = []
        _map_strings(value, lambda s: found.append(len(find(s))) or s)
        return sum(found)

    def hits(self, text: str, *, strict_case: bool = True) -> list[Hit]:
        found: list[Hit] = []
        for person in self.people:
            for m in person.pattern.finditer(text):
                if h := person.hit(text, m, strict_case=strict_case):
                    found.append(h)
        found.sort(key=lambda h: (h.start, -h.end))
        out: list[Hit] = []
        for h in found:
            if not out or h.start >= out[-1].end:
                out.append(h)
        return out

    def shown(self, text: str, *, mandate: bool = False) -> list[Hit]:
        """The hits that must not be shown — without the mandate sentences."""
        return [h for h in self.hits(text) if not self._exempt(text, h, mandate)]

    @staticmethod
    def _exempt(text: str, h: Hit, mandate: bool) -> bool:
        a, b, _ = _sentence(text, h.start, h.end)
        sentence = text[a:b]
        if about_mandate(sentence):
            return True
        # Answering "Who gave up their mandate in May?", "That was …" is part
        # of the same statement.
        return bool(mandate and not _PRIVATE.search(sentence)
                    and (_MANDATE_ACT.search(sentence) or _MANDATE_OBJECT.search(sentence)
                         or len(sentence.strip()) <= 90))

    # -- masking ------------------------------------------------------------

    def mask(self, text: str, *, mandate: bool = False) -> str:
        value = _json_value(text)
        if value is not None:
            masked = _map_strings(value, lambda s: self._mask(s, mandate=mandate))
            return text if masked == value else json.dumps(masked, ensure_ascii=False)
        return self._mask(text, mandate=mandate)

    def _mask(self, text: str, *, mandate: bool) -> str:
        out: list[str] = []
        pos = 0
        for h in self.shown(text, mandate=mandate):
            start, words = _replacement(text, h, pos)
            out += [text[pos:start], words]
            pos = h.end
        if not pos:
            return text
        out.append(text[pos:])
        return "".join(out)


def _replacement(text: str, h: Hit, floor: int) -> tuple[int, str]:
    """Where the replaced stretch begins and what stands there instead — with
    the article and case the sentence needs ("vom Ratsherrn Muster" → "von
    einem Ratsmitglied")."""
    start = max(h.lead, floor)
    titled = start < h.start
    if h.compound:
        return start, "Ratsmitglied"
    title = text[start:h.start]
    case = "genitive" if h.genitive else ""
    prefix = ""
    before = text[max(floor, start - 40):start]
    article = _ARTICLE.search(before) if titled else None
    # ", den Ratsherr Muster stellte": a relative pronoun, not an article.
    if article and re.search(r",\s*$", before[:article.start()]):
        article = None
    capital = False
    if article:
        word = article.group(1).lower()
        female = bool(_FEMALE.search(title))
        if word == "den" and re.search(r"(?:Ratsherr|Herr)\s+$", title, re.IGNORECASE):
            word = ""
        else:
            start = start - len(before) + article.start()
            before = before[:article.start()]
            capital = article.group(1)[0].isupper()
        if word == "dem":
            case = case or "dative"
        elif word == "des" or (word == "der" and female):
            case = case or "genitive"
    if prep := _PREPOSITION.search(before):
        word = prep.group(1).lower()
        if case != "genitive" or article:
            case = "dative"
        if word in _CONTRACTED and not article:
            start = start - len(before) + prep.start()
            prefix = _CONTRACTED[word] + " "
            capital = prep.group(1)[0].isupper()
    words = {"dative": "einem Ratsmitglied", "genitive": "eines Ratsmitglieds"}.get(case, "ein Ratsmitglied")
    words = prefix + words
    ahead = text[max(0, start - 3):start].rstrip(" \t")
    if capital or start == 0 or not ahead.strip() or ahead[-1] in ".!?:;\n|•*\"„»[" or ahead.endswith("\\n"):
        words = words[0].upper() + words[1:]
    return start, words


# ---------------------------------------------------------------------------
# The list
# ---------------------------------------------------------------------------

def parse(raw: str) -> list[Lock]:
    """The list from its JSON text. Anything unexpected is an error: a lock
    that silently does nothing is the failure this module exists against."""
    try:
        data = json.loads(raw)
        rows = data["locks"]
        if data["version"] != 1 or not isinstance(rows, list):
            raise ValueError("unknown version")
        locks = []
        for row in rows:
            names = tuple(" ".join(str(n).split()) for n in row["names"])
            lock = Lock(str(row["id"]), tuple(n for n in names if n), str(row["status"]), str(row["date"]))
            if lock.status not in STATUSES:
                raise ValueError("unknown status")
            if lock.status in ACTIVE and not lock.names:
                raise ValueError("an active lock without names")
            locks.append(lock)
    except (ValueError, KeyError, TypeError) as e:
        # Never the content: the message ends up in logs and alert mails.
        raise LockListError(f"the person lock list is not readable ({type(e).__name__})") from None
    if len({x.id for x in locks}) != len(locks):
        raise LockListError("the person lock list has an id twice")
    return locks


def list_path() -> Path | None:
    value = os.environ.get(ENV, "").strip()
    return Path(value).expanduser() if value else None


@dataclass
class _State:
    path: Path | None = None
    stamp: tuple[int, int] | None = None
    matcher: Matcher | None = None


_state = _State()
_guard = threading.Lock()


def matcher() -> Matcher | None:
    """The matcher for the current list, or ``None`` if nobody is locked.
    Reads the file again when it changed."""
    path = list_path()
    if path is None:
        return None
    try:
        st = path.stat()
        stamp: tuple[int, int] | None = (st.st_mtime_ns, st.st_size)
    except OSError:
        stamp = None
    with _guard:
        known = _state.path == path and _state.stamp is not None
        if known and stamp == _state.stamp:
            return _state.matcher
        try:
            if stamp is None:
                raise LockListError(f"{ENV} is set, but the list is missing or not readable")
            try:
                raw = path.read_text("utf-8")
            except OSError as e:
                raise LockListError(f"{ENV} is set, but the list is not readable ({type(e).__name__})") from None
            found = Matcher(parse(raw))
        except LockListError:
            if not known:
                raise
            _log.error("Personensperre: Liste nicht lesbar, die zuletzt gelesene gilt weiter")
            return _state.matcher
        _state.path, _state.stamp = path, stamp
        _state.matcher = found if found.people else None
        return _state.matcher


def check() -> int:
    """Read the list now; raises if it is configured but unusable. For the
    start of a service. Returns how many people are locked."""
    m = matcher()
    return len(m.locks) if m else 0


# ---------------------------------------------------------------------------
# What the outputs call
# ---------------------------------------------------------------------------

def mask(text: str | None, *, mandate: bool = False) -> str:
    """``text`` without the names of locked people. Free of charge if nobody
    is locked."""
    m = matcher() if text else None
    if m is None or not text:
        return text or ""
    return m.mask(text, mandate=mandate) if m.may_contain(text.encode("utf-8", "replace")) else text


def mask_tree(value: Any, *, mandate: bool = False) -> Any:
    """The same for a whole answer: every string in lists and dicts."""
    if matcher() is None:
        return value
    if isinstance(value, str):
        return mask(value, mandate=mandate)
    if isinstance(value, dict):
        return {k: mask_tree(v, mandate=mandate) for k, v in value.items()}
    if isinstance(value, list):
        return [mask_tree(v, mandate=mandate) for v in value]
    if isinstance(value, tuple) and type(value) is tuple:
        return tuple(mask_tree(v, mandate=mandate) for v in value)
    return value


def names_locked(text: str | None) -> bool:
    """Does the text show the name of a locked person where it must not?"""
    m = matcher() if text else None
    return bool(m and text and m.shown(text))


def is_placeholder(name: str | None) -> bool:
    return " ".join((name or "").split()).lower() == PLACEHOLDER.lower()


def text_factory(m: Matcher | None = None) -> Callable[[bytes], Any]:
    """For ``sqlite3.Connection.text_factory``: every text read from the
    database, without the names of locked people. ``str`` if nobody is."""
    m = m or matcher()
    if m is None:
        return str
    may_contain, apply = m.may_contain, m.mask

    def read(raw: bytes) -> str:
        text = raw.decode("utf-8", "replace")
        return apply(text) if may_contain(raw) else text
    return read


# ---------------------------------------------------------------------------
# Questions
# ---------------------------------------------------------------------------

_PERSON_SIGN = re.compile(
    r"\b(?:herrn?|frau|ratsherrn?|ratsfrau|ratsmitglied|dr|politiker\w*|person|wer (?:ist|war)|ueber"
    r"|(?:ge)?sag\w*|aeusser\w*|geaeussert|mein\w*|gemeint|(?:ge)?forder\w*|(?:ge)?frag\w*|anfrage\w*|antra\w*|antrae\w*"
    r"|beantrag\w*|(?:ge)?red\w*|sprich\w*|sprach|gesproch\w*|(?:ge|ab|zu|abge|zuge)?stimm\w*|position\w*"
    r"|haltung|beitrag|beitraeg\w*|wortbeitr\w*|wortmeld\w*|kritisier\w*|vorgeschlag\w*|gemacht|getan|aktiv"
    r"|engagier\w*|profil|lebenslauf|partei|fraktion|fass\w*|zusammenfass\w*|ueberblick|uebersicht|von)\b")
_FOLLOW_UP = re.compile(
    r"\b(?:er|ihm|ihn|sein(?:e[mnrs]?)?|dessen|selbe\w*|derselbe\w*|dieselbe\w*|die person|der person"
    r"|diese[rn]? (?:person|mann|frau|politiker\w*|abgeordnete\w*)|dieses ratsmitglied\w*|das ratsmitglied"
    r"|der ratsherr\w*|die ratsfrau)\b")
_FOLLOW_UP_WEAK = re.compile(r"\b(?:sie|ihr(?:e[mnrs]?)?|deren)\b")
_SAYS = re.compile(
    r"\b(?:gesagt|sagte?|sagt|gemacht|macht|getan|gefordert|fordert\w*|gefragt|fragte|gemeint|meint\w*|geaeussert"
    r"|gestimmt|abgestimmt|stimmte|beantragt|eingebracht|vorgeschlagen|kritisiert|gesprochen|sprach|geredet"
    r"|aktiv|partei|fraktion|amt|aemter|ausschuesse?n?|engagiert|redet|sitzt|sass)\b")
_ELLIPSIS = re.compile(r"^(?:und |auch |noch |sonst |was noch|was sonst|mehr\b|weiter\b|erzaehl|genauer)")


def _tokens(question: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", fold(question))


def _distance(a: str, b: str, limit: int) -> int:
    """Edits between two words, swapped neighbours count once."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    two: list[int] = []
    one = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        row = [i]
        for j, y in enumerate(b, 1):
            cost = min(one[j] + 1, row[j - 1] + 1, one[j - 1] + (x != y))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                cost = min(cost, two[j - 2] + 1)
            row.append(cost)
        if min(row) > limit:
            return limit + 1
        two, one = one, row
    return one[-1]


def _tolerance(key: str) -> int:
    return 0 if len(key) < 5 else 1 if len(key) < 9 else 2


_PLACE_TOKEN = re.compile(fold(_PLACES).replace("str\\.", "str"))


def _fuzzy(question: str, person: _Person, known: Callable[[], frozenset[str]]) -> bool:
    """Is the person meant despite a typo ("Mustrefrau", "muster frau")?"""
    tokens = _tokens(question)
    text = " ".join(tokens)
    signed = _PERSON_SIGN.search(text) is not None
    wanted = [person.key] if person.bare else []
    for i in range(len(tokens)):
        for n in (1, 2, 3):
            window = tokens[i:i + n]
            if len(window) < n:
                break
            if i + n < len(tokens) and _PLACE_TOKEN.fullmatch(tokens[i + n]):
                continue
            joined = "".join(window)
            first = i > 0 and any(
                _distance(tokens[i - 1], f, _tolerance(f)) <= _tolerance(f) for f in person.first_keys)
            if first:
                # With the first name in front, one part of a double surname
                # is enough ("Erika Muster" for Erika Muster-Beispiel).
                candidates: Iterable[str] = (person.key, *person.parts)
            elif i > 0 and tokens[i - 1] in _FIRST_NAMES:
                continue
            else:
                candidates = wanted
            for key in candidates:
                limit = _tolerance(key)
                if n > 1 and key != person.key:
                    continue
                d = _distance(joined, key, limit)
                if d > limit or (d and joined[:1] != key[:1]):
                    continue
                if d and (joined in known() or (first and tokens[i - 1] + joined in known())):
                    continue  # someone else is called exactly that
                if first and key != person.key and tokens[i - 1] + joined in known():
                    continue
                if not d and key == person.key and (first or len(key) >= 6 or signed):
                    return True
                if first or len(key) >= 9 or signed:
                    return True
    return False


def _names_person(question: str, m: Matcher, known: Callable[[], frozenset[str]]) -> bool:
    for h in m.hits(question, strict_case=False):
        word = question[h.start:h.end]
        # "ist die sitzung zu lang" — a surname that is also a word.
        if word[:1].isupper() or len(_letters(word)) >= 6 or _PERSON_SIGN.search(" ".join(_tokens(question))):
            return True
    return any(_fuzzy(question, p, known) for p in m.people)


def search_blocked(words: str | None) -> bool:
    """Do search words name a locked person? The stores ask before the words
    meet SQL: a ``LIKE`` runs over the rows as they are stored, and a list of
    everything that mentions somebody is a collected picture of them too."""
    m = matcher() if words else None
    if m is None or not words:
        return False
    return any(words[h.start:h.end][:1].isupper() or len(_letters(words[h.start:h.end])) >= 6
               for h in m.hits(words, strict_case=False))


def _known_keys(names: Iterable[str]) -> frozenset[str]:
    """Surnames and full names of everybody else, folded, letters only."""
    out: set[str] = set()
    for name in names:
        first, last = split_name(name)
        out.add(_letters(last))
        for f in re.split(r"[\s-]+", first):
            out.add(_letters(f) + _letters(last))
    return frozenset(out - {""})


def question_blocked(question: str | None, history: Sequence[dict] | None = None,
                     others: Callable[[], Iterable[str]] | None = None) -> bool:
    """Does the question ask about a locked person?

    ``history`` are the turns before (``question``, ``answer``), oldest
    first: "What else did they say?" right after a question about the person
    is one too. ``others`` names everybody who may be asked about; it is only
    called when a typo has to be told apart from a similar name."""
    m = matcher() if question else None
    if m is None or not question:
        return False
    locked = {k for p in m.people for k in (p.key, *(f + p.key for f in p.first_keys))}

    @functools.cache
    def known() -> frozenset[str]:
        try:
            return _known_keys(others() if others else ()) - locked
        except Exception:  # noqa: BLE001 — without the register the typo rule just stays strict
            _log.exception("Personensperre: Namensregister nicht lesbar")
            return frozenset()

    if _names_person(question, m, known):
        return True
    if not history:
        return False
    last = history[-1]
    answer = str(last.get("answer") or "")
    before = str(last.get("question") or "")
    gated = NEUTRAL_REPLY in answer
    if not (gated or m.hits(answer) or _names_person(before, m, known)):
        return False
    text = " ".join(_tokens(question))
    if _FOLLOW_UP.search(text):
        return True
    if _FOLLOW_UP_WEAK.search(text) and _SAYS.search(text):
        return True
    return bool(_ELLIPSIS.search(text) and (len(text.split()) <= 5))


def clean_history(history: Sequence[dict] | None) -> list[dict]:
    """The turns as a model may see them: no turn about a locked person, and
    no name of one in the rest."""
    turns = list(history or [])
    m = matcher()
    if m is None:
        return turns
    out = []
    for turn in turns:
        if NEUTRAL_REPLY in str(turn.get("answer") or "") or m.hits(
                str(turn.get("question") or ""), strict_case=False):
            continue
        out.append(mask_tree(turn))
    return out


def slug_locked(slug: str | None) -> bool:
    """Is this the address of a locked person's page?"""
    m = matcher() if slug else None
    if m is None or not slug:
        return False
    words = [w for w in re.split(r"[^a-z0-9]+", fold(slug))
             if w and w not in {"dr", "prof", "med", "herr", "frau", "ratsherr", "ratsfrau", "dipl", "ing"}]
    key = "".join(words)
    return any(key == f + p.key or (p.bare and key == p.key)
               for p in m.people for f in {_letters(x) for x in p.firsts} | p.first_keys)


# ---------------------------------------------------------------------------
# Answers that arrive piece by piece
# ---------------------------------------------------------------------------

#: Words that may begin the replaced stretch ("vom Ratsherrn Dr. …").
_LEAD_WORDS = tuple(fold(w) for w in """
der die den dem des vom zum zur beim von mit bei zu nach aus seit gegenüber laut gemäß samt nebst
Ratsherrn Ratsfrau Ratsmitglieds Herrn Frau RH RF Rh. Rf. Hr. Fr. Dr. Prof. Dipl. med. jur. phil. MdL MdB
Stadtrat Stadträtin Stadtratsmitglied Bürgermeisterin Bürgermeisters Oberbürgermeister Altbürgermeister
Beigeordneter Beigeordneten Abgeordneter Abgeordneten stellv. stellvertretender stellvertretenden
Ausschussvorsitzender Ausschussvorsitzenden Ratsvorsitzender Ratsvorsitzenden Fraktionsvorsitzender
Fraktionsvorsitzenden Gruppenvorsitzender Gruppenvorsitzenden Vorsitzender Vorsitzenden Fraktionssprecherin
Gruppensprecherin Sprecherin Sprechers Kollegen Kollegin Antragstellerin Antragstellers
""".split())


class StreamMask:
    """:func:`mask` for a text that arrives in pieces.

    A name can be split between two pieces, and whether a sentence is about
    the mandate shows only at its end. So the last word stays back as long as
    it could be the beginning of a name, and a sentence with a name as long as
    it is not complete. Everything else passes at once."""

    def __init__(self, *, mandate: bool = False) -> None:
        self._m = matcher()
        self._mandate = mandate
        self._raw = ""
        self._sent = 0      # how much of the masked text went out

    def feed(self, piece: str) -> str:
        if self._m is None:
            return piece
        self._raw += piece
        return self._out(self._safe())

    def flush(self) -> str:
        """The rest, once the text is complete."""
        return "" if self._m is None else self._out(len(self._raw))

    def _out(self, cut: int) -> str:
        assert self._m is not None
        text = self._m.mask(self._raw[:cut], mandate=self._mandate)
        new = text[self._sent:]
        self._sent = max(self._sent, len(text))
        return new

    def _safe(self) -> int:
        """Up to where the text can no longer change through what follows."""
        assert self._m is not None
        raw, cut = self._raw, len(self._raw)
        for h in self._m.hits(raw):
            if not _sentence(raw, h.start, h.end)[2]:
                cut = min(cut, self._back(h.lead))
                break
        if cut < len(raw):
            return cut
        # Names begin within the last few words.
        words = [(w.start(), w.group()) for w in re.finditer(r"\S+", raw[-160:])]
        offset = max(0, len(raw) - 160)
        for i in range(len(words)):
            if self._may_begin([w for _, w in words[i:]], ended=raw[-1:].isspace()):
                return offset + words[i][0]
        return cut

    def _back(self, pos: int) -> int:
        """Take the article or preposition in front along."""
        m = re.search(r"(?:\S+\s+){1,2}$", self._raw[max(0, pos - 40):pos])
        return pos - len(m.group()) if m else pos

    def _may_begin(self, words: list[str], *, ended: bool) -> bool:
        """Can these last words be the beginning of a name with its titles?"""
        assert self._m is not None
        for person in self._m.people:
            state = list(words)
            while state and (len(state) > 1 or ended) and fold(state[0].strip("„\"(*[")) in _LEAD_ALL:
                state.pop(0)
            if not state:
                return True
            rest = "".join(_letters(w) for w in state)
            if not rest:
                continue
            last_partial = not ended
            if len(state) == 1 and last_partial and any(w.startswith(fold(state[0].strip("„\"(*["))) for w in _LEAD_ALL):
                return True
            targets = [person.key, *(_letters(f) + person.key for f in person.firsts),
                       *(f + person.key for f in person.initials)]
            if any(t.startswith(rest) for t in targets):
                return True
        return False


_LEAD_ALL = frozenset(_LEAD_WORDS) | frozenset(
    {"ratsherr", "ratsmitglied", "herr", "dr", "prof", "buergermeister", "sprecher", "fraktionssprecher",
     "vorsitzende", "ausschussvorsitzende", "ratsvorsitzende", "fraktionsvorsitzende", "beigeordnete",
     "abgeordnete", "kollege", "antragsteller", "stellvertretende", "gruppensprecher"})
