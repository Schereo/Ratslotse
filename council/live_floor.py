"""Who holds the floor in a running council session — read from the chair's words.

The chair announces nearly every change and closes it by name: "Besten Dank,
Herr Beerheide. Jetzt wäre Frau Averbeck dran und danach Herr Butzin." That is
three facts in one breath: who just spoke, who speaks now, who comes next. The
model in ``council/livetracker.py`` answers one question per window (who speaks
at the end of it) and mixed these up. Measured against hand labels
(``eval/cases_live_speakers.json``) the public live card showed the right name
for 59 % of the speaking time on 21.12.2026, a wrong one for 11 %.

This module reads the formulas without a model:

- **call** — "jetzt wäre Herr X dran", "Frau Y, bitte", "Herr Z hat sich
  gemeldet". The first person called speaks; whoever follows "danach", "dann"
  or "und" is only queued.
- **thanks** — "Besten Dank, Herr X." closes a speech and *confirms or corrects*
  the name it was filed under. Turns are shared objects, so whoever kept a
  ``Passage`` sees the corrected name (``ClaimWatch`` renames stored claims).
- **guests** — residents asking questions are never matched to a council member,
  however similar the name sounds.
- **by hand** — somebody watching may say who speaks (``set_by_hand``). That
  beats the chair's words for this speech, and a name the chair's call came
  through as is understood from then on.

Two rules keep names safe: "Herr"/"Frau" must fit the person (the minutes say
which, ``CouncilStore.salutations``), and when the signs contradict each other
there is no name. A missing name is a gap; a wrong one puts words into somebody's
mouth.

Deliberately no recognition of faces or voices: that would be biometric data
(Art. 9 GDPR), residents stand at the same lectern, and the broadcast shows no
name captions that could be read instead.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field, replace

#: Seconds after a call in which thanks and salutations belong to the opening of
#: the speech ("Vielen Dank, Herr Vorsitzender"), not to its end.
OPENING_SECONDS = 25.0
#: How long after "die nächste Einwohnerfrage" the next call means a resident —
#: on 21.12.2026 it took 41 seconds until somebody had come down to the lectern.
GUEST_DUE_SECONDS = 90.0
#: A window for the fact check closes with the first complete sentence after this many
#: characters (about ten seconds of speech), at the latest after ``WINDOW_MAX_CHARS``.
WINDOW_CHARS = 160
WINDOW_MAX_CHARS = 700
#: How long after a closing sign the chair is assumed to be speaking.
CHAIR_SECONDS = 25.0
#: Somebody watching needs about this long to notice a change and pick the name.
HAND_REACH_SECONDS = 20.0
#: Similarity (0–1) from which a heard surname counts as a person …
MATCH_MIN = 0.76
#: … how far ahead of the runner-up it has to be …
MATCH_MARGIN = 0.06
#: … and the lower bar for somebody the chair has just put on the list.
EXPECTED_MIN = 0.55

_OFFICE_WORDS = (r"Oberbürgermeister(?:in)?|Bürgermeister(?:in)?|(?:Erste[r]?\s+)?Stadtr(?:at|ätin)|"
                 r"Stadtbaur(?:at|ätin)|Ratsherrn?|Ratsfrau|Kolleg(?:e|en|in)")
_CHAIR_WORDS = r"(?:Rats|Ausschuss)?[Vv]orsitzende[rn]?"
_NAME_WORD = r"[A-ZÄÖÜ][a-zäöüßé]+(?:-[A-ZÄÖÜ][a-zäöüßé]+)*"
#: "Herr Dr. Büsselmann", "Frau M. Zuma", "Herrn Butzin", "Herr Oberbürgermeister".
_MENTION_RE = re.compile(
    rf"\b(?P<sal>Herrn?|Frau)\s+(?:(?:Dr|Prof)\.?\s+)*"
    rf"(?:(?P<chair>{_CHAIR_WORDS})\b|(?P<office>{_OFFICE_WORDS})\b\s*)?"
    rf"(?:(?:Dr|Prof|[A-ZÄÖÜ])\.?\s+)*(?P<name>{_NAME_WORD}(?:\s+{_NAME_WORD})?)?")
_ABBREVIATION_RE = re.compile(r"\b(Dr|Prof|bzw|ca|Nr|Abs|[A-ZÄÖÜ])\.\s")

_THANKS_BEFORE_RE = re.compile(r"\b(?:dank|danke|dankeschön)\b[\s,.]{0,3}$", re.I)
_THANKS_ONLY_RE = re.compile(
    r"^(?:ja|okay|gut|so|genau)?[\s,]*(?:ein\s+)?(?:\w+\s+)?(?:dank|danke|dankeschön)(?:\s+schön)?\s*[.!]?$", re.I)
_THANKS_START_RE = re.compile(
    r"^(?:(?:ja|okay|gut|so|genau)[\s,]*)*(?:ein\s+)?(?:\w+\s+)?(?:dank|danke)\b", re.I)
#: This one is the chair whenever it comes: "Okay, besten Dank, meine sehr verehrten …".
_CHAIR_THANKS_RE = re.compile(r"\bbesten\s+Dank,?\s+meine\b", re.I)
_NEXT_BEFORE_RE = re.compile(r"\b(?:danach|dann|anschließend|später|und)\b[^,;]{0,28}$", re.I)
_NEXT_AFTER_RE = re.compile(r"^,?\s*(?:danach|dann\s+bitte|anschließend)\b", re.I)
_NEXT_START_RE = re.compile(r"^(?:und\s+)?(?:dann|danach|anschließend)\b", re.I)
#: Only filler between "jetzt" and the name — "ihr könnt jetzt den Beitrag von Herrn
#: Schilling unterschreiben" calls nobody.
_NOW_BEFORE_RE = re.compile(
    r"\bjetzt(?:\s+(?:wäre|ist|hat|hätte|kommt|käme|gehört|fällt|bleibt|würde|sich|noch|aber|auch|da|dann|gleich"
    r"|erst|erstmal|mal|nochmal|zunächst|einmal|bitte))*\s*$", re.I)
_RAISED_RE = re.compile(r"\bsich\b.{0,40}\bgemeldet\b(?!,?\s+aber\b)", re.I)
_RAISED_NOW_RE = re.compile(r"\bjetzt\b.*\bgemeldet\b", re.I)
_TURN_AFTER_RE = re.compile(r"^[^.?!]{0,45}\b(?:dran|das\s+Wort)\b", re.I)
_PLEASE_BEFORE_RE = re.compile(r"\bbitte(?:\s*schön)?[\s,]*$", re.I)
_PLEASE_AFTER_RE = re.compile(r"^(?:,[^.?!,]{0,40})?,?\s*(?:jetzt\s+|noch\s+|dann\s+)?bitte(?:\s*schön|n)?\b", re.I)
_ASKED_RE = re.compile(r"^,?\s*(?:wollen|möchten|kommen)\s+Sie\b|^\s*(?:\w+\s+){0,2}bitten\b", re.I)
_ASKED_BEFORE_RE = re.compile(r"^(?:\w+\s+)?(?:wollen|möchten)\s+Sie\b[^.?!]{0,60}$", re.I)
_ALONE_AFTER_RE = re.compile(r"^\s*(?:auch|noch|zunächst(?:\s+(?:ein)?mal)?|bitte)?\s*[.?!]?$", re.I)
#: A call whose name came through as some other word: "Tumme bitte."
_SHORT_CALL_RE = re.compile(rf"^{_NAME_WORD},?\s+bitte\b.{{0,8}}$")
_GUEST_RE = re.compile(
    r"\bnach\s+vorne\b|\bstellen\s+(?:Sie\s+)?Ihre\b.{0,20}\bFragen?\b|\bFragen?\s+(?:zu\s+)?stellen\b"
    r"|\bNachfragen\b|\bFragesteller|\bPlatz\s+nehmen\b", re.I)
#: The chair turns to a question of a resident. Whoever is called next is a guest,
#: also with the surname of a council member — on 30.11.2026 one was.
_GUEST_DUE_RE = re.compile(
    r"\bEinwohnerfragen?\s+(?:liegen\s+)?vor\b|\bdie\s+Einwohnerfragestunde\s*\.?$"
    r"|\b(?:erste|zweite|dritte|vierte|fünfte|nächste|letzte|weitere)[nr]?\s+Einwohnerfragen?\b"
    r"|\bkommen\s+wir\b[^.?!]{0,30}\bzur\s+(?:nächsten|letzten)\s+Frage\b", re.I)
_PROCEDURE_RE = re.compile(
    r"\b(?:Abstimmung\s+kommen|bitte\s+ich\s+(?:jetzt\s+)?(?:mit\s+dem|um\s+das|ums|um)\s+Handzeichen"
    r"|keine\s+weiteren\s+Wortmeldungen|Redeliste\s+ist|Gibt\s+es\s+(?:dort\s+|da\s+|noch\s+)*"
    r"(?:Gegenstimmen|Enthaltung|weitere\s+(?:Wortmeldung|Anfragen)|Wortmeldung|Redebedarf|Aussprachebedarf)"
    r"|(?:kommen\s+wir|wir\s+kommen|sind\s+wir)\s+(?:jetzt\s+|dann\s+|schon\s+|gleich\s+)*(?:bei|zu[mr]?)\s+"
    r"(?:Punkt|Tagesordnung|TOP|nächsten))", re.I)
_CHAIR_ASKS_RE = re.compile(
    r"\b(?:Wortmeldung|Redebedarf|Aussprachebedarf|Gesprächsbedarf|Aussprache|Anfragen\s+und\s+Anregungen"
    r"|weitere\s+Anfragen)", re.I)
_OPENING_RE = re.compile(
    r"\bsehr\s+geehrte|^(?:ja,?\s*)?(?:liebe[rs]?|meine\s+sehr|guten\s+(?:Abend|Tag)|(?:Herr|Frau)\s+"
    rf"(?:{_CHAIR_WORDS}|Oberbürgermeister))\b", re.I)
#: Only somebody other than the chair says "Herr Vorsitzender".
_TO_CHAIR_RE = re.compile(rf"\b(?:Herr|geehrte[r]?|[Ll]iebe[r]?)\s+{_CHAIR_WORDS}\b")


# ------------------------------------------------------------------- names

def sound(word: str) -> str:
    """Reduce a German surname to roughly how it sounds: the recognition writes
    "Barg", "Bark" and "Barth" for Baak, "Hover" for Howad."""
    s = (word or "").lower().replace("ß", "ss")
    for a, b in (("ph", "f"), ("th", "t"), ("dt", "t"), ("ck", "k"), ("tz", "z"), ("sch", "$"),
                 ("äu", "oi"), ("eu", "oi"), ("ei", "ai"), ("ey", "ai"), ("ay", "ai"), ("ie", "i"),
                 ("ä", "e"), ("ö", "o"), ("ü", "i"), ("y", "i"), ("v", "w"), ("f", "w"), ("c", "k")):
        s = s.replace(a, b)
    s = re.sub(r"[^a-z$]", "", s)
    s = re.sub(r"(?<=[aeiou])h", "", s)
    s = re.sub(r"er$", "a", s)
    s = re.sub(r"(?<=[aeiou])r(?=[^aeiou]|$)", "", s)
    s = re.sub(r"(.)\1+", r"\1", s)
    return s[:-1] + {"b": "p", "d": "t", "g": "k"}.get(s[-1:], s[-1:]) if s else s


def _similar(a: str, b: str) -> float:
    a, b = a.lower().replace("ß", "ss"), b.lower().replace("ß", "ss")
    if a == b:
        return 1.0
    spelled = difflib.SequenceMatcher(None, a, b).ratio()
    spoken = difflib.SequenceMatcher(None, sound(a), sound(b)).ratio()
    # Sounding alike is weaker evidence than being spelled alike, never 1.0.
    return min(0.99, max(spelled, spoken * 0.97))


@dataclass(frozen=True)
class Person:
    name: str
    party: str | None = None
    #: "Herr" | "Frau" | None when the minutes do not say.
    salutation: str | None = None
    #: "Oberbürgermeister", "Stadtrat" … | None
    office: str | None = None
    #: Presides over the session: calls others, is never called.
    chair: bool = False

    @property
    def surname(self) -> str:
        return self.name.split()[-1]


@dataclass(frozen=True)
class Mention:
    start: int
    end: int
    salutation: str | None
    name: str | None
    office: str | None = None
    chair: bool = False
    #: The heard name joined with the word after it ("Beer heute" → Beerheide).
    joined: str | None = None


def resolve(mention: Mention, people: list[Person], expected: tuple[str, ...] = (),
            aliases: dict[tuple[str | None, str], Person] | None = None) -> Person | None:
    """The person a heard name means, or ``None`` if that is not certain."""
    if mention.chair:
        return None
    if aliases and mention.name:
        known = aliases.get((mention.salutation, sound(mention.name.split()[-1])))
        if known is not None:
            return known
    pool = [p for p in people if not p.chair
            and not (mention.salutation and p.salutation and p.salutation != mention.salutation)]
    if not mention.name:
        if not mention.office:
            return None
        holders = [p for p in pool if p.office and p.office.lower() == mention.office.lower()]
        return holders[0] if len(holders) == 1 else None
    heard = [mention.name.split()[-1], *([mention.joined] if mention.joined else [])]
    scored = sorted(((max(_similar(h, p.surname) for h in heard), p) for p in pool),
                    key=lambda x: -x[0])
    if not scored:
        return None
    for name in expected:
        score, person = next(((s, p) for s, p in scored if p.name == name), (0.0, None))
        if person and score >= EXPECTED_MIN and score >= scored[0][0] - 0.15:
            return person
    best, person = scored[0]
    if best < MATCH_MIN:
        return None
    rivals = [p for s, p in scored[1:] if s > best - MATCH_MARGIN and s >= MATCH_MIN]
    if rivals and best < 1.0:
        return None
    if any(p.surname == person.surname for p in rivals):
        # Same surname, and "Herr"/"Frau" did not decide: a first name may.
        first = mention.name.split()[0]
        named = [p for p in (person, *rivals) if first in p.name.split()[:-1]]
        return named[0] if len(named) == 1 else None
    return person


def mentions(sentence: str, people: list[Person]) -> list[Mention]:
    """Every "Herr/Frau …" of a sentence, plus a bare surname right after thanks."""
    out: list[Mention] = []
    for m in _MENTION_RE.finditer(sentence):
        if not (m["name"] or m["office"] or m["chair"]):
            continue
        follow = re.match(r"\s+([a-zäöü]{3,8})\b", sentence[m.end():])
        last = (m["name"] or "").split()[-1] if m["name"] else ""
        out.append(Mention(m.start(), m.end(), "Frau" if m["sal"] == "Frau" else "Herr", m["name"],
                           re.sub(r"\s+", " ", m["office"]).strip() if m["office"] else None,
                           bool(m["chair"]), last + follow[1] if last and follow else None))
    surnames = {p.surname for p in people if not p.chair}
    for m in re.finditer(rf"\b(?:[Dd]ank,?|sich)\s+({_NAME_WORD})", sentence):
        if m[1] in surnames and not any(o.start <= m.start(1) < o.end for o in out):
            out.append(Mention(m.start(1), m.end(1), None, m[1]))
    return sorted(out, key=lambda o: o.start)


def sentences(text: str) -> list[tuple[int, str]]:
    """``(offset, sentence)`` — "Dr." does not end a sentence."""
    masked = _ABBREVIATION_RE.sub(lambda m: m[0].replace(".", "\0"), text)
    out, pos = [], 0
    for m in re.finditer(r"[^.!?]+[.!?]*\s*", masked):
        body = text[m.start():m.end()]
        if body.strip():
            out.append((m.start() + len(body) - len(body.lstrip()), body.strip()))
        pos = m.end()
    if pos < len(text) and text[pos:].strip():
        out.append((pos, text[pos:].strip()))
    return out


# ------------------------------------------------------------------- floor

@dataclass
class Turn:
    """One stretch in which the same person (or nobody named) has the floor."""

    since: float
    kind: str                      # member | guest | unknown | chair
    person: Person | None = None
    until: float | None = None
    evidence: str = ""
    #: Named by the chair's thanks, not only by the call.
    confirmed: bool = False
    #: Second at which somebody watching named the speaker; no sign heard changes it.
    by_hand: float | None = None
    #: How the call came through ("Herr", sound of "Barth") — key into ``aliases``.
    heard_as: tuple[str | None, str] | None = None

    @property
    def speaker(self) -> str | None:
        return self.person.name if self.kind == "member" and self.person else None

    @property
    def party(self) -> str | None:
        return self.person.party if self.kind == "member" and self.person else None


@dataclass
class Passage:
    """One transcript segment and the turns its parts belong to. A segment often
    holds the end of one speech and the call of the next."""

    seconds: float
    text: str
    #: ``(offset, turn)`` in order; empty when nobody follows the floor.
    turns: list[tuple[int, Turn]] = field(default_factory=list)

    def turn_at(self, offset: int = 0) -> Turn | None:
        return next((turn for pos, turn in reversed(self.turns) if pos <= offset), None)


class SentenceWindows:
    """Groups utterances into windows that end where a sentence ends.

    The live card works in fixed windows of 15 seconds and waits another six for
    stragglers: too slow for a correction, and a sentence across the border was
    lost to both sides. Here a window closes as soon as enough has been said and
    the last sentence is complete.
    """

    def __init__(self) -> None:
        self._pending: list[Passage] = []

    def add(self, passage: Passage) -> list[Passage]:
        """Take one utterance; returns the window it completes, else nothing."""
        if passage.text.strip():
            self._pending.append(passage)
        chars = sum(len(p.text) for p in self._pending)
        text = passage.text.rstrip()
        # "…" is how the recognition marks a sentence that goes on.
        ends = text[-1:] in tuple(".?!") and not text.endswith("..")
        return self._take() if chars >= WINDOW_MAX_CHARS or (ends and chars >= WINDOW_CHARS) else []

    def flush(self, before: float) -> list[Passage]:
        """What still waits, if nothing was said since ``before``: the speaker has paused."""
        return self._take() if self._pending and self._pending[-1].seconds < before else []

    def _take(self) -> list[Passage]:
        taken, self._pending = self._pending, []
        return taken


@dataclass
class _Call:
    mention: Mention
    person: Person | None
    strength: int
    guest: bool = False


@dataclass
class ChairFloor:
    """Feed transcript segments in order; ask who speaks at any point."""

    people: list[Person]
    turns: list[Turn] = field(default_factory=lambda: [Turn(0.0, "chair")])
    queue: list[Person] = field(default_factory=list)
    #: Misheard surnames learned this evening: "Herr Barth" thanked at the end of a
    #: speech Herr Baak was called for means Baak from then on.
    aliases: dict[tuple[str | None, str], Person] = field(default_factory=dict)
    _closed_at: float = -1e9
    #: Announced as next while the running turn began.
    _next: Person | None = None
    #: Unnamed thanks inside the running turn — where a change went unheard.
    _pauses: list[float] = field(default_factory=list)
    _asked_at: float = -1e9
    _guest_due_at: float = -1e9
    #: The last passages, to move them to another turn after a correction.
    _passages: list[Passage] = field(default_factory=list)
    #: Has the chair called anybody yet? Until then nothing is known here.
    heard: bool = False
    #: How often the thanks confirmed a name, supplied or changed one, or
    #: contradicted the call — the share says how well this evening is understood.
    stats: dict[str, int] = field(default_factory=lambda: {
        "turns": 0, "unnamed": 0, "confirmed": 0, "named_by_thanks": 0, "contradicted": 0})

    @property
    def current(self) -> Turn:
        return self.turns[-1]

    # ---------------------------------------------------------- questions

    def at(self, seconds: float) -> Turn:
        """The turn running at ``seconds`` of the recording."""
        return next((t for t in reversed(self.turns) if t.since <= seconds), self.turns[0])

    # ------------------------------------------------------------ feeding

    def feed(self, segments: list[tuple[float, str]]) -> list[Passage]:
        """Read the next segments; returns them with their turns."""
        out: list[Passage] = []
        for t, body in segments:
            passage = Passage(float(t), str(body or ""), [(0, self.current)])
            self._passages.append(passage)
            if self.current.by_hand is not None and passage.seconds <= self.current.by_hand:
                # Said before somebody named the speaker, heard after: nothing new in it.
                out.append(passage)
                continue
            parts = sentences(passage.text)
            for i, (offset, sentence) in enumerate(parts):
                before = self.current
                self._sentence(passage.seconds, sentence, first=i == 0,
                               rest=" ".join(s for _, s in parts[i + 1:]), whole=passage.text)
                if self.current is not before:
                    passage.turns.append((offset, self.current))
            out.append(passage)
        del self._passages[:-400]
        return out

    def _resolve(self, mention: Mention, *expected: Person | None) -> Person | None:
        return resolve(mention, self.people, tuple(p.name for p in expected if p), self.aliases)

    def _sentence(self, t: float, sentence: str, *, first: bool, rest: str, whole: str) -> None:
        turn = self.current
        age = t - turn.since
        chairing = turn.kind == "chair" or t - max(self._closed_at, self._asked_at) <= CHAIR_SECONDS
        found = mentions(sentence, self.people)
        thanked: Mention | None = None
        if found and _THANKS_BEFORE_RE.search(sentence[:found[0].start]):
            thanked = found[0]
        calls, queued = self._calls(sentence, found, thanked, rest)
        best = max(calls, key=lambda c: c.strength, default=None)
        if _GUEST_DUE_RE.search(sentence) and (chairing or turn.kind != "member"):
            self._guest_due_at = -1e9 if "schließ" in sentence else t
        guest_due = t - self._guest_due_at <= GUEST_DUE_SECONDS
        if guest_due:
            queued = []
            if best is not None:
                best = replace(best, person=None, guest=True)

        unheard = (turn.kind != "chair" and age > OPENING_SECONDS and t - self._closed_at <= CHAIR_SECONDS
                   and _OPENING_RE.search(sentence)) \
            or (turn.kind == "chair" and _TO_CHAIR_RE.search(sentence))
        if unheard and not (best and best.strength == 3):
            # Somebody new is speaking and the call was not understood: it is whoever was
            # announced as next during the last speech; the thanks will confirm it.
            # After a pause of the chair nobody was "next" yet: "und dann Frau X" named the second.
            person = self._next if turn.kind != "chair" and not guest_due else None
            kind = "guest" if guest_due else "member" if person else "unknown"
            self._switch(Turn(t, kind, person, evidence=sentence[:120]))
            self.queue = [p for p in self.queue if p != person]
            return
        if thanked is not None and thanked.chair:
            return  # "Vielen Dank, Herr Vorsitzender" is a speaker beginning, never the end.
        if thanked is not None:
            person = self._resolve(thanked, turn.person, *self.queue)
            goes_on = bool(best or _NEXT_START_RE.search(rest) or _NOW_BEFORE_RE.search(rest[:60])
                           or _PROCEDURE_RE.search(whole) or self._calls_follow(rest))
            if self._closes(turn, person, age, first, goes_on, bool(thanked.salutation)):
                if person and person in self.queue and turn.person and person != turn.person:
                    # "Besten Dank, jetzt Herr Baak und dann noch Frau Woltmann" arrives as
                    # "Besten Dank, Herr Barth und dann noch …": the queue tells it apart.
                    self._open(t, _Call(thanked, person, 3), sentence)
                    self._enqueue(queued)
                    return
                self._close(t, person, thanked, bool(_GUEST_RE.search(rest)))
                chairing = True
        elif _CHAIR_THANKS_RE.search(sentence):
            self._end(t)
        elif _THANKS_ONLY_RE.match(sentence) and age > OPENING_SECONDS:
            self._closed_at = t
            self._pauses.append(t)
            chairing = True

        if best is None and chairing and self._next and _SHORT_CALL_RE.match(sentence):
            best = _Call(Mention(0, 0, None, None), self._next, 2)  # "Tumme bitte." for Frau Nzume
        if best is not None and self._accept(best, turn, chairing, age, whole):
            self._open(t, best, sentence)
            self._enqueue(queued)
            return
        if queued and (chairing or t - self.current.since <= OPENING_SECONDS):
            self._enqueue(queued)
        if _PROCEDURE_RE.search(sentence) and age > OPENING_SECONDS / 2:
            self._end(t)
            self.queue = []
        if _CHAIR_ASKS_RE.search(sentence) and self.current.kind != "member":
            self._asked_at = t

    def _calls(self, sentence: str, found: list[Mention], thanked: Mention | None,
               rest: str) -> tuple[list[_Call], list[Person]]:
        """Split the names of a sentence into "now" (with strength) and "next"."""
        calls: list[_Call] = []
        queued: list[Person] = []
        previous_end = 0
        for i, m in enumerate(found):
            before, after = sentence[previous_end:m.start], sentence[m.end:]
            until_next = found[i + 1].start - m.end if i + 1 < len(found) else len(after)
            after = after[:until_next]
            previous_end = m.end
            if m is thanked:
                continue
            person = self._resolve(m, *self.queue)
            lead = i == 0 or (i == 1 and found[0] is thanked)
            raised = bool(_RAISED_RE.search(sentence))
            now = bool(_NOW_BEFORE_RE.search(before))
            starts_next = lead and bool(_NEXT_START_RE.search(sentence))
            is_next = bool(_NEXT_AFTER_RE.search(after)
                           or (not lead and _NEXT_BEFORE_RE.search(before))
                           or (starts_next and not raised)
                           or (lead and re.match(r"^und\b", sentence, re.I) and not raised))
            if is_next:
                if person and (calls or starts_next or re.match(r"^und\b", sentence, re.I)
                               or _NEXT_AFTER_RE.search(after)):
                    queued.append(person)
                continue
            strength = 0
            if _TURN_AFTER_RE.search(after) or (raised and lead and _RAISED_NOW_RE.search(sentence)):
                strength = 3
            elif (now or _PLEASE_BEFORE_RE.search(before) or _PLEASE_AFTER_RE.search(after)
                  or _ASKED_RE.search(after) or (_ASKED_BEFORE_RE.search(before) and not after.strip(" ?."))
                  or (raised and lead)):
                strength = 2
            elif i == 0 and not before.strip(" ,") and _ALONE_AFTER_RE.match(after):
                strength = 1
            guest = bool(_GUEST_RE.search(sentence) or _GUEST_RE.search(rest)) and person is None
            if re.search(r"\bstellen\s+Sie\s+Ihre\b", sentence + " " + rest):
                guest, person, strength = True, None, max(strength, 2)
            if guest:
                strength = max(strength, 2)
            if strength:
                calls.append(_Call(m, person, strength, guest))
        return calls, queued

    def _calls_follow(self, rest: str) -> bool:
        return any(self._calls(s, mentions(s, self.people), None, "")[0] for _, s in sentences(rest))

    # -------------------------------------------------------- transitions

    @staticmethod
    def _closes(turn: Turn, person: Person | None, age: float, first: bool, goes_on: bool,
                salutation: bool) -> bool:
        """Are these thanks the chair closing a speech — or a speaker being polite?"""
        if turn.kind == "chair":
            return False
        if person is not None and turn.person == person:
            return True
        if age <= OPENING_SECONDS and not goes_on:
            return False
        return goes_on or (first and salutation)

    def _close(self, t: float, person: Person | None, thanked: Mention, guest: bool) -> None:
        turn = self.current
        if turn.kind == "member" and person == turn.person:
            turn.confirmed = True
            self.stats["confirmed"] += 1
        elif turn.kind == "member" and person is None:
            if thanked.salutation and thanked.name and turn.person and turn.person.salutation == thanked.salutation:
                self.aliases.setdefault((thanked.salutation, sound(thanked.name.split()[-1])), turn.person)
        elif person is not None and thanked.salutation and turn.kind != "guest" and not guest:
            self._correct(t, turn, person)
        self._end(t)

    def _correct(self, t: float, turn: Turn, person: Person) -> None:
        """The thanks name somebody else than the turn does."""
        if turn.by_hand is not None:
            return
        if turn.kind != "member":
            turn.kind, turn.person, turn.confirmed = "member", person, True
            self.stats["named_by_thanks"] += 1
            return
        pauses = [p for p in self._pauses if turn.since + OPENING_SECONDS < p < t - OPENING_SECONDS / 2]
        if not pauses:
            # Call and thanks name different people: neither is safe.
            turn.kind, turn.person = "unknown", None
            self.stats["contradicted"] += 1
            return
        # The called person did speak; the change after them went unheard.
        self._split(turn, Turn(pauses[-1], "member", person, confirmed=True))
        self.stats["named_by_thanks"] += 1

    def _split(self, turn: Turn, rest: Turn) -> None:
        """What was said in the running ``turn`` after ``rest.since`` belongs to ``rest``."""
        self._switch(rest)
        for passage in self._passages:
            if passage.seconds > rest.since:
                passage.turns = [(pos, rest if old is turn else old) for pos, old in passage.turns]

    def set_by_hand(self, t: float, kind: str, person: Person | None = None) -> None:
        """Somebody watching says who has the floor at second ``t``.

        A wrong or missing name is corrected for the whole speech. If the change
        itself went unheard, the speech before keeps its name: the new one starts
        at the last unnamed thanks, or a moment before ``t``.
        """
        turn = self.at(t)
        if turn.kind == kind and turn.person == person:
            self.heard, turn.by_hand, turn.confirmed = True, t, True
            return
        since: float | None = None
        if "chair" in (turn.kind, kind):
            since = max(turn.since, t - HAND_REACH_SECONDS)
        elif turn.kind == kind == "member":
            since = next((p for p in reversed(self._pauses) if turn.since + OPENING_SECONDS < p <= t), None)
        if since is not None and turn is not self.current:
            return  # The chair has called somebody else since.
        self.heard = True
        if since is not None:
            self._split(turn, Turn(since, kind, person, confirmed=True, by_hand=t))
            if kind == "chair":
                self._closed_at = t
        else:
            if person and turn.heard_as and turn.heard_as[0] in (None, person.salutation):
                self.aliases[turn.heard_as] = person
            turn.kind, turn.person, turn.confirmed, turn.by_hand = kind, person, True, t
        self.queue = [p for p in self.queue if p != person]

    def _end(self, t: float) -> None:
        self._closed_at = t
        if self.current.kind != "chair":
            self._switch(Turn(t, "chair"))

    def _switch(self, turn: Turn) -> None:
        self.current.until = turn.since
        self.turns.append(turn)
        self._pauses = []
        self._next = None
        if turn.kind != "chair":
            self._closed_at = self._asked_at = -1e9
            self.stats["turns"] += 1
            self.stats["unnamed"] += turn.kind == "unknown"

    def _accept(self, call: _Call, turn: Turn, chairing: bool, age: float, whole: str) -> bool:
        if turn.person is not None and call.person == turn.person and turn is self.current:
            return False  # "Sie müssen zum Schluss kommen, Herr Peusch, bitte."
        if self.current.kind == "chair" or chairing:
            return True
        if age <= OPENING_SECONDS and len(whole) <= 40:
            return True  # The chair corrects a call right away: "Herr Schilling."
        # In the middle of a speech only an unmistakable call counts.
        return call.strength == 3 and call.person is not None or (call.strength == 2 and len(whole) <= 90)

    def _open(self, t: float, call: _Call, evidence: str) -> None:
        person = call.person
        if person is None and not call.guest and not call.mention.chair and call.mention.name:
            # A garbled name, but the chair had just announced somebody it can mean.
            if self._next and self._next.salutation in (None, call.mention.salutation):
                person = self._next
        kind = "guest" if call.guest else "member" if person else "unknown"
        self.heard = True
        if kind == "guest":
            self._guest_due_at = -1e9
        if (self.current.kind == kind and self.current.person == person
                and t - self.current.since <= OPENING_SECONDS):
            return
        said = call.mention.name.split()[-1] if call.mention.name else None
        # A name somebody here really bears was heard right, whoever got up instead.
        misheard = said and not call.guest and all(p.surname.lower() != said.lower() for p in self.people)
        self._switch(Turn(t, kind, person, evidence=evidence[:120],
                          heard_as=(call.mention.salutation, sound(said)) if said and misheard else None))
        self.queue = [p for p in self.queue if p != person] if person else []

    def _enqueue(self, people: list[Person]) -> None:
        fresh = [p for p in people if p != self.current.person]
        self._next = self._next or (fresh[0] if fresh else None)
        self.queue = [*fresh, *(p for p in self.queue if p not in fresh)][:4]


def directory(store, rows: list[dict]) -> list[Person]:
    """``council_roster_before`` rows as persons, with "Herr"/"Frau" and office."""
    known = store.salutations([r["name"] for r in rows if r.get("name")])
    out = []
    for r in rows:
        if not r.get("name"):
            continue
        salutation, office = known.get(r["name"], (None, None))
        administration = r.get("role") == "administration"
        out.append(Person(r["name"], (r.get("party") or "").strip() or ("Verwaltung" if administration else None),
                          salutation, office, r.get("role") == "chair"))
    return out
