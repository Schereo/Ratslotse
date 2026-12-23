"""What a session page needs beyond its own agenda: where an item goes next,
where the matter was before under another number, and when the committee meets
again (flag ``sitzung-vorbereitung``).

Kept apart from ``store_sitzungen.py`` because none of it is needed to draw the
agenda: ``session_course(ksinr)`` stays what mails and other callers know, and
only ``session_course(ksinr, outlook=True)`` asks this module.

Three sources, each with its own guard:

* **The planned route** is printed at the top of every template
  (``report_facts.planned_sequence``). It counts only when *this* session is a
  stop of it — a template that was moved to another evening keeps its old
  route —, only for bodies that exist, and only until the agendas or the
  calendar say otherwise.
  Measured on the snapshot of 23.12.2026: see ``docs-site`` → sitzungen.
* **The same matter under another number**: „26/0681“ and „26/0681/1“ are two
  rows for the council information system and one matter for a reader; a
  motion without a template has nothing but its title with sender and date
  (``course.motion_stem``).
* **The calendar** (``council_scheduled_sessions``): dates without an agenda.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import date

from council import course, report_facts
from council.matters import vorlagen_basen
from council.store_basis import StoreBasis
from kern.dbfehler import tabelle_fehlt

#: The administrative committee meets in private; its stop has no page.
_PRIVATE_BODY = "verwaltungsausschuss"

#: Monthly reports that share one number for a year (26/0019, /1 … /14): a
#: series, not one matter. Told by their title, because the number of versions
#: does not tell them apart — in February there are two of them, and the school
#: „Grundschule Wechloy“ (24/0264) came back three times as one and the same
#: matter. These two are all there are since 2009.
_SERIES_RE = re.compile(r"Beratung von nichtöffentlichen Tagesordnungspunkten|^Liquiditäts(?:stand|kredite)\b", re.IGNORECASE)

#: How the minutes write that an item was taken off the agenda or withdrawn
#: while its result reads „no decision“ or „settled“.
_WITHDRAWN_RE = re.compile(r"zurückgezogen|zurückgenommen|abgesetzt", re.IGNORECASE)


def _norm(name: str | None) -> str:
    return " ".join((name or "").casefold().split())


def _short_number(item_number: str | None) -> str:
    return re.sub(r"^\D+", "", item_number or "").strip()


def without_known_stops(dossier: dict, stops: list[dict]) -> dict:
    """The dossier without the sentences that only name a next stop
    („Der Rat berät am 21.12.2026“) — the item page shows those as a path of
    its own. Everything else under „Was danach passiert“ stays: deadlines,
    when a statute takes effect — and a sentence about a committee the path
    does not have on that day (the administrative committee, which sits on the
    evening of the council, leaves the path once it is over)."""
    je_tag: dict[str, str] = {}
    for s in stops:
        tag = s["session_date"][:10]
        je_tag[tag] = f"{je_tag.get(tag, '')} {_norm(s['committee'])}"

    def bekannt(a: dict) -> bool:
        gremien = je_tag.get(a.get("date") or "")
        return (a.get("role") == "next_deliberation" and gremien is not None
                and all(w in gremien for w in re.findall(r"\w*ausschuss", _norm(a.get("text")))))

    sections = []
    for sec in dossier.get("sections") or []:
        if sec.get("key") == "next":
            rest = [a for a in sec["statements"] if not bekannt(a)]
            if sec["statements"] and not rest:
                continue
            sec = {**sec, "statements": rest}
        sections.append(sec)
    return {**dossier, "sections": sections}


class OutlookMixin(StoreBasis):
    """Next stops, the complete path and the next meeting of a session."""

    def next_meeting(self, committee: str, after: str) -> dict | None:
        """The committee's next date after ``after`` that has no session in the
        council information system yet — from the calendar, today at the
        earliest. ``None`` when there is a real session first."""
        ab = max(after, date.today().isoformat())
        try:
            r = self._conn.execute(
                "SELECT session_date, session_time, location FROM council_scheduled_sessions "
                "WHERE committee = ? AND session_date > ? AND session_date >= ? "
                "ORDER BY session_date, COALESCE(NULLIF(session_time, ''), '99:99') LIMIT 1",
                (committee, after, ab)).fetchone()
        except sqlite3.OperationalError as error:  # no calendar on an old copy
            if not tabelle_fehlt(error):
                raise
            return None
        if not r or self._conn.execute(
                "SELECT 1 FROM council_sessions WHERE committee = ? AND session_date > ? AND session_date <= ?",
                (committee, after, r["session_date"])).fetchone():
            return None
        return {"session_date": r["session_date"],
                "session_time": (r["session_time"] or "").strip() or None,
                "location": (r["location"] or "").strip() or None}

    # ------------------------------------------------------------- next stops

    def next_stops(self, session: dict, items: dict[str, dict], journeys: dict[str, list[dict]],
                   outcomes: dict[str, str | None]) -> dict[str, list[dict]]:
        """Per item number where the matter goes after ``session``, oldest first.

        Two sources: the agendas it already stands on (stations of
        ``journeys`` after this session, with ``ksinr`` and ``item_number``),
        and the route its template plans (without). ``items`` are agenda rows
        by item number, ``outcomes`` what is known of the result here.

        A planned stop is named only while it is still ahead, only when the
        item was neither postponed nor withdrawn here, and only while nothing
        that happened since contradicts it (``_still_planned``). A planned stop
        behind us either took place — then it is a station — or did not."""
        kvonrs = sorted({r["kvonr"] for r in items.values() if r.get("kvonr")})
        texte: dict[int, str] = {}
        if kvonrs:
            ph = ",".join("?" * len(kvonrs))
            texte = {r["kvonr"]: r["raw_text"] for r in self._conn.execute(
                f"SELECT kvonr, raw_text FROM council_templates WHERE kvonr IN ({ph})", kvonrs)}
        datum, hier, heute = session["session_date"][:10], _norm(session["committee"]), date.today().isoformat()
        kalender = self._calendar_from(heute)
        gremien = self._known_bodies()
        zurueck = self._withdrawn(session["ksinr"])
        out: dict[str, list[dict]] = {}
        for nr, r in items.items():
            weg = journeys.get(nr) or []
            i = next((i for i, s in enumerate(weg) if s["ksinr"] == session["ksinr"]), None)
            stopps = [] if i is None else [
                {"committee": s["committee"], "session_date": s["session_date"][:10], "public": True,
                 "ksinr": s["ksinr"], "item_number": s["item_number"]} for s in weg[i + 1:]]
            folge = report_facts.planned_sequence(texte.get(r.get("kvonr") or 0))
            ort = next((i for i, (b, d) in enumerate(folge) if d == datum and _norm(b) == hier), None)
            if (ort is not None and outcomes.get(nr) != "postponed" and _short_number(nr) not in zurueck
                    and course.outcome_from_title(r.get("title")) != "postponed"):
                spaeter = [] if i is None else weg[i + 1:]
                ratstage = {d for b, d in folge if _norm(b) == "rat"}
                for j, (body, tag) in enumerate(folge):
                    danach = tag > datum or (tag == datum and j > ort)
                    if (danach and tag >= heute and _norm(body) in gremien
                            and self._still_planned(_norm(body), tag, spaeter)
                            # The calendar hardly ever lists the administrative committee;
                            # it sits on the evening of the council and moves with it.
                            and (self._in_calendar(kalender, _norm(body), tag) if _norm(body) != _PRIVATE_BODY
                                 else tag not in ratstage or self._in_calendar(kalender, "rat", tag))):
                        stopps.append({"committee": body, "session_date": tag, "public": _norm(body) != _PRIVATE_BODY,
                                       "ksinr": None, "item_number": None})
            if stopps:
                rang = {(_norm(b), d): j for j, (b, d) in enumerate(folge)}
                # On one evening the council comes last, the rest as planned.
                stopps.sort(key=lambda s: (s["session_date"], _norm(s["committee"]) == "rat",
                                           rang.get((_norm(s["committee"]), s["session_date"]), -1)))
                out[nr] = stopps
        return out

    @staticmethod
    def _still_planned(body: str, tag: str, later: list[dict]) -> bool:
        """Does a planned stop hold against the agendas the item has stood on
        since? Not when it was postponed on one of them, not when that body has
        it on another day, and not after the council, which has the last word."""
        for s in later:
            hier = _norm(s["committee"])
            if s.get("outcome") == "postponed" or hier == body or (hier == "rat" and tag > s["session_date"][:10]):
                return False
        return True

    def _known_bodies(self) -> set[str]:
        """Every committee that ever met. A route names others now and then:
        half a sentence, or a committee by a name it does not have."""
        return {_PRIVATE_BODY, "rat", *(_norm(r["committee"]) for r in self._conn.execute(
            "SELECT DISTINCT committee FROM council_sessions"))}

    def _withdrawn(self, ksinr: int) -> set[str]:
        """The items of a session its minutes call withdrawn or taken off,
        by their short number."""
        return {_short_number(t) for d in self._conn.execute(
                    "SELECT item_number, raw_result FROM council_decisions WHERE ksinr = ? AND kind = 'decision' "
                    "AND outcome IN ('no_decision', 'settled') AND raw_result IS NOT NULL", (int(ksinr),))
                if _WITHDRAWN_RE.search(d["raw_result"]) for t in (d["item_number"] or "").split("/")}

    def _calendar_from(self, tag: str) -> dict[str, set[str]]:
        """Every known date from ``tag`` on, per committee: sessions and calendar."""
        out: dict[str, set[str]] = {}
        try:
            rows = self._conn.execute(
                "SELECT committee, session_date FROM council_sessions WHERE session_date >= ? "
                "UNION SELECT committee, session_date FROM council_scheduled_sessions WHERE session_date >= ?",
                (tag, tag)).fetchall()
        except sqlite3.OperationalError as error:
            if not tabelle_fehlt(error):
                raise
            return out
        for r in rows:
            out.setdefault(_norm(r["committee"]), set()).add(r["session_date"][:10])
        return out

    @staticmethod
    def _in_calendar(kalender: dict[str, set[str]], body: str, tag: str) -> bool:
        """Does the calendar bear the date out? Without any later date of the
        committee it says nothing, and the template keeps its word."""
        tage = kalender.get(body)
        return not tage or tag in tage or max(tage) < tag

    # ------------------------------------------------------ the complete path

    def complete_journeys(self, items: dict[str, dict],
                          journeys: dict[str, list[dict]]) -> dict[str, list[dict]]:
        """The journeys with the stations the matter had under another number.

        A station that carries a number other than the item's own is labelled
        with it (``template_number``). Oldest first; a session appears once,
        and the item's own row wins."""
        zusatz = self._family_stations(items)
        for nr, stationen in self._motion_stations(items).items():
            zusatz.setdefault(nr, []).extend(stationen)
        out: dict[str, list[dict]] = {}
        for nr in items:
            eigene = [dict(s) for s in journeys.get(nr) or []]
            schon = {s["ksinr"] for s in eigene}
            neu = []
            for s in zusatz.get(nr) or []:
                if s["ksinr"] not in schon:
                    schon.add(s["ksinr"])
                    neu.append(s)
            # A motion on its own first evening has no path yet.
            if not neu or (not eigene and len(neu) < 2):
                out[nr] = eigene
                continue
            zeiten = self._session_times([s["ksinr"] for s in (*eigene, *neu)])
            out[nr] = sorted([*eigene, *neu], key=lambda s: (
                s["session_date"], zeiten.get(s["ksinr"], ""), _norm(s["committee"]) == "rat", s["ksinr"]))
        return out

    def _session_times(self, ksinrs: list[int]) -> dict[int, str]:
        ph = ",".join("?" * len(ksinrs))
        return {r["ksinr"]: (r["session_time"] or "").strip() for r in self._conn.execute(
            f"SELECT ksinr, session_time FROM council_sessions WHERE ksinr IN ({ph})", ksinrs)}

    def _family_stations(self, items: dict[str, dict]) -> dict[str, list[dict]]:
        """Stations of the other versions of a template: „26/0681/1“ finds „26/0681“."""
        basis = {nr: basen[0] for nr, r in items.items()
                 if len(basen := vorlagen_basen(r.get("template_number"))) == 1
                 and not _SERIES_RE.search(r.get("title") or "")}
        if not basis:
            return {}
        gesucht = sorted(set(basis.values()))
        ph = ",".join("?" * len(gesucht))
        familien: dict[str, set[str]] = {}
        for r in self._conn.execute(
                "SELECT DISTINCT TRIM(template_number) AS tn FROM council_agenda_items "
                f"WHERE is_public = 1 AND substr(TRIM(template_number), 1, 7) IN ({ph})", gesucht):
            if len(vorlagen_basen(r["tn"])) == 1:
                familien.setdefault(vorlagen_basen(r["tn"])[0], set()).add(r["tn"])
        familien = {b: tns for b, tns in familien.items() if len(tns) > 1}
        wege = self._vorlagen_wege([tn for tns in familien.values() for tn in tns])
        out: dict[str, list[dict]] = {}
        for nr, b in basis.items():
            eigen = (items[nr].get("template_number") or "").strip()
            for tn in sorted(familien.get(b, ()), reverse=True):
                if tn != eigen:
                    out.setdefault(nr, []).extend({**s, "template_number": tn} for s in wege.get(tn, []))
        return out

    def _motion_stations(self, items: dict[str, dict]) -> dict[str, list[dict]]:
        """Stations of a dated motion in every committee, by title, sender and date."""
        staemme = {nr: stamm for nr, r in items.items()
                   if (stamm := course.motion_stem(r.get("title"))) and course.DATED_RE.search(stamm)}
        wege = self.motion_journeys(set(staemme.values()))
        # The result by item number, as ``_vorlagen_wege`` reads it: the minutes
        # drop the sender from the title, so the stem alone does not find it.
        ksinrs = sorted({s["ksinr"] for weg in wege.values() for s in weg})
        ergebnis: dict[tuple[int, str], str] = {}
        if ksinrs:
            ph = ",".join("?" * len(ksinrs))
            for d in self._conn.execute(
                    "SELECT ksinr, item_number, outcome FROM council_decisions "
                    f"WHERE ksinr IN ({ph}) AND kind = 'decision' AND outcome IS NOT NULL ORDER BY id", ksinrs):
                for t in (d["item_number"] or "").split("/"):
                    ergebnis.setdefault((d["ksinr"], _short_number(t)), d["outcome"])
        out: dict[str, list[dict]] = {}
        for nr, stamm in staemme.items():
            eigen = (items[nr].get("template_number") or "").strip()
            for s in wege.get(stamm, []):
                if s["item_number"] is None:
                    continue  # only the minutes know it: no agenda item to link to
                station = {k: s[k] for k in ("ksinr", "committee", "session_date", "item_number", "outcome")}
                station["outcome"] = ergebnis.get((s["ksinr"], _short_number(s["item_number"]))) or s["outcome"]
                tn = (s.get("template_number") or "").strip()
                if tn and tn != eigen:
                    station["template_number"] = tn
                out.setdefault(nr, []).append(station)
        return out

    # ------------------------------------------- templates the text names

    #: „Vorlage 26/0069“ in running text — not the start of a longer number
    #: („26/07800“) and not a date („12/2026“ has two digits, then four, too:
    #: the year guard below).
    _CITED = re.compile(r"(?<![\d/])(\d{2}/\d{4}(?:/\d{1,2})?)(?![\d/])")

    def cited_templates(self, kvonr: int | None, before: str, *, ohne: set[str | None] | None = None,
                        limit: int = 3) -> list[dict]:
        """Earlier templates the text of this one names, newest first: number,
        title and the last session before ``before`` that dealt with it, with
        the recorded result. Only what the text itself says — no search for
        something similar. ``ohne``: numbers the item's own path already has."""
        if not kvonr:
            return []
        v = self._conn.execute("SELECT template_number, raw_text FROM council_templates WHERE kvonr = ?",
                               (int(kvonr),)).fetchone()
        if not v:
            return []
        eigene = set(vorlagen_basen(v["template_number"]))
        genannt = [tn for tn in dict.fromkeys(self._CITED.findall(v["raw_text"] or ""))
                   if tn[:7] not in eigene and tn not in (ohne or ())]
        if not genannt:
            return []
        ph = ",".join("?" * len(genannt))
        titel = {r["template_number"].strip(): r["title"] for r in self._conn.execute(
            f"SELECT template_number, title FROM council_templates WHERE template_number IN ({ph})", genannt)}
        out = []
        for tn, stationen in self._vorlagen_wege(genannt).items():
            frueher = [s for s in stationen if s["session_date"][:10] < before[:10]]
            if not frueher or not titel.get(tn):
                continue
            s = next((s for s in reversed(frueher) if s["outcome"]), frueher[-1])
            d = self._conn.execute(
                "SELECT id, item_number, outcome, vote FROM council_decisions "
                "WHERE ksinr = ? AND kind = 'decision' AND template_number = ? ORDER BY id LIMIT 1",
                (s["ksinr"], tn)).fetchone()
            kurz = self._titel_zerlegen(course.strip_applicant(course.strip_result(titel[tn])))[1]
            out.append({"template_number": tn, "title": kurz or titel[tn], **{k: s[k] for k in (
                "ksinr", "committee", "session_date", "item_number", "outcome")},
                "vote": d["vote"] if d else None, "decision_id": d["id"] if d else None})
        out.sort(key=lambda e: e["session_date"], reverse=True)
        return out[:limit]
