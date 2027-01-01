"""Personen: Ratsmitglieder, Verwaltung, Namensformen, Anwesenheit.

Fünfter Schnitt an ``store.py``. Hier liegt die heikelste Ecke des Bestands:
Ein Protokoll schreibt „Ratsherr Ellberg", „Bernhard Ellberg" oder
„Ausschussvorsitzender Ellberg" — und alle drei sollen auf dieselbe Person
zeigen, ohne einen Namensvetter mitzunehmen. Die Regeln dafür (``_ANREDEN``,
``_HONORIFICS``, ``namensteile``, ``_spricht_diese_person``) gehören
zusammen; sie lagen über 900 Zeilen verteilt.

Die drei Klassenattribute sind mit umgezogen: Ohne sie wären die Methoden
hier, ihre Vokabellisten aber drüben — und genau daraus ist am 02.09.2026 ein
Fehler entstanden (zwei Listen gleichen Namens, die zweite überschrieb die
erste still).

Die Wortbeitrags-Abfragen sind NICHT hier: Sie fragen über eine Person, aber
sie gehören den Wortbeiträgen.
"""
from __future__ import annotations

import re
import sqlite3
from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta
from contextlib import AbstractContextManager
from functools import lru_cache
from typing import Any, NamedTuple

from kern import person_lock
from kern.dbfehler import tabelle_fehlt
from council import committee_rules, person_lock_apply
from council.parties import classify_faction
from council.store_basis import StoreBasis


class _Present(NamedTuple):
    """One entry of an attendance list, seen from a surname."""
    slug: str
    parties: frozenset[str]
    role: str
    full: bool   # with a first name


class _Namesakes(NamedTuple):
    """Everyone with one surname: per session who was there, and per person
    (listed with a first name) first day, last day and all parties."""
    present: dict[int, list[_Present]]
    people: dict[str, tuple[str, str, frozenset[str]]]
    names: dict[str, str]
    listed: set[int]   # sessions that have an attendance list at all


class NameIndex(NamedTuple):
    """Who is who in the attendance lists. Shared between requests: read only."""
    canon: dict[str, str]             # name form → canonical form
    spellings: dict[str, list[str]]   # canonical form → raw names as listed


class PersonenMixin(StoreBasis):
    """Die Personen-Abfragen — nur zum Mitvererben."""

    # Vertretungs- und Zeit-Notizen sind keine Ämter („Für Oberbürgermeister
    # Krogmann", „bis TOP 8.2") — nur echte Amtsbezeichnungen zählen.
    _ROLLEN_RE = re.compile(
        r"(?i)^(erste[rn]?\s+)?(oberbürgermeister(in)?|stadtkämmer(er|in)|"
        r"stadtbaur(at|ätin)|stadtr(at|ätin))$")

    #: Funktionsangabe des Beteiligungsberichts, die „diese Person sitzt im
    #: Stadtrat" behauptet — mit optionalem Klammerzusatz, wie ihn der Bericht
    #: auch anderswo führt („1. Kreisrat (Vorsitzender)").
    _FUNKTION_RATSMITGLIED = re.compile(r"(?i)^ratsmitglied(\s*\(.*\))?$")

    #: Name des Plenar-Gremiums in den Sitzungsdaten. Es ist der Prüfstein für
    #: ein Ratsmandat (s. list_members) — die Ausschüsse führen daneben
    #: beratende Mitglieder, die dem Rat nicht angehören.
    PLENUM = "Rat"

    #: Die Zeilen der Anwesenheitslisten, die für ein Mandat sprechen. Nicht
    #: die der Verwaltung im Rat: Bis 2014 steht der Oberbürgermeister dort in
    #: 22 Sitzungen als Vorsitz, und Gerd Schwandner galt deshalb als
    #: Ratsmitglied.
    _MANDATE_ROWS = (
        "a.role IN ('member','chair') AND a.name IS NOT NULL AND a.name != '' "
        "AND NOT (cs.committee = 'Rat' AND COALESCE(a.party, '') = 'Verwaltung')")

    #: Wörter, die im Fraktions-Feld nur die ROLLE beschreiben („Beratendes
    #: Mitglied", „beratend", „Verwaltung") — sie benennen keine entsendende
    #: Organisation und taugen deshalb nicht als Herkunfts-Label.
    _ROLLEN_LABEL = re.compile(
        r"^(beratend\w*|beratende[sr]?\s+mitglied\w*|gast|gäste|verwaltung|"
        r"protokoll\w*|stellv\w*|vertretung|mitglied\w*)$", re.IGNORECASE)

    #: Anreden, die vor einem Namen stehen dürfen, ohne ihn zu einem anderen zu
    #: machen. Ohne die Liste hielte „Ratsfrau Hufeland" einen Vornamen für
    #: vorhanden und fiele aus der Zuordnung.
    #: Rollen zählen mit: „Ratsvorsitzender Harms" ist eine Funktion plus
    #: Nachname, kein zweiter Name — genau wie „Ratsherr Harms".
    _ANREDEN = {"ratsfrau", "ratsherr", "frau", "herr", "ratsmitglied",
                "oberbuergermeister", "oberbürgermeister", "buergermeister",
                "bürgermeister", "stadtrat", "staedtrat",
                "ratsvorsitzender", "ratsvorsitzende", "vorsitzender", "vorsitzende",
                "ausschussvorsitzender", "ausschussvorsitzende"}

    # Titel UND Anreden: „Herr Jens Freymuth" und „Jens Freymuth" sind dieselbe
    # Person — ohne die Anreden entstanden Dubletten im Mitglieder-Verzeichnis
    # (Tims Befund 10.08.). Adelspartikel („zu", „von") bleiben absichtlich
    # stehen — sie gehören zum Nachnamen.
    # Amtstitel gehören mit rein, wenn sie wie ein Vorname direkt VOR dem
    # Namen in der Anwesenheitsliste stehen — „Stadtkämmerin Dr. Julia
    # Figura" statt „Dr. Julia Figura" (Tims Figura-Befund 19.08.: Krogmann
    # bekam sein Stadt-Badge, weil sein voller Vorname im Sprecher-Text
    # stand und die Dublette auflöste — „Dr. Figura" allein hatte dazu
    # keine Chance). Ohne diese Wörter hier entstehen zwei _person_slug()
    # für dieselbe Person: das Frontend sieht zwei Kandidaten für den
    # Nachnamen und verweigert bei fehlendem Vornamen lieber jedes Badge,
    # statt eins zu raten. Dieselbe Wortliste wie in _ROLLEN_RE, nur ohne
    # das optionale „Erste[rn]"-Präfix (das steht nur im note-Feld, nie
    # direkt im name-Feld) — dafür in gefalteter UND ungefalteter Form,
    # weil _person_slug faltet (ä→ae) und namensteile() das nicht tut.
    _HONORIFICS = {"prof", "dr", "dipl", "ing", "med",
                   "herr", "frau", "ratsherr", "ratsfrau",
                   "oberbürgermeister", "oberbürgermeisterin",
                   "oberbuergermeister", "oberbuergermeisterin",
                   "stadtkämmerer", "stadtkämmerin",
                   "stadtkaemmerer", "stadtkaemmerin",
                   "stadtbaurat", "stadtbaurätin", "stadtbauraetin",
                   "stadtrat", "stadträtin", "stadtraetin"}

    #: NUR für die Anzeige: die vier Anreden, die vor einem Namen wegfallen.
    #: Sie hieß bis 02.09.2026 ebenfalls ``_ANREDEN`` — und überschrieb damit
    #: still die längere Liste weiter oben, die auch Rollen kennt
    #: („Ausschussvorsitzender Behrens"). Zwei Klassenattribute mit demselben
    #: Namen: Das zweite gewinnt, und das erste war tot. Gemessen hat das 39
    #: Wortbeiträge in zehn Sprecher-Formen gekostet — sie waren keiner Person
    #: zugeordnet.
    _ANREDEN_ANZEIGE = {"herr", "frau", "ratsherr", "ratsfrau"}

    def council_roster_before(self, ksinr: int, since: str | None = None) -> list[dict]:
        """Die Anwesenheitsliste der jüngsten Ratssitzung VOR dieser — das
        Sprecher-Verzeichnis für die Live-Verfolgung (``council/livetracker``).

        Das Protokoll der laufenden Sitzung gibt es live noch nicht; der Rat
        ist aber derselbe wie beim letzten Mal. Zurück kommen Mitglieder,
        Vorsitz und Verwaltung (Gäste und Protokollführung reden nicht zur
        Sache) mit ``name``, ``party``, ``role``. Ohne Vorgängerin mit
        Liste: leer — dann rät der Tracker die Fraktion nicht, er lässt sie
        weg.

        ``since`` (ISO-Datum) lässt nur Vorgängerinnen ab diesem Tag gelten:
        der Beginn einer Wahlperiode, vor dem die Liste den alten Rat zeigt."""
        from council import live as live_mod

        datum = self._conn.execute(
            "SELECT session_date FROM council_sessions WHERE ksinr = ?", (ksinr,)
        ).fetchone()
        if not datum:
            return []
        kandidaten = self._conn.execute(
            """SELECT s.ksinr, s.committee, s.session_date FROM council_sessions s
               WHERE s.session_date < ? AND s.ksinr <> ?
                 AND EXISTS (SELECT 1 FROM council_attendance a WHERE a.ksinr = s.ksinr)
               ORDER BY s.session_date DESC, s.ksinr DESC""",
            (datum[0], ksinr),
        ).fetchall()
        if since:
            kandidaten = [r for r in kandidaten if r["session_date"] >= since]
        quelle = next((r["ksinr"] for r in kandidaten if live_mod.is_council(r["committee"])), None)
        if quelle is None:
            return []
        rows = self._conn.execute(
            """SELECT name, COALESCE(party, '') AS party, COALESCE(role, '') AS role
               FROM council_attendance
               WHERE ksinr = ? AND role IN ('member', 'chair', 'administration')
               ORDER BY party, name""",
            (quelle,),
        ).fetchall()
        return [dict(r) for r in rows if not person_lock.is_placeholder(r["name"])]

    def salutations(self, names: list[str], minutes: int = 30) -> dict[str, tuple[str, str | None]]:
        """``name → ("Herr" | "Frau", office | None)`` as the attendance lists of
        the latest council minutes print it ("Frau Erste Stadträtin Dr. Julia
        Figura"). Whoever no list names is missing — never guessed from a first
        name. Needed because two council members share a surname and the chair
        only says "Herr Bernhardt" (``council/live_floor.py``)."""
        from council import live as live_mod

        rows = self._conn.execute(
            """SELECT p.ksinr, s.committee FROM council_protocols p
               JOIN council_sessions s ON s.ksinr = p.ksinr
               WHERE p.raw_text IS NOT NULL ORDER BY s.session_date DESC, p.ksinr DESC""").fetchall()
        out: dict[str, tuple[str, str | None]] = {}
        for row in [r for r in rows if live_mod.is_council(r["committee"])][:minutes]:
            missing = [n for n in names if n not in out]
            if not missing:
                break
            text = self._conn.execute(
                "SELECT raw_text FROM council_protocols WHERE ksinr = ?", (row["ksinr"],)).fetchone()[0]
            for name in missing:
                m = re.search(
                    r"\b(Herr|Frau)\s+((?:Erste[r]?\s+)?(?:(?:Ober)?[Bb]ürgermeister(?:in)?|Stadt(?:rat|rätin|baurat|baurätin))\s+)?"
                    + r"\s+".join(re.escape(w) for w in name.split()) + r"\b", text)
                if m:
                    out[name] = (m[1], " ".join(m[2].split()) if m[2] else None)
        return out

    def attendance_of(self, ksinrs: Iterable[int]) -> dict[int, list[dict]]:
        """Who sat for which party in these sessions: ``{ksinr: [{name, party}]}``."""
        wanted = sorted(set(ksinrs))
        out: dict[int, list[dict]] = {k: [] for k in wanted}
        for r in self._conn.execute(
                f"SELECT ksinr, name, party FROM council_attendance WHERE ksinr IN ({','.join('?' * len(wanted))})", wanted):
            if not person_lock.is_placeholder(r["name"]):
                out[r["ksinr"]].append({"name": r["name"], "party": r["party"]})
        return out

    def get_attendance(self, ksinr: int) -> list[dict]:
        rows = self._conn.execute(
            "SELECT name, party, role, note FROM council_attendance WHERE ksinr = ? ORDER BY id", (ksinr,)
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def public_attendance(rows: list[dict]) -> list[dict]:
        """An attendance list as it may leave the house: a locked person stays
        as one anonymous entry, so that the total is right — without party,
        office or note, which would name them again."""
        return [{"name": person_lock.PLACEHOLDER, "party": None, "role": "member", "note": None}
                if person_lock.is_placeholder(r["name"]) else r for r in rows]

    def original_texts(self) -> AbstractContextManager[None]:
        """Read stored texts unchanged, also the names of locked people.

        Only for code that writes the text back or reads the city's document
        again: everything else would put a name out that must not be seen."""
        return person_lock_apply.plain_texts(self._conn)

    def save_person(self, kpenr: int, name: str, current_faction: str | None) -> None:
        if person_lock_apply.is_final(name):
            return
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                "INSERT INTO council_persons (kpenr, name, current_faction, fetched_at) "
                "VALUES (?,?,?,?) ON CONFLICT(kpenr) DO UPDATE SET "
                "name=excluded.name, current_faction=excluded.current_faction, "
                "fetched_at=excluded.fetched_at",
                (kpenr, name, current_faction, now),
            )

    def person_numbers(self) -> list[int]:
        """Alle je abgerufenen Personen-Nummern des Ratsinformationssystems —
        auch die der Ausgeschiedenen, die dort in keiner Liste mehr stehen."""
        return [r[0] for r in self._conn.execute("SELECT kpenr FROM council_persons ORDER BY kpenr")]

    def save_memberships(self, kpenr: int, rows: list[dict]) -> int:
        """Replace all Gremien-Mitgliedschaften of one person (full refresh)."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute("DELETE FROM council_memberships WHERE kpenr = ?", (kpenr,))
            for r in rows:
                self._conn.execute(
                    "INSERT INTO council_memberships "
                    "(kpenr, kgrnr, committee, role, valid_from, valid_until, fetched_at) VALUES (?,?,?,?,?,?,?)",
                    (kpenr, r.get("kgrnr"), r.get("committee") or "", r.get("role"),
                     r.get("valid_from"), r.get("valid_until"), now),
                )
        return len(rows)

    def replace_committee_seats(self, rows: list[dict]) -> int:
        """Die Besetzung aller Gremien auf einmal ersetzen (council.committee_seats).

        In EINER Transaktion: Ein Abbruch mittendrin ließe sonst einen Rat
        ohne Ausschüsse stehen, und der Mehrheitsrechner rechnete auf einem
        halben Stand weiter, ohne dass es jemand merkt."""
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute("DELETE FROM council_committee_seats")
            for r in rows:
                self._conn.execute(
                    "INSERT INTO council_committee_seats (committee, kgrnr, position, kpenr, "
                    "name, faction, role, voting, fetched_at) VALUES (?,?,?,?,?,?,?,?,?)",
                    (r["committee"], r.get("kgrnr"), int(r["position"]), r.get("kpenr"),
                     r["name"], r.get("faction"), r.get("role"), 1 if r.get("voting") else 0, now),
                )
        return len(rows)

    def committee_seats(self) -> list[dict]:
        """Die gespeicherte Besetzung aller Gremien, je Gremium in der
        Reihenfolge des Ratsinfos. Leer, solange noch nie abgerufen wurde."""
        try:
            rows = self._conn.execute(
                "SELECT committee, kgrnr, position, kpenr, name, faction, role, voting, fetched_at "
                "FROM council_committee_seats ORDER BY committee, position").fetchall()
        except sqlite3.OperationalError as exc:
            if tabelle_fehlt(exc):
                return []
            raise
        return [dict(r) for r in rows]

    def person_stammdaten_for_names(self, names: list[str]) -> dict | None:
        """RIS-Stammdaten für eine Person, gematcht über die Namens-Slugs der
        Anwesenheitsdaten: aktuelle Fraktion (RIS-Stand) + offizielle
        Gremien-Mitgliedschaften mit von/bis, neueste zuerst."""
        if not names:
            return None
        # Gefaltet auf die kanonische Namensform (:meth:`person_slug`): Das
        # Ratsinformationssystem führt seine Stammdaten unter genau einer Form,
        # die Anwesenheitslisten können eine andere nennen — ohne die Faltung
        # stünde ein Profil ohne Mandat und ohne Fraktion da.
        want = {self.person_slug(n) for n in names}
        person = None
        for r in self._conn.execute("SELECT kpenr, name, current_faction, fetched_at FROM council_persons"):
            if self.person_slug(r["name"]) in want:
                person = dict(r)
                break
        if not person:
            return None
        ms = self._conn.execute(
            "SELECT kgrnr, committee, role, valid_from, valid_until FROM council_memberships "
            "WHERE kpenr = ? ORDER BY (valid_until IS NULL) DESC, COALESCE(valid_until,'9999') DESC, valid_from DESC",
            (person["kpenr"],),
        ).fetchall()
        person["memberships"] = [dict(r) for r in ms]
        term_end = self._ris_term_end(person.pop("fetched_at"))
        for m in person["memberships"]:
            if term_end and not m["valid_until"] and (m["valid_from"] or "") <= term_end:
                m["valid_until"] = term_end
        person["memberships"] = self._with_council_chair(
            person["name"], self._without_left_over(person["name"], person["memberships"]))
        return person

    @staticmethod
    def _with_council_chair(name: str, memberships: list[dict]) -> list[dict]:
        """The chair of the council itself and the deputies: the council
        information system lists them as plain members
        (``committee_rules.COUNCIL_CHAIR``)."""
        rule = committee_rules.COUNCIL_CHAIR
        role = ("Ratsvorsitzende/r" if name == rule.name
                else "Stellv. Ratsvorsitzende/r" if name in rule.deputies else None)
        if not role:
            return memberships
        start = committee_rules.TERM_START
        end = (date.fromisoformat(start) - timedelta(days=1)).isoformat()
        out: list[dict] = []
        for m in memberships:
            if m["committee"] != "Rat" or m["valid_until"]:
                out.append(m)
                continue
            earlier = (m["valid_from"] or "") < start
            out.append({**m, "role": role, "valid_from": start if earlier else m["valid_from"]})
            if earlier:
                out.append({**m, "valid_until": end})
        return sorted(out, key=lambda m: m["valid_until"] is not None)

    @staticmethod
    def _without_left_over(name: str, memberships: list[dict]) -> list[dict]:
        """Close what the council information system forgot to close at the
        change of term (``committee_rules.LEFT_OVER``). Whoever only gave up
        the chair stays a member from the first day of the new term."""
        start = committee_rules.TERM_START
        end = (date.fromisoformat(start) - timedelta(days=1)).isoformat()
        out: list[dict] = []
        for m in memberships:
            kind = committee_rules.LEFT_OVER.get((m["committee"], name))
            chair = "vorsitz" in (m["role"] or "").casefold()
            if not kind or m["valid_until"] or (m["valid_from"] or "") >= start or (kind == "chair" and not chair):
                out.append(m)
                continue
            if kind == "chair":
                out.append({**m, "role": "Ausschussmitglied", "valid_from": start})
            out.append({**m, "valid_until": end})
        return sorted(out, key=lambda m: m["valid_until"] is not None)

    #: From this many people on, a refresh of the master data counts as one.
    #: The run of 15.11.2026 stopped after a single entry.
    RIS_ABRUF_AB = 20

    def _ris_term_end(self, fetched_at: str) -> str | None:
        """The last day of a council term this person did not outlast, or
        ``None`` when their entry is up to date.

        The council information system lists only who holds an office now.
        Whoever leaves drops off that list and is never fetched again, so our
        copy keeps their offices open for good: on 21.12.2026 the pages of
        25 members who left with the October election still showed them in
        office."""
        latest = self._conn.execute("SELECT MAX(fetched_at) FROM council_persons").fetchone()[0]
        term = self._term_of(latest)
        if term is None or fetched_at[:10] >= f"{term}-11-01":
            return None
        n = self._conn.execute(
            "SELECT COUNT(*) FROM council_persons WHERE fetched_at >= ?", (f"{term}-11-01",)).fetchone()[0]
        return f"{term}-10-31" if n >= self.RIS_ABRUF_AB else None

    @classmethod
    def namensteile(cls, anzeige: str) -> tuple[str, str]:
        """„Dr. Ruth Regina Drügemöller" → ``("ruth", "druegemoeller")``.

        (vorname_gefaltet, nachname_gefaltet) — Nachname ist das letzte Token
        (Bindestrich-Namen sind EIN Token), Titel zählen nicht als Vorname.

        Steht hier als Klassenmethode und nicht mehr als Verschachtelung in
        :meth:`personen_lexikon`, weil sie außerhalb gebraucht wird: Wer einen
        Namen **gegen** das Lexikon hält (die Aufsichtsorgane des
        Beteiligungsberichts tun das), muss ihn genauso falten wie das Lexikon
        selbst. Eine zweite, leicht abweichende Faltung träfe an den Umlauten
        und Titeln nichts mehr — und niemand sähe es, weil ein Fehltreffer wie
        ein fehlender Eintrag aussieht.

        Titel-Erkennung mit abgestreiften Satzzeichen (``-Ing`` → ``ing``):
        ``_person_slug`` zerlegt an allem, was kein Buchstabe ist, und sah
        „Ing" deshalb schon immer als Titel — hier zählte der Bindestrich noch
        mit, und „Prof. Dr.-Ing. Manfred Weisensee" bekam den Vornamen „-ing".
        Zwei Faltungen desselben Namens dürfen nicht verschiedene Personen
        sehen: Die eine bildete den Slug ``manfred-weisensee``, die andere
        hielt ihn für einen Namensvetter von „Prof. Dr.-Ing. Weisensee"."""
        toks = [t for t in anzeige.replace(".", " ").split()
                if t.strip("-–—").lower() not in cls._HONORIFICS]
        if not toks:
            return "", ""
        return (cls._falte_namen(toks[0]) if len(toks) > 1 else "",
                cls._falte_namen(toks[-1]))

    @classmethod
    def tippfehler_ratsmitglied(cls, vorname: str, nachname: str,
                                position: str | None,
                                nach_paar: dict[tuple[str, str], list[dict]]
                                ) -> dict | None:
        """Der Beteiligungsbericht schreibt ein Ratsmitglied falsch — welcher
        Lexikon-Eintrag ist gemeint? ``None``, wenn die Regel nicht greift.

        Der Bericht ist ein gesetztes PDF und hat Druckfehler: „Claudia
        Oeljeschl**e**ger" (statt -schläger) und „Jens Lükerman" (statt
        -mann). Beide sitzen im Rat und stehen längst im Verzeichnis; der
        strenge Abgleich über Vor- UND Nachnamen findet sie trotzdem nicht,
        und zwei berechtigte Links auf die Personen-Seite gehen verloren.

        Geraten wird trotzdem nicht — geheilt wird nur, wo **alle drei**
        Bedingungen zusammenkommen:

        1. **Der Bericht nennt die Funktion „Ratsmitglied".** Die Quelle
           behauptet also selbst, dass diese Person im Stadtrat sitzt; wir
           suchen dann im Verzeichnis der Ratsmitglieder nach genau der
           Person, die sie meint. Ohne diese Bedingung liefe die Regel über
           alle 116 Namen des Berichts — auch über Beschäftigtenvertretungen
           und Vertreter der Mitgesellschafter, die im Rat gar nichts zu
           suchen haben und deren Nachname zufällig um einen Buchstaben neben
           dem eines Ratsmitglieds liegen darf.
        2. **Der Vorname stimmt exakt.** Ein Druckfehler trifft selten zwei
           Wörter; zwei verschiedene Menschen unterscheiden sich dagegen fast
           immer schon im Vornamen. Ohne diese Bedingung würde aus „Meier"
           ein „Meyer" und aus zwei Familien eine.
        3. **Der Nachname weicht um höchstens einen Buchstaben ab.** Das ist
           die Reichweite eines Druckfehlers — ein fehlendes „n", ein „e"
           statt „ä". Ohne diese Bedingung (etwa bei Abstand 2) fielen
           „Schmidt" und „Schmitz" zusammen.

        Jede Bedingung für sich wäre zu lose: Funktion allein heilte jeden
        Verwechsler unter 300 Ratszeilen, Vorname allein jeden Namensvetter,
        Buchstabenabstand allein jede zufällige Nachbarschaft im Alphabet.
        Zusammen treffen sie Druckfehler und nicht zwei verschiedene Menschen.

        **Mehr als ein Kandidat heißt gescheitert.** Ein fehlender Link ist
        ein fehlender Link; ein falscher ist eine Falschaussage über einen
        namentlich genannten Menschen.
        """
        if not vorname or not nachname:
            return None
        if not (position and cls._FUNKTION_RATSMITGLIED.match(position.strip())):
            return None
        treffer = [e for (v, n), liste in nach_paar.items()
                   if v == vorname and cls._ein_buchstabe_abstand(n, nachname)
                   for e in liste if e.get("art") == "council"]
        return treffer[0] if len(treffer) == 1 else None

    def personen_lexikon(self, members: list[dict] | None = None) -> list[dict]:
        """Das Personen-Lexikon für die Badges im Antwort-Text (Tims Wunsch
        12.08.): Ratsmitglieder aus dem Verzeichnis (Partei, Zeitraum,
        Personen-Seite) plus Verwaltungsleute aus den Anwesenheitslisten —
        deren Amt kommt aus den Protokoll-Notizen selbst („Stadtkämmerin",
        „Oberbürgermeister"), nicht aus Weltwissen. `aktiv` heißt: in den
        letzten zwölf Monaten in einer Anwesenheitsliste — dieselbe
        selbstheilende Regel wie bei der Parteien-Zeile; Ehemalige zeigen
        ehrlich nur den belegten Zeitraum.

        Dritte Quelle (Tims Auftrag 17.08.): die Aufsichtsorgane der
        städtischen Gesellschaften aus dem Beteiligungsbericht — Landrätin und
        Kreistagsmitglieder der Gemeinschaftsgesellschaften, Beschäftigten-
        und Mitgesellschafter-Vertretungen. Sie standen bis dahin namenlos da,
        weil sie in keiner Anwesenheitsliste des Stadtrats vorkommen. Ihre
        Rolle ist die **Funktion aus dem Bericht**, ihr Zeitraum sind die
        **Berichtsjahrgänge**, in denen sie vorkommen — mehr ist nicht belegt
        (s. :meth:`_beteiligungs_personen`).

        ``members`` is the result of :meth:`list_members`, if the caller has it."""
        from datetime import date, timedelta
        as_of_date = (date.today() - timedelta(days=365)).isoformat()
        namensteile = self.namensteile

        out: list[dict] = []
        gesehen: set[str] = set()
        offices = self._administration()
        council_until: dict[str, str] = {}
        for m in members if members is not None else self.list_members():
            vor, nach = namensteile(m["name"])
            if not nach:
                continue
            office = offices.get(m["slug"])
            if office and self._outlasts(office, m["last"]):
                council_until[m["slug"]] = m["last"]
                continue
            gesehen.add(m["slug"])
            out.append({
                "slug": m["slug"], "name": m["name"], "vorname": vor,
                "nachname": nach,
                # „beratend" ist KEIN Ratsmandat: Ausschüsse führen Verbände,
                # Beiräte und Fachleute als beratende Mitglieder. Das Badge
                # sagt das jetzt, statt sie als Ratsleute „parteilos" zu nennen
                # (Tims Skiba-Befund 21.08.2026).
                "art": m["art"], "party": m["party"],
                "organisation": m["organisation"],
                # Nur bei Wechslern: Wer immer dieselbe Fraktion hatte, ist
                # über `party` schon erkennbar — und das Lexikon lädt jede
                # Seite mit, also bleibt es schlank (13 Personen im Bestand).
                "phasen": m["phasen"] if len(m["phasen"]) > 1 else None,
                "role": ("Beratendes Mitglied"
                          + (f" · {m['organisation']}" if m["organisation"] else "")
                          if m["art"] == "advisory" else None),
                "aktiv": bool(m["last"] and m["last"] >= as_of_date),
                "von": (m["first"] or "")[:4] or None,
                "bis": (m["last"] or "")[:4] or None,
            })

        # Einen Oberbürgermeister gibt es nur einmal: Mit der ersten Sitzung
        # des nächsten endet die Amtszeit, nicht erst nach zwölf Monaten.
        mayor = max((e["noted"] for e in offices.values() if self._is_mayor(e["role"])), default=None)
        for sl, e in offices.items():
            if sl in gesehen:  # Ratsmandat gewinnt über Gast-Auftritte der Verwaltung
                continue
            gesehen.add(sl)
            anzeige = self._anzeige_name(e["names"], sl)
            vor, nach = namensteile(anzeige)
            if not nach:
                continue
            # Wer aus dem Rat ins Amt kam, hat es erst seit dem Mandat.
            first = min(d for d in e["days"] if d > council_until.get(sl, ""))
            out.append({
                "slug": sl, "name": anzeige, "vorname": vor, "nachname": nach,
                "art": "city", "party": None, "organisation": None, "phasen": None,
                "role": e["role"],
                "aktiv": e["last"] >= as_of_date and not (self._is_mayor(e["role"]) and e["noted"] < mayor),
                "von": first[:4], "bis": e["last"][:4],
            })

        # Dritte Quelle: die Aufsichtsorgane des Beteiligungsberichts. Sie
        # kommt NACH Rat und Verwaltung, weil sie nur ergänzen darf, was fehlt
        # — sonst überschriebe ein Aufsichtsratsposten ein Ratsmandat, und aus
        # der Oberbürgermeisterei würde „Vertreter Mitgesellschafter".
        # Verglichen wird über das Namenspaar und nicht über den Slug: Das
        # Verzeichnis führt „Ruth Regina Drügemöller", der Bericht „Ruth
        # Drügemöller" — verschiedene Slugs, derselbe Mensch. Als zweiter
        # Eintrag angelegt, gewönne die Bericht-Schreibweise beim Abgleich der
        # Beteiligungsseite den Stichentscheid und nähme dem Ratsmitglied
        # seine Personen-Seite weg.
        bekannt: dict[tuple[str, str], list[dict]] = {}
        for e in out:
            if e["vorname"]:
                bekannt.setdefault((e["vorname"], e["nachname"]), []).append(e)
        for p in self._beteiligungs_personen():
            if p["slug"] in gesehen or (p["vorname"], p["nachname"]) in bekannt:
                continue
            # Und auch der Druckfehler eines bekannten Ratsmitglieds ist kein
            # neuer Mensch — sonst stünde „Claudia Oeljeschleger" neben
            # „Claudia Oeljeschläger" im Verzeichnis.
            if self.tippfehler_ratsmitglied(p["vorname"], p["nachname"], p["role"], bekannt):
                continue
            gesehen.add(p["slug"])
            out.append(p)

        # Blocker (Tims Oltmanns-Befund 12.08.): Gäste, Protokollführung und
        # beratende Mitglieder bekommen NIE ein Badge — aber ihr Nachname macht
        # einen kahlen Nachnamen im Text MEHRDEUTIG. „Herr Oltmanns" (Gast vom
        # Wasserstraßen-Amt, 2019) trug sonst das Badge des einzigen
        # Lexikon-Oltmanns — eines beratenden NABU-Mitglieds von 2026.
        for (name,) in self._conn.execute(
                "SELECT DISTINCT name FROM council_attendance "
                "WHERE role NOT IN ('member','chair','administration') "
                "AND name IS NOT NULL AND name != ''"):
            sl = self.person_slug(name)
            if not sl or sl in gesehen:
                continue
            gesehen.add(sl)
            _, nach = namensteile(self._person_anzeige(name))
            if nach:
                out.append({"slug": sl, "name": None, "vorname": "", "nachname": nach,
                            "art": "blocker", "party": None, "organisation": None,
                            "phasen": None, "role": None,
                            "aktiv": False, "von": None, "bis": None})
        return out

    def _administration(self, names: list[str] | None = None) -> dict[str, dict]:
        """Wer in den Anwesenheitslisten für die Verwaltung steht, je Slug:
        Schreibweisen, Sitzungstage und das **zuletzt** genannte Amt (``role``,
        zuletzt am Tag ``noted``). Das häufigste wäre das frühere — Julia
        Figura ist seit 09/2025 Erste Stadträtin und stand noch als
        Stadtkämmerin da.

        Als Gast geführte Verwaltungsleute zählen mit, wenn sie auch sonst für
        die Verwaltung da waren: Gerd Schwandners Amt steht nur in so einer
        Zeile. ``names`` schränkt auf diese Rohnamen ein."""
        from collections import Counter
        only = f" AND a.name IN ({','.join('?' * len(names))})" if names else ""
        out: dict[str, dict] = {}
        for r in self._conn.execute(
                "SELECT a.name, a.note, a.role, cs.session_date AS day "
                "FROM council_attendance a JOIN council_sessions cs ON cs.ksinr = a.ksinr "
                "WHERE (a.role = 'administration' OR (a.role = 'guest' AND a.party = 'Verwaltung')) "
                f"AND a.name IS NOT NULL AND a.name != ''{only} ORDER BY cs.session_date", names or []):
            sl = self.person_slug(r["name"])
            if not sl or not r["day"]:
                continue
            e = out.setdefault(sl, {"names": Counter(), "days": [], "role": None, "noted": None,
                                    "last": "", "official": False})
            if r["role"] == "administration":
                e["official"] = True
                e["names"][r["name"]] += 1
                e["days"].append(r["day"])
                e["last"] = r["day"]
            note = " ".join((r["note"] or "").split())
            if self._ROLLEN_RE.match(note):
                e["role"], e["noted"] = note, r["day"]
        return {sl: e for sl, e in out.items() if e["official"]}

    @staticmethod
    def _outlasts(office: dict, council_until: str | None) -> bool:
        """Ein Amt nach dem Mandat: Jürgen Krogmann saß bis 2014 für die SPD
        im Rat und war danach Oberbürgermeister. Seine Seite nennt das Amt."""
        return bool(office["role"]) and office["noted"] > (council_until or "")

    @staticmethod
    def _is_mayor(role: str | None) -> bool:
        return (role or "").casefold().startswith("oberbürgermeister")

    def _beteiligungs_personen(self) -> list[dict]:
        """Lexikon-Einträge aus den Aufsichtsorganen des Beteiligungsberichts.

        Was hier steht, steht so im amtlichen, veröffentlichten Bericht —
        **Name, Funktion und Berichtsjahrgang, sonst nichts.** Keine Partei
        (der Bericht nennt keine, und aus einem Aufsichtsmandat eine
        Zugehörigkeit zu folgern wäre erfunden), keine Zusammenführung mit
        anderen Quellen, keine Anreicherung. Ein Teil dieser Menschen sind
        Privatpersonen — Betriebsratsvorsitzende, Beschäftigtenvertretungen —,
        und ein Verzeichniseintrag macht auffindbar, was der Bericht nur
        abdruckt. Deshalb genau so viel wie belegt und keine Zeile mehr.

        - ``role`` ist die **Funktion aus dem Bericht** („Landrätin",
          „Beschäftigtenvertreter"), die häufigste, wo mehrere dastehen —
          dieselbe Haltung wie bei den Verwaltungsleuten, deren Amt aus den
          Protokoll-Notizen kommt statt aus Weltwissen.
        - ``von``/``bis`` sind **Berichtsjahrgänge**, nicht Amtszeiten: Belegt
          ist nur, in welchen Berichten die Person vorkommt. Wann sie berufen
          wurde, sagt der Bericht nicht.
        - ``aktiv`` heißt „steht im jüngsten eingelesenen Bericht". Die Berichte
          hinken der Gegenwart um Jahre hinterher; die Zwölf-Monats-Regel der
          Anwesenheitslisten träfe hier auf niemanden zu und machte jeden
          amtierenden Aufsichtsrat zum „Ehemaligen".

        Drei Sorten Zeile werden **nicht** zu Personen:

        1. **Entsendungsrechte statt Menschen.** Die TGO Besitz benennt keine
           Personen, sondern Ansprüche: „Vertreter/in der Landessparkasse zu
           Oldenburg". Der Schrägstrich ist das Erkennungszeichen des
           Berichts für diese Form — kein Personenname trägt einen.
        2. **Namen ohne Vornamen.** „Prof. Dr. Bruder" ist derselbe Mensch wie
           „Prof. Dr. Ralph Bruder", zwei Zeilen weiter im selben Bericht —
           aber ein bloßer Nachname ist von einem Namensvetter nicht zu
           unterscheiden. Dieselbe Regel, aus der die Beteiligungsseite ihre
           Links zieht (``_lexikon_zuordnung``).
        3. **Nachnamen unter drei Buchstaben.** Der Bericht ist zweispaltig
           gesetzt, und der Extrakt bricht gelegentlich mitten im Namen um
           („Jens Lükerm an", Bericht 2023). Der Badge-Matcher übergeht solche
           Nachnamen ohnehin — im Verzeichnis wären sie nur ein Mensch, den es
           nicht gibt.
        """
        from collections import Counter, defaultdict
        try:
            rows = self._conn.execute(
                "SELECT report_year, name, position FROM council_company_people "
                "WHERE name IS NOT NULL AND name != ''").fetchall()
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            return []
        if not rows:
            return []
        jungster = max(r["report_year"] for r in rows)

        g: dict = defaultdict(lambda: {"names": Counter(), "roles": Counter(),
                                       "first": None, "last": None})
        for r in rows:
            name = r["name"]
            if "/" in name:                      # Entsendungsrecht, kein Mensch
                continue
            sl = self.person_slug(name)
            if not sl:
                continue
            e = g[sl]
            e["names"][name] += 1
            if r["position"]:
                e["roles"][r["position"]] += 1
            j = r["report_year"]
            e["first"] = j if e["first"] is None else min(e["first"], j)
            e["last"] = j if e["last"] is None else max(e["last"], j)

        out: list[dict] = []
        for sl, e in g.items():
            anzeige = self._anzeige_name(e["names"], sl)
            vor, nach = self.namensteile(anzeige)
            if not vor or len(nach) < 3:
                continue
            out.append({
                "slug": sl, "name": anzeige, "vorname": vor, "nachname": nach,
                "art": "participation", "party": None, "organisation": None, "phasen": None,
                "role": e["roles"].most_common(1)[0][0] if e["roles"] else None,
                "aktiv": e["last"] == jungster,
                "von": str(e["first"]), "bis": str(e["last"]),
            })
        return out

    def personen_suchindex(self) -> list[tuple[str, str]]:
        """(Name, Partei) aller Ratspersonen mit bekannter Fraktion — Grundlage
        für die FDP/Volt-Auflösung und den Personen-Fragetyp. Die Stammdaten
        führen die EINZEL-Partei (Lükermann=Volt, Pfeiffer=FDP), während die
        Protokolle nur das Gruppen-Label kennen."""
        return [(r["name"], r["current_faction"]) for r in self._conn.execute(
            "SELECT name, current_faction FROM council_persons "
            "WHERE current_faction IS NOT NULL AND current_faction != ''")]

    @classmethod
    def _spricht_diese_person(cls, speaker: str, vorname: str, nachname: str,
                              bekannte_teile: frozenset[str] = frozenset()) -> bool:
        """Kann dieser Sprecher-Eintrag diese Person meinen? (s. :meth:`_name_match`)"""
        return cls._name_match(speaker, vorname, nachname, bekannte_teile) is not None

    @classmethod
    def _name_match(cls, speaker: str, vorname: str, nachname: str,
                    bekannte_teile: frozenset[str] = frozenset()) -> str | None:
        """Wie nennt dieser Sprecher-Eintrag die Person: ``"full"`` mit Vor- und
        Nachnamen, ``"bare"`` nur beim Nachnamen, oder gar nicht (``None``)?

        Die Protokolle schreiben denselben Menschen mal „Andrea Hufeland", mal
        „Hufeland", mal „Ratsfrau Hufeland". Trägt der Eintrag einen anderen
        Vornamen, ist es jemand anderes: „Dr. Ingo Harms" ist nicht „Tim
        Harms". ``"bare"`` heißt nur KANN: Wer von mehreren Namensvettern
        gemeint ist, sagt erst die Anwesenheitsliste (:meth:`_bare_speaker`).

        Mehrere Sprecher in einem Eintrag („Christoph Baak, Dr. Esther
        Niewerth-Baumann") gelten für beide — da haben tatsächlich beide geredet.

        ``bekannte_teile`` sind Namensteile, die zu **derselben** Person
        gehören, aber nicht in dieser Namensform stehen (s.
        :data:`council.namensformen.GRUPPEN`). Ohne sie fiele „Ratsherr Ebbeke
        Harms" durch die Fremdnamen-Prüfung, obwohl die Person genau die ist,
        deren Seite gerade aufgeschlagen wird.

        Verglichen werden ganze Wörter, auch über den Bindestrich hinweg: „Reck"
        steckt in „Reckemeyer", und das ist ein anderer Mensch.
        """
        if not nachname or not cls._has_name(speaker, nachname):
            return None
        if vorname and cls._has_name(speaker, vorname):
            return "full"
        # Kein passender Vorname: nur durchlassen, wenn der Eintrag überhaupt
        # keinen führt (reiner Nachname, ggf. mit Anrede oder Titel).
        rest = [t for t in re.split(r"[^\wäöüß]+", speaker.lower()) if t]
        nach_teile = set(re.split(r"[^\wäöüß]+", nachname.lower()))
        initialen = {cls._falte_namen(t)[0] for t in (vorname, *bekannte_teile) if t}
        for t in rest:
            if (t in nach_teile or cls._falte_namen(t) in nach_teile
                    or cls._falte_namen(t) in {cls._falte_namen(n) for n in nach_teile}
                    or t in bekannte_teile or cls._falte_namen(t) in bekannte_teile
                    or t.rstrip(".") in cls._HONORIFICS or t in cls._ANREDEN):
                continue
            if len(t) == 1 and (not initialen or t in initialen):
                continue   # „K. Bernhardt" kann Kurt sein, nicht Lidia
            return None   # ein fremder Namensbestandteil → andere Person
        return "bare"

    @classmethod
    def _has_name(cls, text: str, name: str) -> bool:
        """Steht ``name`` als ganzes Wort in ``text``? Der Bindestrich gehört zum
        Wort: „Jan" ist nicht „Jan-Martin"; „Hans-Henning" darf aber auch ohne
        Strich geschrieben sein."""
        roh, gesucht = cls._falte_namen(text), cls._falte_namen(name)
        return any(re.search(rf"(?<![\w-]){re.escape(g)}(?![\w-])", roh)
                   for g in dict.fromkeys((gesucht, gesucht.replace("-", " "))))

    def _people_named(self, surname: str) -> _Namesakes:
        """Everyone the attendance lists know under this surname."""
        rows = self._conn.execute(
            "SELECT a.ksinr, a.name, a.party, a.role, cs.session_date "
            # CROSS JOIN: erst die paar Listenzeilen, dann ihre Sitzung.
            "FROM council_attendance a CROSS JOIN council_sessions cs ON cs.ksinr = a.ksinr "
            "WHERE a.name LIKE ? OR a.name LIKE ?",
            (f"%{surname}%", f"%{self._falte_namen(surname)}%")).fetchall()
        out = _Namesakes({}, {}, {}, set())
        wanted = self._falte_namen(surname)
        for r in rows:
            name = self._person_anzeige(r["name"])
            words = [t for t in name.split(",")[0].split()
                     if t.lower().rstrip(".") not in self._HONORIFICS]
            if not words or self._falte_namen(words[-1]) != wanted:
                continue
            slug = self.person_slug(name)
            if not slug:
                continue
            parties = frozenset(classify_faction(r["party"])["parties"])
            out.present.setdefault(r["ksinr"], []).append(
                _Present(slug, parties, r["role"] or "", len(words) > 1))
            if len(words) > 1:
                first, last, known = out.people.get(slug, (r["session_date"], r["session_date"], frozenset()))
                out.people[slug] = (min(first, r["session_date"]), max(last, r["session_date"]), known | parties)
                out.names.setdefault(slug, name)
        # Sitzungen ganz ohne Liste: Dort kann sie nichts entscheiden.
        out.listed.update(r[0] for r in self._conn.execute("SELECT DISTINCT ksinr FROM council_attendance"))
        return out

    @staticmethod
    def _bare_speaker(speech: dict, namesakes: _Namesakes, slug: str) -> bool:
        """Ein Eintrag nur mit dem Nachnamen: Ist ``slug`` gemeint?

        1. War in der Sitzung genau eine Person dieses Namens, ist sie es —
           außer der Eintrag nennt eine Fraktion, der nur ein anderer
           Namensvetter angehört.
        2. Waren es mehrere, entscheidet die Fraktion. Die Schriftführung
           redet nicht zur Sache und zählt nicht mit.
        3. War niemand dieses Namens da, bleibt nur ein Eintrag mit Fraktion,
           die auf genau einen Namensvetter mit Mandat in dieser Zeit passt.
           Ohne Fraktion sind es meist Einwohner und Gäste.

        Was danach offen bleibt, gehört niemandem: Ein fehlender Beitrag ist
        eine Lücke, ein falscher legt jemandem Worte in den Mund.
        """
        if speech["ksinr"] not in namesakes.listed:
            return len(namesakes.people.keys() - {slug}) == 0
        parties = frozenset(classify_faction(speech.get("party"))["parties"])
        day = speech.get("session_date") or ""
        there = namesakes.present.get(speech["ksinr"], [])
        there = [p for p in there if p.role != "minutes"] or there
        # „Dr. Büsselmann" in der Liste: Das ist der einzige bekannte
        # Büsselmann — bei mehreren bleibt offen, welcher.
        if len(namesakes.people) == 1:
            only = next(iter(namesakes.people))
            there = [p if p.full else p._replace(slug=only) for p in there]
        present = {p.slug for p in there}
        if not present:
            fits = [s for s, (first, last, known) in namesakes.people.items()
                    if parties & known and first <= day <= last]
            return fits == [slug]
        if len(present) > 1:
            return {p.slug for p in there if p.parties & parties} == {slug}
        if present != {slug}:
            return False
        own = frozenset().union(*(p.parties for p in there))
        return not (parties and own and not parties & own
                    and any(parties & known for s, (_, _, known) in namesakes.people.items() if s != slug))

    @staticmethod
    def _falte_namen(s: str) -> str:
        s = s.lower()
        for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
            s = s.replace(a, b)
        return s

    #: „Für RH Schramm, bis TOP 15" steht in der Anwesenheitsliste unter dem
    #: Namen der Vertretung. Der Rest „RH Schramm" ist keine Person im Saal.
    #: The same goes for the row that stands for a locked person
    #: (``kern/person_lock.py``): it is counted, but it is nobody.
    _SUBSTITUTED = re.compile(r"(?i)^(?:für\s+)?(?:r[hf]\.?\s|ein(?:em|es)?\s+ratsmitglieds?\b)")

    @staticmethod
    def _person_anzeige(name: str) -> str:
        """Anzeige-Name ohne führende Anrede („Herr Jens Freymuth" → „Jens
        Freymuth") — Titel wie „Dr." bleiben, die gehören zum Namen."""
        toks = name.split()
        while toks and toks[0].lower().rstrip(".") in PersonenMixin._ANREDEN_ANZEIGE:
            toks.pop(0)
        # „Anne Seggern, von" → „Anne von Seggern"
        if len(toks) > 2 and toks[-2].endswith(",") and toks[-1].lower() in ("von", "van", "zu", "de"):
            toks = [*toks[:-2], toks[-1], toks[-2].rstrip(",")]
        return " ".join(toks) or name

    # A few thousand spellings, folded again for every person: 1.1 of the 2.6
    # seconds the topics on the page "Personen" took.
    @staticmethod
    @lru_cache(maxsize=16384)
    def _person_slug(name: str) -> str:
        if PersonenMixin._SUBSTITUTED.match(name):
            return ""
        s = name.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
        toks = [t for t in re.split(r"[^a-z0-9]+", s) if t and t not in PersonenMixin._HONORIFICS]
        return "-".join(toks)

    #: Beginn der Wahlperioden des Rats (jeweils am 1. November, § 47 NKomVG).
    TERM_STARTS = (1991, 1996, 2001, 2006, 2011, 2016, 2021, 2026, 2031)

    @classmethod
    def _term_of(cls, day: str) -> int | None:
        """Die Wahlperiode (Anfangsjahr), in die ein ISO-Datum fällt."""
        hit = None
        for s in cls.TERM_STARTS:
            if f"{s}-11-01" <= day[:10]:
                hit = s
        return hit

    def council_history(self, people: list[tuple[str, str]], before: str) -> list[dict]:
        """Wer von ``people`` (Vorname, Nachname) schon im Rat saß, und in
        welchen Wahlperioden — vor dem Stichtag ``before`` (ISO-Datum).

        Je Person ``{"slug": …, "terms": [2016, 2021], "years": […]}``;
        ``slug`` ist der des Profils aus den Anwesenheitslisten oder ``None``,
        ``years`` die Zeit im Rat (:meth:`_council_years`).

        **Warum nicht über den Slug.** Der Stimmzettel schreibt „Drügemöller,
        Ruth", das Ratsinformationssystem und die Protokolle „Ruth Regina
        Drügemöller" — ein Slug-Vergleich hielt sie für neu im Rat (Tims
        Befund 23.09.2026). Verglichen wird deshalb: erster Vorname gleich,
        Nachname gleich, weitere Vornamen dürfen dazwischen stehen. Passen zwei
        verschiedene Personen, gilt keine — lieber „neu" als die Geschichte
        eines Namensvetters.

        **Zwei Quellen.** Die Anwesenheit in Ratssitzungen (erfasst ab 2018)
        und die Ratsmandate aus dem Ratsinformationssystem, die für die dort
        noch geführten Personen bis 1991 zurückreichen. Wer vor 2018 im Rat
        saß und heute nicht mehr geführt wird, bleibt unsichtbar.
        """
        def toks(name: str) -> list[str]:
            return [t for t in self._person_slug(name).split("-") if t]

        def matches(cand: list[str], first: list[str], last: list[str]) -> bool:
            return (len(cand) >= len(last) + 1 and cand[0] == first[0]
                    and cand[-len(last):] == last)

        stop = before[:10]
        # Anwesenheit: je Namensform die Tage im Plenum, dazu alle Formen
        # mit Mandat (für den Slug des Profils).
        plenum: dict[str, set[str]] = {}
        forms: dict[str, list[str]] = {}
        for r in self._conn.execute(
                "SELECT a.name, cs.committee, cs.session_date FROM council_attendance a "
                "JOIN council_sessions cs ON cs.ksinr = a.ksinr "
                "WHERE a.role IN ('member','chair') AND a.name IS NOT NULL AND a.name != ''"):
            if r["name"] not in forms:
                forms[r["name"]] = toks(r["name"])
            if r["committee"] == self.PLENUM and r["session_date"] and r["session_date"] < stop:
                plenum.setdefault(r["name"], set()).add(r["session_date"])
        # Ratsinformationssystem: Mandate im Rat als Zeiträume.
        ris: dict[int, tuple[str, list[tuple[str, str | None]]]] = {}
        try:
            for r in self._conn.execute(
                    "SELECT p.kpenr, p.name, m.valid_from, m.valid_until FROM council_persons p "
                    "JOIN council_memberships m ON m.kpenr = p.kpenr WHERE m.committee = ?",
                    (self.PLENUM,)):
                ris.setdefault(r["kpenr"], (r["name"], []))[1].append((r["valid_from"], r["valid_until"]))
        except sqlite3.OperationalError as e:
            if not tabelle_fehlt(e):
                raise
        ris_forms = {k: toks(name) for k, (name, _) in ris.items()}
        # Ein offenes Mandat läuft bis zum Tag vor dem Stichtag — nicht in die
        # neue Wahlperiode hinein.
        from datetime import date, timedelta
        cap = (date.fromisoformat(stop) - timedelta(days=1)).isoformat()

        out: list[dict] = []
        for first, last in people:
            f, l = toks(first), toks(last)
            if not f or not l:
                out.append({"slug": None, "terms": [], "years": []})
                continue
            hit_forms = [n for n, t in forms.items() if matches(t, f, l)]
            slugs = {self.person_slug(n) for n in hit_forms}
            hit_ris = [k for k, t in ris_forms.items() if matches(t, f, l)]
            if len(slugs) > 1 or len(hit_ris) > 1:
                out.append({"slug": None, "terms": [], "years": []})
                continue
            terms: set[int] = set()
            mandates: list[tuple[str, str]] = []
            for n in hit_forms:
                terms |= {t for d in plenum.get(n, ()) if (t := self._term_of(d)) is not None}
            for k in hit_ris:
                for von, bis in ris[k][1]:
                    if not von or von[:10] >= stop:
                        continue
                    ende = min(bis[:10], cap) if bis else cap
                    mandates.append((von[:10], ende))
                    a, b = self._term_of(von), self._term_of(ende)
                    if a is None or b is None:
                        continue
                    terms |= {t for t in self.TERM_STARTS if a <= t <= b}
            if mandates:
                mandates += self._before_mandates(
                    {d for n in hit_forms for d in plenum.get(n, ())}, min(a for a, _ in mandates))
            out.append({"slug": next(iter(slugs), None), "terms": sorted(terms),
                        "years": self._council_years(terms, mandates, cap)})
        return out

    #: After this many days without a council session attended, somebody was
    #: out of the council in between. It meets about ten times a year.
    _COUNCIL_GAP = 400

    @classmethod
    def _before_mandates(cls, attended: Iterable[str], first: str) -> list[tuple[str, str]]:
        """The times in the council before ``first``, the start of the first
        mandate on record, read from the sessions attended.

        The council information system keeps only the later mandates of some
        members: three pages started in 2016, 2019 and 2021, with 144, 120 and
        89 council sessions attended since 2006 and 2011 (29.12.2026). Fewer
        than three sessions are no time in office but a slip in a list."""
        runs: list[list[str]] = []
        for day in sorted({d[:10] for d in attended if d[:10] < first}):
            if runs and (date.fromisoformat(day) - date.fromisoformat(runs[-1][-1])).days <= cls._COUNCIL_GAP:
                runs[-1].append(day)
            else:
                runs.append([day])
        out: list[tuple[str, str]] = []
        for run in runs:
            if len(run) < 3:
                continue
            a, b = run[0], run[-1]
            # Up to 120 days after the start of a term, and up to 200 before
            # its end or before the next mandate, the council just did not meet.
            starts = [f"{t}-11-01" for t in cls.TERM_STARTS]
            a = next((s for s in starts if 0 <= (date.fromisoformat(a) - date.fromisoformat(s)).days <= 120), a)
            b = next(((date.fromisoformat(s) - timedelta(days=1)).isoformat() for s in sorted([*starts, first])
                      if 0 < (date.fromisoformat(s) - date.fromisoformat(b)).days <= 200), b)
            out.append((a, b))
        return out

    @staticmethod
    def _council_years(terms: set[int], mandates: list[tuple[str, str]], cap: str) -> list[dict]:
        """The unbroken times in the council, oldest first: ``{"first": 2011,
        "last": 2013}``, ``last`` is ``None`` for whoever sat there up to
        ``cap``, the day before the new term.

        The mandates of the council information system have real dates; only a
        term without one counts as a whole. Counted by terms alone, somebody
        who moved up in 2025 was in the council "since 2021" (9 of the 52
        members, 22.12.2026)."""
        from datetime import date
        spans = mandates + [
            (f"{t}-11-01", f"{t + 5}-10-31") for t in terms
            if not any(a <= f"{t + 5}-10-31" and b >= f"{t}-11-01" for a, b in mandates)]
        merged: list[list[str]] = []
        for a, b in sorted(spans):
            # One term ends on 31 October, the next starts in early November.
            if merged and (date.fromisoformat(a) - date.fromisoformat(merged[-1][1])).days < 40:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        return [{"first": int(a[:4]), "last": None if b >= cap else int(b[:4])} for a, b in merged]

    #: :meth:`name_index`, read once per instance, so once per request.
    _names: NameIndex | None = None
    #: Where the web layer hands in an index shared by all requests
    #: (``app/deps.py``); ``None`` reads it from the database.
    name_index_source: Callable[[], NameIndex] | None = None

    def personen_kanon(self) -> dict[str, str]:
        """``{Namensform → kanonische Form}`` für die geführten Gruppen.

        Welche Form kanonisch ist, entscheidet die **jüngste Fundstelle** in
        den Anwesenheitslisten — die Zuordnung selbst ist gepflegt
        (:data:`council.namensformen.GRUPPEN`), die Anzeige nicht. Zieht eine
        Quelle auf eine andere Form um, zieht die Seite beim nächsten
        Protokoll von selbst mit; niemand muss eine Liste von Anzeigenamen
        nachführen.

        Shared between requests (:meth:`name_index`) — never change it.
        """
        return self.name_index().canon

    def name_index(self) -> NameIndex:
        """The canonical forms and every spelling per person, once per instance
        — or once per state of the data where the web layer shares it
        (``name_index_source``). A person page needs both, and reading them
        was half of its 78 ms (24.12.2026)."""
        if self._names is None:
            self._names = (self.name_index_source or self.read_name_index)()
        return self._names

    def read_name_index(self) -> NameIndex:
        """Gezählt wird über ``GROUP BY name`` (rund 1.300 verschiedene Namen
        gegenüber 22.000 Zeilen)."""
        from council import namensformen
        fund: dict[str, tuple[str, int]] = {}
        names: list[str] = []
        for r in self._conn.execute(
                """SELECT a.name, MAX(cs.session_date) d, COUNT(cs.ksinr) n
                   FROM council_attendance a LEFT JOIN council_sessions cs ON cs.ksinr = a.ksinr
                   WHERE a.name IS NOT NULL AND a.name != '' GROUP BY a.name"""):
            names.append(r["name"])
            sl = self._person_slug(r["name"])
            if not sl or not r["d"]:
                continue
            alt = fund.get(sl)
            fund[sl] = ((max(alt[0], r["d"]), alt[1] + r["n"]) if alt
                        else (r["d"], r["n"]))
        canon = namensformen.kanonisch(fund)
        spellings: dict[str, list[str]] = {}
        for name in names:
            sl = self._person_slug(name)
            spellings.setdefault(canon.get(sl, sl), []).append(name)
        return NameIndex(canon, spellings)

    def person_slug(self, name: str) -> str:
        """Slug eines Namens, auf die kanonische Namensform gefaltet.

        Der Ersatz für ``_person_slug`` überall dort, wo nach Person
        **gruppiert** wird. Ohne die Faltung bekäme dieselbe Person zwei
        Einträge im Verzeichnis, zwei Personen-Seiten mit je einem Teil ihrer
        Sitzungen und kein Badge in den KI-Antworten."""
        sl = self._person_slug(name)
        return self.personen_kanon().get(sl, sl)

    def person_changes(self) -> dict[str, str]:
        """Per person (canonical slug) the time their page last changed: when
        the newest protocol naming them was read. Everybody in the attendance
        lists, whatever their role — who has a public page is not decided
        here."""
        out: dict[str, str] = {}
        for r in self._conn.execute(
            """SELECT a.name AS name, MAX(p.extracted_at) AS at
               FROM council_attendance a
               JOIN council_protocols p ON p.ksinr = a.ksinr AND p.status = 'ok'
               WHERE TRIM(COALESCE(a.name, '')) <> '' AND p.extracted_at IS NOT NULL
               GROUP BY a.name"""):
            slug = self.person_slug(r["name"])
            out[slug] = max(out.get(slug, ""), r["at"])
        return out

    def public_people(self) -> list[str]:
        """Slugs of everyone whose page is meant for search engines: whoever
        held a council mandate, and the administration with an office.
        Advisory committee members — associations, advisory boards, experts —
        are left out; their pages say ``noindex``."""
        council = [m["slug"] for m in self.list_members() if m.get("art") == "council" and m.get("last")]
        offices = [p["slug"] for p in self.personen_lexikon() if p.get("art") == "city" and p.get("role")]
        return list(dict.fromkeys(council + offices))

    def sitemap_people(self) -> list[dict]:
        """The person pages, each with the day it last changed: a protocol was
        read, or an office began or ended. Until 12/2026 this was the date of
        the last session attended — weeks before its protocol appeared, so a
        crawler that had been there in between saw no reason to come back."""
        offices: dict[str, str] = {}
        for r in self._conn.execute(
            """SELECT p.name AS name, MAX(d.day) AS day FROM council_persons p JOIN (
                   SELECT kpenr, valid_from AS day FROM council_memberships
                   UNION ALL SELECT kpenr, valid_until FROM council_memberships) d ON d.kpenr = p.kpenr
               WHERE d.day <= date('now') GROUP BY p.name"""):
            slug = self.person_slug(r["name"])
            offices[slug] = max(offices.get(slug, ""), r["day"])
        read = self.person_changes()
        out = [{"slug": s, "lastmod": max(read.get(s, "")[:10], offices.get(s, "")[:10])}
               for s in self.public_people()]
        return [p for p in out if p["lastmod"]]

    def personen_namensformen(self, slug: str) -> list[str]:
        """Die belegten Schreibweisen einer Person, die der kanonischen Form
        zuerst — für Abgleiche, die auf **Namen** laufen statt auf Slugs
        (Wortbeiträge, Suche im Verzeichnis)."""
        names = self.name_index()
        ziel = names.canon.get(slug, slug)
        gefunden: dict[str, tuple[int, str]] = {}
        for name in names.spellings.get(ziel, ()):
            sl = self._person_slug(name)
            anzeige = self._person_anzeige(name)
            gefunden.setdefault(anzeige, (0 if sl == ziel else 1, anzeige))
        return [n for n, _ in sorted(gefunden.items(), key=lambda p: p[1])]

    def _anzeige_name(self, namen, slug: str) -> str:
        """Die anzuzeigende Schreibweise aus einem ``Counter`` von Rohnamen.

        Zweistufig: Die **kanonische Namensform** bestimmt, welcher Name
        angezeigt wird (jüngste Fundstelle, s. :meth:`personen_kanon`);
        innerhalb dieser Form entscheidet wie eh und je die häufigste
        Schreibweise, damit ein einzelnes „Dr." mehr oder weniger die Anzeige
        nicht umwirft. Ohne Gruppe ändert sich dadurch nichts."""
        from collections import Counter
        eigene = Counter({n: c for n, c in namen.items()
                          if self._person_slug(n) == slug})
        return self._person_anzeige((eigene or namen).most_common(1)[0][0])

    def _organisation_label(self, raw: str | None) -> str | None:
        """Die entsendende Organisation aus einem Anwesenheits-Label —
        „Fridays for Future Oldenburg", „Behindertenbeirat", „Stadtsportbund".
        None für Fraktionen, Rollenwörter und Leerwerte."""
        from council.parties import classify_faction
        if not raw or not raw.strip():
            return None
        label = " ".join(raw.split())
        if classify_faction(label)["kind"] != "unknown":
            return None          # Partei, Gruppe oder parteilos — keine Organisation
        if self._ROLLEN_LABEL.match(label):
            return None
        return label

    #: For whom somebody without a seat in the council sat at the table, as the
    #: attendance lists write it in the party or the note column.
    _CAPACITY = (
        (re.compile(r"beschäftigtenvertret", re.IGNORECASE), "Beschäftigtenvertretung"),
        (re.compile(r"frei\w*\s+(jugendhilfe|jh)\b", re.IGNORECASE), "Träger der freien Jugendhilfe"),
        (re.compile(r"jugendhilfe erfahren", re.IGNORECASE), "in der Jugendhilfe erfahren"),
    )

    def _capacity(self, row: Any) -> str | None:
        for text in (row["party"], row["note"]):
            for pattern, label in self._CAPACITY:
                if text and pattern.search(text):
                    return label
        organisation = self._organisation_label(row["party"])
        if organisation:
            return re.sub(r"\s*(e\.\s?V\.|\([^)]*\))", "", organisation).strip()
        return "Stadtverwaltung" if row["role"] == "administration" else None

    def _before_council(self, slug: str, matched: list[str], start: str) -> list[dict]:
        """In which committees somebody sat before their first day in the
        council, and for whom — a union secretary as the staff's representative,
        say. Without it, speeches older than the seat look like somebody
        else's. The most frequent capacity counts: one evening's list says
        "Verwaltung" for the same person. A list without one belongs to it
        within the same council term; later it may have been another role."""
        from collections import Counter
        names = list({*matched, *self.personen_namensformen(slug)})
        ph = ",".join("?" * len(names))
        by: dict[str, list] = {}
        for r in self._conn.execute(
                f"""SELECT cs.committee, cs.session_date AS day, a.party, a.note, a.role
                    FROM council_attendance a JOIN council_sessions cs ON cs.ksinr = a.ksinr
                    WHERE a.name IN ({ph}) AND cs.session_date < ? ORDER BY cs.session_date""", (*names, start)):
            by.setdefault(r["committee"], []).append(r)
        out = []
        for committee, rows in by.items():
            told = [(r, self._capacity(r)) for r in rows]
            capacities = Counter(c for _, c in told if c)
            capacity = capacities.most_common(1)[0][0] if capacities else None
            if capacity:
                # An association has many spellings; only the administration is
                # something else.
                office = capacity == "Stadtverwaltung"
                terms = {self._term_of(r["day"]) for r, c in told if c and (c == "Stadtverwaltung") == office}
                rows = [r for r, c in told if self._term_of(r["day"]) in terms]
            elif all(r["role"] == "guest" for r in rows):
                capacity = "Gast"
            out.append({"committee": committee, "n": len(rows), "first": rows[0]["day"], "last": rows[-1]["day"],
                        "capacity": capacity})
        return sorted(out, key=lambda c: -c["n"])

    def _ris_ratsmitglieder(self) -> set[str]:
        """Slugs der Personen, die das RIS selbst als Ratsmitglied führt.
        Zweite Quelle neben der Plenums-Anwesenheit: Nachrücker:innen, die noch
        in keiner Ratssitzung protokolliert sind, gehören trotzdem dazu.
        Das RIS kennt nur die laufende Wahlperiode — frühere Ratsleute trägt
        die Anwesenheit."""
        try:
            rows = self._conn.execute(
                """SELECT DISTINCT p.name FROM council_persons p
                   JOIN council_memberships m ON m.kpenr = p.kpenr
                   WHERE m.role LIKE 'Ratsmitglied%' OR m.role LIKE 'Grundmandat%'""").fetchall()
        except sqlite3.OperationalError as fehler:   # Stammdaten noch nicht geholt
            if not tabelle_fehlt(fehler):
                raise
            return set()
        return {self.person_slug(r["name"]) for r in rows}

    def _ris_fraktionen(self) -> dict[str, str]:
        """``{Slug: Fraktion laut RIS-Stammdaten}`` — die Stammdaten führen die
        EINZEL-Partei, wo das Protokoll nur die Gruppe kennt."""
        try:
            rows = self._conn.execute(
                "SELECT name, current_faction FROM council_persons "
                "WHERE current_faction IS NOT NULL AND current_faction != ''").fetchall()
        except sqlite3.OperationalError as fehler:
            if not tabelle_fehlt(fehler):
                raise
            return {}
        return {self.person_slug(r["name"]): r["current_faction"] for r in rows}

    def _partei_der_person(self, slug: str, label: str | None,
                           phasen: dict, ris_fraktion: dict[str, str]) -> str | None:
        """Die Zugehörigkeit, die eine Person WIRKLICH hat — Gruppen-Label der
        bloßen Zusammenschlüsse aufgelöst.

        Ein Mensch ist Mitglied einer Partei, nicht einer Gruppe: „FDP/Volt"
        war ein Zusammenschluss von FDP- und Volt-Leuten, und wer ausschied,
        während es die Gruppe noch gab, blieb im Verzeichnis für immer
        „FDP/Volt" — obwohl er FDP-Mitglied ist (Tims Befund 21.08.2026).
        Aufgelöst wird über belegte Quellen: erst die RIS-Stammdaten, dann die
        eigene Anwesenheits-Historie. Ohne Beleg bleibt das Gruppen-Label
        stehen — geraten wird nicht. „Für Oldenburg" und „IBO/LiVe" sind
        eigenständige Gruppen und bleiben unangetastet (s. AUFLOESBARE_GRUPPEN).
        """
        from council.parties import AUFLOESBARE_GRUPPEN, classify_faction
        if not label:
            return None
        c = classify_faction(label)
        if c["kind"] != "group" or c["label"] not in AUFLOESBARE_GRUPPEN:
            return label
        mitglieds_parteien = set(c["parties"])
        aus_ris = classify_faction(ris_fraktion.get(slug))
        if aus_ris["kind"] == "party" and aus_ris["label"] in mitglieds_parteien:
            return aus_ris["label"]
        # Eigene Historie, jüngste zuerst: Wer irgendwann unter der Einzelpartei
        # geführt wurde, gehört ihr an.
        for lab, _zeitraum in sorted(phasen.items(), key=lambda kv: kv[1][1], reverse=True):
            if lab in mitglieds_parteien and classify_faction(lab)["kind"] == "party":
                return lab
        return label

    def _filter_parteien(self, label: str | None) -> list[str]:
        """Unter welchen Filter-Werten diese Person erscheinen soll. Parteien
        und eigenständige Gruppen stehen für sich; ein verbliebenes
        Zusammenschluss-Label („Die Linke/Piraten", wo die Auflösung nichts
        fand) zählt für BEIDE Parteien — die Person verschwindet damit nicht
        aus dem Filter, und ihre Karte nennt weiter das ehrliche Gruppen-Label."""
        from council.parties import AUFLOESBARE_GRUPPEN, classify_faction
        if not label:
            return []
        c = classify_faction(label)
        if c["kind"] == "group" and c["label"] in AUFLOESBARE_GRUPPEN:
            return list(c["parties"])
        return [c["label"]] if c["kind"] in ("party", "group") else []

    def list_members(self) -> list[dict]:
        """Council members from attendance (role member/chair), grouped by *slug* so
        title variants of the same person ("Dr. X" and "X") merge into ONE entry (and the
        React list gets unique keys). Per person: canonical (most-frequent) name, die
        **letzte aktive Fraktion** (nicht die häufigste — Wechsler wie FDP→Volt oder
        Linke→BSW würden sonst ewig unter der alten laufen), distinct sessions attended
        and committees served. The member directory.

        Zusammengefasst wird über :meth:`person_slug`, also einschließlich der
        Namensformen aus :data:`council.namensformen.GRUPPEN` — sonst stünde
        dieselbe Person zweimal im Verzeichnis, jedes Mal mit einem Teil ihrer
        Sitzungen. ``formen`` nennt die belegten Schreibweisen; das Verzeichnis
        findet damit auch, wer nach der älteren sucht."""
        from collections import Counter, defaultdict
        from council.parties import classify_faction
        rows = self._conn.execute(
            f"""SELECT a.name, a.ksinr, a.party, cs.committee, cs.session_date
               FROM council_attendance a JOIN council_sessions cs ON cs.ksinr = a.ksinr
               WHERE {self._MANDATE_ROWS}"""
        ).fetchall()
        g: dict = defaultdict(lambda: {"names": Counter(), "ksinrs": set(), "committees": set(),
                                       "first": None, "last": None, "party_at": None,
                                       "plenum": 0, "org_at": None, "phasen": {},
                                       "mandate": None})
        # 37,000 rows, but few names and labels: read each of them once.
        slugs: dict[str, str] = {}
        labels: dict[str | None, tuple[str | None, str | None]] = {}
        for r in rows:
            if r["name"] not in slugs:
                slugs[r["name"]] = self.person_slug(r["name"])
            if r["party"] not in labels:
                c = classify_faction(r["party"])
                labels[r["party"]] = (c["label"] if c["kind"] in ("party", "group") else None,
                                      self._organisation_label(r["party"]))
            sl = slugs[r["name"]]
            if not sl:
                continue
            e = g[sl]
            e["names"][r["name"]] += 1
            e["ksinrs"].add(r["ksinr"])
            e["committees"].add(r["committee"])
            if r["committee"] == self.PLENUM:
                e["plenum"] += 1
            d = r["session_date"]
            e["first"] = d if e["first"] is None else min(e["first"], d)
            e["last"] = d if e["last"] is None else max(e["last"], d)
            # Nur Partei/Gruppe als „aktuelle" Zugehörigkeit merken (gruppen-bewusst:
            # „FDP/Volt"→Gruppe, nicht →FDP); blanke Streusitzungen (parteilos)
            # nicht, damit das Verzeichnis nicht auf einen Ausreißer umklappt.
            p, org = labels[r["party"]]
            if p or r["committee"] == self.PLENUM:
                von, bis = e["mandate"] or (d, d)
                e["mandate"] = (min(von, d), max(bis, d))
            if p and (e["party_at"] is None or d >= e["party_at"][0]):
                e["party_at"] = (d, p)
            if p:
                # Jede je belegte Zugehörigkeit mit ihrem Zeitraum: Wer die
                # Fraktion gewechselt hat, wird sonst in alten Protokollzeilen
                # nicht wiedererkannt („Finke (SPD)" ist Vally Finke, auch
                # wenn sie heute für „Für Oldenburg" sitzt).
                von, bis = e["phasen"].get(p, (d, d))
                e["phasen"][p] = (min(von, d), max(bis, d))
            # Entsendende Organisation der beratenden Mitglieder: dasselbe Feld
            # trägt bei ihnen keinen Fraktions-, sondern einen Verbandsnamen.
            if org and (e["org_at"] is None or d >= e["org_at"][0]):
                e["org_at"] = (d, org)
        ris = self._ris_ratsmitglieder()
        ris_fraktion = self._ris_fraktionen()
        out = [{"slug": sl, "name": self._anzeige_name(e["names"], sl),
                "formen": sorted({self._person_anzeige(n) for n in e["names"]}),
                "party": self._partei_der_person(
                    sl, e["party_at"][1] if e["party_at"] else None, e["phasen"], ris_fraktion),
                # „beratend" ist KEIN Ratsmandat: Wer je in einer RATSSITZUNG
                # als Mitglied geführt wurde, hat eines — die Ausschüsse führen
                # daneben Verbände, Beiräte und Fachleute (Tims Skiba-Befund
                # 21.08.2026). Das RIS zählt als zweite Quelle für Nachrücker.
                "art": "council" if (e["plenum"] or sl in ris) else "advisory",
                "organisation": e["org_at"][1] if e["org_at"] else None,
                "phasen": [{"party": lab, "von": von[:4], "bis": bis[:4]}
                           for lab, (von, bis) in sorted(e["phasen"].items(),
                                                         key=lambda kv: kv[1][0])],
                "n": len(e["ksinrs"]), "committees": len(e["committees"]),
                "first": e["first"], "last": e["last"]}
               for sl, e in g.items()]
        for m in out:
            if m["art"] == "council":
                m["organisation"] = None   # ein Mandat entsendet niemand
                # Der Zeitraum im Rat, nicht der im Saal: Gesine Multhaupt saß
                # bis 2016 für die SPD im Rat und berät seit 2022 als
                # Lehrervertreterin — „2006–2026" stimmt für keins von beidem.
                m["first"], m["last"] = g[m["slug"]]["mandate"] or (m["first"], m["last"])
            m["filter_parteien"] = self._filter_parteien(m["party"])
        out.sort(key=lambda m: -m["n"])
        return out

    def member_name(self, slug: str) -> str | None:
        """Der kanonische (häufigste) Name zu einem Slug — die schlanke Auskunft
        für Endpunkte, die nicht das ganze Profil brauchen. Ohne Anrede, wie in
        ``member_detail`` und im Verzeichnis (#419)."""
        from collections import Counter
        slug = self.personen_kanon().get(slug, slug)
        namen = [r["name"] for r in self._conn.execute(
            "SELECT name FROM council_attendance WHERE role IN ('member','chair') "
            "AND name IS NOT NULL AND name != ''")]
        passend = [n for n in namen if self.person_slug(n) == slug]
        return self._anzeige_name(Counter(passend), slug) if passend else None

    def member_detail(self, slug: str) -> dict | None:
        """One member — all name variants merged by slug: party, sessions, active span,
        committees served (with counts and chair flag) and their most recent sessions.

        Der angefragte Slug wird zuerst auf die kanonische Namensform gefaltet
        (:meth:`personen_kanon`): Ein geteilter Link auf die ältere Form führt
        damit auf **dasselbe** Profil, und ``slug`` in der Antwort nennt die
        kanonische Adresse."""
        from collections import Counter
        from council.parties import classify_faction
        slug = self.personen_kanon().get(slug, slug)
        names = self.name_index().spellings.get(slug, [])
        matched = [r["name"] for r in self._conn.execute(
            "SELECT DISTINCT a.name FROM council_attendance a "
            "JOIN council_sessions cs ON cs.ksinr = a.ksinr "
            f"WHERE a.name IN ({','.join('?' * len(names))}) AND {self._MANDATE_ROWS}", names)]
        if not matched:
            return None
        ph = ",".join("?" * len(matched))
        name = self._anzeige_name(Counter(  # kanonische Form, darin häufigste Schreibweise
            r["name"] for r in self._conn.execute(
                f"SELECT name FROM council_attendance WHERE name IN ({ph}) AND role IN ('member','chair')",
                matched)), slug)
        ris = self.person_stammdaten_for_names(matched)
        council = [m for m in (ris or {}).get("memberships", []) if m["committee"] == self.PLENUM and m["valid_from"]]
        if ris and council:
            days = [r[0] for r in self._conn.execute(
                f"""SELECT cs.session_date FROM council_attendance a JOIN council_sessions cs ON cs.ksinr = a.ksinr
                    WHERE a.name IN ({ph}) AND a.role IN ('member','chair') AND cs.committee = ?""",
                (*matched, self.PLENUM))]
            ris["memberships"] += [
                {"kgrnr": council[0]["kgrnr"], "committee": self.PLENUM, "role": None, "valid_from": a, "valid_until": b}
                for a, b in self._before_mandates(days, min(m["valid_from"][:10] for m in council))]
        chairs = self._chaired_committees(slug, matched, ris)
        committees = self._conn.execute(
            f"""SELECT cs.committee, COUNT(DISTINCT a.ksinr) n,
                       MIN(cs.session_date) first, MAX(cs.session_date) last
                FROM council_attendance a JOIN council_sessions cs ON cs.ksinr = a.ksinr
                WHERE a.name IN ({ph}) AND a.role IN ('member','chair')
                GROUP BY cs.committee ORDER BY n DESC""", matched).fetchall()
        span = self._conn.execute(
            f"""SELECT COUNT(DISTINCT a.ksinr) n, MIN(cs.session_date) first, MAX(cs.session_date) last
                FROM council_attendance a JOIN council_sessions cs ON cs.ksinr = a.ksinr
                WHERE a.name IN ({ph}) AND a.role IN ('member','chair')""", matched).fetchone()
        recent = self._conn.execute(
            f"""SELECT cs.ksinr, cs.committee, cs.session_date FROM council_attendance a
                JOIN council_sessions cs ON cs.ksinr = a.ksinr
                WHERE a.name IN ({ph}) AND a.role IN ('member','chair')
                ORDER BY cs.session_date DESC LIMIT 12""", matched).fetchall()
        # Fraktions-/Gruppen-Verlauf aus der Anwesenheit: aufeinanderfolgende
        # Sitzungen derselben Zugehörigkeit zu Phasen zusammengefasst — die einzige
        # echte Zeitreihe, denn das Ratsinfo überschreibt Fraktionen rückwirkend.
        # Wichtig: `classify_faction` hält GRUPPEN als Gruppen fest (statt sie auf
        # eine Partei zu kollabieren) und blanke Label als „parteilos" — sonst
        # erschiene z. B. ein „FDP/Volt"-Gruppenmitglied fälschlich als FDP.
        runs: list[dict] = []
        rows = self._conn.execute(
            f"""SELECT cs.session_date d, cs.committee, a.party FROM council_attendance a
                JOIN council_sessions cs ON cs.ksinr = a.ksinr
                WHERE a.name IN ({ph}) AND {self._MANDATE_ROWS}
                ORDER BY cs.session_date""", matched).fetchall()
        # Der Zeitraum im Rat (s. list_members). Ein leeres Label danach ist
        # die beratende Mitarbeit eines ehemaligen Ratsmitglieds, kein Austritt
        # aus der Fraktion.
        mandate = [r["d"] for r in rows if r["committee"] == self.PLENUM
                   or classify_faction(r["party"])["kind"] in ("party", "group")] or [r["d"] for r in rows]
        office = self._administration(matched).get(slug)
        if office and self._outlasts(office, mandate[-1]):
            return None  # Die Seite ist die des Amtes (`verwaltung_detail`).
        terms = {self._term_of(d) for d in mandate}
        for r in rows:
            c = classify_faction(r["party"])
            if c["kind"] == "unknown" or (c["kind"] == "independent" and not (
                    self._term_of(r["d"]) in terms and mandate[0] <= r["d"] <= mandate[-1])):
                continue
            label = c["label"]
            if runs and runs[-1]["label"] == label:
                runs[-1]["last"] = r["d"]
                runs[-1]["n"] += 1
            else:
                runs.append({"label": label, "kind": c["kind"], "parties": c["parties"],
                             "first": r["d"], "last": r["d"], "n": 1})
        # Einzelne Ausreißer-Sitzungen (Tippfehler/fehlende Extraktion) zwischen
        # zwei gleichen Phasen glätten, dann angrenzende Phasen mergen.
        # Bis zu drei Sitzungen sind es, wenn die Liste nur die eigene Partei
        # statt der Gruppe nennt („CDU" mitten in „CDU/FW-BFO").
        cleaned = [run for i, run in enumerate(runs)
                   if not ((run["n"] == 1 or (run["n"] <= 3 and 0 < i
                                              and set(run["parties"]) & set(runs[i - 1]["parties"])))
                           and 0 < i < len(runs) - 1
                           and runs[i - 1]["label"] == runs[i + 1]["label"] != run["label"])]
        timeline: list[dict] = []
        for run in cleaned:
            if timeline and timeline[-1]["label"] == run["label"]:
                timeline[-1]["last"] = run["last"]
                timeline[-1]["n"] += run["n"]
            else:
                timeline.append(dict(run))
        # Wortbeiträge der Person (Personen-Paket 10.08.26): die jüngsten
        # Beiträge in voller Länge — das Beleg-Versprechen gilt auch hier.
        # Nachname = letztes Namens-Token ohne Titel (Umlaute intakt fürs LIKE).
        # Erste Seite der Wortbeiträge gleich mitliefern (die Seite soll ohne
        # zweiten Rundlauf etwas zeigen); weitere Seiten und der Gremien-Filter
        # laufen über /person/{slug}/wortbeitraege.
        wb = self.wortbeitraege_person(name, limit=10)
        # Mandat oder beratende Mitwirkung? Dieselbe Unterscheidung wie im
        # Verzeichnis (s. list_members) — und für beratende Mitglieder ist die
        # Fraktions-Zeitreihe gegenstandslos: Ihr Anwesenheits-Label nennt die
        # entsendende Organisation, kein Fraktions-Label. Ohne diese Weiche
        # stand auf ihrer Seite „Ratsmitglied · parteilos" (Tims Befund
        # 21.08.2026) — beides falsch.
        #
        # Bewusst aus den Zeilen DIESER Person statt aus `list_members()`: Das
        # Verzeichnis scannt alle 15.000 Anwesenheitszeilen, und eine
        # Personen-Seite braucht davon genau eine Person. Der Umweg kostete
        # rund 300 ms je Aufruf (gemessen 21.08.2026).
        im_plenum = any(r["committee"] == self.PLENUM for r in rows)
        # `slug` ist hier schon die kanonische Namensform (s. Kopf der Methode).
        art = "council" if (im_plenum or slug in self._ris_ratsmitglieder()) else "advisory"
        organisation = None
        if art == "advisory":
            timeline = []
            # Jüngstes Label, das eine Organisation nennt (kein Rollenwort).
            for r in self._conn.execute(
                    f"""SELECT a.party FROM council_attendance a
                        JOIN council_sessions cs ON cs.ksinr = a.ksinr
                        WHERE a.name IN ({ph}) AND a.role IN ('member','chair')
                        ORDER BY cs.session_date DESC""", matched):
                organisation = self._organisation_label(r["party"])
                if organisation:
                    break
        aktuell = None
        if timeline:
            letzte = timeline[-1]
            phasen = {t["label"]: (t["first"], t["last"]) for t in timeline}
            aufgeloest = self._partei_der_person(
                slug, letzte["label"], phasen, self._ris_fraktionen())
            aktuell = ({"label": aufgeloest, "kind": "party", "parties": [aufgeloest]}
                       if aufgeloest != letzte["label"]
                       else {"label": letzte["label"], "kind": letzte["kind"],
                             "parties": letzte["parties"]})
        return {
            "name": name, "slug": slug,
            # Aktuelle Zugehörigkeit (Ende der geglätteten Zeitreihe) — nicht die
            # häufigste: Wechsler (FDP/Volt→Volt, Linke→BSW) zeigen sonst die alte.
            "party": aktuell["label"] if aktuell else None,
            # Der Kopf der Seite nennt dieselbe Zugehörigkeit wie das
            # Verzeichnis: Zusammenschluss-Label aufgelöst, wo es belegt ist
            # („FDP/Volt" → FDP). Die Zeitreihe darunter bleibt quellentreu —
            # sie erzählt, was die Protokolle DAMALS schrieben.
            "current_affiliation": aktuell,
            "kind": art,
            "organisation": organisation,
            "n_sessions": span["n"],
            "active_from": mandate[0] if art == "council" else span["first"],
            "active_to": mandate[-1] if art == "council" else span["last"],
            "faction_timeline": timeline,
            "ris": ris,
            # `first`/`last`: first and latest session attended. The page draws
            # its timeline from them for everyone the council information
            # system has no terms of office for (119 of 146 earlier members).
            "committees": [{"committee": r["committee"], "n": r["n"], "chair": r["committee"] in chairs,
                            "first": r["first"], "last": r["last"]}
                           for r in committees],
            "recent": [{"ksinr": r["ksinr"], "committee": r["committee"], "session_date": r["session_date"]}
                       for r in recent],
            "speeches": wb["items"],
            "speeches_total": wb["overall"],
            "speeches_committees": wb["committees"],
            "before_council": self._before_council(slug, matched, mandate[0]) if art == "council" else [],
        }

    def _chaired_committees(self, slug: str, matched: list[str], ris: dict | None) -> set[str]:
        """Die Ausschüsse, die diese Person wirklich leitet oder geleitet hat.

        Als Vorsitz steht in der Anwesenheitsliste auch, wer einen Abend lang
        vertreten hat (31 Einträge mit einer einzigen Sitzung, 12/2026). Den
        Vorsitz hat, wen das Ratsinformationssystem so führt, oder wer in einem
        Ratsjahr (November bis Oktober) öfter geleitet hat als jede andere
        Person."""
        from collections import Counter, defaultdict
        out = {m["committee"] for m in (ris or {}).get("memberships", [])
               if (m["role"] or "").casefold().startswith("ausschussvorsitz")}
        ph = ",".join("?" * len(matched))
        led: dict = defaultdict(Counter)
        for r in self._conn.execute(
                f"""SELECT cs.committee, cs.session_date AS day, a.name
                    FROM council_attendance a JOIN council_sessions cs ON cs.ksinr = a.ksinr
                    WHERE a.role = 'chair' AND a.name IS NOT NULL AND cs.committee IN (
                        SELECT c.committee FROM council_attendance b JOIN council_sessions c ON c.ksinr = b.ksinr
                        WHERE b.role = 'chair' AND b.name IN ({ph}))""", matched):
            year = int(r["day"][:4]) - (r["day"][5:7] < "11")
            led[r["committee"], year][self.person_slug(r["name"])] += 1
        for (committee, _), by in led.items():
            own = by.pop(slug, 0)
            if own > max(by.values(), default=0):
                out.add(committee)
        return out

    def verwaltung_name(self, slug: str) -> str | None:
        """Kanonischer Name einer Verwaltungsperson zu ihrem Slug — schlanke
        Auskunft für den Wortbeiträge-Endpunkt, ohne den ganzen Lexikon-Aufbau
        aus personen_lexikon(). Gegenstück zu member_name(). Keine
        Rollen-Prüfung hier: Wer einmal einen Steckbrief hatte
        (verwaltung_detail), soll auch weitere Seiten seiner Wortbeiträge
        laden können."""
        from collections import Counter
        namen = [r["name"] for r in self._conn.execute(
            "SELECT name FROM council_attendance WHERE role = 'administration' "
            "AND name IS NOT NULL AND name != ''")]
        passend = [n for n in namen if self._person_slug(n) == slug]
        return self._person_anzeige(Counter(passend).most_common(1)[0][0]) if passend else None

    def verwaltung_detail(self, slug: str, people: list[dict] | None = None) -> dict | None:
        """Schmaler Steckbrief für Verwaltungsleute mit erkanntem Amt (Tims
        Wunsch 19.08., im Anschluss an den Figura-Badge-Fund): NUR für
        Oberbürgermeister/-in, Stadtkämmerer/-in, Stadtbaurat/-rätin,
        Stadtrat/-rätin — dieselbe Erkennung wie in personen_lexikon()
        (_ROLLEN_RE übers note-Feld). Ohne erkanntes Amt gibt es keine Seite:
        „Ein toter Link ist schlimmer als kein Link" (schon in #588 so
        entschieden, für die Aufsichtsräte-Verlinkung).

        Bewusst KEIN Nachbau von member_detail(): Fraktions-Zeitleiste,
        Vorsitz-Zähler und Gremien-Präsenz passen auf ein Mandat, nicht auf
        ein Amt — ein Oberbürgermeister sitzt kraft Amtes in praktisch jedem
        Gremium, das ist keine gewählte Mitgliedschaft. Der Zeitraum ist
        ehrlich als Jahres-Spanne der Protokoll-Erwähnungen beschriftet,
        keine amtliche Amtszeit: SessionNet selbst führt Verwaltung nicht als
        Mandatsträger:innen (council/stammdaten.py:``fetch_mandatstraeger``).

        Nutzt personen_lexikon() statt einer eigenen Aggregation — dieselbe
        Gruppierung für alle Verwaltungsleute an einer Stelle, nicht zwei
        Fassungen, die auseinanderlaufen können. ``people``: the directory if
        the caller has it already — building it takes 160 ms, and every
        unknown address asks for it."""
        eintrag = next((p for p in (self.personen_lexikon() if people is None else people)
                        if p["slug"] == slug and p["art"] == "city" and p["role"]), None)
        if not eintrag:
            return None
        wb = self.wortbeitraege_person(eintrag["name"], limit=10)
        return {
            "type": "administration", "name": eintrag["name"], "slug": slug,
            "role": eintrag["role"], "aktiv": eintrag["aktiv"],
            "von": eintrag["von"], "bis": eintrag["bis"],
            "speeches": wb["items"],
            "speeches_total": wb["overall"],
            "speeches_committees": wb["committees"],
        }

    def aktive_fraktionen(self, monate: int = 12, min_beitraege: int = 5) -> list[str]:
        """Fraktions-Labels mit nennenswerten Wortbeiträgen im Zeitraum — die
        deterministische „Wer sitzt gerade im Rat"-Liste für die Vollständig-
        keits-Zeile des Parteien-Bausteins (Tims Direktive 10.08.), ohne
        kuratierte Stammdaten."""
        rows = self._conn.execute(
            "SELECT w.party, COUNT(*) n FROM council_speeches w "
            "JOIN council_sessions s ON s.ksinr = w.ksinr "
            "WHERE w.party IS NOT NULL AND w.party != '' "
            "AND s.session_date >= date('now', ?) "
            "GROUP BY w.party HAVING n >= ? ORDER BY n DESC",
            (f"-{int(monate)} months", int(min_beitraege))).fetchall()
        return [r[0] for r in rows]
