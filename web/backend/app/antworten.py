"""Die Antwortformen der API — der Vertrag zwischen Backend und den Clients.

**Wozu diese Datei.** Es gibt zwei Frontends (Next.js-Web und die iOS-App), die
featuregleich bleiben sollen. Ein Handler mit ``-> dict`` erzeugt im OpenAPI
wörtlich ``{"additionalProperties": true, "type": "object"}`` — „irgendein
Objekt". Daraus kann kein Generator Swift- oder TypeScript-Typen ableiten, und
kein PR-Diff zeigt, dass sich ein Feld geändert hat. Steht die Form hier, trägt
``/openapi.json`` echte Felder, beide Clients leiten daraus ab, und eine
Änderung an der Schnittstelle ist im Diff dieser Datei sichtbar.

**Warum TypedDict und nicht BaseModel.** Die Handler bauen ohnehin ``dict``s.
Ein ``TypedDict`` als Rückgabe-Annotation liefert dasselbe benannte Schema und
dieselbe Feld-Filterung wie ein ``response_model``, ohne dass ein Handler
umgeschrieben werden muss — und misst sich messbar günstiger (2000 Zeilen:
2,7 ms statt 3,5 ms, roh 2,2 ms). Echte ``BaseModel`` bleiben dort richtig, wo
zusätzlich validiert oder mit Defaults gefüllt wird (siehe ``schemas.py``).

**Zwei Regeln, die man beim Ergänzen kennen muss:**

1. **Ein fehlender Pflichtschlüssel ist ein 500.** FastAPI validiert die
   Antwort gegen die Form; fehlt ein deklariertes Feld, wirft es einen
   ``ResponseValidationError``. Alles, was nur manchmal dabei ist, gehört
   deshalb in ``NotRequired[...]``, und alles, was ``None`` sein kann, braucht
   ``| None``. Im Zweifel großzügig — eine zu strenge Form ist ein
   Produktionsfehler, eine zu lockere nur ein schwächerer Vertrag.
2. **Nicht deklarierte Felder werden ENTFERNT, nicht gemeldet.** Wer eine Form
   unvollständig aufschreibt, schneidet der API stillschweigend Felder ab. Für
   Nutzlasten, die aus ``SELECT *`` stammen und mit der Tabelle wachsen, steht
   deshalb bewusst ``dict[str, Any]`` (reicht alles unverändert durch) statt
   einer Aufzählung, die beim nächsten ``ALTER TABLE`` still Daten verliert.
"""
from __future__ import annotations

from typing import Any, Literal, NotRequired, TypedDict

from fastapi.responses import Response, FileResponse, StreamingResponse

# --------------------------------------------------------------------------
# Bausteine, die überall vorkommen
# --------------------------------------------------------------------------


class Ok(TypedDict):
    """Die häufigste Antwort im Haus (22×): „hat geklappt"."""
    ok: bool


class VisitWindow(TypedDict):
    since: str
    until: str
    first_visit: bool


class TodayUpdate(TypedDict):
    id: str
    kind: Literal["protocol", "agenda", "agenda_change"]
    ksinr: int
    arrived: str
    committee: str
    session_date: str
    decision_count: int


class TodayUpdateItem(TodayUpdate):
    #: How the decisions of the minutes ended; empty for an agenda.
    outcomes: dict[Beschlussergebnis, int]
    #: Public items of a new or changed agenda; 0 for minutes.
    item_count: int


class TodayUpdateGroup(TypedDict):
    kind: Literal["protocol", "agenda", "agenda_change"]
    committee: str
    count: int
    first_session_date: str
    last_session_date: str
    latest: TodayUpdate


class TodayUpdates(VisitWindow):
    total: int
    #: Als gesehen weggeklickt — in ``total`` und ``counts`` nicht enthalten.
    hidden: int
    counts: dict[str, int]
    items: list[TodayUpdateItem]
    groups: list[TodayUpdateGroup]


class TodayTopicName(TypedDict):
    id: int
    name: str


class TodayTopicHit(TypedDict):
    """A new hit in the review on „Heute": one row per matter, with every topic
    of the account it is new in. The fields are those of its last station."""
    id: int
    #: All new decisions of the matter; opening the row has read them.
    decision_ids: list[int]
    #: The short title if there is one, else the official one without its extras.
    title: str
    committee: str
    session_date: str
    outcome: Beschlussergebnis | None
    policy_field: str | None
    #: The picture of its topic (``public/themen/<key>.webp``), if one has any.
    image_key: str | None
    topics: list[TodayTopicName]


class TodayTopicHits(TypedDict):
    #: The number at „Meine Themen" in the menu: decisions.
    total: int
    #: How many rows there are: matters.
    matter_count: int
    #: How many topics the account has; 0 = there is nothing to say about hits.
    topic_count: int
    #: The topics with new hits, the one with the most first.
    topics: list[TodayTopicName]
    hits: list[TodayTopicHit]


class OkWithId(TypedDict):
    ok: bool
    id: int


class AgendaAttachment(TypedDict):
    """Eine Anlage an einem Tagesordnungspunkt."""
    label: str
    url: str


class AgendaItemRow(TypedDict):
    """Ein Tagesordnungspunkt, wie ``CouncilStore.agenda_items`` ihn liefert.

    Die ersten fünf Felder sind die Spalten, die die Abfrage ausdrücklich
    nennt — kein ``SELECT *``, die Aufzählung ist also vollständig. Die vier
    darunter hängt dieselbe Methode an: die Anlagen des Punktes, die
    LLM-Kurzfassung, den besseren Kartentext, wo es ihn gibt, und das
    abgeleitete Dringlichkeits-Flag.

    Beide Aufrufer (die Sitzungs-Seite und die Merkliste über
    ``council.bookmarks``) holen ihre Punkte aus derselben Methode; deshalb
    reicht eine Form für beide.
    """
    item_number: str
    title: str
    template_number: str | None
    kvonr: int | None
    is_public: int
    anlagen: list[AgendaAttachment]
    summary: str | None
    #: Der Kartentext aus ``agenda_item_social`` — kennt Vorlage UND Anlagen
    #: und ist deshalb der bessere der beiden Texte, wo es ihn gibt.
    social_text: str | None
    #: What the evening report says about the item (``council/session_report.py``,
    #: flag ``sitzungsbericht``) — only on ``/session/{ksinr}`` and only while the
    #: session has no minutes. The two texts above know the template alone.
    report_text: NotRequired[str]
    #: Abgeleitet (``council.dringlichkeit``), kein amtliches Feld. Es
    #: entscheidet hier und nicht im Frontend, damit Web und App denselben
    #: Punkt hervorheben.
    dringlich: bool


class Attendance(TypedDict):
    """Eine Zeile der Anwesenheitsliste (``CouncilStore.get_attendance``)."""
    name: str | None
    party: str | None
    role: str | None
    note: str | None


#: Was ein vorläufiges Videoergebnis sagen kann.
#:
#: Ein EIGENES Vokabular, nicht ``Beschlussergebnis``: ``removed`` gibt es nur
#: hier (ein abgesetzter Punkt hinterlässt im Protokoll gar keinen Beschluss),
#: ``no_decision`` nur dort. Bis zum 11.09.2026 stand hier trotzdem die
#: Beschluss-Aufzählung — die Ratssitzung vom 29.06. hatte fünf abgesetzte
#: TOPs, und ``/council/session/4695`` antwortete seitdem mit einem 500er.
#: Quelle ist ``CouncilStore._VIDEO_OUTCOMES``; ein Wächter in
#: ``tests/test_api_vertrag.py`` hält beide zusammen.
#: ``withdrawn`` kommt nur aus der Live-Erkennung der Tagesordnung
#: (``council/live_agenda.py``): Die antragstellende Fraktion zog zurück.
Videoergebnis = Literal["accepted", "rejected", "postponed", "noted", "removed", "withdrawn"]


class VideoResult(TypedDict):
    """Ein vorläufiges Ergebnis aus der Videoaufzeichnung.

    ACHTUNG: Quelle ist ein ``SELECT *`` auf ``council_video_results``. Eine
    neue Spalte dort fiele ohne Eintrag hier still aus der Antwort — dagegen
    steht ``test_api_vertrag.py::test_zeilen_typen_kennen_alle_spalten_ihrer_tabelle``.
    """
    id: int
    ksinr: int
    item_number: str
    outcome: Videoergebnis
    vote: str | None
    no_votes: int | None
    abstentions: int | None
    quote: str
    video_id: str
    video_seconds: int | None
    model: str
    created_at: str


class MyTopicItem(TypedDict):
    """„n TOPs zu deinen Themen" — Treffer der Tagesordnungs-Klassifikation."""
    item_number: str
    topic_name: str


class MatchedAgendaItem(TypedDict):
    """Ein Tagesordnungspunkt, der einen Suchbegriff getroffen hat.

    Weniger Felder als ``AgendaItemRow``: Die Suche liest nur die Spalten der
    Trefferzeile und lässt Anlagen, Kurzfassung und Kartentext weg. ``ksinr``
    steht nicht dabei — die Punkte hängen schon an ihrer Sitzung.
    """
    item_number: str
    title: str
    template_number: str | None
    kvonr: int | None
    is_public: int


class WeekPreviewItem(TypedDict):
    """Ein Tagesordnungspunkt in „Diese Woche im Rat".

    Drei Listen tragen diese Form: ``items``, ``further_per_session`` und die
    Sitzungs-Highlights. Alle drei gehen durch ``CouncilStore._punkt_export``,
    und deshalb ist hier kein Feld mehr optional.

    Vorher war das anders, und es hat wehgetan. ``items`` lieferte die rohen
    Store-Dicts aus, nur die andere Liste ging durch die Export-Funktion —
    zwei Wege für eine Form. Dreimal fiel dabei ein Feld heraus: die
    Kurzfassung, der Kartentext (beide Male standen Instagram-Karten ohne
    Erklärung da) und am 07.09.2026 ``wichtig_grund``, das an regelbewerteten
    Punkten gar nicht erst gesetzt wurde. Das Ergebnis war ein 500er auf
    ``/api/council/week-preview`` und, weil die Vorprobe daran scheiterte,
    74 Minuten API-Ausfall.

    ACHTUNG, Namensfalle: ``applicants`` ist hier EINE Zeichenkette (der aus
    dem Titel herausgetrennte Antragsteller). Das gleichnamige Feld an
    ``TemplateAttachment`` ist eine Liste von Fraktionsnamen.
    """
    ksinr: int
    item_number: str
    title: str
    titel_kurz: str
    applicants: str | None
    topic_name: str | None
    summary: str | None
    social_text: str | None
    #: Die Karten-Überschrift aus ``agenda_item_social.headline`` — sagt,
    #: worum es geht, wo der Titel nur sagt, wer wann eingereicht hat.
    social_headline: str | None
    dringlich: bool
    wichtig: int
    wichtig_grund: str | None
    template_number: str | None
    kvonr: int | None
    committee: str
    session_date: str
    #: Der Punkt, unter dem eine mehrstufige Sache gebündelt wird.
    gruppe_nr: str
    gruppe_titel: str | None
    gruppe_stationen: int
    #: Der gemeinsame Kartentext der Gruppe — nennt ALLE Anträge, wo der
    #: Text eines Mitglieds nur seinen eigenen nennt. Hängt an der
    #: Überschriften-Zeile (``agenda_item_social``, source „group").
    gruppe_text: str | None
    #: Alle Absender der Gruppe in Tagesordnungs-Reihenfolge, jeder einmal —
    #: am Einzelpunkt höchstens sein eigener. Die Karte schreibt daraus
    #: „2 Anträge · Fraktionen BSW und SPD · CDU-Fraktion".
    group_applicants: list[str]
    #: Diese fünf hingen bis 07.09.2026 nur an ``items``. Seit beide Listen
    #: durch ``CouncilStore._punkt_export`` gehen, trägt sie jeder Punkt —
    #: und ein vergessenes Feld ist ein Typfehler statt eines 500ers.
    kind: str | None
    behandlung: str | None
    vorgeschichte: int
    wichtig_quelle: str
    top: bool


class LiveState(TypedDict):
    """Was in der laufenden Ratssitzung GERADE passiert — aus dem Transkript
    des O1-Streams (``council/livetracker.py``), alle 30 Sekunden neu.

    ``as_of`` ist der Audio-Stand, den die Zeile abbildet (ISO mit Zeitzone);
    der Client rechnet daraus „vor N Min." und sagt dazu, dass es aus der
    Übertragung stammt — mit unter einer Minute Verzug. ``block_start`` ist
    gesetzt, wenn im letzten Fenster mehrere Punkte durchgelaufen sind
    (Formalien im Block): Die Karte zeigt dann „TOP 9.4–9.8". Nach der
    Schlussformel steht ``finished``; der Stand bleibt zur Ansicht stehen.
    """
    item_number: str | None
    item_title: str | None
    block_start: str | None
    phase: str
    speaker: str | None
    party: str | None
    since: str
    as_of: str
    updated_at: str
    finished: bool


class SessionRow(TypedDict):
    """Eine Sitzung, wie ``CouncilStore.get_session`` sie liefert. Die sechs
    Felder sind die Spalten von ``council_sessions`` — ein Wächter-Test
    (``test_api_vertrag``) schlägt an, wenn die Tabelle wächst, damit hier
    nichts still abgeschnitten wird."""
    # NULL für terminierte Sitzungen OHNE veröffentlichte Tagesordnung: Die
    # liefert `upcoming_sessions` mit, und im Ratsinformationssystem gibt es
    # sie noch nicht als Sitzung mit Nummer (s. `social.wochenvorschau`).
    # Als `int` deklariert war das ein 500 an genau den Wochen, in denen die
    # nächste Ratssitzung noch keine Tagesordnung hat.
    ksinr: int | None
    committee: str
    session_date: str
    session_time: NotRequired[str | None]
    location: NotRequired[str | None]
    fetched_at: NotRequired[str | None]
    # Zahl der öffentlichen Tagesordnungspunkte. `upcoming_sessions` /
    # `recent_sessions` / `search_sessions` liefern sie, `get_session` nicht —
    # deshalb NotRequired. Sie hat hier GEFEHLT, und weil nicht deklarierte
    # Felder still ENTFERNT werden (s. Modulkopf), zeigten beide Frontends
    # „0 TOPs" bzw. eine leere Zahl vor „TOPs". Aufgefallen erst an echten
    # Daten — die Testfixtures beider Seiten setzen `n_items` selbst.
    n_items: NotRequired[int]
    # Vom Sitzungs-Endpunkt angereichert: die TOPs dieser Sitzung, die zu
    # einem Thema des Kontos passen.
    my_topic_items: NotRequired[list[MyTopicItem]]
    #: Bei einer Textsuche: die Tagesordnungspunkte, die den Suchbegriff
    #: getroffen haben. Fehlt bei jeder anderen Abfrage.
    matched_items: NotRequired[list[MatchedAgendaItem]]
    # Ende des „läuft gerade"-Fensters (``council.live``), nur an Sitzungen
    # von HEUTE — für alle anderen fehlt das Feld.
    live_until: NotRequired[str | None]
    #: Live-Stand aus der Übertragung — nur an Sitzungen von HEUTE, für die
    #: der Mitschnitt-Job einen Stand geschrieben hat (das ist nur der Rat).
    live_state: NotRequired[LiveState]
    #: Die wichtigsten Punkte der Sitzung (``CouncilStore.sitzungs_highlights``,
    #: dieselbe Bewertung wie ``items`` der Wochenvorschau). Fehlt, wenn kein
    #: Punkt über der Schwelle liegt — und an Sitzungen ohne Tagesordnung.
    highlights: NotRequired[list[WeekPreviewItem]]


class DecisionStation(TypedDict):
    """One committee's decision on a matter, in the search with ``group=matter``."""
    id: int
    committee: str | None
    session_date: str | None
    item_number: str | None
    outcome: str | None
    #: False: the filters of the search did not find this one. It stands on the
    #: card because it belongs to the matter.
    matched: bool


class DecisionRow(TypedDict):
    """Ein Beschluss aus ``CouncilStore._decision_row``.

    Die Felder sind die Spalten von ``council_decisions`` plus das, was die
    Abfragen dazujoinen (``committee``, ``session_date``, ``protocol_url``) und
    was der Router anreichert. Bis auf ``id`` ist alles ``NotRequired``: Welche
    Spalten dabei sind, hängt an der jeweiligen Abfrage — ein Pflichtfeld wäre
    hier ein 500, sobald ein Aufrufer schmaler selektiert.

    ``factions``/``policy_tags`` kommen als JSON-Spalte und werden geparst,
    ``parties`` rechnet der Store aus den Fraktionen aus. ``factions`` am
    Hauptbeschluss (``kind='decision'``) trägt seit 10/2026 NICHT mehr die
    Fraktionen der Änderungsanträge, die als eigene Teilabstimmung
    (``kind='subvote'``) desselben TOPs erfasst sind.
    """
    id: int
    ksinr: NotRequired[int | None]
    position: NotRequired[int | None]
    kind: NotRequired[str | None]
    parent_item: NotRequired[str | None]
    item_number: NotRequired[str | None]
    title: NotRequired[str | None]
    official_text: NotRequired[str | None]
    outcome: NotRequired[Beschlussergebnis | None]
    vote: NotRequired[str | None]
    no_votes: NotRequired[int | None]
    abstentions: NotRequired[int | None]
    factions: NotRequired[list[str]]
    template_number: NotRequired[str | None]
    kvonr: NotRequired[int | None]
    raw_result: NotRequired[str | None]
    policy_field: NotRequired[str | None]
    policy_tags: NotRequired[list[str]]
    summary: NotRequired[str | None]
    seo_title: NotRequired[str | None]
    seo_description: NotRequired[str | None]
    amount_eur: NotRequired[float | None]
    importance: NotRequired[int | None]
    simple_summary: NotRequired[str | None]
    interest: NotRequired[int | None]
    interest_reason: NotRequired[str | None]
    impact: NotRequired[int | None]
    impact_reason: NotRequired[str | None]
    deviation: NotRequired[str | None]
    #: True: ``official_text`` steht wörtlich im Protokoll. False: vom Modell
    #: zusammengefasst. None: noch nicht verglichen (``council/decision_text.py``).
    official_text_exact: NotRequired[bool | None]
    # aus den Joins bzw. vom Router angereichert
    parties: NotRequired[list[str]]
    #: True, wenn der Titel jede Fraktion aus ``factions`` selbst nennt — dann
    #: ist „Antrag von" belegt. Sonst kann es eine Änderungsliste sein, die das
    #: Protokoll nicht als Teilabstimmung führt („Anträge im TOP von").
    #: Fehlt, wenn die Abfrage keinen Titel liest (``council/applicants.py``).
    applicants_named: NotRequired[bool]
    committee: NotRequired[str | None]
    session_date: NotRequired[str | None]
    protocol_url: NotRequired[str | None]
    n_beratungen: NotRequired[int | None]
    location_matches: NotRequired[list[Any]]
    subvote_summary: NotRequired[Any]
    #: An einer Teilabstimmung: der gelesene Antrag dazu (Schalter ``aenderungsantraege``).
    amendment: NotRequired[ItemAmendment]
    #: Only with ``group=matter``: every decision on the same matter, this one
    #: first, then the others from newest to oldest.
    stations: NotRequired[list[DecisionStation]]


#: Was aus einem Tagesordnungspunkt geworden ist.
#:
#: Die fünf Werte stehen als Literal und nicht als ``str``, damit die
#: Aufzählung im Vertrag ankommt: Beide Clients führten sie sonst von Hand,
#: und eine Abschrift veraltet. Die Quelle sind die beiden Tupel
#: ``CouncilStore._VOTE_OUTCOMES`` und ``_REPORT_OUTCOMES``; ein Wächter in
#: ``tests/test_api_vertrag.py`` hält beide zusammen.
Beschlussergebnis = Literal["accepted", "rejected", "postponed", "noted", "no_decision", "settled"]


# --------------------------------------------------------------------------
# Belege: woher eine Zahl stammt
# --------------------------------------------------------------------------
#
# `provenance` steht in zwölf Antwortformen und war in allen zwölf ein
# `dict[str, Any]`. Damit war es für beide Clients eine geschlossene Kiste:
# Der Vertrag sagte „irgendein Objekt", und jedes Feld darin — `probe`,
# `document_id`, `official_text` — musste auf beiden Seiten von Hand
# abgeschrieben werden. Zwei der fünf Abschriften im Frontend kannten
# `document_id` nicht, obwohl der Beleg-Chip daran hängt.
#
# Beschrieben ist es eine Abbildung `{herkunft_id: Herkunft}` — im Schema
# `additionalProperties: {$ref: Herkunft}` und damit generierbar.


class Ratsvorgang(TypedDict):
    """Der Beschluss, der ein Beleg-Dokument verabschiedet hat.

    Wird in ``CouncilStore.beschluesse_zu_dokumenten`` Feld für Feld gebaut,
    nicht aus einem ``SELECT *`` — die Aufzählung hier ist deshalb vollständig
    und bleibt es.

    ``outcome`` kommt ungefiltert, auch ``vertagt`` oder ``abgelehnt``: Eine
    Zahl, deren Vorgang noch läuft, ist keine Zahl ohne Beleg.
    """
    id: int
    ksinr: int
    kvonr: int | None
    top: str | None
    title: str | None
    outcome: Beschlussergebnis | None
    vote: str | None
    template_number: str | None
    committee: str | None
    date: str | None


class Herkunft(TypedDict):
    """Ein Datensatz aus ``council_provenance``, wie ihn ``get_herkunft`` ausgibt.

    ACHTUNG: Die Quelle ist ein ``SELECT *``. Jede neue Spalte der Tabelle ist
    sofort Teil der Antwort — und fiele ohne Eintrag hier genauso still wieder
    heraus, weil ein TypedDict entfernt, was es nicht kennt. Dagegen steht
    ``tests/test_api_vertrag.py::test_zeilen_typen_kennen_alle_spalten_ihrer_tabelle``.

    ``key`` fehlt bewusst: Der interne Fingerabdruck wird vor der Ausgabe
    entfernt, er ist kein Lesestoff.
    """
    id: int
    #: ``ris`` = Anlage im Ratsinformationssystem, ``city`` = Download von
    #: oldenburg.de, ``lsn`` = Tabelle des Landesamts für Statistik.
    kind: str
    #: Die RIS-Dokumentnummer — der Anker, über den der Ratsvorgang gefunden
    #: wird. ``None`` bei ``city``/``lsn``.
    document_id: int | None
    label: str | None
    url: str | None
    citation: str | None
    page: int | None
    #: Die bestandenen Rechenproben als Schlüssel, kommagetrennt. In der
    #: Datenbank NOT NULL: eine Zahl ohne Probe kommt nicht in den Bestand.
    probe: str
    probe_result: str | None
    as_of: str | None
    #: „Zuletzt bestätigt", nicht „zuerst gesehen".
    fetched_at: str
    #: Die Erklärsätze zu den Proben — aus ``herkunft.PROBEN``, nicht aus der
    #: Datenbank. Namensfalle: ``Herkunft.probes`` in Python liefert die
    #: Proben-NAMEN, dieses Feld die ausformulierten Sätze.
    probes: list[str]
    #: ``None``, wo keine Vorlage im Bestand steht. Ein erfundener Vorgang
    #: wäre der schlimmere Fehler.
    official_text: Ratsvorgang | None


#: Je ``herkunft_id`` (als Zeichenkette, weil JSON keine Zahlen als Schlüssel
#: kennt) der zugehörige Beleg.
Provenance = dict[str, Herkunft]


# --------------------------------------------------------------------------
# Onboarding & Einrichtung
# --------------------------------------------------------------------------


class OnboardingState(TypedDict):
    steps: list[str]
    celebrated: bool


class SetupState(TypedDict):
    step: int
    started_at: str | None
    done_at: str | None
    #: Soll der Assistent gezeigt werden? Serverseitig entschieden, damit Web
    #: und App dieselbe Regel benutzen — siehe ``Store.get_setup``.
    pending: bool


# --------------------------------------------------------------------------
# „Neu bei Ratslotse" (kern/releases.py)
# --------------------------------------------------------------------------


class ReleaseMedia(TypedDict):
    """Das Bild oder der Clip zu einem Highlight (``kern/releases.py``).

    Immer die helle Fassung (Tims Entscheidung 07.09.2026) — eine zweite für
    den Dunkelmodus wäre doppelte Arbeit bei jeder Ausgabe, und ein Bild in
    einem gerahmten Kasten liest sich ohnehin als Abbildung. ``poster`` steht
    nur bei ``kind == "video"`` und ist zugleich das, was bei
    ``prefers-reduced-motion`` anstelle des Clips gezeigt wird.
    """
    kind: str
    src: str
    alt: str
    #: Seitenverhältnis als CSS-Wert — im Browser querformatige Fenster
    #: (``16/9``), in der App hochkante Telefon-Bildschirme (``9/16``). Die
    #: Bühne baut ihren Rahmen daraus, statt ihn zu raten.
    aspect: str
    poster: str | None
    #: Das Bild der Video-Kachel (seit 3.0.0): das Titelbild, sonst das
    #: Standbild — die Wahl trifft der Server (``releases.cover_for``), damit
    #: Web und App dieselbe Kachel zeigen. Nullbar nur für Clients, die eine
    #: ältere Antwort zwischenspeichern.
    cover: str | None
    #: Länge des Clips in Sekunden („▶ 0:24" auf der Kachel); ``None`` bei
    #: einem Bild oder wenn sie niemand gemessen hat.
    duration: float | None
    #: Does the clip have a sound track? Then the player offers a sound button.
    sound: bool


class ReleaseHighlight(TypedDict):
    """Ein Feature auf der Karte: ein Satz und ein Ort, an dem man es sieht."""
    title: str
    text: str
    #: App-Pfad, kein externer Link — die native App zeigt dieselbe Karte.
    url: str
    #: ``None``, solange eine Ausgabe ohne Bilder auskommt — dann zeigt die
    #: Karte die Listenform statt der Bühne.
    media: ReleaseMedia | None
    #: Dasselbe Feature am Telefon aufgenommen, hochkant und randlos — für den
    #: Spieler im schmalen Browser, in dem ``media`` (16:9 vom Schreibtisch)
    #: zu klein zum Lesen wird. ``None`` für die App (sie hat ihre eigene
    #: Fassung in ``media``) und für Ausgaben ohne vollständige Telefon-Fassung.
    media_narrow: ReleaseMedia | None
    #: Farbe der Kachel als Name aus der Designsprache: ``signal``,
    #: ``primary`` oder ``green`` (``releases.TILE_COLORS``). Ohne eigene
    #: Angabe ``primary`` — der Server setzt die Vorgabe.
    color: str
    #: ``True``: keine Kachel, sondern die Zeile „Außerdem: …" unter den
    #: Kacheln; zählt nicht zum Fortschritt und nicht zur Abfolge im Spieler.
    aside: bool
    #: Eine Zeile unter dem Titel der Kachel; ``None`` = keine.
    tagline: str | None
    #: Beschriftung des Knopfs im Spieler, der zum Feature führt.
    action: str


class ReleaseNews(TypedDict):
    version: str
    date: str
    title: str
    #: Eine Zeile unter dem Titel („Drei neue Wege durch den Rat — je ein
    #: kurzes Video."); ``None`` bei Ausgaben vor 3.0.0.
    teaser: str | None
    #: Das runde Bild der Ausgabe: SVG im Web, PNG für die App; ``None`` = Lotti.
    logo: str | None
    highlights: list[ReleaseHighlight]


class NewsState(TypedDict):
    """Was dieses Konto noch nicht gesehen hat.

    ``releases`` ist eine LISTE, keine einzelne Ausgabe: Wer zwei Releases
    verpasst hat, soll beide sehen. Neueste zuerst, gedeckelt auf
    ``releases.CARD_LIMIT``; was darüber liegt, zählt ``older_count``. Die
    Entscheidung fällt serverseitig, damit Web und App dieselbe Antwort
    bekommen (dieselbe Regel wie ``SetupState.pending``).
    """
    releases: list[ReleaseNews]
    older_count: int
    #: Die Hochwassermarke des Kontos — was es zuletzt weggeklickt hat.
    seen_version: str | None


class NewsSeen(TypedDict):
    """Die Marke, die nach dem Wegklicken gilt. Sie steigt nur."""
    seen_version: str | None


class AdminNewsRelease(TypedDict):
    """Ein Registry-Eintrag im Admin-Panel, mit dem Stand seines Versands."""
    version: str
    date: str
    title: str
    teaser: str | None
    logo: str | None
    highlights: list[ReleaseHighlight]
    #: Wie viele Konten die Ankündigung JETZT bekämen.
    open_recipients: int
    #: Wie viele sie schon bekommen haben.
    sent_recipients: int


class AdminNewsList(TypedDict):
    releases: list[AdminNewsRelease]


class AdminNewsSent(TypedDict):
    """Bilanz eines Versands.

    ``queued`` sind die eingereihten Meldungen, ``skipped`` die Konten, die den
    Anlass abgeschaltet haben — beide gelten als angeschrieben, denn ein Nein
    ist eine Antwort und keine offene Aufgabe.

    Die **Zustellung** läuft danach im Hintergrund und wird hier bewusst nicht
    gezählt: Zweihundert Mails über die Resend-API dauern länger als eine
    HTTP-Anfrage warten darf. Was in der Nachtruhe liegen bleibt, nimmt
    ohnehin erst der Morgen-Cron mit.
    """
    version: str
    recipients: int
    queued: int
    skipped: int


# --------------------------------------------------------------------------
# Lotsen-Abzeichen (RL-U12)
# --------------------------------------------------------------------------


class BadgeProgress(TypedDict):
    current: int
    target: int


class QuizBadge(TypedDict):
    """Ein Abzeichen im Quiz-Fortschritt (``routers.quiz._badges``).

    Nicht zu verwechseln mit ``Badge`` darunter: Das sind die Lotsen-Abzeichen
    des Kontos, dieses hier ist der Punkte-, Serien- oder Gebiets-Meilenstein
    auf der Quiz-Seite.
    """
    key: str
    label: str
    tier: Literal["bronze", "silber", "gold"]


class Badge(TypedDict):
    id: str
    title: str
    hint: str
    earned: bool
    progress: BadgeProgress | None


class BadgeShort(TypedDict):
    """Für ``newly_earned`` — der Konfetti-Moment braucht nur Name und Id."""
    id: str
    title: str


class BadgeNext(TypedDict):
    id: str
    title: str
    hint: str


class BadgeState(TypedDict):
    badges: list[Badge]
    earned_count: int
    total: int
    next: BadgeNext | None
    newly_earned: list[BadgeShort]


# --------------------------------------------------------------------------
# Merkliste
# --------------------------------------------------------------------------


class BookmarkEntry(TypedDict):
    """Gebaut in ``council.bookmarks.serialize_bookmark`` — festes Literal,
    deshalb hier vollständig aufgeschrieben. Die drei eingebetteten Objekte
    sind Roh-Zeilen und bleiben offen."""
    id: int
    kind: Literal["session", "agenda_item", "decision"]
    target_key: str
    title: str
    subtitle: str
    created_at: str
    notify_result: bool
    result_notified_at: str | None
    state: Literal["upcoming", "waiting", "protocol", "decided", "saved",
                   "unavailable", "group"]
    url: str
    ksinr: int | None
    item_number: str | None
    session: SessionRow | None
    agenda_item: AgendaItemRow | None
    decision: DecisionRow | None
    is_group: bool


class BookmarkList(TypedDict):
    bookmarks: list[BookmarkEntry]


# --------------------------------------------------------------------------
# Verschlüsselte Notizen (docs/plan-notizen-verschluesselt.md)
# --------------------------------------------------------------------------


class FollowPreview(TypedDict):
    """What the link in the mail would follow (``POST /api/follow/preview``) —
    and the page it was asked for on: a decision or a topic."""
    valid: bool
    name: str | None
    decision_id: int | None
    topic_slug: str | None


class UnsubscribePreview(TypedDict):
    """What an unsubscribe link from a mail stands for (``POST /api/mail/unsubscribe/preview``).

    ``kind_label`` is the name of the switch that kind of mail hangs on —
    ``None`` for a bundle of several notifications, where only "all mails"
    is on offer. Nothing about the account.
    """
    valid: bool
    kind_label: str | None


class UnsubscribeResult(TypedDict):
    """The answer to switching mails off — the same however often it is asked."""
    ok: bool


class MagicLinkPreview(TypedDict):
    """Vorschau auf einen Anmeldelink aus einer Mail (``POST /api/auth/magic/preview``).

    Prüft ein signiertes Token ohne eine Sitzung anzulegen und liefert Namen
    und E-Mail-Adresse für den Bestätigungsdialog.
    """
    valid: bool
    display_name: str | None
    email: str | None


class PasskeyOptions(TypedDict):
    """WebAuthn-Optionen im JSON-Format der Norm (Binärfelder als Base64url) —
    für ``navigator.credentials.create``/``get``. Die Form gibt die Norm vor,
    nicht wir; deshalb bewusst ``dict[str, Any]`` statt einer Nachbildung."""
    public_key: dict[str, Any]


class AccountPasskey(TypedDict):
    """Ein Passkey zum Anmelden, wie das Konto ihn zeigt. ``notes``: Er
    schließt auch die Notizen auf (gleiche Kennung in ``note_passkeys``)."""
    id: int
    credential_id: str
    label: str
    created_at: str
    last_used_at: str | None
    backed_up: bool
    notes: bool


class AccountPasskeyList(TypedDict):
    passkeys: list[AccountPasskey]


class NoteKeys(TypedDict):
    """Der Datenschlüssel, verpackt (AES-KW, Base64) — mit der
    Notiz-Passphrase (PBKDF2 aus ``salt``/``iterations``), mit dem
    Notfall-Code und/oder mit Passkeys (``NoteKeysState.passkeys``). Seit
    11/2026 sind Passphrase und Code freiwillig: ``None``, wo es keine gibt.
    Auspacken kann nur das Gerät."""
    key_version: int
    kdf: str
    iterations: int
    salt: str
    wrapped_passphrase: str | None
    wrapped_recovery: str | None
    updated_at: str


class NotePasskey(TypedDict):
    """Ein Passkey als Schlüssel zu den Notizen: Kennung (Base64url, für
    ``allowCredentials``), das Salz, zu dem er über PRF sein Geheimnis
    liefert, und der damit verpackte Datenschlüssel."""
    id: int
    credential_id: str
    prf_salt: str
    wrapped_key: str
    label: str
    created_at: str


class NoteKeysState(TypedDict):
    configured: bool
    keys: NoteKeys | None
    passkeys: list[NotePasskey]


class NoteTarget(TypedDict):
    """Wozu eine Notiz gehört, in Worten — öffentliche Ratsdaten, damit eine
    Übersicht aller Notizen sagt, worum es jeweils geht."""
    title: str
    committee: str | None
    session_date: str | None
    #: The item is on no agenda any more: no page shows the note.
    gone: NotRequired[bool]


class NoteEntry(TypedDict):
    """Eine Notiz, wie der Server sie kennt: Ziel, IV, Geheimtext, Version."""
    target_kind: Literal["agenda_item", "decision"]
    #: Where the item stands today (``ksinr|number``).
    target_key: str
    #: The key the text was encrypted for — goes into the additional data when
    #: decrypting. Another one than ``target_key`` once the agenda was renumbered.
    sealed_key: str
    kind: Literal["note", "transcript"]
    iv: str
    ciphertext: str
    key_version: int
    version: int
    updated_at: str
    #: Nur in der Liste aller Notizen (``GET /api/notes`` ohne Filter);
    #: ``None``, wenn der Punkt nicht (mehr) öffentlich ist.
    target: NotRequired[NoteTarget | None]


class NoteList(TypedDict):
    notes: list[NoteEntry]


class NotesDeleted(TypedDict):
    deleted: int


# --------------------------------------------------------------------------
# „Frag den Rat" — gespeicherte Gespräche
# --------------------------------------------------------------------------


class AssistantStarters(TypedDict):
    """Die zwei kuratierten Fragen fürs leere Lotti-Fenster einer Seite.

    Kein Modellaufruf: Die Fragen stehen als Code in ``kern/knowledge.py``
    (``PageKnowledge.starters``); der Endpunkt liefert sie nur route-genau
    aus, damit Web und App dieselben zeigen.
    """
    starters: list[str]


class ConversationRow(TypedDict):
    id: int
    title: str
    updated: str
    n_turns: int
    #: ``ask`` (Frag den Rat) oder ``lotti`` (ihr Fenster). Die Spalte gibt es
    #: seit PR 7; ohne sie in der Antwort sah die Liste beide gleich aus und
    #: öffnete ein Lotti-Gespräch im Ratsgespräch — mit einem Verlauf, der
    #: dort nie entstanden ist.
    kind: str


class ConversationList(TypedDict):
    """`total` ist der Bestand des Kontos, `matches` gilt zur Suche, `has_more`
    sagt, ob „Ältere anzeigen" noch etwas nachliefert."""
    saves_conversations: int | None
    conversations: list[ConversationRow]
    total: int
    matches: int
    has_more: bool


class ConversationSetting(TypedDict):
    saves_conversations: int


class ConversationTurn(TypedDict):
    question: str
    answer: str
    sources: dict[str, Any] | None


class ConversationDetail(TypedDict):
    id: int
    title: str
    updated: str
    kind: str
    turns: list[ConversationTurn]


class ConversationsDeleted(TypedDict):
    deleted: int
    #: Recherchen, deren Frage und Bericht mit weggeräumt wurden (seit 10/2026;
    #: vorher blieben sie stehen). ``deleted`` zählt weiter nur Gespräche.
    research_deleted: NotRequired[int]


# --------------------------------------------------------------------------
# Konto: Benachrichtigungs-Einstellungen
# --------------------------------------------------------------------------


class NotifySample(TypedDict):
    """A real message of this kind, for the preview in the settings."""
    title: str
    body: str


class NotifyKind(TypedDict):
    """Ein Anlass samt Beschriftung — die Oberfläche soll keine zweite Liste
    pflegen müssen. ``parent`` ist gesetzt, wenn der Anlass eine Unter-Option
    eines anderen ist; ``group`` ist die Überschrift, unter der er steht,
    ``when`` der Zeitpunkt in wenigen Wörtern."""
    key: str
    label: str
    hint: str
    default: bool
    enabled: bool
    parent: str | None
    group: str
    when: str
    sample: NotifySample


class NotifyLimits(TypedDict):
    per_day: int
    quiet_from: int
    quiet_to: int


class NotifySettings(TypedDict):
    kinds: list[NotifyKind]
    limits: NotifyLimits


class TestDelivery(TypedDict):
    """``sent`` nennt die Kanäle, über die es rausging (``deliver_message``)."""
    sent: list[str]


# --------------------------------------------------------------------------
# Themen
# --------------------------------------------------------------------------


class TopicSuggestion(TypedDict):
    name: str
    description: str
    n: int
    #: Kurze Einordnung für die Anzeige — bei einer Plannummer der Ortsbezug
    #: aus der Klammer des Beschlusstitels („Quartier am Krusenbusch"), sonst
    #: der erste Satz der Beschreibung. MUSS hier stehen: Die Antwortform ist
    #: ein festes Literal, und was fehlt, schneidet FastAPI ab. Genau so kam
    #: „Bebauungsplan 862" ohne jede Erklärung im Browser an, obwohl der
    #: Endpunkt sie berechnet hatte (Tims Bild, 02.09.2026).
    context: str | None


class LocalSuggestion(TopicSuggestion):
    """Ein Vorschlag, der an einem Ortsbereich hängt."""
    #: Warum er dort hängt — der Titel des jüngsten Beschlusses, der beide
    #: verbindet, von Verfahrensschritten und Herkunftsklammern befreit
    #: („Maßnahme Machbarkeitsstudien" für die Kommunale Wärmeplanung unter
    #: Kreyenbrück). ``None``, wenn nichts übrig bleibt, was mehr sagt als der
    #: Name selbst. Beantwortet die Frage, die ein stadtweites Thema unter
    #: einem Stadtteil sonst aufwirft (Tim, 03.09.2026).
    place_reason: str | None


class NearbySuggestion(LocalSuggestion):
    #: Aus welchem Ortsbereich dieser Vorschlag stammt. Muss mit — ihn unter der
    #: Überschrift des Nachbarn zu zeigen wäre schlicht falsch.
    place: str


class DistrictSuggestions(TypedDict):
    """Vorschläge aus EINEM Ortsbereich, mitsamt dem Ort, für den sie gelten."""
    place_id: str
    name: str
    suggestions: list[LocalSuggestion]
    #: Aus den nächstgelegenen Ortsbereichen, nur wenn der eigene keine sechs
    #: hergibt (15 von 31 tun das nicht). Getrennt, damit die Oberfläche es
    #: getrennt beschriften kann.
    nearby: list[NearbySuggestion]
    #: Wie weit zurück gesucht wurde (Monate). In lebhaften Stadtteilen reicht
    #: ein Jahr, in ruhigen braucht es zwei oder drei — die Oberfläche schreibt
    #: den Zeitraum dazu, statt stillschweigend Aktualität zu behaupten.
    months: int


class CityTopicSuggestion(TopicSuggestion):
    """Ein kuratiertes Stadtthema (``council.city_topics``): Radverkehr, Kitas,
    Wohnungsbau — Interessen statt Straßennamen. Gleiche Kachel wie die
    Entitäts-Vorschläge, plus Schlüssel und Zeitraum der Zählung."""
    #: Stabiler Schlüssel des Eintrags in der Registry (``cycling``, ``childcare``).
    key: str
    #: Zeitraum der Zahl ``n`` in Monaten — die Oberfläche schreibt ihn dazu.
    months: int


class CityTopicMatch(TypedDict):
    """Das kuratierte Stadtthema zu einer Frage — oder nichts.

    ``match`` ist ``None``, wenn keins passt, und das ist der Normalfall: An
    den fünfzehn echten Fragen vom 08.09.2026 traf es bei vieren. Die
    Oberfläche zeigt dann ihren eigenen Weg (vorbefülltes Themen-Formular),
    nicht etwa eine leere Kachel.
    """
    match: CityTopicSuggestion | None
    #: Hat das Konto dieses Thema schon? Dann ist der Vorschlag erledigt, und
    #: die Oberfläche sagt das, statt ein Duplikat anzubieten.
    already: bool


class TopicQuestion(TypedDict):
    """A start question about one of the account's own topics, for the empty
    question page (``council/topic_questions.py``).

    The subject travels with it: ``ksinr`` + ``item_number`` for a coming
    agenda item, ``decision_id`` for a decision. The client sends them back as
    ``screen.refs``, so the answer talks about what the line promised.
    """
    topic_id: int
    kind: Literal["upcoming", "decided"]
    question: str
    session_date: str
    committee: str
    ksinr: int | None
    item_number: str | None
    decision_id: int | None


class TopicSuggestions(TypedDict):
    #: Kuratierte Stadtthemen mit Substanz, gemischt nach ``ANZEIGE``. Anders als
    #: die übrigen Listen NICHT um die eigenen Themen bereinigt: Die Liste ist
    #: stabil, die Oberfläche markiert, was schon angelegt ist. Leer bei
    #: ``?city=0``.
    city: list[CityTopicSuggestion]
    #: Stadtweit — was gerade überhaupt im Rat läuft (Entitäten).
    suggestions: list[TopicSuggestion]
    #: Je mitgegebenem ``?district=`` eine Gruppe, in derselben Reihenfolge.
    #: Keine der Listen überschneidet sich mit einer anderen oder mit
    #: ``suggestions`` — jeder Vorschlag steht genau einmal.
    districts: list[DistrictSuggestions]


class TopicDescription(TypedDict):
    """``analyse`` liefert die ersten acht Felder, ``check_vagueness`` die drei
    letzten (sie werden per ``**`` daruntergemischt)."""
    name: str
    description: str
    matches: int
    matches_capped: bool
    examples: list[str]
    verdict: str
    is_council_topic: bool
    reason: str
    vague: bool
    hint: str
    suggestion: str
    #: Ist der Name in Wahrheit eine LISTE? Dann ihre Teile, sonst leer. Die
    #: Oberfläche bietet damit das Aufteilen an — sieben Stadtteile in einem
    #: Feld ergaben elf Treffer mit durchweg negativer Relevanz, als sieben
    #: Themen wäre es je Stadtteil eine saubere Meldung gewesen.
    parts: list[str]
    #: Die Treffer im Zwölf-Monats-Fenster der Themenzeile (``hits_12m``).
    #: Fehlt nur, wenn der Cross-Encoder gerade nicht zählen konnte; dann
    #: steht in ``matches`` allein der Bestand seit 2018.
    matches_12m: NotRequired[int]


class UnreadTopicHits(TypedDict):
    total: int


class OverviewSeen(TypedDict):
    """``previous``: when the overview was last looked at before this call,
    null for never. Sent back it takes the look back."""
    ok: bool
    previous: str | None


class DeliveryAsk(TypedDict):
    """Ob die App nachfragen soll, ob Meldungen per E-Mail kommen dürfen
    (``Store.delivery_ask``) — und womit sie die Frage begründen kann."""
    ask: bool
    topics: int
    committees: int
    #: Treffer seit dem letzten Blick auf die Themen-Übersicht; 0, wenn nicht
    #: gefragt wird.
    missed: int


class MarkedHits(TypedDict):
    marked: int


class TopicHit(TypedDict):
    """Ein Beschluss-Treffer auf der Karte „Neu zu deinen Themen" (Heute).

    Bis 09/2026 trug er nur Titel, Gremium und Datum — die Karte konnte damit
    weder sagen, WAS entschieden wurde (``summary``), noch WIE (``outcome``),
    noch ob man es schon kannte (``is_new``). Dieselben drei Felder trägt die
    Themen-Karte seit dem 28.08.2026 (``TopicHitOut``); ``topic_id`` braucht
    der Gelesen-Ruf (``POST /topics/{topic_id}/seen``)."""
    topic_id: int
    topic_name: str
    id: int
    title: str
    committee: str
    session_date: str
    outcome: Beschlussergebnis | None
    summary: str | None
    is_new: bool


class TopicHitList(TypedDict):
    hits: list[TopicHit]
    # Der ehrliche Kicker der Karte (DESIGNSPRACHE § 6: nie „viele", immer
    # Zahl): wie viele Themen und wie viele Treffer hinter der Auswahl stehen —
    # und wie viele davon noch nicht gesehen sind.
    topic_count: int
    total: int
    unread_total: int
    # Eindeutige, noch vorhandene Beschlüsse; ein Treffer in zwei Themen
    # zählt im Heute-Widget nur einmal. unread_total bleibt für ältere Apps.
    unread_decisions: int


class TopicDecision(TypedDict):
    id: int
    title: str
    committee: str
    session_date: str | None
    policy_field: str | None
    outcome: Beschlussergebnis | None
    score: float


class TopicDecisions(TypedDict):
    decisions: list[TopicDecision]


class Subscriptions(TypedDict):
    subscriptions: list[str]


class SubscriptionSet(TypedDict):
    subscribed: bool
    committee_name: str


class SubscriptionRemoved(TypedDict):
    unsubscribed: bool
    committee_name: str


# --------------------------------------------------------------------------
# Betrieb & öffentliche Schnittstellen
# --------------------------------------------------------------------------


class Health(TypedDict):
    status: str


class Ready(TypedDict):
    status: str
    warmup_done: bool
    ml_ready: bool
    local_fallback_loaded: bool


class SourceCheck(TypedDict):
    status: str
    checked_seconds_ago: int


# --------------------------------------------------------------------------
# Social-Schnittstelle (Instagram-Bot, eigenes Repo)
# --------------------------------------------------------------------------


class CouncilWeekPreview(TypedDict):
    """``CouncilStore.wochenvorschau`` hat ZWEI Rückgabeformen: ohne Treffer
    nur fünf Schlüssel, mit Treffern elf. Die sechs Kennzahlen sind deshalb
    ``NotRequired`` — ein Pflichtfeld wäre hier ein 500 an einer ruhigen Woche.

    Das ist die Fassung, die ``/api/council/week-preview`` liefert; die
    Social-Schnittstelle hängt zusätzlich ``upcoming`` an (s. ``WeekPreview``).
    """
    found: bool
    from_date: str
    to_date: str
    sessions: list[SessionRow]
    items: list[WeekPreviewItem]
    substantive_total: NotRequired[Any]
    substantive_per_session: NotRequired[Any]
    relevant_per_session: NotRequired[Any]
    matches_total: NotRequired[Any]
    matches_per_session: NotRequired[Any]
    further_per_session: NotRequired[Any]


class WeekPreview(CouncilWeekPreview):
    """Die Fassung für den Instagram-Bot: ``upcoming`` hängt der Router an —
    die terminierten Sitzungen ohne veröffentlichte Tagesordnung."""
    upcoming: list[SessionRow]


class Discovery(TypedDict):
    day: str
    kicker: str
    story: str
    decision_id: int
    title: str | None
    outcome: Beschlussergebnis | None
    vote: str | None
    committee: str | None
    session_date: str | None


class DecisionVote(TypedDict):
    """Wie eine Fraktion zu einem Beschluss stand
    (``CouncilStore.decision_votes_for``)."""
    faction: str
    stance: str


class SocialDecision(TypedDict):
    """Fester SELECT im Router plus ``votes`` — deshalb hier vollständig."""
    id: int
    title: str | None
    official_text: str | None
    outcome: Beschlussergebnis | None
    vote: str | None
    simple_summary: str | None
    importance: int | None
    item_number: str | None
    committee: str | None
    session_date: str | None
    votes: list[DecisionVote]


class HighestDecisionId(TypedDict):
    highest_id: int


class InstagramSignal(TypedDict):
    """Changes whenever Instagram reports a comment — compare it, don't parse it."""
    signal: str


class MediaUpload(TypedDict):
    day: str
    count: int
    urls: list[str]


# --------------------------------------------------------------------------
# Quiz
# --------------------------------------------------------------------------


class QuizQuestion(TypedDict):
    """Gebaut in ``CouncilStore._quiz_row(with_answer=False)`` — die Lösung ist
    bewusst NICHT dabei. ``source_*`` sind ``NotRequired``, weil die eigenen
    Übungsfragen (``/own/round``) ohne Quelle gebaut werden; ``unit`` und die
    Slider-Grenzen gibt es nur bei Schätzfragen."""
    id: int
    area_type: str
    area_key: str
    category: str
    difficulty: str
    question: str
    options: list[str]
    # Geschrieben ausschließlich von unserem eigenen Code („mc" beim Anlegen
    # eigener Fragen, „mc"/„estimate" bei den amtlichen) — deshalb benennbar.
    qtype: Literal["mc", "estimate", "order"]
    # Bauform aus ``council.quiz_formats`` — beide sind Multiple Choice mit
    # zwei Antworten; wer das Feld nicht kennt (die App), zeigt sie so.
    format: NotRequired[Literal["verdict", "compare", "order"]]
    source_type: NotRequired[str | None]
    source_ref: NotRequired[str | None]
    hint: NotRequired[str | None]
    unit: NotRequired[str | None]
    range_min: NotRequired[float | None]
    range_max: NotRequired[float | None]


class QuizRound(TypedDict):
    questions: list[QuizQuestion]


class QuizOthers(TypedDict):
    """Wie die anderen bei dieser Frage lagen — erst ab
    ``routers.quiz.OTHERS_MIN`` Mitspielenden, sonst fehlt das Feld."""
    players: int
    correct_pct: int
class QuizJoker(TypedDict):
    """Die zwei falschen Antworten, die der 50:50-Joker streicht."""
    remove: list[int]
class QuizBlitzResult(TypedDict):
    """Abschluss einer Blitzrunde: Bestmarke gesamt und heute."""
    best: int
    today_best: int
    new_best: bool
class QuizDuelCreated(TypedDict):
    code: str


class QuizDuelPlayer(TypedDict):
    name: str
    correct: int
    me: bool


class QuizDuel(TypedDict):
    """Ein Duell (Plan Q9). ``questions`` ohne Lösung; ``players`` erst,
    wenn ich gespielt habe oder das Duell meins ist — sonst verriete die
    Liste, wie schwer die Runde ist, bevor man sie spielt."""
    code: str
    owner_name: str
    owner_correct: int
    total: int
    mine: bool
    played: bool
    questions: list[QuizQuestion]
    players: list[QuizDuelPlayer]


class QuizResult(TypedDict):
    """Antwort auf ``/answer`` und ``/own/answer``. Was nur ein Zweig setzt,
    ist ``NotRequired``: Schätzfragen liefern ``answer_value``/``unit``, die
    Übungsrunde kennt weder Detail noch Diagramm."""
    correct: bool
    correct_index: int
    points: int
    explanation: str | None
    source_type: str | None
    source_ref: str | None
    detail: NotRequired[Any]
    topic: NotRequired[Any]
    map: NotRequired[Any]
    image: NotRequired[Any]
    chart: NotRequired[Any]
    answer_value: NotRequired[float | None]
    unit: NotRequired[str | None]
    # Reihenfolge-Frage: die richtige Reihenfolge als Indizes, größter zuerst.
    correct_order: NotRequired[list[int]]
    others: NotRequired[QuizOthers]


class QuizArea(TypedDict):
    """Ein Eintrag im Gebiets-Katalog. Die drei Listen (Wahlbereiche,
    Ortsbereiche, Themen) teilen sich diese Form — was nur eine davon trägt,
    ist ``NotRequired``. Vollständig aufgeschrieben, weil ein fehlendes Feld
    hier still aus der Antwort verschwindet."""
    key: str
    label: str
    questions: int
    points: int
    place_id: NotRequired[str]        # Slug („osternburg"), keine Zahl
    kind: NotRequired[str | None]
    kind_label: NotRequired[str | None]
    aliases: NotRequired[list[str]]
    parent_ids: NotRequired[list[str]]
    electoral_districts: NotRequired[list[int]]
    district: NotRequired[str | None]
    districts: NotRequired[list[str]]


class QuizAreas(TypedDict):
    electoral_districts: list[QuizArea]
    districts: list[QuizArea]
    topics: list[QuizArea]
    categories: list[str]


class QuizDailyResult(TypedDict):
    day: str
    correct: int
    total: int
    points: int
    completed_at: str | None


class QuizAnswered(TypedDict):
    correct: bool
    points: int


class QuizDailyRound(TypedDict):
    """``done`` ist KEIN Flag, sondern das Ergebnis des Tages — oder ``None``,
    solange die Challenge offen ist. ``answered``: the results of the first
    questions, if the round was interrupted earlier today."""
    day: str
    done: QuizDailyResult | None
    questions: list[QuizQuestion]
    answered: list[QuizAnswered]


class QuizDayCompleted(TypedDict):
    ok: bool
    day: str
    streak: int
    # Zum Teilen, fertig gesetzt (``routers.quiz._share_text``) — nur, wenn
    # der Client die Einzelergebnisse mitschickt.
    share_text: NotRequired[str]


class QuizPinQuestion(TypedDict):
    slug: str
    name: str
    kind_label: str


class QuizPinRound(TypedDict):
    questions: list[QuizPinQuestion]


class QuizPinResult(TypedDict):
    """Auflösung von „Wo liegt das?": Entfernung zur Geometrie, Punkte, und
    die Geometrie selbst zum Einzeichnen."""
    distance_m: int
    distance_label: str
    points: int
    name: str
    geojson: Any
    lat: float
    lon: float


class QuizMapQuestion(TypedDict):
    target: str
    question: str


class QuizMapRound(TypedDict):
    questions: list[QuizMapQuestion]


class QuizMapResult(TypedDict):
    correct: bool
    target: str
    points: int


class UserQuizQuestion(TypedDict):
    """Eine selbst angelegte Quizfrage (``Store._user_quiz_row``).

    Die Quelle ist zwar ein ``SELECT *``, die Methode baut daraus aber eine
    ausdrückliche Projektion — die Aufzählung hier ist deshalb vollständig und
    bleibt es. ``owner_id`` fehlt bewusst (die Zeile gehört dem Abrufenden),
    und ``unit`` heißt in der Datenbank ``answer_unit``.
    """
    id: int
    question: str
    options: list[str]
    correct_index: int
    district: str | None
    category: str
    explanation: str | None
    practiced: int
    correct_count: int
    created_at: str
    #: ``mc`` = Multiple Choice, ``estimate`` = Schätzfrage. Als Literal, damit
    #: die Aufzählung im Vertrag steht statt in jedem Client noch einmal.
    qtype: Literal["mc", "estimate"]
    answer_value: float | None
    unit: str | None
    range_min: float | None
    range_max: float | None


class QuizOwnQuestions(TypedDict):
    questions: list[UserQuizQuestion]


class QuizTotal(TypedDict):
    points: int
    answered: int
    correct: int


class QuizAreaScore(TypedDict):
    area_type: str
    area_key: str
    points: int
    answered: int
    correct: int
    last_at: str | None


class QuizDistrictProgress(TypedDict):
    """Ein Ortsbereich auf der Fortschrittskarte (``routers.quiz._district_progress``).
    ``level`` 0–3 samt Wort, damit Web und App dieselbe Schwelle zeigen."""
    district: str
    answered: int
    correct: int
    level: Literal[0, 1, 2, 3]
    level_label: str


class QuizScore(TypedDict):
    """``Store.quiz_stats`` liefert ``by_area``/``total``, der Router hängt
    Serie, Abzeichen, Fehlerzahl, Tages-Status und die Fortschrittskarte an."""
    by_area: list[QuizAreaScore]
    total: QuizTotal
    wrong: int
    streak: int
    badges: list[QuizBadge]
    daily_done: bool
    districts: NotRequired[list[QuizDistrictProgress]]
    # Dieselbe Karte über alle Mitspielenden (anonym, erst ab 20 Antworten).
    districts_all: NotRequired[list[QuizDistrictProgress]]
    # Die Wörter der Stufen 0–3 je Ansicht: {"mine": [...], "all": [...]}.
    district_legend: NotRequired[dict[str, list[str]]]
    blitz_best: NotRequired[int]


class QuizFlaggedQuestion(TypedDict):
    """Bewertungs-Zeile aus ``quiz_flagged_questions`` plus Fragentext. Die
    Zeile selbst ist ``SELECT``-geformt, deshalb sind ihre Felder offen."""
    question_id: int
    question: str
    area_type: str
    area_key: str
    options: list[str]
    correct_index: int
    bad: int
    good: int
    comments: str | None


class QuizFlagged(TypedDict):
    flagged: list[QuizFlaggedQuestion]


# --------------------------------------------------------------------------
# Admin-Panel
#
# Die Nutzlasten hier sind breit und kommen großenteils direkt aus
# ``SELECT``-Zeilen. Wo der Router selbst ein Literal baut, steht die Form
# vollständig; wo eine Store-Zeile durchgereicht wird, steht ein benannter
# offener Typ — er reicht alles unverändert durch, statt beim nächsten
# ``ALTER TABLE`` still Felder zu schlucken (siehe Regel 2 oben).
# --------------------------------------------------------------------------

class AdminFeedbackRow(TypedDict):
    """Eine Rückmeldung aus dem Kontaktformular (``Store.list_feedback``).

    Der SELECT nennt seine sieben Spalten ausdrücklich, die Aufzählung ist
    also vollständig. ``read_at`` ist absichtlich global und nicht je Admin:
    Wer eine Meldung abgearbeitet hat, hat sie für alle abgearbeitet.
    """
    id: int
    owner_id: int
    email: str | None
    kind: str
    message: str
    created_at: str
    read_at: str | None
    #: Wann eine Rückmeldung an die absendende Person rausging (null = keine).
    #: Getrennt von ``read_at``: Abhaken und Bescheid geben sind zwei
    #: Entscheidungen.
    notified_at: str | None


class AdminEntityAlias(TypedDict):
    """Eine zusammengelegte Entität (``CouncilStore.list_entity_aliases``).

    ``canonical_slug`` ist das AUFGELÖSTE Ziel: Eine Kette A→B→C wird bis zum
    Ende verfolgt, damit in der Liste nicht das leere Mittelglied steht.
    """
    slug: str
    canonical_slug: str
    source: str | None
    reason: str | None
    created_at: str
    #: Der Anzeigename des Alias — aus den Rohbeobachtungen, weil der Alias
    #: selbst nach dem Neubau nicht mehr in ``council_entities`` steht.
    alias_name: str | None
    canonical_name: str | None
    canonical_n: int | None


class AdminUserFeatures(TypedDict):
    """Feature-Nutzung eines Kontos. Die Schlüssel sind API-Namen und nicht die
    gespeicherten Werte — ``ki_frage`` zählt ``user_activity.feature =
    'ai_question'``, ``research`` zählt ``research`` (s.
    ``Store.admin_user_detail``).

    Wer dort einen Zähler ergänzt, ergänzt ihn HIER mit: Ein nicht deklariertes
    Feld verschwindet still aus der Antwort, und das Admin-Panel zeigte dann
    eine Spalte weniger, ohne dass irgendwo etwas rot würde.
    """
    ki_frage: int
    research: int
    suche: int
    quiz: int
    analyse: int
    karte: int


class AdminVisitAction(TypedDict):
    """Eine genutzte Funktion an einem Tag — ``key`` wie in ``features``."""
    key: str
    count: int


class AdminVisitArea(TypedDict):
    """Ein besuchter Bereich (``kern/activity_areas.py``)."""
    key: str
    label: str


class AdminVisitMail(TypedDict):
    """The account came through a link in a mail of this kind
    (``kern/mail_links.py``); ``anlass`` is a value from ``MAIL_ANLAESSE``."""
    anlass: str
    count: int


class AdminVisitDay(TypedDict):
    """Ein Tag mit Aktivität im Nutzer-Detail. ``minutes`` ist ``None`` für
    Tage vor der Minutenzählung (11/2026); ``mail`` is empty for days before
    12/2026, when arrivals through a mail were not counted per account."""
    day: str
    minutes: int | None
    actions: list[AdminVisitAction]
    areas: list[AdminVisitArea]
    mail: list[AdminVisitMail]


class AdminCouncilLink(TypedDict):
    """The council member an account belongs to."""
    person: str | None
    #: Nobody set it: the account's name or address says so.
    recognised: bool


class AdminUserDetail(TypedDict):
    """``Store.admin_user_detail`` — ein festes Literal, deshalb vollständig
    aufgeschrieben und ohne ``NotRequired``. ``history`` ist die 30-Tage-Reihe
    der Aktivität, ``history_days`` nennt die zugehörigen Tage."""
    id: int
    email: str
    display_name: str | None
    role: str
    roles: list[str]
    status: str
    created_at: str | None
    last_seen: str | None
    apple_linked: bool
    has_password: bool
    delivery_channel: str
    # None = die Einwilligungsfrage wurde nie beantwortet, 1 = an, 0 = aus.
    saves_conversations: int | None
    deep_limit: int | None
    limits_unlocked: bool
    features: AdminUserFeatures
    topics: list[str]
    subscriptions: list[str]
    history: list[int]
    history_days: list[str]
    #: Die Tage mit Aktivität der letzten 30 Tage, neueste zuerst — was das
    #: Panel statt des Balkens zeigt.
    visit_days: list[AdminVisitDay]
    #: Steht die Adresse auf der Wegwerf-Liste (``kern.disposable_email``)?
    #: Live berechnet, nicht gespeichert: Zieht die Liste einen Anbieter nach,
    #: sind auch die Konten markiert, die schon vorher kamen. Solche Konten
    #: bekommen keine Mail und bleiben unbestätigt — freischalten sollte man
    #: sie nicht.
    disposable_email: bool
    #: Womit das Konto angelegt wurde: web | ios | android | app. ``None`` =
    #: vor Einführung der Messung registriert.
    signup_client: str | None
    #: Zugriffe je Client — {"web": 42, "ios": 7}. Muss HIER stehen, nicht nur
    #: im Store: Die Antwortform ist ein festes Literal, und was nicht drinsteht,
    #: schneidet FastAPI aus der Antwort. Genau das ist beim Zusammenführen mit
    #: der Typisierung aus #916 passiert — der Store lieferte weiter, die
    #: Antwort trug es nicht mehr.
    clients: dict[str, int]
    #: ``None`` for an account without the council tools.
    council_link: AdminCouncilLink | None


class AdminMailRow(TypedDict):
    """Eine verschickte Mail in der Personen-Ansicht (``Store.mails_fuer_konto``)."""
    id: int
    #: Ein Wert aus ``kern.store.MAIL_ANLAESSE``.
    anlass: str
    subject: str
    sent_at: str
    #: ``False`` = der Versand ist gescheitert. Die interessantere Zeile von
    #: beiden — sie erklärt, warum jemand nichts bekommen hat.
    ok: bool
    #: War das Konto an dem Tag in der App? Ausdrücklich KEIN Klick-Nachweis,
    #: siehe ``Store.mails_fuer_konto``.
    besuch_am_tag: bool


class AdminMailSummary(TypedDict):
    """Die Zahlen über der Mail-Liste eines Kontos."""
    gesamt: int
    zeitraum: int
    tage: int
    je_woche: float
    je_anlass: dict[str, int]
    gescheitert: int


class AdminUserEmails(TypedDict):
    """Der Mail-Reiter einer Person: Zusammenfassung plus die letzten Mails."""
    summary: AdminMailSummary
    rows: list[AdminMailRow]


class AdminMailAnlass(TypedDict):
    anlass: str
    mails: int
    konten: int
    gescheitert: int


class AdminMailTag(TypedDict):
    tag: str
    mails: int


class AdminMailRueckkehr(TypedDict):
    anlass: str
    rueckkehr: int


class AdminMailVielempfaenger(TypedDict):
    """Wer die meisten Mails bekommt — sortiert nach Menge im Zeitraum."""
    owner_id: int
    email: str
    display_name: str | None
    delivery_channel: str
    mails: int
    je_woche: float
    letzte: str | None
    haeufigster_anlass: str | None


class AdminMailStats(TypedDict):
    """``/api/admin/stats/emails`` — das Mailaufkommen insgesamt."""
    tage: int
    verschickt: int
    gescheitert: int
    #: Aufrufe über einen Link AUS einer Mail (``mail_returns``) — anonym und
    #: aggregiert, deshalb keine Zuordnung zu den Zeilen darunter.
    rueckkehr: int
    je_anlass: list[AdminMailAnlass]
    je_tag: list[AdminMailTag]
    rueckkehr_je_anlass: list[AdminMailRueckkehr]
    vielempfaenger: list[AdminMailVielempfaenger]


class AdminPlaceCandidateEvidence(TypedDict):
    """Bis zu drei Belegbeschlüsse je Ortskandidat (fester SELECT)."""
    id: int
    title: str | None
    session_date: str | None
    evidence: str | None
    method: str | None
    confidence: float | None


class AdminPlaceCandidate(TypedDict):
    """Ein Ortskandidat aus ``CouncilStore.location_candidates`` — dieselbe
    Zeile liefert auch das PUT auf ``/place-candidates/{location_slug}``.

    Die ersten elf Felder sind die Spalten von ``council_locations``
    (``SELECT l.*``); ein Wächter-Test (``test_api_vertrag``) schlägt an, wenn
    die Tabelle wächst, damit hier nichts still abgeschnitten wird. Darunter
    stehen die Spalten der Prüf-Tabelle (mit ``review_``-Präfix, wo der Name
    sonst kollidierte) und das, was die Abfrage ausrechnet.

    ``status`` ist der aufgelöste Prüfstand (``review_status`` oder
    ``"pending"``), ``aliases`` die geparste JSON-Spalte.
    """
    slug: str
    name: str
    kind: str
    lat: float | None
    lon: float | None
    geojson: str | None
    district: str | None
    place_id: str | None
    # Deutscher Spaltenname aus `council_locations` — der Bestand trägt ihn
    # noch, deshalb steht er hier unverändert (kein stiller Umbenennen-Beifang).
    local_area_id: str | None
    geo_tried: int
    updated_at: str | None
    review_status: str | None
    review_place_id: str | None
    review_name: str | None
    review_kind: str | None
    parent_id: str | None
    aliases: list[str]
    description: str | None
    source_url: str | None
    quiz_enabled: int | None
    canonical_place_id: str | None
    note: str | None
    updated_by: str | None
    reviewed_at: str | None
    decision_count: int
    last_date: str | None
    avg_confidence: float | None
    status: str
    evidence: list[AdminPlaceCandidateEvidence]


class AdminLlmUsageModel(TypedDict):
    """Ein Modell innerhalb eines Features — Aufrufe und Kosten."""
    model: str
    calls: int
    cost: float


class AdminLlmUsageFeature(TypedDict):
    """Kosten und Verbrauch eines Features (``kern.usage.summary``)."""
    feature: str
    calls: int
    prompt_tokens: int
    completion_tokens: int
    cost: float
    models: list[str]
    #: Dieselben Kosten je Modell, teuerstes zuerst — damit ein Feature mit
    #: zwei Modellen (``deep_report`` mit und ohne Recherche Plus) zeigt, was
    #: welches kostet.
    by_model: list[AdminLlmUsageModel]
    first: str | None
    last: str | None


class AdminLlmUsageDay(TypedDict):
    """Ein Tag der 30-Tage-Reihe (``kern.usage.cost_timeseries``) — lückenlos,
    fehlende Tage stehen mit 0 drin."""
    date: str
    cost: float
    calls: int


class AdminLlmUsage(TypedDict):
    """``kern.usage.dashboard`` — festes Literal aus ``summary()`` plus der
    Hochrechnung. Auch der Fehlerzweig von ``summary()`` liefert die ersten
    drei Felder, hier fehlt also nie eines."""
    features: list[AdminLlmUsageFeature]
    total_cost: float
    total_calls: int
    series: list[AdminLlmUsageDay]
    cost_month: float
    projected_month: float
    calls_30d: int
    avg_cost_per_call: float
    budget_monthly: float
    budget_pct: int
    # „ok" < 80 % < „warn" < 100 % ≤ „over" — der Router rechnet die Ampel aus.
    budget_level: Literal["ok", "warn", "over"]


class AdminBenchmarkMetric(TypedDict):
    key: str
    label: str
    #: share (0–1) · count · seconds · ratio · none (Lauf zum Lesen, ohne Zahl)
    unit: str
    higher_is_better: bool


class AdminBenchmarkCases(TypedDict):
    """Eine Falldatei, wie sie HEUTE im Repo liegt (Prüfsumme, Fallzahl)."""
    path: str
    sha256: str | None
    cases: int | None


class AdminBenchmarkRunRow(TypedDict):
    """Kurzform eines Laufs (``kern.benchmarks.run_row``)."""
    id: str
    benchmark: str
    #: repo = ``eval/runs/`` · server = ``data/eval_runs/`` dieses Servers
    origin: str
    started_at: str
    environment: str
    label: str | None
    variant: str | None
    model: str | None
    value: float | None
    hard: int | None
    cases: int | None
    sample: int | None
    cost_usd: float | None
    comparable: bool
    #: Lief mit der heutigen Besetzung (Modelle je Stufe, ohne Variante).
    current: bool
    has_conclusion: bool


class AdminBenchmarkReason(TypedDict):
    """Warum eine Messung überholt ist (``kern.benchmarks.assess``)."""
    #: model · cases · age · variant · not_comparable
    kind: str
    step: NotRequired[str]
    then: NotRequired[str]
    now: NotRequired[str]
    path: NotRequired[str]
    days: NotRequired[int]
    variant: NotRequired[str | None]


class AdminBenchmark(TypedDict):
    """Ein Benchmark samt Status (``kern.benchmarks.overview``)."""
    key: str
    pipeline: str
    also: list[str]
    title: str
    measures: str
    metric: AdminBenchmarkMetric
    secondary: list[AdminBenchmarkMetric]
    steps: list[str]
    cases: list[AdminBenchmarkCases]
    truth: str
    judge: str | None
    runs_on: str
    command: str
    noise: str | None
    hard: str | None
    log: str | None
    #: ok · stale · none
    status: Literal["ok", "stale", "none"]
    reasons: list[AdminBenchmarkReason]
    latest: AdminBenchmarkRunRow | None
    previous: AdminBenchmarkRunRow | None
    runs: list[AdminBenchmarkRunRow]


class AdminPipelineStep(TypedDict):
    key: str
    label: str
    features: list[str]
    #: Das Modell laut Konfiguration dieses Dienstes; None = unbekannt.
    model: str | None
    #: False = Stufe ohne Sprachmodell (Suche, Regeln).
    llm: bool
    calls_30d: int
    cost_30d: float
    #: Wer laut ``llm_usage`` wirklich geantwortet hat, häufigstes zuerst.
    models_30d: list[str]
    benchmarks: list[str]


class AdminPipeline(TypedDict):
    key: str
    title: str
    summary: str
    steps: list[AdminPipelineStep]
    benchmarks: list[str]
    headline: str | None
    status: Literal["ok", "stale", "none"]
    measured_steps: int


class AdminBenchmarkInvalid(TypedDict):
    id: str
    origin: str
    problems: list[str]


class AdminBenchmarks(TypedDict):
    """``GET /api/admin/benchmarks`` — Pipelines, Benchmarks, Läufe in Kurzform."""
    pipelines: list[AdminPipeline]
    benchmarks: list[AdminBenchmark]
    runs_total: int
    invalid: list[AdminBenchmarkInvalid]
    stale_after_days: int
    github: str


class AdminBenchmarkRuns(TypedDict):
    """``GET /api/admin/benchmarks/{key}`` — die Läufe vollständig, neueste zuerst.

    Ein Lauf ist das Format aus ``kern/benchmarks.py::new_run`` (Schema 1) plus
    ``id``, ``origin`` und ``current``. Bewusst ``dict[str, Any]``: Das Format
    darf um Felder wachsen, ohne dass hier still etwas wegfällt.
    """
    key: str
    runs: list[dict[str, Any]]


class AdminBenchmarkFall(TypedDict):
    """One case of a run, normalised by ``kern/benchmark_faelle.py``."""
    id: str
    title: str | None
    score: float | None
    hard: bool
    ms: int | None
    chars: int | None
    text: str | None
    detail: str | None


class AdminBenchmarkFaelle(TypedDict):
    """``GET /api/admin/benchmarks/{key}/cases?run=…`` — the cases of one run.

    ``available`` is false when the raw result is missing, lies on another
    server or holds no per-case records; ``reason`` says which.
    """
    run: str
    available: bool
    reason: str | None
    cases: list[AdminBenchmarkFall]


class AdminSeries(TypedDict):
    total: int
    series: list[int]
    delta: int
    days: list[str]


class AdminCouncilStats(TypedDict):
    sessions: int
    upcoming: int
    agenda_items: int
    committees: int
    decisions: int
    decisions_with_ki: int
    fetched_today: int
    hours_since_fetch: float | None
    last_fetch: str | None
    last_session_import: str | None
    next_session: str | None


class AdminClientShare(TypedDict):
    client: str
    n: int
    #: Nur bei der Nutzung gefüllt (verschiedene Konten); bei der Registrierung
    #: wäre die Zahl mit ``n`` identisch und steht deshalb auf 0.
    users: int


class ElsewhereItem(TypedDict):
    """Eine Vorlage aus einer anderen Stadt, die zu einem Oldenburger Beschluss passt."""
    body_id: str
    body_name: str
    paper_id: str
    name: str
    reference: str | None
    date: str | None
    kind: str
    paper_type_raw: str | None
    web: str | None
    #: Kanonisches Ergebnis; ``none``, wenn die Stadt keins ausweist — bei rund
    #: der Hälfte der Tagesordnungspunkte der Normalfall, kein Fehler.
    outcome: str
    outcome_raw: str | None
    score: float
    summary: str | None
    instrument: str | None
    transfer: str | None
    originator: str | None


class IdeaEvidence(TypedDict):
    """Ein Oldenburger Beleg unter einem Urteil — wo möglich mit Weg dorthin."""
    #: Die Beschluss-Id, wenn ein Beschluss dahintersteht. Dann verlinkt die
    #: Karte intern; sonst bleibt der Beleg eine Zeile ohne Ziel.
    decision_id: int | None
    kvonr: int | None
    title: str
    date: str | None
    outcome: str | None


#: Was die Karte über die Niederschriften einer Stadt sagen kann.
#:
#: **Drei Zustände, nicht zwei.** „Kein Warum" heißt bei Magdeburg etwas
#: anderes als bei Hannover: Dort sind die Protokolle schlicht nicht
#: abrufbar, hier hält die Stadt die Beratungsergebnisse ausdrücklich
#: zurück („vertraulich und daher nicht zur Veröffentlichung im Internet
#: freigegeben", auf 22 von 25 geprüften Punktseiten). Wer beides gleich
#: darstellt, lässt eine bewusste Entscheidung der Stadt wie eine Lücke in
#: unseren Daten aussehen.
PROTOKOLL_QUELLEN = ("available", "none", "withheld")


class IdeaProtocol(TypedDict):
    """Was die Niederschrift der Sitzung zu dieser Vorlage sagt.

    Das „Warum" — der Grund, aus dem der Städtevergleich überhaupt gebaut
    wurde: Dass Magdeburg die Verpackungssteuer-Prüfung eingestellt hat, sagt
    die Karte schon; *warum* der Rat das tat, ist das, was eine Oldenburger
    Fraktion in ihrer eigenen Sitzung braucht.

    **``grounded`` entscheidet, ob überhaupt etwas gezeigt wird.** Steht im
    Abschnitt nur ein Ergebnis und keine Begründung — der häufigere Fall —,
    ist es ``False``, ``why`` bleibt leer, und die Oberfläche zeigt an dieser
    Stelle nichts. Eine erfundene Begründung wäre schlimmer als gar keine.
    """
    #: Worum die Debatte ging. Leer, wenn ohne Aussprache entschieden wurde.
    discussed: str
    #: Was beschlossen wurde, nah am Wortlaut.
    decided: str
    #: Das Abstimmungsergebnis, wie es dasteht („einstimmig", „12 dafür, 8
    #: dagegen"). ``None``, wenn keines im Protokoll steht.
    vote: str | None
    #: Die Begründung, wie sie im Text steht. Leer, wenn keine dasteht.
    why: str
    #: Steht im Abschnitt wirklich eine Begründung?
    grounded: bool
    #: Das Gremium, das getagt hat, und wann — die Herkunftsangabe unter dem
    #: Absatz („aus der Niederschrift des Kulturausschusses vom 18.06.2026").
    organization: str | None
    date: str | None


class IdeaSibling(TypedDict):
    """Eine weitere Vorlage DERSELBEN Stadt zu derselben Idee."""
    paper_id: str
    name: str
    date: str | None


class Idea(TypedDict):
    """Eine fremde IDEE samt Urteil, ob Oldenburg sie schon hat.

    Eine Zeile je Stadt und Idee, nicht je Vorlage: Potsdam hat das
    Konzept für bürgerschaftliches Engagement in der Denkmalpflege
    dreimal beantragt, Münster den Jugendrat zweimal. Gemessen am
    09.09.2026 waren 195 von 262 Einträgen solche Wiederholungen.
    Gezeigt wird die jüngste, die übrigen stehen in ``siblings``.
    """
    paper_id: str
    body_id: str
    body_name: str
    name: str
    date: str | None
    kind: str
    web: str | None
    outcome: str
    field: str | None
    instrument: str | None
    summary: str | None
    transfer: str
    competence: str | None
    originator: str | None
    #: Der Befund aus `council/cities/fit.py`: Hat Oldenburg dieses
    #: Instrument schon? Eine TATSACHENFRAGE. Ob sich ein Antrag lohnt, sagt
    #: hier bewusst niemand mehr — das hängt an Mehrheiten und Haushaltslage,
    #: und das Modell traf es zu 46–58 %, den Status dagegen zu 62–69 %.
    status: str
    #: „3/2": drei Vorlagen dieser Stadt zu dieser Idee, zwei tragen den
    #: Status. Leer, wenn die Idee in keiner Gruppe liegt. Aus
    #: `idea_group_status`; das Urteil je Vorlage bleibt in `reason`.
    votes: str
    reason: str
    confidence: str
    evidence: list[IdeaEvidence]
    #: Was in der Niederschrift dieser Sitzung stand — das „Warum".
    #: ``None``, solange keine Niederschrift vorliegt oder ihr Abschnitt keine
    #: Begründung trägt. Das ist der Regelfall und kein Fehler.
    protocol: IdeaProtocol | None
    #: Warum an DIESER Karte kein „Warum" steht — einer der drei Werte aus
    #: ``PROTOKOLL_QUELLEN``. Ohne ihn sieht Hannovers bewusste
    #: Zurückhaltung aus wie eine Lücke in unseren Daten.
    protocol_source: str
    #: Ab wann Beschlüsse dieser Stadt in den Vergleich gehen
    #: (``BodySpec.compare_since``). ``None`` bei Oldenburg, der Bezugsstadt.
    #: Die Städte tragen verschieden weit zurück — ohne die Angabe liest man
    #: „nur eine Idee" als Aussage über die Stadt statt über das Fenster.
    window_since: str | None
    #: Was die Idee den Rat kosten würde (`council/cities/annotators.py`,
    #: Annotator `effort`): inquiry < review < resolution < decision < budget.
    #: Leer, solange der Wochen-Cron sie noch nicht vergeben hat.
    effort: str
    #: Die weiteren Vorlagen derselben Stadt zu derselben Idee, älteste
    #: zuerst. Leer, wenn die Stadt die Sache nur einmal behandelt hat.
    siblings: list[IdeaSibling]
    #: Wohin DIESE Vorlage die gemeinsame Sache bewegen will: introduce,
    #: expand, restrict, stop, review. Leer, solange der Cron sie nicht
    #: vergeben hat oder die Idee in keiner Gruppe liegt.
    stance: str
    #: Wie viele ANDERE Städte in welche Richtung wollen — „4 Räte führen
    #: ein, 1 stellt die Prüfung ein". Ohne das zählte die Karte eine Stadt
    #: für eine Idee, die sie gerade abgelehnt hat.
    peer_stances: dict[str, int]
    #: Wer sie in Oldenburg TUN müsste, wenn nicht die Stadt selbst — „VWG",
    #: „Eigenbetrieb Gebäudewirtschaft", „Land Niedersachsen". `None`, wenn
    #: die Stadt selbst entscheidet, und das ist der Normalfall.
    addressee: str | None
    #: Was DIESES Konto zum Urteil gesagt hat: „right", „wrong" oder leer.
    #: Der Rückkanal ist der billigste Maßstab, den es gibt — vierhundert
    #: Rückmeldungen von zwei Ratsmitgliedern schlagen vierzig Fälle, die ein
    #: Mensch an einem Tag geurteilt hat.
    feedback: str
    #: In wie vielen ANDEREN Städten dieselbe Idee vorkommt
    #: (`council/cities/clusters.py`). 0 heißt: in keiner — und das ist kein
    #: Makel, sondern eine Aussage über die Idee.
    peers: int


class IdeasResponse(TypedDict):
    field: str
    total: int
    page: int
    per_page: int
    #: Je Status die Zahl der Ideen im Feld — für die Filter-Chips, damit die
    #: Zahl nicht erst durch Blättern sichtbar wird.
    counts: dict[str, int]
    items: list[Idea]


class IdeaSearchResponse(TypedDict):
    """Freie Suche über die Vorlagen anderer Städte."""
    query: str
    total: int
    items: list[Idea]


class IdeaFieldSummary(TypedDict):
    """Ein Themenfeld auf der Übersicht."""
    field: str
    total: int
    missing: int
    partial: int
    present: int
    #: Ideen, die in Oldenburg nicht FEHLEN, sondern gar nicht greifen können,
    #: weil eine Voraussetzung fehlt — keine Stadtbahn, kein Hafen, keine
    #: Stadtbezirksräte. Ohne diese Zahl ergäbe `total` nicht mehr die Summe
    #: der Stufen, und eine Übersicht, deren Zahlen nicht aufgehen, ist
    #: schlimmer als eine ohne.
    not_applicable: int
    #: Ideen dieses Feldes, die in mindestens ZWEI anderen Städten liegen und
    #: Oldenburg fehlen. Danach ist ein Themenfeld interessant — vorher stand
    #: hier die Zahl der „lohnt sich"-Urteile, also eine Modellmeinung.
    multi_city: int
    #: Bewegungen dieses Feldes — Ideen ab zwei anderen Städten, gleich wie
    #: Oldenburg dazu steht. Die Feld-Chips zählen damit, ohne die Liste zu
    #: laden.
    movements: int


class FeedbackAck(TypedDict):
    """Die Bestätigung einer Rückmeldung — mehr braucht die Karte nicht."""
    paper_id: str
    verdict: str


class IdeaLaggingCity(TypedDict):
    """Eine Stadt, deren Bestand deutlich vor dem letzten Abgleich endet."""
    body_id: str
    city: str
    #: Die jüngste Vorlage dieser Stadt (ISO-Datum).
    latest_paper: str


class IdeaBlockedCity(TypedDict):
    """Eine Stadt, die uns bei der letzten Ernte nicht alles herausgab.

    Was schon vorliegt, bleibt auf der Seite — die Zeile sagt nur, warum
    nichts Neues dazukommt.
    """
    body_id: str
    city: str
    #: ``documents_blocked``: Vorlagen kommen, ihre Dokumente nicht.
    #: ``blocked``: Es kommt gar nichts mehr.
    #: ``paused``: Der Wochenlauf holt die Stadt derzeit nicht (in der
    #: Registry abgeschaltet), ohne dass eine Sperre gemessen wäre.
    status: Literal["documents_blocked", "blocked", "paused"]
    #: Seit wann (ISO-Datum) das so ist: bei den geernteten Städten der erste
    #: Lauf mit diesem Befund, bei den abgeschalteten ihr letzter Abgleich.
    since: str
    #: Die jüngste Vorlage dieser Stadt (ISO-Datum), sofern es eine gibt.
    latest_paper: str | None


class IdeaDataStatus(TypedDict):
    """Wie frisch der Bestand ist — „Stand: TT.MM.JJJJ" auf der Seite.

    **Der älteste Abgleich, nicht der jüngste.** Steht über der Seite ein
    Datum, liest man es als „bis dahin ist alles drin"; das stimmt nur für
    das früheste der Städte.
    """
    #: Datum (ISO) des ältesten letzten Abgleichs unter den gezeigten Städten.
    as_of: str | None
    #: Städte, deren jüngste Vorlage mehr als zwei Monate vor ihrem letzten
    #: Abgleich liegt — dort fehlt vermutlich etwas (Wolfsburg endete am
    #: 25.06.2026, abgeglichen am 14.09.2026).
    lagging: list[IdeaLaggingCity]
    #: Städte, deren Server den Abruf bei der letzten Ernte (teils) abwiesen.
    #: Sie stehen NICHT zusätzlich unter ``lagging`` — ihr Grund ist bekannt.
    blocked: list[IdeaBlockedCity]


class IdeaFields(TypedDict):
    fields: list[IdeaFieldSummary]
    data_status: IdeaDataStatus
    #: Die Städte, aus denen Ideen vorliegen, nach Namen sortiert.
    #:
    #: **Sie gehören in die Antwort, nicht in den Einleitungstext.** Der zählte
    #: sie fest auf („Osnabrück, Braunschweig, Münster, Potsdam und
    #: Magdeburg") — und war am 13.09.2026 falsch, sobald Hannover,
    #: Wolfsburg und Hildesheim dazukamen. Eine Aufzählung, die eine Zeile
    #: Prosa ist, veraltet beim nächsten Adapter wieder.
    bodies: list[str]


# ------------------------------------------------------------ Bewegungen
#
# Eine IDEE über Stadtgrenzen (Plan PR 50): dieselbe Sache, von mindestens
# zwei anderen Räten beantragt oder beschlossen. Web und App bekommen sie
# fertig geliefert — Städte, Zeitleiste, Urteil über Oldenburg —, damit keiner
# der beiden Clients sie aus Einzelkarten zusammensetzt (zweimal gebaut hieße
# zweimal verschieden falsch).


class MovementCity(TypedDict):
    """Eine Stadt in einer Bewegung: wann sie zuerst dabei war und wie es ausging."""
    body_id: str
    city: str
    first_date: str | None
    members: int
    outcomes: dict[str, int]


class TimelinePoint(TypedDict):
    """Ein Punkt der Zeitleiste — eine Vorlage."""
    paper_id: str
    body_id: str
    city: str
    date: str | None
    #: Kanonisches Ergebnis; ``none``, wenn die Stadt keins ausweist.
    outcome: str
    kind: str
    #: Kurztitel (Instrument, sonst Titel der Vorlage) — für die Ablese-Zeile
    #: der Zeitleiste. Leer bei Beständen, die vor 23.09.2026 gebaut wurden.
    title: str


class TimeAxis(TypedDict):
    """EINE Zeitachse für alle Bewegungen, vom Server bestimmt.

    Vom Jahresanfang der frühesten bis zum Jahresende der spätesten Vorlage
    im GANZEN Bestand — nicht der Seite: Sonst verschöbe sich die Achse beim
    Blättern, und derselbe Punkt stünde woanders. Web und App zeichnen damit
    dieselbe Achse, ohne sie je selbst auszurechnen.
    """
    start: str | None
    end: str | None


class OldenburgVerdict(TypedDict):
    """Hat Oldenburg diese Idee schon? — EIN Urteil je Idee (``idea_fit``).

    ``evidence`` stützt den Status; ``related`` ist Lesestoff und belegt
    nichts. Die Trennung ist der Grund für das Urteil je Idee: Im Entwurf
    stand beides unter „Belege" und las sich wie eine Begründung für
    „vorhanden".
    """
    status: str
    #: Ein Satz über die Lage in Oldenburg, als Auskunft formuliert.
    situation: str
    confidence: str
    evidence: list[IdeaEvidence]
    related: list[IdeaEvidence]


class Movement(TypedDict):
    """Eine Idee, die mehrere andere Räte hatten."""
    cluster_id: int
    #: Die Überschrift (``clusters.idea_label``) — kein Modell, sondern das
    #: geprüfte Gruppen-Label oder das Instrument des typischsten Mitglieds.
    label: str
    field: str | None
    #: Je Stadt, nach erstem Datum. Oldenburg zählt nie mit.
    cities: list[MovementCity]
    members: int
    #: Wie viele Oldenburger Vorlagen dieselbe Idee tragen — ein Hinweis,
    #: kein Urteil (das steht in ``oldenburg``).
    oldenburg_members: int
    first_date: str | None
    last_date: str | None
    outcomes: dict[str, int]
    timeline: list[TimelinePoint]
    #: ``None``, solange die Idee noch nicht beurteilt ist.
    oldenburg: OldenburgVerdict | None


class MovementsResponse(TypedDict):
    items: list[Movement]
    total: int
    page: int
    per_page: int
    axis: TimeAxis
    #: Je Oldenburg-Status die Zahl der Bewegungen unter den übrigen Filtern,
    #: für die Filter-Chips; ``unjudged`` zählt die noch unbeurteilten.
    counts: dict[str, int]
    #: Je Themenfeld die Zahl der Bewegungen unter den übrigen Filtern (Stand
    #: und Suche), für die Feld-Chips. Ein Feld ohne Treffer fehlt.
    field_counts: dict[str, int]


class MovementDocument(TypedDict):
    """Eine Vorlage einer Bewegung, für die Ideen-Seite."""
    paper_id: str
    body_id: str
    city: str
    name: str
    date: str | None
    kind: str
    web: str | None
    outcome: str
    originator: str | None
    instrument: str | None
    summary: str | None
    #: Das „Warum" aus der Niederschrift, nur wenn dort eine Begründung steht.
    protocol: IdeaProtocol | None
    #: ``available`` / ``none`` / ``withheld`` — warum hier kein „Warum" steht.
    protocol_source: str


class MovementSimilar(TypedDict):
    """Eine andere Bewegung desselben Themenfelds."""
    cluster_id: int
    label: str
    cities: int
    members: int


class MovementDetail(TypedDict):
    """Eine Bewegung mit allen Vorlagen — die Ideen-Seite."""
    movement: Movement
    axis: TimeAxis
    documents: list[MovementDocument]
    #: Oldenburgs eigene Vorlagen in derselben Gruppe, aufgelöst wie Belege.
    oldenburg_documents: list[IdeaEvidence]
    similar: list[MovementSimilar]
    #: Wie frisch der Bestand der Städte DIESER Idee ist („Stand: …"). Seit
    #: 11/2026 hier statt über die ganze Themenfeld-Übersicht; fehlt bei
    #: älteren Servern.
    data_status: NotRequired[IdeaDataStatus]


class ElsewhereResponse(TypedDict):
    decision_id: int
    items: list[ElsewhereItem]
    #: Die Städte, aus denen Treffer stammen — für die Zeile „aus X und Y".
    bodies: list[str]


class CityStats(TypedDict):
    """Kennzahlen einer Stadt im Städte-Speicher (Admin-Statistik)."""
    id: str
    name: str
    state: str
    ris_vendor: str
    license: str | None
    last_fetched: str | None
    papers: int
    papers_with_text: int
    meetings: int
    agenda_items: int
    agenda_items_with_outcome: int
    annotations: int


class AdminGrowth(TypedDict):
    users: AdminSeries
    topics: AdminSeries
    wau: list[int]
    wau_days: list[str]
    council: AdminCouncilStats
    #: Zugriffe je Client, letzte 30 Tage — „App oder Web?". ``users`` zählt
    #: jedes Konto genau einmal, unter seinem meistgenutzten Client.
    clients: list[AdminClientShare]
    #: Wie viele Konten in dem Zeitraum MEHRERE Clients benutzt haben. Die Zahl
    #: gehört dazu: Ohne sie liest sich die Aufteilung so, als benutzte jede:r
    #: genau eins.
    clients_both: int
    #: Womit die vorhandenen Konten angelegt wurden (gesamter Bestand).
    signup_clients: list[AdminClientShare]


class AdminKohortenStufe(TypedDict):
    """Eine Stufe des Trichters.

    ``n`` ist die Zahl der Konten, die diese Stufe erreicht haben; ``eligible``
    die Zahl derer, die sie überhaupt schon erreichen KONNTEN. Bei den
    zeitlichen Stufen („noch da nach 30 Tagen") sind das zwei verschiedene
    Zahlen, und wer sie verwechselt, liest jede frische Kohorte als Totalausfall.
    """
    key: str
    label: str
    n: int
    eligible: int
    #: Tage, die vergehen müssen, damit die Stufe erreichbar ist — oder ``None``.
    window_days: int | None


class AdminKohorte(TypedDict):
    #: Montag der Registrierungswoche (ISO-Datum).
    week: str
    n: int
    stages: list[AdminKohortenStufe]


class AdminKennzahlen(TypedDict):
    """Die vier Zahlen, an denen sich Maßnahmen messen lassen sollen.

    Alle ``None``, solange die Grundgesamtheit leer ist — eine Quote aus null
    Konten ist keine 0 %, sondern keine Aussage.
    """
    haken_quote: float | None
    tag2: float | None
    tag7: float | None
    tag30: float | None
    #: Anteil Antworten ohne Quelle; heute nur aus gespeicherten Gesprächen.
    sackgassen_quote: float | None
    #: Median der Fragen je aktivem Konto, letzte 7 Tage.
    fragen_median: float | None


class AdminKohortenBasis(TypedDict):
    """Zähler und Nenner hinter den Quoten — „43 %" allein sagt nicht, ob es
    3 von 7 oder 43 von 100 sind."""
    haken: tuple[int, int]
    tag2: tuple[int, int]
    tag7: tuple[int, int]
    tag30: tuple[int, int]
    sackgassen: tuple[int, int]
    #: Wie viele Konten der Vorzeitraum hatte — die Grundlage der Veränderung.
    vorher_n: int


class AdminKohorten(TypedDict):
    weeks: int
    #: Wie viele Konten als Betreiber-/Testkonten aus der Statistik fielen.
    excluded: int
    cohorts: list[AdminKohorte]
    total: list[AdminKohortenStufe]
    kennzahlen: AdminKennzahlen
    #: Dieselben Kennzahlen für die Spanne davor — daraus zeigt die Oberfläche
    #: die Veränderung. Ein Stand allein sagt nicht, ob etwas gewirkt hat.
    previous: AdminKennzahlen
    basis: AdminKohortenBasis


class AdminAnmeldeTag(TypedDict):
    day: str
    #: Konten, die an diesem Tag angelegt wurden.
    created: int
    #: Davon mit bestätigter Adresse — der Stand HEUTE, nicht der an dem Tag.
    verified: int
    #: Abgewiesene Registrierungsversuche an diesem Tag (alle Gründe).
    rejected: int


class AdminAbweisung(TypedDict):
    #: Ein Wert aus ``kern.store.SIGNUP_REJECTION_REASONS``.
    reason: str
    n: int


class AdminAnmeldungen(TypedDict):
    """Was bei der Registrierung ankam — und was abprallte.

    Beide Seiten in einem Bild. Die Zahl der neuen Konten allein sagt nicht,
    ob gerade jemand anklopft und an der Bremse oder am Wegwerf-Riegel
    hängenbleibt; bis 09/2026 war genau das unsichtbar.

    Nichts hier ist einer Person zuzuordnen: Die Abweisungen tragen weder
    Adresse noch Domain noch Netzadresse, nur Tag, Grund und Anzahl.
    """
    days: int
    created: int
    verified: int
    rejected: int
    series: list[AdminAnmeldeTag]
    reasons: list[AdminAbweisung]


class AdminSeitenTag(TypedDict):
    day: str
    n: int
    sessions: int


class AdminSeite(TypedDict):
    #: Ein Muster aus ``kern.seitenaufrufe.ROUTEN`` — nie ein roher Pfad.
    route: str
    n: int
    sessions: int


class AdminSeitenClient(TypedDict):
    client: str
    n: int


class AdminSeitenaufrufe(TypedDict):
    """Anonyme Seitenaufrufe. Keine Zahl hier lässt sich einer Person zuordnen.

    ``sessions`` ist der erste Aufruf je Browser-Tab und damit so nah an
    „Besuche", wie man ohne Wiedererkennung kommt — bewusst nicht „Besucher".
    """
    days: int
    total: int
    sessions: int
    #: Aufrufe ohne Anmeldung — die Gruppe, die vorher gar nicht sichtbar war.
    anonymous: int
    #: Visits without account and referrer that opened exactly one page —
    #: probably automatic. NOT part of the figures above and the series; the
    #: list of pages still contains them (no page is known per visit).
    single_page_direct: int
    #: Dieselbe Spanne unmittelbar davor — für die Veränderung.
    previous_total: int
    previous_sessions: int
    series: list[AdminSeitenTag]
    pages: list[AdminSeite]
    clients: list[AdminSeitenClient]


class AdminHerkunftQuelle(TypedDict):
    source: str
    label: str
    n: int


class AdminBotSeite(TypedDict):
    page: str
    label: str
    n: int


class AdminBot(TypedDict):
    bot: str
    label: str
    #: search | ai_search | ai_user | training | preview | seo | other
    group: str
    group_label: str
    n: int
    last_day: str
    pages: list[AdminBotSeite]


class AdminBotTag(TypedDict):
    day: str
    n: int
    #: Of these, requests by AI search and AI agents.
    ai: int


class AdminBrowserAnteil(TypedDict):
    label: str
    n: int


class AdminNetz(TypedDict):
    #: Operator from the public list; ``None`` for the small ones together.
    network: str | None
    #: datacenter | other | unknown
    kind: str
    kind_label: str
    n: int
    browsers: list[AdminBrowserAnteil]


class AdminNetze(TypedDict):
    """Networks of visits without account and referrer (``visit_networks``)."""
    #: First day in the span with a count, ``None`` before that.
    since: str | None
    visits: int
    #: Operators below this many visits a day are not named.
    min_visits: int
    networks: list[AdminNetz]


class AdminHerkunft(TypedDict):
    """Where visits come from and which crawlers read the site — categories
    only (``kern/traffic.py``); no host, no user agent, no account."""
    days: int
    #: Visits (first page of a tab) with a known source, without the next field.
    visits: int
    #: Visits of one page without account and referrer — probably automatic.
    single_page_direct: int
    networks: AdminNetze
    sources: list[AdminHerkunftQuelle]
    bot_requests: int
    bots: list[AdminBot]
    bot_series: list[AdminBotTag]


class AdminRolloutArea(TypedDict):
    """Freischaltungsstand eines Produktbereichs auf dieser Instanz."""
    key: str
    label: str
    flag: str | None
    state: Literal["live", "dev_only", "internal"]
    state_label: str
    note: str


class AdminRolloutStatus(TypedDict):
    """Welcher Stand (Prod/Dev) läuft — damit 0 Nutzung unveröffentlichter
    Bereiche (Notizen, Passkeys, iOS-App) im Admin-Panel klar erklärbar ist."""
    stage: Literal["prod", "dev"]
    active_flags_count: int
    total_flags_count: int
    ios_release: Literal["internal", "public"]
    areas: list[AdminRolloutArea]


class AdminEreignis(TypedDict):
    key: str
    label: str
    n: int
    #: Wie viele verschiedene Konten — eine hohe Zahl aus einem Konto ist
    #: etwas anderes als dieselbe Zahl aus zwanzig.
    users: int
    #: Dieselbe Spanne davor.
    previous: int
    #: Zugehöriger Feature-Schalter, falls diese Handlung hinter einem liegt.
    feature_flag: NotRequired[str | None]
    #: Ist dieser Schalter auf dieser Instanz aktiv?
    feature_active: NotRequired[bool]


class AdminEreignisse(TypedDict):
    days: int
    events: list[AdminEreignis]
    #: Anteil der Fragen, die aus einem Vorschlags-Chip kamen.
    chip_share: float | None
    #: Anteil der Antworten ohne eine einzige Quelle.
    empty_share: float | None
    previous_chip_share: float | None
    previous_empty_share: float | None
    #: Freischaltungsstand unveröffentlichter/schaltergesteuerter Bereiche.
    rollout: NotRequired[AdminRolloutStatus]


class AdminWirkungSchritt(TypedDict):
    """Ein Schritt eines Trichters, in Konten gezählt."""
    key: str
    label: str
    n: int
    users: int
    #: Anteil am ersten Schritt (Konten); beim ersten Schritt selbst null.
    share: float | None
    previous_users: int
    previous_share: float | None


class AdminWirkungTrichter(TypedDict):
    title: str
    steps: list[AdminWirkungSchritt]


class AdminWirkungKennzahl(TypedDict):
    """Eine Ergebniszahl: Wert, Vergleich, Zähler und Nenner. ``value`` ist
    null, wenn es keine Grundlage gibt — nie 0 %."""
    key: str
    label: str
    hint: str
    value: float | None
    previous: float | None
    base: list[int] | None
    is_share: bool
    lower_is_better: bool


class AdminWirkungMessung(TypedDict):
    """Eine laufende Messung aus ``kern/wirkung.py`` samt ihrer Zahlen."""
    key: str
    title: str
    question: str
    target: str
    review_on: str
    due: bool
    #: Erster Tag, an dem eines der Trichter-Ereignisse gezählt wurde.
    live_since: str | None
    reviews: list[str]
    funnels: list[AdminWirkungTrichter]
    results: list[AdminWirkungKennzahl]


class AdminWirkung(TypedDict):
    days: int
    #: Wie viele Betreiber- und Testkonten herausgerechnet sind.
    excluded: int
    measurements: list[AdminWirkungMessung]


class AdminLottiTrichter(TypedDict):
    """Von „war da" bis „speichert" — die vier Stufen der Annahme."""
    active: int
    opened: int
    asked: int
    saving: int


class AdminLottiAufrufe(TypedDict):
    with_model: int
    without_model: int
    handed_over: int
    #: Davon ohne Zutun der Person — seit 22.09.2026 geht Lotti bei einer
    #: Archivfrage von selbst ins Archiv, statt einen Knopf hinzustellen.
    handed_over_auto: int
    opened: int


class AdminLottiTag(TypedDict):
    day: str
    client: str
    n: int


class AdminLottiZeile(TypedDict):
    key: str
    n: int


class AdminLottiFrage(TypedDict):
    question: str
    n: int


class AdminLottiDaumen(TypedDict):
    up: int
    down: int
    reasons: list[str]


class AdminLottiAnstupser(TypedDict):
    shown: int
    accepted: int
    dismissed: int


class AdminLottiPruefSeite(TypedDict):
    route: str
    checked: int
    poor: int


class AdminLottiSelbstpruefung(TypedDict):
    """Lottis Selbstprüfung (``council/self_check.py``), eine stille Stichprobe —
    nur Zahlen, keine Fragen."""
    checked: int
    #: Beanstandet — von Stufe 1 (ohne Modell) oder vom Prüfer.
    poor: int
    #: Der Prüfer antwortete nicht oder unlesbar.
    unknown: int
    #: Davon von Stufe 1, ohne Prüfer-Aufruf.
    by_rules: int
    cost_usd: float
    p50_ms: int | None
    pages: list[AdminLottiPruefSeite]
    reasons: list[AdminLottiZeile]


class AdminLotti(TypedDict):
    """Was der Reiter „Lotti" im Admin-Panel zeigt.

    Die Fragen stammen **nur aus gespeicherten Gesprächen**, also von Konten
    mit Einwilligung — ein Ausschnitt, und die Oberfläche sagt das auch.
    """
    days: int
    funnel: AdminLottiTrichter
    calls: AdminLottiAufrufe
    timeline: list[AdminLottiTag]
    pages: list[AdminLottiZeile]
    elements: list[AdminLottiZeile]
    questions: list[AdminLottiFrage]
    feedback: AdminLottiDaumen
    self_check: AdminLottiSelbstpruefung
    nudge: AdminLottiAnstupser


class AdminFreigabeQuelle(TypedDict):
    id: int | None
    title: str | None
    session_date: str | None
    committee: str | None
    outcome: str | None


class AdminFreigabe(TypedDict):
    """Die Antwort, die jemand beim Daumen runter ausdrücklich freigegeben hat."""
    answer: str
    sources: list[AdminFreigabeQuelle]


class AdminDaumenRunter(TypedDict):
    """Ein Daumen runter aus „Frag den Rat“ — ohne Konto, wie die Sackgassen."""
    created: str
    question: str
    answer_excerpt: str | None
    reason: str | None
    #: wrong | incomplete | outdated | off_topic — oder None (vor 10/2026, oder keiner gewählt)
    reason_kind: str | None
    #: Nur mit Einwilligung beim Absenden.
    shared: AdminFreigabe | None


class AdminSackgasse(TypedDict):
    """Eine Frage, die keine Quelle gefunden hat.

    Ohne Konto und ohne Gesprächs-id: Für „woran ist es gescheitert?" ist
    beides ohne Belang, und eine Liste mit Kennung neben der Frage wäre ein
    Leseprotokoll.
    """
    question: str
    answer: str
    created: str


class AdminQuizArea(TypedDict):
    area_type: str
    area_key: str
    n: int


class AdminQuizStats(TypedDict):
    questions_active: int
    avg_accuracy: float | None
    reported: int
    weak_categories: list[AdminQuizArea]


class AdminJobRun(TypedDict):
    started_at: str
    status: str
    duration_s: float | None
    max_rss_mb: NotRequired[float | None]
    cpu_s: NotRequired[float | None]


class AdminJobStep(TypedDict):
    """Ein Unterschritt eines Sammel-Jobs (heute nur ``weekly_enrich``).

    Sie stehen hier als eigenes Feld und nicht als weiterer Eintrag in
    ``last["stats"]``: Das Panel rendert die Kennzahlen als Chips mit einer
    Zahl darin — eine Liste darunter ergäbe „[object Object]".
    """
    name: str
    script: str
    #: ``warn`` ist ein Fehlschlag, der bewusst niemanden weckt — ein Schritt,
    #: der an einem fremden Dienst hängt, darf ein paarmal in Folge fallen,
    #: bevor er den ganzen Lauf rot macht (``scripts/weekly_enrich.NACHSICHTIG``).
    status: Literal["ok", "warn", "error"]
    duration_s: float | None


class AdminFehlerTag(TypedDict):
    tag: str
    n: int


class AdminRequestFehler(TypedDict):
    """Eine FEHLERART im Web-Backend, nicht ein einzelnes Vorkommen.

    Gleiche Fehler fallen über ihren Fingerabdruck zusammen (``kern/fehler.py``);
    ``count`` sagt, wie oft. Was hier NICHT steht — Anfragekörper, Kopfzeilen,
    roher Pfad, Variablenwerte —, steht dort begründet.
    """
    id: int
    exc_type: str
    message: str | None
    route: str
    method: str
    trace: str | None
    first_seen: str
    last_seen: str
    count: int
    resolved_at: str | None
    #: ``server`` (unbehandelte Ausnahme im Backend) oder ``browser``.
    quelle: str
    #: Tagesverlauf, älteste zuerst — für die Grafik im Panel. Als LISTE und
    #: nicht als Objekt: Die Grafik braucht eine Reihenfolge, ein JSON-Objekt
    #: hat keine.
    daily: list[AdminFehlerTag]


class AdminJob(TypedDict):
    """``state`` ist eine geschlossene Menge — der Router rechnet sie aus, sie
    kommt nicht aus der Datenbank, deshalb ist die Verengung hier sicher.
    ``last`` dagegen ist eine ``SELECT *``-Zeile aus ``job_runs`` und bleibt
    offen; das Frontend darf sie enger sehen als der Vertrag."""
    key: str
    label: str
    description: str
    schedule: str
    state: Literal["ok", "stale", "error", "unknown", "pausiert"]
    age_h: float | None
    last: dict[str, Any] | None
    history: list[AdminJobRun]
    #: Die Unterschritte des letzten Laufs, leer bei Jobs ohne welche. Aus
    #: ``last["stats"]`` herausgelöst, damit die Chip-Zeile Zahlen behält.
    steps: list[AdminJobStep]


class AdminFeedbackList(TypedDict):
    items: list[AdminFeedbackRow]
    unread: int


class AdminUnread(TypedDict):
    total: int


class AdminUeberblickZeile(TypedDict):
    """One figure of the weekly comparison."""
    key: str
    label: str
    #: ``count`` or ``usd``.
    unit: str
    #: Which direction is good: ``up``, ``down`` or ``none``.
    good: str
    #: One value per week, oldest first; the last one is this week.
    values: list[float]
    current: float
    previous: float
    #: ``current − previous`` — absolute, because a percentage of 2 → 4 new
    #: accounts would read "+100 %".
    change: float
    #: Mean of the four weeks before this one.
    mean4: float


class AdminUeberblickBefund(TypedDict):
    """Something a rule flagged. ``view`` is the admin view that shows it."""
    key: str
    value: str
    title: str
    detail: str
    view: str
    #: Only for a jump in visits: the page pattern most of them landed on.
    route: str | None
    route_count: int | None


class AdminUeberblickOffen(TypedDict):
    key: str
    count: int
    title: str
    view: str


class AdminUeberblick(TypedDict):
    """The admin overview (``app/ueberblick.py``): findings, open items, the
    week against the weeks before, and the checks that found nothing."""
    #: Last day of each seven-day window, oldest first; the last is today.
    week_ends: list[str]
    rows: list[AdminUeberblickZeile]
    #: Visits without an account in the last seven days (first page of a tab),
    #: without those of the next field.
    guest_visits: int
    #: Visits with exactly one page and no referrer, probably automatic. ``None`` until the
    #: first day this is counted (``visit_depth``).
    single_page_direct: int | None
    findings: list[AdminUeberblickBefund]
    open_items: list[AdminUeberblickOffen]
    quiet: list[str]


class AdminZaehler(TypedDict):
    """A labelled count — a source group, a function, a crawler."""
    key: str
    label: str
    n: int


class AdminNutzungSchritt(TypedDict):
    """A step of new accounts: ``n`` of the ``eligible`` accounts that were
    old enough to reach it."""
    key: str
    label: str
    n: int
    eligible: int


class AdminNutzungStufen(TypedDict):
    regular: int
    occasional: int
    inactive: int


class AdminNutzungGruppe(TypedDict):
    """``mandate``: accounts with the permission ``mandate``; ``citizens``: all others."""
    key: str
    label: str
    accounts: int
    active: int
    regular: int


class AdminNutzungFunktion(TypedDict):
    key: str
    label: str
    accounts: int


class AdminNutzungAnlass(TypedDict):
    #: Key as in ``mail_log.anlass``; the frontend names it (``anlassLabel``).
    reason: str
    mails: int
    accounts: int


class AdminNutzungKiDienst(TypedDict):
    label: str
    #: Visits that came through a link in the service's answer.
    visits: int
    #: Requests of the service's agent fetching on behalf of one person.
    fetches: int


class AdminNutzungSeite(TypedDict):
    route: str
    views: int
    guest_views: int


class AdminThemenseite(TypedDict):
    """One topic page, counted only without an account (``topic_page_visits``)."""
    slug: str
    title: str
    #: Views from outside: search engine, AI service, link, directly.
    visits: int
    #: The same over the span before; ``None`` until all of it was counted.
    previous: int | None
    #: Views from another page of Ratslotse.
    internal: int
    #: Of ``visits``: a second page was opened, the registration page was opened.
    continued: int
    signup: int
    sources: list[AdminZaehler]


class AdminThemenseiten(TypedDict):
    """``pages``: every curated topic page, also the ones nobody opened.
    ``other``: the topics without one that were opened most, the candidates
    for the next page."""
    days: int
    #: First day anything was counted, ``None`` before that.
    since: str | None
    visits: int
    sources: list[AdminZaehler]
    pages: list[AdminThemenseite]
    other: list[AdminThemenseite]
    other_topics: int
    other_visits: int


class AdminNutzung(TypedDict):
    """``GET /api/admin/usage`` (``app/bereiche.py::nutzung``). Account figures
    without operator and test accounts; page views and visits carry no
    account. Everything but the weekly series and the steps of new accounts
    covers ``days``."""
    days: int
    accounts: int
    week_ends: list[str]
    active_per_week: list[int]
    cohort_weeks: int
    new_accounts: int
    steps: list[AdminNutzungSchritt]
    levels: AdminNutzungStufen
    regular_from_days: int
    groups: list[AdminNutzungGruppe]
    functions: list[AdminNutzungFunktion]
    mails: int
    mails_failed: int
    mail_reasons: list[AdminNutzungAnlass]
    visits: int
    page_views: int
    sources: list[AdminZaehler]
    ai_services: list[AdminNutzungKiDienst]
    topic_pages: AdminThemenseiten
    pages: list[AdminNutzungSeite]


class AdminQualitaetPipeline(TypedDict):
    key: str
    title: str


class AdminQualitaetSackgasse(TypedDict):
    question: str
    created: str


class AdminQualitaetMessung(TypedDict):
    """A measurement from ``kern/wirkung.py`` with its first result."""
    key: str
    title: str
    review_on: str | None
    due: bool
    label: str | None
    value: float | None
    #: Numerator and denominator of a share.
    base: list[int] | None
    is_share: bool


class AdminQualitaet(TypedDict):
    """``GET /api/admin/quality`` (``app/bereiche.py::qualitaet``)."""
    days: int
    questions: int
    accounts_asking: int
    answers_without_source: int
    accounts_without_source: int
    pipelines: int
    pipelines_current: int
    pipelines_stale: int
    pipelines_unmeasured: int
    stale_pipelines: list[AdminQualitaetPipeline]
    dead_ends: int
    dead_ends_latest: list[AdminQualitaetSackgasse]
    measurements: list[AdminQualitaetMessung]
    lotti_questions: int
    lotti_nudge_shown: int
    lotti_nudge_accepted: int
    agent_searches: int
    agent_empty_searches: int
    agent_empty_queries: list[str]
    feedback_unread: int
    feedback_last: str | None


class AdminInhalte(TypedDict):
    """``GET /api/admin/content``: what waits for review, and the holdings."""
    place_candidates: int
    quiz_reported: int
    quiz_active: int
    district_reports_open: int
    aliases: int


class AdminBetriebKosten(TypedDict):
    date: str
    cost: float


class AdminBetriebFehler(TypedDict):
    id: int
    exc_type: str
    #: ``server`` or ``browser``.
    source: str
    route: str
    count: int
    last_seen: str


class AdminBetriebCrawler(TypedDict):
    label: str
    n: int


class AdminBetrieb(TypedDict):
    """``GET /api/admin/operations`` (``app/bereiche.py::betrieb``)."""
    generated_at: str
    findings: list[AdminUeberblickBefund]
    quiet: list[str]
    costs: list[AdminBetriebKosten]
    errors_open: int
    errors_recent: list[AdminBetriebFehler]
    #: Open error kinds without an occurrence for ``errors_older_days``.
    errors_older: int
    errors_older_since: str | None
    errors_older_days: int
    crawler_requests: int
    crawlers: list[AdminBetriebCrawler]


class AdminSystemMem(TypedDict):
    mem_total_mb: float | None
    mem_available_mb: float | None
    mem_used_mb: float | None
    mem_cached_mb: float | None
    mem_buffers_mb: float | None
    swap_total_mb: float | None
    swap_used_mb: float | None


class AdminSystemCgroup(TypedDict):
    scope: str | None
    path: str | None
    mem_current_mb: float | None
    mem_max_mb: float | None
    mem_peak_mb: float | None
    swap_current_mb: float | None
    swap_max_mb: float | None
    cpu_throttled_pct: float | None


class AdminSystemDevCgroup(TypedDict):
    name: str
    mem_current_mb: float | None
    mem_max_mb: float | None
    mem_peak_mb: float | None
    swap_current_mb: float | None


class AdminSystemCpu(TypedDict):
    cpu_pct: float | None
    cpu_user_pct: float | None
    cpu_sys_pct: float | None
    iowait_pct: float | None
    steal_pct: float | None


class AdminSystemPsiMetric(TypedDict):
    some_avg10: float | None
    some_avg60: float | None
    full_avg10: float | None
    full_avg60: float | None


class AdminSystemPsi(TypedDict):
    memory: AdminSystemPsiMetric
    cpu: AdminSystemPsiMetric
    io: AdminSystemPsiMetric


class AdminSystemDisk(TypedDict):
    disk_total_gb: float | None
    disk_used_gb: float | None
    disk_free_pct: float | None


class AdminSystemDbFile(TypedDict):
    name: str
    size_mb: float
    wal_mb: float
    shm_mb: float


class AdminSystemSelf(TypedDict):
    self_rss_mb: float | None
    self_pss_mb: float | None
    self_private_dirty_mb: float | None
    self_swap_mb: float | None
    self_hwm_mb: float | None
    self_open_fds: int | None
    self_threads: int | None
    io_read_mb: float | None
    io_write_mb: float | None


class AdminSystemProcess(TypedDict):
    pid: int
    group: str
    label: str
    rss_mb: float
    pss_mb: float | None
    swap_mb: float | None
    cpu_pct: float | None
    threads: int


class AdminSystemProcesses(TypedDict):
    api_rss_mb: float
    api_pss_mb: float | None
    api_count: int
    frontend_rss_mb: float
    frontend_count: int
    cron_rss_mb: float
    cron_count: int
    dev_rss_mb: float
    dev_count: int
    proxy_rss_mb: float
    other_rss_mb: float
    active_crons: list[str]
    top_processes: list[AdminSystemProcess]


class AdminSystemMatrix(TypedDict):
    name: str
    loaded: bool
    mmap: bool
    rows: int
    vectors_mb: float
    texts_mb: float
    ids_mb: float


class AdminSystemCacheBucket(TypedDict):
    name: str
    entries: int


class AdminSystemApiInternals(TypedDict):
    color: str
    uptime_s: float
    embed_model_loaded: bool
    embed_model_name: str | None
    rerank_model_loaded: bool
    rerank_model_name: str | None
    emb_vectors_mb: float
    emb_texts_mb: float
    emb_ids_mb: float
    unaccounted_native_mb: float | None
    matrices: list[AdminSystemMatrix]
    caches: list[AdminSystemCacheBucket]
    caches_entries: int
    response_cache_watchers: int
    deep_jobs_running: int
    inflight_current: int
    sse_current: int
    gc_counts: list[int]
    allocated_blocks: int | None


class AdminSystemLive(TypedDict):
    ts: str
    host: str
    platform: str
    cpu_count: int
    load_1m: float | None
    load_5m: float | None
    load_15m: float | None
    mem: AdminSystemMem
    cgroup: AdminSystemCgroup
    dev_cgroup: AdminSystemDevCgroup | None
    cpu: AdminSystemCpu
    psi: AdminSystemPsi
    disk: AdminSystemDisk
    databases: list[AdminSystemDbFile]
    self: AdminSystemSelf
    processes: AdminSystemProcesses
    api_internals: AdminSystemApiInternals


class AdminSystemSummary(TypedDict):
    sample_count: int
    peak_mem_used_mb: float | None
    peak_swap_used_mb: float | None
    peak_cgroup_mem_mb: float | None
    peak_api_rss_mb: float | None
    peak_frontend_rss_mb: float | None
    peak_cron_rss_mb: float | None
    peak_dev_rss_mb: float | None
    peak_cpu_pct: float | None
    avg_cpu_pct: float | None
    peak_load_1m: float | None
    peak_psi_mem_full: float | None
    peak_psi_io_some: float | None
    max_api_count: int | None
    total_requests: int


class AdminSystemPoint(TypedDict):
    ts: str
    mem_used_mb: float | None
    mem_total_mb: float | None
    swap_used_mb: float | None
    cgroup_mem_mb: float | None
    cgroup_mem_max_mb: float | None
    cpu_pct: float | None
    iowait_pct: float | None
    steal_pct: float | None
    load_1m: float | None
    psi_mem_some: float | None
    psi_mem_full: float | None
    psi_cpu_some: float | None
    psi_io_some: float | None
    api_rss_mb: float | None
    api_pss_mb: float | None
    api_count: int | None
    frontend_rss_mb: float | None
    cron_rss_mb: float | None
    cron_count: int | None
    active_crons: list[str]
    dev_rss_mb: float | None
    self_rss_mb: float | None
    self_pss_mb: float | None
    self_private_dirty_mb: float | None
    self_swap_mb: float | None
    emb_vectors_mb: float | None
    emb_texts_mb: float | None
    inflight_peak: int | None
    sse_peak: int | None
    req_count: int
    req_p95_ms: float | None
    io_read_mb: float | None
    io_write_mb: float | None


class AdminSystemPeak(TypedDict):
    kind: str
    ts: str
    value: float
    mem_used_mb: float | None
    cgroup_mem_mb: float | None
    swap_used_mb: float | None
    cpu_pct: float | None
    load_1m: float | None
    api_count: int | None
    inflight_peak: int | None
    active_crons: list[str]
    top_process: str | None


class AdminSystemRoute(TypedDict):
    method: str
    route: str
    count: int
    status_2xx: int
    status_4xx: int
    status_5xx: int
    avg_ms: float
    p50_ms: float | None
    p95_ms: float | None
    max_ms: float
    sum_ms: float
    avg_cpu_ms: float | None
    avg_bytes_out: int


class AdminSystemSlowRequest(TypedDict):
    ts: str
    method: str
    route: str
    status: int
    duration_ms: float
    ttfb_ms: float | None
    cpu_ms: float | None
    rss_mb: float | None
    rss_delta_mb: float | None
    is_stream: bool


class AdminSystemCronResource(TypedDict):
    job: str
    runs: int
    errors: int
    avg_duration_s: float | None
    max_duration_s: float | None
    avg_cpu_s: float | None
    max_cpu_s: float | None
    max_rss_mb: float | None
    last_started_at: str


class AdminSystem(TypedDict):
    """``GET /api/admin/system`` — Live-Zustand plus gespeicherte Ressourcen-Zeitreihe."""
    hours: int
    live: AdminSystemLive
    summary: AdminSystemSummary
    points: list[AdminSystemPoint]
    ram_peaks: list[AdminSystemPeak]
    cpu_peaks: list[AdminSystemPeak]
    routes: list[AdminSystemRoute]
    slow_requests: list[AdminSystemSlowRequest]
    cron_resources: list[AdminSystemCronResource]


class AdminFehlerAbgelegt(TypedDict):
    resolved: int


class AdminFeedbackRead(TypedDict):
    ok: bool
    unread: int


class AdminFeedbackNotified(TypedDict):
    """Antwort auf „Bescheid geben" — inklusive der Adresse, an die es ging.

    Die Oberfläche sagt danach nicht „gesendet", sondern *wohin* gesendet
    wurde. Bei einer Mail an eine fremde Person ist das der Unterschied
    zwischen einer Bestätigung und einer Behauptung.
    """
    ok: bool
    recipient: str
    notified_at: str
    unread: int


class AdminUserRow(TypedDict):
    id: int
    email: str
    #: Der selbst gewählte Name. Stand bis 09/2026 nicht in dieser Antwort —
    #: das Panel zeigte und durchsuchte nur die Adresse, obwohl 18 von 23
    #: Konten einen Namen trugen. Optional bleibt er wegen des Alt-Bestands.
    display_name: str | None
    #: Die stärkste Rolle (Abkürzung fürs Abzeichen in der Liste).
    role: str
    #: Alle Rollen — die Wahrheit; das Detail bearbeitet diese Liste.
    roles: list[str]
    status: str
    created_at: str | None
    apple_linked: bool
    n_topics: int
    n_subscriptions: int
    n_quiz: int
    n_ki: int
    last_seen: str | None
    #: Unterschiedliche Tage mit mindestens einem Besuch, inklusive App.
    active_days_30: int
    active_days_total: int
    #: Steht die Adresse auf der Wegwerf-Liste (``kern.disposable_email``)?
    #: Live berechnet, nicht gespeichert: Zieht die Liste einen Anbieter nach,
    #: sind auch die Konten markiert, die schon vorher kamen. Solche Konten
    #: bekommen keine Mail und bleiben unbestätigt — freischalten sollte man
    #: sie nicht.
    disposable_email: bool
    #: Womit das Konto angelegt wurde: web | ios | android | app. ``None`` =
    #: vor Einführung der Messung registriert.
    signup_client: str | None
    #: Zugriffe je Client — {"web": 42, "ios": 7}. Leer, solange nichts gemessen
    #: wurde; ``unknown`` steht für die Zeilen aus der Zeit davor.
    clients: dict[str, int]


class AdminKontoAktivitaet(TypedDict):
    """One row of the account matrix (``Store.admin_konten_matrix``)."""
    id: int
    #: Active days as offsets from ``start`` (0 = first day of the window).
    active: list[int]
    minutes: int
    questions: int
    research: int
    search: int
    topics: int
    lotti: int
    #: Tool calls through the agent connection (MCP).
    agent: int
    #: Notifications delivered (mail or push).
    delivered: int
    #: Areas visited, most active days first (labels from ``kern/activity_areas.py``).
    areas: list[str]
    #: The account carries the permission ``mandate``.
    mandate: bool


class AdminKontenMatrix(TypedDict):
    """``GET /api/admin/accounts/activity``: every account over ``days`` days."""
    days: int
    start: str
    end: str
    accounts: list[AdminKontoAktivitaet]


class AdminLimits(TypedDict):
    deep_limit: int | None
    limits_unlocked: bool


class AdminAliasList(TypedDict):
    aliases: list[AdminEntityAlias]


class AdminAliasDeleted(TypedDict):
    ok: bool
    entities: int


class AdminPlaceCandidates(TypedDict):
    candidates: list[AdminPlaceCandidate]
    status: str


# --------------------------------------------------------------------------
# Stadtrat, Haushalt, KI-Frage
#
# Die Hüllen sind aus den Rückgabe-Literalen der Handler abgeleitet, also
# vollständig — kein Feld kann hier unbemerkt herausfallen. Die Werte bleiben
# überwiegend ``Any``: Was drinsteht, kommt aus breiten Store-Abfragen, und
# eine geratene Verengung (etwa ``list[int]`` statt ``Any``) würde Pydantic
# dazu bringen, Werte zu KONVERTIEREN — aus „2026" würde 2026, die Antwort
# änderte sich still. Enger wird hier nur, was belegt ist.
# --------------------------------------------------------------------------


class PlaceParent(TypedDict):
    """Ein Elternort in der Ortsangabe — nur Kennung, Name und Art."""
    id: str
    name: str
    kind: str


class PlaceSource(TypedDict):
    """Ein Beleg des Ortskatalogs (``council/oldenburg_places.json``).

    Vier Schlüssel hat jede der elf Quellen, zwei kommen nur bei manchen vor.
    """
    id: str
    type: str
    title: str
    url: str
    license: NotRequired[str]
    note: NotRequired[str]


class PlaceEntry(TypedDict):
    """Ein Ort des Katalogs (``council.places.public_place``).

    Die ersten zwölf Felder sind die des ``Place``-Dataclass, die drei letzten
    legt die API dazu. Ein Wächter-Test (``test_api_vertrag``) schlägt an, wenn
    das Dataclass wächst — ein hier fehlendes Feld verschwände sonst still.

    ``sources`` bleibt offen: Der Katalog-Eintrag trägt ``note``/``license``,
    die redaktionell geprüfte Quelle nicht.
    """
    id: str
    name: str
    kind: str
    aliases: list[str]
    # Im Katalog (``council/oldenburg_places.json``) heißt der Schlüssel noch
    # ``wahlbereiche``; ``council.places.all_places`` übersetzt beim Laden.
    electoral_districts: list[int]
    parent_ids: list[str]
    description: str | None
    source_ids: list[str]
    filterable: bool
    quiz_enabled: bool
    lat: float | None
    lon: float | None
    kind_label: str
    parents: list[PlaceParent]
    sources: list[PlaceSource]


class PlaceCatalogHead(TypedDict):
    """Der Ortskatalog OHNE seine Orte — Beschriftungen, Typen, Belege.

    Die Stadtteil-Antwort reicht genau diese acht Schlüssel durch (die Orte
    stehen dort als eigene Liste daneben), der volle Katalog erbt sie. Zwei
    Aufzählungen desselben Kopfes liefen auseinander, sobald eine wächst.
    """
    schema_version: int
    id: str
    label: str
    singular: str
    plural: str
    definition: str
    #: Ortstyp → deutsche Beschriftung.
    kinds: dict[str, str]
    sources: list[PlaceSource]


class PlaceCatalog(PlaceCatalogHead):
    """``CouncilStore.public_place_catalog`` — der gemeinsame Ortskatalog für
    Suche, Karten, Quiz und die KI-Funktionen."""
    places: list[PlaceEntry]


class CouncilRecess(TypedDict):
    """Ob gerade Ratspause ist — immer dieselben fünf Felder
    (``council/sitzungspause.py``)."""
    active: bool
    label: str | None
    until: str | None
    #: IMMER ein String, notfalls leer — `sitzungspause()` setzt ihn auf jedem
    #: seiner fünf Rückgabewege. Hier stand `str | None`, und das war nicht
    #: bloß ungenau: Die App deklariert `let note: String` (nicht optional),
    #: und ein `null` ließe `JSONDecoder` werfen — die Pausen-Karte auf „Heute
    #: im Rat" bliebe leer statt falsch. Gefunden am 10.09.2026, nachdem
    #: `scripts/ios_vertrag.py` gelernt hatte, auch `try?`-Aufrufstellen zu
    #: lesen.
    note: str
    next_session_date: str | None


class TodaySession(TypedDict):
    """Eine Sitzung des heutigen Tages im „Heute im Rat"-Briefing."""
    committee: str
    session_time: str
    # Ende des „läuft gerade"-Fensters (``council.live``): die Startzeit der
    # nächsten Sitzung desselben Tages, sonst ein Deckel ab Beginn.
    live_until: str | None
    tops: list[str]
    remaining: int


class BriefingToday(TypedDict):
    state: Literal["heute"]
    # Die Felder der ERSTEN Sitzung des Tages, flach — so lasen ältere
    # App-Installationen das Briefing, bevor es ``sessions`` gab.
    committee: str
    session_time: str
    live_until: str | None
    tops: list[str]
    remaining: int
    n_sessions_today: int
    # Alle Sitzungen des Tages: An Ratstagen tagen drei Gremien nacheinander,
    # und erst mit der ganzen Liste kann die Leiste auf die laufende
    # umschalten. Ohne diese Zeile schnitte die Antwort sie still ab.
    sessions: list[TodaySession]


class BriefingNext(TypedDict):
    state: Literal["naechste"]
    committee: str
    session_date: str
    session_time: str


class BriefingBreak(TypedDict):
    state: Literal["pause"]
    label: str | None
    until: str | None


# Drei Zustände, unterscheidbar an `state` — als echte Union statt einer Form
# mit lauter NotRequired, damit beide Clients erst nach der Prüfung auf die
# jeweiligen Felder kommen.
TodayBriefing = BriefingToday | BriefingNext | BriefingBreak


class BudgetOverview(TypedDict):
    """``/api/council/budget`` — das Datenfundament des Haushalts-Bereichs.

    **Jedes Feld ist ``NotRequired``, und zwar zwingend.** Der Endpunkt baut
    seine Antwort aus einer Bausteinliste und liefert mit ``?felder=…`` nur
    die angeforderten Blöcke (``?felder=years,population`` sind zwei Schlüssel,
    nicht sechsundzwanzig). Ein Pflichtfeld wäre hier an jedem
    zugeschnittenen Aufruf ein 500.

    Die Werte bleiben ``Any``: Was in ihnen steht, kommt aus breiten
    Store-Abfragen, und eine geratene Verengung ließe Pydantic Werte
    KONVERTIEREN (siehe Kopf dieses Abschnitts). Was die einzelnen Blöcke
    bedeuten — und welche Angabe ohne welche nicht gezeigt werden darf —
    steht im Docstring des Handlers (``routers/council.py::haushalt_uebersicht``).
    """
    years: NotRequired[Any]
    taxes: NotRequired[Any]
    tax_capacity: NotRequired[Any]
    fiscal_equalization: NotRequired[Any]
    population: NotRequired[Any]
    income_statement: NotRequired[Any]
    cash_flow_statement: NotRequired[Any]
    income_budget: NotRequired[Any]
    reserves: NotRequired[Any]
    budgeted_years: NotRequired[Any]
    fees: NotRequired[Any]
    fee_rates: NotRequired[Any]
    budget_bylaw: NotRequired[Any]
    budget_bylaw_published: NotRequired[Any]
    business_plans: NotRequired[Any]
    enterprise_accounts: NotRequired[Any]
    variance_reasons: NotRequired[Any]
    audit_report_sources: NotRequired[Any]
    product_years: NotRequired[Any]
    plan_actual_years: NotRequired[Any]
    expense_series: NotRequired[Any]
    indicators: NotRequired[Any]
    supplementary_approvals: NotRequired[Any]
    donations: NotRequired[Any]
    tax_plan: NotRequired[Any]
    tax_rates: NotRequired[Any]
    trade_tax_statistics: NotRequired[Any]
    # Je `herkunft_id` das Dokument samt Fundstelle, Rechenprobe und Stichtag.
    # Die Register-Schlüssel darin (``plan``, ``jahresabschluss`` …) bleiben deutsch.
    provenance: NotRequired[Provenance]


class AgendaChangeAttachment(TypedDict):
    label: str
    url: str


class AgendaChangeLine(TypedDict):
    """Eine Zeile des Tagesordnungs-Diffs (``council.agenda_diff.zeilen``).

    EINE Quelle für das Mail-HTML und die App-Ansicht „Zuletzt geändert".
    Alles unescaped — wer HTML baut, escapet selbst.
    """
    #: ``new`` | ``changed`` | ``moved`` | ``template`` | ``attachments`` |
    #: ``removed`` — die App färbt danach ein.
    art: str
    #: Der fette Kopf inklusive TOP-Nummer.
    label: str
    title: str
    nichtoeffentlich: bool
    #: Die leise Zusatzzeile („vorher: …") oder nichts.
    detail: str | None
    #: The item's number on today's agenda — where the line jumps to. ``None``
    #: when the item is gone, renumbered beyond recognition, or a range.
    top: str | None
    #: Attachments this change added that are still there.
    anlagen: list[AgendaChangeAttachment]


class AgendaChange(TypedDict):
    """Eine Änderung an der Tagesordnung aus der Chronik (``agenda_changes``).
    ``satz`` ist der Satz für die Meldung, ``zeilen`` die Einzelheiten."""
    changed_at: str
    satz: str
    zeilen: list[AgendaChangeLine]


CourseStageKind = Literal["start", "urgent", "content", "section", "motions", "end", "closed", "agenda"]
CourseItemType = Literal["formality", "question_time", "inquiries", "announcement", "motion",
                         "decision", "preliminary", "report", "other"]


class CourseCell(TypedDict):
    """Eine Boje im Kurs. Meist ein Punkt; die Formalien am Anfang teilen sich
    eine („Ö 1–3"), der nichtöffentliche Teil ist eine Schloss-Boje ohne
    Punkte (sein Bereich steht in ``label``)."""
    label: str
    #: „Formalien" an der gemeinsamen Formalien-Boje, sonst ``None``.
    title: str | None
    items: list[str]


class CourseStage(TypedDict):
    """Eine Etappe der Sitzung — ein helles Band im Kurs, ein Band in der Liste.

    ``name`` ist der volle Name, ``name_medium`` und ``name_short`` die
    kürzeren Formen, falls die Etappe im Kurs zu schmal ist (``None``: es gibt
    keine, der Client nimmt die nächstlängere). ``subtitle`` ist die
    Unterzeile des Bands („der Fraktionen, Gruppen …", im Rat der amtliche
    Ausschussname). ``range`` ist „Ö 5 – Ö 10", bei einer Rubrik deren Kopf
    („Ö 11"); ``count`` die Zahl der Tagesordnungspunkte darin.
    """
    kind: CourseStageKind
    name: str
    name_medium: str | None
    name_short: str | None
    subtitle: str | None
    range: str
    count: int
    cells: list[CourseCell]


class CourseStation(TypedDict):
    """Eine Station einer Vorlage auf einer Tagesordnung — „Der Weg dieser
    Vorlage". ``outcome`` aus dem Protokoll, sonst aus dem Zusatz, den das
    Ratsinfo an den Titel hängt; ``None``, solange keins bekannt ist."""
    ksinr: int
    committee: str
    session_date: str
    item_number: str
    outcome: str | None
    #: Only where the matter stood there under another number than this item
    #: („26/0681“ in committee, „26/0681/1“ in the council).
    template_number: NotRequired[str]


class CourseNextStop(TypedDict):
    """Where a matter goes after this session (flag ``sitzung-vorbereitung``).

    With ``ksinr`` and ``item_number`` it stands on that agenda; without, the
    template's own route plans it. ``public`` is false for the administrative
    committee, which meets in private."""
    committee: str
    session_date: str
    public: bool
    ksinr: int | None
    item_number: str | None


class CourseScheduledSession(TypedDict):
    """The committee's next date from the calendar, without an agenda yet."""
    session_date: str
    session_time: str | None
    location: str | None


class CourseLaterAgenda(TypedDict):
    """Wo ein hier vertagter Punkt wieder auf der Tagesordnung steht."""
    ksinr: int
    session_date: str
    item_number: str


class CourseProtocolEstimate(TypedDict):
    """Wann das Protokoll voraussichtlich erscheint (``council/protokoll_erwartung.py``):
    wenige Tage nach der Sitzung, in der es genehmigt wird — der nächsten des
    Gremiums. ``basis`` sagt, ob deren Datum im Kalender steht oder aus
    derselben Jahreszeit früherer Jahre geschätzt ist (dann ungenauer)."""
    earliest: str
    expected: str
    latest: str
    basis: Literal["next_session", "history"]
    approval_date: str


class CourseNextSession(TypedDict):
    """Die nächste Sitzung desselben Gremiums — „Wie es weitergeht"."""
    ksinr: int
    session_date: str
    session_time: str | None
    location: str | None
    has_agenda: bool


class CourseItem(TypedDict):
    """Was Kurs und Karten je Tagesordnungspunkt brauchen.

    ``type_label`` ist die Art in Worten („Entscheidung", „Vorberatung",
    „Antrag" …; ``None`` bei ``other``). ``icon`` ist ein Schlüssel aus
    ``council/course.py::ICONS`` (Plan, Anhang A). ``postponed``: in wie vielen
    früheren Sitzungen DIESES Gremiums der Punkt schon stand und vertagt wurde
    — 0, wo die Zuordnung nicht sicher ist. ``formal_act``: Widmung,
    Einziehung, Umstufung — gleichartige direkt hintereinander teilen sich in
    der Liste eine Karte. ``group``: Nummer der Vorhaben-Überschrift
    („Bauleitplanung Meerweg"), unter der der Punkt steht.
    """
    short_title: str
    type: CourseItemType
    type_label: str | None
    icon: str
    applicant: str | None
    important: bool
    important_reason: str | None
    postponed: int
    formality: bool
    formal_act: bool
    group: str | None
    #: Hat der Punkt eine eigene Seite (`/council/punkt`, Schalter
    #: `punkt-seite`)? Nicht bei Formalien, Fragestunde, Anfragen, Mitteilungen.
    own_page: bool
    #: Alle Stationen der Vorlage (leer ohne Vorlage), älteste zuerst — die
    #: Zahl der früheren ist „Vorgeschichte N Stationen".
    journey: list[CourseStation]
    #: Nur an Punkten, die HIER vertagt wurden und schon wieder anstehen.
    next_on_agenda: CourseLaterAgenda | None
    #: Only behind the flag ``sitzung-vorbereitung`` and only where there are any.
    next_stops: NotRequired[list[CourseNextStop]]
    #: „2 Änderungsanträge · CDU, Volt" — ``None`` ohne Änderungsantrag.
    amendments_label: str | None
    amendment_parties: list[str]
    #: „89.000 € jährlich" — nur, wenn das Dossier einen Betrag belegt.
    cost_label: str | None


class SessionCourse(TypedDict):
    """Der „Kurs der Sitzung" (``docs/plan-sitzungsseite-kurs.md``, Schritt 1).

    ``items`` ist nach Tagesordnungsnummer geschlüsselt und trägt jeden Punkt,
    der in einer Boje steht — nicht die Überschriften und nicht den
    nichtöffentlichen Teil. ``public_count`` und ``closed_count`` zählen alle
    Zeilen der Tagesordnung („17 öffentlich · 5 nichtöffentlich"),
    ``substantive_count`` die inhaltlichen Punkte (ohne Formalien,
    Fragestunde, Anfragen, Mitteilungen — „3 von 9").
    """
    start: str | None
    public_count: int
    closed_count: int
    substantive_count: int
    #: Der Satz zur Sitzung: vor dem Protokoll, was ansteht; danach, was
    #: herauskam. ``None`` ohne inhaltliche Punkte.
    summary: str | None
    #: Wer ihn geschrieben hat: ``model`` (``council/session_summary.py``, je
    #: Sitzung beim Eintreffen von Tagesordnung und Protokoll) oder ``rule``
    #: (gerechnet, ``council/course.py`` — der Rückfall, solange das Modell den
    #: aktuellen Stand noch nicht kennt).
    summary_source: Literal["rule", "model"]
    next_session: CourseNextSession | None
    #: Only behind the flag ``sitzung-vorbereitung`` and only while the next
    #: date stands in the calendar alone (then ``next_session`` is ``None`` or
    #: later).
    next_scheduled: NotRequired[CourseScheduledSession]
    #: Nur solange das Protokoll fehlt, sonst ``None``.
    protocol_estimate: CourseProtocolEstimate | None
    stages: list[CourseStage]
    items: dict[str, CourseItem]


class SessionDetail(SessionRow):
    """Eine Sitzung mit allem, was die Sitzungs-Seite braucht.

    Erbt die Spalten von ``SessionRow`` (das ist die Zeile aus
    ``CouncilStore.get_session``); alles darunter hängt der Router an. Die
    sieben Zusätze stehen an JEDER Antwort — der Handler setzt sie
    unbedingt, auch wenn die Listen leer bleiben.
    """
    #: Found by this number, so it is never ``None`` here (unlike in the lists).
    ksinr: int  # type: ignore[misc]
    agenda_items: list[AgendaItemRow]
    decisions: list[DecisionRow]
    attendance: list[Attendance]
    has_protocol: bool
    # Vorläufige Ergebnisse aus der Videoaufzeichnung — die Brücke, bis das
    # Protokoll kommt.
    video_results: list[VideoResult]
    url: str | None
    agenda_changes: list[AgendaChange]
    #: Live-Stand aus der Übertragung (s. ``SessionRow.live_state``) — hier
    #: auch nach der Sitzung, solange die Zeile steht (``finished``).
    live_state: NotRequired[LiveState]
    #: Etappen und je Punkt Art, Piktogramm, „wichtig", „schon vertagt".
    #: Fehlt ohne Tagesordnung. ``NotRequired``, weil die App im Store das
    #: Feld nicht kennt — zusätzlich, nie anstelle von ``agenda_items``.
    course: NotRequired[SessionCourse]
    #: Fachwörter, die die Seite am Wort erklärt — nur, wenn eine Karte eins trägt.
    terms: NotRequired[list[PageTerm]]


class SessionItemNeighbor(TypedDict):
    """Der Punkt davor oder danach — Zurück und Weiter."""
    item_number: str
    short_title: str
    type_label: str | None


class SessionItemStation(TypedDict):
    """Eine Station der Vorgeschichte eines Punkts. ``current`` ist diese
    Sitzung; ``text`` die Kurzfassung des Beschlusses, wo es einen gibt."""
    ksinr: int
    committee: str
    session_date: str
    item_number: str
    outcome: str | None
    vote: str | None
    decision_id: int | None
    text: str | None
    current: bool
    #: Only where the matter stood there under another number (see ``CourseStation``).
    template_number: NotRequired[str]


class CitedTemplate(TypedDict):
    """An earlier template the text of this one names, with the last session
    that dealt with it and the recorded result."""
    template_number: str
    title: str
    ksinr: int
    committee: str
    session_date: str
    item_number: str
    outcome: str | None
    vote: str | None
    decision_id: int | None


class SessionItemDocument(TypedDict):
    """Eine Unterlage zum Punkt — alles extern im Ratsinfo. Die Felder ab
    ``document_id`` tragen die Gegenlese-Liste (Plan Vorlagen aufbereiten,
    § 6.1); Protokolle früherer Stationen haben sie nicht."""
    kind: Literal["template", "attachment", "protocol"]
    label: str
    url: str
    date: str | None
    document_id: NotRequired[int]
    #: Dieselbe Nummer wie in den Fußnoten [n] der Aufbereitung.
    list_no: NotRequired[int]
    #: ``template`` · ``amendment`` · ``motion`` · ``report_request`` · ``synopsis`` ·
    #: ``statute`` · ``statement`` · ``objection_table`` · ``audit_report`` · ``plan`` · ``report`` ·
    #: ``presentation`` · ``other``
    doc_type: NotRequired[str]
    applicants: NotRequired[list[str]]
    pages: NotRequired[int | None]
    is_scan: NotRequired[bool]
    #: Kam erst nach dieser Sitzung dazu (an einer späteren Station).
    after_session: NotRequired[bool]


class ArgumentSource(TypedDict):
    """Fundstelle einer Aussage: ein Wortbeitrag (Protokoll, mit Seite) oder
    die Vorlage. ``url`` springt dorthin, wo es geht (Protokoll-PDF auf die
    Seite, Vorlage im Ratsinfo)."""
    kind: Literal["speech", "template"]
    id: int
    page: int | None
    url: str | None


class ArgumentPerson(TypedDict):
    slug: str
    name: str


class ArgumentStatement(TypedDict):
    """Eine Aussage: Paraphrase und Urheber. Person, Fraktion, Gremium und
    Datum kommen aus der Quelle, nie vom Modell; ``party`` fehlt, wenn das
    Protokoll keine nennt (Verwaltung, Gäste, oft auch Ausschussmitglieder).
    ``person``: who that is, with the full name and the slug of the person
    page — only where the attendance list leaves no doubt and a page exists."""
    text: str
    speaker: str | None
    person: ArgumentPerson | None
    party: str | None
    body: str | None
    date: str | None
    source: ArgumentSource


class ArgumentIssue(TypedDict):
    question: str
    pro: list[ArgumentStatement]
    contra: list[ArgumentStatement]


class ArgumentSides(TypedDict):
    pro: list[ArgumentStatement]
    contra: list[ArgumentStatement]


class ArgumentFaction(TypedDict):
    party: str
    statements: list[ArgumentStatement]


class ItemArguments(TypedDict):
    """Die Reiter „Argumente“ und „Fraktionen“ der Punkt-Seite
    (``docs/plan-punkt-argumente.md``). Je Reiter ein ``show_…``: darunter
    die Mindestmenge, und der Reiter fehlt. ``stale``: seit der Auswertung
    kamen Wortbeiträge dazu."""
    subject_key: str
    show_arguments: bool
    issues: list[ArgumentIssue]
    further: ArgumentSides
    pro_count: int
    contra_count: int
    show_factions: bool
    factions: list[ArgumentFaction]
    created_at: str | None
    stale: bool


class PageQuestions(TypedDict):
    """Vorschlagsfragen unter „Frag den Rat“ (``council/vorschlagsfragen.py``):
    bis zu drei, zu genau dieser Seite. Leer, wenn der Schalter aus ist, das
    Modell nichts lieferte oder (ohne Konto) noch nichts gespeichert ist —
    dann bleiben die festen Fragen der Seite."""
    questions: list[str]


class TemplateFieldsCost(TypedDict):
    text: str
    #: ``amount`` Betrag genannt · ``none`` laut Vorlage keine Kosten · ``text`` Angabe ohne Betrag.
    status: Literal["amount", "none", "text"]


class TemplateFieldsClimate(TypedDict):
    text: str
    relevant: bool | None


class TemplateFieldsMotion(TypedDict):
    label: str
    applicants: list[str]
    url: str | None


class TemplateFields(TypedDict):
    """Was die Vorlage eines Punkts schon trägt, ohne Modell
    (``council/vorlage_felder.py``, Plan Vorlagen aufbereiten, Stufe 0).
    ``proposed_decision``, ``cost.text`` und ``climate.text`` sind amtlicher
    Wortlaut — die Seite zeigt sie als Zitat."""
    template_number: str | None
    document_url: str | None
    office: str | None
    proposed_decision: str | None
    cost: TemplateFieldsCost | None
    climate: TemplateFieldsClimate | None
    motions: list[TemplateFieldsMotion]


class ItemAmendmentStatement(TypedDict):
    text: str
    quote: str
    source: str
    page: int | None


class ItemAmendment(TypedDict):
    """Ein Antrag am Punkt, gelesen von ``council/motions.py``. Ohne Auszug
    (``read`` false) nur Label, Antragsteller und Link. ``outcome`` und
    ``decision_id`` stehen, wenn die Teilabstimmung im Protokoll eindeutig
    zugeordnet ist."""
    document_id: int
    list_no: int
    label: str
    url: str
    doc_type: str
    applicants: list[str]
    read: bool
    outcome: str | None
    decision_id: int | None
    target: NotRequired[str | None]
    #: ``replace`` · ``delete`` · ``add`` · ``rewrite`` · ``counter``
    pattern: NotRequired[str | None]
    before: NotRequired[ItemAmendmentStatement | None]
    after: NotRequired[ItemAmendmentStatement | None]
    #: Wortdiff ohne Modell: ``[["=", "…"], ["-", "zwei Tage."], ["+", "eine Woche."]]``
    diff: NotRequired[list[list[str]] | None]
    meaning: NotRequired[ItemAmendmentStatement | None]
    reason: NotRequired[ItemAmendmentStatement | None]
    #: Der ganze Beschlussvorschlag des Antrags, ein Punkt je Zeile; ``None``,
    #: wenn ihn der Code nicht sicher ausschneiden kann.
    wording: NotRequired[str | None]
    base_template: NotRequired[str | None]
    base_missing: NotRequired[bool]


class DossierStatement(TypedDict):
    """Eine belegte Aussage: Satz, wörtliches Zitat, Quelle, Seite — dazu die
    Nummer in der Gegenlese-Liste und der Sprung ins PDF (``#page=N``)."""
    text: str
    quote: str
    source: str
    page: int | None
    kind: str
    list_no: int | None
    doc_label: str | None
    url: str | None
    amount_eur: NotRequired[float | None]
    recurrence: NotRequired[str | None]
    borne_by: NotRequired[str | None]
    date: NotRequired[str | None]
    role: NotRequired[str | None]
    subject: NotRequired[str | None]


class DossierSection(TypedDict):
    key: str
    #: Überschrift je Form — kommt aus dem Backend.
    title: str
    status: str | None
    stance: str | None
    statements: list[DossierStatement]


class DossierGist(TypedDict):
    """Inhaltssatz zu einer Unterlage (belegt aus Seite 1–2)."""
    text: str
    quote: str
    source: str | None
    page: int | None
    list_no: int | None
    doc_label: str | None
    url: str | None


class ItemDossier(TypedDict):
    """„Aus den Unterlagen" (``council/template_dossier.py``): Abschnitte mit
    belegten Aussagen, Stand, gelesene Dokumente, was danach dazukam."""
    form: str | None
    created_at: str | None
    sections: list[DossierSection]
    documents_read: int
    added_after: list[str]
    gists: list[DossierGist]


class BudgetContextSource(TypedDict):
    label: str
    year: int | None
    url: str


class BudgetContextRow(TypedDict):
    year: int
    #: Je Spalte ein Wert, exakt — gerundet wird erst in der Anzeige.
    values: list[float | None]
    #: The administration's draft, not an adopted budget.
    draft: NotRequired[bool]


class BudgetContextMoved(TypedDict):
    """A topic that changed sub-budgets together with the name."""
    topic: str
    sub_budget: int
    #: ``to``: this sub-budget gave it away; ``from``: it got it.
    direction: Literal["to", "from"]


class BudgetContextRenamed(TypedDict):
    """The sub-budget had another name and other topics ``until`` that year."""
    until: int
    name: str
    moved: list[BudgetContextMoved]


class BudgetContextOutcome(TypedDict):
    """What became of the planned expenses of a sub-budget. Never a row of the
    table: plan and actual figures do not share one."""
    year: int
    kind: Literal["result", "forecast"]
    amount: float
    #: Key date of a forecast.
    as_of: str | None
    #: As the source prints it — against the plan the source uses.
    deviation: float | None
    #: Only where the source uses another plan than the adopted one in ``rows``.
    plan: float | None
    source: BudgetContextSource | None


class BudgetContextShare(TypedDict):
    """Eine Nachbewilligung im Verhältnis zum Jahresansatz. ``percent`` ist
    exakt; die Seite rundet genau einmal."""
    amount: float
    of: float
    year: int
    percent: float


class BudgetContextBlock(TypedDict):
    """Eine Zahlenreihe aus dem Haushalt neben einem Punkt
    (``council/punkt_haushalt.py``). ``basis`` hält Plan, Ist und Sätze
    auseinander; ``page`` nennt die Haushalts-Seite, auf der die Reihe steht."""
    key: str
    title: str
    #: ``plan`` · ``actual`` · ``rate``
    basis: str
    note: str
    #: ``EUR`` · ``percent`` · ``count``
    unit: str
    columns: list[str]
    rows: list[BudgetContextRow]
    sources: list[BudgetContextSource]
    #: ``sub_budgets`` · ``products`` · ``enterprises`` · ``taxes`` · ``debt`` · ``plan_actual``
    page: str | None
    description: str | None
    share: BudgetContextShare | None
    #: Only with the flag ``sitzung-vorbereitung``.
    renamed_from: NotRequired[BudgetContextRenamed]
    outcomes: NotRequired[list[BudgetContextOutcome]]


class ItemBudgetContext(TypedDict):
    blocks: list[BudgetContextBlock]


class ProgramStance(TypedDict):
    """Was das Wahlprogramm einer Liste im Rat zu diesem Punkt sagt
    (``council/programm_bezug.py``): wörtliches Zitat, im Code gegen das
    Programm geprüft und von einem zweiten Modell bestätigt."""
    slug: str
    label: str
    seats: int
    #: ``for``: spricht für das Anliegen des Punkts · ``against``: dagegen.
    stance: str
    #: ``measure``: das Programm nennt die Maßnahme selbst · ``principle``: ein
    #: ausdrücklicher Grundsatz, unter den der Punkt unmittelbar fällt.
    basis: str
    quote: str
    #: ``None`` bei einem Programm, das nur als Webseite vorliegt.
    page: int | None
    reason: str
    program_title: str
    program_url: str | None


class BudgetFindingSeries(TypedDict):
    name: str
    values: list[float | None]


class BudgetFindingStep(TypedDict):
    label: str
    value: float


class BudgetFindingRow(TypedDict):
    label: str
    value: float
    change: NotRequired[float | None]


class BudgetFindingVisual(TypedDict):
    """Wie die Seite einen Befund zeichnet. ``type``: ``columns`` (Säulen je
    Kategorie, ``kinds`` vom Code gesetzt: actual · forecast · plan ·
    financial_plan · null), ``bridge`` (von ``start`` über ``steps`` zu
    ``end``) oder ``bars`` (Rangfolge)."""
    type: str
    unit: str
    categories: NotRequired[list[str]]
    kinds: NotRequired[list[str | None]]
    series: NotRequired[list[BudgetFindingSeries]]
    stacked: NotRequired[bool]
    highlight: NotRequired[list[int]]
    start: NotRequired[BudgetFindingStep]
    steps: NotRequired[list[BudgetFindingStep]]
    end: NotRequired[BudgetFindingStep]
    rows: NotRequired[list[BudgetFindingRow]]


class BudgetFindingKeyFigure(TypedDict):
    value: float
    unit: str
    label: str


class BudgetFinding(TypedDict):
    title: str
    text: str
    key_figure: BudgetFindingKeyFigure
    #: Nummer der Grafik im Vorbericht („2.1.1-1“); ``None`` bei einem Befund nur aus dem Text.
    chart: str | None
    #: Seite der Grafik im Vorbericht (aus dem PDF gelesen).
    page: int | None
    quote: str | None
    #: Seite des Zitats — oft eine andere als die der Grafik.
    quote_page: NotRequired[int | None]
    visual: BudgetFindingVisual


class DraftOverviewStatement(TypedDict):
    text: str
    #: Wörtlich aus dem Vorbericht.
    quote: str
    page: int | None


class DraftOverviewFact(TypedDict):
    label: str
    value: float
    unit: str
    chart: str | None
    page: int | None
    quote: str | None


class DraftNotice(TypedDict):
    """Ein Satz aus dem Vorbericht, der über allem steht (bisher: die
    Haushaltssicherung) — wörtlich, ohne Modell."""
    text: str
    page: int


class DraftOverview(TypedDict):
    """Das Gesamtbild über den Befunden: geprüfte Sätze und Eckzahlen."""
    statements: list[DraftOverviewStatement]
    facts: list[DraftOverviewFact]


class ItemBudgetFindings(TypedDict):
    """„Was der Haushaltsentwurf zeigt“ (``council/budget_findings.py``)."""
    document_id: int
    label: str
    url: str | None
    budget_year: int | None
    #: Wozu es einen Haushalt gibt — fester Text, kein Modell.
    about: str
    #: Fehlt bei Befunden aus dem ersten Prompt-Stand und wenn kein Satz die Prüfung besteht.
    overview: NotRequired[DraftOverview]
    notice: NotRequired[DraftNotice]
    findings: list[BudgetFinding]
    created_at: str


class ItemProgramStances(TypedDict):
    #: Das Anliegen des Punkts, auf das sich „dafür“ und „dagegen“ beziehen.
    concern: str | None
    parties: list[ProgramStance]
    #: Listen im Rat, deren Programm dazu nichts Greifbares sagt.
    silent: list[str]


class ItemPlace(TypedDict):
    slug: str
    name: str
    kind: str
    lat: float
    lon: float
    district: str | None
    #: ``decision``: belegt an einem Beschluss zu dieser Vorlage · ``title``: Straßenname im Titel.
    source: str


class ItemSimilarDecision(TypedDict):
    id: int
    title: str
    outcome: str | None
    session_date: str | None
    committee: str
    summary: str | None


class ItemVideo(TypedDict):
    """Fundstelle in der Aufzeichnung — nur Ratssitzungen werden übertragen."""
    video_id: str
    seconds: int | None


class ItemParticipation(TypedDict):
    title: str
    step: str | None
    valid_from: str | None
    valid_until: str | None
    url: str
    #: ``laufend`` · ``beendet``
    status: str
    ended_at: str | None


class ItemSurroundings(TypedDict):
    """Das Umfeld eines Punkts (``council/punkt_umfeld.py``), alles ohne Modell."""
    places: list[ItemPlace]
    similar: list[ItemSimilarDecision]
    video: ItemVideo | None
    participation: ItemParticipation | None


class PageTerm(TypedDict):
    """Ein Fachwort, das die Seite am Wort erklärt (``council/seitenbegriffe.py``).
    Die Seite sucht ``snippet`` (ein wörtliches Stück eines ihrer Texte) und
    unterstreicht darin ``form`` ab ``offset`` — sie erkennt selbst nichts."""
    term: str
    form: str
    snippet: str
    offset: int
    explanation: str
    #: ``glossary``: geprüfte Erklärung aus ``kern/glossar.py`` · ``document``: von
    #: einem Modell aus der Vorlage erklärt und von einem zweiten geprüft
    #: (``council/vorlage_begriffe.py``) — die Seite zeigt dazu den KI-Stern.
    kind: str
    #: Nur auf der Sitzungsseite: die Nummer des Punkts, an dessen Karte die
    #: Fundstelle steht — gleichlautende Karten trügen sie sonst alle.
    item: NotRequired[str]


class SessionItemDetail(TypedDict):
    """Ein Tagesordnungspunkt auf seiner eigenen Seite
    (``docs/plan-sitzungsseite-kurs.md``, Schritt 4). ``decision_id`` steht,
    sobald das Protokoll einen Beschluss dazu hat — dann führt die Seite zur
    Beschluss-Seite (Plan 3.9). ``position``/``count``: der wievielte Punkt
    der Sitzung (Formalien als einer)."""
    ksinr: int
    committee: str
    session_date: str
    session_time: str | None
    has_protocol: bool
    item: AgendaItemRow
    course_item: CourseItem
    decision_id: int | None
    #: What the minutes say it came to, for the line at the head of the page.
    #: ``history`` has it as well, but only from two sessions on.
    decision_outcome: NotRequired[str | None]
    decision_vote: NotRequired[str | None]
    history: list[SessionItemStation]
    documents: list[SessionItemDocument]
    #: ``None`` ohne Vorlage und ohne Antrag.
    template_fields: TemplateFields | None
    previous: SessionItemNeighbor | None
    next: SessionItemNeighbor | None
    position: int
    count: int
    #: The provisional result from the recording or the live transcript — only
    #: while the session has no minutes, and only where one was recognised.
    video_result: NotRequired[VideoResult]
    #: What the evening report says about this item (``council/session_report.py``,
    #: flag ``sitzungsbericht``) — as provisional as ``video_result``, and like
    #: it only while the session has no minutes.
    report: NotRequired[list[SessionReportPart]]
    #: Nur hinter dem Schalter ``punkt-argumente`` und nur, wenn es etwas zu zeigen gibt.
    arguments: NotRequired[ItemArguments]
    #: Nur hinter dem Schalter ``aenderungsantraege`` und nur mit Anträgen.
    amendments: NotRequired[list[ItemAmendment]]
    #: Nur hinter dem Schalter ``aus-den-unterlagen`` und nur, wenn es ein Dossier gibt.
    dossier: NotRequired[ItemDossier]
    #: Fachwörter in den Texten dieser Seite, je Begriff die erste Fundstelle.
    terms: NotRequired[list[PageTerm]]
    #: Nur hinter dem Schalter ``haushalt-am-punkt`` und nur, wenn die Vorlage etwas
    #: nennt, wozu der Haushalt eine Reihe hat (rund jeder zehnte Punkt mit Vorlage).
    budget_context: NotRequired[ItemBudgetContext]
    #: Nur hinter dem Schalter ``punkt-umfeld`` und nur, wenn es etwas zu zeigen gibt.
    surroundings: NotRequired[ItemSurroundings]
    #: Nur hinter dem Schalter ``wahlprogramm-am-punkt`` und nur, wenn ein Programm etwas sagt.
    program_stances: NotRequired[ItemProgramStances]
    #: Nur hinter dem Schalter ``haushaltsentwurf-befunde`` und nur am Punkt mit einem
    #: Vorbericht, zu dem es geprüfte Befunde gibt.
    budget_findings: NotRequired[ItemBudgetFindings]
    #: Only behind the flag ``sitzung-vorbereitung``: earlier templates named in
    #: the text of this one, and the topic page the title names (that one also
    #: needs ``themenseiten``).
    cited_templates: NotRequired[list[CitedTemplate]]
    themenakte: NotRequired[ThemenakteLink]


class ImportanceBreakdown(TypedDict):
    """Warum ein Beschluss als wichtig gilt (``council.importance``).

    ``base_score`` ist die reine Heuristik, ``score`` der angezeigte Wert.
    Liegt eine LLM-Tragweite vor, mischt der Router beide 50/50 und legt
    ``impact`` dazu — sonst fehlen die letzten beiden Felder.
    """
    score: int
    signals: dict[str, float | None]
    #: Punkte-Beitrag je vorhandenem Signal, Summe = ``score``. Fehlende
    #: Signale stehen als ``None`` drin und fallen aus der Gewichtung.
    contributions: dict[str, int | None]
    base_score: int
    impact: NotRequired[int]
    impact_reason: NotRequired[str]


class DecisionParticipation(TypedDict):
    """Eine laufende oder beendete Bauleitplan-Beteiligung zum Beschluss."""
    title: str | None
    schritt: str | None
    valid_from: str | None
    valid_until: str | None
    url: str | None
    status: str
    beendet_am: str | None


class DecisionTemplate(TypedDict):
    """Die Vorlage hinter dem Beschluss — Sachverhalt/Begründung als Auszug,
    dazu die Regex-Ernte (federführendes Amt, Klima-Check, Kostenfolge)."""
    template_number: str | None
    title: str | None
    kind: str | None
    document_url: str | None
    n_pages: int | None
    excerpt: str | None
    office: str | None
    climate_impact: str | None
    klima_relevant: Any
    financial_impact: str | None
    #: Amtlicher Beschlussvorschlag der Vorlage (Ernte, ``council/ernte.py``).
    proposed_decision: NotRequired[str | None]


class DecisionFollow(TypedDict):
    """Folgt DIESES Konto dem Vorgang schon? Fehlt ohne Anmeldung ganz."""
    kvonr: int
    following: bool


class DecisionNeighbor(TypedDict):
    """Ein Nachbar-Beschluss derselben Sitzung — nur, was der Link braucht."""
    id: int
    item_number: str | None
    title: str | None


class DecisionNeighbors(TypedDict):
    """Wo der Beschluss unter den Beschlüssen seiner Sitzung steht
    (``CouncilStore.decision_neighbors``).

    ``position`` zählt ab 1 unter den Beschlüssen nach TOP-Nummer — es ist
    NICHT die TOP-Nummer und nicht die Protokoll-Position: Eine
    Tagesordnung hat mehr Punkte als Beschlüsse. ``prev``/``next`` fehlen am
    Rand als ``null``.
    """
    position: int
    total: int
    prev: DecisionNeighbor | None
    next: DecisionNeighbor | None


class SimilarDecision(TypedDict):
    """Ein semantischer Nachbar (``CouncilStore.get_similar``)."""
    id: int
    title: str
    template_number: str | None
    summary: str | None
    policy_field: str | None
    outcome: Beschlussergebnis | None
    session_date: str | None
    committee: str
    #: Kosinus-Ähnlichkeit aus ``scripts/embed_decisions.py``.
    score: float


class DecisionEntity(TypedDict):
    """Eine im Beschluss erkannte Entität (Vorhaben, Ort, Organisation)."""
    slug: str
    name: str
    kind: str | None


class TemplateAttachment(TypedDict):
    """Eine Anlage an der Vorlage eines Beschlusses.

    ``applicants`` liegt in der Datenbank als JSON-Text und kommt hier
    ausgepackt an — eine Liste von Fraktionsnamen (``["Die Linke"]``).
    """
    document_id: int | None
    label: str | None
    url: str | None
    is_motion: int
    applicants: list[str]
    status: str
    is_image: int


class DeliberationStop(TypedDict):
    """Eine Station der Beratungsfolge, wie ``get_beratungen`` sie liefert."""
    date: str | None
    committee: str
    top: str | None
    is_public: int | None
    result: str | None
    ksinr: int | None


class DeliberationStation(DeliberationStop):
    """Dieselbe Station auf der Beschluss-Seite — dort rechnet der Router
    zusätzlich aus, ob sie noch aussteht.

    ``future`` kommt aus dem DATUM und ausdrücklich nicht aus dem
    Ergebnis-Feld. Die Folgen-Liste reicht die Stationen dagegen roh durch;
    sie benutzt deshalb ``DeliberationStop`` — was hier als Pflichtfeld stünde,
    wäre dort ein 500er (gemessen, nicht vermutet).
    """
    future: bool
    #: The decision of this station, for the link (12/2026); ``None`` where the
    #: protocol has none (taken off the agenda, not yet held).
    decision_id: NotRequired[int | None]


class JourneyStop(TypedDict):
    """A session on the path of a template (``vorlage_journey``) or of a
    motion without one (``motion_journey``), oldest first.

    Measured on the holdings (08.12.2026): no session without date or
    committee, no agenda item without a number. ``item_number`` is ``None``
    only where a motion's decision has no agenda row of the same title.
    """
    ksinr: int
    committee: str
    session_date: str
    item_number: str | None
    decision_id: NotRequired[int | None]
    #: Only on a motion's path: „vertagt", „angenommen" … (``_PREVIEW_OUTCOME``).
    result: NotRequired[str | None]


class DecisionDetail(TypedDict):
    """Ein Beschluss mit allem Drum und Dran — die geteilte Detailseite.

    Die ersten zehn Felder setzt der Handler unbedingt. Alles darunter hängt
    an der Vorlage: Ohne ``template_number`` gibt es weder ``template`` noch
    ``attachments``, ``deliberation_path`` oder ``plan_image``; ``follow`` kommt
    nur dazu, wenn wirklich jemand angemeldet ist. Deshalb ``NotRequired`` —
    ein Beschluss ohne Vorlage wäre sonst ein 500 (gemessen: rund die Hälfte
    des Bestands).
    """
    decision: DecisionRow
    attendance: list[Attendance]
    present_parties: list[str]
    ratsinfo_url: str | None
    sub_votes: list[DecisionRow]
    template_journey: list[JourneyStop]
    similar: list[SimilarDecision]
    entities: list[DecisionEntity]
    #: The place, project or institution a visitor can follow from here
    #: (``council/follow_topic.py``); ``None`` offers nothing.
    follow_topic: str | None
    #: The place, project or institution the title is about — what the bell
    #: "Bescheid" offers as a topic (``council/follow_topic.py``). ``None``
    #: offers none.
    title_topic: str | None
    participation: DecisionParticipation | None
    importance_breakdown: ImportanceBreakdown
    template: NotRequired[DecisionTemplate]
    template_url: NotRequired[str | None]
    attachments: NotRequired[list[TemplateAttachment]]
    #: „Aus der Vorlage" — Schalter ``aus-den-unterlagen``, nur mit Dossier.
    template_dossier: NotRequired[ItemDossier]
    #: Wortdiff Beschlussvorschlag ↔ Beschlusstext, nur bei Abweichung.
    proposal_diff: NotRequired[list[list[str]]]
    # Zwei Formen (Nachbewilligung bzw. Bürgschaft) mit verschiedenen
    # Schlüsseln — deshalb offen statt geraten.
    budget_link: NotRequired[dict[str, Any] | None]
    plan_image: NotRequired[int | None]
    deliberation_path: NotRequired[list[DeliberationStation]]
    follow: NotRequired[DecisionFollow]
    # Optional, weil die ausgelieferte App das Feld nicht kennt und ältere
    # Antworten (Fixturen, Schnappschüsse) es nicht tragen.
    neighbors: NotRequired[DecisionNeighbors | None]
    #: Fachwörter, die die Seite am Wort erklärt — nur, wenn ein Text eins trägt.
    terms: NotRequired[list[PageTerm]]
    #: Verweis auf eine kuratierte Themenseite (Schalter ``themenseiten``), sonst ``None``.
    themenakte: NotRequired[ThemenakteLink | None]
    #: For a rejected motion: which side the counted Gegenstimmen were on —
    #: ``against`` (the majority) or ``for`` (the outvoted minority). ``None``
    #: when the minutes leave it open (``council.dissent``).
    dissent_side: NotRequired[Literal["for", "against"] | None]
    #: Where it is, up to three places — only if there is one.
    places: NotRequired[list[ItemPlace]]


class QaShare(TypedDict):
    """Ein geteilter Antwort-Schnappschuss (``Store.qa_share_get``).

    Festes Literal, deshalb vollständig und ohne ``NotRequired``: Ältere
    Snapshots haben weniger ``extras``, der Store setzt fehlende Listen auf
    leer und fehlende Karten auf ``None``. Seit 12/2026 trägt der Snapshot die
    ganze Antwort — alles, was im Gespräch unter ihr steht.
    """
    question: str
    answer: str
    sources: list[dict[str, Any]]
    created: str
    debates: list[dict[str, Any]]
    press_releases: list[dict[str, Any]]
    attachments: list[dict[str, Any]]
    parties: list[dict[str, Any]]
    chart: dict[str, Any] | None
    #: Die Karte „Aus der Geschäftsordnung" (``council.rules_of_procedure.card``),
    #: wie sie beim Teilen unter der Antwort stand.
    rules_of_procedure: dict[str, Any] | None
    #: Die übrigen Treffer (im Gespräch „N weitere" unter den zitierten).
    more_sources: list[dict[str, Any]]
    #: Fragetyp (``history``, ``money``, ``party`` …) — trägt den Fragetyp-Baustein.
    qtype: str | None
    #: Beleglage (``duenn`` → der Hinweis „nur wenige passende Beschlüsse").
    evidence_level: str | None
    #: „Wie es weitergeht": künftige Beratungsstationen.
    planning_procedures: list[dict[str, Any]]
    #: Der Tagesordnungs-Baustein des Sitzungs-Fragetyps.
    sessions: list[dict[str, Any]]
    #: Alter der zitierten Belege („Ältere Aktenlage").
    records_state: dict[str, Any] | None
    #: Der Verlauf des Vorgangs (``akte_suche.zeitleiste_anzeige``).
    timeline: dict[str, Any] | None
    #: Die Eckdaten (``akte_suche.key_facts``).
    key_facts: dict[str, Any] | None
    #: Der Baustein, der offen bleibt (``timeline``, ``parties``, ``chart``,
    #: ``money``, ``outlook``, ``map``, ``agenda``) — die übrigen klappt die
    #: Seite in eine Liste (``council.answer_blocks.lead_block``).
    lead_block: str | None
    #: „Worum es geht": Steckbriefe der genannten Orte und Einrichtungen.
    steckbriefe: list[dict[str, Any]]
    #: Ein geteilter Recherche-Bericht? Dann trägt ``bausteine`` ihn.
    research: bool
    bausteine: list[dict[str, Any]]
    #: Je Markdown-Tabelle der Antwort ihre Lesehilfen, beim Lesen aus dem
    #: Text gerechnet (``council.report_table.analyse_answer``).
    table_analysis: list[dict[str, Any] | None] | None


class ResearchSnapshot(TypedDict):
    """Persistierter Stand eines Deep-Research-Jobs (``Store.deep_job_get``,
    fester SELECT über neun Spalten). ``report`` und ``sources`` sind ``None``,
    solange der Job läuft; der Router parst ``sources`` aus der JSON-Spalte.

    ``user_id`` steht bewusst NICHT hier — der Store wählt es gar nicht erst
    aus, die Zeile gehört ohnehin dem anfragenden Konto.

    **``sources`` ist ein OBJEKT, keine Liste.** Es ist der ganze Quellen-Block
    (``deepresearch._quellen_payload``): unter ``sources`` die Beschlüsse,
    daneben ``press_releases``, ``debates``, ``planning_procedures``,
    ``attachments``, ``facets``, ``documents_read``, ``period``, ``cited`` und
    ``context`` — deckungsgleich mit dem ``sources``-Ereignis des Stroms, damit
    der Client einen fertigen Job identisch rendern kann. Der Block bleibt hier
    offen, weil er ein gewachsener JSON-Blob in der Datenbank ist: Ältere
    Zeilen tragen weniger Schlüssel, und eine Aufzählung schnitte die
    zusätzlichen still weg (dieselbe Erwägung wie bei ``ConversationTurn``).
    Als ``list`` deklariert war das ein 500 an jedem fertigen Job.
    """
    id: str
    question: str
    status: str
    report: str | None
    sources: dict[str, Any] | None
    seen: int
    created: str
    updated: str
    #: Schrieb das größere Modell den Bericht (Recht ``premium_models``,
    #: beim Einreichen festgehalten)? Der Client zeigt dann einen Hinweis.
    #: Welches Modell genau, bleibt serverseitig (Spalte ``model``).
    premium_model: bool


class AnalysisCoverage(TypedDict):
    with_factions: int
    total: int


class AnalysisTopicMatrix(TypedDict):
    parties: list[str]
    fields: list[str]
    #: Partei → Themenfeld → Zahl der Anträge.
    matrix: dict[str, dict[str, int]]


class AnalysisSuccessRate(TypedDict):
    """Erfolgsquote der Anträge einer Partei."""
    party: str
    motions: int
    accepted: int
    rejected: int
    postponed: int
    #: Anteil der angenommenen an den entschiedenen Anträgen; ``None`` ohne Entscheidung.
    rate: float | None
    #: Dieselben drei Zahlen unter den alten Namen — nur für die ausgelieferte iOS-App
    #: (bis Build 22), die sie nicht optional liest. Neue Clients lesen die englischen.
    angenommen: int
    abgelehnt: int
    vertagt: int


class AnalysisContention(TypedDict):
    field: str
    total: int
    contested: int
    contested_rate: float


class AnalysisAlliance(TypedDict):
    a: str
    b: str
    count: int


class AnalysisApplicationParty(TypedDict):
    party: str
    n: int
    accepted: int
    rejected: int
    #: Alte Namen für die ausgelieferte iOS-App, s. ``AnalysisSuccessRate``.
    angenommen: int
    abgelehnt: int


class AnalysisApplicationStats(TypedDict):
    """Erfolgsquoten der eingereichten Antragsdokumente (``CouncilStore.antrag_stats``)."""
    parties: list[AnalysisApplicationParty]
    n_antraege: int
    n_mit_beschluss: int


class AnalysisData(TypedDict):
    """``CouncilStore.party_analysis``.

    Bis 11/2026 standen die Innereien als ``Any`` im Vertrag. Genau darum blieb
    unbemerkt, dass die iOS-App ``angenommen``/``abgelehnt``/``vertagt`` las,
    während der Server seit 09/2026 ``accepted``/``rejected``/``postponed``
    sendet: Die Analyse-Seite der App zeigte nur noch „unerwartetes Format“,
    und ``scripts/ios_vertrag.py`` hatte nichts, wogegen es hätte prüfen können.
    """
    coverage: AnalysisCoverage
    topic_matrix: AnalysisTopicMatrix
    success_rates: list[AnalysisSuccessRate]
    contention: list[AnalysisContention]
    alliances: list[AnalysisAlliance]
    # legt der Router dazu
    field_labels: dict[str, str]
    antrag_stats: AnalysisApplicationStats


# --- Parteien: the council faction by faction (app/faction_overview.py) --------

class FactionSeats(TypedDict):
    """One block of the seat half-circle."""
    key: str
    short: str
    seats: int
    color: str
    color_dark: str


class FactionMember(TypedDict):
    name: str
    slug: str


class FactionStation(TypedDict):
    """A session a motion was or will be on the agenda of."""
    committee: str
    date: str
    ksinr: int
    item_number: str
    #: How it ended there, once recorded.
    outcome: Literal["accepted", "rejected", "postponed", "noted", "settled", "no_decision"] | None
    #: The outcome comes from the video, the minutes are still missing.
    preliminary: bool


class FactionMotion(TypedDict):
    title: str
    #: The day the motion bears.
    date: str
    #: Other factions that moved it as well.
    joint_with: list[str]
    #: Oldest first, never empty.
    stations: list[FactionStation]


class FactionRow(TypedDict):
    key: str
    short: str
    label: str
    #: single = a member without a faction, mayor = votes in the council, belongs to none.
    kind: Literal["faction", "group", "single", "mayor"]
    seats: int
    color: str
    color_dark: str
    #: The parties of a group.
    parties: list[str]
    members: list[FactionMember]
    #: Newest first.
    motions: list[FactionMotion]


class FactionPosition(TypedDict):
    key: str
    short: str
    color: str
    color_dark: str
    stance: Literal["for", "partly", "against"]
    #: Word for word from the programme.
    quote: str
    page: int | None
    url: str | None


class FactionDisputeDecision(TypedDict):
    date: str
    ksinr: int
    item_number: str
    #: What was decided, in a sentence or two.
    text: str


class FactionDispute(TypedDict):
    key: str
    question: str
    #: Where the council has already decided: what the question is about.
    decision: FactionDisputeDecision | None
    positions: list[FactionPosition]
    #: Lists whose programme says nothing explicit about it.
    silent: list[str]


class FactionTopic(TypedDict):
    field: str
    label: str
    count: int


class FactionPartner(TypedDict):
    short: str
    count: int


class MotionResults(TypedDict):
    """What became of a faction's motions, without the changes of its own seats
    in the committees: the sum is therefore at most ``PreviousFaction.motions``."""
    accepted: int
    #: The body took note, mostly of the report the motion had asked for.
    noted: int
    #: Adjourned, no decision or none on record.
    open: int
    rejected: int


class PreviousFaction(TypedDict):
    key: str
    short: str
    label: str
    color: str
    color_dark: str
    #: How many ``/council/factions/previous/{key}`` lists.
    motions: int
    results: MotionResults
    amendments_accepted: int
    #: Accepted and rejected ones; adjourned amendments are not counted.
    amendments_decided: int
    topics: list[FactionTopic]
    partners: list[FactionPartner]


class PreviousMotions(TypedDict):
    #: Newest first.
    motions: list[FactionMotion]


class PreviousTerm(TypedDict):
    from_date: str
    to_date: str
    from_year: int
    to_year: int
    factions: list[PreviousFaction]


class FactionOverview(TypedDict):
    votes: int
    majority: int
    #: Factions and groups, without single members.
    faction_count: int
    as_of: str | None
    #: The day the council constituted itself.
    since: str
    #: One finished sentence on who moved how much; ``None`` without seats.
    summary: str | None
    seats: list[FactionSeats]
    factions: list[FactionRow]
    disputes: list[FactionDispute]
    previous: PreviousTerm


class MoneyDriver(TypedDict):
    """Der größte Einzel-Euro-Beschluss eines Quartals — die Tatsache hinter
    dem Balken. Ein Quartal ohne Geldbeschluss trägt ``null``."""
    id: int
    title: str
    eur: float


class EmergingTag(TypedDict):
    """Ein Schlagwort, das in den letzten beiden Quartalen auffällig oft
    vorkam (mindestens zweimal), ohne Verfahrens-Vokabular."""
    tag: str
    n: int


class TrendData(TypedDict):
    """``CouncilStore.activity_trends`` plus die Klartext-Namen der Felder.

    Die Reihen standen hier bis 02.09.2026 als ``Any``. Das ist beim Vertrag
    nicht dasselbe wie „egal": Das Web leitet seine Typen aus diesen Formen
    ab, und was hier ``Any`` heißt, muss dort von Hand nachgetippt werden —
    mit allem, was Handarbeit an einer Schnittstelle bedeutet.
    """
    quarters: list[str]
    #: Je Themenfeld eine Zahl pro Quartal, in der Reihenfolge von ``quarters``.
    fields: list[str]
    by_field: dict[str, list[int]]
    money: list[float]
    money_drivers: list[MoneyDriver | None]
    emerging: list[EmergingTag]
    #: Klartext-Namen der Themenfelder. Die Route rechnet sie aus `POLICY_FIELDS`
    #: aus und hängt sie an — undeklariert hat FastAPI sie wieder ENTFERNT, und
    #: die App las ein Pflichtfeld, das nie ankam: Die Trend-Ansicht brach beim
    #: Decodieren ab, nicht sichtbar als Fehler, sondern als leere Seite.
    field_labels: dict[str, str]
class PublicNumbers(TypedDict):
    """Die drei Kennzahlen der öffentlichen Startseite — ohne Anmeldung,
    ohne Inhalte (``CouncilStore.public_stats``)."""
    decisions: int
    sessions: int
    entities: int


class EntityHead(TypedDict):
    """Der Kopf einer Themen-Seite: Slug, Name, Art und Beschlusszahl."""
    slug: str
    name: str
    kind: str | None
    n: int


class EntityGeo(TypedDict):
    """Verortung eines Themas — ``None``, wo keine Koordinaten vorliegen.
    ``geojson`` ist der geparste Umriss, wo einer hinterlegt ist."""
    lat: float
    lon: float
    geojson: dict[str, Any] | None


class EntityFieldCount(TypedDict):
    field: str
    n: int


class RelatedEntity(TypedDict):
    """Ein Nachbar-Thema (``CouncilStore.related_entities``).

    ``evidence`` ist die Zahl der Beschlüsse, in denen beide zusammen
    vorkommen; ``score`` gewichtet das gegen ihre Häufigkeit.
    """
    slug: str
    name: str
    kind: str
    n: int
    rel_type: str
    evidence: int
    score: float


class SchulJahr(TypedDict):
    """Ein Schuljahr: ``year`` ist der Beginn (2025 = 2025/26)."""
    year: int
    pupils: int
    classes: int


class SchulQuelle(TypedDict):
    """Wo die Zahlen stehen — Tabelle des Jahrbuchs, mit Adresse des PDF."""
    label: str | None
    citation: str | None
    as_of: str | None
    url: str | None


class SchulProfil(TypedDict):
    """Schüler*innen und Klassen einer Schule (``CouncilStore.school_profile``).

    ``series`` ist die Reihe der Schule — heute meist ein Schuljahr, sie wächst
    mit den Ausgaben des Jahrbuchs. ``source`` belegt Schüler*innen und Klassen,
    ``ganztag_source`` die Ganztagszahl (eigene Tabelle des Jahrbuchs)."""
    slug: str
    name: str
    form_label: str
    school_year: str
    pupils: int
    classes: int
    ganztag: int | None
    series: list[SchulJahr]
    addresses: list[str]
    source: SchulQuelle | None
    ganztag_source: SchulQuelle | None


class ThemenakteLink(TypedDict):
    """Link to a curated topic page (flag ``themenseiten``)."""
    key: str
    title: str
    page_slug: str
    #: What an account follows under — the name of the topic page.
    topic_name: str


class ThemenakteZaehler(TypedDict):
    """Public item counts of a curated dossier."""
    grundakten: int
    beschluesse: int
    pressemitteilungen: int
    wortbeitraege: int


class ThemenakteEintrag(TypedDict):
    """One public entry inside a dossier subtopic (decision, open template, or press release)."""
    art: Literal["decision", "template", "press"]
    id: int
    title: str
    date: str | None
    date_label: str | None
    committee: str | None
    outcome: str | None
    outcome_label: str | None
    template_number: str | None
    href: str | None


class ThemenakteTeilthema(TypedDict):
    """One subtopic of a curated dossier with all its entries and speech count."""
    key: str
    label: str
    is_routine: bool
    wortbeitraege_anzahl: int
    eintraege: list[ThemenakteEintrag]


class ThemenakteQuelle(TypedDict):
    """Where a figure stands: the decision, or the attachment to its template."""
    label: str
    href: str


class ThemenakteKennzahlTeil(TypedDict):
    """One part of a figure — a share of the whole or a bar on the same scale.
    Parts of a ``shares`` figure with the same ``gruppe`` make up one bar of
    their own; each group adds up to the figure's value."""
    label: str
    value: float
    value_label: str
    href: str | None
    gruppe: str | None


class ThemenakteKennzahl(TypedDict):
    """One curated figure with its parts and the decisions that state them.
    ``art``: ``shares`` (parts add up to the value) or ``bars`` (amounts on
    one scale). ``hinweis``: what the number leaves out, or the assumptions
    of the plan it comes from."""
    value: str
    unit: str
    label: str
    art: Literal["shares", "bars"]
    teile: list[ThemenakteKennzahlTeil]
    quellen: list[ThemenakteQuelle]
    hinweis: str | None


class ThemenaktePhase(TypedDict):
    """One step on the track "where the project stands". ``erreicht``: its
    decision is public and accepted, or — outside the council — its date has
    come; ``aktuell``: the last reached one. ``date_label`` of an open step
    is when it is expected, if known. ``href`` is a page of ours or, for a
    step outside the council, the official page that reports it."""
    label: str
    erreicht: bool
    aktuell: bool
    date: str | None
    date_label: str | None
    detail: str | None
    href: str | None


class ThemenakteKapitelVerweis(TypedDict):
    """The reading chapter that goes deeper into a block (anchor ``#kapitel-<key>``)."""
    key: str
    title: str


class ThemenakteAbschnitt(TypedDict):
    """One short block of "Worum es geht": a small heading and its text, and
    the chapter that carries the detail and the sources."""
    title: str
    text: str
    kapitel: ThemenakteKapitelVerweis | None


class ThemenakteOrt(TypedDict):
    """A pin on the map of a topic page; its number stands at the row too."""
    nr: int
    lat: float
    lon: float


class ThemenakteFakt(TypedDict):
    """One row of the fact sheet with the decision or official page that
    states it."""
    label: str
    value: str
    quelle: ThemenakteQuelle
    #: The place the row is about, for a topic with many places.
    ort: ThemenakteOrt | None


class ThemenakteZitat(TypedDict):
    """One source marker at a statement: the number of the source in the
    chapter's list and where it leads — for an attachment the page that
    carries the statement (``seite``)."""
    nr: int
    seite: int | None
    href: str


class ThemenakteKapitelZeile(TypedDict):
    """One label–value row inside a chapter part, with its sources."""
    label: str
    value: str
    quellen: list[ThemenakteZitat]


class ThemenakteKapitelStueck(TypedDict):
    """A run of sentences of a chapter paragraph and the sources that state it."""
    text: str
    quellen: list[ThemenakteZitat]


class ThemenakteKapitelTeil(TypedDict):
    """One part of a reading chapter: small heading, paragraph, rows — each
    optional. ``stuecke`` is the paragraph cut at its source markers;
    ``text`` is the same paragraph without them."""
    title: str | None
    text: str | None
    stuecke: list[ThemenakteKapitelStueck]
    zeilen: list[ThemenakteKapitelZeile]


class ThemenakteKapitelQuelle(TypedDict):
    """One numbered source of a chapter: a decision or agenda point of ours,
    an attachment in the Ratsinfo, or an official page."""
    nr: int
    label: str
    title: str | None
    href: str


class ThemenakteKachelFakt(TypedDict):
    """What a chapter tile shows where there is no picture: one short figure
    or date from the chapter's text and what it says."""
    value: str
    label: str


class ThemenakteKapitel(TypedDict):
    """One chapter of "Zum Weiterlesen": the question a reader brings and the
    curated answer, each statement with the numbers of its public sources.
    ``bild`` fills the tile and heads the opened chapter; without one the
    tile shows ``fakt``."""
    key: str
    title: str
    frage: str
    bild: ThemenakteBild | None
    fakt: ThemenakteKachelFakt | None
    teile: list[ThemenakteKapitelTeil]
    quellen: list[ThemenakteKapitelQuelle]


class ThemenakteBeitrag(TypedDict):
    """One speech of the debate. ``text`` is the automatic summary of the
    minutes (a paraphrase, not a quotation); with ``wortlaut`` the passage of
    the minutes is available from ``GET …/themenakte/{key}/debatte`` under
    the same ``nr``. ``href`` opens the minutes at the page of the speech."""
    nr: int
    name: str
    amt: str
    text: str
    seite: int | None
    href: str | None
    wortlaut: bool


class ThemenakteFraktion(TypedDict):
    """One council group in the debate: its curated position (may be empty)
    and its speeches. ``stance`` is ``dafür``, ``dagegen`` or empty."""
    party: str
    stance: str
    position: str
    beitraege: list[ThemenakteBeitrag]


class ThemenakteDebatte(TypedDict):
    """The decisive debate of a topic, bundled by council group. Names and
    groups are those of the day of the session."""
    source_label: str
    href: str
    protokoll_href: str | None
    anzahl: int
    gruppen: list[ThemenakteFraktion]
    ohne_beitrag: list[str]


class ThemenakteStrahlEintrag(TypedDict):
    """One entry of the timeline. ``wann`` leaves out the year of a past
    entry (it stands on the axis): "April", "Rat, 29.06."; a planned one says
    when it is expected. ``zusatz``: outcome and vote, or a note."""
    title: str
    wann: str | None
    zusatz: str | None
    href: str | None
    geplant: bool


class ThemenakteStrahlJahr(TypedDict):
    """One year of the timeline: what happened outside the council
    (``projekt``) and in it (``rat``). ``jahr`` is ``None`` for planned steps
    nobody has named a year for."""
    jahr: str | None
    aktuell: bool
    geplant: bool
    projekt: list[ThemenakteStrahlEintrag]
    rat: list[ThemenakteStrahlEintrag]


class ThemenakteAchsenmarke(TypedDict):
    """A labelled mark on the scale of a series, in percent of its width."""
    label: str
    pos: float


class ThemenakteVerschiebungSchritt(TypedDict):
    """One announcement of a series that moved: what it named (``wert``),
    what happened when (``gesagt``: "angekündigt im Februar 2013"), and the
    stroke on the scale (``von``–``bis`` in percent). The latest one is
    ``aktuell``. ``href`` is the source."""
    gesagt: str
    wert: str
    href: str
    von: float
    bis: float
    aktuell: bool


class ThemenakteVerschiebung(TypedDict):
    """A date (``art`` "dates": strokes from the day of the announcement to
    the date it named, on a time axis) or a figure (``art`` "bars": lengths
    from zero) that was announced several times and moved."""
    title: str
    art: str
    hinweis: str | None
    achse: list[ThemenakteAchsenmarke]
    #: Where today lies on the time axis, in percent; ``None`` for lengths.
    heute: float | None
    schritte: list[ThemenakteVerschiebungSchritt]


class ThemenakteWortlaut(TypedDict):
    nr: int
    wortlaut: str


class ThemenakteWortlaute(TypedDict):
    """The wording of the minutes for the speeches of the debate."""
    beitraege: list[ThemenakteWortlaut]


class ThemenakteParteiZeile(TypedDict):
    """One position of a party in one debate, as the reading register notes
    it (a generated summary). ``als``: the name of that day where the party
    sat in a group of several ("CDU/FW-BFO"). ``href`` is the agenda item,
    ``protokoll_href`` the page of the minutes where the debate begins."""
    date: str
    committee: str
    als: str | None
    satz: str
    href: str
    protokoll_href: str


class ThemenakteParteiHaltung(TypedDict):
    """A party's position across the years, written by hand, each statement
    with the page of the minutes it rests on."""
    stuecke: list[ThemenakteKapitelStueck]
    quellen: list[ThemenakteKapitelQuelle]


class ThemenakteParteiAntwort(TypedDict):
    """One cell of "Wer wofür stand": for it, in part or open, critical."""
    art: Literal["yes", "partly", "no"]
    text: str


class ThemenakteParteiFrage(TypedDict):
    """One column of "Wer wofür stand": a question the council had to answer
    and how it ended."""
    jahr: str
    frage: str
    ausgang: str


class ThemenaktePartei(TypedDict):
    """One party or group on a topic page: in how many debates it spoke
    (``anzahl``, ``von``–``bis`` as years), its position by hand where the
    dossier has one, and its newest lines. ``weitere``: how many more lines
    ``GET …/themenakte/{key}/stimmen`` holds."""
    key: str
    party: str
    anzahl: int
    von: str
    bis: str
    haltung: ThemenakteParteiHaltung | None
    #: One per entry of ``fragen``; ``None`` where the minutes give no answer.
    antworten: list[ThemenakteParteiAntwort | None]
    zeilen: list[ThemenakteParteiZeile]
    weitere: int


class ThemenakteParteien(TypedDict):
    """„Wer wofür stand“: the parties and groups across all debates of the
    reading register (``debatten``, ``von``–``bis`` as years), and the
    council's questions they answered (``fragen``; empty where none are
    curated). ``vor_neuem_rat``: every debate was held before the current
    council took office."""
    debatten: int
    von: str
    bis: str
    vor_neuem_rat: bool
    fragen: list[ThemenakteParteiFrage]
    gruppen: list[ThemenaktePartei]


class ThemenakteParteiZeilen(TypedDict):
    """All lines of one party, newest first."""
    key: str
    zeilen: list[ThemenakteParteiZeile]


class ThemenakteStimmen(TypedDict):
    """Every line of every party and group on a topic page."""
    gruppen: list[ThemenakteParteiZeilen]


class ThemenakteBild(TypedDict):
    """One picture from the documents: ``GET …/themenakte/{key}/bild/{nr}``.
    ``v`` changes with the picture behind the number and belongs in the
    address (``&v=``), because the browser keeps the answer for a month."""
    nr: int
    v: str
    alt: str
    #: One or two words under the small view: "1939", "Entwurf".
    kurz: str | None
    #: A light picture (a map, a drawing on white): the title on it needs a
    #: darker ground than on a photo.
    hell: bool
    #: Credit of this one picture (a freely licensed photo from outside the
    #: documents); the link leaves the site. Empty: ``bildnachweis`` applies.
    nachweis: ThemenakteBildnachweis | None


class ThemenakteBildnachweis(TypedDict):
    """Who made the pictures and which template carries them — or, at one
    picture, its author and licence with the address of its source."""
    text: str
    href: str | None


class ThemenakteStation(TypedDict):
    """One stop of an upcoming point: the session that takes it up."""
    ksinr: int
    committee: str | None
    time: str | None
    top: str
    href: str | None


class ThemenaktePunkt(TypedDict):
    """One upcoming point of the dossier, once per day, with every session
    that takes it up that day. ``antragsteller`` and ``art`` are cut from the
    agenda title ("… (Gruppe X vom 07.12.2026) - Bericht")."""
    matter_key: str
    title: str
    antragsteller: str | None
    art: str | None
    template_number: str | None
    stationen: list[ThemenakteStation]


class ThemenakteAnstehend(TypedDict):
    """A coming day with the dossier's points on public agendas."""
    date: str
    date_label: str
    days: int
    when_label: str
    punkte: list[ThemenaktePunkt]


class ThemenakteGrundlage(TypedDict):
    """What the page was written from: the size of the reading register of
    its dossier (``council/themenakten_grundlage.py``). ``seiten_gelesen``
    counts pages with a text layer that the register covers, each distinct
    page once; ``seiten_doppelt`` are pages that repeat one of another
    attachment, ``seiten_ohne_text`` scans nobody could read. The three add
    up to ``seiten``."""
    debatten: int
    sitzungen: int
    gremien: int
    wortbeitraege: int
    anlagen: int
    seiten: int
    seiten_gelesen: int
    seiten_doppelt: int
    seiten_ohne_text: int


class ThemenakteGrundlagePosition(TypedDict):
    """Who said what in a debate — a generated summary, not a quotation."""
    fraktion: str
    satz: str


class ThemenakteGrundlageDebatte(TypedDict):
    """One debate of the register: a point of a session with its speeches.
    ``href`` is our page of the point (or of the session), ``protokoll_href``
    the minutes at the page where the debate starts (``seite``)."""
    id: str
    date: str
    committee: str
    title: str
    beitraege: int
    worum: str
    positionen: list[ThemenakteGrundlagePosition]
    ergebnis: str | None
    href: str
    protokoll_href: str
    seite: int | None


class ThemenakteGrundlageAbschnitt(TypedDict):
    """What stands on the pages ``von``–``bis`` of an attachment; ``href``
    opens the attachment at ``von``."""
    von: int
    bis: int
    thema: str
    inhalt: str
    href: str


class ThemenakteGrundlageAnlage(TypedDict):
    """One attachment of the register. ``gelesen``: its pages with a text
    layer that the outline covers — 0 for a scan."""
    id: int
    title: str
    art: str | None
    urheber: str | None
    vorlage: str | None
    seiten: int
    gelesen: int
    worum: str
    href: str
    abschnitte: list[ThemenakteGrundlageAbschnitt]


class ThemenakteGrundlageListen(TypedDict):
    """Both lists behind "Grundlage dieser Seite": debates newest first,
    attachments largest first."""
    debatten: list[ThemenakteGrundlageDebatte]
    anlagen: list[ThemenakteGrundlageAnlage]


class ThemenakteUmriss(TypedDict):
    """The outline of a place as a GeoJSON polygon: one closed ring of
    ``[lon, lat]``."""
    type: str
    coordinates: list[list[list[float]]]


class ThemenakteLage(TypedDict):
    """The place of a topic page: the centre and the outline, drawn by hand
    or taken from a development plan. Has the shape of ``EntityGeo``, with the
    outline spelled out."""
    lat: float
    lon: float
    geojson: ThemenakteUmriss
    #: What the outline is, where it is more than the thing itself.
    legende: str | None


class ThemenakteDetail(TypedDict):
    """Public curated topic-page response (``GET /api/council/themenakte/{key}``)."""
    key: str
    page_slug: str
    title: str
    description: str
    stand: str | None
    stand_label: str | None
    leitsatz: str | None
    status_label: str | None
    #: The first half of ``status_label``: what has been reached.
    stand_aktuell: str | None
    bilder: list[ThemenakteBild]
    #: ``nr`` of the picture the page opens with.
    titelbild: int | None
    bildnachweis: ThemenakteBildnachweis | None
    #: The place drawn by hand, where the entity's geocoded outline is wrong.
    lage: ThemenakteLage | None
    kurzfassung: list[str]
    abschnitte: list[ThemenakteAbschnitt]
    steckbrief: list[ThemenakteFakt]
    kapitel: list[ThemenakteKapitel]
    #: "19.12.2026": when the chapters were last held against the documents.
    kapitel_stand_label: str | None
    anstehend: list[ThemenakteAnstehend]
    phasen: list[ThemenaktePhase]
    kennzahlen: list[ThemenakteKennzahl]
    debatte: ThemenakteDebatte | None
    fraktionen: ThemenakteParteien | None
    zeitstrahl: list[ThemenakteStrahlJahr]
    #: What the timeline calls the side outside the council: "Bau".
    projekt_label: str
    verschiebungen: list[ThemenakteVerschiebung]
    zaehler: ThemenakteZaehler
    #: ``None`` for a dossier whose documents and debates were not read through yet.
    grundlage: ThemenakteGrundlage | None
    teilthemen: list[ThemenakteTeilthema]
    beispielfragen: list[str]
    #: The same questions in a few words, for the suggestions; same order.
    beispielfragen_kurz: list[str]
    #: "zur Cäcilienbrücke": the topic in the field of "Frag den Rat".
    frage_zu: str | None


class TopicIntro(TypedDict):
    """The description of a topic, split after its first sentence."""
    lead: str
    rest: str


class TopicMatter(TypedDict):
    """One matter on a topic page: the same template (or motion) through its
    committees. The rows themselves are in ``EntityDetail.decisions``."""
    #: The stations, oldest first — the last one is the state of the matter.
    decision_ids: list[int]
    #: The subject without applicant, "- Bericht" and result suffix.
    title: str
    field: str | None
    #: The largest amount named in the decisions; none where it is a total of
    #: annual accounts or a budget.
    amount_eur: float | None
    #: The short version of the last station, only on topics with a short list.
    text: str | None


class TopicHighlight(TypedDict):
    decision_id: int
    title: str
    text: str


class TopicHighlights(TypedDict):
    #: First year the choice covers; ``None`` = the whole time.
    since: int | None
    items: list[TopicHighlight]


class EntityDetail(TypedDict):
    """Eine Themen-Seite mit allen ihren Beschlüssen und den Aggregaten.

    Festes Literal aus ``CouncilStore.entity_detail``, um ``field_labels`` und
    ``related`` vom Router ergänzt — deshalb vollständig und ohne
    ``NotRequired``. ``merged_from`` trägt den alten Slug, wenn die Seite über
    ein zusammengeführtes Alias erreicht wurde (das Frontend leitet dann um).
    """
    entity: EntityHead
    description: str | None
    geo: EntityGeo | None
    decisions: list[DecisionRow]
    # Entdoppelte Summe der erkannten Beträge, 0 wenn nichts erkannt wurde.
    money: int
    parties: list[str]
    fields: list[EntityFieldCount]
    merged_from: str | None
    # legt der Router dazu
    field_labels: dict[str, str]
    related: list[RelatedEntity]
    # Das Schulprofil, wo das Thema eine Schule der Schulstatistik ist (sonst None).
    school: SchulProfil | None
    #: What the page is built from (``council/topic_page.py``).
    intro: TopicIntro | None
    matters: list[TopicMatter]
    highlights: TopicHighlights | None
    #: Verweis auf eine kuratierte Themenseite (Schalter ``themenseiten``), sonst ``None``.
    themenakte: NotRequired[ThemenakteLink | None]


class Speech(TypedDict):
    """Ein Wortbeitrag aus einem Protokoll."""
    committee: str | None
    session_date: str | None
    agenda_item: str | None
    kind: str | None
    text: str
    #: The item's title without its number, filled in from the agenda where
    #: the protocol breaks off or gives only the number.
    title: str
    ksinr: int
    #: The decision of the agenda item; ``None`` for questions, reports and
    #: everything else without one — then the session is the way on.
    decision_id: int | None


class PersonContact(TypedDict):
    """One way to reach a person, as they gave it themselves."""
    kind: Literal["email", "phone"]
    value: str


class PersonContacts(TypedDict):
    contacts: list[PersonContact]


class PersonStatement(TypedDict):
    """What a person wrote about themselves for their page — their own words,
    not taken from the council's documents."""
    #: A little Markdown: paragraphs, ``## `` headings, lists, bold, italic,
    #: links. Never HTML.
    text: str
    #: Their websites.
    links: list[str]
    #: Which other ways there are — only the kinds. The addresses come from
    #: ``POST /person/{slug}/contact`` when somebody asks for them.
    contact: list[Literal["email", "phone"]]
    #: ``YYYY-MM-DDTHH:MM:SS`` in UTC.
    updated_at: str


class PersonStatementAnswer(TypedDict):
    """``None`` is the usual case: nobody has sent anything yet."""
    statement: PersonStatement | None


class PersonGone(TypedDict):
    """Whether the page of a person is no longer offered. The website asks
    before it renders, so that the page itself answers 410."""
    gone: bool


class SpeechCommittee(TypedDict):
    committee: str
    n: int


class Speeches(TypedDict):
    """Wortbeiträge einer Person (``CouncilStore.wortbeitraege_person``).

    Zwei Zahlen, weil es zwei Dinge sind: ``total`` gilt zum gesetzten
    Gremien-Filter, ``overall`` ist der Bestand der Person über alle Gremien —
    daran hängt die Zeile „N Wortbeiträge" auf der Personen-Seite.
    """
    items: list[Speech]
    total: int
    overall: int
    committees: list[SpeechCommittee]


class PersonCommittee(TypedDict):
    committee: str
    n: int
    chair: bool
    #: First and latest session attended (``YYYY-MM-DD``).
    first: str
    last: str


class PersonSession(TypedDict):
    ksinr: int
    committee: str
    session_date: str


class FactionPhase(TypedDict):
    """Eine Phase der Fraktions-/Gruppenzugehörigkeit aus den
    Anwesenheitslisten — die einzige echte Zeitreihe, denn das
    Ratsinformationssystem überschreibt Fraktionen rückwirkend."""
    label: str
    kind: str
    parties: list[str]
    first: str
    last: str
    n: int


class Affiliation(TypedDict):
    """Die aktuelle Zugehörigkeit eines Mitglieds.

    Genau drei Schlüssel, nicht die sechs der Zeitreihe daneben: Der Kopf der
    Seite nennt die AUFGELÖSTE Zugehörigkeit („FDP/Volt" → FDP), die Zeitreihe
    darunter bleibt quellentreu und erzählt, was die Protokolle damals
    schrieben.
    """
    label: str
    kind: str
    parties: list[str]


class PersonBeforeCouncil(TypedDict):
    """A committee somebody sat in before their first day in the council.
    ``capacity``: for whom (staff, an association, the administration);
    ``None`` where the lists do not say."""
    committee: str
    n: int
    first: str
    last: str
    capacity: str | None


class PersonCouncil(TypedDict):
    """Das Profil eines Mandats- oder beratenden Mitglieds
    (``CouncilStore.member_detail``, ``type`` legt der Router dazu).

    ``kind`` unterscheidet innerhalb dieses Zweigs noch einmal: ``council`` ist
    ein Ratsmandat, ``advisory`` eine beratende Mitwirkung — für die ist die
    Fraktions-Zeitreihe gegenstandslos, ``party``/``current_affiliation``
    bleiben dann leer und ``organisation`` nennt die entsendende Stelle.
    """
    type: Literal["council"]
    name: str
    slug: str
    party: str | None
    current_affiliation: Affiliation | None
    kind: Literal["council", "advisory"]
    organisation: str | None
    n_sessions: int
    active_from: str | None
    active_to: str | None
    faction_timeline: list[FactionPhase]
    ris: Any
    committees: list[PersonCommittee]
    recent: list[PersonSession]
    speeches: list[Speech]
    speeches_total: int
    speeches_committees: list[SpeechCommittee]
    #: The most sessions first; empty for everybody who came straight in.
    before_council: list[PersonBeforeCouncil]


class PersonAdministration(TypedDict):
    """Der schmale Steckbrief einer Verwaltungsperson mit erkanntem Amt
    (``CouncilStore.verwaltung_detail``). ``von``/``bis`` sind die Jahres-Spanne
    der Protokoll-Erwähnungen, KEINE amtliche Amtszeit."""
    type: Literal["administration"]
    name: str
    slug: str
    role: str
    aktiv: bool
    von: str | None
    bis: str | None
    speeches: list[Speech]
    speeches_total: int
    speeches_committees: list[SpeechCommittee]


# Zwei Zustände, unterscheidbar an `type` — als echte Union statt einer Form mit
# lauter NotRequired: Das Frontend rendert zwei verschiedene Ansichten, und
# beide Clients sollen erst nach der Prüfung auf `type` an die Felder kommen.
PersonDetail = PersonCouncil | PersonAdministration


class CommitteeDetail(TypedDict):
    name: str
    next_date: str | None
    next_time: str | None
    decisions_year: int
    #: Sitzungen der letzten zwölf Monate — die MENGE, die ein Abo kostet:
    #: je Sitzung eine Tagesordnungs-Meldung. Wer abonniert, soll das vorher
    #: wissen können; am 08.09.2026 hatten vier Konten binnen fünfzehn
    #: Sekunden alle sechzehn Ausschüsse abonniert.
    sessions_year: int
    #: False for a former name and for a committee that meets in private: a
    #: subscription to it would never report anything.
    subscribable: bool


class Committees(TypedDict):
    committees: list[str]
    details: list[CommitteeDetail]


class PolicyField(TypedDict):
    key: str
    label: str
    count: int


class PolicyFields(TypedDict):
    fields: list[PolicyField]


class PartyFilter(TypedDict):
    parties: Any


class Districts(TypedDict):
    catalog: PlaceCatalogHead
    districts: Any


class PlaceDetail(TypedDict):
    children: Any
    decision_count: Any
    decisions: Any
    place: Any


class DistrictProjectDecision(TypedDict):
    """Ein Beschluss, der zu einem Vorhaben gehört — genug für die Zeile mit Link."""
    id: int
    title: str
    outcome: str | None
    date: str
    committee: str | None


class DistrictProjectUpdate(TypedDict):
    """Der jüngste Beschluss eines Vorhabens — „was war zuletzt im Rat?". Am
    selben Sitzungstag geht ein Beschluss einer Kenntnisnahme vor.
    ``summary`` ist der Kernsatz des Beschlusses (``council_decisions.summary``)
    und fehlt nur, solange das Protokoll noch nicht ausgewertet ist; dann
    bleibt der Titel."""
    decision_id: int
    date: str
    committee: str | None
    title: str
    outcome: str | None
    summary: str | None


class DistrictPlanInfo(TypedDict):
    """Ein Bebauungsplan hinter einem Ort der Art ``bplan``: Nummer, Name und
    die Stationen des Verfahrens aus den offenen Geodaten der Stadt."""
    nr: str
    name: str
    #: ``effective`` (rechtsverbindlich) oder ``in_procedure`` (in Aufstellung).
    status: str
    resolution_date: str | None
    adoption_date: str | None
    effective_date: str | None
    note: str | None
    source: str
    source_url: str


class DistrictProjectLocation(TypedDict):
    """Ein Ort eines Vorhabens auf der Karte — Punkt, bei Straßen die Linie,
    bei Bebauungsplänen (``kind = bplan``) der Geltungsbereich als GeoJSON."""
    slug: str
    name: str
    kind: str
    lat: float
    lon: float
    geometry: Any
    #: Nur bei ``kind = bplan``: der Plan dahinter.
    plan: NotRequired[DistrictPlanInfo]
    #: ``subject`` — dort ändert sich etwas; ``boundary`` — nur Abschnittsgrenze
    #: („Am Schmeel bis Brahmweg"); ``context`` — eine Straße, die das Vorhaben
    #: nur benennt („Quartier Am Schmeel"). Nur ``subject`` trägt eine Linie.
    role: str


class DistrictProject(TypedDict):
    """Ein Vorhaben auf der Tafel „Mein Viertel“ (``council/viertel.py``).

    ``stage`` ist einer von ``idea | planning | decided | building | done |
    rejected``, ``category`` einer von ``housing | traffic | school_childcare |
    green | culture_sport_social | other``. ``when`` ist Menschentext („2027“,
    „ab Kita-Jahr 2026/2027“) oder null — nie geraten.
    """
    id: int
    project_key: str
    place_id: str
    name: str
    what: str
    stage: str
    when: str | None
    category: str
    confidence: int
    first_date: str | None
    last_date: str | None
    report_count: int
    hidden: bool
    reported: bool
    decisions: list[DistrictProjectDecision]
    #: Der jüngste Beschluss samt Kurzfassung; null ohne Beschluss. Optional,
    #: weil ältere Server es nicht kennen.
    latest_update: NotRequired[DistrictProjectUpdate | None]
    locations: list[DistrictProjectLocation]
    #: Abgeleitet aus ``when`` und dem heutigen Datum (``council/viertel_zeitplan.py``):
    #: ``likely_done`` (im Bau, Zeitraum vorbei), ``overdue`` (Planung/beschlossen,
    #: Zeitraum vorbei), ``quiet`` (kein Ende genannt, seit 12 Monaten kein
    #: Beschluss) oder null. Optional, weil ältere Server es nicht kennen.
    schedule: NotRequired[str | None]
    #: Der Satz dazu, fertig zum Anzeigen — Web und App rechnen nichts nach.
    schedule_note: NotRequired[str | None]
    #: Das aus ``when`` gelesene Ende als ISO-Datum, sonst null.
    when_end: NotRequired[str | None]


class DistrictUpcomingItem(TypedDict):
    """Ein Tagesordnungspunkt einer kommenden Sitzung, dessen Titel einen Ort des Viertels nennt."""
    id: int
    ksinr: int
    item_number: str | None
    title: str
    kvonr: int | None
    session_date: str
    session_time: str | None
    committee: str | None
    location: str


class DistrictInvestment(TypedDict):
    """Ein Vorhaben des Investitionsprogramms mit Straßenbezug ins Viertel."""
    programme_year: int
    code: str | None
    label: str
    total_eur: float
    location: str


class DistrictParticipation(TypedDict):
    """Eine laufende Bauleitplan-Beteiligung (planungsbeteiligung.de) mit Ortsbezug
    ins Viertel — und dem Geltungsbereich des Plans als Fläche, wo das Geoportal
    ihn kennt."""
    title: str | None
    place: str | None
    step: str | None
    valid_from: str | None
    valid_until: str | None
    url: str | None
    plan_nrs: list[str]
    #: Polygon/MultiPolygon als GeoJSON — oder ``None``, wenn der Plan (noch)
    #: keinen Umring im Geoportal hat.
    geometry: Any
    lat: float | None
    lon: float | None
    plan_nr: str | None
    #: ``effective`` oder ``in_procedure`` (s. ``DistrictPlanInfo``).
    plan_status: str | None


class DistrictNeighbour(TypedDict):
    place_id: str
    name: str
    count: int


class DistrictClosure(TypedDict):
    """Eine laufende Sperrung der Stadt (Geoportal, Ebene „Aktuelle Sperrungen") im Viertel."""
    id: int
    street: str
    reason: str | None
    kind: int | None
    kind_label: str | None
    valid_from: str | None
    valid_until: str | None
    description: str | None
    #: LineString/MultiLineString als GeoJSON — die Linie auf der Karte.
    geometry: Any
    lat: float | None
    lon: float | None


class DistrictPressItem(TypedDict):
    """Eine Pressemitteilung der Stadt mit Bezug auf das Viertel (council/presse_orte.py)."""
    id: int
    title: str
    date: str | None
    url: str
    teaser: str
    #: Der Ortsname, über den die Mitteilung hierher gehört.
    evidence: str | None
    via: str | None


class DistrictPlan(TypedDict):
    """Ein laufender oder entstehender Plan mit mindestens einem Ort in diesem Ortsbereich."""
    key: str
    title: str
    field_label: str
    status: str
    status_label: str
    #: Bis zu vier Orte, über die der Plan hierher gehört.
    places: list[str]
    place_count: int
    #: Mindestens ein Ort stammt aus der Maßnahmenliste (sonst aus Beschlüssen).
    via_measures: bool


class DistrictRenewalArea(TypedDict):
    """Ein Stadterneuerungsgebiet, von dessen Fläche ein nennenswerter Teil hier liegt."""
    name: str
    start_year: int
    end_year: int
    size_ha: float
    #: Ungerundet in Euro, wie die Stadt es schreibt („22,5 Millionen Euro“).
    funding_eur: int
    own_funds_eur: int
    source: str


class DistrictProjects(TypedDict):
    """``GET /api/districts/{place_id}/projects`` — die Tafel eines Ortsbereichs."""
    place: Any
    projects: list[DistrictProject]
    upcoming: list[DistrictUpcomingItem]
    investments: list[DistrictInvestment]
    participations: list[DistrictParticipation]
    closures: list[DistrictClosure]
    press: list[DistrictPressItem]
    #: „Pläne, die dein Viertel betreffen“ (Schalter ``plaene`` in der Oberfläche).
    plans: NotRequired[list[DistrictPlan]]
    #: Stadterneuerungsgebiete (Schalter ``plaene`` in der Oberfläche).
    renewal_areas: NotRequired[list[DistrictRenewalArea]]
    neighbours: list[DistrictNeighbour]
    #: Wann das Register zuletzt gerechnet wurde — NICHT der Datenstand.
    updated_at: str | None
    #: Der jüngste Sitzungstag, dessen Beschlüsse das Register gesehen hat:
    #: „Beschlüsse bis …". Optional, weil ältere Server es nicht kennen.
    decisions_until: NotRequired[str | None]


class DistrictProjectsOverviewEntry(TypedDict):
    place_id: str
    name: str
    count: int
    last_date: str | None
    #: Vorhaben je Stand (``building``, ``decided``, …) — trägt die Wärmekarte.
    stages: dict[str, int]


class DistrictHighlight(TypedDict):
    """Ein Vorhaben, das stadtweit gerade heraussticht — für die Auswahl-Seite."""
    id: int
    place_id: str
    place_name: str
    name: str
    what: str
    stage: str
    when: str | None
    category: str
    last_date: str | None


class DistrictProjectsOverview(TypedDict):
    """``GET /api/districts/projects`` — alle Ortsbereiche mit Vorhaben-Zahl,
    dazu die Stadtzahlen und die Vorhaben, die gerade herausstechen."""
    districts: list[DistrictProjectsOverviewEntry]
    #: Sichtbare Vorhaben der Stadt, jedes einmal — ein Vorhaben an der
    #: Grenze steht auf zwei Tafeln, zählt hier aber einfach. Daher ist
    #: ``total`` nicht die Summe der ``count`` je Ortsbereich.
    total: int
    #: Je Stand, summiert sich zu ``total`` (alle Stände, auch idea/done/rejected).
    stages: dict[str, int]
    #: Wie viele Tafel-Einträge als Doppel an einer Grenze nicht mitzählen.
    shared: NotRequired[int]
    highlights: list[DistrictHighlight]
    #: Wann das Register zuletzt gerechnet wurde — NICHT der Datenstand.
    updated_at: str | None
    #: Der jüngste Sitzungstag, dessen Beschlüsse das Register gesehen hat.
    decisions_until: NotRequired[str | None]


class DistrictLookupMatch(TypedDict):
    """Ein Treffer der Straßen-/Stadtteilsuche: der Ort und sein Ortsbereich."""
    name: str
    kind: str
    place_id: str
    place_name: str
    count: int


class DistrictLookup(TypedDict):
    """``GET /api/districts/lookup?q=`` — „Ich wohne in der …" → Ortsbereich."""
    matches: list[DistrictLookupMatch]


class DistrictProjectReportOut(TypedDict):
    """``POST``/``DELETE /api/districts/projects/{id}/report``.

    ``hidden`` ist seit 10/2026 die Entscheidung der Redaktion, nicht mehr die
    Zahl der Meldungen — eine Meldung allein blendet nichts aus. Die Form
    bleibt, weil die ausgelieferte iOS-App sie decodiert."""
    ok: bool
    report_count: int
    hidden: bool
    #: Ob das eigene Konto das Vorhaben jetzt gemeldet hat (nach POST true,
    #: nach DELETE false).
    reported: NotRequired[bool]


class AdminDistrictReport(TypedDict):
    """Eine Meldung — ohne Konto: Für die Prüfung zählt der Grund, nicht wer."""
    reason: str | None
    created_at: str


class AdminDistrictReportProject(TypedDict):
    """Das Vorhaben, wie es gerade auf der Tafel steht."""
    id: int
    name: str
    what: str
    stage: str


class AdminDistrictReportGroup(TypedDict):
    """Alle Meldungen zu einem Vorhaben samt Entscheidung der Redaktion."""
    project_key: str
    place_id: str
    place_name: str
    name: str
    count: int
    last_at: str
    reports: list[AdminDistrictReport]
    #: ``hidden`` | ``kept`` | ``None`` (offen).
    verdict: str | None
    note: str | None
    decided_at: str | None
    #: ``None``: Ein späterer Lauf kennt das Vorhaben nicht mehr.
    project: AdminDistrictReportProject | None


class AdminDistrictReports(TypedDict):
    """``GET /api/admin/district-reports`` — die Meldungen aus „Mein Viertel"."""
    groups: list[AdminDistrictReportGroup]
    status: str
    open_count: int


class SessionList(TypedDict):
    count: int
    sessions: list[SessionRow]
    total: int


class ThisWeekNone(TypedDict):
    found: Literal[False]


class ThisWeekFound(TypedDict):
    found: Literal[True]
    decision_id: int
    title: str
    outcome: Beschlussergebnis | None
    committee: str | None
    session_date: str | None
    interest_reason: str


# Eine echte Union statt einer Form mit lauter NotRequired: `found` unterscheidet
# die beiden Fälle, und beide Clients bekommen daraus einen Typ, bei dem der
# Zugriff auf `title` erst NACH der Prüfung auf `found` erlaubt ist.
ThisWeek = ThisWeekFound | ThisWeekNone


class SessionReportPart(TypedDict):
    """A piece of an entry's text. ``party`` marks a party name: both clients
    put the party's dot before it (``council.session_report.party_parts``)."""
    text: str
    party: bool


class SessionReportEntry(TypedDict):
    """One entry of the evening report: what an agenda item was about."""
    #: As on the agenda ("Ö 8.2").
    item_number: str
    label: str
    #: The text, cut at its party names; joined, the parts are the text.
    parts: list[SessionReportPart]
    #: The preliminary result of the item, where the stream gave one.
    result: NotRequired[VideoResult]


class SessionReportOff(TypedDict):
    """An item the council took off the agenda that evening."""
    item_number: str
    title: str
    #: The change in the form of a preliminary result
    #: (``live_agenda.als_videoergebnisse``): removed, postponed or withdrawn.
    result: VideoResult


class SessionReportNone(TypedDict):
    found: Literal[False]


class SessionReportFound(TypedDict):
    """The evening report of the latest council session
    (``council/session_report.py``): the short version in ``chosen``, every
    other entry in agenda order in ``more``."""
    found: Literal[True]
    ksinr: int
    committee: str
    session_date: str
    #: No earlier session has a report: the card introduces itself ("Neu").
    first: bool
    headline: str
    chosen: list[SessionReportEntry]
    more: list[SessionReportEntry]
    off: list[SessionReportOff]


SessionReport = SessionReportFound | SessionReportNone


class SocialReportSession(TypedDict):
    committee: str
    session_date: str


class SocialReportEntry(SessionReportEntry):
    """An entry of the evening report for the social media bot."""
    #: 0–100, how much the item matters to the city (``agenda_item_impact``);
    #: 0 where nobody has rated it.
    impact: int


class SocialReportOff(TypedDict):
    """An item the council took off the agenda that evening."""
    item_number: str
    title: str
    #: The plain-language headline, where the item has one.
    headline: str | None
    #: As the chair said it: "abgesetzt", "vertagt", "zurückgezogen".
    change: str
    impact: int


class SocialReportText(TypedDict):
    label: str
    parts: list[SessionReportPart]


class SocialReportWording(TypedDict):
    """The wording for Instagram (``council/session_instagram.py``)."""
    #: None: the headline of the mail stays.
    headline: str | None
    #: In the order of ``chosen``; None: the text of the mail stays.
    chosen: list[SocialReportText | None]


class SocialSessionReportFound(TypedDict):
    found: Literal[True]
    ksinr: int
    session: SocialReportSession
    headline: str
    chosen: list[SocialReportEntry]
    more: list[SocialReportEntry]
    off: list[SocialReportOff]
    #: None until the wording is written, or when none of it passed the check.
    instagram: SocialReportWording | None


SocialSessionReport = SocialSessionReportFound | SessionReportNone


class DiscoveryOfTheDay(TypedDict):
    """2 Rückgabe-Zweige — was nicht in jedem steht, ist NotRequired."""
    committee: NotRequired[Any]
    decision_id: NotRequired[Any]
    found: bool
    kicker: NotRequired[Any]
    outcome: NotRequired[Any]
    session_date: NotRequired[Any]
    story: NotRequired[Any]
    title: NotRequired[Any]
    vote: NotRequired[Any]


class NumberOfTheWeekAmount(TypedDict):
    kind: Literal["amount"]
    amount_eur: float
    decision_id: int
    title: str
    #: Ein Satz in Alltagssprache, wofür das Geld ist — vom Lauf
    #: ``zahl_der_woche`` („So viel …“) oder, ohne ihn, der erste Satz von
    #: „Lotti erklärt's einfach“. ``None`` ohne beides; dann steht der Titel da.
    sentence: str | None
    session_date: str | None
    window_days: int


class NumberOfTheWeekBudget(TypedDict):
    """Eine Zahl aus dem Haushaltsentwurf, der gerade beraten wird — nur vom
    Lauf ``zahl_der_woche`` und nur mit dem Schalter ``haushaltsentwurf-befunde``."""
    kind: Literal["budget_draft"]
    #: Ohne Vorzeichen — der Satz sagt, ob es fehlt oder ausgegeben wird.
    value: float
    unit: str
    #: Ein Satz in Alltagssprache, beginnt mit „So viel …“.
    sentence: str
    budget_year: int | None
    ksinr: int
    item_number: str
    session_date: str
    committee: str | None
    window_days: int


class NumberOfTheWeekCount(TypedDict):
    kind: Literal["count"]
    count: int
    window_days: int
    #: Erster Tag des gezählten Fensters — Ziel des Links auf die Liste.
    date_from: NotRequired[str]
    #: Seit wann gezählt wird und bis wohin die Protokolle reichen
    #: (``week_number.count_card``); ``None`` nur bei null Beschlüssen.
    sentence: str | None


NumberOfTheWeek = NumberOfTheWeekBudget | NumberOfTheWeekAmount | NumberOfTheWeekCount


class BudgetProductCompany(TypedDict):
    key: str
    name: str
    #: What the city pays the company this year, from the grants list of the plan.
    amount: float | None


class BudgetProductGrant(TypedDict):
    description: str
    amount: float
    #: Name of the budget area that pays it; ``None`` if no task of it is read.
    area: str | None


class BudgetProductSearch(TypedDict):
    """What an everyday word meant (``council/budget_words.py``)."""
    #: The plan's own names for it, e.g. „Personenstandswesen“ for „Standesamt“.
    plan_words: list[str]
    #: ``False`` where they are only the nearest fit: a compound („Kunstrasen“)
    #: or a word not typed to its end.
    plan_words_sure: bool
    #: Municipal companies that do this instead of the city („Schwimmbad“).
    companies: list[BudgetProductCompany]
    #: Grants of the same plan whose task is not in the list.
    grants: list[BudgetProductGrant]


class BudgetProducts(TypedDict):
    coverage_percent: Any
    all_years: Any
    facets: Any
    year: Any
    plan_expenses: Any
    product: Any
    products: Any
    matches: int
    #: Only with ``everyday=true`` and a search word, else ``None``.
    search: BudgetProductSearch | None


class BudgetStaffPlan(TypedDict):
    missing: Any
    groups: Any
    provenance: Provenance
    editions: Any
    totals: Any
    #: {"A": "Beamtinnen und Beamte", "B": …} aus ``council.stellenplan``.
    part_names: dict[str, str]
    rows: Any


class BudgetDraftTotals(TypedDict):
    revenues: float
    expenses: float
    #: ``revenues − expenses`` — das ordentliche Ergebnis.
    result: float


class BudgetDraftSource(TypedDict):
    label: str | None
    url: str | None
    as_of: str | None


class BudgetDraftRow(TypedDict):
    """Eine Zeile in der Form von ``BudgetOverview.years`` — die Übersicht
    zeichnet den Entwurf damit wie einen beschlossenen Plan."""
    area: str
    revenues: float
    expenses: float
    result: float
    is_total: int
    source_url: str | None


class BudgetDraftArea(TypedDict):
    sub_budget_no: int
    area: str
    #: Der Name im Vorjahr, wo er ein anderer war — der Zuschnitt hat sich
    #: dann geändert, und die Veränderung ist nicht nur mehr oder weniger Geld.
    previous_area: str | None
    revenues: float
    expenses: float
    #: ``None``, wenn der Entwurf keine Vorjahresspalte trägt.
    previous_revenues: float | None
    previous_expenses: float | None


class BudgetDraftStep(TypedDict):
    #: ``taxes``, ``grants``, ``reimbursements``, ``other_revenues``,
    #: ``staff``, ``transfers``, ``goods_services``, ``other_expenses``.
    key: str
    side: Literal["revenue", "expense"]
    #: Wirkung auf das ERGEBNIS: mehr Erträge positiv, mehr Aufwendungen negativ.
    change: float


class BudgetDraftBridge(TypedDict):
    start: float
    end: float
    steps: list[BudgetDraftStep]


class BudgetDraftMover(TypedDict):
    #: Je Konto über die ganze Stadt. Teilhaushalt und Name nur, wo das Konto
    #: in genau einem geführt wird.
    sub_budget_no: int | None
    area: str | None
    account_no: str
    label: str
    kind: Literal["revenue", "expense"]
    #: ``None``: Das Konto gibt es im jeweiligen Jahr nicht.
    amount: float | None
    previous: float | None
    change: float


class BudgetDraftOutlook(TypedDict):
    year: int
    #: Was für eine Zahl das ist — gehört an jede Anzeige.
    kind: Literal["actual", "plan", "draft", "financial_plan"]
    result: float


class BudgetDraftSession(TypedDict):
    ksinr: int
    date: str
    time: str | None
    committee: str
    #: Wie viele Punkte zum Haushalt des Entwurfsjahres auf der Tagesordnung stehen.
    items: int


class BudgetDraftSecurityReserve(TypedDict):
    """Die Rechnung des Vorberichts, warum die Rücklage nicht reicht — alle
    Beträge positiv, in Euro."""
    #: Überschussrücklage vor dem laufenden Jahr.
    amount: float
    forecast_year: int
    #: Erwarteter Fehlbedarf des laufenden Jahres.
    forecast_deficit: float
    remaining: float
    #: ISO-Datum des Stands von ``remaining``.
    remaining_as_of: str
    #: Fehlbedarf des Entwurfs im JAHRESERGEBNIS (ordentlich plus außerordentlich).
    draft_deficit: float
    uncovered: float


class BudgetDraftSecurityYear(TypedDict):
    year: int
    #: Negativ = Fehlbedarf.
    deficit: float
    revenue_measures: float
    expense_measures: float
    relief: float
    deficit_after: float


class BudgetDraftSecurityAmount(TypedDict):
    year: int
    amount: float


class BudgetDraftSecurityMeasure(TypedDict):
    #: Nummer der Maßnahme im Konzept, z. B. „HSK27_20.40".
    code: str
    label: str
    #: Was sie verbessert: Erträge oder Aufwendungen des Ergebnishaushalts,
    #: Ein- oder Auszahlungen des Finanzhaushalts.
    kind: Literal["revenue", "expense", "receipts", "payments"]
    amounts: list[BudgetDraftSecurityAmount]


class BudgetDraftSecurityConcept(TypedDict):
    source: BudgetDraftSource
    years: list[BudgetDraftSecurityYear]
    #: Die einzelnen Maßnahmen (Anlage 1) — leer, wenn die Liste fehlt oder
    #: nicht auf die Tabelle aufgeht.
    measures: list[BudgetDraftSecurityMeasure]


class BudgetDraftSecurity(TypedDict):
    """Haushaltssicherung (``council/budget_security.py``): der wörtliche Satz
    des Vorberichts, seine Rechnung und die Tabelle des Sicherungskonzepts."""
    statement: str
    source: BudgetDraftSource
    reserve: BudgetDraftSecurityReserve | None
    concept: BudgetDraftSecurityConcept | None


class BudgetDraftInvestments(TypedDict):
    #: Auszahlungen für Investitionstätigkeit im Entwurfsjahr (Finanzhaushalt).
    payments: float
    #: Vorhaben im Investitionsprogramm — 0, wenn es (noch) nicht vorliegt.
    measures: int


class BudgetDraftStaff(TypedDict):
    part: Literal["A", "B"]
    positions: float
    previous_positions: float | None


class BudgetDraftFee(TypedDict):
    key: str
    label: str
    amount: float
    unit: str | None
    previous: float | None


class BudgetDraft(TypedDict):
    """Der Haushaltsentwurf, solange es für sein Jahr keinen beschlossenen
    Plan gibt (``council/budget_draft.py``). Ohne offenen Entwurf ist ``year``
    ``None`` und jede Liste leer — die Form bleibt dieselbe."""
    year: int | None
    previous_year: int | None
    #: Der Tag (ISO), an dem der Rat den Haushalt beschlossen hat — die Zahlen
    #: bleiben bis zum veröffentlichten Plan die des Entwurfs.
    adopted_on: str | None
    source: BudgetDraftSource | None
    rows: list[BudgetDraftRow]
    totals: BudgetDraftTotals | None
    #: Der BESCHLOSSENE Plan des Vorjahres.
    previous: BudgetDraftTotals | None
    areas: list[BudgetDraftArea]
    bridge: BudgetDraftBridge | None
    movers: list[BudgetDraftMover]
    outlook: list[BudgetDraftOutlook]
    #: Die nächsten Sitzungen, auf deren Tagesordnung der Entwurf steht.
    upcoming: list[BudgetDraftSession]
    #: ``None``, solange der Vorbericht keine Haushaltssicherung nennt.
    security: BudgetDraftSecurity | None
    investments: BudgetDraftInvestments | None
    staff: list[BudgetDraftStaff] | None
    fees: list[BudgetDraftFee] | None


class BudgetExecution(TypedDict):
    scope_note: Any
    #: Drei feste Nachschlagewerke aus ``council.budget_execution``:
    #: der Erklärsatz je Plan-Grundlage, die Namen der Haushalte und die
    #: der Ergebnisarten. Alle drei sind dort ``dict[str, str]``.
    plan_basis_note: dict[str, str]
    budget_names: dict[str, str]
    kind_names: dict[str, str]
    editions: Any
    reporting_dates: list[Any]
    totals: Any
    rows: Any
    provenance: Provenance


class BudgetAuditReports(TypedDict):
    findings: list[Any]
    years: Any
    legend: Any
    without_report: list[Any]


class BudgetGroup(TypedDict):
    cross_check: Any
    provenance: Provenance
    years: Any
    consolidated: list[Any]
    items: Any
    entity: list[Any]


class HoldingsHandbookRule(TypedDict):
    """Eine Regel des Handbuchs Beteiligungen als Kurzfassung für die Seite."""
    key: str
    title: str
    summary: str
    #: Seiten der Broschüre, z. B. „S. 14–16".
    pages: str


class HoldingsHandbook(TypedDict):
    """Das Handbuch Beteiligungen der Stadt (``council/shareholding_handbook.py``):
    Fundstelle samt Ratsbeschluss und die Regeln, die die Seite zeigt."""
    title: str
    version: str
    adopted_date: str
    adopted_template: str
    adopted_decision_id: int
    url: str
    rules: list[HoldingsHandbookRule]


class HoldingForecastStation(TypedDict):
    """Ein Quartalsbericht: Plan und Hochrechnung zu einem Stichtag.

    Beträge in Euro (auch wo der Bericht in TEUR rechnet, ``rounded``).
    ``plan_kind`` sagt, welcher Plan es ist: ``original`` (nicht als geändert
    bezeichnet) oder ``adjusted``; ``None``, wo der Bericht es nicht nennt.
    ``plan_other`` ist der zweite Planwert des Seitentexts (VWG). Nie
    verrechnet — die Seite stellt Plan und Hochrechnung nebeneinander."""
    as_of: str
    quarter: int
    plan: float
    plan_kind: str | None
    forecast: float
    plan_other: float | None
    plan_other_kind: str | None
    rounded: bool
    conflict_note: str | None
    statement: str | None
    template_number: str
    herkunft_id: int | None


class HoldingForecastActual(TypedDict):
    """Das Ist laut Abschluss. ``source``: ``annual_accounts`` oder
    ``holdings_report`` (Beteiligungsbericht)."""
    value: float
    source: str
    herkunft_id: int | None


class HoldingForecastYear(TypedDict):
    """Ein Unternehmen im jüngsten Jahr mit Quartalsbericht: drei getrennte
    Stationen — Plan und Hochrechnungen (``stations``, je Stichtag eine), das
    Ist (``actual``, nur aus dem Abschluss). ``basis`` ist ``result``
    (Jahresergebnis) oder ``subsidy_need`` (Gesamtzuschussbedarf der VWG,
    dort ohne ``actual`` und mit ``actual_note``)."""
    company: str
    year: int
    basis: str
    stations: list[HoldingForecastStation]
    actual: HoldingForecastActual | None
    actual_note: str | None


class BudgetHoldings(TypedDict):
    #: Plan und Hochrechnungen aus den Quartalsberichten, je Unternehmen das
    #: jüngste Jahr (Gesellschaften und Eigenbetriebe).
    forecasts: list[HoldingForecastYear]
    report_years: Any
    owners: Any
    #: Je Gesellschaft zusätzlich ``board_term`` (aus welcher Ratsperiode die
    #: Besetzung im Bericht stammt, mit ``note``, wenn sie abgelaufen ist) und
    #: ``handbook_scope`` (gilt das Handbuch Beteiligungen, und wie — S. 10).
    companies: list[Any]
    provenance: Provenance
    years: list[Any]
    indicators: Any
    group_comparison: Any
    people: list[Any]
    texts: Any
    handbook: HoldingsHandbook


class FinanceBudgetRow(TypedDict):
    """Eine Investitionszeile des Gesamtfinanzhaushalts (Anlage 006).

    ``kind`` trennt den Ansatz des Planjahres (``budget``) von der
    Finanzplanung (``financial_plan``); ``plan_budget_year`` sagt, aus welchem
    Plan die Zahl stammt. ``role`` ist nur bei den Summen und dem Saldo
    gesetzt, die übrigen Zeilen sind die Auszahlungs- und Einzahlungsarten."""
    plan_budget_year: int
    year: int
    kind: str
    nr: int
    label: str
    role: str | None
    amount: float
    is_total: int
    herkunft_id: int | None


class BudgetNote(TypedDict):
    """Ein Abschnitt des Vorberichts zu einem Teilhaushalt, im Wortlaut.

    ``kind``: ``result`` (Abschnitt 2.4.2.x, Ergebnishaushalt) oder
    ``investments`` (3.2.2.x). ``text`` sind Absätze, getrennt durch eine
    Leerzeile — ohne die Tabellen und Grafiken des Originals."""
    budget_year: int
    sub_budget_no: int
    kind: str
    title: str
    text: str
    page: int | None
    herkunft_id: int | None


class BudgetMeasureReport(TypedDict):
    """Ein eingelesener Budgetbericht: Stichtag, Vorlage, Zahl der Maßnahmen
    und die Summen der Auszahlungen (Ansatz, Prognose zum Jahresende)."""
    as_of: str
    budget_year: int
    template_number: str | None
    n: int
    planned: float | None
    forecast: float | None


class BudgetMeasure(TypedDict):
    """Eine Investitionsmaßnahme im Budgetbericht. ``kind``: ``A`` Auszahlung,
    ``E`` Einzahlung. ``measure_no`` ist die I10-Nummer (bei einem Bereich
    „… bis …" die erste, ``measure_no_to`` die letzte) und kann fehlen.
    ``note`` ist die Erläuterung der Verwaltung im Wortlaut."""
    seq: int
    measure_no: str | None
    measure_no_to: str | None
    name: str
    kind: str
    planned: float | None
    forecast: float | None
    carryover: float | None
    note: str | None
    herkunft_id: int | None


class BudgetMeasures(TypedDict):
    reports: list[BudgetMeasureReport]
    as_of: str | None
    measures: list[BudgetMeasure]
    provenance: Provenance


class PrefaceFigure(TypedDict):
    """Ein Wert aus dem Vorbericht. ``variant``: ``actual`` (Ist),
    ``prior_budget`` (Plan des Vorjahres), ``forecast`` (Prognose der
    Kämmerei), ``budget`` (Ansatz des Planjahres), ``financial_plan``."""
    series: str
    year: int
    variant: str
    amount: float
    page: int | None
    herkunft_id: int | None


class PrefacePlan(TypedDict):
    plan_budget_year: int
    figures: list[PrefaceFigure]


class BudgetPrefaceFigures(TypedDict):
    plans: list[PrefacePlan]
    provenance: Provenance


class BudgetNotes(TypedDict):
    notes: list[BudgetNote]
    provenance: Provenance


class GrantRow(TypedDict):
    """Ein Zuschuss an Dritte aus der Übersicht in Anlage 003.

    ``description`` ist die Spalte „Beschreibung der Zuwendung" und nennt
    meist den Empfänger („Zuschuss Reparaturrat"), ``note`` die Erläuterung.
    ``amount`` ist der Ansatz im Planjahr, ``amount_prior`` der im Vorjahr —
    beide aus demselben Plan. ``cash``: 1 bar, 0 unbar, ``None`` ohne Angabe
    (2019 führt die Spalte nicht). ``lfd_nr`` ist die Nummer der Stadt und
    nicht eindeutig; die Reihenfolge ist ``seq``."""
    budget_year: int
    seq: int
    lfd_nr: int
    sub_budget_no: int
    product_no: str | None
    product_name: str | None
    description: str
    amount_prior: float | None
    amount: float | None
    note: str | None
    cash: int | None
    herkunft_id: int | None


class GrantTotal(TypedDict):
    """Je Plan und Teilhaushalt: Zahl und Summe der Zuschüsse im Planjahr."""
    budget_year: int
    sub_budget_no: int
    n: int
    amount: float


class GrantTemplate(TypedDict):
    """Eine Ratsvorlage zu Fördergeld (``council/foerder_vorlagen.py``) mit
    ihrer LETZTEN Beratung: Datum, Gremium, Ergebnis, Beschluss-Id für den
    Link. ``basis`` nur an einem Vorhaben: ``amount`` (Betrag und Name stehen
    im Text) oder ``title`` (der Vorlagentitel steht im Titel des Vorhabens)."""
    template_number: str
    title: str
    decision_id: int | None
    date: str | None
    committee: str | None
    outcome: str | None
    basis: NotRequired[str]


class GrantReceivedRow(TypedDict):
    """Ein gefördertes Vorhaben der Stadt oder einer Gesellschaft.

    ``funder`` ist „EU" oder das Bundesressort (BMV, BMWE …),
    ``amount_granted`` der bewilligte Unionsbeitrag bzw. Bundesanteil — nicht
    das Ausgezahlte. ``amount_total`` (förderfähige bzw. Gesamtkosten) führen
    nur die EU-Listen. ``recipient`` steht so in der Liste, ``recipient_key``
    ist der Schlüssel aus ``council/foerdermittel.EMPFAENGER``."""
    source: str
    source_id: str
    period: str | None
    recipient: str
    recipient_key: str
    title: str
    summary: str | None
    funder: str
    program: str | None
    amount_total: float | None
    amount_granted: float | None
    start: str | None
    end: str | None
    herkunft_id: int | None
    templates: list[GrantTemplate]


class GrantReceivedList(TypedDict):
    """Eine eingelesene Liste: EU je Fonds und Förderperiode, dazu der
    Förderkatalog. ``list_as_of`` ist der Datenstand der Liste."""
    source: str
    period: str | None
    list_as_of: str | None
    list_url: str | None
    n: int
    amount: float


class GrantReceivedTotal(TypedDict):
    """Je Geber (``eu`` oder ``bund``): Zahl der Vorhaben und bewilligte Summe."""
    group: str
    n: int
    amount: float


class BudgetGrantsReceived(TypedDict):
    rows: list[GrantReceivedRow]
    #: Förderanträge und Bewerbungen, die der Rat beraten hat — jüngste zuerst.
    #: Ein Antrag ist keine Bewilligung.
    applications: list[GrantTemplate]
    lists: list[GrantReceivedList]
    totals: list[GrantReceivedTotal]
    recipients: dict[str, str]
    provenance: Provenance


class FederalCity(TypedDict):
    """Eine Stadt der Vergleichsgruppe in einem Jahr. ``key`` ist der
    Gemeindeschlüssel (AGS), ``population`` die Einwohnerzahl desselben
    Jahres aus demselben Portal."""
    key: str
    city: str
    value: float
    population: float | None
    lower_saxony: bool
    is_oldenburg: bool


class FederalStats(TypedDict):
    n: int
    zero: int
    min: float | None
    p25: float | None
    median: float | None
    p75: float | None
    max: float | None


class FederalYear(TypedDict):
    year: int
    oldenburg: float | None
    stats: FederalStats
    cities: list[FederalCity]


class FederalIndicator(TypedDict):
    key: str
    label: str
    unit: str
    years: list[FederalYear]


class FederalGroup(TypedDict):
    """Die Regel der Vergleichsgruppe: kreisfreie Städte zwischen
    ``population_min`` und ``population_max`` Einwohner*innen, dazu alle
    Niedersachsens. ``n`` Städte, davon ``lower_saxony`` in Niedersachsen."""
    population_min: int
    population_max: int
    n: int
    lower_saxony: int


class CityDebt(TypedDict):
    """Die Schulden einer Stadt zum 31.12. — ``debt_core`` im Kernhaushalt,
    ``debt_entities`` in den Einrichtungen, die ihr zu 100 % gehören, beides
    in Euro und je Einwohner*in (Einwohner am 30.06. desselben Jahres)."""
    key: str
    city: str
    is_oldenburg: bool
    population: float | None
    debt_core: float | None
    debt_entities: float | None
    core_per_capita: float | None
    entities_per_capita: float | None


class CityDebtYear(TypedDict):
    year: int
    cities: list[CityDebt]


class BudgetDebtComparison(TypedDict):
    years: list[CityDebtYear]
    provenance: Provenance


class BudgetFederalComparison(TypedDict):
    indicators: list[FederalIndicator]
    group: FederalGroup
    provenance: Provenance


class BudgetGrants(TypedDict):
    years: list[int]
    year: int | None
    rows: list[GrantRow]
    totals: list[GrantTotal]
    provenance: Provenance


class BudgetInvestments(TypedDict):
    financial_budget: list[Any]
    investments: list[Any]
    provenance: Provenance
    years: Any
    sub_budgets: list[Any]
    finance_budget: NotRequired[list[FinanceBudgetRow]]


class BudgetInvestmentProgram(TypedDict):
    totals: list[Any]
    provenance: Provenance
    years: Any
    measures: list[Any]
    sub_budgets: list[Any]
    #: Measures over ALL years, also when ``year`` cuts the rows to one.
    measure_count: int


class DataLayer(TypedDict):
    """Eine Datenschicht des Haushalts und ihr Stand (``finanzquellen.datenstand``).

    Die Werte kommen aus dem Bestand, nicht aus einer gepflegten Liste — eine
    Angabe, die jemand von Hand nachziehen müsste, wäre genau die, die
    veraltet.

    ``unit`` und ``einheiten_voll`` sind ``None``, wo eine Schicht gar nicht in
    Einheiten zerfällt (am echten Bestand nachgemessen, nicht geraten).
    """
    key: str
    label: str
    was: str
    tabelle: str
    #: Woher die Zahlen stammen (``city``, ``ris``, ``lsn``) …
    herkunft: str
    #: … und dasselbe als Klartext für die Seite.
    source: str
    #: Holt ein Cron die Schicht von selbst, oder muss jemand nachhelfen?
    automatisch: bool
    jahrgaenge: list[int]
    luecken: list[int]
    #: Wie die Einheiten heißen, in die ein Jahrgang zerfällt (Teilhaushalte,
    #: Ebenen) — ``None``, wo es keine gibt.
    unit: str | None
    #: Je Jahrgang die Zahl der Einheiten. Schlüssel ist das Jahr als Text,
    #: weil JSON keine Zahlen als Schlüssel kennt.
    einheiten: dict[str, int]
    einheiten_voll: int | None
    teilweise: list[int]
    neuester: int | None
    #: Jahrgänge, die noch fehlen, und die davon schon überfällig sind.
    offen: list[int]
    ueberfaellig: list[int]
    naechster_jahrgang: int
    naechster_ab: str
    erwarteter_monat: int
    #: Der Monatsname dazu — hängt der Router an.
    month_name: str


class SourceStatsLayer(TypedDict):
    """Eine Datenschicht (oder mehrere, die dieselben Tabellen füllen)."""
    keys: list[str]
    labels: list[str]
    sources: list[str]
    tables: int
    rows: int
    numbers: int
    documents: int


class SourceStatsOther(TypedDict):
    tables: int
    rows: int
    numbers: int
    documents: int


class SourceStatsSource(TypedDict):
    kind: str
    label: str
    documents: int


class BudgetSourceStats(TypedDict):
    """Woher die Zahlen kommen (``council/quellenzahlen.py``). ``numbers``
    zählt numerische Zellen ohne Schlüssel (Jahre, Seiten, Kennungen);
    ``documents`` eigenständige Belege; ``citations`` Belegstellen;
    ``probe_kinds``/``probe_runs`` die bestandenen Proben beim Einlesen."""
    numbers: int
    rows: int
    tables: int
    documents: int
    citations: int
    probe_kinds: int
    probe_runs: int
    sources: list[SourceStatsSource]
    layers: list[SourceStatsLayer]
    other: SourceStatsOther


class BudgetDataState(TypedDict):
    today: str
    layers: list[DataLayer]


class BudgetDocuments(TypedDict):
    documents: Any
    editions: Any


class BudgetPath(TypedDict):
    rounds: Any


class BudgetDispute(TypedDict):
    rounds: Any


class BudgetAmendmentLists(TypedDict):
    provenance: Provenance
    totals: Any
    rows: Any
    # Der FINANZhaushalt, seit 08/2026. Eigene Schlüssel statt einer
    # gemeinsamen Liste mit Marke: Die Zeilen haben eine andere Form (fünf
    # Betragsspalten statt zwei, dazu der Investitionscode).
    #
    # Wer hier einen Schlüssel vergisst, merkt es nicht am Fehler, sondern am
    # LEEREN Feld: Die Antwortform ist zugleich das Response-Model, und
    # FastAPI schneidet weg, was nicht darinsteht. Genau so verschwanden diese
    # beiden beim ersten Anlauf lautlos aus einer sonst korrekten Antwort.
    cash_budget_totals: Any
    cash_budget_rows: Any


class DecisionList(TypedDict):
    decisions: list[DecisionRow]
    total: int
    # Treffer in der jeweils anderen Kategorie (z. B. Berichte bei Filter
    # „Beschlüsse“), damit die Oberfläche direkt umschalten anbieten kann.
    other_category_total: NotRequired[int]
    # Falls nur ein Tippfehler-Rückfall („Flierghorst“ → „Fliegerhorst“)
    # Treffer fand — transparent für den Hinweis über der Liste.
    corrected_query: NotRequired[str | None]
    #: Topic pages the search words name, above the hits of the first page.
    topics: NotRequired[list[PublicSearchTopic]]
    #: Only with ``group=matter``: number of matters — what the pages count.
    #: ``total`` stays the number of decisions.
    matters_total: NotRequired[int]
    #: Only with ``group=matter``, on the first page: the curated topic page
    #: the words mean.
    topic_page: NotRequired[SearchTopicPage | None]


class PartyOpinions(TypedDict):
    without_speeches: Any
    parties: Any


class DebateHint(TypedDict):
    """Ein Wortbeitrag im Baustein „Aus den Ratsdebatten“ — dieselbe Form wie
    ``debates`` im Quellen-Ereignis der KI-Frage (``_debatten_kompakt``)."""
    id: int | None
    speaker: str | None
    party: str | None
    kind: str | None
    agenda_item: str | None
    excerpt: str
    committee: str | None
    date: str | None
    minutes_url: str | None
    minutes_page: int | None


class DebatesMore(TypedDict):
    debates: list[DebateHint]


class QaShareToken(TypedDict):
    token: str


class ResearchStarted(TypedDict):
    # None heißt: unbegrenzt, der Client zeigt dann keinen Zähler.
    remaining: int | None
    job_id: str


class ResearchJobHead(TypedDict):
    """Der jüngste Recherche-Job eines Kontos — sechs Spalten, fester SELECT.

    Damit findet der Client nach einer Navigation oder einem App-Neustart
    einen laufenden Job wieder, ohne sich die ID gemerkt zu haben. Der volle
    Stand kommt danach über ``ResearchSnapshot``.

    ``id`` ist eine ZEICHENKETTE, kein Zähler: ein unerratbares Token, weil
    die Adresse eines Berichts sonst zu raten wäre.
    """
    id: str
    question: str
    status: str
    seen: int
    created: str
    updated: str


class ResearchCurrent(TypedDict):
    remaining: int | None
    job: ResearchJobHead | None


class ResearchStopped(TypedDict):
    facets_done: int
    facets_total: int
    partial_report_possible: bool


class QaExampleSession(TypedDict):
    """Eine Sitzung als Anlass für eine frische Beispielfrage.

    ``top_titel`` ist der wichtigste Beschluss der Sitzung, vom Server bereits
    auf den Gegenstand eingedampft; ``n`` sagt, wie viele Beschlüsse die
    Sitzung überhaupt hat.
    """
    committee: str
    session_date: str
    n: int
    top_titel: str | None


class QaExamples(TypedDict):
    #: Ausgeschrieben statt ``Any``, und das ist kein Schönheitsdienst: Die App
    #: las die Liste unter dem Namen ``sitzungen`` statt ``sessions`` — seit
    #: der Einführung des Endpunkts (#950). Der Aufruf steht unter ``try?``,
    #: das Decodieren scheiterte also still, und die App zeigte immer nur ihre
    #: eingebauten Beispiele. `scripts/ios_vertrag.py` rechnet die Bindung aus
    #: der Aufrufstelle aus — aber nur, wenn der Vertrag etwas über den Inhalt
    #: behauptet. Gegen ``Any`` kann es nichts prüfen.
    #:
    #: Seit 22.11.2026 liest nur noch die ausgelieferte App diese Liste; Web
    #: und neue App-Builds nehmen ``questions``. Weg kann sie, sobald
    #: ``APP_MIN_BUILD`` über dem Build steht, der ``questions`` liest.
    sessions: list[QaExampleSession]
    #: Die kuratierte Top 20 aus ``council/example_questions.py``, in der
    #: Reihenfolge, in der die Clients sie durchrotieren.
    questions: list[str]


class FollowStationPage(TypedDict):
    """Where a station of a followed template stands on Ratslotse: a decision,
    an agenda item, or — with neither — just the session."""
    ksinr: int
    decision_id: int | None
    item_number: str | None
    #: What was decided there; ``DeliberationStop.result`` only names the kind
    #: of deliberation ("Vorberatung", "Entscheidung").
    outcome: Beschlussergebnis | None
    #: Without minutes the outcome is still to come.
    has_protocol: bool


class TemplateFollow(TypedDict):
    """Ein verfolgter Vorgang samt Stand seiner Beratungsfolge.

    Die ersten sechs Felder sind die Spalten aus ``template_follows``, die
    drei darunter rechnet der Router je Vorgang aus. ``naechste`` und
    ``letzte`` heißen bewusst weiter deutsch: Die App liest sie so, und ein
    Umbenennen ohne Nachzug dort wäre ein stiller Ausfall.
    """
    id: int
    kvonr: int
    template_number: str | None
    title: str | None
    created_at: str
    notified_at: str | None
    url: str
    n_stationen: int
    #: Die nächste Station mit Datum in der Zukunft — ``None``, wenn keine
    #: mehr aussteht.
    naechste: DeliberationStop | None
    #: Die jüngste Station bis heute.
    letzte: DeliberationStop | None
    #: The title without applicant and kind of deliberation (12/2026).
    matter_title: str
    last_page: FollowStationPage | None
    next_page: FollowStationPage | None


class TemplateFollows(TypedDict):
    follows: list[TemplateFollow]


class TemplateFollowed(TypedDict):
    following: bool
    kvonr: int


class TemplateUnfollowed(TypedDict):
    following: bool
    kvonr: int


class MoneyByField(TypedDict):
    """Erkanntes Volumen je Themenfeld (``CouncilStore.money_by_field``)."""
    field: str
    n: int
    total: int


class Finances(TypedDict):
    by_field: list[MoneyByField]
    decisions: list[DecisionRow]
    #: {Themenfeld-Schlüssel: Klartext} aus ``council.topics.POLICY_FIELDS``.
    field_labels: dict[str, str]


# --- Trends: counted over the years (app/trends_page.py) ------------------------

class TrendItem(TypedDict):
    """An agenda item, shortened to its subject."""
    title: str
    date: str
    committee: str
    ksinr: int
    #: ``None`` when the minutes name an item the agenda does not have.
    item_number: str | None


class TrendTopic(TypedDict):
    label: str
    #: Policy field, as in :class:`TrendField`: gives the topic its colour.
    field: str
    #: Sessions with the topic per half-year, oldest first, the running one last.
    counts: list[int]
    now: int
    #: The same six months a year earlier.
    year_ago: int
    #: Per half-year of ``counts`` what stood there most often, up to two subjects.
    subjects: list[list[TrendItem]]
    #: Newest first, each matter once.
    items: list[TrendItem]


class TrendSuggestion(TypedDict):
    word: str
    field: str | None


class TrendNewWord(TypedDict):
    year: int
    word: str
    field: str
    #: The session in which it came up first.
    first_date: str | None
    first_committee: str | None


class TrendDecision(TypedDict):
    decision_id: int
    title: str
    date: str


class TrendField(TypedDict):
    field: str
    label: str
    votes: int
    #: Votes that were not unanimous.
    divided: int
    #: The newest of those.
    latest: list[TrendDecision]


class TrendVote(TrendDecision):
    no_votes: int


class TrendDebate(TrendItem):
    contributions: int
    #: How many people they came from.
    speakers: int
    #: Contributions per person, most first, without names.
    per_speaker: list[int]
    field: str | None
    #: As in ``council_decisions.outcome``; ``None`` where nothing is recorded.
    outcome: str | None


class TrendTopicLink(TypedDict):
    slug: str
    name: str


class TrendSheet(TrendDecision):
    committee: str
    outcome: Literal["accepted", "rejected"]
    vote: str | None
    #: ``None`` where the minutes only say "mehrheitlich".
    no_votes: int | None
    #: The first sentence of the short version, written by a language model.
    text: str
    #: The sentence that says what it still depends on.
    condition: str | None
    #: The place or project in its title, where the council dealt with it more often.
    topic: TrendTopicLink | None


class TrendPile(TypedDict):
    """The latest decisions of one policy field that weigh most, the heaviest first."""
    field: str
    label: str
    sheets: list[TrendSheet]


class TrendLayer(TypedDict):
    #: ``None``: all other fields together.
    field: str | None
    #: One number per year from ``first_year`` to ``last_year``.
    counts: list[int]
    #: All of them, also from before ``first_year``.
    total: int


class TrendSubject(TypedDict):
    """A place or project and what was decided or reported on it, year by year."""
    slug: str
    name: str
    #: As many as the page of the subject lists, also from before ``first_year``.
    total: int
    years: int
    #: Most frequent field first, the rest last.
    layers: list[TrendLayer]
    #: Per year one matter it was about, ``None`` for a year without any.
    examples: list[TrendDecision | None]


class TrendLongestEvening(TypedDict):
    minutes: int
    date: str
    ksinr: int


class TrendEvening(TypedDict):
    year: int
    #: Median length of the council's sessions of that year.
    minutes: int
    sessions: int
    longest: TrendLongestEvening


class TrendVoice(TypedDict):
    """One of two decisions on the same matter."""
    decision_id: int
    date: str
    committee: str
    outcome: Literal["accepted", "rejected"]


class TrendTurn(TypedDict):
    """A template on which the council decided other than its committee."""
    title: str
    committee: TrendVoice
    council: TrendVoice


class TrendFollows(TypedDict):
    """Templates a committee and then the council voted on."""
    since_year: int
    templates: int
    #: Adopted by both, rejected by both.
    accepted: int
    rejected: int
    #: Newest first.
    turns: list[TrendTurn]


class TrendSecondTry(TypedDict):
    """A matter the council first rejected and later adopted, chosen by hand."""
    title: str
    note: str
    rejected: TrendVoice
    accepted: TrendVoice


class TrendWordChange(TypedDict):
    """Two words for much the same thing: minutes per year that hold them."""
    before: str
    after: str
    before_counts: list[int]
    after_counts: list[int]
    #: From this year on the new word was never behind again.
    since: int | None


class TrendWord(TypedDict):
    word: str
    #: ``None`` when the word belongs to no single field.
    field: str | None
    first_year: int
    #: Sessions per year with the word on the agenda.
    agenda: list[int]
    #: Contributions per year that hold it, from the minutes.
    debate: list[int]
    #: Per year one matter behind the number: what stood there most often.
    agenda_examples: list[str | None]
    debate_examples: list[str | None]
    #: Other forms that were counted, most frequent first.
    forms: list[str]
    #: Day of the latest session with minutes.
    minutes_until: str | None


class TrendWordSession(TypedDict):
    date: str
    committee: str
    ksinr: int
    item_number: str | None


class TrendWordStart(TypedDict):
    """What the word search needs before the first word is typed."""
    suggestions: list[TrendSuggestion]
    #: The history of the first of them: the card then needs no second request.
    first_word: TrendWord
    new_words: list[TrendNewWord]


class TrendsOverview(TrendWordStart):
    #: First day of the running half-year.
    since: str
    #: Last day of each half-year of the curves (``TrendTopic.counts``).
    curve_ends: list[str]
    first_year: int
    last_year: int
    rising: list[TrendTopic]
    falling: list[TrendTopic]
    votes_since: str
    votes: int
    divided: int
    fields: list[TrendField]
    contested: list[TrendVote]
    debates: list[TrendDebate]
    subjects: list[TrendSubject]
    evenings: list[TrendEvening]
    #: ``None`` as long as no template was before both.
    follows: TrendFollows | None
    second_tries: list[TrendSecondTry]
    word_changes: list[TrendWordChange]
    piles: list[TrendPile]


class TrendWordItem(TrendItem):
    #: Contributions with the word; ``None`` for the agenda.
    contributions: int | None
    #: Every session of the year with this subject, newest first. Over all
    #: items these are the sessions the column counts.
    sessions: list[TrendWordSession]


class TrendWordItems(TypedDict):
    word: str
    source: Literal["agenda", "debate"]
    year: int
    items: list[TrendWordItem]


class PolicyFieldRecaps(TypedDict):
    recaps: Any


class Entities(TypedDict):
    entities: Any


class CityMapPoint(TypedDict):
    """Ein Punkt der Stadtkarte (``CouncilStore.city_map_points``).

    Zwei Herkünfte in einer Liste, und sie tragen NICHT dieselben Felder:

    * ``kind="beschlussort"`` — aus dem Ortskatalog, mit Katalog-Bezug und
      Datum des jüngsten Beschlusses (gemessen 02.09.2026: 523 Punkte).
    * ``kind="place"`` / ``"organisation"`` — geocodierte Themen. Sie kennen
      weder Katalog noch Beschlussdatum; die fünf Felder unten fehlen dort
      **ganz**, sie stehen nicht auf ``null`` (121 Punkte).

    Deshalb ``NotRequired``. Als Pflichtfelder deklariert war das ein 500er auf
    der ganzen Karte: Ein fehlender Pflichtschlüssel ist für FastAPI ein
    ``ResponseValidationError``, nicht ein leeres Feld — 605 auf einmal, und
    die Antwort kam gar nicht erst heraus.

    ``target`` sagt, wohin ein Tippen führt.
    """
    slug: str
    name: str
    kind: str
    n: int
    lat: float
    lon: float
    target: str
    n_recent: NotRequired[int]
    last_date: NotRequired[str]
    #: Der Ort aus dem Katalog, wo einer zugeordnet ist.
    place_id: NotRequired[str | None]
    location_slug: NotRequired[str]
    local_area_id: NotRequired[str]


class EntitiesMap(TypedDict):
    entities: list[CityMapPoint]


class PeopleDirectory(TypedDict):
    people: Any


class PreviewImage(TypedDict):
    """A picture of the page itself for the link card; ``url`` is a path."""
    url: str
    alt: str


class SharePreview(TypedDict):
    """Public link preview with a separate search title and optional search description."""
    description: str
    #: Only pages with a picture of their own; the rest get the site's card.
    image: NotRequired[PreviewImage]
    #: Search metadata may differ from messenger previews.
    page_description: NotRequired[str]
    page_title: str
    title: str


class SitemapYearSummary(TypedDict):
    year: int
    #: Date (``YYYY-MM-DD``) of the newest change among the year's pages.
    lastmod: str
    pages: int


class SitemapIndex(TypedDict):
    """The years of the sitemap (council/store_sitemap.py). ``items`` says
    whether agenda item pages are listed — they are only with the flag
    ``punkt-seite``."""
    years: list[SitemapYearSummary]
    items: bool


class SitemapDecision(TypedDict):
    id: int
    lastmod: str


class SitemapSession(TypedDict):
    ksinr: int
    lastmod: str


class SitemapItem(TypedDict):
    ksinr: int
    item_number: str
    lastmod: str


class SitemapYearPages(TypedDict):
    """Every public page of one year, for ``/sitemaps/council-<year>.xml``."""
    year: int
    decisions: list[SitemapDecision]
    sessions: list[SitemapSession]
    items: list[SitemapItem]


class SitemapTopic(TypedDict):
    slug: str
    lastmod: str


class SitemapTopics(TypedDict):
    topics: list[SitemapTopic]


class SitemapPerson(TypedDict):
    slug: str
    #: Date (``YYYY-MM-DD``) of the person's latest session in the holdings.
    lastmod: str


class SitemapPeople(TypedDict):
    """Person pages of council mandates — never advisory committee members."""
    people: list[SitemapPerson]


class ArchiveCommittee(TypedDict):
    name: str
    sessions: int
    #: ``YYYY-MM-DD`` of the first and the latest session in the holdings.
    first_date: str
    last_date: str


class ArchiveYear(TypedDict):
    year: int
    sessions: int
    decisions: int


class ArchiveIndex(TypedDict):
    """The way into the public council pages: every committee and every year
    with sessions (council/store_sitemap.py, page `/council/archiv`)."""
    committees: list[ArchiveCommittee]
    years: list[ArchiveYear]
    #: Committees that sit behind closed doors: members, but no session here.
    closed: list[str]
    #: Committees that go on under a new name.
    renamed: list[str]


class FeedDecision(TypedDict):
    """One decision in the feed (`/feed.xml`)."""
    id: int
    title: str
    outcome: str | None
    #: "angenommen", "abgelehnt", … — ``None`` for an outcome without a label.
    outcome_label: str | None
    summary: str | None
    ksinr: int
    committee: str
    session_date: str
    #: When its page last changed (protocol read, agenda changed) as
    #: ``YYYY-MM-DDTHH:MM:SS`` in UTC, else the session date.
    changed_at: str


class DecisionFeed(TypedDict):
    """The newest decisions, all committees or one (council/store_sitemap.py)."""
    committee: str | None
    entries: list[FeedDecision]


class CommitteePerson(TypedDict):
    #: The person page (`/council/person?slug=`).
    slug: str
    name: str
    role: Literal["chair", "deputy"] | None


class CommitteeGroup(TypedDict):
    """The seats of one faction or group — or of the mayor (``mayor``) and of
    those without a council mandate (``external``), who have no page."""
    key: str
    name: str
    color: str
    color_dark: str
    seats: int
    members: list[CommitteePerson]


class CommitteeAdvisor(TypedDict):
    """A council member who sits in the committee without a vote."""
    slug: str
    name: str
    faction: str | None


class CommitteeOthers(TypedDict):
    label: str
    seats: int


class CommitteeSession(TypedDict):
    #: ``None`` while the session is only a date in the calendar.
    ksinr: int | None
    session_date: str
    session_time: str | None
    location: str | None


class CommitteeDecision(TypedDict):
    id: int
    title: str
    outcome: str
    session_date: str


class CommitteeTopic(TypedDict):
    slug: str
    name: str
    sessions: int


class CommitteeProfile(TypedDict):
    """One committee (page `/council/archiv?gremium=`): who sits in it, what it
    decided, when it meets next (app/committee_page.py). A committee of the
    past has no ``groups``."""
    name: str
    #: Votes in the committee, and how many of them council members hold.
    votes: int
    council_seats: int
    groups: list[CommitteeGroup]
    advisory: list[CommitteeAdvisor]
    #: Who votes besides the council members (parents, teachers, staff …).
    others: list[CommitteeOthers]
    #: Who votes only in some matters, as a sentence.
    note: str | None
    next_session: CommitteeSession | None
    decisions: list[CommitteeDecision]
    topics: list[CommitteeTopic]
    #: The same committee under its earlier and its later name.
    former_name: str | None
    later_name: str | None
    #: The members in the council information system, and when we read them.
    source_url: str | None
    as_of: str | None


class ArchiveSession(TypedDict):
    ksinr: int
    committee: str
    session_date: str
    #: Decisions (without separately voted amendments) and public agenda items.
    decisions: int
    items: int
    has_protocol: bool


class ArchiveSessions(TypedDict):
    """The sessions of one committee or one year, newest first."""
    committee: str | None
    year: int | None
    sessions: list[ArchiveSession]


class PublicSearchDecision(TypedDict):
    id: int
    title: str | None
    committee: str | None
    session_date: str | None
    outcome: str | None
    item_number: str | None
    template_number: str | None
    ksinr: int | None
    #: The short summary in plain language, else the summary — at most ~300 characters.
    summary: str | None
    #: Only with ``group=matter``, see ``DecisionRow.stations``.
    stations: NotRequired[list[DecisionStation]]


class PublicSearchTopic(TypedDict):
    slug: str
    name: str
    kind: str | None
    n: int


class TopicPageImage(TypedDict):
    url: str
    alt: str
    #: The same picture 400 px wide, for a small tile (`url` is 640).
    small: NotRequired[str]
    #: Who made it, and the page with the licence — missing where the dossier
    #: names nobody or the picture comes from a template of the council.
    credit: NotRequired[str]
    credit_url: NotRequired[str]


class TopicPageCard(TypedDict):
    slug: str
    name: str
    image: TopicPageImage | None


class SearchTopicPage(TopicPageCard):
    """The curated topic page a search means, with one sentence on what it is."""
    lead: str


class TopicPages(TypedDict):
    """The curated topic pages (``council/themenakten.py``); empty with the
    flag ``themenseiten`` off."""
    pages: list[TopicPageCard]


class LandingPoint(TypedDict):
    """One of the items under „Zuletzt im Rat“ on the start page."""
    ksinr: int
    #: As the agenda writes it ("Ö 12.1").
    item_number: str
    #: Has a page of its own; without one the link goes to the session.
    own_page: bool
    title: str
    #: What it is about, one sentence. With a result it knows the result.
    sentence: str | None
    committee: str
    session_date: str
    #: ``None``: no result yet.
    outcome: str | None
    #: The result is from the recording, the minutes are not there yet.
    preliminary: bool
    #: Path of an illustration of the frontend ("/themen/pools.webp").
    image: str


class LandingContent(TypedDict):
    """What the start page shows of the council (``council/landing.py``)."""
    points: list[LandingPoint]
    #: Words the agendas of the last weeks were about, to search for.
    keywords: list[str]


class PublicSearch(TypedDict):
    """Keyword search over the council archive without an account — the plain
    version of the search in the app: no filters, no personal data, no model
    call (page `/suche`)."""
    q: str
    #: What was searched for: the keywords of `q` once question words, the
    #: council and the city are dropped (`keywords_of_question`).
    searched: str
    total: int
    offset: int
    limit: int
    decisions: list[PublicSearchDecision]
    topics: list[PublicSearchTopic]
    #: The one topic page the words name, for a preview with a single row —
    #: `topics` also holds names that only contain the letters. Not everything
    #: names a topic, and only the first page asks.
    topic: PublicSearchTopic | None
    #: Only with ``group=matter``, see ``DecisionList``.
    matters_total: NotRequired[int]
    topic_page: NotRequired[SearchTopicPage | None]


class CouncilMembers(TypedDict):
    members: Any


class DirectoryPerson(TypedDict):
    """A council member in the public directory (`/council/member-directory`)."""
    slug: str
    name: str
    #: The current council: the list from the election; earlier members: the
    #: group per the latest attendance list. ``None`` when nothing names one.
    party: str | None
    #: Constituency (Wahlbereich) — only for the elected current council.
    area: str | None
    #: Years with a seat per the attendance lists ("2006–2021"); ``None`` for
    #: the elected council, which counts from the start of its term.
    years: str | None
    #: Who sits for something else than the list they were elected on
    #: ("fraktionslos (…)"); ``None`` for everybody else.
    affiliation: str | None
    #: The list colour from the election (light and dark), for the elected
    #: council only.
    color: str | None
    color_dark: str | None


class DirectoryOfficial(TypedDict):
    """Someone in the administration with an office named in the protocols."""
    slug: str
    name: str
    role: str
    #: Still named in the attendance lists of the last months.
    active: bool
    years: str | None


class MemberDirectory(TypedDict):
    """Who sits in the council, who sat in it since 2006 and the
    administration with an office — people in a public function only (page
    `/council/person` without a slug)."""
    #: ``YYYY-MM-DD`` the elected council took office; ``None`` when the
    #: current council is taken from the attendance lists of the last year.
    term_start: str | None
    current: list[DirectoryPerson]
    former: list[DirectoryPerson]
    administration: list[DirectoryOfficial]


class RosterSeat(TypedDict):
    """One committee of a council member, for the card on the name plate."""
    committee: str
    office: Literal["chair", "deputy"] | None
    #: ``False``: sits there without a vote (a faction too small for a seat).
    votes: bool


class RosterMember(TypedDict):
    """One of today's council members (``app/roster_page.py``)."""
    slug: str
    name: str
    #: What stands on the plate: the surname, with an initial where two share it.
    plate: str
    #: The faction or group as the committee pages name it, with its colour.
    faction: str
    color: str
    color_dark: str
    #: The list the person was elected on.
    list: str
    occupation: str | None
    born: int | None
    area: int
    area_roman: str
    area_name: str
    #: First year in the council.
    since: int
    #: "2001–2006, 2011–2013, seit 2025".
    years: str
    seats: list[RosterSeat]


class RosterGroup(TypedDict):
    """One row of plates."""
    key: str
    label: str
    note: str | None
    slugs: list[str]
    #: Constituencies: the districts in it (ids of the place catalogue), so
    #: that the page can put the reader's own first.
    place_ids: list[str]


class RosterView(TypedDict):
    """One arrangement of all plates, with one computed sentence."""
    key: Literal["since", "faction", "born", "area"]
    sentence: str
    groups: list[RosterGroup]


class RosterCommittee(TypedDict):
    name: str
    sentence: str
    voting: list[str]
    advisory: list[str]
    #: ``None`` also when somebody without a council seat (the mayor) chairs it.
    chair: str | None


class RosterTopicName(TypedDict):
    key: str
    label: str


class RosterOther(TypedDict):
    """Somebody with a page but without a seat in today's council."""
    slug: str
    name: str
    kind: Literal["former", "advisory", "administration"]
    #: "SPD · 2006–2021", the sending organisation, or the office.
    note: str | None
    #: Every spelling on record, for the search.
    forms: list[str]


class Roster(TypedDict):
    """The page "Personen" (``GET /api/council/roster``). ``members``,
    ``views``, ``committees`` and ``topics`` are empty as long as no elected
    council is in office."""
    term_start: str | None
    members: list[RosterMember]
    views: list[RosterView]
    committees: list[RosterCommittee]
    topics: list[RosterTopicName]
    others: list[RosterOther]


class RosterSaying(TypedDict):
    """The latest sentence of one member about a topic, as the minutes
    paraphrase it."""
    slug: str
    text: str
    date: str
    committee: str
    ksinr: int
    decision_id: int | None
    title: str
    #: For whom they sat at the time ("CDU", "für die Beschäftigten"), only if
    #: it is not today's faction.
    seat_then: str | None


class RosterTopic(TypedDict):
    key: str
    label: str
    sentence: str
    #: One per member, newest first.
    sayings: list[RosterSaying]


class CouncilYears(TypedDict):
    """An unbroken time in the council; ``last`` is ``None`` for whoever sat
    there until the elected council took over."""
    first: int
    last: int | None


class ElectedMember(TypedDict):
    """Eine Person mit Sitz im gewählten Rat (``app.election.elected``).

    ``slug`` ist derselbe wie auf der Personen-Seite; ``has_profile`` sagt, ob
    es dort schon ein Profil aus den Protokollen gibt, ``council_status``, ob
    die Person dem Rat schon angehörte (und nicht nur einen Ausschuss beriet).
    """
    slug: str
    name: str
    list: str
    list_short: str
    color: str
    color_dark: str
    area: int
    area_roman: str
    area_name: str
    #: Listenplatz im Wahlbereich; ``None``, wenn das Register ihn nicht kennt.
    position: int | None
    #: Personenstimmen; ``None`` bei einer Nachfolge.
    votes: int | None
    #: Wie der Sitz zustande kam: ``direct`` (Personenstimmen), ``list``
    #: (Listenplatz), ``transfer`` (Sitz aus einem anderen Wahlbereich) oder
    #: ``successor`` (nachgerückt).
    mandate: Literal["direct", "list", "transfer", "unknown", "successor"]
    occupation: str | None
    born: int | None
    has_profile: bool
    #: ``current``: saß im Rat der ablaufenden Wahlperiode; ``former``: saß
    #: früher einmal im Rat, zuletzt nicht; ``new``: nirgends gefunden.
    council_status: Literal["new", "current", "former"]
    #: Wahlperioden im Rat (Anfangsjahr, z. B. 2016 für 2016–2021). Vor 2018
    #: nur für Personen, die das Ratsinformationssystem noch führt.
    council_terms: list[int]
    #: The same as real years, by the dates of the council information system:
    #: whoever moved up during a term was not there from its start.
    council_years: list[CouncilYears]
    #: Abweichende Zugehörigkeit im neuen Rat — ``None``: die der Liste.
    affiliation: ElectedAffiliation | None


class ElectedVacancy(TypedDict):
    """Ein Sitz, dessen gewählte Person ihn nicht antritt."""
    name: str
    list_short: str
    reason: str
    #: Anzeigename der Nachfolge; ``None``, solange sie nicht bekannt ist.
    successor: str | None
    #: Wo das bekannt wurde (Meldung der Stadt oder Presse).
    source: str | None


class ElectedAffiliation(TypedDict):
    """Die Zugehörigkeit im neuen Rat, wo sie von der Wahlliste abweicht."""
    #: Wie die Person im Rat auftritt, z. B. „fraktionslos (OBM)“.
    label: str
    note: str | None
    source: str | None


class ElectedCouncil(TypedDict):
    """Der gewählte Rat nach einer Ratswahl — bevor er in den Protokollen steht."""
    election: str
    title: str
    date: str
    #: Beginn der Wahlperiode (1. November des Wahljahres).
    term_start: str
    seats: int
    #: ``vorlaeufig`` bis zur Feststellung durch den Wahlausschuss.
    status: Literal["vorlaeufig", "amtlich"]
    members: list[ElectedMember]
    vacancies: list[ElectedVacancy]


class GoalMetrics(TypedDict):
    """Wie viele Beschlüsse das Ziel voranbringen, bremsen oder nicht berühren."""
    advances: int
    hinders: int
    neutral: int
    total: int


class Goal(GoalMetrics):
    key: str
    label: str
    description: str


class Goals(TypedDict):
    goals: list[Goal]


class GoalDecision(TypedDict):
    """Ein Beschluss, der auf ein Nachhaltigkeitsziel einzahlt.

    ``stance`` und ``rationale`` kommen aus der LLM-Bewertung, alles andere
    aus dem Beschluss selbst. Am Bestand nachgemessen: keins der Felder ist
    je leer — außer ``outcome``: Ein Beschluss ohne erkanntes Ergebnis (am
    09.10.2026 drei von 1.307) brachte /goal/klima_2035 und /goal/wohnungsbau
    bis dahin mit einem 500er zum Stehen.
    """
    id: int
    title: str
    summary: str
    committee: str
    session_date: str
    outcome: Beschlussergebnis | None
    policy_field: str
    stance: str
    rationale: str


class GoalDetail(TypedDict):
    key: str
    label: str
    description: str
    summary: GoalMetrics
    decisions: list[GoalDecision]


PlanStatus = Literal["running", "preparing", "superseded", "concluded", "expired"]
PlanKind = Literal["action", "framework", "statutory", "reference"]
PlanItemRole = Literal["adoption", "amendment", "evaluation", "report", "preparation"]


class PlanReport(TypedDict):
    """Der jüngste Bericht zu einem Plan (``council/plan_pages.py``)."""
    title: str
    date: str
    committee: str | None
    oral: bool
    template_number: str | None
    decision_id: int | None


class PlanNeighbour(TypedDict):
    key: str
    title: str
    adopted: bool


class PlanBand(TypedDict):
    """Wann ein Plan gilt, als Strecke auf einer Zeitachse (Anteile 0–1).

    KEIN Fortschrittsbalken (Plan § 3.4): Das Band zeigt Laufzeit, nicht Erledigtes.
    """
    #: Beginn und Ende, auf die Achse gekappt.
    x0: float
    x1: float
    #: Der Plan begann vor der Achse; das Band kommt von links herein.
    open_start: bool
    #: Das Laufzeitende liegt hinter der Achse.
    beyond: bool
    #: Ohne Enddatum: ``to`` ist heute, dahinter läuft das Band blass aus.
    open_end: bool


class PlanSpan(TypedDict):
    x0: float
    x1: float


class PlanLaneMark(TypedDict):
    x: float
    date: str
    kind: PlanItemRole
    oral: bool
    title: str
    decision_id: int | None


class PlanReportBrief(TypedDict):
    """Two short lines per row: "12 Berichte" / "zuletzt 08.10.2026"."""
    head: str
    detail: str | None


class PlanLane(TypedDict):
    """Das Zeitband einer Karte auf der gemeinsamen Achse der Übersicht (``Plans.axis``)."""
    #: ``adopted``: beschlossen · ``noted``: zur Kenntnis genommen · ``preparing``: in Arbeit.
    style: Literal["adopted", "noted", "preparing"]
    #: ``None``: kein Beginn bekannt (leerer Bestand) oder ganz außerhalb der Achse.
    band: PlanBand | None
    marks: list[PlanLaneMark]
    #: Die Laufzeit des Vorgängers, als dünne Spur vor dem Band.
    predecessor: PlanSpan | None
    #: Nächste vorgesehene Überprüfung oder Fortschreibung.
    review: float | None


PlanStatusNorm = Literal["open", "started", "in_progress", "done", "paused", "unclear"]
PlanReportStateKey = Literal["continued", "in_preparation", "evaluated", "expired_no_evaluation",
                             "reported", "not_yet_due", "no_report_found"]


class PlanReportState(TypedDict):
    """Der Berichtsstand (Plan § 3.3a): Wird über den Plan berichtet? Keine Aussage über die Arbeit."""
    state: PlanReportStateKey
    label: str
    #: Nur bei „Noch kein Bericht fällig“: woran das liegt („Überprüfung laut Plan 06/2031.“).
    hint: str | None


class PlanStatusCount(TypedDict):
    #: Das Wort der Stadt — nur das wird angezeigt.
    status_raw: str
    #: Nur zum Gruppieren und für den Farbton.
    status_norm: PlanStatusNorm
    count: int


class PlanStatusBrief(TypedDict):
    """Die jüngste Verteilung laut Stadt, für die Übersicht."""
    as_of: str
    as_of_label: str
    #: „Nach Angaben der Verwaltung“ oder „Klimaportal der Stadt“ (§ 3.4 Nr. 3).
    origin_label: str
    #: Zahl der Maßnahmen, von denen die Momentaufnahme spricht.
    total: int
    #: ``False``: Die Stadt ordnet nur einen Teil ein; die Zähler gehen nicht in ``total`` auf.
    complete: bool
    counts: list[PlanStatusCount]


class PlanStatusMove(PlanStatusCount):
    before: int
    delta: int


class PlanStatusMovement(TypedDict):
    """Was sich seit der vorigen Momentaufnahme bewegt hat — auch die Zählbasis."""
    since: str
    since_label: str
    total_before: int
    total_delta: int
    counts: list[PlanStatusMove]


class PlanStatusSnapshot(TypedDict):
    as_of: str
    as_of_label: str
    total: int
    counts: list[PlanStatusCount]
    #: Was sich bis zu diesem Stand gegenüber dem vorigen bewegt hat; ``None`` beim ersten.
    movement: PlanStatusMovement | None


class PlanStatusNote(TypedDict):
    """Ein Vorbehalt, den die Stadt selbst nennt (in unseren Worten, mit Quelle)."""
    text: str
    url: str | None


class PlanCityStatus(PlanStatusBrief):
    """Stand laut Stadt auf der Planseite (``council/plan_status/<key>.json``)."""
    source_label: str
    source_url: str | None
    #: Vorlage, aus der der Stand stammt oder die ihn im Rat bestätigt.
    template_number: str | None
    confirmed: bool
    movement: PlanStatusMovement | None
    series: list[PlanStatusSnapshot]
    notes: list[PlanStatusNote]


class PlanIndicatorRow(TypedDict):
    year: int
    target: float | None
    actual: float | None
    #: Änderung gegenüber dem Ausgangswert als Anteil (−0,179 …), ungerundet.
    target_change: float | None
    actual_change: float | None
    #: Das Ziel in den Worten des Beschlusses („−15 % gegenüber 2020“).
    target_label: str | None
    #: Vorlage, aus der der Ist-Wert stammt.
    template_number: str | None


class PlanIndicatorNote(TypedDict):
    text: str
    template_number: str | None


class PlanIndicator(TypedDict):
    """Eine Kennzahl neben dem Plan — nicht sein Ergebnis (Plan § 3.4 Nr. 4)."""
    key: str
    label: str
    unit: str
    baseline_year: int
    baseline_value: float
    baseline_label: str
    baseline_template: str | None
    rows: list[PlanIndicatorRow]
    notes: list[PlanIndicatorNote]


class PlanReviewStatement(TypedDict):
    """Ein wörtlicher Satz aus der Auswertung: ein Ergebnis oder eine Grenze, die der Bericht selbst nennt."""
    kind: Literal["result", "limit"]
    text: str
    source_label: str
    template_number: str | None


class PlanBrief(TypedDict):
    """Für die aufgeklappte Zeile der Übersicht: Zweck und die ersten zwei Kernpunkte, ohne Zitat."""
    heading: str
    purpose: str
    points: list[str]
    #: Wie viele Kernpunkte die Planseite insgesamt zeigt.
    count: int


class PlanCard(TypedDict):
    """Eine Karte der Übersicht „Pläne der Stadt“. Keine Note, keine Quote (Plan § 3.4)."""
    key: str
    title: str
    office: str | None
    kind: PlanKind
    kind_label: str
    policy_field: str
    field_label: str
    #: „Klima & Umwelt · beschlossen 12/2022 · bis 2035“ — Versalien setzt die Oberfläche.
    kicker: str
    #: Der Kicker ohne Themenfeld („beschlossen 12/2022 · bis 2035“) — für Listen, die schon nach Feld gliedern.
    timing: str
    status: PlanStatus
    status_label: str
    group: Literal["running", "preparing", "ended"]
    adoption_mode: Literal["adopted", "noted"] | None
    latest_report: PlanReport | None
    #: Der Satz, wenn der Bestand schweigt („Seit 03/2022 kein Bericht im Rat.“).
    report_note: str | None
    #: Der Satz daneben: Die Lücke sagt etwas über die Berichte, nicht über die Arbeit (§ 3.3a).
    lane: PlanLane
    report_count: int
    report_brief: PlanReportBrief
    successor: PlanNeighbour | None
    #: Zahl der Maßnahmen laut geprüfter Liste; ``None``: keine Liste.
    measure_count: int | None
    report_state: PlanReportState
    #: Nur wo die Stadt selbst eine Verteilung meldet.
    status_brief: PlanStatusBrief | None
    #: Zweck und zwei Kernpunkte; ``None``, wo kein Plantext vorliegt.
    brief: PlanBrief | None
    #: „9 Jahre“ — wie lange ein laufender Plan mit Enddatum noch läuft.
    ends_in: str | None
    #: Der Tag des Laufzeitendes (nur laufende Pläne mit Enddatum).
    ends_on: str | None
    #: Der Tag des Beschlusses oder der Kenntnisnahme.
    adopted_on: str | None


class PlanGroup(TypedDict):
    key: Literal["running", "preparing", "ended"]
    label: str
    plans: list[PlanCard]


class PlanAxisTick(TypedDict):
    label: str
    x: float


class PlanAxis(TypedDict):
    """Die gemeinsame Zeitachse der Übersicht: Beginn des Bestands bis zehn Jahre nach vorn."""
    start: str
    end: str
    today: float
    ticks: list[PlanAxisTick]
    #: So weit läuft ein Band ohne Enddatum hinter heute blass aus (Anteil der Achse).
    fade: float


class PlanFieldCount(TypedDict):
    key: str
    label: str
    count: int


class PlanRecentReport(TypedDict):
    """Ein jüngster Bericht über alle Pläne hinweg."""
    plan_key: str
    plan_title: str
    title: str
    date: str
    committee: str | None
    oral: bool
    kind: PlanItemRole
    template_number: str | None
    decision_id: int | None


class PlanUpcoming(TypedDict):
    """Was ein Plan selbst als Nächstes vorsieht — eine Angabe aus dem Plan, keine Frist von uns."""
    plan_key: str
    plan_title: str
    kind: Literal["end", "review"]
    date: str
    date_label: str
    text: str


class PlanFollowUp(TypedDict):
    """Ein Plan, zu dem kein aktueller Bericht zu finden ist (Plan § 3.5): eine Tatsache, keine Wertung."""
    key: str
    title: str
    policy_field: str
    field_label: str
    state: PlanReportStateKey
    #: „Seit 03/2022 kein Bericht im Rat.“
    fact: str
    last_report: str | None
    #: Vorbereitete Frage für „Frag den Rat“.
    question: str


class PlanView(TypedDict):
    """Eine Ansicht der Übersicht: eine Auswahl von Plänen in einer Reihenfolge — eine Tatsache mit
    Datum, keine Rangfolge nach gut oder schlecht."""
    key: Literal["recent", "ending", "silent"]
    label: str
    #: Ein Satz, was die Ansicht zeigt (und bei „Lange kein Bericht“: was sie nicht sagt).
    hint: str
    #: Schlüssel der Pläne in der Reihenfolge der Ansicht.
    plans: list[str]


class Plans(TypedDict):
    as_of: str
    as_of_label: str
    count: int
    groups: list[PlanGroup]
    #: Pläne Dritter und Steuerungskonzepte, nur als Verweis (§ 8.1).
    references: list[PlanCard]
    axis: PlanAxis
    #: Themenfelder der Pläne mit Anzahl, für den Filter.
    fields: list[PlanFieldCount]
    #: „Zuletzt berichtet“, „Endet bald“, „Lange kein Bericht“ — neben der Gliederung nach Status.
    views: list[PlanView]
    recent: list[PlanRecentReport]
    upcoming: list[PlanUpcoming]
    #: Wo man nachfragen kann: Pläne ohne aktuellen Bericht, am längsten Stillen zuerst.
    follow_ups: list[PlanFollowUp]
    follow_up_caveat: str


class PlanDecisionRef(TypedDict):
    """Ein Beschluss über den Plan selbst, wie ihn das Register nennt."""
    date: str
    committee: str
    mode: Literal["adopted", "noted"]
    label: str | None
    #: ``None``: vor dem Bestand des Ratsinformationssystems (vor 2018).
    template_number: str | None
    kvonr: int | None
    #: Die Vorlage im Ratsinformationssystem der Stadt.
    url: str | None
    decision_id: int | None
    outcome: Beschlussergebnis | None
    vote: str | None


class PlanTemplateRef(TypedDict):
    template_number: str
    title: str | None
    kvonr: int | None
    url: str | None
    date: str | None


class PlanTimelineMember(TypedDict):
    date: str
    committee: str | None
    decision_id: int | None


class PlanQuoted(TypedDict):
    """Ein Satz mit der wörtlichen Stelle, die ihn belegt."""
    text: str
    quote: str


class PlanTimelineStation(TypedDict):
    #: Was die Verwaltung im Bericht meldet, in einem Satz mit Zitat (``council/plan_reports/``);
    #: ``None`` ohne Vorlagentext oder ohne belegten Satz.
    summary: PlanQuoted | None
    """Eine Station im Zeitstrahl BERICHTE: eine Vorlage mit allen Beratungen oder ein mündlicher Bericht."""
    date: str
    date_end: str | None
    kind: PlanItemRole
    title: str
    template_number: str | None
    oral: bool
    committees: list[str]
    decision_id: int | None
    members: list[PlanTimelineMember]
    #: Bei Beschlüssen über den Plan: was er am Plan tut, laut Register („Klimaziel: klimaneutral bis 2035“).
    label: str | None
    #: Bei Beschlüssen über den Plan: beschlossen oder zur Kenntnis genommen.
    mode: Literal["adopted", "noted"] | None


class PlanTimelineYear(TypedDict):
    """Ein Abschnitt des Zeitstrahls, das jüngste Jahr zuerst.

    ``gap``: In diesen Jahren war kein Bericht zu finden — „keinen gefunden“, nicht „es gab keinen“.
    """
    kind: Literal["year", "gap"]
    year: int
    #: Bei einer Lücke über mehrere Jahre das letzte; sonst gleich ``year``.
    year_to: int
    #: Stellen in ``PlanTimeline.stations``, die jüngste zuerst.
    stations: list[int]
    text: str | None


class PlanTimeline(TypedDict):
    span: str
    count: int
    stations: list[PlanTimelineStation]
    log: list[PlanTimelineYear]


class PlanRunwayMark(TypedDict):
    x: float
    date: str
    kind: PlanItemRole
    oral: bool
    #: Stelle in ``PlanTimeline.stations``.
    station: int


class PlanRunwayPoint(TypedDict):
    x: float
    label: str


class PlanRunwayDue(TypedDict):
    """Ein Termin, den der Plan selbst nennt — keine Frist von uns, und keine Aussage, ob er gehalten wurde."""
    x: float
    date: str
    #: In den Worten des Plans: „bis 2030“, „ab Schuljahr 2026/2027“.
    label: str
    #: Der Kernpunkt, zu dem der Termin gehört.
    text: str
    #: Stelle des Kernpunkts (``PlanContentStatement.index``).
    point: int


class PlanRunway(TypedDict):
    """Das Zeitband der Detailseite: eine eigene Achse je Plan."""
    start: str
    end: str
    ticks: list[PlanAxisTick]
    #: ``None``: Heute liegt nicht auf der Achse (lange abgeschlossener Plan).
    today: float | None
    style: Literal["adopted", "noted", "preparing"]
    band: PlanBand | None
    marks: list[PlanRunwayMark]
    review: PlanRunwayPoint | None
    dues: list[PlanRunwayDue]
    #: Wo der Bestand des Ratsinformationssystems beginnt (2018), falls die Achse früher anfängt.
    archive_from: float | None


class PlanFact(TypedDict):
    label: str
    value: str


class PlanDecisionEntry(TypedDict):
    title: str
    date: str
    committee: str | None
    decision_id: int | None
    outcome: Beschlussergebnis | None
    template_number: str | None
    deliberations: int
    #: Kennungen der Maßnahmen, die die Vorlage nennt (nur in der Gruppe ``measures``).
    measure_codes: list[str]
    #: Der wörtliche Satz der Vorlage, der die Umsetzung belegt (nur in der Gruppe ``judged``).
    quote: str | None


class PlanDecisionGroup(TypedDict):
    key: Literal["plan", "implementation", "motion", "decision", "mentions", "measures", "judged"]
    label: str
    entries: list[PlanDecisionEntry]


class PlanMeasure(TypedDict):
    code: str
    title: str
    package: str | None
    page: int
    #: Stand im Wortlaut der Stadt; ``None``, wo sie für diese Maßnahme keinen nennt.
    status_raw: str | None
    status_norm: PlanStatusNorm | None
    #: Wörtliches Zitat aus dem Bericht, wo ein Sprachmodell den Stand herausgesucht hat.
    status_quote: str | None
    #: Beschlüsse, deren Vorlage diese Maßnahme bei ihrer Kennung nennt.
    decision_count: int


class PlanMeasureGroup(TypedDict):
    #: Handlungsfeld in den Worten des Plans; ``None``, wo der Plan keins nennt.
    field: str | None
    measures: list[PlanMeasure]


class PlanMeasureSource(TypedDict):
    label: str
    template_number: str | None
    document_id: int
    url: str
    as_of: str | None
    as_of_label: str | None


class PlanMeasures(TypedDict):
    """Die geprüfte Maßnahmenliste (``council/plan_measures/<key>.json``)."""
    count: int
    #: Die Zahl, die die Stadt selbst nennt; ``None``, wo sie keine nennt.
    count_city: int | None
    count_note: str | None
    #: Für wie viele Maßnahmen die Stadt einen Stand nennt.
    status_count: int
    status_as_of_label: str | None
    #: Vorlage, aus der der Stand je Maßnahme stammt.
    status_template: str | None
    #: Ein Sprachmodell hat die Stellen im Bericht gefunden (jedes Zitat ist wörtlich und geprüft).
    status_by_model: bool
    source: PlanMeasureSource
    groups: list[PlanMeasureGroup]


class PlanContentSource(TypedDict):
    """Wo ein Kernpunkt steht: Beschlusstext, Vorlage oder Anlage (mit Seite)."""
    kind: Literal["decision", "template", "attachment"]
    #: „Beschluss des Rates“, „Vorlage der Verwaltung“ oder der Name der Anlage.
    label: str
    template_number: str
    #: Seite der Anlage; ``None`` bei Beschluss und Vorlage.
    page: int | None
    #: Von wann die Quelle ist (Beschlussdatum) — der Stand des Satzes.
    date: str | None
    date_label: str | None
    #: Der Beschluss bei Ratslotse (nur ``kind="decision"``).
    decision_id: int | None
    #: Das Dokument im Ratsinformationssystem; bei Anlagen mit Sprung auf die Seite.
    url: str | None


class PlanContentFigure(TypedDict):
    """Die eine Zahl eines Kernpunkts, groß gesetzt — von Hand gewählt, jede Ziffer steht im Zitat."""
    value: str
    label: str


class PlanContentDue(TypedDict):
    """Der Termin, den der Kernpunkt nennt."""
    date: str
    label: str


class PlanContentStatement(TypedDict):
    text: str
    #: Die wörtliche Stelle, die den Satz belegt.
    quote: str
    source: PlanContentSource
    #: Der Satz steht so in einem Beschluss NACH dem ursprünglichen Plan.
    amended: bool
    #: Stelle des Kernpunkts in der Datei (Sprungziel der Termin-Marke); ``None`` beim Zweck.
    index: int | None
    kind: Literal["goal", "standard", "figure", "responsibility", "deadline", "measure"] | None
    #: „Zuständigkeit“ oder „Termin“ — nur wo die Gruppe zwei Arten mischt.
    tag: str | None
    figure: PlanContentFigure | None
    due: PlanContentDue | None


class PlanContentGroup(TypedDict):
    """Kernpunkte einer Art: Ziele, Zahlen (als Kacheln), Regeln, Vorhaben und Termine."""
    key: Literal["goals", "figures", "rules", "steps"]
    label: str
    layout: Literal["list", "tiles"]
    points: list[PlanContentStatement]


class PlanContent(TypedDict):
    """Was im Plan steht: ein Satz zum Zweck und drei bis sechs Kernpunkte, jeder mit Beleg
    (``council/plan_key_points/<key>.json``), nach Art gegliedert."""
    #: „Was der Plan festlegt“ nur bei einem Beschluss; sonst „Was im Plan steht“ oder „… der Entwurf vorsieht“.
    heading: str
    #: Gesetzt, wenn ALLE Sätze aus demselben späteren Beschluss stammen: Dann steht das Datum einmal am
    #: Block statt an jedem Satz.
    as_of_label: str | None
    purpose: PlanContentStatement
    groups: list[PlanContentGroup]
    #: Zahl der Kernpunkte über alle Gruppen.
    count: int
    #: Wie die Punkte entstanden sind (Modell sucht, Zitat belegt).
    note: str


class PlanNews(TypedDict):
    """Neu im jüngsten Bericht: steht dort wörtlich und im vorigen Bericht derselben Reihe nicht."""
    to_template: str
    to_date: str
    to_date_label: str
    from_date_label: str
    #: Titel des jüngsten Berichts.
    title: str
    decision_id: int | None
    items: list[PlanQuoted]
    #: Selbstauskunft der Verwaltung, vom Modell herausgesucht, ohne Modell geprüft.
    note: str


class PlanPlain(TypedDict):
    """Der Plan in drei einfachen Sätzen und drei Fragen dazu — entstanden NUR aus den Kernpunkten."""
    sentences: list[str]
    #: Vorbereitete Fragen für „Frag den Rat“.
    questions: list[str]
    note: str


class PlanRelated(TypedDict):
    """Ein verwandter Plan — ohne Grad und ohne Begründung."""
    key: str
    title: str
    field_label: str
    status: PlanStatus
    status_label: str


class PlanPlaceMeasure(TypedDict):
    code: str
    title: str
    #: Stand im Wortlaut der Stadt, wo sie einen je Maßnahme meldet.
    status_raw: str | None
    status_norm: PlanStatusNorm | None


class PlanPlaceDecision(TypedDict):
    id: int
    title: str
    date: str


class PlanPlaceSection(TypedDict):
    """Ein Abschnitt, den der Plan selbst festlegt (``council/plan_lists/``)."""
    code: str
    #: Kurzform: „Zeughausstraße bis Prinzessinweg“.
    stretch: str
    #: Der Satz des Plans, der den Abschnitt vorschlägt — wörtlich.
    quote: str
    page: int
    source_url: str


class PlanAreaFact(TypedDict):
    """Eine Kennzahl zu einem Gebiet, wie der Plan sie nennt — „Verkaufsfläche 2021: 2.000 m² (2012: 2.150 m²)“."""
    label: str
    value: str
    page: int | None
    source_url: str | None


class PlanAreaNote(TypedDict):
    """Eine Liste oder Absätze des Plans zu einem Gebiet: Defizite, Handlungskonzept, Stärken, Sätze zum Stadtteil."""
    title: str
    #: ``list``: Stichpunkte; ``text``: Absätze des Plans (als Zitat gezeigt).
    kind: Literal["list", "text"]
    items: list[str]
    page: int | None
    source_url: str | None


class PlanAreaGroup(TypedDict):
    """Eine Art Gebiet auf der Karte eines Plans („Friedhof“, „Nahversorgungszentrum“) — mit dem, was der Plan
    darunter versteht, und dem Randstil, mit dem die Karte sie unterscheidet."""
    name: str
    description: str | None
    page: int | None
    source_url: str | None
    #: Nur Standorte (Punkte), keine Flächen.
    sites_only: bool
    #: 0 durchgezogen, 1 gestrichelt, 2 gepunktet, 3 Strich-Punkt.
    style: int


class PlanPlaceArea(TypedDict):
    """Ein Gebiet, nachgezeichnet aus einer Karte des Plans (``council/plan_shapes/``) — oder ein Standort,
    wo die Karte nur einen Punkt zeigt (dann ohne Fläche und ohne ``geometry`` am Ort)."""
    code: str
    #: Was für ein Gebiet: „Ruhiges Gebiet“, „Friedhof“, „Nahversorgungszentrum“ — wie die Legende es nennt.
    group: str
    #: „Eignungsgebiet „WNG 7 Kennedyviertel““ — so steht es im Viertel.
    label: str
    #: Nummer der Abbildung oder Karte; manche Pläne zählen ihre Karten nicht.
    figure: int | None
    page: int
    #: „Abb. 53, S. 152“, „Karte 34, S. 200“, „S. 77“ — die Fundstelle, wie sie am Link steht.
    source_label: str
    source_url: str
    #: Fläche des nachgezeichneten Umrisses (``None`` bei einem Standort); daneben, was der Plan selbst nennt.
    area_ha: float | None
    area_ha_plan: float | None
    #: Eine Zeile unter dem Namen („21 Betriebe · 2.000 m² Verkaufsfläche“); ``None``: die Fläche.
    summary: str | None
    #: Nur Standorte mit Einzugsbereich (geplante Spielplätze): der Radius, den die Karte gestrichelt zeigt.
    radius_m: int | None
    facts: list[PlanAreaFact]
    notes: list[PlanAreaNote]


class PlanPlace(TypedDict):
    """Ein Ort zum Plan: ein Abschnitt aus dem Plan selbst oder eine Straße aus einem Maßnahmentitel
    (beide mit Verlauf), oder ein Ort aus Beschlüssen (als Punkt)."""
    slug: str
    name: str
    kind: str
    lat: float
    lon: float
    #: MultiLineString als GeoJSON — für Abschnitte aus dem Plan und Straßen aus der Maßnahmenliste.
    geometry: Any
    sections: list[PlanPlaceSection]
    areas: list[PlanPlaceArea]
    measures: list[PlanPlaceMeasure]
    #: Höchstens drei, die jüngsten zuerst; ``decision_count`` zählt alle.
    decisions: list[PlanPlaceDecision]
    decision_count: int


class PlanPlaces(TypedDict):
    """Die Karte zum Plan — ab drei Orten."""
    items: list[PlanPlace]
    #: Die Arten der Gebiete aus den Karten des Plans (leer ohne solche Gebiete).
    groups: list[PlanAreaGroup]
    section_places: int
    area_places: int
    #: Gibt es Abschnitte oder Gebiete zum Herunterladen (``/api/council/plan/{key}/geojson``)?
    geojson: bool
    measure_places: int
    #: Wie viele Maßnahmen einen Ort haben, und wie viele die Liste zählt.
    measures_named: int
    measures_total: int | None
    decision_places: int
    note: str


class PlanBudgetAmount(TypedDict):
    #: „Aufwand 2026 (Ansatz)“, „Programm 2024“, „Auszahlung 2025“ — wie der Wert in der Zeile heißt.
    label: str
    #: Ungerundet in Euro; gerundet wird einmal, in der Anzeige.
    value: float


class PlanBudgetItem(TypedDict):
    """Ein Haushaltsposten, dessen eigener Text den Plan nennt."""
    kind: Literal["product", "investment", "change"]
    title: str
    number: str | None
    context: str | None
    #: Die Stelle, an der der Plan genannt ist.
    quote: str
    amounts: list[PlanBudgetAmount]
    since: int | None
    source_url: str | None


class PlanBudget(TypedDict):
    """``GET /api/council/budget/plan/{key}`` — nur mit dem Recht ``budget``."""
    items: list[PlanBudgetItem]
    note: str


class PlanGeoProperties(TypedDict):
    """Eigenschaften eines Abschnitts (``section``), Gebiets (``area``) oder Standorts (``site``) im
    GeoJSON-Download."""
    kind: Literal["section", "area", "site"]
    code: str
    page: int
    source_url: str
    #: Nur Abschnitte: Straße, Abschnitt in Kurzform, der Satz des Plans, Länge.
    street: NotRequired[str]
    stretch: NotRequired[str]
    quote: NotRequired[str]
    length_m: NotRequired[int]
    #: Nur Gebiete und Standorte: Name, Art laut Legende, Abbildung, Fläche des Umrisses und laut Plan.
    name: NotRequired[str | None]
    group: NotRequired[str]
    figure: NotRequired[int | None]
    area_ha: NotRequired[float | None]
    area_ha_plan: NotRequired[float | None]
    summary: NotRequired[str | None]
    facts: NotRequired[list[PlanAreaFact]]


class PlanGeoFeature(TypedDict):
    type: Literal["Feature"]
    geometry: Any
    properties: PlanGeoProperties


class PlanGeoJson(TypedDict):
    """``GET /api/council/plan/{key}/geojson`` — Abschnitte und Gebiete des Plans als GeoJSON (WGS84)."""
    type: Literal["FeatureCollection"]
    name: str
    attribution: str
    generated: str | None
    features: list[PlanGeoFeature]


class PlanListRow(TypedDict):
    cells: list[str]
    #: Wo die Zeile im Dokument näher beschrieben ist (das Gebiet auf seiner eigenen Seite).
    page: int | None
    source_url: str | None


class PlanList(TypedDict):
    """Eine Tabelle aus dem Plan-Dokument, Zeile für Zeile, wie sie dort steht."""
    key: str
    title: str
    #: Die Unterschrift der Tabelle im Dokument („Tabelle 13: …“).
    caption: str
    page: int
    source_label: str
    source_url: str
    columns: list[str]
    #: Welche Spalte den Namen trägt (für die schmale Ansicht als Liste).
    name_column: int
    rows: list[PlanListRow]


class PlaygroundType(TypedDict):
    type: str
    count: int


class PlaygroundArea(TypedDict):
    #: Der Buchstabe der Stadt (Karte 1 der Spielleitplanung: Bezirke A bis F).
    area: str
    count: int


class Playground(TypedDict):
    """Eine Zeile der Bewertungstabelle der Stadt (Anhang 14.1). Die Punktzahl ist die der Stadt."""
    code: str
    name: str
    area: str
    type: str
    subdistrict: int
    #: ``False``: Spielpunkt, Ballspielfläche, Outdoorfitness — ohne Punktzahl.
    scored: bool
    area_m2: int | None
    score: int | None
    #: Nur Schulhöfe: die Punktzahl vor dem Abschlag; ``score`` gilt für den Typ.
    school_score: int | None
    area_points: int | None
    devices: int | None
    device_points: int | None
    experiences: int | None
    experience_points: int | None
    age_points: int | None
    inclusion_points: int | None
    page: int
    source_url: str


class PlanPlaygrounds(TypedDict):
    title: str
    source_label: str
    source_url: str
    types: list[PlaygroundType]
    areas: list[PlaygroundArea]
    max_score: int
    items: list[Playground]


class PlanSection(TypedDict):
    """Ein Abschnitt der Planseite, für die Sprungleiste."""
    key: Literal["content", "review", "reports", "status", "indicators", "measures", "places", "lists",
                 "playgrounds", "decisions"]
    label: str
    #: ``None``: Hier gibt es nichts zu zählen.
    count: int | None


class PlanReview(TypedDict):
    """Rückblick für abgelaufene Pläne (Plan § 3.3): ein fester Aufbau, keine Bewertung."""
    planned: list[PlanFact]
    evaluation: PlanTemplateRef | None
    #: Der Satz, wenn Ratslotse keine Auswertung findet — „nicht gefunden“, nicht „gibt es nicht“.
    no_evaluation_note: str | None
    statements: list[PlanReviewStatement]
    continued_by: PlanNeighbour | None
    #: Die Verteilung aus der Auswertung steht im Block „Stand laut Stadt“.
    has_status: bool


class PlanDetail(PlanCard):
    note: str | None
    owner: str | None
    source: Literal["council", "website"]
    start: str | None
    end: str | None
    start_label: str | None
    end_label: str | None
    horizon_note: str | None
    review_due: str | None
    review_label: str | None
    adoption: PlanDecisionRef | None
    decisions: list[PlanDecisionRef]
    commissioned: PlanTemplateRef | None
    concluded: PlanTemplateRef | None
    predecessor: PlanNeighbour | None
    #: Zweck und Kernpunkte; ``None``, wo kein Plantext vorliegt.
    content: PlanContent | None
    #: Einfache Sprache und Fragen; ``None`` ohne Kernpunkte oder wenn die Fassung nicht mehr dazu passt.
    plain: PlanPlain | None
    #: Nur wo die zwei jüngsten Berichte zu einer Reihe gehören und der jüngste nicht älter als zwei Jahre ist.
    news: PlanNews | None
    related: list[PlanRelated]
    #: Die Karte; ``None`` unter drei Orten.
    places: PlanPlaces | None
    lists: list[PlanList]
    #: Nur die Spielleitplanung: die Bewertungen der Stadt je Spielplatz.
    playgrounds: PlanPlaygrounds | None
    measures: PlanMeasures | None
    city_status: PlanCityStatus | None
    indicators: list[PlanIndicator]
    #: Nur für abgelaufene und abgelöste Pläne.
    review: PlanReview | None
    #: Die Seite, auf der die Stadt den Plan selbst vorstellt (oldenburg.de oder Klimaportal).
    website: str | None
    timeline: PlanTimeline
    runway: PlanRunway | None
    #: „Seit dem Beschluss · 3 Jahre, 10 Monate“ — nur für Pläne, die laufen oder in Arbeit sind.
    since: PlanFact | None
    #: „Laufzeit noch · 9 Jahre“ — nur mit Enddatum.
    remaining: PlanFact | None
    #: Berichte ohne Vorlage und ohne Text.
    oral_report_count: int
    decision_groups: list[PlanDecisionGroup]
    goal: str | None
    #: Die Abschnitte, die es auf diesem Plan gibt — in der Reihenfolge der Seite.
    sections: list[PlanSection]


class BudgetComparison(TypedDict):
    citation: Any
    provenance: Provenance
    years: Any
    cities: Any
    values: Any


class BalanceItem(TypedDict):
    """Ein Posten der Bilanz (``CouncilStore.get_bilanz_posten``).

    ``role`` ist unsere Zuordnung („wofür steht diese Zeile"), ``nr`` und
    ``label`` stehen so im Dokument, ``level`` sagt, wie tief der Posten
    eingerückt ist.
    """
    year: int
    nr: str
    label: str
    level: int
    value: float
    role: str
    page: str
    herkunft_id: int
    fetched_at: str


class AssetRow(TypedDict):
    """Eine Zeile des Anlagenspiegels — die Bewegung eines Anlagenpostens.

    Anfangsstand plus Zugänge minus Abgänge plus Umbuchungen ergibt den
    Endstand; ``probes`` nennt die Rechenproben, die diese Zeile bestanden
    hat. ``n_columns`` hält fest, wie viele Spalten das Dokument des Jahrgangs
    hatte — ältere Jahrgänge führen weniger.
    """
    year: int
    nr: str
    label: str
    cost_opening: float
    additions: float
    disposals: float
    transfers: float
    write_ups: float
    cost_closing: float
    depreciation_opening: float
    depreciation: float
    depreciation_releases: float
    depreciation_transfers: float
    depreciation_closing: float
    book_value: float
    book_value_prior_year: float
    n_columns: int
    probes: list[str]
    herkunft_id: int
    fetched_at: str


class AssetGroup(TypedDict):
    """Die Untergliederung des Infrastrukturvermögens (Straßen, Brücken,
    Gleisanlagen). Sie steht in einer ANDEREN Tabelle desselben Dokuments und
    gibt es erst ab 2022 — deshalb ein eigener Block und keine Spalte."""
    year: int
    group_name: str
    book_value: float
    book_value_prior_year: float
    herkunft_id: int
    fetched_at: str


class FixedAssets(TypedDict):
    """Der Anlagenspiegel als Block."""
    series: list[AssetRow]
    years: list[int]
    groups: list[AssetGroup]
    group_years: list[int]
    #: Rechenprobe → Erklärsatz für Leser*innen.
    probes: dict[str, str]


class BudgetFixedAssets(TypedDict):
    scope_note: Any
    fixed_assets: FixedAssets
    missing: Any
    provenance: Provenance
    years: list[Any]
    accounting_systems: list[Any]
    series: Any


class BudgetBalanceSheet(TypedDict):
    explanations: Any
    provenance: Provenance
    years: Any
    items: Any


class LoanNotice(TypedDict):
    """Eine Unterrichtung des Rates (``council_loan_notices``)."""
    template_number: str
    year: int
    period_from: str
    period_to: str
    document_date: str | None
    none_reported: int
    items: int
    interest_saving: float | None
    saving_from: str | None
    saving_to: str | None
    document_id: int | None
    document_url: str | None
class LiquidityMonth(TypedDict):
    """Ein Monatsende (``council_liquidity``)."""
    month: str
    year: int
    amount: float
    as_of: str
    confirmations: int
    revised_from: float | None
    document_id: int | None
    url: str | None
    template_number: str | None
    probes: list[str]
    herkunft_id: int | None
    fetched_at: str


class LoanItem(TypedDict):
    """Ein Posten einer Unterrichtung (``council_loan_items``) samt dem
    Berichtszeitraum seiner Vorlage."""
    template_number: str
    seq: int
    year: int
    #: loan | refinancing | prolongation | disbursement | lending | other
    kind: str
    borrower: str | None
    heading: str
    amount: float | None
    rate_pct: float | None
    fixed_years: int | None
    fixed_until: str | None
    decided_at: str | None
    summary: str | None
    herkunft_id: int | None
    fetched_at: str
    period_from: str
    period_to: str


# ``from`` ist ein Schlüsselwort — deshalb die funktionale Form.
LoanGap = TypedDict("LoanGap", {"from": int, "to": int})
LoanCoverage = TypedDict("LoanCoverage", {
    "from": str | None, "to": str | None, "gaps": list[LoanGap],
    "notices": int, "none_reported": int})


class LoanYear(TypedDict):
    year: int
    amount: float
    count: int
    saving: float
    saving_notices: int


class BudgetLoans(TypedDict):
    scope_note: str
    #: {"loan": "Kreditaufnahme", …} aus ``council.loans.ART_NAMEN``.
    kind_names: dict[str, str]
    notices: list[LoanNotice]
    items: list[LoanItem]
    coverage: LoanCoverage
    rates: list[LoanItem]
    refinancing_by_year: list[LoanYear]
    latest_refinancing: LoanItem | None
    #: Herkunft je ``herkunft_id`` der Unterrichtungen und Geschäfte — ohne
    #: sie stürzt der Kredite-Block ab (er liest ``provenance[id]``).
    provenance: Provenance


class LiquidityWindow(TypedDict):
    months: int
    min: LiquidityMonth | None
    max: LiquidityMonth | None


LiquidityCoverage = TypedDict("LiquidityCoverage", {
    "from": str | None, "to": str | None, "missing": list[str], "months": int})


class BudgetLiquidity(TypedDict):
    scope_note: str
    series: list[LiquidityMonth]
    latest: LiquidityMonth | None
    last_12: LiquidityWindow
    year_ends: list[LiquidityMonth]
    coverage: LiquidityCoverage
    provenance: Provenance


class GuaranteeRow(TypedDict):
    """Der Bürgschaftsbestand eines Jahrgangs.

    ``exact`` und ``out_next_year`` sind Angaben über den BELEG, nicht über
    die Zahl: Manche Jahrgänge stehen auf den Cent im Dokument, ab 2022 rundet
    die Quelle selbst auf Zehntel-Millionen, und einer steht überhaupt nur im
    Abschluss des Folgejahres. Wer alle gleich formatiert, behauptet eine
    Genauigkeit, die es nicht für alle gibt.
    """
    year: int
    balance: float
    exact: bool
    out_next_year: bool
    single_amount: float | None
    reason: str | None
    source: str
    probes: list[str]
    herkunft_id: int
    fetched_at: str


class GuaranteeTemplate(TypedDict):
    """Eine Ratsvorlage zu einer Bürgschaft — als Geschichte, nicht als Summe.

    Unter den Vorlagen sind Verlängerungen und Anpassungen derselben
    Bürgschaft; addiert zählte man dieselbe Zusage mehrfach. Was der Bestand
    ist, sagt allein der Jahresabschluss.
    """
    template_number: str
    title: str
    document_url: str
    decision_id: int | None
    date: str | None


class Guarantees(TypedDict):
    """Die Bürgschaften als Block."""
    series: list[GuaranteeRow]
    provision: list[BalanceItem]
    financial_debt: list[BalanceItem]
    #: Der Satz, der erklärt, warum eine Bürgschaft keine Schuld ist.
    scope_note: str
    templates: list[GuaranteeTemplate]


class DebtPlanRow(TypedDict):
    """Der voraussichtliche Stand der Schulden laut Haushaltsplan (Anlage 003).

    ``entity`` ist „Kernhaushalt" oder ein Eigenbetrieb, ``code`` die
    Schuldenart (1.2 Kredite für Investitionen … 5) oder ``total``.
    ``start_prior`` ist der Stand zu Beginn des Vorjahres, ``start_expected``
    der erwartete zu Beginn des Planjahres — beide in Euro."""
    budget_year: int
    entity: str
    code: str
    label: str
    start_prior: float | None
    start_expected: float | None
    herkunft_id: int | None


class CommitmentRow(TypedDict):
    """Eine Fälligkeit aus den Verpflichtungsermächtigungen eines Plans."""
    budget_year: int
    due_year: int
    amount: float
    herkunft_id: int | None


class BudgetDebt(TypedDict):
    debt_plan: NotRequired[list[DebtPlanRow]]
    commitments: NotRequired[list[CommitmentRow]]
    scope_note: Any
    column_kinds: list[Any]
    guarantees: Guarantees
    provenance: Provenance
    integrated_debt: Any
    years: list[Any]
    series: Any
    interest_expense: Any


class CalendarSubscription(TypedDict):
    """Die Kalender-Adresse eines Kontos (``/api/calendar/subscription``).

    ``url`` ist die https-Adresse zum Kopieren, ``webcal_url`` dieselbe mit
    dem Schema, das auf dem Telefon direkt den Abo-Dialog öffnet.
    """
    url: str
    webcal_url: str
    subscribed_committees: int


class McpToken(TypedDict):
    """Ein persönlicher MCP-Schlüssel, wie ihn die Liste zeigt — ohne das
    Geheimnis selbst; ``prefix`` sind die ersten Zeichen zum Wiedererkennen."""
    id: int
    label: str
    prefix: str
    created: str
    last_used: str | None
    calls: int


class McpTokenList(TypedDict):
    """``GET /api/account/mcp-tokens``: die Schlüssel des Kontos, die
    Höchstzahl und die Adresse, unter der der Server antwortet."""
    tokens: list[McpToken]
    max: int
    endpoint: str


class McpTokenCreated(TypedDict):
    """``POST /api/account/mcp-tokens``: der neue Schlüssel. ``secret`` steht
    hier genau EINMAL — gespeichert ist nur sein Hash."""
    token: McpToken
    secret: str
    endpoint: str


class AdminMcpTag(TypedDict):
    day: str
    n: int


class AdminMcpZeile(TypedDict):
    key: str
    n: int


class AdminMcpTool(TypedDict):
    key: str
    n: int
    errors: int
    #: Aufrufe ohne Treffer (``result_count == 0``) — bei der Suche die
    #: wichtigste Zahl: Dort lässt die Volltextsuche den Agenten im Stich.
    empty: int
    p50_ms: int | None


class AdminMcpAccount(TypedDict):
    owner_id: int
    email: str | None
    display_name: str | None
    n: int
    last: str
    clients: list[str]


class AdminMcpQuery(TypedDict):
    query: str
    n: int
    empty: int


class AdminMcp(TypedDict):
    """``GET /api/admin/stats/mcp``: Wie Agenten den MCP-Server benutzen.

    Eine Sitzung ist eine Folge von Aufrufen derselben Verbindung ohne Pause
    über 30 Minuten. ``transitions`` zählt Schritte innerhalb einer Sitzung
    („search_decisions → get_decision“), ``entries`` den ersten Aufruf."""
    days: int
    calls: int
    accounts: int
    sessions: int
    calls_per_session: int | None
    errors: int
    searches: int
    empty_searches: int
    p50_ms: int | None
    per_day: list[AdminMcpTag]
    tools: list[AdminMcpTool]
    clients: list[AdminMcpZeile]
    accounts_list: list[AdminMcpAccount]
    entries: list[AdminMcpZeile]
    transitions: list[AdminMcpZeile]
    arguments: list[AdminMcpZeile]
    queries: list[AdminMcpQuery]
    empty_queries: list[AdminMcpQuery]


class McpMessage(TypedDict):
    """Eine JSON-RPC-2.0-Antwort des MCP-Servers (``POST /api/mcp``).

    ``result`` bzw. ``error`` tragen, was die MCP-Spezifikation für die
    jeweilige Methode vorsieht (``initialize``, ``tools/list``,
    ``tools/call``, ``ping``) — deshalb ``dict[str, Any]`` und keine
    Aufzählung: Den Vertrag hält die Spezifikation, nicht diese Datei.
    """
    jsonrpc: Literal["2.0"]
    #: Zahl, Text oder ``null`` — genau so, wie die Anfrage sie schickte.
    #: Bewusst ``Any``: ``str | int | None`` landete als ``anyOf`` im Vertrag,
    #: und das lässt der Swift-Generator still weg.
    id: Any
    result: NotRequired[dict[str, Any]]
    error: NotRequired[dict[str, Any]]


class McpGrant(TypedDict):
    """Ein über OAuth verbundener Agent (Freigabe), wie ihn die Liste zeigt.

    ``client_name`` hat sich der Agent selbst gegeben; ``redirect_host`` ist
    das, was wirklich zählt — wohin die Freigabe zurückgeschickt wurde."""
    id: int
    client_name: str
    redirect_host: str
    created: str
    last_used: str | None
    calls: int


class McpGrantList(TypedDict):
    """``GET /api/account/mcp-grants``: die verbundenen Agenten und die Höchstzahl."""
    grants: list[McpGrant]
    max: int


class OAuthProtectedResource(TypedDict):
    """RFC 9728: Wer schützt ``/api/mcp``, und mit welchen Rechten?"""
    resource: str
    resource_name: str
    authorization_servers: list[str]
    scopes_supported: list[str]
    bearer_methods_supported: list[str]
    resource_documentation: str


class OAuthServerMetadata(TypedDict):
    """RFC 8414: was der Autorisierungsserver kann. ChatGPT bricht ab, wenn
    ``code_challenge_methods_supported`` kein ``S256`` nennt."""
    issuer: str
    authorization_endpoint: str
    token_endpoint: str
    registration_endpoint: str
    revocation_endpoint: str
    response_types_supported: list[str]
    grant_types_supported: list[str]
    code_challenge_methods_supported: list[str]
    token_endpoint_auth_methods_supported: list[str]
    revocation_endpoint_auth_methods_supported: list[str]
    scopes_supported: list[str]
    client_id_metadata_document_supported: bool
    authorization_response_iss_parameter_supported: bool
    service_documentation: str


class OAuthClientRegistered(TypedDict):
    """RFC 7591: der neu registrierte Client. Immer öffentlich
    (``token_endpoint_auth_method: none``) — das Geheimnis ist PKCE."""
    client_id: str
    client_id_issued_at: int
    client_name: str
    redirect_uris: list[str]
    grant_types: list[str]
    response_types: list[str]
    token_endpoint_auth_method: str


class OAuthToken(TypedDict):
    """Antwort des Token-Endpunkts (OAuth 2.1, Abschnitt 3.2.3)."""
    access_token: str
    token_type: Literal["Bearer"]
    expires_in: int
    refresh_token: str
    scope: str


class OAuthAuthorizeCheck(TypedDict):
    """``GET /api/oauth/authorize``: was die Freigabe-Seite zeigen soll.

    ``status``: ``ready`` (Knöpfe zeigen), ``login`` (erst anmelden),
    ``forbidden`` (Konto darf nicht; ``cancel_url`` schickt die Absage
    zurück), ``error`` (Anfrage kaputt; mit ``cancel_url`` nur, wenn die
    Rücksprungadresse geprüft ist — sonst wird NIE weitergeleitet).
    ``redirect_kind``: ``web`` (https), ``local`` (localhost) oder ``app``
    (eigenes Schema eines Programms auf dem Gerät); die letzten beiden
    bekommen eine Warnung."""
    status: Literal["ready", "login", "forbidden", "error"]
    message: str | None
    client_name: str | None
    client_id_host: str | None
    redirect_host: str | None
    redirect_kind: Literal["web", "local", "app"] | None
    cancel_url: str | None
    already_connected: bool
    at_limit: bool


class OAuthAuthorizeResult(TypedDict):
    """``POST /api/oauth/authorize``: wohin der Browser jetzt geht — mit Code
    oder mit der Absage."""
    redirect: str


# --------------------------------------------------------------------------
# Antworten, die kein JSON sind
#
# Drei Endpunkte liefern keinen JSON-Körper: zwei Server-Sent-Event-Ströme und
# eine Bilddatei. Ein ``TypedDict`` wäre dort schlicht falsch — es behauptete
# ein Objekt, wo ein Strom bzw. ein JPEG kommt, und beide Generatoren bauten
# daraus einen Typ, den nie jemand bekommt. Stattdessen steht hier je eine
# ``responses=``-Angabe für den Dekorator: richtiger Medientyp, und in der
# Beschreibung, was tatsächlich über die Leitung geht.
#
# Die Ereignis-Arten sind aufgezählt, weil sie der eigentliche Vertrag sind:
# Wer einen Client gegen diese Ströme baut, muss wissen, welche ``type``-Werte
# vorkommen können. Sie stehen als Text und nicht als Schema, weil ein
# SSE-Rahmen Text IST — die JSON-Nutzlast steckt in seiner ``data:``-Zeile.
#
# **Die ``response_class`` gehört dazu und ist nicht optional.** FastAPI leitet
# den Medientyp der 200er-Antwort aus ihr ab; ohne sie steht neben unserer
# ``responses=``-Angabe weiterhin ein leeres ``application/json``-Schema, und
# die Doku behauptete wieder ein JSON-Objekt. Zur Laufzeit ändert sich nichts:
# Die Handler bauen ihre Antwort weiter selbst.
# --------------------------------------------------------------------------


class EventStreamResponse(StreamingResponse):
    """``StreamingResponse`` mit festem SSE-Medientyp — nur fürs Schema."""
    media_type = "text/event-stream"


class JpegResponse(FileResponse):
    """``FileResponse`` mit festem JPEG-Medientyp — nur fürs Schema."""
    media_type = "image/jpeg"


class CalendarResponse(Response):
    """``Response`` mit festem ICS-Medientyp — nur fürs Schema."""
    media_type = "text/calendar"


class KeyFileResponse(Response):
    """``Response`` with a fixed plain-text media type — for the schema only."""
    media_type = "text/plain"

#: ``POST /api/council/ask`` — die KI-Frage, Token für Token.
SSE_FRAGE: dict[int | str, dict[str, Any]] = {
    200: {
        "description": (
            "Server-Sent Events (`text/event-stream`). Jeder Rahmen ist eine "
            "`data:`-Zeile mit einem JSON-Objekt, das ein Feld `type` trägt:\n\n"
            "- `step` — Fortschritt, `step` ist `expand`, `search` oder `answer`\n"
            "- `sources` — die gefundenen Beschlüsse samt `mode` und `qtype`, "
            "sobald Retrieval und Rerank fertig sind. Kommt ein zweites Mal, "
            "wenn vor der Antwort nachgeschlagen wurde (Schalter "
            "`frag-nachschlagen`), und ersetzt dann das erste\n"
            "- `token` — ein Stück Antworttext (`text`)\n"
            "- `replace` — ersetzt den bisher gesendeten Text vollständig, "
            "auch durch nichts (`text` ist leer)\n"
            "- `suggestions` — Anschlussfragen (`questions`)\n"
            "- `abbruch` — die Antwort wurde abgebrochen\n"
            "- `done` — Schluss-Ereignis mit `cited`, `timings`, "
            "`conversation_id` und `table_analysis` (je Markdown-Tabelle der "
            "Antwort ihre Lesehilfen, `council/report_table.py`). `lead_block` "
            "nennt den Baustein, der unter der Antwort offen bleibt "
            "(`council/answer_blocks.py`). "
            "`other_topic: true`: Die Frage kam aus dem Fragefeld einer "
            "Themenseite und meint ein anderes Thema — es wurde nicht gesucht, "
            "die Seite führt zur offenen Fragen-Seite\n"
            "- `error` — die Frage ist fehlgeschlagen (`message`)\n\n"
            "Ein Verbindungsabriss ist folgenlos: Der Client kann die Frage "
            "neu stellen."
        ),
        "content": {"text/event-stream": {"schema": {"type": "string"}}},
    },
}

#: ``POST /api/council/explain`` — Lottis Erklärung zum Bildschirm.
#:
#: Bewusst dieselben Rahmennamen wie ``SSE_FRAGE`` (``step``, ``token``,
#: ``replace``, ``done``, ``error``): Beide Clients parsen den Strom von Hand,
#: und ein zweites Vokabular für dieselbe Sache wäre ein zweiter Parser.
#: Neu sind nur die Felder von ``done``.
SSE_ERKLAERUNG: dict[int | str, dict[str, Any]] = {
    200: {
        "description": (
            "Server-Sent Events (`text/event-stream`). Jeder Rahmen ist eine "
            "`data:`-Zeile mit einem JSON-Objekt, das ein Feld `type` trägt:\n\n"
            "- `step` — Fortschritt, `step` ist `context`, `answer`, "
            "`archiv` (die Frage geht ins Beschluss-Archiv) oder `lookup` "
            "(Lotti schlägt in den Daten nach; `text` sagt, was — nur mit "
            "dem Schalter `lotti-werkzeuge`)\n"
            "- `token` — ein Stück Erklärungstext (`text`)\n"
            "- `replace` — ersetzt den bisher gesendeten Text vollständig\n"
            "- `done` — Schluss-Ereignis mit `mode` (`deterministic` für die "
            "Wege ohne Modell, `handoff` für eine Archivfrage, die ohne "
            "Modellaufruf direkt an `POST /council/ask` geht — der Strom "
            "trägt dann keinen Text und kein `conversation_id` —, sonst "
            "`explain`), `next` (`ratsfrage`, wenn die "
            "Frage ins Beschluss-Archiv gehört, sonst `null`), `next_page` "
            "(`{route, title}` einer anderen Haushalts-Seite, auf der die "
            "Sache ausführlich steht — geprüft gegen die bekannten Seiten und "
            "die Rechte des Kontos, sonst `null`), `glossary` "
            "(die geprüften Fachwörter im Kontext), `evidence` (die Papiere "
            "hinter den Haushaltszahlen, die im Prompt standen — je Eintrag "
            "`label`, `year` und `url`; höchstens fünf, leer bei den Wegen "
            "ohne Modell) und `timings`\n"
            "- `error` — die Erklärung ist fehlgeschlagen (`message`)\n\n"
            "Ein Verbindungsabriss ist folgenlos: Der Client kann erneut fragen."
        ),
        "content": {"text/event-stream": {"schema": {"type": "string"}}},
    },
    400: {"description": "Zu dieser Seite gibt es keine Erklärung (mit Grund im `detail`)."},
    403: {"description": "Die Seite gehört zu einem Recht, das dieses Konto nicht hat."},
}

#: ``POST /api/council/party-meinungen/stream`` — „Aus den Ratsdebatten“, live.
SSE_PARTEIEN: dict[int | str, dict[str, Any]] = {
    200: {
        "description": (
            "Server-Sent Events (`text/event-stream`). Jeder Rahmen ist eine "
            "`data:`-Zeile mit einem JSON-Objekt, das ein Feld `type` trägt:\n\n"
            "- `step` — Suchweg (`step` ist `search`, `anchor` oder `summarize`, "
            "mit `text` für den Schritt und `detail` für das Ergebnis)\n"
            "- `party` — eine fertige Fraktions-Position (`party`, wie ein Eintrag "
            "in `PartyOpinions.parties`), sobald sie verdichtet ist\n"
            "- `done` — Schluss-Ereignis mit `parties` (vollständige, nach "
            "Redeanteil sortierte Liste) und `without_speeches`"
        ),
        "content": {"text/event-stream": {"schema": {"type": "string"}}},
    },
}

#: ``GET /api/admin/live-probe`` — der O1-Stream als Transkript, live.
SSE_LIVE_PROBE: dict[int | str, dict[str, Any]] = {
    200: {
        "description": (
            "Server-Sent Events (`text/event-stream`). Jeder Rahmen ist eine "
            "`data:`-Zeile mit einem JSON-Objekt und einem Feld `type`:\n\n"
            "- `status` — Text zum Stand (`text`), etwa „verbunden\"\n"
            "- `segment` — eine fertige Äußerung: `start`/`end` in Sekunden "
            "seit Beginn, `text`, `wall` = Sekunden seit Beginn auf der "
            "Server-Uhr (die Differenz zu `end` ist der Verzug)\n"
            "- `done` — Schluss mit `segments` (Zahl) und `seconds`\n"
            "- `error` — abgebrochen (`message`)"
        ),
        "content": {"text/event-stream": {"schema": {"type": "string"}}},
    },
    409: {"description": "Es läuft schon eine Probe — nur eine zugleich."},
}

#: ``GET /api/council/deep-research/{job_id}/events`` — die tiefe Recherche.
SSE_RECHERCHE: dict[int | str, dict[str, Any]] = {
    200: {
        "description": (
            "Server-Sent Events (`text/event-stream`). Erst ein Replay aller "
            "Ereignisse ab `ab`, dann live weiter. Jeder Rahmen ist eine "
            "`data:`-Zeile mit einem JSON-Objekt und einem Feld `type`:\n\n"
            "- `phase` — `zerlegen`, `lesen` (mit `dokumente`) oder `schreiben`\n"
            "- `facets` — die Namen der Facetten, in die die Frage zerfällt\n"
            "- `facette` — eine Facette ist fertig (`name`, `treffer`)\n"
            "- `sources` — die Quellen der Recherche\n"
            "- `token` — ein Stück Berichtstext (`text`)\n"
            "- `replace` — ersetzt den bisher gesendeten Text vollständig\n"
            "- `done` — Schluss-Ereignis mit `cited`, `documents_read` und "
            "`premium_model` (`true`, wenn der Bericht mit dem größeren Modell "
            "des Rechts `premium_models` entstand)\n"
            "- `gestoppt` — auf Wunsch abgebrochen (`facets_done`)\n"
            "- `fehler` — die Recherche ist fehlgeschlagen\n\n"
            "Ein Verbindungsabriss ist folgenlos — der Job läuft im Backend "
            "weiter, der Client verbindet sich einfach neu."
        ),
        "content": {"text/event-stream": {"schema": {"type": "string"}}},
    },
    410: {"description": "Die Recherche ist nicht mehr aktiv — den Snapshot "
                         "über `GET /api/council/deep-research/{job_id}` laden."},
}

#: ``GET /api/council/plan-bild/{document_id}`` — die gerenderte Planzeichnung.
CALENDAR_ICS: dict[int | str, dict[str, Any]] = {
    200: {
        "description": (
            "Der Kalender des Kontos als ICS (RFC 5545): die Sitzungen der "
            "abonnierten Ausschüsse und zu den eigenen Themen, je Termin die "
            "wichtigsten Punkte und der Link zur Sitzungsseite. Für Kalender-"
            "Apps gedacht, die die Adresse alle paar Stunden abrufen."
        ),
        "content": {"text/calendar": {"schema": {"type": "string"}}},
    },
    404: {"description": "Unbekannte oder erneuerte Kalender-Adresse."},
}


#: ``GET /api/council/indexnow-key/{file}`` — the IndexNow key file.
INDEXNOW_KEY_FILE: dict[int | str, dict[str, Any]] = {
    200: {
        "description": (
            "The IndexNow key as plain text. Search engines fetch it as "
            "`/<key>.txt` on the site to check that a submission of changed "
            "addresses comes from the owner (council/indexnow.py)."
        ),
        "content": {"text/plain": {"schema": {"type": "string"}}},
    },
    404: {"description": "No key set, or the file name is not the key."},
}


SEITENBILD_JPEG: dict[int | str, dict[str, Any]] = {
    200: {
        "description": (
            "Eine Seite einer Unterlage als JPEG, für die Vorschau an einem "
            "Notiz-Verweis. `w` ist 320, 640 oder 1280 (die Vergrößerung). Eine getfile-Kennung nennt "
            "ein festes Dokument, die Antwort ist deshalb lange cachebar."
        ),
        "content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}},
    },
    404: {"description": "Unbekannte Unterlage oder Seite, die es nicht gibt."},
    413: {"description": "Die Unterlage ist für eine Vorschau zu groß."},
    502: {"description": "Das Ratsinfo hat das PDF nicht geliefert."},
    503: {"description": "Auf diesem Server gibt es keine Vorschau (PyMuPDF fehlt)."},
}


class SharedNoteMember(TypedDict):
    """Ein Mitglied einer gemeinsamen Notiz — Anzeigename, keine Adresse."""
    user_id: int
    display_name: str
    role: Literal["owner", "editor"]


class PendingGrant(TypedDict):
    """Hat eine Einladung per Adresse angenommen und wartet auf den
    Notizschlüssel — den verpackt der Browser eines Mitglieds für ``public_key``,
    aber nur, wenn er ``token`` verschlüsselt in der Notiz findet."""
    invite_id: str
    user_id: int
    display_name: str
    public_key: str
    token: str


class NoteGrant(TypedDict):
    """Der Notizschlüssel, per ECDH für den öffentlichen Schlüssel des
    Eingeladenen verpackt: kurzlebiger öffentlicher Schlüssel, IV, Geheimtext."""
    epk: str
    iv: str
    ct: str


class NoteInvitation(TypedDict):
    """Eine Einladung per Adresse aus Sicht des eingeladenen Kontos."""
    id: str
    note_id: str
    target_kind: Literal["agenda_item", "decision"]
    target_key: str
    target_title: str | None
    inviter_name: str
    created_at: str
    expires_at: str
    accepted: bool
    grant: NoteGrant | None
    already_member: bool


class NoteIdentity(TypedDict):
    """Das eigene Schlüsselpaar: öffentlich roh (P-256, 65 Byte), privat mit
    dem eigenen Datenschlüssel verpackt."""
    public_key: str
    private_iv: str
    private_ct: str
    key_version: int


class NoteIdentityState(TypedDict):
    identity: NoteIdentity | None


class SharedNote(TypedDict):
    """Eine gemeinsame Notiz aus Sicht eines Mitglieds: der eigene, mit dem
    eigenen Datenschlüssel verpackte Notizschlüssel und wer dabei ist. Den
    Inhalt gibt es nur verschlüsselt über die Live-Verbindung."""
    id: str
    target_kind: Literal["agenda_item", "decision"]
    target_key: str
    role: Literal["owner", "editor"]
    owner_id: int
    key_iv: str
    key_ct: str
    key_version: int
    members: list[SharedNoteMember]
    pending: list[PendingGrant]
    created_at: str
    updated_at: str
    #: Nur in der Liste aller gemeinsamen Notizen (ohne Filter).
    target: NotRequired[NoteTarget | None]


class SharedNoteList(TypedDict):
    notes: list[SharedNote]
    #: Offene Einladungen per Adresse AN dieses Konto (zum selben Ziel, wenn gefiltert).
    invitations: list[NoteInvitation]


class SharedNoteInvite(TypedDict):
    """Eine Einladung. Der Link entsteht im Browser: Kennung hier, Geheimnis
    im Anker, den der Server nie sieht."""
    id: str
    expires_at: str
    created_at: str


class SharedNoteInvites(TypedDict):
    invites: list[SharedNoteInvite]


class NoteInviteInfo(TypedDict):
    """Was die Seite einer Einladung zeigt — und der verpackte Notizschlüssel,
    den nur der Anker des Links aufschließt."""
    invite_id: str
    note_id: str
    target_kind: Literal["agenda_item", "decision"]
    target_key: str
    target_title: str | None
    inviter_name: str
    iv: str
    ciphertext: str
    expires_at: str
    already_member: bool


class LiveTicket(TypedDict):
    """Einmal-Kennung für die Live-Verbindung, eine Minute gültig."""
    ticket: str
    expires_in: int


class DocumentPages(TypedDict):
    """Wie viele Seiten eine Unterlage hat — für das Blättern in der Vorschau."""
    document_id: int
    n_pages: int


THEMENBILD_JPEG: dict[int | str, dict[str, Any]] = {
    200: {
        "description": (
            "Ein Bild der Themenseite als JPEG: eine Seite einer öffentlichen "
            "Anlage aus dem Ratsinfo, einmal gerendert. `w` ist 640 oder 1280. "
            "Die Seite ändert sich nie, die Antwort ist `immutable`."
        ),
        "content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}},
    },
}


PLANZEICHNUNG_JPEG: dict[int | str, dict[str, Any]] = {
    200: {
        "description": (
            "Die gerenderte Planzeichnung als JPEG. `?thumb=true` liefert die "
            "Vorschaugröße. Ein gerendertes Blatt ändert sich nie, die Antwort "
            "ist deshalb `immutable` und dreißig Tage cachebar."
        ),
        "content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}},
    },
    404: {"description": "Zu dieser Anlage gibt es kein gerendertes Bild."},
}


WAHLABEND_PNG: dict[int | str, dict[str, Any]] = {
    200: {
        "description": (
            "Der Stand des Wahlabends als teilbares Bild (PNG, 1200×630 — die "
            "Größe, die Messenger und soziale Netze als Vorschau erwarten): "
            "Halbkreis der Sitze, Legende, Quelle. `?feld=projected_seats` "
            "zeigt die Hochrechnung statt des ausgezählten Standes. Eine "
            "Minute cachebar, so schnell ändern sich die Zahlen nicht."
        ),
        "content": {"image/png": {"schema": {"type": "string", "format": "binary"}}},
    },
    404: {"description": "Der Wahlabend ist noch nicht freigeschaltet (Feature-Schalter `wahlabend`)."},
}

STICHWAHL_PNG: dict[int | str, dict[str, Any]] = {
    200: {
        "description": (
            "Der Stand der Stichwahl als Bild zum Teilen (PNG): die beiden "
            "Namen mit Anteil, Balken und Stimmen, der Auszählungsstand, die "
            "Hochrechnung und Lotti. `?format=beitrag` (1080×1350, Vorgabe), "
            "`story` (1080×1920) oder `quer` (1200×630, Link-Vorschau). "
            "15 Sekunden cachebar."
        ),
        "content": {"image/png": {"schema": {"type": "string", "format": "binary"}}},
    },
    404: {"description": "Wahlabend nicht freigeschaltet, oder es steht keine Stichwahl an."},
}


WAHLABEND_KARTE_PNG: dict[int | str, dict[str, Any]] = {
    200: {
        "description": (
            "Die Karte zum Teilen (PNG): wie eine Liste (`?list=`), eine "
            "Liste im Wahlbereich (`&area=`) oder eine Person (`&position=`) "
            "abgeschnitten hat — Anteil, Sitze, Stimmen, Abstand zu 2021 bzw. "
            "Personenstimmen und Status, dazu Lotti mit dem Dank an die "
            "Wählenden. `&format=beitrag` (1080×1350, Vorgabe), `story` "
            "(1080×1920) oder `quer` (1200×630); `&compare=false` lässt den "
            "Abstand zu 2021 weg. Eine Minute cachebar."
        ),
        "content": {"image/png": {"schema": {"type": "string", "format": "binary"}}},
    },
    404: {"description": "Wahlabend nicht freigeschaltet, oder Liste/Wahlbereich/Listenplatz gibt es nicht."},
}


# --------------------------------------------------------------------------
# Wahlabend (Ratswahl 13.09.2026) — GET /api/wahlabend
# --------------------------------------------------------------------------


class ElectionInfo(TypedDict):
    """Wer wählt was, wann — aus ``kommunalwahl/wahlen/``.

    Bis 09/2026 trug diese Form nur Datum, Sitzzahl und den amtlichen Titel;
    „Ratswahl Oldenburg", „13. September 2026" und der Wahlschluss standen
    daneben als Literale im Frontend. Jetzt kommt beides von hier — eine
    andere Wahl in der Registry ändert die Seite, ohne dass jemand eine
    Überschrift nachzieht.
    """
    #: Kennung der Wahl, z. B. „ratswahl-2026".
    slug: str
    date: str
    seats: int
    #: Der amtliche Titel („Wahl des Rates der Stadt Oldenburg (Oldb)").
    title: str
    #: Die kurze Form für Überschriften und Kicker („Ratswahl Oldenburg").
    short_title: str
    #: Wahlschluss mit Zeitzone (ISO) — Grundlage von Countdown und Abruftakt.
    polls_close: str
    #: „vorbereitung" | „live" | „rueckblick".
    status: str
    presentation_url: str
    #: Name der Vergleichswahl für ``seats_previous``/``share_previous_pct“ —
    #: „2021" bei der Ratswahl 2026. Leer, wenn es keine Vorwahl gibt; dann
    #: zeigen beide Seiten den Vergleich gar nicht.
    previous_label: str
    #: „amtlich" | „vorlaeufig". Amtlich nur, wenn der Stand VOLLSTÄNDIG
    #: ausgezählt ist und der eingefrorene Stand dieser Wahl als amtlich
    #: vermerkt ist (``archive.result_status``) — dann sind die Zahlen hier
    #: dieselben, die der Wahlausschuss festgestellt hat. Bis 10/2026 stand
    #: unter jeder Fassung „kein amtliches Ergebnis", auch drei Wochen nach
    #: der Feststellung.
    result_status: str


class ElectionSource(TypedDict):
    """Woher die Zahlen kommen und ob der Abruf gerade klappt. ``fetched_at``
    ist unser Abruf, ``last_modified`` der Stand der CSV beim Votemanager."""
    fetched_at: str | None
    last_modified: str | None
    ok: bool
    error: str | None


class ElectionProgress(TypedDict):
    districts_total: int
    districts_counted: int


class ElectionTotals(TypedDict):
    eligible: int | None
    voters: int | None
    turnout_pct: float | None
    valid_votes: int | None
    invalid_ballots: int | None


class ElectionCandidate(TypedDict):
    position: int
    name: str
    occupation: str | None
    born: int | None
    #: Personenstimmen; ``None``, solange sie nicht ausgezählt sind.
    votes: int | None
    #: "direct" | "list" | "transfer" — oder ``None``: kein Sitz.
    elected: str | None
    projected_votes: int | None
    projected_elected: str | None
    #: Wie viele Personenstimmen bis zum Sitz fehlen: 0 = drin, ``None`` =
    #: außer Reichweite oder nicht berechenbar.
    votes_to_seat: int | None


class ElectionAreaParty(TypedDict):
    slug: str
    votes: int | None
    list_votes: int | None
    candidate_votes: int | None
    share_pct: float | None
    seats: int | None
    projected_seats: int | None
    #: Leer bei ``/api/wahlabend?area_candidates=false`` — die Seite holt die
    #: Kandidaturen erst mit dem Reiter, der sie zeigt.
    candidates: list[ElectionCandidate]


class ElectionArea(TypedDict):
    number: int
    roman: str
    name: str
    districts_total: int
    districts_counted: int
    totals: ElectionTotals
    parties: list[ElectionAreaParty]


class ElectionPartyArea(TypedDict):
    """Ein Wahlbereich aus der Sicht EINER Liste — die Rangfolge, in der sie
    dort stark ist. Gemeint sind die absoluten Stimmen, nicht der Anteil: Ein
    Wahlbereich mit 22.000 Wahlberechtigten schlägt einen mit 12.000 auch
    dann, wenn der Prozentwert dort niedriger ist — und die Sitze folgen den
    Stimmen (§ 37 Abs. 3), nicht den Prozenten."""
    area: int
    roman: str
    name: str
    #: Rang innerhalb dieser Liste, 1 = ihr stärkster Wahlbereich.
    rank: int
    votes: int | None
    share_pct: float | None
    seats: int | None
    projected_seats: int | None
    #: Der Hare/Niemeyer-Rest dieser Liste in diesem Wahlbereich (§ 37 Abs. 3)
    #: und der gemeinsame Nenner — zusammen der „Zugriff" auf die Restsitze.
    #: ``None``, solange nichts ausgezählt ist oder die Liste keinen Sitz hat.
    remainder: int | None
    remainder_quota: int | None
    #: Hier ist der LETZTE Sitz dieser Liste gelandet (größter noch bedienter
    #: Rest) …
    took_last_seat: bool
    #: … und hierhin ginge ihr nächster.
    next_seat: bool


class ElectionParty(TypedDict):
    index: int
    slug: str
    short: str
    name: str
    kind: str
    color: str
    color_dark: str
    candidates_total: int
    votes: int | None
    share_pct: float | None
    seats: int | None
    projected_seats: int | None
    #: Sitze und Anteil derselben Liste bei der VORWAHL — wie die heißt, sagt
    #: ``ElectionInfo.previous_label``. Hieß bis 09/2026 ``seats_2021`` /
    #: ``share_2021_pct``: ein Jahr im Feldnamen, das bei der nächsten Wahl
    #: nicht mehr stimmt und das kein Client umbenennen kann.
    seats_previous: int | None
    share_previous_pct: float | None
    #: Stufe 1 (stadtweit): Stimmen bis zum nächsten Sitz bzw. bis zum
    #: Verlust eines Sitzes. ``None`` = nicht erreichbar / kein Sitz.
    votes_to_next_seat: int | None
    votes_to_lose_seat: int | None
    #: Die Wahlbereiche dieser Liste in ihrer Rangfolge, stärkster zuerst.
    #: Dieselben Zahlen stehen auch in ``ElectionArea.parties`` — dort nach
    #: Wahlbereich sortiert, hier nach Liste. Wer „wo ist diese Liste stark?"
    #: fragt, soll nicht sechs Wahlbereiche durchsuchen müssen.
    areas: list[ElectionPartyArea]


class ElectionMandate(TypedDict):
    slug: str
    area: int
    position: int | None
    name: str | None
    votes: int | None
    #: "direct" | "list" | "transfer" | "unknown" (Personenstimmen fehlen).
    kind: str


class ElectionHistoryPoint(TypedDict):
    """Ein Minutenstand des Abends — für den Verlauf (Auszählung, Anteile, Sitze)."""
    at: str
    districts_counted: int
    #: Slug -> Stimmenanteil in Prozent (nur Listen mit Stimmen).
    shares: dict[str, float]
    #: Slug -> Sitze nach aktuellem Stand.
    seats: dict[str, int]


class ElectionNight(TypedDict):
    #: "live" (Votemanager) oder "probe" (Zahlen von 2021 im Register von 2026).
    dataset: str
    #: "before" (nichts ausgezählt) | "counting" | "complete".
    phase: str
    person_votes_available: bool
    election: ElectionInfo
    source: ElectionSource
    progress: ElectionProgress
    totals: ElectionTotals
    parties: list[ElectionParty]
    areas: list[ElectionArea]
    mandates: list[ElectionMandate]
    projected_mandates: list[ElectionMandate]
    #: Menschentext: Losfälle, unbesetzte Sitze, fehlende Personenstimmen.
    notes: list[str]
    computed_at: str
    #: Der Verlauf des Abends, ältester Punkt zuerst; leer vor der Auszählung.
    history: list[ElectionHistoryPoint]


class ElectionTopEntry(TypedDict):
    label: str
    #: Sitze (Ratswahl) — ``null`` bei einer Mehrheitswahl.
    seats: int | None
    #: Anteil in Prozent (Mehrheitswahl) — ``null`` bei einer Ratswahl.
    pct: float | None
    color: str
    color_dark: str


class ElectionListItem(TypedDict):
    """Eine Zeile der Übersicht unter ``/wahlen``."""
    slug: str
    short_title: str
    title: str
    date: str
    polls_close: str
    #: „council" (Sitze) oder „mayor" (Prozente, auch Stichwahl).
    kind: str
    #: „vorbereitung" | „live" | „rueckblick".
    status: str
    #: Wo diese Wahl zu sehen ist — leer, wenn es keine Seite dafür gibt.
    path: str
    #: Das Ergebnis in einem Satz; ``null``, solange es keines gibt.
    summary: str | None
    #: Ist das die Wahl, auf die gerade alles zeigt (``elections.focus``)?
    focus: bool
    #: „amtlich" | „vorlaeufig" — aus dem eingefrorenen Stand
    #: (``archive.result_status``).
    result_status: str
    #: Der Weg zum Tippspiel dieser Wahl — leer, wenn es keines gibt ODER die
    #: fragende Person nicht hineindarf. Die Entscheidung trifft das Backend:
    #: Ein Link, den man sieht und nicht benutzen kann, ist schlechter als
    #: keiner.
    tipp_path: str
    #: Es GIBT ein Tippspiel, aber nur mit Konto — und hier fragt niemand mit
    #: Konto. Das eine ehrliche Signal, aus dem die Seite einen Grund zum
    #: Registrieren machen darf; ohne es müsste sie raten.
    tipp_locked: bool
    #: Die vorderen Listen bzw. Kandidaturen mit Sitzen/Anteil und Farbe —
    #: für eine Zeile aus Punkten, wie die Designsprache sie erlaubt (8-px-Dots,
    #: nie Flächen). Leer, solange es kein Ergebnis gibt.
    top: list[ElectionTopEntry]


class ElectionList(TypedDict):
    elections: list[ElectionListItem]


class ElectionAreaRef(TypedDict):
    number: int
    roman: str
    name: str


class ElectionDistrictParty(TypedDict):
    slug: str
    votes: int | None
    share_pct: float | None


class ElectionDistrict(TypedDict):
    """Ein Wahlbezirk — die kleinste Einheit, die die Stadt veröffentlicht.
    2026: 91 an der Urne, 42 für die Briefwahl."""
    number: int
    name: str
    #: Der Wahlbereich, zu dem er zählt (1…6).
    area: int
    #: Briefwahlbezirk (Nummer ab 900)? Er zählt zum Wahlbereich, hat aber
    #: keine Fläche auf der Karte — die Stimmen kommen von überall her.
    postal: bool
    counted: bool
    reports_expected: int
    reports_received: int
    totals: ElectionTotals
    parties: list[ElectionDistrictParty]


class ElectionDistrictList(TypedDict):
    """``GET /api/wahlabend/wahlbezirke`` — derselbe Stand, eine Ebene tiefer.

    Bewusst ein eigener Endpunkt und nicht Teil von ``ElectionNight``:
    133 Bezirke mal 16 Listen sind über 2.000 Zahlen, und die Seite braucht
    sie erst, wenn jemand die Karte aufmacht. Personenstimmen je Bezirk
    stehen NICHT darin — die CSV kennt sie, aber 133 × 383 Zahlen
    beantworten keine Frage, die jemand hat.
    """
    dataset: str
    phase: str
    election: ElectionInfo
    #: Wie viele Bezirke es gibt und wie viele davon gezählt sind.
    total: int
    counted: int
    districts: list[ElectionDistrict]


class ElectionDistrictRankRow(TypedDict):
    """Ein Wahlbezirk in der Rangliste EINER Liste."""
    #: Rang nach der gewählten Sortierung — ``None``, solange nicht gezählt.
    rank: int | None
    number: int
    name: str
    area: int
    area_roman: str
    #: Briefwahlbezirk (9xy: x = Wahlbereich, y zählt durch). Er hat keine
    #: Fläche, aber einen Wahlbereich — und der steht hier ausdrücklich.
    postal: bool
    counted: bool
    votes: int | None
    share_pct: float | None
    valid_votes: int | None


class ElectionDistrictRanking(TypedDict):
    """``GET /api/wahlabend/wahlbezirke/rangliste`` — alle Wahlbezirke aus
    der Sicht EINER Liste, sortiert. Die Frage dahinter (15.09.2026): „Wo hat
    meine Liste in den Wahllokalen der Stadt wie gut abgeschnitten?" Die
    Karte zeigt das als Tönung, diese Liste als Zahl mit Rang — und die
    rechnet der Server, nicht der Browser."""
    dataset: str
    phase: str
    election: ElectionInfo
    party: str
    #: "share" (Anteil) oder "votes" (Stimmen).
    sort: str
    #: Auf einen Wahlbereich beschränkt — sonst ``None`` (ganze Stadt).
    area: int | None
    total: int
    counted: int
    rows: list[ElectionDistrictRankRow]


class ElectionCandidateParty(TypedDict):
    """Eine Liste in der Kandidaten-Rangliste — mit dem Verhältnis, das die
    Frage „wie kommt jemand auf so viele Personenstimmen?" beantwortet:
    Wie viel von dem, was eine Liste bekommt, ging an Personen statt an die
    Liste? Gemessen 2026: SPD 50 %, CDU 48 %, Grüne 35 %, AfD 36 %."""
    slug: str
    short: str
    name: str
    color: str
    color_dark: str
    candidates_total: int
    #: Stadtweit: Listenstimmen, Personenstimmen und der Personen-Anteil an
    #: beiden — ``None``, solange nichts ausgezählt ist.
    list_votes: int | None
    candidate_votes: int | None
    personal_pct: float | None


class ElectionCandidateRow(TypedDict):
    """Eine Kandidatur, stadtweit einsortiert."""
    #: Rang nach Personenstimmen über ALLE Kandidaturen der Wahl — bleibt
    #: auch gefiltert der stadtweite Rang (Platz 7 der Stadt ist Platz 7,
    #: auch wenn nur die eigene Liste gezeigt wird). ``None`` ohne Stimmen.
    #:
    #: **Mit einem Wahlbezirks-Filter zählt der Bezirk**: Dort sind die
    #: Stimmen die dieses Wahllokals, und ein stadtweiter Rang daneben wäre
    #: eine Zahl aus einer anderen Rechnung.
    rank: int | None
    party: str
    party_short: str
    color: str
    color_dark: str
    area: int
    area_roman: str
    area_name: str
    position: int
    name: str
    occupation: str | None
    born: int | None
    votes: int | None
    #: Anteil dieser Person an ALLEN Stimmen ihrer Liste im Wahlbereich
    #: (Liste + Personen). Das ist die Zahl hinter „hat die Liste getragen".
    party_share_pct: float | None
    #: "direct" | "list" | "transfer" — oder ``None``: kein Sitz.
    elected: str | None
    projected_elected: str | None
    votes_to_seat: int | None
    #: Der Wahlbezirk, in dem diese Kandidatur die meisten Personenstimmen
    #: geholt hat — ihre Hochburg. Das ist die EINZIGE Art, wie ein
    #: Wahlbezirk zu einer Kandidatur gehört: Sie tritt im Wahlbereich an und
    #: bekommt in jedem seiner 15 bis 24 Bezirke Stimmen; einer davon ist der
    #: stärkste. ``None``, solange keine Personenstimmen vorliegen.
    top_district: int | None
    top_district_name: str
    top_district_votes: int | None
    #: Ist die Hochburg ein Briefwahlbezirk? Dann ist sie kein Ort, sondern
    #: ein Stapel — das gehört dazugesagt.
    top_district_postal: bool
    #: Nur im Wahlbezirks-Filter: die Stimmen DERSELBEN Kandidatur im ganzen
    #: Wahlbereich. Erst neben ihr sagt die Bezirkszahl etwas — 105 von 1.539
    #: heißt, dass dieses Wahllokal ein Vierzehntel ihrer Stimmen trug.
    #: ``None`` ohne Filter: Dort IST ``votes`` schon die große Zahl.
    area_votes: int | None


class ElectionWatchEntry(TypedDict):
    """Eine beobachtete Kandidatur — der Merker plus ihre aktuelle Zeile."""
    #: Die Kennung des Merkers (zum Entfernen).
    id: int
    election: str
    party: str
    area: int
    position: int
    #: Der Name, wie er beim Merken galt. Er steht auch dann da, wenn die
    #: Kandidatur in der aktuellen Antwort fehlt — ein leerer Eintrag wäre
    #: schlimmer als ein alter Name.
    name: str
    subtitle: str
    #: Die aktuelle Zeile aus der Rangliste; ``None``, wenn es diese
    #: Kandidatur in dieser Wahl nicht (mehr) gibt.
    row: ElectionCandidateRow | None


class ElectionWatchList(TypedDict):
    """``GET /api/wahlabend/beobachtet`` — die gemerkten Kandidaturen EINES
    Kontos, mit dem Stand von jetzt. Eine Antwort statt 383 Zeilen für fünf
    Namen."""
    election: ElectionInfo
    entries: list[ElectionWatchEntry]


class ElectionCandidateDistrict(TypedDict):
    """Ein Wahlbezirk aus der Sicht EINER Kandidatur."""
    number: int
    name: str
    postal: bool
    counted: bool
    votes: int | None
    #: Anteil an ALLEN Personenstimmen dieser Kandidatur — die Spalte summiert
    #: sich auf 100 %. Das ist die Zahl, die zeigt, ob jemand gleichmäßig
    #: gewählt wurde oder eine Hochburg hat.
    share_pct: float | None
    #: Und ihr Anteil an allen Stimmen der eigenen Liste in DIESEM Bezirk —
    #: dieselbe Frage wie in der Rangliste, nur je Wahllokal.
    party_share_pct: float | None


class ElectionCandidateDetail(TypedDict):
    """``GET /api/wahlabend/kandidat`` — eine Kandidatur in allen ihren
    Wahlbezirken.

    Die Gegenrichtung zur Rangliste: Dort steht je Wahlbezirk, wer vorn lag;
    hier steht je Kandidatur, wo ihre Stimmen herkamen. Beides sind Schnitte
    durch dieselbe Tabelle aus der Bezirksdatei.
    """
    dataset: str
    phase: str
    election: ElectionInfo
    party: str
    party_short: str
    color: str
    color_dark: str
    area: int
    area_roman: str
    area_name: str
    position: int
    name: str
    occupation: str | None
    born: int | None
    #: Die Personenstimmen im ganzen Wahlbereich — die Summe der Bezirke.
    votes: int | None
    elected: str | None
    #: Alle Wahlbezirke des Wahlbereichs, stärkster zuerst. Auch die mit null
    #: Stimmen: „hier hat mich niemand angekreuzt" ist eine Auskunft.
    districts: list[ElectionCandidateDistrict]


class ElectionDistrictRef(TypedDict):
    """Ein Wahlbezirk, nur mit dem, was eine Auswahl braucht."""
    number: int
    name: str
    area: int
    postal: bool


class ElectionCandidateRanking(TypedDict):
    """``GET /api/wahlabend/kandidaten`` — alle Kandidaturen einer Ratswahl,
    sortiert und gefiltert vom Server, damit Web und App dieselbe Liste
    zeigen (und keiner sie im Browser nachsortiert)."""
    dataset: str
    phase: str
    person_votes_available: bool
    election: ElectionInfo
    #: Wie sortiert wurde: "votes" | "party" | "area" | "name".
    sort: str
    #: Die angewandten Filter — ``None`` = kein Filter.
    party: str | None
    area: int | None
    #: Ein WAHLBEZIRK als Filter — die Ebene unter dem Wahlbereich, also ein
    #: Wahllokal. Jede Kandidatur HAT Stimmen in jedem Wahlbezirk ihres
    #: Wahlbereichs — 15 bis 24 Zahlen, nicht eine. Deshalb ist der
    #: Wahlbezirk ein Ausschnitt und keine Spalte: Gesetzt werden die
    #: Kandidaturen dieses Wahlbereichs gezeigt, und ``votes``,
    #: ``party_share_pct`` und ``rank`` sind die aus DIESEM Wahlbezirk —
    #: nicht die der Stadt.
    district: int | None
    #: Name des Wahllokals („504 Grundschule Bümmerstede"); leer ohne Filter.
    district_name: str
    #: Alle Wahlbezirke zur Auswahl, aufsteigend — damit die Oberfläche für
    #: die Liste keine zweite Abfrage braucht.
    districts: list[ElectionDistrictRef]
    #: Kandidaturen insgesamt und davon gezeigt.
    total: int
    shown: int
    parties: list[ElectionCandidateParty]
    areas: list[ElectionAreaRef]
    rows: list[ElectionCandidateRow]


# ------------------------------------------------------------------ OB-Wahl (election/mayor.py)

class MayorCandidate(TypedDict):
    slug: str
    name: str
    #: Kurzform der vorschlagenden Partei/Wählergruppe; leer bei einem
    #: Namen, den die Ergebnisdarstellung nicht zuordnen konnte.
    #:
    #: **Das ist der Wahlvorschlag, nicht die Parteimitgliedschaft.** Auf dem
    #: Stimmzettel steht je Kandidatur genau eine Liste; wer sie aufgestellt
    #: hat, muss weder ihr Mitglied sein noch ihre einzige Unterstützung
    #: haben. 2026 in Oldenburg: Jascha Rohr steht als GRÜNE auf dem Zettel,
    #: ist parteilos, wurde von Grünen UND CDU aufgestellt und wird von Volt
    #: unterstützt — § 45d NKWG kennt je Person nur einen Wahlvorschlag. Die
    #: Felder darunter machen den Unterschied sichtbar, statt ihn zu verschweigen.
    party: str
    #: Der volle amtliche Name des Wahlvorschlags („BÜNDNIS 90/DIE GRÜNEN
    #: (GRÜNE)"), wie er in der Bekanntmachung steht.
    nominated_by: str
    #: Parteilos — nach eigener Angabe bzw. der der vorschlagenden Liste.
    #: ``False`` heißt NICHT „Mitglied": Es heißt, dass uns dazu nichts
    #: Belegtes vorliegt.
    independent: bool
    #: Parteien, die die Person auf einer eigenen Versammlung aufgestellt
    #: haben, aber nicht auf dem Stimmzettel stehen — Kurznamen, leer im
    #: Normalfall (2026: „CDU" bei Rohr).
    co_nominated_by: list[str]
    #: Weitere Listen, die diese Kandidatur unterstützen, ohne sie
    #: aufzustellen — Kurznamen, leer im Normalfall (2026: „Volt" bei Rohr).
    supported_by: list[str]
    #: Warum trotz mehrerer Aufstellungen nur ein Wahlvorschlag auf dem
    #: Zettel steht — ein Satz für die Seite; leer, wenn es nichts zu
    #: erklären gibt.
    ballot_note: str
    #: Belege für die beiden Angaben darüber. Sie stehen NICHT in der
    #: amtlichen Bekanntmachung; ohne Quelle zeigt die Seite sie nicht.
    #: Mehrere, weil zwei Gruppen dieselbe Kandidatur unabhängig voneinander
    #: unterstützen können — dann deckt ein Link nicht beide Aussagen.
    note_sources: list[str]
    votes: int | None
    share_pct: float | None
    #: Nur in einer Stichwahl: der Anteil dieser Person im ERSTEN Wahlgang.
    #: ``null`` sonst — der erste Wahlgang vergleicht sich mit nichts.
    first_round_pct: float | None
    #: Farbe der vorschlagenden Liste (hell/dunkel); leer bei einem
    #: Einzelwahlvorschlag — dann zeichnet die Seite neutral.
    color: str
    color_dark: str


class MayorElectionInfo(TypedDict):
    """Welche Wahl das hier ist — aus ``kommunalwahl/wahlen/``.

    Stand bis 09/2026 nicht in der Antwort: Es gab genau eine OB-Wahl, und
    die Seite kannte sie auswendig. Mit der Stichwahl am 27.09. sind es zwei,
    und die Überschrift darf nicht mehr im Frontend stehen."""
    slug: str
    title: str
    short_title: str
    date: str
    #: Wahlschluss mit Zeitzone (ISO) — Grundlage des Countdowns.
    polls_close: str
    #: Ist das eine Stichwahl? Dann trägt ``first_round_pct`` je Kandidatur
    #: das Ergebnis des ersten Wahlgangs.
    is_runoff: bool
    presentation_url: str
    #: "amtlich" | "vorlaeufig" — the electoral committee's finding, once every
    #: district is in (``archive.result_status``). A trial run is never official.
    result_status: str


class MayorDistrictEntry(TypedDict):
    """Ein Wahlbezirk einer OB-Wahl mit seinem Stand."""
    number: int
    name: str
    area: int
    #: Briefwahlbezirk (ab 900): zählt zum Wahlbereich, hat keinen Ort.
    postal: bool
    counted: bool
    eligible: int | None
    voters: int | None
    valid_votes: int | None
    #: Slug → Stimmen; ``None``, solange der Bezirk nicht gemeldet hat.
    votes: dict[str, int | None]
    #: Dieselben Slugs im ERSTEN Wahlgang — nur bei einer Stichwahl, sonst
    #: leer. Das ist die Vergleichsgröße für Karte und Hochrechnung; die
    #: Seite soll sie nicht ein zweites Mal holen müssen.
    first_round: dict[str, int | None]


class MayorDistrictList(TypedDict):
    """``GET /api/wahlabend/stichwahl/bezirke`` — die 133 Wahlbezirke der
    Stichwahl. Eigener Endpunkt, weil die Seite sie erst für Karte und
    Hochrechnung braucht und ``MayorNight`` schlank bleiben soll."""
    dataset: str
    phase: str
    election: MayorElectionInfo
    total: int
    counted: int
    districts: list[MayorDistrictEntry]


# ------------------------------------------------------------------ Wahlkarte

class ElectionMapContestant(TypedDict):
    """Eine Liste (Ratswahl) oder Kandidatur (OB-Wahl) mit ihrer Kartenfarbe."""
    slug: str
    #: Kurz für Karte und Legende („SPD", „Prange").
    short: str
    name: str
    color: str
    color_dark: str


class ElectionMapShare(TypedDict):
    slug: str
    votes: int | None
    share_pct: float | None


class ElectionMapPlace(TypedDict):
    """Ein Ortsbereich, in dem ein Wahlbezirk liegt — mit Flächenanteil 0…1."""
    name: str
    share: float


class ElectionMapDistrict(TypedDict):
    """Ein Urnenbezirk auf der Karte: wer vorn lag, wie deutlich, und wo er liegt."""
    number: int
    name: str
    area: int
    counted: bool
    #: Slug der stärksten Liste bzw. Kandidatur — ``None``, solange nicht gezählt.
    leader: str | None
    runner_up: str | None
    #: Vorsprung auf Platz 2 in Prozentpunkten — trägt die Deckkraft der Fläche.
    margin_pct: float | None
    turnout_pct: float | None
    valid_votes: int | None
    #: Die Ortsbereiche, in denen er liegt, größter Anteil zuerst.
    places: list[ElectionMapPlace]
    #: Alle Listen bzw. Kandidaturen, stärkste zuerst.
    parties: list[ElectionMapShare]


class ElectionMapArea(TypedDict):
    """Ein Wahlbereich MIT Briefwahl — der Vergleich neben dem Bezirk, denn
    die Briefwahl (2026 ein Drittel der Stimmen) hat keine Fläche."""
    number: int
    roman: str
    counted: int
    total: int
    valid_votes: int | None
    leader: str | None
    parties: list[ElectionMapShare]


class ElectionMapWin(TypedDict):
    """Die Legende: in wie vielen Urnenbezirken eine Liste vorn lag."""
    slug: str
    districts: int


class ElectionMapChoice(TypedDict):
    """Eine Wahl, die die Karte zeigen kann."""
    slug: str
    #: Kurz für den Umschalter („Ratswahl", „OB-Wahl", „Stichwahl").
    label: str
    kind: str
    date: str


class ElectionMap(TypedDict):
    """``GET /api/wahlabend/karte`` — das Ergebnis je Wahlbezirk für die
    Stadtkarte (docs/plan-viertel-wahlkarte.md). Gerechnet wird hier, nicht
    in Web und App: wer vorn lag, wie deutlich, wo der Bezirk liegt."""
    election: ElectionMapChoice
    #: Alle Wahlen, zwischen denen die Karte umschalten kann.
    elections: list[ElectionMapChoice]
    #: "before" | "counting" | "complete" — über die Urnenbezirke.
    phase: str
    contestants: list[ElectionMapContestant]
    #: Anteil der Briefwahl an allen gültigen Stimmen, in Prozent.
    postal_share_pct: float | None
    #: Urnenbezirke — nur sie haben eine Fläche.
    total: int
    counted: int
    wins: list[ElectionMapWin]
    #: Gezählte Urnenbezirke ohne Sieger (Gleichstand an der Spitze).
    ties: int
    #: Mit ``?place=``: nur die Bezirke, die den Ortsbereich berühren.
    place: str | None
    districts: list[ElectionMapDistrict]
    #: Wahlbereiche mit Briefwahl — mit ``?place=`` nur die berührten.
    areas: list[ElectionMapArea]


class MayorHistoryPoint(TypedDict):
    """Ein Stand des Stichwahl-Abends — für den Verlauf (S3). Der Dienst
    schreibt ihn sich selbst mit; der Votemanager kennt nur das Jetzt."""
    at: str
    reports_received: int
    #: Slug → Ist-Anteil in Prozent (nur mit Stimmen).
    shares: dict[str, float]
    #: Slug → Ist-Stimmen — für „Prange +312" zwischen zwei Ständen.
    votes: dict[str, int]
    #: Slug → hochgerechneter Endstand — leer, solange es keine Hochrechnung gibt.
    projected_shares: dict[str, float]
    chance_pct: int | None
    #: Wer nach Ist-Stimmen vorn liegt; ``None`` bei Gleichstand oder ohne Stimmen.
    leader: str | None
    #: Nummern der Wahlbezirke, die mit DIESEM Stand zum ersten Mal gezählt
    #: waren — daraus der Ticker (``recent_districts``). Leer bei Punkten
    #: aus der Zeit, bevor der Verlauf sie kannte.
    new_districts: list[int]


class MayorDistrictReport(TypedDict):
    """Ein gerade gemeldeter Wahlbezirk — eine Zeile im Ticker der
    Stichwahl-Seite (Tims Wunsch 23.09.2026)."""
    number: int
    name: str
    #: Wahlbereich 1…6.
    area: int
    #: Briefwahlbezirk — hat keine Fläche auf der Karte.
    postal: bool
    #: Wann der Dienst ihn zum ersten Mal gezählt sah (aus dem Verlauf).
    at: str
    #: Slug → Stimmen in der Stichwahl.
    votes: dict[str, int]
    #: Slug → Anteil an den Stimmen der beiden, in Prozent.
    shares: dict[str, float]
    #: Slug → Anteil derselben beiden im ersten Wahlgang — der Vergleich.
    first_round_shares: dict[str, float]
    #: Wer hier vorn liegt; ``None`` bei Gleichstand.
    leader: str | None


class MayorLeadChange(TypedDict):
    """Ein Führungswechsel: zwischen zwei Ständen wechselte, wer vorn liegt."""
    at: str
    reports_received: int
    leader: str
    previous: str


# ------------------------------------------------------------------ Potenzial (docs/plan-stichwahl-potenzial.md)
#
# Nur mit Token erreichbar (WAHLKAMPF_TOKEN) — die Daten sind öffentliche
# Wahlergebnisse, die Rechnung darauf ist Wahlkampf-Werkzeug.

class RunoffPotentialAssumption(TypedDict):
    slug: str
    name: str
    #: Anteile in Prozent — der Rest bleibt zu Hause.
    to_rohr: float
    to_prange: float
    #: Stimmen dieser Kandidatur im ersten Wahlgang (Summe der Bezirke).
    votes: int


class RunoffPotentialDistrict(TypedDict):
    number: int
    name: str
    area: int
    area_roman: str
    postal: bool
    #: Stadtbezirk aus den Geodaten („Eversten") — die Einheit fürs Team.
    district_name: str
    eligible: int
    #: Wählende an der Urne dieses Bezirks (Briefwahl zählt in den 9xx-Bezirken).
    voters: int
    #: Wahlscheine, die in diesem Bezirk ausgestellt wurden (Ratswahl-CSV, A2).
    ballot_papers: int
    #: GESCHÄTZT: Wahlberechtigte minus Urnenwählende minus die genutzten
    #: Wahlscheine des Bezirks — 0 für die Briefwahl.
    non_voters: int
    rohr: int
    prange: int
    rohr_pct_of_two: float | None
    #: Stimmen der Ausgeschiedenen zusammen, und ihr Anteil an den gültigen.
    pool: int
    pool_pct: float
    #: CDU-Stimmen der Ratswahl 2026 in diesem Bezirk — Stimmen, keine Personen
    #: (bis zu drei je Person); ``cdu_voters_est`` rechnet sie auf Personen um.
    cdu_council: int
    cdu_voters_est: int
    eliminated: dict[str, int]
    projected_rohr: int
    projected_prange: int
    #: Gewinn des Vorsprungs gegenüber dem ersten Wahlgang, in Stimmen.
    net_convince: float
    net_cdu: float
    net_total: float
    #: net_total je 1.000 Wahlberechtigte — ``None`` für die Briefwahl.
    yield_per_1000: float | None
    #: "hold" | "persuade" | "both" | "skip" | "postal".
    strategy: str


class RunoffPotentialBundle(TypedDict):
    district_name: str
    numbers: list[int]
    districts: int
    eligible: int
    non_voters: int
    rohr: int
    prange: int
    pool: int
    rohr_pct_of_two: float | None
    net_total: float
    yield_per_1000: float | None


class RunoffLessons2021(TypedDict):
    voters_first: int
    voters_runoff: int
    fuhrhop_first: int
    fuhrhop_runoff: int
    krogmann_first: int
    krogmann_runoff: int
    #: Fuhrhop Runde 2 ÷ Runde 1, je Fünftel seiner Bezirksstärke, schwächste zuerst.
    fuhrhop_growth_by_fifth: list[float]
    fuhrhop_pct_urn_first: float
    fuhrhop_pct_urn_runoff: float
    fuhrhop_pct_postal_first: float
    fuhrhop_pct_postal_runoff: float
    note: str


class RunoffStrengthGroup(TypedDict):
    """Stimmenzahl in gleich vielen schwachen oder starken Urnenbezirken."""
    districts: int
    first: int
    runoff: int
    change: int
    change_pct: float


class RunoffCandidateStrength(TypedDict):
    weak: RunoffStrengthGroup
    strong: RunoffStrengthGroup


class RunoffLessons2014(TypedDict):
    """Krogmann gegen Baak, 28.09./12.10.2014 — die Stichwahl OHNE andere Wahl
    am selben Tag, also die Gegenprobe zu 2021: Wie veränderten sich die
    Wählenden- und Stimmenzahlen?"""
    voters_first: int
    voters_runoff: int
    #: Wählende der Stichwahl in Prozent der Wählenden des ersten Wahlgangs.
    return_rate_pct: float
    krogmann_first: int
    krogmann_runoff: int
    baak_first: int
    baak_runoff: int
    #: Stimmen der Ausgeschiedenen (Rieken, Kreuzwieser) im ersten Wahlgang.
    eliminated_first: int
    #: Wiederkommen-Quote je Fünftel der Urnenbezirke nach Krogmanns Anteil, schwächste zuerst.
    return_by_fifth: list[float]
    #: Krogmann bzw. Baak Runde 2 ÷ Runde 1, dieselben Fünftel.
    krogmann_growth_by_fifth: list[float]
    baak_growth_by_fifth: list[float]
    #: Je Kandidat die Bezirke mit dem niedrigsten bzw. höchsten eigenen Erstwahlanteil.
    krogmann_strength: RunoffCandidateStrength
    baak_strength: RunoffCandidateStrength
    krogmann_pct_urn_first: float
    krogmann_pct_urn_runoff: float
    krogmann_pct_postal_first: float
    krogmann_pct_postal_runoff: float
    note: str


class RunoffPotential(TypedDict):
    """``GET /api/wahlabend/stichwahl/potenzial?token=…`` — die ganze Rechnung
    zu einem Reglerstand. Alles hier ist gerechnet, nichts davon ist Prognose;
    ``caveats`` sagt es in Sätzen."""
    rohr: int
    prange: int
    #: Prange minus Rohr im ersten Wahlgang.
    lead: int
    #: Stimmen aller ausgeschiedenen Kandidaturen (die ``assumptions``).
    pool: int
    #: Wahlberechtigte und Wählende (Urne + Brief) der Stadt.
    eligible: int
    voters: int
    #: CDU-Stimmen der Ratswahl 2026, und dieselben als Personen geschätzt
    #: (Stimmen ÷ ``votes_per_voter``).
    cdu_council: int
    cdu_voters_est: int
    votes_per_voter: float
    #: Wahlberechtigte minus Wählende — stadtweit exakt, je Bezirk geschätzt.
    non_voters: int
    rohr_pct_urn: float | None
    rohr_pct_postal: float | None
    assumptions: list[RunoffPotentialAssumption]
    cdu_to_rohr: float
    cdu_to_prange: float
    turnout_rohr: float
    turnout_prange: float
    turnout_pool: float
    projected_rohr: int
    projected_prange: int
    #: Gewinn des Vorsprungs in Stimmen, Stadt.
    net_total: int
    #: Rohr minus Prange nach der Rechnung — positiv heißt Rohr vorn.
    balance: int
    strategy_counts: dict[str, int]
    pool_pct_median: float
    districts: list[RunoffPotentialDistrict]
    bundles: list[RunoffPotentialBundle]
    lessons_2021: RunoffLessons2021
    lessons_2014: RunoffLessons2014
    caveats: list[str]


class RunoffProjection(TypedDict):
    """Die Hochrechnung einer Stichwahl (``runoff_model``,
    docs/plan-stichwahl-spannung.md S2). Modellrechnung, keine Umfrage — die
    Seite nennt sie „Modell" und stellt die Bezirkszahl daneben."""
    #: Hochgerechneter Endstand je Slug in Prozent.
    shares: dict[str, float]
    #: Hochgerechnete Stimmen je Slug.
    projected_votes: dict[str, int]
    leader: str
    #: Hochgerechneter Vorsprung des Führenden in Stimmen.
    lead_votes: int
    #: Chance des Führenden in Prozent (ganze Zahl) — ``None`` unter 15
    #: gezählten Bezirken oder wenn rechnerisch entschieden.
    chance_pct: int | None
    #: Wie viele Bezirke das Modell gesehen hat, getrennt nach Urne und Brief.
    counted_ballot: int
    counted_postal: int
    open_ballot: int
    open_postal: int
    #: Der TATSÄCHLICHE Vorsprung übersteigt die Obergrenze der offenen Stimmen.
    decided: bool
    #: Wer nach den gezählten Stimmen wirklich vorn liegt, und um wie viel.
    actual_leader: str
    actual_lead_votes: int
    #: Obergrenze der noch offenen Stimmen (Wahlberechtigte der offenen
    #: Urnenbezirke plus 1,6 × gültige Erststimmen der offenen Briefwahlbezirke).
    open_votes_max: int
    #: Menschentext: was das Modell annimmt und was nicht.
    caveats: list[str]
    #: Die Aufholrechnung: wer nach gezählten Stimmen zurückliegt — ``null``
    #: bei Gleichstand, ohne offene Bezirke oder wenn entschieden.
    trailing: str | None
    #: Anteil der noch erwarteten Stimmen, den ``trailing`` bräuchte, um
    #: gleichzuziehen. Über 100: Nicht einmal alle erwarteten reichten.
    needed_share_pct: float | None
    #: Was das Modell ``trailing`` in den offenen Bezirken zutraut.
    trailing_expected_share_pct: float | None
    #: Erwartete Stimmen der beiden in den offenen Bezirken (Modell).
    open_votes_expected: int


class RunoffAnalysisElection(TypedDict):
    slug: str
    short_title: str
    date: str
    first_round_slug: str
    first_round_date: str


class RunoffAnalysisCandidate(TypedDict):
    """Eine der beiden Kandidaturen — der Gewinner zuerst. Die Anteile sind
    die AMTLICHEN (im ersten Wahlgang also von allen neun)."""
    slug: str
    name: str
    party: str
    color: str
    color_dark: str
    votes_first: int | None
    share_first_pct: float | None
    votes_runoff: int | None
    share_runoff_pct: float | None


class RunoffEliminated(TypedDict):
    """Eine im ersten Wahlgang ausgeschiedene Kandidatur."""
    slug: str
    name: str
    party: str
    votes: int
    share_pct: float | None


class RunoffBlock(TypedDict):
    """Eine Menge von Bezirken in beiden Wahlgängen. Anteile sind die der
    BEIDEN (Gewinner und Zweiter), auch im ersten Wahlgang; ``swing_pts`` ist
    die Veränderung des Gewinner-Anteils in Prozentpunkten."""
    districts: int
    votes_first: dict[str, int]
    votes_runoff: dict[str, int]
    share_first_pct: dict[str, float | None]
    share_runoff_pct: dict[str, float | None]
    #: Stimmen Stichwahl ÷ Stimmen erster Wahlgang, je Slug.
    growth: dict[str, float | None]
    swing_pts: float | None
    voters_first: int
    voters_runoff: int


class RunoffCity(RunoffBlock):
    turnout_first_pct: float | None
    turnout_runoff_pct: float | None
    valid_first: int | None
    valid_runoff: int | None
    eligible_first: int
    eligible_runoff: int


class RunoffPot(RunoffBlock):
    #: "urn" | "postal"
    key: str
    label: str


class RunoffArea(RunoffBlock):
    number: int
    label: str
    #: Wählende aller Bezirke des Bereichs (Urne und Brief) durch die
    #: Wahlberechtigten seiner Urnenbezirke.
    turnout_first_pct: float | None
    turnout_runoff_pct: float | None


class RunoffQuintile(TypedDict):
    """Ein Fünftel der Urnenbezirke nach dem Gewinner-Anteil im ersten
    Wahlgang — Rang 1 ist das schwächste."""
    rank: int
    districts: int
    share_first_pct: float | None
    share_runoff_pct: float | None
    swing_pts: float | None
    growth: dict[str, float | None]


class RunoffLeadDistricts(TypedDict):
    #: Je Slug: in wie vielen Bezirken vorn.
    first: dict[str, int]
    runoff: dict[str, int]


class RunoffProjectionPoint(TypedDict):
    """Ein Stand des Abends, aus Sicht des späteren Gewinners."""
    at: str | None
    reports_received: int
    counted_share_pct: float | None
    projected_share_pct: float | None
    #: Hochrechnung minus Endergebnis, in Prozentpunkten.
    error_pts: float | None
    #: Chance des in der Hochrechnung Führenden — ``null`` unter
    #: ``min_districts`` gezählten Bezirken und am Schluss.
    chance_pct: int | None
    projected_leader: str | None
    counted_leader: str | None


class RunoffProjectionReview(TypedDict):
    """Wie gut lag die Hochrechnung des Abends? Aus dem eingefrorenen Verlauf
    gegen das Endergebnis — EIN Abend, keine allgemeine Güte des Modells."""
    final_share_pct: float
    #: Ab so vielen gezählten Bezirken nennt das Modell eine Chance.
    min_districts: int
    #: Höher geht die Chance nicht, bis die Arithmetik entschieden hat.
    chance_cap: int
    #: Ab welcher Bezirkszahl die Hochrechnung bis zum Schluss auf dem
    #: Gewinner lag — ``null``, wenn nie.
    projection_right_from: int | None
    #: Dasselbe für den bloßen Auszählungsstand.
    counted_right_from: int | None
    counted_lead_changes: int
    #: Größter Abstand der Hochrechnung zum Endergebnis, sobald eine Chance
    #: genannt wurde (ab ``min_districts``).
    max_error_after_min_pts: float | None
    first_chance: RunoffProjectionPoint | None
    #: Galt jede genannte Chance dem späteren Gewinner?
    chance_always_winner: bool | None
    points: list[RunoffProjectionPoint]


class RunoffAnalysis(TypedDict):
    """Die Stichwahl im Rückblick, gegen den ersten Wahlgang gestellt
    (``election.runoff_analysis``). Nur aus eingefrorenen Zahlen; die
    Bezirke einzeln stehen unter ``…/analyse/bezirke``."""
    election: RunoffAnalysisElection
    #: "vorlaeufig" | "amtlich"
    result_status: str
    #: Slug des Gewinners — aus seiner Sicht sind alle Anteile gerechnet.
    winner: str
    candidates: list[RunoffAnalysisCandidate]
    eliminated: list[RunoffEliminated]
    city: RunoffCity
    pots: list[RunoffPot]
    areas: list[RunoffArea]
    quintiles: list[RunoffQuintile]
    #: Korrelation (Urnenbezirke) zwischen Gewinner-Anteil im ersten
    #: Wahlgang und Schwung. Negativ = aufgeholt, wo er schwach war.
    catch_up_r: float | None
    lead_districts: RunoffLeadDistricts
    #: Je Slug: wie viele Bezirke zu ihm gedreht haben.
    flipped: dict[str, int]
    #: ``null`` ohne eingefrorenen Verlauf des Abends.
    projection_review: RunoffProjectionReview | None


class RunoffDistrictRow(TypedDict):
    rank: int
    number: int
    name: str
    area: int
    postal: bool
    votes_first: dict[str, int | None]
    votes_runoff: dict[str, int | None]
    #: Gewinner-Anteil an den beiden.
    share_first_pct: float | None
    share_runoff_pct: float | None
    swing_pts: float | None
    voters_first: int | None
    voters_runoff: int | None
    #: Nur Urnenbezirke — Briefwahlbezirke haben keine Wahlberechtigten.
    turnout_first_pct: float | None
    turnout_runoff_pct: float | None
    turnout_change_pts: float | None
    leader_first: str | None
    leader_runoff: str | None
    flipped: bool


class RunoffDistrictList(TypedDict):
    winner: str
    #: "share" | "swing" | "turnout" | "number"
    sort: str
    area: int | None
    #: "urn" | "postal" | null
    pot: str | None
    total: int
    rows: list[RunoffDistrictRow]


class MayorNight(TypedDict):
    #: "live" (Votemanager) oder "probe" (Generalprobe mit echten Zahlen).
    dataset: str
    #: "before" (nichts ausgezählt) | "counting" | "complete".
    phase: str
    election: MayorElectionInfo
    reports_expected: int
    reports_received: int
    turnout_pct: float | None
    valid_votes: int | None
    invalid_ballots: int | None
    candidates: list[MayorCandidate]
    #: Slugs der beiden Kandidaturen einer Stichwahl — leer ohne Stichwahl-Satz.
    runoff: list[str]
    #: Slug der gewählten Person, sobald die Darstellung eine nennt und es
    #: keine Stichwahl gibt — sonst ``null``.
    elected: str | None
    fetched_at: str | None
    ok: bool
    error: str | None
    notes: list[str]
    #: Nur bei einer Stichwahl, sobald ein Bezirk gemeldet hat.
    projection: NotRequired[RunoffProjection]
    #: Der Verlauf des Abends, ältester Stand zuerst — leer vor der Auszählung
    #: und beim ersten Wahlgang (dessen Abend war die Ratswahl).
    history: list[MayorHistoryPoint]
    #: Wann wechselte, wer vorn liegt — aus ``history`` gerechnet.
    lead_changes: list[MayorLeadChange]
    #: Die zuletzt gemeldeten Wahlbezirke, jüngster zuerst (höchstens acht) —
    #: aus ``history`` und dem Stand gerechnet. Leer vor der Auszählung.
    recent_districts: list[MayorDistrictReport]


# ------------------------------------------------------------------ Tippspiel (docs/plan-tippspiel-ratswahl.md)
#
# EIN Spiel, kein Konto: Wer mitspielt, trägt einen Namen und bekommt einen
# Cookie-Token — die Identität IST der Token, nicht ``web_users.id``. Die
# Formen hier tragen deshalb nirgends eine Konto-Kennung.

class PredictionParty(TypedDict):
    slug: str
    short: str
    name: str
    color: str
    color_dark: str
    #: Sitze dieser Liste bei der Vorwahl; ``PredictionGame.previous_label``
    #: sagt, welche das ist.
    seats_previous: int | None


class PredictionMayorCandidate(TypedDict):
    slug: str
    name: str
    party: str


class PredictionPartyOption(TypedDict):
    """Ein Eintrag im Parteien-Menü beim Beitritt (freiwillig) — und das
    Etikett neben dem Namen in der Rangliste. Die Liste kommt aus dem
    Kandidatenregister der Ratswahl, ohne AfD (Tims Entscheidung 19.09.2026)
    und ohne Einzelwahlvorschläge (die sind keine Partei)."""
    slug: str
    short: str
    color: str
    color_dark: str


class PredictionTurnoutLine(TypedDict):
    """Der eigene Tipp zur Wahlbeteiligung („meins")."""
    tip: float
    actual_pct: float | None
    avg_tip: float | None
    points: int


class PredictionTurnoutCompare(TypedDict):
    """Die Wahlbeteiligung auf der öffentlichen Tafel: Ist und Ø-Tipp."""
    actual_pct: float | None
    avg_tip: float | None
    #: Wie viele rechtzeitige Tipps die Wahlbeteiligung überhaupt nennen.
    tip_count: int


class PredictionGame(TypedDict):
    #: Die Runde (``prediction/rounds.py``): "ratswahl" ist die Hauptrunde
    #: ohne Parameter, jede andere hängt an ``?runde=<slug>``.
    round: str
    #: Steht die Runde auf der Website? Die Hauptrunde ja, ein privater
    #: Kreis nicht — dann zeigt der Beamer den Link mit Parameter.
    listed: bool
    title: str
    #: "open" (Tippen offen) | "locked" (Tipp-Schluss erreicht) | "final" (Endstand).
    phase: str
    seats_total: int
    #: Die Wahl, auf die getippt wird. ``election_slug`` schreibt sie fest —
    #: eine Runde vergleicht sich für immer mit DIESER Wahl, auch wenn längst
    #: eine spätere läuft.
    election_slug: str
    election_title: str
    election_date: str
    #: Was getippt wird: „seats" (ganze Sitze, Summe = ``seats_total``) oder
    #: „pct" (Prozent je Kandidatur). Der Client liest das statt die Wahlart
    #: zu deuten; bei „pct" ist ``parties`` leer und ``seats_total`` 0.
    tip_kind: str
    #: Steht die Runde allen offen, oder braucht sie ein Konto? Bei ``false``
    #: kommt man ohne Anmeldung gar nicht bis hierher — das Feld sagt der
    #: Oberfläche, dass sie den Namen NICHT abfragen muss (er kommt aus dem
    #: Profil) und wer eingeladen ist.
    public: bool
    #: Name der Vergleichswahl für ``PredictionParty.seats_previous``
    #: („2021"); leer, wenn es keine gibt.
    previous_label: str
    locked: bool
    locked_at: str | None
    late_scored: bool
    #: Ein Gerät, mehrere Personen (Schalter je Runde, Admin): Nach dem
    #: Speichern bietet „Mein Tipp" „Fertig — nächste Person" an, das den
    #: Cookie löscht und den Tipp behält. Aus in der Hauptrunde.
    shared_device: bool
    player_count: int
    #: Menschentext für den Zeitpunkt des Tipp-Schlusses, z. B. „bis Sonntag,
    #: 27.09., 18:00 Uhr (Schließung der Wahllokale)"; nach dem Schluss die
    #: Uhrzeit, zu der er fiel.
    deadline_hint: str
    #: Schließung der Wahllokale (ISO mit Zeitzone) — ab dann ist Tipp-Schluss,
    #: spätestens. Eine erste Zahl davor beendet die Frist früher.
    polls_close: str
    parties: list[PredictionParty]
    mayor_candidates: list[PredictionMayorCandidate]
    #: Das Parteien-Menü beim Beitritt (freiwillig, ohne AfD).
    party_options: list[PredictionPartyOption]
    #: Anhaltspunkt fürs Wahlbeteiligungs-Feld: bei einer Stichwahl die
    #: Beteiligung des ersten Wahlgangs, sonst nichts. ``turnout_previous_label``
    #: sagt, was die Zahl ist („1. Wahlgang").
    turnout_previous: float | None
    turnout_previous_label: str
    #: Wohin Neue sollen, wenn DIESE Runde schon zu ist und eine andere
    #: gelistete Runde gerade läuft — z. B. von ``/tipp`` (Ratswahl, vorbei)
    #: nach ``/tipp?runde=stichwahl``. Leer, wenn es nichts Besseres gibt.
    #: Das Backend entscheidet; die Seite leitet nur um, und nur Leute ohne
    #: eigene Teilnahme in dieser Runde.
    successor_path: str


class PredictionJoin(TypedDict):
    player_id: int
    name: str
    #: Nur in DIESER Antwort — der Klartext-Token, den der Cookie sonst trägt.
    #: Das Web braucht ihn nicht (der Cookie reicht), eine spätere native App
    #: schon (Bearer-Header statt Cookie, wie beim übrigen Vertrag).
    token: str


class PredictionSeatLine(TypedDict):
    slug: str
    tip: int
    actual: int | None
    avg_tip: float | None
    points: int
    exact: bool


class PredictionMayorLine(TypedDict):
    slug: str
    tip: float
    actual_pct: float | None
    avg_tip: float | None
    points: int


class PredictionScore(TypedDict):
    total: int
    seat_points: int
    mayor_points: int
    #: Punkte für die Wahlbeteiligung (seit 19.09.2026).
    turnout_points: int
    exact_lists: int
    #: Summe der absoluten Sitz-Abweichungen — Tie-Breaker bei Punktgleichstand.
    #: ``None``, solange kein Sitz feststeht.
    deviation: int | None
    #: Summe der absoluten Prozentpunkt-Abweichungen (Kandidaturen und
    #: Wahlbeteiligung) — zweiter Tie-Breaker; bei einer Prozentwahl der einzige.
    pct_deviation: float | None


class PredictionMine(TypedDict):
    player_id: int
    name: str
    #: Freiwillige Parteizugehörigkeit — ``None``, wenn keine genannt.
    party: PredictionPartyOption | None
    late_at: str | None
    #: Zählt der Tipp mit, oder ist die Person „außer Konkurrenz" (Spätstarter,
    #: solange ``late_scored`` beim Spiel aus ist)?
    scored: bool
    has_tip: bool
    has_mayor_tip: bool
    locked: bool
    seats: list[PredictionSeatLine]
    mayor: list[PredictionMayorLine]
    #: Der eigene Tipp zur Wahlbeteiligung — ``None``, wenn nicht getippt.
    turnout: PredictionTurnoutLine | None
    score: PredictionScore | None
    rank: int | None
    rank_before: int | None
    #: "open" | "locked" | "final" — wie ``PredictionGame.phase``.
    phase: str
    stand_label: str
    source_label: str
    notes: list[str]


class PredictionRow(TypedDict):
    player_id: int
    name: str
    #: Freiwillige Parteizugehörigkeit — steht als Etikett neben dem Namen.
    party: PredictionPartyOption | None
    late_at: str | None
    scored: bool
    has_tip: bool
    score: PredictionScore | None
    rank: int | None
    rank_before: int | None


class PredictionCompareLine(TypedDict):
    slug: str
    short: str
    color: str
    color_dark: str
    actual: int | None
    avg_tip: float | None
    exact_count: int


class PredictionMayorCompareLine(TypedDict):
    """Die OB-Zeile auf der ÖFFENTLICHEN Tafel (1g) — anders als
    ``PredictionMayorLine`` (die EINEN Tipp beschreibt: „meins" in 1e/1f)
    gibt es hier keine einzelne Person, deren Tipp „der" Tipp wäre."""
    slug: str
    name: str
    party: str
    actual_pct: float | None
    avg_tip: float | None


class PredictionStand(TypedDict):
    title: str
    #: "open" | "locked" | "final".
    phase: str
    #: „seats" (Ratswahl: Sitze je Liste) oder „pct" (OB-/Stichwahl: nur
    #: Prozente) — der Beamer wählt daran seinen Vergleichs-Screen.
    tip_kind: str
    stand_label: str
    #: „4/6 Wahlbereiche" — Menschentext für den Kopf des Beamers.
    area_label: str
    #: "votemanager" | "manuell" | "gemischt" | "" (noch kein Ergebnis).
    source_label: str
    seats_total: int
    player_count: int
    tip_count: int
    compare: list[PredictionCompareLine]
    mayor: list[PredictionMayorCompareLine]
    #: Die Wahlbeteiligung: Ist gegen Ø-Tipp.
    turnout: PredictionTurnoutCompare
    #: "before" | "counting" | "complete" — wie ``MayorNight.phase``.
    mayor_status: str
    rows: list[PredictionRow]
    leader_player_id: int | None
    #: Der Satz neben Lotti auf dem Vergleichs-Beamer („Die Runde hat die
    #: CDU im Schnitt um 2 Sitze zu stark getippt.").
    compare_sentence: str
    computed_at: str
    notes: list[str]


class PredictionResultRow(TypedDict):
    """Eine Zeile der Admin-Tabelle (1h) — Entwurf UND veröffentlichter Stand."""
    slug: str
    seats: int | None
    pct: float | None
    source: str
    avg_tip: float | None
    exact_count: int
    published_seats: int | None
    published_pct: float | None
    published_source: str | None
    published_at: str | None


class PredictionAdminPlayer(TypedDict):
    """Eine Zeile der Teilnehmerliste im Admin-Panel (1h) — zum Ausblenden
    und Umbenennen. Anders als ``PredictionRow`` auf der öffentlichen Tafel
    zeigt diese Liste AUCH ausgeblendete Personen, denn genau die will der
    Admin wiederfinden können."""
    id: int
    name: str
    #: Slug der freiwilligen Parteizugehörigkeit (``PredictionGame.party_options``).
    party: str | None
    late_at: str | None
    hidden: bool
    has_tip: bool
    has_mayor_tip: bool
    has_turnout_tip: bool


class PredictionRoundInfo(TypedDict):
    """Eine Runde im Runden-Umschalter des Admins (1h)."""
    slug: str
    title: str
    listed: bool
    phase: str
    player_count: int


class PredictionAdminStand(TypedDict):
    #: Alle Runden — der Admin verwaltet jede, auch die, die nicht auf der
    #: Website steht (ihr Kreis hat keine eigene Adminperson).
    rounds: list[PredictionRoundInfo]
    game: PredictionGame
    results: list[PredictionResultRow]
    players: list[PredictionAdminPlayer]
    log: list[str]


# --------------------------------------------------------------------------
# Werkzeuge: der Mehrheitsrechner (/api/tools/majorities)
# --------------------------------------------------------------------------


class MajorityBodyOption(TypedDict):
    """Ein Gremium in der Auswahl — Rat, Verwaltungsausschuss, Ausschüsse."""
    key: str
    name: str
    #: Ohne „Ausschuss für “ — für enge Auswahllisten.
    short: str
    kind: Literal["council", "administrative", "committee"]
    #: Stimmberechtigte insgesamt.
    votes: int


class MajorityBody(TypedDict):
    key: str
    name: str
    short: str
    kind: Literal["council", "administrative", "committee"]
    votes: int
    #: Mehr als die Hälfte aller Stimmen (im Rat 27 von 53).
    majority: int
    #: Sachliche Hinweise zu diesem Gremium (wer außer den Fraktionen mitstimmt,
    #: was das Ratsinfo nicht führt) — fertig formuliert.
    notes: list[str]
    #: Könnten alle Fraktionen zusammen die Mehrheit stellen? ``False`` im
    #: Jugendhilfeausschuss: Dort haben Mitglieder ohne Ratsmandat 9 von 15 Stimmen.
    reachable: bool
    #: Die Mitgliederseite im Ratsinformationssystem.
    source_url: str


class MajorityFunction(TypedDict):
    """Stimmberechtigte ohne Ratsmandat, zusammengefasst nach Funktion."""
    label: str
    seats: int


class MajorityBlock(TypedDict):
    """Die Stimmen einer Fraktion oder Gruppe in diesem Gremium."""
    key: str
    short: str
    label: str
    #: faction = Fraktion (ab zwei Mitgliedern im Rat), group = Gruppe mehrerer
    #: Parteien, single = Einzelmitglied, mayor = Oberbürgermeister,
    #: external = Stimmberechtigte ohne Ratsmandat.
    kind: Literal["faction", "group", "single", "mayor", "external"]
    color: str
    color_dark: str
    seats: int
    #: Lässt sich mit „dabei“ / „ohne“ setzen und erscheint in Kombinationen.
    #: Nicht bei ``external``: Wer ohne Ratsmandat mitstimmt, verabredet sich
    #: nicht als Block — die Stimmen zählen nur zur Schwelle.
    selectable: bool
    #: Namen der Stimmberechtigten (leer bei ``external``).
    members: list[str]
    #: Mitgliedsparteien einer Gruppe.
    parties: list[str]
    #: Nur bei ``external``: wer genau (Elternvertretung, Beschäftigte, …).
    functions: list[MajorityFunction]


class MajorityAdvisory(TypedDict):
    """Ein Mitglied mit beratender Stimme (Grundmandat u. Ä.) — zählt nicht mit."""
    name: str
    role: str
    key: str | None
    short: str | None
    color: str
    color_dark: str


class MajoritySelection(TypedDict):
    include: list[str]
    exclude: list[str]
    #: Stimmen der mit „dabei“ gesetzten Blöcke.
    seats: int
    #: Wie viele Stimmen ihnen noch zur Mehrheit fehlen (0, wenn sie reicht).
    missing: int
    has_majority: bool
    #: Alle Stimmen außer den ausgeschlossenen — reicht das nicht, ist ohne
    #: diese Blöcke keine Mehrheit möglich.
    max_seats: int
    possible: bool


class MajorityCoalition(TypedDict):
    """Eine Kombination mit Mehrheit, aus der kein frei gewählter Partner
    wegfallen kann."""
    blocks: list[str]
    seats: int
    #: Stimmen über der Schwelle.
    surplus: int
    #: Die Blöcke, die zur Auswahl („dabei“) hinzukommen.
    added: list[str]


class MajorityPartner(TypedDict):
    """Ein Block, der für die Mehrheit in Frage kommt: Er kommt in mindestens
    einer möglichen Mehrheit zur Auswahl hinzu."""
    key: str
    seats: int
    #: Stimmen der Auswahl zusammen mit diesem Block.
    total: int
    #: Reicht dieser eine Block, damit die Auswahl die Mehrheit hat?
    completes: bool
    #: In wie vielen der möglichen Mehrheiten er vorkommt.
    coalitions: int


class MajorityOverview(TypedDict):
    """Die Auswahl in einem Gremium — eine Zeile der Übersicht über alle."""
    key: str
    short: str
    kind: Literal["council", "administrative", "committee"]
    votes: int
    majority: int
    #: Stimmen der mit „dabei“ gesetzten Blöcke in diesem Gremium.
    seats: int
    has_majority: bool
    missing: int
    #: Ist ohne die ausgeschlossenen Blöcke überhaupt eine Mehrheit möglich?
    possible: bool
    #: Könnten alle Fraktionen zusammen die Mehrheit stellen (s. ``MajorityBody``)?
    reachable: bool


class CouncilPersonOption(TypedDict):
    """One member of the council, to choose from."""
    slug: str
    name: str


class CouncilPersonGroup(TypedDict):
    #: The faction or group — or the mayor's office.
    name: str
    members: list[CouncilPersonOption]


class ToolCommittee(TypedDict):
    #: The key of the majority calculator (``body``).
    key: str
    name: str
    votes: int
    majority: int
    #: Does that person sit here?
    own: bool
    #: Their office here.
    office: Literal["chair", "deputy"] | None
    #: Do they vote here, or only take part in the discussion?
    voting: bool
    next_session: CommitteeSession | None


class ToolCommittees(TypedDict):
    """The committees of the tools area, the chosen person's own first."""
    #: The council member this account belongs to (slug), ``None`` if nobody
    #: is known — or the person has left the council.
    person: str | None
    people: list[CouncilPersonGroup]
    committees: list[ToolCommittee]


class PreparationSession(TypedDict):
    """A session of one's own committee with its agenda out."""
    ksinr: int
    committee: str
    session_date: str
    session_time: str | None
    location: str | None
    #: The person's office in this committee.
    office: Literal["chair", "deputy"] | None
    voting: bool
    #: Items with a page of their own — what there is to prepare.
    items: int
    #: Public items without one: formalities, questions, announcements.
    other_items: int
    closed_items: int
    #: Short titles of the most important items, at most three.
    highlights: list[str]


class PreparationDate(TypedDict):
    """The next date of a committee whose agenda is not out yet."""
    ksinr: int | None
    committee: str
    session_date: str
    session_time: str | None


class SessionPreparation(TypedDict):
    """The sessions one's own committees have ahead (``app/session_preparation.py``)."""
    #: As in ``ToolCommittees``: who the account belongs to, and whom to choose from.
    person: str | None
    people: list[CouncilPersonGroup]
    sessions: list[PreparationSession]
    dates: list[PreparationDate]
    #: The latest past ones, one per committee — only while ``sessions`` is empty.
    recent: list[PreparationSession]


class MajorityCalculator(TypedDict):
    bodies: list[MajorityBodyOption]
    #: ``None``, solange die Besetzung noch nie abgerufen wurde.
    body: MajorityBody | None
    blocks: list[MajorityBlock]
    advisory: list[MajorityAdvisory]
    selection: MajoritySelection
    coalitions: list[MajorityCoalition]
    #: Wer für die Mehrheit in Frage kommt — nur, wenn etwas auf „dabei“ steht
    #: und noch Stimmen fehlen. Wer allein reicht, zuerst.
    partners: list[MajorityPartner]
    #: Dieselbe Auswahl in jedem Gremium, in der Reihenfolge von ``bodies``.
    overview: list[MajorityOverview]
    #: Zeitpunkt des Abrufs aus dem Ratsinfo (UTC, ISO).
    as_of: str | None


# --------------------------------------------------------------------------
# Live fact check of a council session (/api/admin/fact-check, routers/fact_check.py)
# --------------------------------------------------------------------------


class FactCheckSessionRow(TypedDict):
    ksinr: int
    committee: str
    session_date: str
    session_time: str | None
    state: Literal["upcoming", "running", "silent", "finished"]
    claims: int
    corrections: int
    #: Corrections nobody has reviewed yet.
    open: int


class FactCheckSessions(TypedDict):
    """``default_ksinr`` is the session to open first: running, today's, else the last checked."""
    sessions: list[FactCheckSessionRow]
    default_ksinr: int | None
    next_date: str | None
    next_time: str | None


class FactCheckSource(TypedDict):
    """``marks`` are ``[start, end]`` in ``passage``: the figures that decide the verdict."""
    document_id: int | None
    label: str
    url: str | None
    page: int | None
    passage: str
    marks: list[list[int]]


class FactCheckClaim(TypedDict):
    """``guard`` names the rule that turned the model's verdict down
    (``council/claim_check.py``); ``seconds`` is the time from the end of the
    sentence window to the verdict."""
    id: int
    said_at: str
    item_number: str | None
    speaker: str | None
    party: str | None
    quote: str
    quote_marks: list[list[int]]
    statement: str
    verdict: Literal["matches", "partly", "differs", "not_found"]
    guard: str | None
    note: str | None
    source: FactCheckSource | None
    seconds: float | None
    review: Literal["ok", "false_alarm"] | None


class FactCheckRun(TypedDict):
    """``silent``: nothing heard for 20 minutes on the day of the session.
    ``capped``: the cost limit of the session is reached, nothing is checked any more."""
    state: Literal["upcoming", "running", "silent", "finished"]
    heard_at: str | None
    capped: bool


class FactCheckFloor(TypedDict):
    """Who has the floor right now. ``speaker`` only for a council member or the
    administration; ``by_hand``: somebody set it on the page."""
    kind: Literal["member", "guest", "chair", "unknown"]
    speaker: str | None
    party: str | None
    since: str
    by_hand: bool


class FactCheckPerson(TypedDict):
    name: str
    party: str | None


class FactCheckSpeakers(TypedDict):
    """``people``: everybody the recorder can name. ``suggested``: whom the chair has
    announced, then who spoke last."""
    people: list[FactCheckPerson]
    suggested: list[FactCheckPerson]


class FactCheckView(TypedDict):
    ksinr: int
    committee: str
    session_date: str
    session_time: str | None
    run: FactCheckRun
    live: LiveState | None
    #: Only while the session runs.
    floor: FactCheckFloor | None
    #: Item number → title, for the items that occur in ``claims`` and ``live``.
    titles: dict[str, str]
    claims: list[FactCheckClaim]
    counts: dict[str, int]
    false_alarms: int


class FactCheckDocument(TypedDict):
    """``own``: belongs to the item itself, not to a neighbour or an earlier paper."""
    document_id: int
    label: str
    url: str | None
    pages: int | None
    own: bool


class FactCheckItem(TypedDict):
    number: str
    title: str
    documents: list[FactCheckDocument]
    missing: list[str]


class FactCheckDocuments(TypedDict):
    ksinr: int
    items: list[FactCheckItem]


class FactCheckReview(TypedDict):
    id: int
    review: Literal["ok", "false_alarm"] | None
