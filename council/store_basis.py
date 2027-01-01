"""Was jedes Store-Mixin von der zusammengesetzten Klasse erwartet.

**Das Problem.** ``CouncilStore`` ist seit dem Schnitt (09/2026) aus einem
Dutzend Mixins zusammengesetzt, und jedes davon greift auf ``self._conn`` zu —
eine Verbindung, die es selbst nie anlegt. Sie entsteht in
``CouncilStore.__init__``. Für einen Menschen ist das offensichtlich; für ein
Werkzeug steht in ``store_haushalt.py`` schlicht ``class HaushaltMixin:``, und
``self._conn`` ist ein Zugriff ins Leere.

Gemessen am 03.09.2026 waren das **1.007 von 1.309** Befunden der Typprüfung —
aus dieser einen Ursache. Ein Bereich, der so laut ist, wird nicht gelesen; die
echten Befunde darin sind unsichtbar. Genau deshalb stand ``council/`` bis
hierher außerhalb der Prüfung.

**Die Lösung, und warum sie zur Laufzeit nichts tut.** Der Körper steht
vollständig unter ``TYPE_CHECKING``. Beim Ausführen ist diese Klasse also
*leer* — sie legt kein Attribut an, überschreibt keine Methode und bringt
keinen Zustand mit. Ein Mixin, das von ihr erbt, verhält sich exakt wie
vorher; die einzige Änderung ist ein zusätzlicher, leerer Eintrag in der
Methodenauflösung. Für die Typprüfung dagegen steht hier, was ein Mixin
voraussetzen darf.

**Was hier NICHT hingehört.** Alles, was nur ein Mixin braucht. Diese Klasse
beschreibt den gemeinsamen Nenner der zusammengesetzten Klasse, nicht die
Kopplung zweier Nachbarn. Wer hier etwas einträgt, das ein einziges Mixin
benutzt, hat die Konstante am falschen Ort — sie gehört in das Mixin selbst
(so, wie 44 Klassenattribute im selben Zug aus ``store.py`` dorthin gewandert
sind).
"""
from __future__ import annotations

import sqlite3
from typing import TYPE_CHECKING


class StoreBasis:
    """Die Zusicherungen der zusammengesetzten Klasse. Zur Laufzeit leer."""

    if TYPE_CHECKING:
        from collections.abc import Iterator
        from contextlib import AbstractContextManager
        from pathlib import Path

        from council.places import Place
        from council.store_personen import _Namesakes

        #: Die offene Verbindung zur Rats-Datenbank. Angelegt in
        #: ``CouncilStore.__init__``, mit ``row_factory = sqlite3.Row``.
        _conn: sqlite3.Connection

        #: Path to the SQLite database file (or ``":memory:"``).
        _path: str | Path

        #: Die Konten-Datenbank daneben — nur die Schema-Ecke braucht sie.
        _ratslotse_db_path: str | Path | None

        #: Sammelt gerade eine äußere ``transaktion()``?
        _sammelt: bool

        def transaktion(self) -> AbstractContextManager[None]:
            """Mehrere ``save_*``-Aufrufe zu EINER Transaktion klammern."""
            ...

        def merke_herkunft(self, h, fetched_at: str | None = None) -> int:
            """Eine ``council.herkunft.Herkunft`` eintragen, ID zurück."""
            ...

        def _beleg(self, herkunft_id: int | None) -> dict | None:
            """Fundstelle einer Zahl: Dokument, Stelle darin, Stichtag."""
            ...

        @classmethod
        def _trifft(cls, text: str | None, begriffe: list[str]) -> int:
            """Wie viele Suchbegriffe stecken in ``text``? 0 = kein Treffer."""
            ...

        def resolve_place(self, value: str | None) -> Place | None:
            """Kanonischer Ortsbereich zu ID, Name oder Alias (``store_orte``)."""
            ...

        def entity_aliases(self) -> dict[str, str]:
            """{merged slug -> slug of its topic}, chains resolved (``store_themen``)."""
            ...

        def list_beteiligungen(self, nur_laufende: bool = True) -> list[dict]:
            """Bauleitplan-Beteiligungen der Stadt (``store_presse``)."""
            ...

        def live_agenda_changes(self, ksinr: int) -> list[dict]:
            """Changes to the agenda during the session (``store_wortbeitraege``)."""
            ...

        def minutes_until(self) -> str | None:
            """Up to which day there are minutes (``store_trends``)."""
            ...

        def protocol_raw_text(self, ksinr: int) -> str | None:
            """The text of a session's minutes (``store_wortbeitraege``)."""
            ...

        def get_vorlage_by_nr(self, template_number: str) -> dict | None:
            """Die Vorlage zu einer Vorlagennummer (``store``)."""
            ...

        def anlagen_for_vorlage_nr(self, template_number: str) -> list[dict]:
            """Die Anlagen der Vorlage, Anträge zuerst (``store``)."""
            ...

        def amendment_summary(self, ksinr: int, item_number: str) -> tuple[int, list[str]]:
            """Zahl und Antragsteller der Änderungsanträge eines Punkts (``store_unterlagen``)."""
            ...

        def _amendments_of_later_sessions(self, ksinr: int, item_number: str, docs: list[dict]) -> set[int]:
            """Amendments that only came in for a later session (``store_unterlagen``)."""
            ...

        def _public_items_by_session(self, ksinrs: list[int]) -> dict[int, int]:
            """Public items per session, as the session page counts them (``store_sitzungen``)."""
            ...

        def dossier_cost_label(self, template_number: str | None) -> str | None:
            """„89.000 € jährlich" aus dem Dossier (``store_unterlagen``)."""
            ...

        def _question_files_renamed(self) -> None:
            """One-time migration of old question file names (``store_sitzungen``)."""
            ...

        def _question_texts_without_sender(self) -> None:
            """One-time migration of the texts of those files (``store_unterlagen``)."""
            ...

        @classmethod
        def _name_match(cls, speaker: str, vorname: str, nachname: str,
                        bekannte_teile: frozenset[str] = frozenset()) -> str | None:
            """How a speaker entry names a person (``store_personen``)."""
            ...

        def _people_named(self, surname: str) -> _Namesakes:
            """Everyone of that surname and their sessions (``store_personen``)."""
            ...

        @staticmethod
        def _bare_speaker(speech: dict, namesakes: _Namesakes, slug: str) -> bool:
            """Does an entry with only the surname mean ``slug``? (``store_personen``)"""
            ...

        def person_slug(self, name: str) -> str:
            """Slug of a name, folded to its canonical form (``store_personen``)."""
            ...

        def _labelled_questions(self, ksinr: int, item_number: str, files: list[dict]) -> list[dict]:
            """The files of a question time, named by subject (``store_unterlagen``)."""
            ...

        def item_documents(self, ksinr: int, item_number: str) -> list[dict]:
            """Die Dokumente eines Punkts über alle Stationen (``store_unterlagen``)."""
            ...

        def session_item(self, ksinr: int, item_number: str, *, outlook: bool = False) -> dict | None:
            """Ein Tagesordnungspunkt, wie seine Seite ihn zeigt (``store_sitzungen``)."""
            ...

        @classmethod
        def _titel_zerlegen(cls, title: str) -> tuple:
            """(applicant, short title) of an agenda title (``store_sitzungen``)."""
            ...

        def _vorlagen_wege(self, vorlagen: list[str | None]) -> dict[str, list[dict]]:
            """Per template number its agenda stations (``store_sitzungen``)."""
            ...

        def motion_journeys(self, stems: set[str]) -> dict[str, list[dict]]:
            """Per motion stem its stations in all committees (``store_sitzungen``)."""
            ...

        def get_video_results(self, ksinr: int) -> list[dict]:
            """Provisional results from the recording (``store_wortbeitraege``)."""
            ...

        def _insert_decision(self, ksinr, position, kind, parent_item, item_number, title,
                             official_text, outcome, vote, no_votes, abstentions, factions,
                             template_number, kvonr, raw_result) -> None:
            """One row of ``council_decisions`` (in ``CouncilStore``)."""
            ...

        def next_meeting(self, committee: str, after: str) -> dict | None:
            """The committee's next date from the calendar (``store_outlook``)."""
            ...

        def next_stops(self, session: dict, items: dict[str, dict], journeys: dict[str, list[dict]],
                       outcomes: dict[str, str | None]) -> dict[str, list[dict]]:
            """Where each item goes after this session (``store_outlook``)."""
            ...

        def complete_journeys(self, items: dict[str, dict],
                              journeys: dict[str, list[dict]]) -> dict[str, list[dict]]:
            """Journeys with the stations under other numbers (``store_outlook``)."""
            ...

        def cited_templates(self, kvonr: int | None, before: str, *, ohne: set[str | None] | None = None,
                            limit: int = 3) -> list[dict]:
            """Earlier templates a template's text names (``store_outlook``)."""
            ...
