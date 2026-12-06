"""Blocks of the deep-research report that fill themselves from the database.

The model chooses the form of the report (``council/report_plan.py``). For
two blocks it names only a decision — ``{"beleg": "[21913]"}`` — and the
data comes from here:

- ``procedure`` (Verfahrensstand): every station of the template — committee,
  administrative committee, council — with its result, and the stations still
  planned. For a land-use plan (Bebauungsplan) the steps of the statutory
  procedure instead: resolution to draw it up, early participation,
  publication of the draft, adoption, entry into force. Includes the office
  in charge.
- ``vote`` (Abstimmung): outcome, unanimous or majority, counted votes,
  applicants and the votes on amendments in the same item.

Why not let the model write them: dates, results and vote counts are the
facts the model drops or mixes up most (gold round 02.10.2026: 30 % of the
missed facts had their source in the prompt, almost always votes, amounts and
dates). Here they cannot be wrong in a new way — they are the database.

On top, the agenda block gets the outcome and vote of every item that cites
exactly one decision, so its badge shows the recorded result rather than the
model's reading of it.

Measured on the dev snapshot of 04.12.2026: the stations of a template sit
in ``council_deliberations`` for 571 of 572 templates of 2026; the planned
course with dates is in the template text for 1,163 of 1,167 templates of
2025/26 (the council information system lists only stations that already
have a session — the non-public administrative committee never).
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
from datetime import date
from typing import Any

from council import bplan
from council.applicants import applicants_named
from council.ergebnisse import ERGEBNIS_WORT, VOTE_WORT
from kern.dbfehler import tabelle_fehlt

_log = logging.getLogger(__name__)

#: The block types this module fills.
FROM_DATA = ("procedure", "vote")

_ID = re.compile(r"\d{2,7}")
_TEMPLATE_NR = re.compile(r"\d{2}/\d{3,4}")
_DATE = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})")
#: What a body in a deliberation sequence is called — anything else ends the list.
_BODY = re.compile(r"ausschuss|\brat\b|beirat|kommission|konferenz|versammlung", re.IGNORECASE)
_SEQUENCE = re.compile(r"Beratungsfolge:?", re.IGNORECASE)
_SEQUENCE_END = re.compile(r"Anlass|Beschlussvorschlag|Sachverhalt|Bezug|Begründung")
#: Up to this many days after a session a missing result means: protocol not
#: out yet (snapshot 04.12.2026: the latest result was from 02.11.).
PROTOCOL_LAG_DAYS = 60
#: The administrative committee meets in private: never a public result.
_PRIVATE = re.compile(r"^verwaltungsausschuss$", re.IGNORECASE)


def _decision_id(wert: Any) -> int | None:
    m = _ID.search(str(wert or ""))
    return int(m.group(0)) if m else None


def _norm(name: str | None) -> str:
    return " ".join((name or "").lower().split())


def vote_parts(row: dict) -> tuple[str | None, list[str]]:
    """(„mehrheitlich“, ["16 Gegenstimmen", "1 Enthaltung"]) — only what is recorded."""
    label = VOTE_WORT.get(str(row["vote"]), str(row["vote"])) if row.get("vote") else None
    counts = []
    nein, enth = row.get("no_votes"), row.get("abstentions")
    if nein:
        counts.append(f"{int(nein)} Gegenstimme" + ("n" if int(nein) != 1 else ""))
    if enth:
        counts.append(f"{int(enth)} Enthaltung" + ("en" if int(enth) != 1 else ""))
    return label, counts


def _vote_text(row: dict) -> str | None:
    label, counts = vote_parts(row)
    return ", ".join(([label] if label else []) + counts) or None


# --------------------------------------------------------------------------- #
# Verfahrensstand of a template
# --------------------------------------------------------------------------- #

def planned_sequence(text: str | None) -> list[tuple[str, str]]:
    """The deliberation sequence from a template's text: ``[(body, ISO date)]``.

    Every template opens with it, in one of two layouts::

        Beratungsfolge: Termin:              Beratungsfolge:
        Ausschuss für … 28.09.2026           Termin:
        Verwaltungsausschuss 28.09.2026      Ausschuss für Finanzen und Beteiligungen
        Rat 28.09.2026                       02.12.2026
                                             Verwaltungsausschuss
                                             21.12.2026

    A body name may wrap over two lines. The list ends at the first piece of
    text that is not the name of a body.
    """
    m = _SEQUENCE.search(text or "")
    if not m:
        return []
    segment = (text or "")[m.end():m.end() + 900]
    end = _SEQUENCE_END.search(segment)
    if end:
        segment = segment[:end.start()]
    out: list[tuple[str, str]] = []
    pos = 0
    for d in _DATE.finditer(segment):
        body = " ".join(segment[pos:d.start()].replace("Termin:", " ").split()).strip(" :,-")
        pos = d.end()
        if not body:
            continue
        if len(body) > 140 or not _BODY.search(body):
            break
        out.append((body, f"{d.group(3)}-{d.group(2)}-{d.group(1)}"))
    return out


def _template_procedure(conn: sqlite3.Connection, number: str, heute: str) -> dict | None:
    t = conn.execute("SELECT kvonr, template_number, title, office, raw_text FROM council_templates "
                     "WHERE template_number = ?", (number,)).fetchone()
    if t is None:
        return None
    kvonr, nr, title, office, raw_text = t
    decisions: dict[int, dict] = {}
    for r in conn.execute(
            "SELECT d.id, d.ksinr, d.outcome, d.vote, d.no_votes, d.abstentions, s.committee, s.session_date "
            "FROM council_decisions d JOIN council_sessions s USING(ksinr) "
            "WHERE d.kind = 'decision' AND (d.template_number = ? OR d.template_number LIKE ?) "
            "ORDER BY s.session_date, d.id", (nr, f"{nr}/%")):
        row = dict(zip(("id", "ksinr", "outcome", "vote", "no_votes", "abstentions", "committee", "date"), r,
                       strict=True))
        decisions.setdefault(row["ksinr"], row)
    stations: list[dict] = []
    seen: set[int] = set()
    for datum, committee, kind, public, ksinr in conn.execute(
            "SELECT date, committee, result, is_public, ksinr FROM council_deliberations "
            "WHERE kvonr = ? ORDER BY date IS NULL, date", (kvonr,)):
        if not datum:
            continue
        d = decisions.get(ksinr) if ksinr else None
        if ksinr:
            seen.add(ksinr)
        stations.append(_station(committee, datum, d, heute, kind=kind,
                                 public=None if public is None else bool(public)))
    # Decisions on sessions the deliberation list does not know (older templates).
    for ksinr, d in decisions.items():
        if ksinr not in seen:
            stations.append(_station(d["committee"], d["date"], d, heute))
    # The planned course from the text: only what still lies ahead and is not
    # listed yet — the past is what actually happened, not what was planned.
    known = {(_norm(s["gremium"]), s["datum"]) for s in stations}
    for body, datum in planned_sequence(raw_text):
        if datum >= heute and (_norm(body), datum) not in known:
            stations.append(_station(body, datum, None, heute))
            known.add((_norm(body), datum))
    if not stations:
        return None
    stations.sort(key=lambda s: s["datum"])
    return {"art": "vorlage", "kennung": f"Vorlage {nr}", "titel": title or "", "amt": office or "",
            "stationen": stations}


def _station(committee: str, datum: str, decision: dict | None, heute: str, *,
             kind: str | None = None, public: bool | None = None) -> dict:
    if _PRIVATE.match((committee or "").strip()):
        public = False
    st: dict[str, Any] = {"schritt": committee or "", "gremium": committee or "", "datum": datum,
                          "art": kind or "", "oeffentlich": public}
    if decision:
        st.update(status="erledigt", ergebnis=decision["outcome"], abstimmung=_vote_text(decision),
                  beschluss=decision["id"])
    elif datum >= heute:
        st["status"] = "geplant"
    elif (date.fromisoformat(heute) - date.fromisoformat(datum[:10])).days <= PROTOCOL_LAG_DAYS:
        # Protocols arrive weeks after the session: no result yet is no finding.
        st["status"] = "protokoll_aus"
    else:
        st["status"] = "ohne_ergebnis"
    return st


# --------------------------------------------------------------------------- #
# Verfahrensstand of a land-use plan
# --------------------------------------------------------------------------- #

#: The steps of the statutory procedure (BauGB), in order: key, label, words
#: in a decision title that mark it.
BPLAN_STEPS: tuple[tuple[str, str, re.Pattern[str] | None], ...] = (
    ("aufstellung", "Aufstellungsbeschluss", re.compile(r"aufstellungsbeschluss", re.I)),
    ("frueh", "Frühzeitige Beteiligung", None),
    ("entwurf", "Veröffentlichung des Entwurfs",
     re.compile(r"veröffentlichung des entwurfs|auslegungsbeschluss|öffentliche auslegung", re.I)),
    ("satzung", "Satzungsbeschluss", re.compile(r"satzungsbeschluss|als satzung", re.I)),
    ("kraft", "In Kraft", None),
)


def _bplan_procedure(conn: sqlite3.Connection, key: str, heute: str) -> dict | None:
    outline = conn.execute(
        "SELECT nr, name, status, resolution_date, adoption_date, effective_date "
        "FROM council_bplan_outlines WHERE key = ?", (key,)).fetchone()
    nr = re.match(r"\d+", key)
    if not nr:
        return None
    rows = conn.execute(
        "SELECT d.id, d.title, d.outcome, d.vote, d.no_votes, d.abstentions, d.template_number, "
        "       s.committee, s.session_date "
        "FROM council_decisions d JOIN council_sessions s USING(ksinr) "
        "WHERE d.kind = 'decision' AND d.title LIKE ? AND d.title LIKE ? ORDER BY s.session_date",
        ("%ebauungsplan%", f"%{nr.group(0)}%")).fetchall()
    cols = ("id", "title", "outcome", "vote", "no_votes", "abstentions", "template", "committee", "date")
    decisions = [dict(zip(cols, r, strict=True)) for r in rows]
    # The most specific plan number of the title must be this plan — „Änderung 1
    # des Bebauungsplans 513" is not plan 513.
    decisions = [d for d in decisions if (bplan.plannummern_im_titel(d["title"]) or [""])[0] == key]
    participation = _participation(conn, key)
    if outline is None and not decisions and not participation:
        return None
    stations: list[dict] = []
    for step, label, words in BPLAN_STEPS:
        st: dict[str, Any] = {"schritt": label, "datum": "", "status": "aussteht"}
        hit = None
        if words is not None:
            # The latest accepted decision of the step: a plan started over has two.
            hits = [d for d in decisions if words.search(d["title"]) and d["outcome"] == "accepted"]
            hit = hits[-1] if hits else None
        if hit:
            st.update(status="erledigt", datum=hit["date"], gremium=hit["committee"],
                      ergebnis=hit["outcome"], abstimmung=_vote_text(hit), beschluss=hit["id"])
        if step in ("frueh", "entwurf") and participation.get(step):
            # The window in which anyone can comment — next to the decision
            # that opened it, not instead of it.
            von, bis, laufend = participation[step]
            st.update(fenster_von=von, fenster_bis=bis)
            if laufend:
                st["status"] = "laeuft"
            elif not hit:
                st.update(status="erledigt", datum=von)
        if step == "aufstellung" and not hit and outline and outline[3]:
            st.update(status="erledigt", datum=outline[3])
        if step == "satzung" and not hit and outline and outline[4]:
            st.update(status="erledigt", datum=outline[4])
        if step == "kraft" and outline and outline[5]:
            st.update(status="erledigt", datum=outline[5])
        stations.append(st)
    # A step without a record before a step that is done was done as well —
    # only the date is missing.
    last_done = max((i for i, s in enumerate(stations) if s["status"] in ("erledigt", "laeuft")), default=-1)
    for s in stations[:last_done]:
        if s["status"] == "aussteht":
            s["status"] = "erledigt"
    office = ""
    if decisions and decisions[-1]["template"]:
        r = conn.execute("SELECT office FROM council_templates WHERE template_number = ?",
                         (decisions[-1]["template"],)).fetchone()
        office = (r[0] if r else "") or ""
    name = (outline[1] if outline else "") or ""
    return {"art": "bplan", "kennung": f"Bebauungsplan {outline[0] if outline else key}", "titel": name,
            "amt": office, "plan": key if outline else "", "stationen": stations}


def _participation(conn: sqlite3.Connection, key: str) -> dict[str, tuple[str, str, bool]]:
    """Public participation windows of a plan: step → (from, until, running)."""
    out: dict[str, tuple[str, str, bool]] = {}
    try:
        rows = conn.execute("SELECT schritt, valid_from, valid_until, status, plan_nrs "
                            "FROM council_beteiligungen ORDER BY valid_from").fetchall()
    except sqlite3.OperationalError as fehler:
        if not tabelle_fehlt(fehler):
            raise
        return out
    for schritt, von, bis, status, plan_nrs in rows:
        try:
            nrs = json.loads(plan_nrs or "[]")
        except ValueError:
            continue
        if not any(bplan.schluessel(str(n).removeprefix("bp-")) == key
                   for n in nrs if str(n).startswith("bp-")):
            continue
        s = schritt or ""
        step = "frueh" if ("§ 3 (1)" in s or "rühzeitig" in s) else "entwurf" if "§ 3 (2)" in s else None
        if step:
            out[step] = (von or "", bis or "", status == "laufend")
    return out


def procedure(conn: sqlite3.Connection, daten: dict, heute: str | None = None) -> dict:
    """The Verfahrensstand behind the decision the model named — ``{}`` if none."""
    heute = heute or date.today().isoformat()
    did = _decision_id(daten.get("beleg"))
    row = conn.execute("SELECT title, template_number FROM council_decisions WHERE id = ?",
                       (did,)).fetchone() if did is not None else None
    if row is None:
        # A template not decided anywhere yet has no decision to name — only its number.
        m = _TEMPLATE_NR.search(str(daten.get("vorlage") or ""))
        found = _template_procedure(conn, m.group(0), heute) if m else None
        return found or {}
    title, template = row
    keys = bplan.plannummern_im_titel(title)
    if keys:
        found = _bplan_procedure(conn, keys[0], heute)
        if found:
            return found | {"beleg": did}
    if template:
        base = "/".join(str(template).split("/")[:2])
        found = _template_procedure(conn, base, heute)
        if found:
            return found | {"beleg": did}
    return {}


# --------------------------------------------------------------------------- #
# Abstimmung
# --------------------------------------------------------------------------- #

def vote(conn: sqlite3.Connection, daten: dict) -> dict:
    """How a decision was voted on — ``{}`` if the decision is unknown."""
    did = _decision_id(daten.get("beleg"))
    if did is None:
        return {}
    r = conn.execute(
        "SELECT d.id, d.title, d.outcome, d.vote, d.no_votes, d.abstentions, d.factions, d.ksinr, "
        "       d.item_number, s.committee, s.session_date "
        "FROM council_decisions d JOIN council_sessions s USING(ksinr) WHERE d.id = ?", (did,)).fetchone()
    if r is None:
        return {}
    d = dict(zip(("id", "title", "outcome", "vote", "no_votes", "abstentions", "factions", "ksinr",
                  "item_number", "committee", "date"), r, strict=True))
    label, counts = vote_parts(d)
    try:
        factions = [f for f in json.loads(d["factions"] or "[]") if isinstance(f, str)]
    except ValueError:
        factions = []
    subs = [{"titel": t, "ergebnis": o, "abstimmung": _vote_text({"vote": v, "no_votes": n, "abstentions": a}),
             "beschluss": i}
            for i, t, o, v, n, a in conn.execute(
                "SELECT id, title, outcome, vote, no_votes, abstentions FROM council_decisions "
                "WHERE ksinr = ? AND parent_item = ? AND kind = 'subvote' AND id != ? ORDER BY position, id",
                (d["ksinr"], d["item_number"], did))][:6]
    return {"beleg": did, "titel": d["title"] or "", "gremium": d["committee"] or "", "datum": d["date"] or "",
            "ergebnis": d["outcome"], "abstimmung": label, "zaehlung": counts,
            # "Antrag von" only where the title names the faction — otherwise it
            # may be an amendment list to an administration template (qa._build_context).
            "antrag_von": factions if applicants_named(factions, d["title"]) else [],
            "teilabstimmungen": subs}


def _agenda(conn: sqlite3.Connection, daten: dict) -> dict:
    """Recorded outcome and vote for every agenda row that cites one decision."""
    rows = daten.get("punkte")
    for z in rows if isinstance(rows, list) else []:
        if not isinstance(z, dict):
            continue
        ids = _ID.findall(str(z.get("beleg") or ""))
        if len(ids) != 1:
            continue
        r = conn.execute("SELECT outcome, vote, no_votes, abstentions FROM council_decisions WHERE id = ?",
                         (int(ids[0]),)).fetchone()
        if r is None or not r[0]:
            continue
        z["ergebnis"] = ERGEBNIS_WORT.get(r[0], z.get("ergebnis") or "")
        stimmen = _vote_text({"vote": r[1], "no_votes": r[2], "abstentions": r[3]})
        if stimmen:
            z["abstimmung"] = stimmen
    return daten


def procedures_for(conn: sqlite3.Connection, candidates: list[dict], heute: str | None = None,
                   limit: int = 3, scan: int = 15) -> list[dict]:
    """The Verfahrensstand of the first candidates that have one, one per
    template or plan — for the model's material, so the text knows what the
    ``procedure`` block will show (a running participation, the next date)
    instead of calling it undocumented."""
    out: list[dict] = []
    seen: set[str] = set()
    for c in candidates[:scan]:
        if c.get("id") is None:
            continue
        try:
            p = procedure(conn, {"beleg": str(c["id"])}, heute)
        except sqlite3.Error:
            continue
        if p and p["kennung"] not in seen:
            seen.add(p["kennung"])
            out.append(p)
            if len(out) >= limit:
                break
    return out


def fill(blocks: list[dict], conn: sqlite3.Connection, heute: str | None = None) -> list[dict]:
    """Fill the data-bound blocks in place. A block whose decision is unknown
    ends up empty — and is left out of the report like any empty block."""
    for b in blocks:
        typ, daten = b.get("typ"), b.get("daten")
        if not isinstance(daten, dict):
            continue
        try:
            if typ == "procedure":
                b["daten"] = procedure(conn, daten, heute)
            elif typ == "vote":
                b["daten"] = vote(conn, daten)
            elif typ == "agenda":
                b["daten"] = _agenda(conn, daten)
        except sqlite3.Error:
            _log.warning("deep: block %s could not be filled", typ, exc_info=True)
            if typ in FROM_DATA:
                b["daten"] = {}
    return blocks
