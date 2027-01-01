"""Das Ergebnis eines Beschlusses für die Zusammenfassungen: Hinweis und Probe.

**Warum überhaupt.** ``official_text`` ist bei einem abgelehnten oder
vertagten Punkt nicht das, was gilt, sondern der Beschlussvorschlag, der zur
Abstimmung stand. Die beiden Zusammenfassungen (``summary`` aus
:mod:`council.topics`, ``simple_summary`` aus :mod:`council.simple_summary`)
bekamen bis 09/2026 nur diesen Text — und schrieben ihn als gefassten
Beschluss nach. Gemessen am 23.09.2026: Von 21 abgelehnten Beschlüssen mit
Kurzfassung beschrieben 15 den Vorschlag als angenommen, etwa 5988
(„einstimmig abgelehnt") als „Der Satz für die Grundsteuer B steigt von 445
auf 490 Prozent". Frag den Rat und Lotti reichten das weiter.

Zwei Teile, beide an EINER Stelle, damit Prompt und Probe dieselben Fälle
kennen:

- :func:`note` — der Absatz, den beide Prompts über den Beschlusstext
  stellen: Ergebnis, Original-Abstimmungssatz und was daraus für die
  Zusammenfassung folgt.
- :func:`states_outcome` — ob ein fertiger Text das Ergebnis überhaupt nennt.
  Die Erzeugung verwirft, was diese Probe nicht besteht; der Nachlauf
  (``scripts/fix_outcome_summaries.py``) sucht damit die betroffenen Zeilen.

Angenommen (``accepted``) und zur Kenntnis genommen (``noted``) brauchen
beides nicht: Dort beschreibt ``official_text`` tatsächlich, was gilt.
"""
from __future__ import annotations

import re

#: Die Ergebnisse, bei denen der Beschlusstext NICHT gilt.
NOT_ADOPTED = ("rejected", "postponed", "no_decision", "settled")

#: Wie das Ergebnis im Prompt heißt.
LABEL = {
    "rejected": "ABGELEHNT",
    "postponed": "VERTAGT, VERWIESEN ODER ZURÜCKGESTELLT — noch nicht entschieden",
    "no_decision": "KEIN BESCHLUSS GEFASST",
    "settled": "GILT ALS BEHANDELT — kein inhaltlicher Beschluss",
}

_RULE = {
    "rejected": (
        "Der Beschlusstext unten ist nur der VORSCHLAG, der zur Abstimmung stand. "
        "Er wurde abgelehnt und gilt NICHT. Schreib ausdrücklich, dass der Vorschlag "
        "abgelehnt wurde, und beschreibe ihn als Vorschlag („sollte“, „war vorgeschlagen“) "
        "— nie so, als sei er beschlossen oder werde umgesetzt. Erfinde keine Folgen "
        "der Ablehnung („bleibt unverändert“, „wird nicht umgesetzt“): Ein Ausschuss "
        "empfiehlt oft nur, endgültig entscheiden Verwaltungsausschuss oder Rat."
    ),
    "postponed": (
        "Der Beschlusstext unten ist nur der VORSCHLAG. Über ihn wurde noch nicht "
        "entschieden: Er wurde vertagt, in ein anderes Gremium verwiesen oder "
        "zurückgestellt. Schreib genau das, und beschreibe den Inhalt als Vorschlag "
        "— nie so, als sei er beschlossen."
    ),
    "settled": (
        "Der Ausschuss hat den Punkt auf Antrag als behandelt erklärt („gilt als "
        "behandelt“): Er hat über den Inhalt NICHT abgestimmt und nichts beschlossen — "
        "das „einstimmig“ im Abstimmungssatz gehört zum Verfahrensantrag, nicht zum "
        "Vorschlag. Der Beschlusstext unten ist nur der VORSCHLAG. Schreib ausdrücklich, "
        "dass der Punkt als behandelt galt, und beschreibe den Inhalt als Vorschlag — "
        "nie so, als sei er beschlossen oder werde umgesetzt. Erfinde keine Gründe."
    ),
    "no_decision": (
        "Zu diesem Punkt wurde KEIN Beschluss gefasst. Schreib das ausdrücklich; "
        "beschreibe höchstens, worüber gesprochen wurde — nie so, als sei etwas "
        "beschlossen."
    ),
}

# Woran man erkennt, dass ein Text das Ergebnis nennt. Bewusst großzügig: Die
# Probe soll den Fall fangen, dass das Ergebnis GAR NICHT vorkommt („Der Satz
# steigt von 445 auf 490 Prozent"), nicht Formulierungen benoten.
_MARKERS = {
    "rejected": (
        r"abgelehnt", r"\blehnt\w*\b.*\bab\b", r"ablehn", r"abzulehn", r"nicht angenommen",
        r"keine mehrheit", r"scheitert", r"gescheitert", r"nicht (wieder)?gewählt",
        r"nicht beschlossen", r"nicht zugestimmt", r"stimmte?n? dagegen",
        r"dagegen gestimmt", r"nicht durch",
    ),
    "postponed": (
        r"vertagt", r"vertagung", r"verschoben", r"verschiebt", r"verschiebung",
        r"verwiesen", r"verweist", r"verweisung",
        r"zurückgestellt", r"weiter\w*(geben|leiten|leitet)", r"abgegeben",
        r"(an|in) (einen |zwei |die )?(anderen?|weiteren?) (fach-?)?(ausschü|ausschu|gremi)",
        r"abgesetzt", r"zurückgezogen", r"noch nicht", r"später", r"nächsten sitzung",
        r"erneut beraten", r"wieder beraten", r"weiter beraten", r"aufgeschoben",
        r"kein\w* (beschluss|entscheidung)",
        # The same said with a verb: "Der Rat verwies den Antrag …", "… setzte den Punkt ab".
        r"\bverwies\b", r"überw(ies|iesen)\b", r"\bverschob\b", r"\bstellte\b[^.]*\bzurück\b",
        r"\bsetzte\b[^.]*\bab(?=[.,;]|\s+und\b)", r"\bzog\b[^.]*\bzurück\b",
        r"nicht (entschieden|abgestimmt)", r"nichts (entschieden|beschlossen)",
    ),
    "settled": (
        r"als\s+(behandelt|erledigt)", r"(behandelt|erledigt)\s+(erkl[aä]rt|gelten|galt)",
        r"kein\w* (inhaltlich\w* )?(beschluss|entscheidung|abstimmung)",
        r"nicht\s+(abgestimmt|beschlossen|entschieden)", r"nichts\s+(entschieden|beschlossen)",
        r"nicht\s+angenommen", r"abgeschlossen",
        r"für\s+(behandelt|erledigt)", r"miterledigt", r"abgesetzt",
    ),
    "no_decision": (
        r"kein\w* (formal\w* )?(beschluss|entscheidung|abstimmung)",
        r"nicht (entschieden|abgestimmt|beschlossen)", r"nichts (entschieden|beschlossen)",
        r"als behandelt", r"beratung\b.*\bbeendet", r"stimm\w* nicht",
        r"zurückgezogen", r"zur kenntnis", r"noch offen",
        r"ohne einen beschluss", r"einen beschluss gab es[^.]* nicht",
        r"vertagt", r"verschoben", r"besprochen", r"gesprochen", r"beraten",
        r"diskutiert", r"informiert", r"berichtet",
    ),
}
_MARKER_RE = {k: re.compile("|".join(v), re.IGNORECASE) for k, v in _MARKERS.items()}


#: Voranstellung für einen Text, der das Ergebnis NICHT nennt — etwa den
#: Beschlussvorschlag selbst, wenn die Kurzfassung fehlt oder die Probe nicht
#: besteht.
PROPOSAL_PREFIX = {
    "rejected": "Abgelehnter Vorschlag: ",
    "postponed": "Vertagter Vorschlag (noch nicht entschieden): ",
    "no_decision": "Ohne Beschluss geblieben — Vorschlag: ",
    "settled": "Als behandelt erklärt, nicht beschlossen — Vorschlag: ",
}


def as_proposal(outcome: str | None, text: str) -> str:
    """``text`` mit Ergebnis-Vorsatz, wenn er das Ergebnis selbst nicht nennt."""
    if states_outcome(outcome, text) or outcome not in PROPOSAL_PREFIX:
        return text
    return PROPOSAL_PREFIX[outcome] + text


def note(outcome: str | None, raw_result: str | None) -> str:
    """Der Ergebnis-Absatz für den Prompt — leer bei angenommen/zur Kenntnis."""
    if outcome not in NOT_ADOPTED:
        return ""
    raw = " ".join((raw_result or "").split())[:400]
    lines = [f"ERGEBNIS: {LABEL[outcome]}"]
    if raw:
        lines.append(f"Abstimmung laut Protokoll: {raw}")
    lines.append(_RULE[outcome])
    return "\n".join(lines)


#: Wie das Ergebnis im Rückfall-Satz heißt (:func:`plain_summary`).
_PLAIN = {
    "rejected": "abgelehnt",
    "postponed": "vertagt oder verwiesen, noch nicht entschieden",
    "no_decision": "kein Beschluss gefasst",
    "settled": "gilt als behandelt, kein inhaltlicher Beschluss",
}


def plain_summary(title: str | None, outcome: str | None, max_len: int = 200) -> str | None:
    """Der schlichte Satz, wenn das Modell das Ergebnis nicht nennt: Titel und
    Ergebnis, sonst nichts.

    Ein Satz, der einen nicht gefassten Beschluss als gefasst darstellt, wird
    verworfen (:func:`states_outcome`). Bei Kleinstpunkten gelingt dem Modell
    auch der zweite Versuch nicht — „Siehe TOP 5“, „zieht seinen Antrag
    zurück“, „- abgesetzt -“: Am 06.12.2026 blieben so 108 von 21.600
    Beschlüssen ohne Kurzfassung, 103 davon „gilt als behandelt“. Der Titel
    mit dem Ergebnis ist dort die ganze Auskunft."""
    kern = " ".join((title or "").split())
    if outcome not in _PLAIN or not kern:
        return None
    rest = f": {_PLAIN[outcome]}."
    if len(kern) + len(rest) > max_len:
        kern = kern[:max_len - len(rest) - 1].rsplit(" ", 1)[0].rstrip(" ,;-–(") + "…"
    return kern + rest


#: The council as the one who acts, at the start of a summary. Not „Der Rat
#: soll …“: there a committee asks the council for something. And not „Der
#: Stadtrat Müller …“: that is a head of department.
_COUNCIL_ACTS = re.compile(
    r"(?:Der|Oldenburgs) (?:Oldenburger )?(?:Stadtrat|Rat)(?: der Stadt Oldenburg(?: \(Oldb\))?)? (?!der Stadt|soll|führt|tagt)(?=[a-zäöü])")


def credits_wrong_body(committee: str | None, text: str | None) -> bool:
    """Is a committee's vote told as the council's? The template says „Der Rat
    beschließt …“ in every committee it passes through, and until 12/2026 the
    prompts spoke of the „Stadtrat“: 650 of 15,994 simple explanations and 104
    of 19,634 one-line summaries credited the council with a committee's vote."""
    return bool(committee) and committee != "Rat" and bool(_COUNCIL_ACTS.match(text or ""))


_FINAL = re.compile(
    r"verbindlich|endgültig|rechtskräftig|entlastet|bürgt|in Kraft|festgesetzt|verabschiedet|beschloss"
    r"|(?:jetzt|nun|damit) (?:gilt|gelten)|gilt (?:jetzt|nun|damit)", re.IGNORECASE)
_RECOMMENDS = re.compile(
    r"empfiehlt|empfahl|empfohlen|Empfehlung|spr[ia]cht? sich|ausgesprochen|zugestimmt|stimmte?n? .{0,80}\bzu\b"
    r"|befürwort|gebilligt|billigte?|[Rr]at (?:muss|entscheidet|soll)", re.DOTALL)


def tells_recommendation_as_final(text: str | None) -> bool:
    """Does a summary tell what a committee recommends as decided? „Damit ist
    die Planung jetzt verbindlich“ stood under a committee's vote four days
    before the council had its own (12/2026: 21911, 21908, 22046). Only
    for decisions the council takes afterwards."""
    return bool(_FINAL.search(text or "")) and not _RECOMMENDS.search(text or "")


def name_committee(committee: str | None, text: str) -> str:
    """The same sentence with the committee as the one who acts."""
    return _COUNCIL_ACTS.sub("Der Ausschuss ", text, count=1) if credits_wrong_body(committee, text) else text


def states_outcome(outcome: str | None, text: str | None) -> bool:
    """Nennt ``text`` das Ergebnis? Bei angenommen/zur Kenntnis immer ``True``.

    Ein leerer Text nennt nichts Falsches und besteht deshalb ebenfalls —
    ob er gespeichert wird, entscheidet der Aufrufer.
    """
    if outcome not in NOT_ADOPTED or not (text or "").strip():
        return True
    return bool(_MARKER_RE[outcome].search(text or ""))
