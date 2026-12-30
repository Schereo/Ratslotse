"""The model of a curated topic dossier: what a dossier is made of.

Kept apart from ``council/themenakten.py`` (rules, build, views) so that the
content of each dossier can live in a module of its own
(``council/themenakten_<name>.py``) without an import cycle: content modules
import the model, ``themenakten`` imports the content.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Subtopic:
    """Ein Teilthema innerhalb einer kuratierten Themenakte."""

    key: str
    label: str
    #: Short heading for the public topic page; ``label`` stays the precise
    #: wording for prompts and audits.
    short_label: str = ""
    #: Regex-Muster auf Grundakten-/Presse-Titel zur Einordnung.
    matter_patterns: tuple[str, ...] = ()
    #: Regex-Muster auf Nutzerfragen: fragt die Frage nach diesem Teilthema?
    query_patterns: tuple[str, ...] = ()
    #: Routine-Teilthema (z. B. monatliche Sachstandsberichte): wird im
    #: Auswahl-Budget gedeckelt, wenn nicht gezielt danach gefragt wird.
    is_routine: bool = False


@dataclass(frozen=True)
class ManualOverride:
    """Ein dauerhafter manueller Einschluss samt Teilthema und Begründung."""

    subtopic: str
    reason: str


@dataclass(frozen=True)
class FigurePart:
    """One part of a curated figure: a share of the whole or a bar on the
    same scale. ``matter_key`` names its own decision when it differs from
    the figure's; the part is dropped when that decision is not public."""

    label: str
    value: float
    value_label: str
    matter_key: str = ""
    #: Parts of one ``shares`` figure under the same group make up one bar of
    #: their own ("Was es kostet" / "Wie es bezahlt wird"): each group adds up
    #: to the figure's value.
    group: str = ""
    #: The attachment and page of that decision which state the part's value.
    document_id: int = 0
    page: int = 0


@dataclass(frozen=True)
class KeyFigure:
    """One curated figure for the topic page, drawn as a small graphic. No
    number without provenance: ``matter_key`` names the base file whose
    decision states it — the page links there, and the figure is dropped when
    that decision is not public."""

    value: str
    unit: str
    label: str
    matter_key: str
    #: ``shares``: the parts add up to the value (one stacked bar).
    #: ``bars``: the parts are amounts on one scale (one bar each).
    kind: str
    parts: tuple[FigurePart, ...]
    #: Where exactly the number stands, when not in the decision text itself
    #: ("Anlage zur Vorlage 26/0396"). Replaces "committee · date" as the label.
    source_note: str = ""
    #: What a reader must know to read the number right: what it leaves out,
    #: or the assumptions of the plan it comes from. One sober sentence.
    note: str = ""
    #: The attachment (and its page) that prints the number, when it is not
    #: the template itself: the source then opens that page in the Ratsinfo.
    document_id: int = 0
    page: int = 0
    #: The session whose minutes state the number, when no decision does (an
    #: oral report): the source opens ``page`` of the minutes in the Ratsinfo.
    #: Replaces ``matter_key``, which then stays empty.
    ksinr: int = 0
    #: The official page that states the number, when no council document
    #: does (a survey the city published in a press release); ``source_note``
    #: is its label. Replaces ``matter_key`` as well.
    source_url: str = ""
    #: ``matter_key`` is a report of the administration, which the council
    #: takes note of and never decides: the figure stands with its agenda item.
    from_report: bool = False
    #: The day (YYYY-MM-DD) of the decision that is meant, when ``matter_key``
    #: was decided more than once: without it the latest one stands for it.
    decided_on: str = ""


@dataclass(frozen=True)
class Phase:
    """One step on the "where the project stands" track. Reached when the
    decision of ``matter_key`` is public and accepted — or, for a step that
    happens outside the council (an approval from Brussels), on ``date`` with
    the official page that reports it as ``source_url``. Anything else is
    still open; ``plan`` says when it is expected ("geplant 01.07.2027") —
    the year in it puts the step into its column of the timeline.
    ``status`` is the wording for the state line of the page: the last
    reached and the first open phase that carry one make it up."""

    label: str
    matter_key: str = ""
    status: str = ""
    note: str = ""
    date: str = ""
    source_url: str = ""
    plan: str = ""
    #: How to print ``date`` when the source only names the month
    #: ("April 2020"); the ISO date then only orders the step.
    date_label: str = ""


@dataclass(frozen=True)
class TextBlock:
    """One short block of "Worum es geht": a small heading and a few
    sentences, in words — amounts have their home in the figures. Only what
    stays true between sessions. ``chapter`` names the reading chapter that
    goes deeper and carries the sources."""

    title: str
    text: str
    chapter: str = ""


@dataclass(frozen=True)
class ChapterPart:
    """One part of a reading chapter: an optional small heading, a paragraph
    and/or a few rows (label, value, source refs). The paragraph names its
    sources where the statement stands: ``… zahlt die Stadt.[[buerg]]`` or
    ``[[buerg, anfrage]]`` — the refs of the chapter's ``sources``. A marker
    covers the text since the marker before it."""

    title: str = ""
    text: str = ""
    rows: tuple[tuple[str, str, str], ...] = ()


@dataclass(frozen=True)
class ChapterSource:
    """Where a chapter has its statements from: a base file (the page links
    its decision or agenda point; one outside the dossier always its agenda
    point) or an official page (``url`` with ``label``). ``ref`` is the short name the text cites it
    by. With ``document_id`` the source is an attachment of that base file —
    a report, a business plan: it opens in the Ratsinfo, and a marker may
    name the page (``[[verkehr:41]]``). ``title`` says what the document is
    when the title of the decision does not. With ``ksinr`` alone the source
    is the minutes of that session — for what was said there and stands in no
    decision; a marker names the page here too (``[[wsa2015:6]]``).
    ``decided_on`` (YYYY-MM-DD) picks one decision of a base file that was
    decided more than once: without it the latest one stands for the file."""

    ref: str
    matter_key: str = ""
    url: str = ""
    label: str = ""
    title: str = ""
    document_id: int = 0
    ksinr: int = 0
    decided_on: str = ""


#: A source marker in a chapter text: ``[[ref]]`` or ``[[ref, ref]]``.
CITATION_MARKER = re.compile(r"\s*\[\[([a-z0-9_:, ]+)\]\]")


@dataclass(frozen=True)
class Chapter:
    """One chapter of "Tiefer einlesen": a title, the question a reader
    brings, and the answer in parts. Written by hand from the documents named
    in ``sources`` — every sentence must be found there, and says so with a
    marker (``tests/test_themenseiten.py`` holds that). ``key`` is the anchor
    on the page.

    The chapters stand as large tiles; the open one unfolds below the row of
    its tile. A tile shows ``image`` — or, where there is no real picture of
    the matter, ``fact``: one short figure or date from the chapter's own text
    and what it says. On a page with more than four chapters each has at most
    three parts — one that grows beyond that is split, so a new finding gets a
    tile of its own instead of filling up an old one."""

    key: str
    title: str
    question: str
    parts: tuple[ChapterPart, ...]
    sources: tuple[ChapterSource, ...] = ()
    #: (value, label) for the tile of a chapter without a picture:
    #: ``("410.000 €", "der Stadt für breitere Wege, Haushalt 2023")``. The
    #: value stands in the chapter's text, where its source is.
    fact: tuple[str, str] = ("", "")
    #: A picture of what the chapter is about — a page of an attachment or a
    #: freely licensed photo, as in ``Themenakte.images``. It fills the tile
    #: and stands at the head of the opened chapter.
    image: DossierImage | None = None


@dataclass(frozen=True)
class Fact:
    """One row of the fact sheet: who, where, how large. Stated by the
    decision of ``matter_key`` (shown only while that one is public) or by an
    official page (``source_url`` with ``source_label``)."""

    label: str
    value: str
    matter_key: str = ""
    source_url: str = ""
    source_label: str = ""
    #: The session whose minutes state it (and the page), when no decision does.
    ksinr: int = 0
    page: int = 0
    #: The attachment of ``matter_key`` that prints it, when the template
    #: itself does not: the source opens ``page`` of it, labelled
    #: ``source_label`` ("Satzung, Seite 1").
    document_id: int = 0
    #: Longitude and latitude of the place the row is about, for a topic with
    #: many places: its row and its pin on the map carry the same number.
    place: tuple[float, float] | None = None


@dataclass(frozen=True)
class DossierImage:
    """One page of a public Ratsinfo attachment shown as a picture. The file
    is never in the repo: the server renders the page once
    (``council/page_images.py``) and serves it from its cache. Where the
    documents carry no picture, a freely licensed photo lies in the repo
    (``file``)."""

    document_id: int
    page: int
    alt: str
    #: The part of the page to show, as fractions of its width and height
    #: (left, top, right, bottom) — for a photo that sits on a title page.
    #: Empty: the whole page.
    clip: tuple[float, float, float, float] | None = None
    #: A light picture (a map, a drawing on white). The page darkens it more
    #: where the title stands on it — white type on a white drawing is lost.
    light: bool = False
    #: A picture file of the repo instead of an attachment page: the name
    #: without width and ending, ``council/themenbilder/<file>-<width>.jpg``
    #: (640 and 1280). For a freely licensed photo where the documents carry
    #: no picture; ``document_id`` and ``page`` are 0 then, and ``credit`` and
    #: ``credit_url`` are required — the licence asks for both.
    file: str = ""
    #: Credit of this one picture (author, licence) and the page it comes
    #: from, which carries the licence text. Empty: the dossier's credit.
    credit: str = ""
    credit_url: str = ""
    #: One word under the small view at the head of the page: the year of a
    #: photo ("1939"), or what it is ("Entwurf"). With four pictures there is
    #: room for nine letters on a phone.
    caption: str = ""


@dataclass(frozen=True)
class DebatePosition:
    """What one council group stood for in the curated debate, in one or two
    sentences written from its speeches in the minutes. ``party`` is spelled
    as in the attendance list of that session; ``stance`` is ``"dafür"``,
    ``"dagegen"`` or empty."""

    party: str
    stance: str
    text: str


@dataclass(frozen=True)
class Debate:
    """The decisive debate for "Stimmen aus dem Rat": one agenda point of one
    session. The speeches, the speakers' full names and their groups on that
    day come from the minutes; only the positions are curated."""

    ksinr: int
    top: str
    matter_key: str = ""
    positions: tuple[DebatePosition, ...] = ()


#: How a party answered a question of the council: for it, in part or open,
#: critical of it.
ANSWER_KINDS = frozenset({"yes", "partly", "no"})


@dataclass(frozen=True)
class PartyAnswer:
    """What one party or group answered to a ``PartyQuestion``: two to four
    words for the cell of the table (a paraphrase, so no quotation marks),
    the kind (``ANSWER_KINDS``) and the page of the minutes that records it.
    ``party`` is the label ``council.parties.normalize_party`` gives."""

    party: str
    kind: str
    text: str
    ksinr: int
    page: int


@dataclass(frozen=True)
class PartyQuestion:
    """One question the council had to answer on the topic, as a column of
    "Wer wofür stand": the year (with the month when two questions share
    one), the question in a few words, how it ended,
    and the answer of every party whose stance the minutes make unambiguous.
    A party without an answer stays an empty cell."""

    year: str
    question: str
    outcome: str
    answers: tuple[PartyAnswer, ...]


@dataclass(frozen=True)
class ShiftStep:
    """One announcement in a series that moved: when it was made (``said``,
    ISO date) and what it named. ``said_label`` says what happened then, as
    the page shows it behind the value ("angekündigt im Februar 2013"). ``value`` is
    the position on the scale — a year with fraction for a date (``2027.4``),
    the amount for a length — and ``value_label`` the wording. The source is
    the minutes of ``ksinr`` (with ``page``), the template of ``matter_key``
    or an official page."""

    said: str
    said_label: str
    value: float
    value_label: str
    ksinr: int = 0
    page: int = 0
    source_url: str = ""
    matter_key: str = ""


#: A page of the minutes behind a statement of a ``PartyStance``:
#: ``[[ksinr:page]]``, several separated by commas.
MINUTES_MARKER = re.compile(r"\s*\[\[(\d+:\d+(?:\s*,\s*\d+:\d+)*)\]\]")


@dataclass(frozen=True)
class PartyStance:
    """What one party or group said about the topic over the years, written
    by hand in one to four sentences and checked at the minutes. ``party``
    is the label ``council.parties.normalize_party`` gives ("Grüne", "SPD").
    Each statement carries the page it rests on right behind it:
    ``… vor einem Neubau.[[2106:7]]`` (``MINUTES_MARKER``). The page shows it
    above the party's lines from the reading register, which are generated;
    this text is not."""

    party: str
    text: str

    @property
    def sources(self) -> tuple[tuple[int, int], ...]:
        """(ksinr, page) of every marker, in the order of first use."""
        out: list[tuple[int, int]] = []
        for m in MINUTES_MARKER.finditer(self.text):
            for roh in m.group(1).split(","):
                ksinr, _, page = roh.strip().partition(":")
                if (ref := (int(ksinr), int(page))) not in out:
                    out.append(ref)
        return tuple(out)


@dataclass(frozen=True)
class Shift:
    """A date or figure that was announced several times and moved ("Was
    sich verschoben hat"). ``kind`` "dates": each step is a stroke from the
    day it was said to the date it named, on a time axis of its own; "bars":
    each step is a length from zero, and ``bar_label`` says of what — a price
    is no duration. ``note`` names what is computed or assumed."""

    title: str
    steps: tuple[ShiftStep, ...]
    kind: str = "dates"
    note: str = ""
    bar_label: str = "genannte Dauer"


@dataclass(frozen=True)
class Themenakte:
    """Kuratierte Definition einer Themenakte."""

    key: str
    title: str
    description: str
    aliases: tuple[str, ...]
    default_subtopic: str
    subtopics: tuple[Subtopic, ...]

    #: Canonical entity slug that renders this dossier's topic page under
    #: ``/council/thema?slug=<page_slug>``. Falls back to ``key`` if empty.
    page_slug: str = ""
    #: One sober sentence for the public topic page. ``description`` is the
    #: curator's scope note (it names the exclusions) and only goes to prompts.
    public_description: str = ""
    #: What people type when they mean this page, besides the title and the
    #: ``aliases``: short forms, plan numbers (``themenakten.page_for_search``).
    #: "Stadion" finds "Stadionneubau" too — a term matches the beginning of a
    #: word. Nothing here that also means something else in Oldenburg.
    search_terms: tuple[str, ...] = ()
    #: Curated background for the topic page, one paragraph per entry: what
    #: the project is and what the council decided — only what stays true
    #: between sessions. What is current comes from the data (upcoming agenda,
    #: stations), never from this text.
    public_summary: tuple[str, ...] = ()
    #: One sentence under the title: what it is and where. Nothing that can
    #: change between sessions — the state line comes from ``phases`` — and no
    #: verdict: losses, delays and disputes belong in ``public_summary``. A
    #: hospital that „macht Verlust“ in its first sentence reads as a failure
    #: (Tim, 22.12.2026).
    public_lead: str = ""
    #: "Worum es geht" in short blocks with a small heading each; they follow
    #: the opening paragraph(s) of ``public_summary``.
    public_blocks: tuple[TextBlock, ...] = ()
    #: The fact sheet next to it — nothing the figures or the track already say.
    facts: tuple[Fact, ...] = ()
    #: Reading chapters below the overview — the depth the blocks cannot give.
    chapters: tuple[Chapter, ...] = ()
    #: ISO date on which the chapters were last held against the documents;
    #: the page shows it, because plans and figures in them move on.
    chapters_checked: str = ""
    #: Curated key figures, each tied to the decision that states it.
    key_figures: tuple[KeyFigure, ...] = ()
    #: The big steps of the project, in order; open ones last.
    phases: tuple[Phase, ...] = ()
    #: Pictures for the head of the page, in the order of the small views.
    images: tuple[DossierImage, ...] = ()
    #: Which of them the page opens with (index into ``images``).
    title_image: int = 0
    #: Who made the pictures and where they are from ("Visualisierungen: …").
    image_credit: str = ""
    #: Base file whose decision carries the attachment — the credit links there.
    image_matter_key: str = ""
    #: The decisive debate: every speech, bundled by council group.
    debate: Debate | None = None
    #: The questions the council had to answer, with every party's answer.
    party_questions: tuple[PartyQuestion, ...] = ()
    #: Dates and figures that were announced several times and moved.
    shifts: tuple[Shift, ...] = ()
    #: The parties' and groups' positions across all sessions, by hand.
    stances: tuple[PartyStance, ...] = ()
    #: The place itself as a ring of (lon, lat) corners, drawn by hand where
    #: the geocoder's hit for the name is something else — for "Cäcilienbrücke"
    #: it found a law office named after the bridge. Replaces the outline of
    #: the entity on the topic page.
    site: tuple[tuple[float, float], ...] = ()
    #: Or the number of the development plan ("Bebauungsplan") that covers the
    #: place: its outline comes from the city's geodata
    #: (``council_bplan_outlines``). Only one of the two.
    site_plan: str = ""
    #: The council's side of the timeline: (base file, short title), only
    #: from ``key_matter_keys``. Date, committee and outcome come from the
    #: decision. Empty: every one of them with its full title.
    stations: tuple[tuple[str, str], ...] = ()
    #: What the other side of the timeline holds — the ``phases`` outside the
    #: council: "Bau", "Projekt", "Umsetzung".
    track_label: str = "Bau"
    #: Curated example questions for "Frag den Rat" on the topic page.
    beispielfragen: tuple[str, ...] = ()
    #: The same questions as short suggestions under the field, in the same
    #: order; the full one is what gets asked.
    beispielfragen_kurz: tuple[str, ...] = ()
    #: The topic after "Frag den Rat …" in the field: "zur Cäcilienbrücke".
    frage_zu: str = ""

    # --- Automatische Zuordnung von Grundakten ---
    #: Ab welchem Jahr automatische Grundakten-Regeln greifen (frühere
    #: Anläufe bleiben draußen, sofern nicht manuell eingeschlossen).
    min_year: int | None = None
    #: Projekt-/Organisations-Entitäten, deren Grundakten zur Akte gehören.
    #: Bewusst KEINE breiten Orts-Entitäten (wie ``maastrichter-strasse``).
    entity_slugs: tuple[str, ...] = ()
    #: Entitäten, deren Grundakten hart ausgeschlossen werden (Vorrang vor
    #: automatischen Regeln, nicht vor expliziten manuellen Einschlüssen).
    exclude_entity_slugs: tuple[str, ...] = ()
    #: Neighbours the weekly backfill proposes but the page does not name: they
    #: only share a list of budgets or sound alike ("Seebrücke", the initiative,
    #: next to a bridge).
    hide_related_slugs: tuple[str, ...] = ()
    #: Titelmuster auf Grundakten- und Vorlagentiteln (fängt auch ungetaggte
    #: oder ganz neue Vorlagen vor dem wöchentlichen Entitäten-Lauf).
    matter_title_patterns: tuple[str, ...] = ()
    #: Harte Ausschlussmuster auf Grundakten- und Vorlagentiteln.
    exclude_matter_patterns: tuple[str, ...] = ()
    #: Schlüssel zentraler Meilenstein-Grundakten (z. B. ``v:24/0158``), die
    #: bei großen Akten vor Routine-Vorlagen gesichert werden.
    key_matter_keys: tuple[str, ...] = ()

    # --- Dauerhafte manuelle Ein- und Ausschlüsse ---
    include_matter_keys: dict[str, ManualOverride] = field(default_factory=dict)
    exclude_matter_keys: dict[str, str] = field(default_factory=dict)

    # --- Pressemitteilungen ---
    press_title_patterns: tuple[str, ...] = ()
    press_lead_patterns: tuple[str, ...] = ()
    exclude_press_patterns: tuple[str, ...] = ()
    include_press_ids: dict[int, ManualOverride] = field(default_factory=dict)
    exclude_press_ids: dict[int, str] = field(default_factory=dict)

    # --- Wortbeiträge (zusätzliche Erwähnungen außerhalb der Akten-TOPs) ---
    speech_mention_patterns: tuple[str, ...] = ()
    #: Einfache SQLite-``LIKE``-Suchbegriffe zur schnellen Vorfilterung von
    #: ``council_speeches`` vor der Regex-Prüfung.
    speech_sql_hints: tuple[str, ...] = ()
    exclude_speech_patterns: tuple[str, ...] = ()
    include_speech_ids: dict[int, ManualOverride] = field(default_factory=dict)
    exclude_speech_ids: dict[int, str] = field(default_factory=dict)

    # --- Einzel-Beschluss-Overrides (falls eine einzelne Station abweicht) ---
    include_decision_ids: dict[int, ManualOverride] = field(default_factory=dict)
    exclude_decision_ids: dict[int, str] = field(default_factory=dict)

    # --- Aktivierung in „Frag den Rat“ ---
    #: Eindeutige Fragemuster, die diese Themenakte direkt treffen.
    query_positive_patterns: tuple[str, ...] = ()
    #: Weichere Stichworte, die zusammen mit einem Suchtreffer der Akte reichen.
    query_hint_patterns: tuple[str, ...] = ()
    #: Harte Abgrenzung auf Frageebene (z. B. Marschwegstadion, LzO,
    #: Straßenumbenennungen, Stadionsingen). Blockiert, sofern kein starkes
    #: Positiv-Muster den Neubau zusätzlich ausdrücklich nennt.
    query_negative_patterns: tuple[str, ...] = ()

    def subtopic_map(self) -> dict[str, Subtopic]:
        return {s.key: s for s in self.subtopics}


@dataclass
class DossierScope:
    """Aufgelöster Quellenumfang einer kuratierten Themenakte."""

    dossier: Themenakte
    #: ``matter_id -> {matter_id, key, kind, title, first_date, last_date, subtopic, source, reason}``
    matters: dict[int, dict[str, Any]]
    #: ``(item_type, item_id) -> {item_type, item_id, subtopic, source, reason}``
    extra_items: dict[tuple[str, int], dict[str, Any]]
    from_materialized: bool = False
