"""Decisions of sessions without a protocol, from the Ratsinfo agenda.

**Why.** Until about 2017 the Ratsinfo prints the result of every agenda item
next to its title: "Beendigung des Gutscheinsystems … Beschluss: geändert
beschlossen Abstimmung: Ja: 11, Nein: 0, Enthaltung: 0". For most sessions
the protocol holds the same and more, and decisions come from there. But
some sessions have no protocol at all — 42 of 70 in 2006, about 150 between
2006 and 2017 — and their items would otherwise not exist as decisions:
not in the search, not in Frag den Rat, not on any decision page.

**What a decision from the agenda knows** — and what it does not:

- title, item number, Vorlage, the outcome and, where printed, the votes;
- **no wording.** "ungeändert beschlossen" means the council adopted the
  Vorlage's proposal as it was — that text is on the Vorlage, shown on the
  decision page anyway. "geändert beschlossen" means it was adopted with
  changes (an amendment carried), and what the changes were is only in a
  protocol. So ``official_text`` stays empty rather than claiming either.

The result text goes to ``raw_result`` unchanged: ``council.votes`` reads
outcome and votes from it the same way it does for protocol results, and the
decision page shows it as the result.
"""
from __future__ import annotations

import re

#: The result suffix of an agenda title.
RESULT_SUFFIX = re.compile(r"\s+Beschluss:\s*(?P<result>\S.*)$", re.S)

#: Procedural items. Protocol extraction leaves them out, so these do too. The
#: forms after "Genehmigung" are the ones agendas really print ("Genehmigung der
#: Protokolle Nr. 03/13 und 04/13", "Genehmigungen der Niederschriften").
_FORMAL = re.compile(
    r"^(Feststellung der Beschlussfähigkeit|Feststellung der ordnungsgemäßen|Eröffnung|"
    r"Genehmigung(en)?\b.{0,20}?(Tagesordnung|Protokoll|Niederschrift)|"
    r"Teilnahme der Öffentlichkeit per Video|Anträge der Fraktionen, Gruppen|"
    r"Mitteilungen|Einwohnerfragestunde|Anfragen|Beratung von nichtöffentlichen|"
    r"Beratung der nichtöffentlichen)", re.I)

_VOTES = re.compile(r"Abstimmung:\s*(?P<rest>.*)$", re.S)


def _number(text: str, word: str) -> int | None:
    m = re.search(rf"{word}:\s*(\d+)", text)
    return int(m.group(1)) if m else None


def outcome_of(result: str) -> str | None:
    """The outcome a Ratsinfo result names, or ``None`` if it names none we know."""
    r = result.lower()
    if "gilt als behandelt" in r:
        return "settled"
    if "abgelehnt" in r:
        return "rejected"
    if "zur kenntnis" in r:
        return "noted"
    if "zurückgestellt" in r or "abgesetzt" in r or "vertagt" in r or "verwiesen" in r:
        return "postponed"
    if "beschlossen" in r:
        return "accepted"
    return None


def decision_from_item(item_number: str | None, title: str | None, template_number: str | None = None,
                       kvonr: int | None = None) -> dict | None:
    """One agenda item → a decision dict for ``CouncilStore.save_agenda_decisions``,
    or ``None`` for an item without a usable result or a procedural one."""
    m = RESULT_SUFFIX.search(title or "")
    if not m:
        return None
    clean_title = " ".join((title or "")[:m.start()].split())
    result = " ".join(m.group("result").split())
    outcome = outcome_of(result)
    if not clean_title or not outcome or _FORMAL.match(clean_title):
        return None
    no = abstain = None
    vote = "unanimous" if "einstimmig" in result.lower() else None
    v = _VOTES.search(result)
    if v:
        rest = v.group("rest")
        yes, no, abstain = _number(rest, "Ja"), _number(rest, "Nein"), _number(rest, "Enthaltung")
        if not (yes or no or abstain):
            # "Ja: 0, Nein: 0, Enthaltung: 0" is the empty form: no vote was recorded
            # (on noted and postponed items too). Read as numbers it was "unanimous".
            no = abstain = None
        elif vote is None and no is not None:
            vote = "unanimous" if no == 0 and not abstain else "majority"
    return {
        "item_number": re.sub(r"^\D+", "", item_number or "").strip() or None,
        "title": clean_title,
        "outcome": outcome,
        "vote": vote,
        "no_votes": no,
        "abstentions": abstain,
        "template_number": template_number or None,
        "kvonr": kvonr,
        "raw_result": result,
    }


def _bare(number: str | None) -> str:
    return re.sub(r"^\D+", "", number or "").strip()


def _key(title: str | None) -> str:
    return re.sub(r"[^a-z0-9äöüß]", "", (title or "").lower())[:35]


def _without_result(title: str | None) -> str:
    text = (title or "").replace("\xa0", " ")
    m = RESULT_SUFFIX.search(text)
    return text[:m.start()] if m else text


def missing_decisions(items: list[dict], decisions: list[dict]) -> list[dict]:
    """The items of a session whose result the Ratsinfo prints but for which
    the reading of the minutes left no decision — as :func:`decision_from_item`
    dicts, in agenda order.

    ``items``: ``item_number, title, template_number, kvonr, is_public``;
    ``decisions``: the stored main decisions, ``item_number, title, kvonr``.
    An item counts as covered if a decision has its number. The minutes
    sometimes number differently from the agenda, so a decision that belongs
    to no item by number **and** title also covers one with its title or its
    Vorlage. A decision with an item of its own covers only that: "Leitantrag
    … Punkt 7.1" says nothing about "Leitantrag … Punkt 7.8". A heading above
    sub-items is no item of its own.

    Measured on 23.12.2026: 1,066 such items in sessions with minutes, among
    them the budget's staffing plan of 2017 and 76 real votes; 51 more once a
    neighbour with the same beginning of the title no longer covered them."""
    public = [i for i in items if i.get("is_public")]
    all_numbers = [_bare(i.get("item_number")) for i in public]
    own = {(n, _key(_without_result(i.get("title")))) for n, i in zip(all_numbers, public, strict=True)}
    numbers: set[str] = set()
    titles: set[str] = set()
    templates: set[int] = set()
    for d in decisions:
        # "7.2.10/7.2.11": one decision on two items
        its = {_bare(part) for part in (d.get("item_number") or "").split("/")}
        numbers |= its
        title = _key(d.get("title"))
        if not any((n, title) in own for n in its):
            titles.add(title)
            if d.get("kvonr"):
                templates.add(d["kvonr"])
    out: list[dict] = []
    for item, number in zip(public, all_numbers, strict=True):
        if not number or number in numbers or any(n.startswith(number + ".") for n in all_numbers):
            continue
        found = decision_from_item(item.get("item_number"), (item.get("title") or "").replace("\xa0", " "),
                                   item.get("template_number"), item.get("kvonr"))
        if found is None or _key(found["title"]) in titles or (item.get("kvonr") and item["kvonr"] in templates):
            continue
        out.append(found)
    return out


def number_order(number: str | None) -> tuple[int, ...]:
    """"8.10" after "8.9", for sorting items by their number."""
    return tuple(int(n) for n in re.findall(r"\d+", number or "")) or (10_000,)
