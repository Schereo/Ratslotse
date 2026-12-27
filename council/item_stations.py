"""How an agenda item went on: the result of its own session where no decision
row exists, and what later sessions made of the same template.

The question box on the page of an item knew its own session only. On
24.12.2026 it answered "Ja, beschlossen" about a school the council had turned
down three weeks after the committee (decision 19008), and gave 80 cents of
parking fees from the committee although the council had passed 75 a week
later. The sentences here go into the prompt next to the subject of the page
(``qa.gegenstand_regel``); the decisions behind them are the sources.
"""
from __future__ import annotations

import re
from datetime import date

from council import course, session_report, videos
from council.haushaltsdebatte import top_abschnitt
from kern.foreign_text import defuse

#: Stations named in the prompt, the latest ones.
STATIONS_MAX = 5

_TEMPLATE = re.compile(r"^(\d{2}/\d{4})")
_ABOUT_ITEM = re.compile(r"(?:Der|Dieser|Die)\s+Tagesordnungspunkte?\s[^.]{0,220}\.")
#: Not a word about the matter itself was decided that day.
_NOTHING_DECIDED = re.compile(
    r"abgesetzt|zurückgestellt|vertagt|verschoben|verwiesen|zurückgezogen|zieht .{0,60} zurück|nicht zur Abstimmung", re.I)

_OUTCOME = {
    "accepted": "angenommen", "rejected": "abgelehnt", "postponed": "vertagt",
    "noted": "zur Kenntnis genommen", "removed": "abgesetzt", "withdrawn": "zurückgezogen",
    "no_decision": "ohne Beschluss geblieben", "settled": "als behandelt erklärt",
}
_VOTE = {"unanimous": "einstimmig", "majority": "mehrheitlich"}


def base_number(template_number: str | None) -> str | None:
    """"26/0891/1" → "26/0891": the revised paper is the same matter."""
    m = _TEMPLATE.match((template_number or "").strip())
    return m.group(1) if m else None


def minutes_note(raw_text: str | None, item_number: str) -> str | None:
    """What the minutes say about an item without a vote: "Der
    Tagesordnungspunkt wurde verwiesen.", "abgesetzt". ``None`` if there is a
    debate and no such sentence."""
    section = " ".join(top_abschnitt(raw_text or "", videos.strip_prefix(item_number), True).split())
    section = re.sub(r"\s*Seite: \d+/\d+\s*", " ", section).strip()
    tail = re.split(r"Vorlage: \d{2}/\d{4}(?:/\d+)*", section)[-1].strip(" -") if "Vorlage: " in section else ""
    if tail and len(tail) <= 160:
        return tail
    sentences = _ABOUT_ITEM.findall(tail or section)
    return sentences[-1] if sentences and _NOTHING_DECIDED.search(sentences[-1]) else None


def own_state(store, ksinr: int, item_number: str, title: str | None) -> dict:
    """The result of the item in its own session without a decision row:
    ``has_protocol``, ``note`` (minutes, else what the council information
    system appends to the title) and ``nothing_decided``."""
    has_protocol = store.has_protocol(ksinr)
    note = minutes_note(store.protocol_raw_text(ksinr), item_number) if has_protocol else None
    if not note:
        m = course.RESULT_SUFFIX_RE.search(title or "")
        note = m.group(1).strip() if m else None
    return {"has_protocol": has_protocol, "note": note,
            "nothing_decided": bool(note and _NOTHING_DECIDED.search(note))}


def later(store, template_number: str | None, ksinr: int, *, reports: bool = False) -> list[dict]:
    """The sessions after ``ksinr`` with the same template or a revision of
    it, oldest first, each with what is known about its result."""
    base = base_number(template_number)
    if not base:
        return []
    out = []
    for r in store.template_stations_after(base, int(ksinr))[-STATIONS_MAX:]:
        station = {**r, "outcome": None, "vote": None, "no_votes": None, "abstentions": None,
                   "decision_id": None, "preliminary": False, "report": None}
        d = store.decision_of_item(r["ksinr"], r["item_number"], r["title"])
        if d:
            station.update({k: d.get(k) for k in ("outcome", "vote", "no_votes", "abstentions", "summary")},
                           decision_id=d["id"])
        elif found := store.preliminary_result(r["ksinr"], r["item_number"]):
            station.update({k: found.get(k) for k in ("outcome", "vote", "no_votes", "abstentions")}, preliminary=True)
        else:
            station["outcome"] = course.outcome_from_title(r["title"])
        if reports and not d:
            station["report"] = session_report.item_text(store.get_session_report(r["ksinr"]), r["item_number"])
        out.append(station)
    return out


def _quote(text: object, limit: int) -> str:
    """Text from outside (minutes, recording, press release) for the prompt:
    one line, cut, and without anything that reads as an instruction."""
    return defuse(" ".join(str(text or "").split())[:limit])[0]


def _day(iso: str) -> str:
    return f"{iso[8:10]}.{iso[5:7]}.{iso[:4]}"


def _line(s: dict, own_template: str | None, today: str) -> str:
    where = f"{s['committee']} am {_day(str(s['session_date']))}"
    if s["template_number"] != (own_template or "").strip():
        where += f" (Vorlage {s['template_number']})"
    if str(s["session_date"]) > today:
        return f"{where}: steht noch bevor."
    word = _OUTCOME.get(s["outcome"] or "")
    if not word and not s["report"]:
        if str(s["session_date"]) == today:  # perhaps it has not even begun
            return f"{where}: steht heute auf der Tagesordnung, ein Ergebnis liegt noch nicht vor."
        return f"{where}: beraten, das Ergebnis liegt noch nicht vor."
    votes = [_VOTE[s["vote"]]] if s["vote"] in _VOTE else []
    votes += [f"{s[k]} {one if s[k] == 1 else one + 'n' if one.endswith('e') else one + 'en'}"
              for k, one in (("no_votes", "Gegenstimme"), ("abstentions", "Enthaltung")) if s.get(k)]
    line = f"{where}: {', '.join([word or 'beraten', *votes])}"
    line += " (vorläufig, das Protokoll steht aus)" if s["preliminary"] or (s["report"] and not s["decision_id"]) else ""
    line += f" [{s['decision_id']}]." if s["decision_id"] else "."
    detail = _quote(s["report"] or s.get("summary"), 500)
    return line + (f" „{detail}“" if detail else "")


def later_state(stations: list[dict], own_template: str | None, *, changed: str = "",
                releases: list[dict] | None = None, today: str | None = None) -> str:
    """The later stations as one paragraph for the prompt, or "".
    ``changed``: the accepted changes of the latest decision;
    ``releases``: what the city published about the session."""
    today = today or date.today().isoformat()
    if not stations:
        return ""
    known = [s for s in stations if str(s["session_date"]) <= today and (s["outcome"] or s["report"])]
    lines = " ".join(_line(s, own_template, today) for s in stations)
    press = " ".join(f"Pressemitteilung der Stadt „{_quote(p.get('title'), 160)}“: „{_quote(p.get('text'), 700)}“"
                     for p in (releases or [])[:1])
    out = f"SPÄTERE STATIONEN DERSELBEN SACHE: {lines}{' ' + changed.strip() if changed else ''}{' ' + press if press else ''} "
    if known:
        out += ("Sie sind jünger als diese Seite. Geht es darum, ob etwas beschlossen ist, was gilt, was es kostet oder "
                "wie es weiterging, dann antworte zuerst mit dem Ergebnis der jüngsten Station, mit Gremium und Datum: "
                "Ein Ja im Ausschuss ist kein Beschluss, wenn der Rat danach anders entschieden hat. Legt eine spätere "
                "Station eine andere Zahl oder Frist fest, gilt ihre, und die dieser Seite ist nur der frühere "
                "Vorschlag. Fragt jemand nach dem Ergebnis in der Sitzung dieser Seite („hier“, „an dem Tag“), nenne "
                "zuerst deren Ergebnis und im nächsten Satz immer das der jüngsten Station mit seinem eigenen Datum: "
                "Ohne ihn klingt eine Vertagung oder Verweisung wie das Ende der Sache.")
    else:
        out += "Fragt jemand, wie es weitergeht, nenne sie mit Gremium und Datum."
    return out + "\n"
