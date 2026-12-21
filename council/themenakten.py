"""Kuratierte Themenakten für große Mehrjahres-Vorgänge (Pilot: Stadionneubau).

Standard-Akten (``council/matters.py::akte_von``) kleben Grundakten über ihre
Themen-Entitäten zusammen. Bei großen, über Jahre laufenden Vorhaben stößt das
auf drei Grenzen — gemessen am Bestand ``Stadionneubau Maastrichter Straße``:

1. **Fragmentierung über mehrere Projektbezeichnungen.** Die Beschlüsse laufen
   unter mindestens acht verschiedenen Entitäten (``stadion``,
   ``stadion-maastrichter-strasse``, ``stadionneubau-maastrichter-strasse``,
   ``stadionplanungsgesellschaft``, ``stadionneubau``, ``stadionplanung``,
   ``bebauungsplan-831``, ``fussballstadion``) und teilweise ganz ohne Thema
   (monatliche Sachstandsberichte, Prä-Notifizierung ``25/0625``,
   Bürgerbegehren ``26/0399``). Je nach Einstieg (19127, 20885, 20947) ergab
   ``akte_von`` drei verschiedene, jeweils unvollständige Ausschnitte.
2. **Vermischung über den Ort.** ``maastrichter-strasse`` (n = 51 ≤ 60) klebte
   über 25 sachfremde Vorgänge an das Stadion: Neubau LzO (``07/0095``),
   Straßenumbenennungen (``08/0223``), BBS 3 / B-Plan M-736 A, Freizeitmeile,
   Kunstrasenplatz, Dreifeldhalle, Straßensperrungen und Klärschlammbecken;
   Presse-Erwähnungen auf ``stadion`` zogen Stadionsingen und Marschwegstadion.
3. **Auswahl-Verdrängung bei großen Akten.** Mit über 70 Grundakten füllen
   vier Jahresabschlüsse, Wirtschaftspläne, Ausschuss-Vorberatungen und
   monatliche Sachstandsberichte den 16er-Deckel von ``akte_suche`` — zentrale
   Meilensteine (Grundsatzbeschluss 19127, Notifizierung 19207, B-Plan 831)
   fielen heraus.

Eine kuratierte Themenakte definiert deshalb als schlanke, versionierte
Konfiguration im Code (wie ``council/plans.py``):

- **Regeln über Entitäten und Titelmuster** (aktualisieren sich bei jedem
  ``matters.build`` automatisch mit neuen Vorlagen, Sitzungen und Presse),
- **harte Abgrenzungen** (Ausschlussmuster, Ausschluss-Entitäten und
  Negativ-Frageregeln gegen Namensvettern und Nachbarvorhaben),
- **dauerhafte manuelle Ein- und Ausschlüsse** über stabile Grundakten-Schlüssel
  (``v:26/0399``, ``v:07/0095``, Presse-IDs), die jeden Neuaufbau überleben,
- **Teilthemen** für überprüfbare Gliederung und fragebezogene Auswahl in
  „Frag den Rat“ (hinter Feature-Schalter ``themenakten``).
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import threading
from collections import defaultdict
from datetime import date, timedelta
from functools import cache
from pathlib import Path
from typing import Any
from urllib.parse import quote

from council import (
    bplan,
    minutes_passages,
    themenakten_caecilienbruecke,
    themenakten_grundlage,
    themenakten_klaevemann,
    themenakten_mobilitaetsplan,
)
from council.themenakten_modell import (  # noqa: F401 — re-exported: callers use themenakten.Chapter etc.
    CITATION_MARKER,
    Chapter,
    ChapterPart,
    ChapterSource,
    Debate,
    DebatePosition,
    DossierImage,
    DossierScope,
    Fact,
    FigurePart,
    KeyFigure,
    MINUTES_MARKER,
    ManualOverride,
    PartyStance,
    Phase,
    Shift,
    ShiftStep,
    Subtopic,
    TextBlock,
    Themenakte,
)

log = logging.getLogger("council.themenakten")

#: Vorlagen-Titel-Muster für Routine-Vorlagen einer Gesellschaft, die in einer
#: großen Akte nicht die Meilensteine verdrängen dürfen, solange nicht nach
#: ihnen gefragt wird.
_ROUTINE_TITEL_RE = re.compile(
    r"(?i)\b(?:jahresabschluss|wirtschaftsplan|entlastung|dienstreise|sachstandsbericht)\b"
)
#: Sammelakten (Haushalt, Stellenplan, Beteiligungsbericht) gehören nie in
#: eine Themenakte.
_SAMMEL_RE = re.compile(
    r"(?i)^\s*(?:haushalt|stellenplan|beteiligungsbericht|gesamtabschluss)\b"
)
#: Querschnitts-Grundakten (Haushalt, Beteiligungs-/Quartalsberichte,
#: Kreditaufnahmen, Zuwendungen), aus denen Wortbeiträge mit explizitem
#: Projektbezug sinnvoll in die Themenakte aufgenommen werden dürfen — im
#: Gegensatz zu sachfremden Einzelvorhaben (z. B. Bäderbetriebe, Fliegerhorst).
_SPEECH_OMNIBUS_RE = re.compile(
    r"(?i)(?:haushalt|teilhaushalt|beteiligungsbericht|städtische[nr]?\s+beteiligung"
    r"|finanz-\s+und\s+leistungsbericht|kreditaufnahme|zuwendung)"
)

_PROCESS_CACHE_LOCK = threading.Lock()
_PROCESS_CACHE: dict[tuple[str, str], tuple[tuple[object, ...], DossierScope]] = {}


def _store_db_key(store: Any) -> str:
    """Stabiler Dateipfad-Schlüssel für den prozessweiten Read-Only-Cache.
    Für In-Memory-Stores leer (dort nur Instanz-Cache, nie instanzübergreifend)."""
    for attr in ("_path", "db_path", "_db_path", "path"):
        val = getattr(store, attr, None)
        if val:
            s = str(val)
            if s and s != ":memory:":
                try:
                    return str(Path(s).resolve())
                except Exception:  # noqa: BLE001
                    return s
    try:
        conn = getattr(store, "_conn", None)
        if conn is not None:
            row = conn.execute("PRAGMA database_list").fetchone()
            if row and row[2]:
                return str(Path(str(row[2])).resolve())
    except Exception:  # noqa: BLE001
        pass
    return ""


def _db_fingerprint(store: Any, db_key: str) -> tuple[object, ...]:
    """Fingerabdruck des DB-Zustands für den Read-Only-Cache: Inode/mtime/Größe
    von Haupt- und WAL-Datei sowie ``built_at`` und höchste Presse-/Reden-ID.

    Erkennt sowohl ``os.replace()`` am selben Dateipfad als auch nachträgliche
    Einfügungen oder Änderungen an Presse/Wortbeiträgen zuverlässig.
    """
    stat_sig: tuple[int, ...] = ()
    if db_key:
        try:
            st = Path(db_key).stat()
            stat_sig = (st.st_dev, st.st_ino, st.st_mtime_ns, st.st_size)
        except OSError:
            stat_sig = ()
        try:
            wst = Path(f"{db_key}-wal").stat()
            stat_sig += (wst.st_mtime_ns, wst.st_size)
        except OSError:
            stat_sig += (0, 0)
    try:
        built_at = store.matters_built_at()
    except Exception:  # noqa: BLE001
        built_at = ""
    max_press = 0
    max_speech = 0
    try:
        conn = getattr(store, "_conn", None)
        if conn is not None:
            row = conn.execute(
                "SELECT COALESCE((SELECT max(id) FROM council_press), 0), "
                "COALESCE((SELECT max(id) FROM council_speeches), 0)"
            ).fetchone()
            if row:
                max_press, max_speech = int(row[0]), int(row[1])
    except Exception:  # noqa: BLE001
        pass
    return (stat_sig, built_at, max_press, max_speech)


# --------------------------------------------------------------------------- #
# Pilot-Konfiguration: Stadionneubau Maastrichter Straße
# --------------------------------------------------------------------------- #

STADION_KEY = "stadion-maastrichter-strasse"

#: Press releases of the city that state what no council decision does.
_STADION_PRESSE_VERTRAG = (
    "https://www.oldenburg.de/metanavigation/presse/pressemitteilung/news/"
    "vertrag-fuer-bau-des-neuen-stadions-unter-dach-und-fach.html"
)
_STADION_PRESSE_EU = (
    "https://www.oldenburg.de/metanavigation/presse/pressemitteilung/news/"
    "stadion-neubau-eu-und-kommunalaufsicht-geben-endgueltig-gruenes-licht.html"
)
_STADION_PRESSE_ENTWURF = (
    "https://www.oldenburg.de/metanavigation/presse/pressemitteilung/news/"
    "neue-hoelle-des-nordens-so-soll-der-stadion-neubau-aussehen.html"
)
_STADION_PRESSE_BEGEHREN = (
    "https://www.oldenburg.de/metanavigation/presse/pressemitteilung/news/"
    "angezeigtes-buergerbegehren-zum-stadion-neubau-ist-unzulaessig.html"
)

#: "Tiefer einlesen" for the Stadion. Held against the documents on
#: 19.12.2026, statement by statement — each one names its source. Amounts
#: that "In Zahlen" shows (price, loan, grant, yearly deficits) are not
#: repeated here. Left out on purpose: the "ceiling of 55.44 Mio. €" and the
#: "3.5 % higher rent" (both only stand in a group's question, 26/0944).
_STADION_WIRTSCHAFTSPLAN = 316389  # attachment to 26/0901, tables on pages 3 and 8
_STADION_VERKEHRSGUTACHTEN = 304717  # attachment to 26/0200
_STADION_SCHALLGUTACHTEN = 304876  # attachment to 26/0172, report of 18.02.2026

# Attachment "Visualisierungen Stadionneubau" to 26/0396. Page 1 is the
# aerial view with the seat numbers printed on it; page 5 is the same view
# without them. Two of them stand on chapter tiles as well. The strip at the
# foot of every page carries the logo of the company; cut to the shape of the
# page it would stand there halved, so it stays out and the credit names them.
_STADION_OHNE_LOGO = (0.0, 0.0, 1.0, 0.912)
_STADION_BILD_LUFT = DossierImage(
    309093, 5, "Visualisierung: das geplante Stadion aus der Luft, daneben Weser-Ems-Hallen und Parkplatz",
    clip=_STADION_OHNE_LOGO, credit="Visualisierung: Stadion Oldenburg GmbH & Co. KG", caption="Von oben")
_STADION_BILD_INNEN = DossierImage(
    309093, 4, "Visualisierung: Blick ins Stadion",
    clip=_STADION_OHNE_LOGO, credit="Visualisierung: Stadion Oldenburg GmbH & Co. KG", caption="Innen")

_STADION_KAPITEL = (
    Chapter(
        key="kosten",
        title="Kosten und Risiko der Stadt",
        question="Was zahlt die Stadt einmalig, was jedes Jahr, und wofür steht sie ein?",
        fact=("bis 2039", "sind Zuschüsse zum Betrieb von der EU genehmigt"),
        parts=(
            ChapterPart("Was der Preis abdeckt", (
                "Der Pauschalpreis der Baufirma gilt für alle vereinbarten Leistungen und "
                "für die Risiken, die aus den Vergabeunterlagen erkennbar waren.[[vertrag]] "
                "Die Baunebenkosten decken die Entwässerung des Geländes, den "
                "städtebaulichen Vertrag und die Baugenehmigungen.[[vertrag]] 2024 hatte "
                "die Stadt für ein Stadion mit 10.000 Plätzen rund 50,4 Mio. € "
                "angesetzt.[[entwurf]]"
            )),
            ChapterPart("Was nicht im Preis steckt", (
                "Die Kosten der Inbetriebnahme fallen ab 2028 an und sind noch nicht "
                "beziffert; über eine Bürgschaft dafür soll der Rat später "
                "entscheiden.[[vertrag, buerg]] Die Sanierung der Altlasten auf dem Grundstück "
                "bezahlt die Stadt selbst, aus einer Rückstellung von 8,7 Mio. € und aus "
                "Fördermitteln der N-Bank.[[anfrage]] Die Grundstücke bringen die Stadt und "
                "die Weser-Ems Halle GmbH & Co. KG in die Stadiongesellschaft ein.[[grund]]"
            )),
            ChapterPart("Wann der Preis steigen kann", (
                "Steigt der Baupreisindex um mehr als 3 % im Jahr, trägt die Gesellschaft "
                "die Steigerung darüber für 70 % des Pauschalpreises.[[vertrag]] Nachträge "
                "sind außerdem möglich, wenn Risiken eintreten, die vorher nicht erkennbar "
                "waren, etwa im Boden.[[vertrag]]"
            )),
            ChapterPart("Wofür die Stadt einsteht", (
                "Für die Darlehen der Gesellschaft übernimmt die Stadt Ausfallbürgschaften "
                "in voller Höhe, einschließlich Zinsen und Nebenkosten.[[buerg]] Zahlen "
                "muss sie nur, wenn die Gesellschaft ausfällt.[[anfrage]] Verlangen die "
                "Banken zusätzlich eine Patronatserklärung, verpflichtet sich die Stadt, "
                "die Gesellschaft so auszustatten, dass sie die Darlehen jederzeit bedienen "
                "kann.[[buerg]] Die Konditionen der Darlehen standen im November 2026 noch "
                "nicht fest.[[anfrage]] Den Zuschuss gibt es, weil die Kommunalaufsicht "
                "2024 eine Bürgschaft über die ganze Summe für nicht vertretbar hielt; die "
                "Stadt zahlt ihn in Tranchen nach Baufortschritt aus.[[buerg]]"
            )),
            ChapterPart("Was die Stadt jedes Jahr zahlt", (
                "Die Einnahmen der Gesellschaft decken ihre Kosten zunächst nicht; die "
                "Fehlbeträge gleicht die Stadt mit jährlichen Zuschüssen aus.[[vertrag]] "
                "Der Wirtschaftsplan 2027 rechnet mit einer Eröffnung im Januar 2029 und "
                "einem VfB in der 4. Liga.[[plan:2]] Mehr als die Hälfte der Kosten des "
                "ersten Betriebsjahres sind Zinsen und Abschreibungen, also Folgen des "
                "Baus.[[plan:3]] Abschreibungen bilden den Wertverlust des Gebäudes ab, "
                "ohne dass Geld fließt; die Zinsen sind aus dem bekannten Kreditvolumen "
                "hochgerechnet, ohne Förderkredite.[[plan:7]] Langfristig soll die "
                "Gesellschaft den Betrieb aus eigenen Einnahmen bezahlen.[[vertrag]]"
            ), rows=(
                ("Einnahmen 2029", "1,77 Mio. €", "plan:3"),
                ("Kosten 2029", "5,59 Mio. €", "plan:3"),
                ("davon Zinsen", "1,86 Mio. €", "plan:3"),
                ("davon Abschreibungen", "1,58 Mio. €", "plan:3"),
            )),
            ChapterPart("Was die EU genehmigt hat", (
                "Die EU-Kommission hat am 12.08.2026 Beihilfen von 75 Mio. € für Bau und "
                "Betrieb genehmigt; die Stadt nennt das eine vorsorgliche Größenordnung mit "
                "Puffern.[[eu]] Darin stecken Pauschalpreis, Nebenkosten, Inbetriebnahme "
                "und 10 % Puffer für höhere Baukosten, dazu das Grundstück mit "
                "7,4 Mio. €.[[anfrage]] Zuschüsse zum Betrieb sind bis längstens 2039 "
                "genehmigt; angemeldet waren dafür, bei einem VfB in der 4. Liga, "
                "3,53 Mio. € für 2029 bis 3,07 Mio. € für 2039.[[anfrage]] Den "
                "Wirtschaftsplan genehmigt der Rat; eine Bürgschaft über den beschlossenen "
                "Rahmen hinaus müsste er eigens beschließen.[[anfrage]]"
            )),
        ),
        sources=(
            ChapterSource("vertrag", "v:26/0396"),
            ChapterSource("buerg", "v:26/0374"),
            ChapterSource("anfrage", "v:26/0944"),
            ChapterSource("plan", "v:26/0901", document_id=_STADION_WIRTSCHAFTSPLAN,
                          title="Wirtschaftsplan 2027 der Stadion Oldenburg GmbH & Co. KG"),
            ChapterSource("grund", "v:26/0398"),
            ChapterSource("entwurf", url=_STADION_PRESSE_ENTWURF, label="Stadt Oldenburg · 08.05.2026",
                          title="Neue „Hölle des Nordens“: So soll der Stadion-Neubau aussehen"),
            ChapterSource("eu", url=_STADION_PRESSE_EU, label="Stadt Oldenburg · 12.08.2026",
                          title="Stadion-Neubau: EU und Kommunalaufsicht geben endgültig grünes Licht"),
        ),
    ),
    Chapter(
        key="betrieb",
        title="Betreiberin, VfB und Marschwegstadion",
        question="Wer betreibt das Stadion, wer spielt dort, und warum wird nicht am Marschweg ausgebaut?",
        image=_STADION_BILD_INNEN,
        parts=(
            ChapterPart("Die Gesellschaft", (
                "Eigentümerin und Betreiberin soll die 2024 gegründete Stadion Oldenburg "
                "GmbH & Co. KG werden.[[grund]] Die Stadt ist Kommanditistin, also "
                "Gesellschafterin mit begrenzter Haftung; Komplementärin ist die Stadion "
                "Oldenburg Beteiligungs-GmbH, die frühere "
                "Stadionplanungsgesellschaft.[[gruendung]] Die Rechte der Stadt übt ein "
                "Gremium aus dem Oberbürgermeister und elf Ratsmitgliedern "
                "aus.[[gruendung]] Für den Betrieb ist ein Team von sieben Personen "
                "geplant.[[fragen]] Der Rat strebt an, die Gesellschaft später mit der "
                "Weser-Ems Hallen GmbH & Co. KG zu verschmelzen.[[neubau]]"
            )),
            ChapterPart("Der VfB und andere Nutzungen", (
                "Ankermieterin soll die VfB Oldenburg Fußball GmbH werden. Mit ihr ist eine "
                "Einigung über Nutzungsumfang, Laufzeit und Entgelte erzielt; die Inhalte "
                "sind vertraulich.[[vfb]] Der VfB soll eine marktübliche Miete zahlen, was "
                "ein externer Dienstleister prüft.[[fragen]] Weil der Bau teurer wird als "
                "2024 angesetzt, hat der VfB eine höhere Miete angeboten; die Gesellschaft "
                "hat das angenommen.[[anfrage]] Neben dem Fußball plant sie rund 100 "
                "Veranstaltungen.[[fragen]]"
            )),
            ChapterPart("Warum nicht am Marschweg", (
                "Das 1951 eröffnete Marschwegstadion lässt sich nach Einschätzung der "
                "Verwaltung nicht zu einer drittligatauglichen Spielstätte ausbauen: wegen "
                "eingeschränkter Anstoßzeiten zum Lärmschutz, der Schutzansprüche der "
                "umliegenden Wohnbebauung und fehlender Parkplätze.[[vertrag]] Die "
                "Baugenehmigung lässt dort an Werktagen keinen Spielbeginn nach 18:30 Uhr "
                "zu.[[marschweg]]"
            )),
        ),
        sources=(
            ChapterSource("grund", "v:26/0398"),
            ChapterSource("gruendung", "v:24/0283"),
            ChapterSource("fragen", "v:26/0042"),
            ChapterSource("neubau", "v:24/0158"),
            ChapterSource("vfb", "v:26/0360"),
            ChapterSource("anfrage", "v:26/0944"),
            ChapterSource("vertrag", "v:26/0396"),
            ChapterSource("marschweg", "v:22/0214"),
        ),
    ),
    Chapter(
        key="standort",
        title="Standort, Bebauungsplan 831, Verkehr und Lärm",
        question="Was regelt der Bebauungsplan, und was sagen die Gutachten zu Verkehr und Lärm?",
        image=_STADION_BILD_LUFT,
        parts=(
            ChapterPart(text=(
                "Das Plangebiet südöstlich der Weser-Ems-Hallen ist rund 8,47 Hektar groß; "
                "zum Entwurf des Bebauungsplans gingen 1.050 Stellungnahmen ein.[[bplan]] "
                "Seit dem 04.06.2026 ist der Plan rechtskräftig.[[rechtskraft]]"
            )),
            ChapterPart("Verkehr und Parken", (
                "Das Verkehrsgutachten rechnet bei 10.000 Plätzen mit 1.029 Autos je "
                "ausverkauftem Spiel, bei 15.000 Plätzen mit 1.529.[[verkehr:12]] Finden "
                "mehrere Veranstaltungen gleichzeitig statt, erreichen die Kreuzungen bei "
                "zusammen 23.000 Besuchern die Grenze ihrer "
                "Leistungsfähigkeit.[[verkehr:49]] Das Gutachten empfiehlt, die Route über "
                "die Kreuzung Straßburger Straße/Maastrichter Straße in den ersten "
                "30 Minuten nach Veranstaltungsende zu sperren, weil dann sehr viele "
                "Menschen zu Fuß und mit dem Rad unterwegs sind.[[verkehr:49]] Der Entwurf "
                "sieht am Stadion 347 Parkplätze und 1.665 Fahrradstellplätze "
                "vor.[[entwurf]]"
            )),
            ChapterPart("Lärm", (
                "Tagsüber bleiben die Geräuschspitzen nach dem Schallgutachten an allen "
                "untersuchten Orten deutlich unter dem Zulässigen.[[laerm:43]] In der "
                "Nacht, ab 22 Uhr, überschreitet ein Torschrei den zulässigen "
                "Spitzenpegel, auch bei 10.000 Zuschauern. Der Ligabetrieb in 3. Liga und "
                "Regionalliga braucht nach dem Gutachten keine Spiele bis in die Nacht; es "
                "ginge um einzelne Spiele, etwa im DFB-Pokal.[[laerm:46]]"
            )),
        ),
        sources=(
            ChapterSource("bplan", "v:26/0172"),
            ChapterSource("rechtskraft", url=_STADION_PRESSE_VERTRAG, label="Stadt Oldenburg · 05.06.2026",
                          title="Vertrag für Bau des neuen Stadions unter Dach und Fach"),
            ChapterSource("verkehr", "v:26/0200", document_id=_STADION_VERKEHRSGUTACHTEN,
                          title="Verkehrsgutachten Stadion, Endbericht vom 07.08.2025"),
            ChapterSource("entwurf", url=_STADION_PRESSE_ENTWURF, label="Stadt Oldenburg · 08.05.2026",
                          title="Neue „Hölle des Nordens“: So soll der Stadion-Neubau aussehen"),
            ChapterSource("laerm", "v:26/0172", document_id=_STADION_SCHALLGUTACHTEN,
                          title="Schalltechnisches Gutachten vom 18.02.2026"),
        ),
    ),
    Chapter(
        key="beteiligung",
        title="Bürgerbegehren, Befragung und Klage",
        question="Wurden die Einwohnerinnen und Einwohner gefragt, und was wurde aus Bürgerbegehren und Klage?",
        fact=("11.05.2026", "Bürgerbegehren für unzulässig erklärt"),
        parts=(
            ChapterPart("Einwohnerbefragung", (
                "Zweimal hat der Rat eine Einwohnerbefragung zum Stadion abgelehnt. Im "
                "Februar 2024 ging es um eine Befragung parallel zur Europawahl; die "
                "Verwaltung schätzte die Kosten mit Briefwahl auf rund 185.000 €. "
                "Beschlossen wurde damals, alle Sitzungen zum Stadion live zu übertragen "
                "und eine öffentliche Informationsveranstaltung abzuhalten.[[befragung24]] "
                "Im Februar 2026 ging es um eine Befragung zur Finanzierung, verbunden mit "
                "einem Sperrvermerk für die Mittel.[[befragung26]]"
            )),
            ChapterPart("Bürgerbegehren", (
                "Am 01.04.2026 wurde ein Bürgerbegehren angezeigt. Die Frage lautete, ob "
                "Stadt oder Stadiongesellschaft höchstens 50 % der Kosten für Bau und "
                "Betrieb übernehmen sollen.[[anzeige]] Der Verwaltungsausschuss erklärte es "
                "am 11.05.2026 für unzulässig: Die Frage lasse sich nicht eindeutig mit Ja "
                "oder Nein beantworten, weil offen bleibe, wer gemeint ist und worauf sich "
                "die 50 % beziehen.[[unzulaessig]]"
            )),
            ChapterPart("Klage gegen den Bebauungsplan", (
                "Seit Oktober 2026 ist beim Niedersächsischen Oberverwaltungsgericht ein "
                "Normenkontrollantrag gegen den Bebauungsplan 831 anhängig, also der Antrag, "
                "den Plan gerichtlich zu überprüfen. Nach Angaben der Verwaltung hält er das "
                "Projekt nicht automatisch auf; eine Unterbrechung könnte zu Verzögerungen "
                "und höheren Kosten führen.[[anfrage]]"
            )),
        ),
        sources=(
            ChapterSource("befragung24", "v:24/0144"),
            ChapterSource("befragung26", "t:einwohnerbefragung zur finanzierung des stadions sowie vorbehalt der mittelbewilligung"),
            ChapterSource("anzeige", "v:26/0399"),
            ChapterSource("unzulaessig", url=_STADION_PRESSE_BEGEHREN, label="Stadt Oldenburg · 11.05.2026",
                          title="Angezeigtes Bürgerbegehren zum Stadion-Neubau ist unzulässig"),
            ChapterSource("anfrage", "v:26/0944"),
        ),
    ),
)

STADION_THEMENAKTE = Themenakte(
    key=STADION_KEY,
    page_slug=STADION_KEY,
    title="Stadionneubau Maastrichter Straße",
    description=(
        "Gesamtakte zum Neubau des Fußballstadions an der Maastrichter Straße "
        "(Grundsatzbeschluss, Bauleitplanung B-Plan 831 / FNP-Änderung 82, "
        "Totalunternehmer-Vergabe, Finanzierung/Bürgschaft/EU-Beihilfe, "
        "Stadion Oldenburg GmbH & Co. KG, Bürgerbegehren und Vorgeschichte ab 2014). "
        "Hart abgegrenzt gegen LzO, Straßenumbenennungen, Marschwegstadion und "
        "andere Vorhaben an der Maastrichter Straße."
    ),
    public_description=(
        "Neubau des Fußballstadions an der Maastrichter Straße: Grundsatzbeschluss, "
        "Bebauungsplan, Vergabe, Finanzierung und Bürgerbegehren."
    ),
    public_lead="Ein Fußballstadion für gut 10.000 Menschen, direkt neben den Weser-Ems-Hallen.",
    public_summary=(
        "An der Maastrichter Straße, neben den Weser-Ems-Hallen, soll ein neues "
        "Fußballstadion entstehen. Der Rat hat den Neubau 2024 beschlossen und 2026 "
        "dem Bauvertrag zugestimmt.",
    ),
    public_blocks=(
        TextBlock(
            "Was gebaut wird",
            "Ein Stadion für Fußball, das auch für andere Sportarten, Konzerte und "
            "Veranstaltungen offensteht: vier Tribünen dicht am Spielfeld, ein rundum "
            "geschlossenes Dach, Sitz- und Stehplätze. Es lässt sich später erweitern.",
            chapter="standort",
        ),
        TextBlock(
            "Wer baut und betreibt",
            "Bauherrin und spätere Betreiberin ist die Stadion Oldenburg GmbH & Co. KG, "
            "eine Gesellschaft der Stadt. Sie hat im Juni 2026 die Baugesellschaft "
            "Walter Hellmich mbH als Totalunternehmer beauftragt, zum Pauschalpreis. "
            "Ankermieterin soll die VfB Oldenburg Fußball GmbH werden.",
            chapter="betrieb",
        ),
        TextBlock(
            "Wer zahlt",
            "Den Bau bezahlt die Stadiongesellschaft: zu rund drei Vierteln mit "
            "Bankdarlehen, für die die Stadt bürgt, den Rest mit einem Zuschuss der "
            "Stadt. Im Betrieb decken die Einnahmen der Gesellschaft ihre Kosten zunächst "
            "nicht, zu denen auch die Zinsen der Darlehen gehören. Die Fehlbeträge gleicht "
            "die Stadt jedes Jahr aus.",
            chapter="kosten",
        ),
        TextBlock(
            "Worüber gestritten wird",
            "In den Beratungen geht es vor allem um Kosten und Haftung der Stadt, "
            "daneben um den Verkehr und um die Frage, ob die Einwohnerinnen und "
            "Einwohner abstimmen sollen. Ein Bürgerbegehren zu den Kosten hat der "
            "Verwaltungsausschuss im Mai 2026 für unzulässig erklärt; gegen den "
            "Bebauungsplan läuft seit Oktober 2026 ein Normenkontrollantrag.",
            chapter="beteiligung",
        ),
    ),
    # No amounts here: money has its home in the figures below.
    facts=(
        Fact("Ort", "Maastrichter Straße, neben den Weser-Ems-Hallen", "v:24/0158"),
        Fact("Bauherrin", "Stadion Oldenburg GmbH & Co. KG; die Stadt ist Kommanditistin",
             "v:24/0283"),
        Fact("Baufirma", "Baugesellschaft Walter Hellmich mbH, Totalunternehmer",
             source_url=_STADION_PRESSE_VERTRAG, source_label="Stadt Oldenburg · 05.06.2026"),
        Fact("Ankermieterin", "VfB Oldenburg Fußball GmbH", "v:26/0360"),
        Fact("Grundstück", "rund 68.000 m², davon rund 42.000 m² von der Stadt", "v:26/0398"),
        Fact("Ausbau", "Reserve für bis zu 15.000 Plätze", "v:24/0158"),
    ),
    chapters=_STADION_KAPITEL,
    chapters_checked="2026-12-19",
    key_figures=(
        # The split is printed on the first picture of the attachment
        # "Visualisierungen Stadionneubau" (document 309093) to 26/0396.
        KeyFigure(
            value="10.604", unit="Plätze", label="so teilt die Planung sie auf",
            matter_key="v:26/0396", kind="shares",
            source_note="Anlage zur Vorlage 26/0396",
            parts=(
                FigurePart("Sitzplätze", 5489, "5.489"),
                FigurePart("Stehplätze", 4312, "4.312"),
                FigurePart("Business-Seats", 512, "512"),
                FigurePart("Logenplätze", 192, "192"),
                FigurePart("Rollstuhlplätze", 99, "99"),
            ),
        ),
        # 26/0374 states the equation itself: contract sum plus ancillary
        # costs minus the grant is the amount the city guarantees.
        KeyFigure(
            value="59,7", unit="Mio. € netto", label="kostet der Bau mit Baunebenkosten",
            matter_key="v:26/0396", kind="shares",
            note="Nicht enthalten: Inbetriebnahme, Altlastensanierung und Grundstück.",
            parts=(
                FigurePart("Pauschalpreis der Baufirma", 57.339, "57,339 Mio. €", "v:26/0396",
                           group="Was es kostet"),
                FigurePart("Baunebenkosten", 2.36, "2,36 Mio. €", "v:26/0396",
                           group="Was es kostet"),
                FigurePart("Darlehen der Gesellschaft, die Stadt bürgt", 44.699, "44,699 Mio. €",
                           "v:26/0374", group="Wie es bezahlt wird"),
                FigurePart("Eigenkapitalzuschuss der Stadt", 15.0, "15 Mio. €", "v:24/0511",
                           group="Wie es bezahlt wird"),
            ),
        ),
        # Erfolgsplan on page 3 of the business plan 2027 (as of 24.10.2026):
        # "Jahresüberschuss/-fehlbetrag" per year. The table is a picture in
        # the PDF — read by eye on 19.12.2026, 2027 also stands in 26/0901.
        KeyFigure(
            value="3,8", unit="Mio. € im Jahr",
            label="gleicht die Stadt nach dem Plan ab der Eröffnung aus",
            matter_key="v:26/0901", kind="bars",
            source_note="Wirtschaftsplan 2027 der Stadiongesellschaft, Seite 3",
            document_id=_STADION_WIRTSCHAFTSPLAN, page=3,
            note="Geplante Fehlbeträge der Gesellschaft. Annahmen: Eröffnung im Januar 2029, "
                 "der VfB spielt in der 4. Liga.",
            parts=(
                FigurePart("2027, vor der Eröffnung", 0.9915, "0,99 Mio. €"),
                FigurePart("2028, vor der Eröffnung", 1.0678, "1,07 Mio. €"),
                FigurePart("2029, erstes Betriebsjahr", 3.8255, "3,83 Mio. €"),
                FigurePart("2030", 3.7147, "3,71 Mio. €"),
            ),
        ),
    ),
    phases=(
        Phase("Neubau beschlossen", "v:24/0158", status="Neubau beschlossen"),
        Phase("Bebauungsplan 831", "v:26/0172", status="Bebauungsplan beschlossen"),
        Phase("Bauvertrag", "v:26/0396", status="Bauvertrag beschlossen"),
        # Not a council decision: the Commission approved the public financing
        # on 12.08.2026, the supervisory authority had no objection (16.07.).
        Phase("EU-Beihilfe genehmigt", status="EU-Beihilfe genehmigt",
              note="Kommunalaufsicht ohne Beanstandung",
              date="2026-08-12", source_url=_STADION_PRESSE_EU),
        Phase("Baubeginn", status="Baubeginn geplant für Juli 2027", plan="geplant 01.07.2027"),
        # "Ende 2028/Anfang 2029" until summer 2026; since 02.10.2026 the city
        # and 26/0944 (27.11.2026) say "Anfang 2029".
        Phase("Fertigstellung", plan="Anfang 2029"),
    ),
    images=(
        _STADION_BILD_LUFT,
        DossierImage(309093, 2, "Visualisierung: Vorplatz und Eingang Nord-West", clip=_STADION_OHNE_LOGO, caption="Vorplatz"),
        DossierImage(309093, 3, "Visualisierung: Tribüne am Eingang Nord-Ost", clip=_STADION_OHNE_LOGO, caption="Tribüne"),
        _STADION_BILD_INNEN,
    ),
    image_credit="Visualisierungen: Stadion Oldenburg GmbH & Co. KG",
    site_plan="831",
    image_matter_key="v:26/0396",
    # The debate before the building contract (Rat, 01.06.2026, Ö 6.1, held
    # together with the guarantee and the land transfer). Positions written
    # from the 23 passages of the minutes; groups in the order of their size.
    debate=Debate(
        ksinr=4692, top="6.1", matter_key="v:26/0396",
        positions=(
            DebatePosition(
                "Verwaltung", "",
                "Wirbt für den Beschluss: Die Stadt behalte Eigentum und Kontrolle, ein Defizit der "
                "Gesellschaft gleiche sie aus wie bei ihren anderen Gesellschaften. Der Vertrag mit "
                "der Baufirma verstoße nicht gegen das Durchführungsverbot der EU."),
            DebatePosition(
                "Bündnis 90/Die Grünen", "dagegen",
                "Lehnt ab: Die Stadt gleiche schon die Defizite anderer Gesellschaften aus, bei den "
                "Sportstätten gebe es einen Sanierungsstau, und vor der Entscheidung der EU sei der "
                "Beschluss nicht reif. Die Einnahmen blieben überwiegend bei der GmbH des VfB, "
                "während die Stadt das Defizit trage."),
            DebatePosition(
                "SPD", "dafür",
                "Stimmt zu: Der Preis sei vertretbar, das Modell mit einem Totalunternehmer halte "
                "die Kosten stabil, und das Stadion solle mehr sein als eine Spielstätte für "
                "Fußball. Zwei Redner kritisieren den Ton der Auseinandersetzung."),
            DebatePosition(
                "CDU", "dafür",
                "Stimmt mehrheitlich zu: Die Kostengrenze habe gewirkt; dass sie um 1,9 Mio. € "
                "überschritten wird, rechtfertige es nicht, das Projekt zu verhindern, sei aber "
                "kein Freibrief für weitere Steigerungen."),
            DebatePosition(
                "BSW", "dafür",
                "Befürwortet den Bau: Die Fraktion habe das Stadion in zwei Kommunalwahlkämpfen "
                "gefordert; es stärke den Zusammenhalt und sei eine Investition in die Wirtschaft."),
            DebatePosition(
                "Für Oldenburg", "dagegen",
                "Lehnt ab: Vor einer Freistellung durch die EU-Kommission dürfe der Auftrag nicht "
                "vergeben werden, und die Haushaltslage lasse so hohe Ausgaben nicht zu."),
            DebatePosition(
                "FDP", "dafür",
                "Stimmt zu: Das Verfahren mit einem Totalunternehmer sichere Tempo, Kosten und "
                "Zeitplan. Die Stadiongesellschaft müsse dem Rat über Abweichungen berichten."),
            DebatePosition(
                "AfD", "dafür",
                "Befürwortet den Bau als Investition in Stadtgesellschaft und regionale Wirtschaft "
                "und fordert ein zentrales Controlling, begleitet vom Rechnungsprüfungsamt."),
        ),
    ),
    beispielfragen=(
        "Wie ist der aktuelle Stand beim Stadionneubau?",
        "Was kostet das neue Stadion und wie hoch ist die Bürgschaft?",
        "Was wurde aus Bürgerbegehren und Klage gegen den Bebauungsplan 831?",
    ),
    beispielfragen_kurz=(
        "Wie ist der aktuelle Stand?",
        "Was kostet das Stadion?",
        "Was wurde aus Bürgerbegehren und Klage?",
    ),
    frage_zu="zum Stadionneubau",
    track_label="Projekt",
    aliases=(
        "Stadionneubau Maastrichter Straße",
        "Stadion Maastrichter Straße",
        "Stadion Oldenburg",
        "Stadion Oldenburg GmbH & Co. KG",
        "Stadion Oldenburg Beteiligungs-GmbH",
        "Stadionplanungsgesellschaft mbH",
        "Stadion-Realisierungsgesellschaft mbH",
        "Bebauungsplan 831",
        "Änderung 82 des Flächennutzungsplans",
        "Nordwest-Stadion",
        "Nordweststadion",
    ),
    default_subtopic="grundsatz_vergabe",
    min_year=2014,
    subtopics=(
        Subtopic(
            key="sachstandsberichte",
            label="Laufende Sachstandsberichte Stadionplanung",
            short_label="Sachstandsberichte",
            matter_patterns=(
                r"sachstandsbericht\s+stadionplanung",
            ),
            query_patterns=(
                r"sachstandsbericht",
            ),
            is_routine=True,
        ),
        Subtopic(
            key="bauleitplanung_verkehr",
            label="Bauleitplanung (B-Plan 831, FNP 82), Grundstücke & Verkehr",
            short_label="Bebauungsplan und Verkehr",
            matter_patterns=(
                r"bebauungsplan\s*(?:nr\.?\s*)?831\b",
                r"änderung\s*(?:nr\.?\s*)?82\s+des\s+flächennutzungsplan",
                r"bauleitplanung",
                r"verkehrskonzept|verkehrsgutachten",
                r"grundstücksübertragung|parkplatzeinnahmen",
            ),
            query_patterns=(
                r"bebauungsplan|b-?plan|831\b|bauleitplan",
                r"flächennutzungsplan|flaechennutzungsplan|\bfnp\b|änderung\s*82",
                r"satzungsbeschluss|aufstellungsbeschluss|veröffentlichung",
                r"verkehr|parkplatz|parkplätze|parkplaetze|stellpl|anfahrt|öpnv|oepnv|lärm|laerm",
                r"grundstück|grundstueck|weser-?ems-?halle.*parkplatz",
                r"normenkontroll|gerichtsverfahren|klage|\bovg\b|oberverwaltungsgericht",
            ),
        ),
        Subtopic(
            key="finanzierung_beihilfe",
            label="Finanzierung, Kosten, Bürgschaft & EU-Beihilferecht",
            short_label="Kosten und Finanzierung",
            matter_patterns=(
                r"ausfallbürgschaft|bürgschaft",
                r"notifizierung|prä-?notifizierung|eu-?beihilfe|beihilferahmen|eu\s+und\s+kommunalaufsicht",
                r"rechtssicherheit|zweite[nr]?\s+anlauf|weg\s+frei|transparenz",
                r"außerplanmäßige\s+bewilligung|mehraufwendungen",
                r"nutzungsvertrag|mietgarantie|gesamtkosten|businessplanung|belastung\s+des\s+städtischen\s+haushalts",
            ),
            query_patterns=(
                r"kosten|gesamtkosten|pauschalpreis|teuer|preis|million|mio|euro|geld|finanz",
                r"bürgschaft|buergschaft|ausfallbürgschaft|kredit|zuschuss|haushalt|schulden",
                r"\beu\b|europäische|kommission|beihilfe|notifizier|kommunalaufsicht",
                r"nutzungsvertrag|mietgarantie|pacht|miete|betriebskosten|defizit|businessplan",
            ),
        ),
        Subtopic(
            key="gesellschaft_haushalt",
            label="Gesellschaften, Wirtschaftspläne & Jahresabschlüsse",
            short_label="Gesellschaften",
            matter_patterns=(
                r"gründung\s+der\s+stadion",
                r"gesellschafterversammlung",
                r"wirtschaftsplan|jahresabschluss",
                r"geschäftsführer|stefan\s+orth",
                r"fragen\s+zu\s+der\s+stadion\s+oldenburg\s+gmbh",
            ),
            query_patterns=(
                r"gmbh|gesellschaft|beteiligungs-?gmbh|planungsgesellschaft|realisierungsgesellschaft",
                r"geschäftsführer|geschaeftsfuehrer|\borth\b|gesellschafter|aufsichtsrat",
                r"wirtschaftsplan|jahresabschluss|bilanz|eigenkapital",
            ),
        ),
        Subtopic(
            key="beteiligung_buergerbegehren",
            label="Bürgerbeteiligung, Einwohnerbefragung & Bürgerbegehren",
            short_label="Bürgerbeteiligung",
            matter_patterns=(
                r"bürgerbegehren|einwohnerbefragung|bürger\*?innen|informationsveranstaltung",
                r"aula\s+der\s+cäcilienschule",
            ),
            query_patterns=(
                r"bürgerbegehren|buergerbegehren|bürgerentscheid|buergerentscheid",
                r"einwohnerbefragung|bürgerbeteiligung|buergerbeteiligung|beteiligung",
                r"zulässigkeit|zulaessigkeit|unzulässig|unterschrift|informationsveranstaltung",
                r"einwohnerfrage|fragestunde|einwohner",
            ),
        ),
        Subtopic(
            key="klima_umfeld",
            label="Klima, Altlasten/Baufeld & Stadionbereisung",
            short_label="Klima und Baufeld",
            matter_patterns=(
                r"klimaneutrale|stadionbereisung|tipps\s+der\s+anderen|klärschlamm",
            ),
            query_patterns=(
                r"klima|klimaneutral|nachhaltig|photovoltaik|energie|umwelt|ökolog",
                r"stadionbereisung|dienstreise",
                r"altlast|klärschlamm|klaerschlamm|bodenschutz|nbank|baufeld|entwässerung|starkstrom",
            ),
        ),
        Subtopic(
            key="grundsatz_vergabe",
            label="Grundsatzbeschluss, Totalunternehmer & Bau",
            short_label="Grundsatz und Bau",
            matter_patterns=(
                r"totalunternehmer",
                r"hellmich",
                r"neue\s+arena",
                r"hölle\s+des\s+nordens",
                r"entwurfsvorstellung",
                r"nächste\s+hürde",
                r"nächste\s+phase",
                r"nächster\s+schritt",
                r"vertrag\s+für\s+bau",
                r"stadion-?vorlage",
                r"drittligataugliche",
                r"^\s*stadionneubau\s+maastrichter\s+stra(?:ß|ss)e(?:\s*[-–]\s*(?:beschluss|bericht))?$",
                r"stadion\s+oldenburg\s+gmbh\s*&\s*co\.?\s*kg:\s*stadionneubau",
            ),
            query_patterns=(
                r"totalunternehmer",
                r"hellmich",
                r"bauvertrag|vergabe|beauftrag",
                r"baustart|spatenstich|fertigstellung|bauzeit|eröffnung",
                r"kapazität|kapazitaet|plätze|plaetze|zuschauer|entwurf|aussehen",
                r"grundsatzbeschluss|grundsatzentscheidung",
                r"aktuelle[rn]?\s+stand|wie\s+ist\s+der\s+stand|wie\s+weit",
            ),
        ),
        Subtopic(
            key="vorgeschichte",
            label="Frühere Machbarkeitsstudien & Standortprüfung (2014–2018)",
            short_label="Vorgeschichte 2014–2018",
            matter_patterns=(
                r"machbarkeitsstudie|albert\s+speer|veränderungssperre|stadionstandort",
                r"ende\s+des\s+einsatzes\s+öffentlicher\s+mittel",
            ),
            query_patterns=(
                r"machbarkeitsstudie|vorgeschichte|albert\s+speer|veränderungssperre",
                r"\b201[45678]\b|frühere\s+planungen|historie",
            ),
        ),
    ),
    entity_slugs=(
        "stadion",
        "stadion-maastrichter-strasse",
        "stadionneubau-maastrichter-strasse",
        "stadionplanungsgesellschaft",
        "stadionneubau",
        "stadionplanung",
        "bebauungsplan-831",
        "fussballstadion",
    ),
    exclude_entity_slugs=(
        "marschwegstadion",
        "stadion-marschweg",
        "vfb-stadion",
        "lzo",
        "sporthalle-maastrichter-strasse",
        "freizeitmeile-maastrichter-strasse",
        "kunstrasenplatz-maastrichter-strasse",
        "bbs-3",
        "bbs-iii",
    ),
    matter_title_patterns=(
        r"stadion(?:neubau|-?neubau|bau|planung|planungsgesellschaft|realisierungsgesellschaft|"
        r"bereisung|standort|gesellschaft)",
        r"stadion\s+oldenburg\b",
        r"stadion\s+(?:an\s+der\s+)?maastrichter\s+stra(?:ß|ss)e",
        r"bebauungsplan\s*(?:nr\.?\s*)?831\b",
        r"änderung\s*(?:nr\.?\s*)?82\s+des\s+flächennutzungsplan",
        r"nordwest-?stadion",
        r"drittligataugliche[nsr]?\s+(?:fu(?:ß|ss)ball-?stadion|stadion|spielstätte)",
        r"neues?\s+fu(?:ß|ss)ball-?stadion",
        r"machbarkeitsstudie\s+neues?\s+stadion",
        r"finanzierung\s+des\s+stadions",
        r"neubau\s+des\s+stadions",
    ),
    exclude_matter_patterns=(
        r"marschweg",
        r"\blzo\b|landessparkasse",
        r"stra(?:ß|ss)enumbenennung|namensgebung",
        r"ehemalige[ns]?\s+vfb-?stadion",
        r"\bbbs\s*(?:3|iii)\b|\bm-?736\b",
        r"freizeitmeile|kunstrasenplatz|dreifeldhalle|sporthalle\s+maastrichter",
        r"beleuchtung\s+sportgelände|baskets4life|stadionsingen",
        r"altlasten\s+im\s+bereich\s+maastrichter",
        r"baumfällungen/rodungsmaßnahmen\s+und\s+altlastensanierung",
        r"aufhebung\s+der\s+baumschutzsatzung",
        r"^\s*(?:haushalt|stellenplan|beteiligungsbericht|gesamtabschluss)\b",
    ),
    # Strukturelle Meilensteine (bleiben bei großen Akten vor Routine gesichert).
    key_matter_keys=(
        "v:22/0362",  # B-Plan 831 Aufstellungsbeschluss (05/2022)
        "v:22/1006",  # Stadionneubau Maastrichter Straße (02/2023)
        "v:23/0139",  # Gründung Stadionplanungsgesellschaft mbH (03/2023)
        "v:24/0158",  # Grundsatzbeschluss Stadionneubau 10.000 Plätze — ID 19127 (04/2024)
        "v:24/0283",  # Gründung Stadion Oldenburg GmbH & Co. KG (05/2024)
        "v:24/0511",  # Rechtsgutachten Notifizierungsverfahren (10/2024)
        "v:25/0625",  # Businessplanung & Prä-Notifizierung (10/2025)
        "v:26/0172",  # B-Plan 831 Satzungsbeschluss — ID 20885 (04/2026)
        "v:26/0173",  # FNP Änderung 82 Feststellungsbeschluss (04/2026)
        "v:26/0200",  # Verkehrsgutachten Stadion B-Plan 831 (03/2026)
        "v:26/0399",  # Bürgerbegehren Vorabentscheidung (05/2026)
        # Same day (01.06.2026): this order is the order on the topic page —
        # the award first, then what follows from it.
        "v:26/0396",  # Stadionneubau Totalunternehmer 57,339 Mio. € — ID 20947 (06/2026)
        "v:26/0374",  # Ausfallbürgschaft 44,7 Mio. € (06/2026)
        "v:26/0398",  # Grundstücksübertragungen Stadionbau (06/2026)
        "v:26/0944",  # Gesamtkosten, EU-Beihilferahmen & Haushaltsbelastung (12/2026)
    ),
    stations=(
        ("v:22/0362", "Bebauungsplan 831 begonnen"),
        ("v:22/1006", "Planung für ein klimafreundliches Stadion"),
        ("v:23/0139", "Planungsgesellschaft gegründet"),
        ("v:24/0158", "Neubau beschlossen"),
        ("v:24/0283", "Stadiongesellschaft gegründet"),
        ("v:24/0511", "Zuschuss der Stadt, Verfahren bei der EU"),
        ("v:25/0625", "Überarbeiteter Businessplan"),
        ("v:26/0172", "Bebauungsplan 831 beschlossen"),
        ("v:26/0399", "Bericht zum Bürgerbegehren"),
        ("v:26/0396", "Bauvertrag"),
        ("v:26/0374", "Ausfallbürgschaft"),
        ("v:26/0944", "Bericht zu Gesamtkosten und EU-Beihilfe"),
    ),
    # Dauerhafte manuelle Einschlüsse: Vorlagen, deren Titel „Stadion“ nicht
    # nennt oder die ohne Entität in der Datenbank stehen.
    include_matter_keys={
        "v:26/0399": ManualOverride(
            subtopic="beteiligung_buergerbegehren",
            reason="Bürgerbegehren zum Stadion-Neubau (Vorabentscheidung VA); Titel nennt Stadion nicht.",
        ),
        "v:25/0625": ManualOverride(
            subtopic="finanzierung_beihilfe",
            reason="Überarbeitete Businessplanung und Prä-Notifizierung der Stadion Oldenburg GmbH & Co. KG.",
        ),
        "v:24/0411": ManualOverride(
            subtopic="finanzierung_beihilfe",
            reason="Außerplanmäßige 190.000 € Zuschuss an die Stadion Oldenburg GmbH & Co. KG.",
        ),
        "v:26/0360": ManualOverride(
            subtopic="finanzierung_beihilfe",
            reason="Berichtsantrag zu Nutzungsvertrag und Mietgarantie für das neue Fußballstadion.",
        ),
        "v:26/0944": ManualOverride(
            subtopic="finanzierung_beihilfe",
            reason="Bericht zu Gesamtkosten, EU-Beihilferahmen und Belastung des städtischen Haushalts.",
        ),
        "v:26/0901": ManualOverride(
            subtopic="gesellschaft_haushalt",
            reason="Wirtschaftsplan 2027 der Stadion Oldenburg GmbH & Co. KG (offene Vorlage).",
        ),
        "v:25/0648": ManualOverride(
            subtopic="klima_umfeld",
            reason=(
                "1,9 Mio. € außerplanmäßige Mehraufwendungen / Rückstellungserhöhung für "
                "Altlasten- und Klärschlammbeckensanierung auf dem Stadionbaufeld."
            ),
        ),
    },
    # Dauerhafte manuelle Ausschlüsse: bekannte Namensvettern und
    # Maastrichter-Straße-Nachbarvorhaben.
    exclude_matter_keys={
        "v:07/0095": "Neubau LzO Straßburger Straße / Maastrichter Straße — anderes Vorhaben (LzO).",
        "v:08/0223": "Straßenumbenennungen: Berliner Platz, Schlossplatz und Maastrichter Straße.",
        "v:14/0460": "Marschwegstadion — Bestandsstadion, kein Neubau Maastrichter Straße.",
        "v:22/0668": "Stadion Marschweg/Ausbau technische Infrastruktur — Marschwegstadion.",
        "t:herrichtung einer drittligatauglichen spielstätte": (
            "Kurzfristige Herrichtung am Marschwegstadion nach VfB-Aufstieg 06/2022 — kein Neubau."
        ),
        "v:24/0460": "Richtlinien Überlassung/Entgelte Marschwegstadion — Marschwegstadion.",
        "v:24/0461": "Stadionordnung Marschwegstadion — Marschwegstadion.",
        "v:25/0875": "Richtlinien Überlassung/Entgelte Marschwegstadion 2025 — Marschwegstadion.",
        "v:25/0872": "Bürgerbegehren Baumschutzsatzung — kein Stadion-Bürgerbegehren.",
        "v:26/0053": "Bebauungsplan 428 Swarte Moor/Kunstrasenplatz — erwähnt Stadion nur am Rand.",
        "v:26/0878": "Treibhausgasbilanz 2024 — stadtweiter Querschnittsbericht.",
        "v:26/0361": "Auswirkungen internationaler Krisen/Ölkrise — allgemeiner Finanzbericht.",
        "v:21/0748": "Betriebsausschuss Abfallwirtschaftsbetrieb — sachfremd.",
        "v:24/0515": "Anmietung Sporthalle Maastrichter Straße (Baskets4Life) — kein Stadion.",
        "v:17/1029": "Baumfällungen/Altlastensanierung Maastrichter Straße (2018) — Gewerbebereich.",
    },
    # Pressemitteilungen: automatische Regeln für laufende Aktualisierung.
    press_title_patterns=(
        r"stadion-?neubau",
        r"stadionbau",
        r"neues?\s+(?:fu(?:ß|ss)ball)?stadion",
        r"stadion-?vorlage",
        r"stadion\s+gmbh",
        r"nordwest-?stadion",
        r"hellmich.*arena|arena.*hellmich",
    ),
    press_lead_patterns=(
        r"stadion\s+oldenburg\s+gmbh",
        r"stadion-?neubau\s+an\s+der\s+maastrichter",
        r"stadionneubau\s+maastrichter",
        r"bebauungsplan\s+831\b",
        r"nordwest-?stadion",
    ),
    exclude_press_patterns=(
        r"marschweg",
        r"stadionsingen|das\s+stadion\s+singt|advent|weihnachtsgefühle",
        r"dfb-?pokal|vfb\s+oldenburg\s+gegen|vfb-?heimspiel|vfb-?spiel|hsv\s+zu\s+gast|sv\s+meppen",
        r"^am\s+(?:montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag)\b.*tagt\b",
        r"sperrung|voll\s+gesperrt|halbseitig\s+gesperrt|stromverlegearbeiten",
        r"\blzo\b|stra(?:ß|ss)enumbenennung",
        r"zieht\s+bilanz|oldenburg\s+20\d\d\s+von\s+a\s+bis\s+z|stundenplan|gehwegkante",
        r"sagt\s+danke|kommunikationsfreudigste|ampel-?wartung|ferienpass",
    ),
    include_press_ids={
        3358: ManualOverride(
            subtopic="grundsatz_vergabe",
            reason="„Neue Arena nimmt Gestalt an“ (02.10.2026) — Titel nennt Stadion nicht.",
        ),
        250: ManualOverride(
            subtopic="klima_umfeld",
            reason=(
                "NBank-Förderung 1,2 Mio. € für Klärschlammbeckensanierung im südöstlichen "
                "Bereich des Stadiongrundstücks (vgl. 26/0944 und PM 3358)."
            ),
        ),
        3012: ManualOverride(
            subtopic="klima_umfeld",
            reason="„Tipps der Anderen erhöhen die eigene Treffsicherheit“ (18.09.2024) — Stadionbereisung.",
        ),
    },
    exclude_press_ids={
        3447: "Allgemeine OB-Bilanz (12 Jahre Jürgen Krogmann) — kein Stadion-Einzelbericht.",
        2819: "Allgemeine OB-Bilanz (10 Jahre Jürgen Krogmann).",
        966: "Allgemeiner Jahresrückblick Oldenburg 2025 von A bis Z.",
        1015: "Allgemeines AStoB-Bürgervereinsgespräch zu 38 Themen.",
        2288: "Allgemeiner Schulbesuch OB am NGO.",
    },
    # Wortbeiträge außerhalb der Akten-TOPs (z. B. Einwohnerfragen,
    # Haushaltsdebatten): nur eindeutige Neubau-Signale, nie Marschweg-only.
    speech_mention_patterns=(
        r"stadion-?neubau",
        r"stadion\s+oldenburg\s+gmbh",
        r"stadionplanungsgesellschaft",
        r"stadiongesellschaft",
        r"stadionplanung",
        r"stadion-?sachstandsbericht",
        r"stadionbau",
        r"stadionprojekt",
        r"stadion\s+(?:an\s+der\s+)?maastrichter",
        r"maastrichter\s+stra(?:ß|ss)e.{0,30}stadion",
        r"neues?\s+(?:fu(?:ß|ss)ball-?)?stadion",
        r"bebauungsplan\s+831\b|b-?plan\s+831\b",
        r"nordwest-?stadion",
        r"\bhellmich\b",
    ),
    speech_sql_hints=(
        "stadion",
        "hellmich",
        "maastrichter",
        "831",
        "nordwest",
    ),
    exclude_speech_patterns=(
        r"stadionsingen",
        r"\blzo\b",
        r"stra(?:ß|ss)enumbenennung",
    ),
    # Aktivierung in „Frag den Rat“
    query_positive_patterns=(
        r"stadion-?neubau",
        r"stadionbau",
        r"stadionplanung",
        r"stadiongrundstück|stadiongrundstueck",
        r"neues?\s+(?:fu(?:ß|ss)ball-?)?stadion",
        r"stadion\s+(?:an\s+der\s+)?maastrichter",
        r"maastrichter\s+stra(?:ß|ss)e.{0,40}stadion",
        r"bebauungsplan\s*(?:nr\.?\s*)?831\b|b-?plan\s*(?:nr\.?\s*)?831\b",
        r"änderung\s*(?:nr\.?\s*)?82\s+des\s+flächennutzungsplan",
        r"stadion\s+oldenburg\s+gmbh|stadionplanungsgesellschaft|stadiongesellschaft",
        r"nordwest-?stadion",
        r"\bhellmich\b.{0,40}(?:stadion|arena)|(?:stadion|arena).{0,40}\bhellmich\b",
        r"totalunternehmer.{0,40}stadion|stadion.{0,40}totalunternehmer",
    ),
    query_hint_patterns=(
        r"stadion",
        r"\b831\b",
        r"\bhellmich\b",
        r"stefan\s+orth",
        r"maastrichter",
        r"fu(?:ß|ss)ballarena|fu(?:ß|ss)ballstadion|nordwest-?stadion|neue\s+arena",
    ),
    query_negative_patterns=(
        r"marschweg",
        r"\blzo\b|landessparkasse",
        r"stra(?:ß|ss)enumbenennung|namensgebung",
        r"stadionsingen",
        r"ehemalige[ns]?\s+vfb-?stadion",
        r"\bbbs\s*(?:3|iii)\b|\bm-?736\b",
        r"freizeitmeile|dreifeldhalle|sporthalle\s+maastrichter|baskets4life",
    ),
)

THEMENAKTEN: dict[str, Themenakte] = {
    STADION_THEMENAKTE.key: STADION_THEMENAKTE,
    themenakten_caecilienbruecke.KEY: themenakten_caecilienbruecke.THEMENAKTE,
    themenakten_mobilitaetsplan.KEY: themenakten_mobilitaetsplan.THEMENAKTE,
    themenakten_klaevemann.KEY: themenakten_klaevemann.THEMENAKTE,
}


def get_dossier(key: str) -> Themenakte | None:
    """Kuratierte Themenakte nach Schlüssel, oder ``None``."""
    return THEMENAKTEN.get(key)


def dossier_page_slug(dossier: Themenakte) -> str:
    """Canonical ``/council/thema?slug=…`` slug for a curated dossier."""
    return dossier.page_slug or dossier.key


def get_dossier_by_page_slug(slug: str) -> Themenakte | None:
    """Look up a curated dossier by its canonical topic-page slug."""
    s = (slug or "").strip()
    if not s:
        return None
    for dossier in THEMENAKTEN.values():
        if dossier_page_slug(dossier) == s:
            return dossier
    return None


def _dossier_link(dossier: Themenakte) -> dict[str, str]:
    return {
        "key": dossier.key,
        "title": dossier.title,
        "page_slug": dossier_page_slug(dossier),
    }


def dossier_for_page(store: Any, slug: str) -> Themenakte | None:
    """Return the curated dossier if ``slug`` is its ``page_slug`` AND it is
    materialized in the database, else ``None``.

    Reads only the materialized dossier tables; never recomputes on request.
    Neighbouring entities in ``entity_slugs`` return ``None`` here — they only
    link to the topic page via :func:`dossier_link_for_entity`.
    """
    dossier = get_dossier_by_page_slug(slug)
    if dossier is None:
        return None
    if hasattr(store, "has_curated_dossier") and store.has_curated_dossier(dossier.key):
        return dossier
    return None


def dossier_link_for_entity(store: Any, canonical_slug: str) -> dict[str, str] | None:
    """Return linking metadata if ``canonical_slug`` belongs to a materialized
    curated dossier (either as its ``page_slug`` or in ``entity_slugs``).

    Reads only the materialized dossier tables; never recomputes on request.
    """
    slug = (canonical_slug or "").strip()
    if not slug:
        return None
    for dossier in THEMENAKTEN.values():
        if slug == dossier_page_slug(dossier) or slug in dossier.entity_slugs:
            if hasattr(store, "has_curated_dossier") and store.has_curated_dossier(dossier.key):
                return _dossier_link(dossier)
            return None
    return None


def dossier_link_for_decision(store: Any, decision_id: int) -> dict[str, str] | None:
    """Return linking metadata if ``decision_id`` belongs to a materialized
    curated dossier.

    Reads only the materialized dossier tables; never recomputes on request.
    """
    if not hasattr(store, "curated_dossier_for_decision"):
        return None
    dkey = store.curated_dossier_for_decision(int(decision_id))
    if not dkey:
        return None
    dossier = get_dossier(dkey)
    if dossier is None or int(decision_id) in dossier.exclude_decision_ids:
        return None
    return _dossier_link(dossier)


# --------------------------------------------------------------------------- #
# Muster-Helfer und Einordnung
# --------------------------------------------------------------------------- #

@cache
def _compiled_union(patterns: tuple[str, ...]) -> re.Pattern[str] | None:
    """Fasst eine Muster-Liste in einen einzigen kompilierten Regex zusammen."""
    if not patterns:
        return None
    return re.compile("|".join(f"(?:{p})" for p in patterns), re.IGNORECASE)


def _any_match(patterns: tuple[str, ...], text: str) -> str | None:
    """Gibt das erste passende Muster (bzw. den Treffer-Ausschnitt) zurück,
    sonst ``None``. Schneller Pfad über einen vorab kompilierten Sammel-Regex."""
    if not text or not patterns:
        return None
    union = _compiled_union(patterns)
    if union is None:
        return None
    m = union.search(text)
    if not m:
        return None
    return m.group(0)


def _year_of(datum: str | None) -> int | None:
    if not datum or len(str(datum)) < 4:
        return None
    try:
        return int(str(datum)[:4])
    except ValueError:
        return None


def classify_subtopic(dossier: Themenakte, title: str, *,
                      first_date: str | None = None,
                      last_date: str | None = None) -> str:
    """Ordnet einen Titel einem Teilthema der Akte zu."""
    # Frühe Vorläufer (2014–2018) gehören in die Vorgeschichte, sofern das
    # Teilthema existiert.
    if "vorgeschichte" in dossier.subtopic_map():
        end_year = _year_of(last_date) or _year_of(first_date)
        if end_year is not None and end_year <= 2018:
            return "vorgeschichte"
    for st in dossier.subtopics:
        if _any_match(st.matter_patterns, title):
            return st.key
    return dossier.default_subtopic


def is_excluded_query(dossier: Themenakte, question: str) -> bool:
    """Schließt die Frage die Themenakte hart aus (z. B. Marschwegstadion, LzO,
    Straßenumbenennungen, Stadionsingen)?

    Vergleichsfragen, die den Neubau zusätzlich ausdrücklich nennen
    („Warum Stadionneubau statt Sanierung Marschwegstadion?“), bleiben offen.
    """
    q = (question or "").strip()
    if not q:
        return False
    if not _any_match(dossier.query_negative_patterns, q):
        return False
    return _any_match(dossier.query_positive_patterns, q) is None


def match_subtopics(dossier: Themenakte, question: str) -> list[str]:
    """Welche Teilthemen der Akte spricht die Frage an? (Reihenfolge wie konfiguriert.)"""
    q = (question or "").strip()
    if not q:
        return []
    return [st.key for st in dossier.subtopics if _any_match(st.query_patterns, q)]


# --------------------------------------------------------------------------- #
# Berechnung und Materialisierung (läuft mit matters.build)
# --------------------------------------------------------------------------- #

def compute_dossier(store: Any, dossier: Themenakte) -> DossierScope:
    """Berechnet den vollständigen, überprüfbaren Quellenumfang einer
    Themenakte aus den Grundakten, Entitäten, Pressemitteilungen und
    Wortbeiträgen — rein lesend, auch auf einer nicht neu gebauten DB."""
    all_matters = store.all_matters_meta()
    by_id = {int(m["id"]): m for m in all_matters}
    ent_map = store.matter_entity_slugs_all()
    tpl_titles = store.matter_template_titles()

    entity_set = set(dossier.entity_slugs)
    exclude_entity_set = set(dossier.exclude_entity_slugs)

    selected_matters: dict[int, dict[str, Any]] = {}
    excluded_mids: set[int] = set()

    for m in all_matters:
        mid = int(m["id"])
        key = str(m["key"])
        title = str(m.get("title") or "")
        all_titles = " | ".join([title, *tpl_titles.get(mid, ())])

        # 1. Harter manueller Ausschluss gewinnt immer.
        if key in dossier.exclude_matter_keys:
            excluded_mids.add(mid)
            continue

        # 2. Expliziter manueller Einschluss gewinnt vor automatischen Regeln.
        if key in dossier.include_matter_keys:
            ov = dossier.include_matter_keys[key]
            selected_matters[mid] = {
                "matter_id": mid,
                "key": key,
                "kind": m.get("kind"),
                "title": title,
                "first_date": m.get("first_date"),
                "last_date": m.get("last_date"),
                "subtopic": ov.subtopic,
                "source": "manual",
                "reason": ov.reason,
            }
            continue

        # 3. Harte automatische Abgrenzung: Sammelakten, Ausschlussmuster,
        #    Ausschluss-Entitäten und Mindestjahr.
        if _SAMMEL_RE.search(title):
            continue
        if _any_match(dossier.exclude_matter_patterns, all_titles):
            excluded_mids.add(mid)
            continue
        m_slugs = ent_map.get(mid, set())
        if m_slugs & exclude_entity_set:
            excluded_mids.add(mid)
            continue
        if dossier.min_year is not None:
            ref_year = _year_of(m.get("last_date")) or _year_of(m.get("first_date"))
            if ref_year is not None and ref_year < dossier.min_year:
                excluded_mids.add(mid)
                continue

        # 4. Automatische Aufnahme: Entität oder Titelmuster.
        hit_slugs = sorted(m_slugs & entity_set)
        source = ""
        reason = ""
        if hit_slugs:
            source = "entity"
            reason = f"entity:{','.join(hit_slugs)}"
        else:
            pat = _any_match(dossier.matter_title_patterns, all_titles)
            if pat:
                source = "title"
                reason = f"title:{pat}"
        if not source:
            continue

        subtopic = classify_subtopic(
            dossier, title,
            first_date=m.get("first_date"), last_date=m.get("last_date"),
        )
        selected_matters[mid] = {
            "matter_id": mid,
            "key": key,
            "kind": m.get("kind"),
            "title": title,
            "first_date": m.get("first_date"),
            "last_date": m.get("last_date"),
            "subtopic": subtopic,
            "source": source,
            "reason": reason,
        }

    # --- Zusatz-Einträge: Pressemitteilungen, außer-TOP-Erwähnungen, Overrides ---
    extra_items: dict[tuple[str, int], dict[str, Any]] = {}

    # Pressemitteilungen
    press_by_id: dict[int, tuple[str, str]] = {}
    for pid, titel, anfang in store.press_leads(600):
        press_by_id[int(pid)] = (str(titel or ""), str(anfang or ""))
        if int(pid) in dossier.exclude_press_ids:
            continue
        if int(pid) in dossier.include_press_ids:
            ov = dossier.include_press_ids[int(pid)]
            extra_items[("press", int(pid))] = {
                "item_type": "press",
                "item_id": int(pid),
                "subtopic": ov.subtopic,
                "source": "manual",
                "reason": ov.reason,
            }
            continue
        if _any_match(dossier.exclude_press_patterns, str(titel or "")):
            continue
        p_source = ""
        p_reason = ""
        pat = _any_match(dossier.press_title_patterns, str(titel or ""))
        if pat:
            p_source = "title"
            p_reason = f"press_title:{pat}"
        else:
            pat = _any_match(dossier.press_lead_patterns, str(anfang or ""))
            if pat and not _any_match(dossier.exclude_press_patterns, str(anfang or "")[:180]):
                p_source = "mention"
                p_reason = f"press_lead:{pat}"
        if p_source:
            extra_items[("press", int(pid))] = {
                "item_type": "press",
                "item_id": int(pid),
                "subtopic": classify_subtopic(dossier, str(titel or "")),
                "source": p_source,
                "reason": p_reason,
            }

    # Wortbeiträge außerhalb der Akten-Grundakten (z. B. Einwohnerfragen oder
    # Haushaltsdebatten mit explizitem Bezug zum Neubau).
    speech_to_matter = store.speech_matter_map()
    dossier_mids = set(selected_matters)
    if hasattr(store, "speech_texts_filtered") and dossier.speech_sql_hints:
        speech_rows = store.speech_texts_filtered(
            dossier.speech_sql_hints,
            include_ids=set(dossier.include_speech_ids),
            min_year=dossier.min_year,
        )
    else:
        speech_rows = [
            (int(sid), "", "", str(text or ""), "")
            for sid, text in store.speech_texts()
        ]
    for sid, s_date, s_kind, text, answer in speech_rows:
        sid = int(sid)
        if sid in dossier.exclude_speech_ids:
            continue
        smid = speech_to_matter.get(sid)
        if smid in dossier_mids:
            continue  # bereits über die Grundakte in der Akte
        if smid in excluded_mids:
            continue  # hängt direkt an einer ausgeschlossenen Grundakte
        if sid in dossier.include_speech_ids:
            ov = dossier.include_speech_ids[sid]
            extra_items[("speech", sid)] = {
                "item_type": "speech",
                "item_id": sid,
                "subtopic": ov.subtopic,
                "source": "manual",
                "reason": ov.reason,
            }
            continue
        if dossier.min_year is not None and s_date:
            s_year = _year_of(s_date)
            if s_year is not None and s_year < dossier.min_year:
                continue
        # Hängt der Beitrag an einer sachfremden Einzel-Grundakte (z. B.
        # Bäderbetriebe, Bahnhofsvorplatz, Fliegerhorst), sind Seitenbemerkungen
        # zum Stadion nur Vergleiche — wir lassen nur freie TOPs (z. B.
        # Einwohnerfragestunde, allgemeine Aussprache) und Querschnitts-Berichte
        # (Haushalt, Beteiligungsbericht, Kreditaufnahmen) zu.
        if smid is not None:
            fm = by_id.get(smid)
            fm_title = str(fm.get("title") or "") if fm else ""
            if not _SPEECH_OMNIBUS_RE.search(fm_title):
                continue
        combined = f"{text}\n{answer}".strip()
        if not combined:
            continue
        pat = _any_match(dossier.speech_mention_patterns, combined)
        if not pat:
            continue
        if _any_match(dossier.exclude_speech_patterns, combined):
            continue
        # Wenn ein Beitrag ein Negativ-Muster (z. B. Marschwegstadion) nennt,
        # ohne zugleich ein starkes Neubau-Muster zu tragen, bleibt er draußen.
        if (
            _any_match(dossier.query_negative_patterns, combined)
            and not _any_match(dossier.query_positive_patterns, combined)
        ):
            continue
        sub = classify_subtopic(
            dossier,
            f"{text[:240]} {answer[:160]}".strip(),
            first_date=s_date or None,
            last_date=s_date or None,
        )
        if (
            s_kind == "citizen_question"
            and sub == dossier.default_subtopic
            and "beteiligung_buergerbegehren" in dossier.subtopic_map()
        ):
            sub = "beteiligung_buergerbegehren"
        extra_items[("speech", sid)] = {
            "item_type": "speech",
            "item_id": sid,
            "subtopic": sub,
            "source": "mention",
            "reason": f"speech:{pat}",
        }

    # Manuelle Einzel-Beschluss-Einschlüsse (falls gesetzt)
    for did, ov in dossier.include_decision_ids.items():
        if did not in dossier.exclude_decision_ids:
            extra_items[("decision", int(did))] = {
                "item_type": "decision",
                "item_id": int(did),
                "subtopic": ov.subtopic,
                "source": "manual",
                "reason": ov.reason,
            }

    return DossierScope(
        dossier=dossier,
        matters=selected_matters,
        extra_items=extra_items,
        from_materialized=False,
    )


def build(store: Any, stopp: Any = None) -> dict[str, dict[str, int]]:
    """Alle kuratierten Themenakten neu berechnen und in SQLite speichern.

    Wird am Ende von ``council.matters.build(store)`` automatisch mitgeführt.
    Gibt deterministische Zähler je Themenakte zurück (keine Zeitstempel).
    Bricht ``stopp()`` ab, bleibt der bisherige Stand unverändert stehen.
    """
    if stopp and stopp():
        return {}
    matter_rows: list[tuple[str, int, str, str, str]] = []
    item_rows: list[tuple[str, str, int, str, str, str]] = []
    stats: dict[str, dict[str, int]] = {}
    for key, dossier in THEMENAKTEN.items():
        if stopp and stopp():
            return {}
        scope = compute_dossier(store, dossier)
        for m in scope.matters.values():
            matter_rows.append((
                key, int(m["matter_id"]), str(m["subtopic"]),
                str(m["source"]), str(m["reason"]),
            ))
        n_press = 0
        n_speech = 0
        for it in scope.extra_items.values():
            item_rows.append((
                key, str(it["item_type"]), int(it["item_id"]),
                str(it["subtopic"]), str(it["source"]), str(it["reason"]),
            ))
            if it["item_type"] == "press":
                n_press += 1
            elif it["item_type"] == "speech":
                n_speech += 1
        stats[key] = {
            "matters": len(scope.matters),
            "press": n_press,
            "speech_mentions": n_speech,
        }
    if stopp and stopp():
        return {}
    store.replace_curated_dossiers(matter_rows, item_rows)
    if hasattr(store, "_curated_cache"):
        store._curated_cache.clear()
    db_key = _store_db_key(store)
    if db_key:
        with _PROCESS_CACHE_LOCK:
            for ck in [k for k in _PROCESS_CACHE if k[0] == db_key]:
                _PROCESS_CACHE.pop(ck, None)
    log.info("Kuratierte Themenakten: %s", stats)
    return stats


def load_dossier(store: Any, key: str, *, allow_compute: bool = True) -> DossierScope | None:
    """Lädt die materialisierte Themenakte.

    Sind die Tabellen noch leer (z. B. read-only-Snapshot oder vor dem ersten
    ``matters.build``), berechnet ``allow_compute=True`` den Umfang einmalig
    on-the-fly und cacht ihn prozessweit (nach Datenbankpfad + ``built_at``).
    Im heißen Web-Request-Pfad (``allow_compute=False``) erfolgt dagegen KEIN
    Vollaufbau — es gibt ``None`` zurück und der Standard-Rückfall greift.
    """
    dossier = get_dossier(key)
    if dossier is None:
        return None
    try:
        rows = store.curated_dossier_matters(key)
    except Exception:  # noqa: BLE001 — Tabelle fehlt evtl. in read-only-Snapshot
        rows = []
    if rows:
        try:
            item_rows = store.curated_dossier_items(key)
        except Exception:  # noqa: BLE001
            item_rows = []
        return DossierScope(
            dossier=dossier,
            matters={int(r["matter_id"]): r for r in rows},
            extra_items={(str(r["item_type"]), int(r["item_id"])): r for r in item_rows},
            from_materialized=True,
        )
    if not allow_compute:
        return None
    db_key = _store_db_key(store)
    fp = _db_fingerprint(store, db_key)
    if db_key:
        p_key = (db_key, key)
        with _PROCESS_CACHE_LOCK:
            entry = _PROCESS_CACHE.get(p_key)
            if entry is not None and entry[0] == fp:
                return entry[1]
        scope = compute_dossier(store, dossier)
        with _PROCESS_CACHE_LOCK:
            _PROCESS_CACHE[p_key] = (fp, scope)
        return scope
    cache_dict: dict[str, tuple[tuple[object, ...], DossierScope]] | None = getattr(
        store, "_curated_cache", None
    )
    if cache_dict is None:
        try:
            cache_dict = {}
            store._curated_cache = cache_dict
        except Exception:  # noqa: BLE001
            cache_dict = None
    if cache_dict is not None:
        entry = cache_dict.get(key)
        if entry is not None and entry[0] == fp:
            return entry[1]
    scope = compute_dossier(store, dossier)
    if cache_dict is not None:
        cache_dict[key] = (fp, scope)
    return scope


def _has_materialized_dossiers(store: Any) -> bool:
    if hasattr(store, "has_curated_dossiers"):
        return bool(store.has_curated_dossiers())
    try:
        return any(bool(store.curated_dossier_matters(k)) for k in THEMENAKTEN)
    except Exception:  # noqa: BLE001
        return False


def _foreign_dossier_scope(
    store: Any,
    start_matters: set[int],
    question: str = "",
    *,
    akte_matters: set[int] | None = None,
    allow_compute: bool = True,
) -> tuple[set[int], set[tuple[str, int]], set[int]]:
    """Sammelt fremde Grundakten, Akten-Items und Presse-IDs kuratierter
    Themenakten für den Rückfallweg.

    Fast-Path bei materialisierten Tabellen: Wenn keine der Akten-Grundakten
    zu einer kuratierten Themenakte gehört und ``question`` keine Themenakte
    explizit ausschließt, genügt ein einziger indizierter Lookup ohne
    ``load_dossier()``. Bei ``allow_compute=False`` ohne Materialisierung
    passiert nichts (kein Vollaufbau im Request).
    """
    from council import matters

    materialized = _has_materialized_dossiers(store)
    if not materialized and not allow_compute:
        return set(), set(), set()

    if materialized:
        check_mids = list((akte_matters or set()) | set(start_matters))
        hit_map = store.curated_dossiers_of_matters(check_mids) if check_mids else {}
        relevant_keys = [
            key for key, dossier in THEMENAKTEN.items()
            if key in hit_map or (question and is_excluded_query(dossier, question))
        ]
        if not relevant_keys:
            # Keine Überschneidung mit kuratierten Themenakten und keine
            # Negativ-Abgrenzung — eigenständige Titeltreffer (z. B. p=250 bei
            # „Förderung Klärschlammbeckensanierung“) bleiben unberührt.
            return set(), set(), set()
    else:
        relevant_keys = list(THEMENAKTEN)

    foreign_matters: set[int] = set()
    foreign_items: set[tuple[str, int]] = set()
    foreign_press: set[int] = set()
    for key in relevant_keys:
        scope = load_dossier(store, key, allow_compute=allow_compute)
        if scope is None or not scope.matters:
            continue
        explicit_neg = bool(question and is_excluded_query(scope.dossier, question))
        owned = set(scope.matters) if explicit_neg else (set(scope.matters) - set(start_matters))
        if akte_matters is not None and not explicit_neg:
            owned_in_akte = owned & akte_matters
        else:
            owned_in_akte = owned
        if owned_in_akte:
            foreign_matters |= owned_in_akte
            for item_type, item_id in store.items_of_matters(sorted(owned_in_akte)):
                if item_type in matters.ART:
                    foreign_items.add((matters.ART[item_type], int(item_id)))
        # Zusatz-Einträge und Presse nur dann abschirmen, wenn die Frage die
        # Themenakte explizit ausschließt ODER `akte` tatsächlich fremde
        # Grundakten dieser Themenakte (z. B. über einen Straßenslug) zog.
        if explicit_neg or owned_in_akte:
            for (item_type, item_id) in scope.extra_items:
                if item_type in matters.ART:
                    foreign_items.add((matters.ART[item_type], int(item_id)))
                if item_type == "press":
                    foreign_press.add(int(item_id))
    return foreign_matters, foreign_items, foreign_press


def shield_fallback_akte(
    store: Any,
    akte: dict[str, Any],
    start_matters: set[int],
    question: str = "",
    *,
    allow_compute: bool = True,
) -> tuple[dict[str, Any], set[int]]:
    """Schirmt den Standard-Rückfall (``matters.akte_von``) in einem einzigen
    Durchgang gegen fremde kuratierte Themenakten ab und liefert
    ``(bereinigte_akte, abzuschirmende_presse_ids)``."""
    akte_matters: set[int] = {int(m) for m in (akte.get("matters") or ())}
    foreign_matters, foreign_items, foreign_press = _foreign_dossier_scope(
        store, start_matters, question=question,
        akte_matters=akte_matters, allow_compute=allow_compute,
    )
    if not foreign_matters and not foreign_items:
        return akte, foreign_press
    cleaned = {
        **akte,
        "matters": akte_matters - foreign_matters,
        "items": set(akte.get("items") or ()) - foreign_items,
    }
    return cleaned, foreign_press


def exclude_foreign_dossier_items(
    store: Any,
    akte: dict[str, Any],
    start_matters: set[int],
    question: str = "",
    *,
    allow_compute: bool = True,
) -> dict[str, Any]:
    """Schirmt den Standard-Rückfall (``matters.akte_von``) gegen fremde
    kuratierte Themenakten ab."""
    cleaned, _ = shield_fallback_akte(
        store, akte, start_matters, question=question, allow_compute=allow_compute,
    )
    return cleaned


def foreign_dossier_press_ids(
    store: Any,
    start_matters: set[int],
    question: str = "",
    *,
    akte_matters: set[int] | None = None,
    allow_compute: bool = True,
) -> set[int]:
    """Presse-IDs fremder kuratierter Themenakten, die im Rückfallweg nicht
    über generische Titel-Treffer eingespielt werden sollen."""
    _, _, foreign_press = _foreign_dossier_scope(
        store, start_matters, question=question,
        akte_matters=akte_matters, allow_compute=allow_compute,
    )
    return foreign_press


# --------------------------------------------------------------------------- #
# Erkennung: Wann greift eine kuratierte Themenakte?
# --------------------------------------------------------------------------- #

def match_dossier(
    store: Any,
    question: str,
    decision_ids: list[int] | tuple[int, ...] = (),
    *,
    for_kern: bool = False,
    allow_compute: bool = True,
    dossier_key: str | None = None,
) -> tuple[DossierScope, list[str]] | None:
    """Prüft, ob Frage und/oder Suchtreffer eine kuratierte Themenakte treffen.

    Wenn ``dossier_key`` fest vorgegeben ist (z. B. von einer kuratierten
    Themenseite), greift diese Themenakte auch bei neutralen Fragen ohne
    Projektbegriff — außer die Frage trifft ``is_excluded_query``
    (Marschwegstadion, LzO …) oder die Akte ist bei ``allow_compute=False``
    nicht materialisiert.

    Regeln:
    1. Harte Negativ-Abgrenzung der Frage (``is_excluded_query``) blockiert
       immer — z. B. Marschwegstadion, LzO, Straßenumbenennungen, Stadionsingen.
    2. Fast-Path bei materialisierten Tabellen: Zuerst indizierter Lookup
       ``curated_dossiers_of_matters(entry_mids)``; ``load_dossier()`` wird nur
       bei Treffer oder eindeutigem Frage-Muster (``query_positive_patterns``)
       aufgerufen. Bei ``allow_compute=False`` ohne Materialisierung sofort
       ``None`` (kein Vollaufbau im Request).
    3. Enge Aktivierung gegen Themen-Hijacking:
       - ``query_positive_patterns`` (eindeutiger Projektbezug in der Frage),
         bei ``for_kern=True`` nur wenn mindestens ein zitierter Beschluss in
         der Akte liegt und mindestens die Hälfte der zitierten Grundakten
         dazugehört;
       - ODER projektspezifischer Hinweis (``query_hint_patterns``) plus
         Treffer auf Rang 1 bzw. mindestens zwei Treffer (bei ``for_kern=True``:
         strikte Mehrheit der zitierten Grundakten);
       - ODER (ohne Hinweis in der Frage) Rang 1 in der Akte UND mindestens
         zwei Treffer UND Mehrheit der Einstiegs-Grundakten in der Akte.
    """
    if dossier_key:
        dossier = get_dossier(dossier_key)
        if dossier is None or is_excluded_query(dossier, question):
            return None
        scope = load_dossier(store, dossier.key, allow_compute=allow_compute)
        if scope is None or not scope.matters:
            return None
        return scope, match_subtopics(dossier, question)

    materialized = _has_materialized_dossiers(store)
    if not materialized and not allow_compute:
        return None

    ids = [int(i) for i in decision_ids if i]
    entry_mids = store.matters_of_decisions(ids) if ids else set()
    first_mids = store.matters_of_decisions([ids[0]]) if ids else set()
    hit_map = (
        store.curated_dossiers_of_matters(list(entry_mids))
        if materialized and entry_mids
        else {}
    )

    for key, dossier in THEMENAKTEN.items():
        if is_excluded_query(dossier, question):
            continue
        strong_q = _any_match(dossier.query_positive_patterns, question) is not None
        hint_q = _any_match(dossier.query_hint_patterns, question) is not None
        if materialized and not strong_q and key not in hit_map:
            continue
        if materialized:
            hits = hit_map.get(key, set())
            first_hit = bool(first_mids & hits)
        else:
            scope_pre = load_dossier(store, key, allow_compute=allow_compute)
            if scope_pre is None or not scope_pre.matters:
                continue
            dossier_mids = set(scope_pre.matters)
            hits = entry_mids & dossier_mids
            first_hit = bool(first_mids & dossier_mids)

        n_entry = len(entry_mids)
        if for_kern:
            matched = bool(hits) and (
                (strong_q and len(hits) * 2 >= n_entry)
                or (hint_q and len(hits) * 2 > n_entry)
                or (first_hit and len(hits) >= 2 and len(hits) * 2 > n_entry)
            )
        else:
            matched = (
                strong_q
                or (hint_q and (first_hit or len(hits) >= 2))
                or (first_hit and len(hits) >= 2 and n_entry > 0 and len(hits) * 2 >= n_entry)
            )
        if not matched:
            continue
        scope = load_dossier(store, key, allow_compute=allow_compute)
        if scope is None or not scope.matters:
            continue
        return scope, match_subtopics(dossier, question)
    return None


def filter_foreign_context(
    dossier_key: str,
    question: str,
    *,
    press: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
    decisions: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
    speeches: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
    keep_decision_ids: set[int] | frozenset[int] = frozenset(),
    keep_press_ids: set[int] | frozenset[int] = frozenset(),
    keep_speech_ids: set[int] | frozenset[int] = frozenset(),
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Bereinigt vorab geladene Suchkanäle (Presse, Beschlüsse, Debatten) gegen
    die harten Ausschlüsse einer aktiven kuratierten Themenakte.

    Verhindert, dass über generische Titel- oder FTS-Treffer (z. B.
    ``qa.press_title_ids``) ausgeschlossene Namensvettern wie Stadionsingen
    oder DFB-Pokalspiele im Marschwegstadion im Prompt und in den Quellen
    verbleiben. Bei Vergleichsfragen (die ein Negativ-Muster ausdrücklich
    mitfragen, z. B. „Neubau statt Marschwegstadion“) werden nur Treffer
    entfernt, deren Ausschlusswort nicht selbst in der Frage vorkommt.
    """
    dossier = get_dossier(dossier_key)
    if dossier is None:
        return list(press), list(decisions), list(speeches)
    q_low = (question or "").lower()

    def _keep_by_pattern(patterns: tuple[str, ...], text: str) -> bool:
        hit = _any_match(patterns, text)
        if not hit:
            return True
        return hit.lower() in q_low

    out_press = [
        p for p in press
        if int(p["id"]) in keep_press_ids
        or (
            int(p["id"]) not in dossier.exclude_press_ids
            and _keep_by_pattern(dossier.exclude_press_patterns, str(p.get("title") or ""))
        )
    ]

    def _is_excluded_dec_key(d: dict[str, Any]) -> bool:
        nr = str(d.get("template_number") or "").strip()
        if nr and f"v:{nr}" in dossier.exclude_matter_keys:
            return True
        t_norm = " ".join(str(d.get("title") or "").lower().split())
        if t_norm and f"t:{t_norm}" in dossier.exclude_matter_keys:
            return True
        return False

    out_dec = [
        d for d in decisions
        if int(d["id"]) in keep_decision_ids
        or (
            int(d["id"]) not in dossier.exclude_decision_ids
            and not _is_excluded_dec_key(d)
            and _keep_by_pattern(dossier.exclude_matter_patterns, str(d.get("title") or ""))
        )
    ]

    out_sp = [
        w for w in speeches
        if int(w["id"]) in keep_speech_ids
        or (
            int(w["id"]) not in dossier.exclude_speech_ids
            and _keep_by_pattern(
                dossier.exclude_speech_patterns,
                f"{w.get('text') or ''} {w.get('answer') or ''}",
            )
        )
    ]

    return out_press, out_dec, out_sp


# --------------------------------------------------------------------------- #
# Gezielte Auswahl für große Akten in „Frag den Rat“
# --------------------------------------------------------------------------- #

def _is_routine_decision(dossier: Themenakte, subtopic: str, decision: dict[str, Any]) -> bool:
    st = dossier.subtopic_map().get(subtopic)
    if st and st.is_routine:
        return True
    return bool(_ROUTINE_TITEL_RE.search(str(decision.get("title") or "")))


def _is_milestone(dossier: Themenakte, matter_meta: dict[str, Any], decision: dict[str, Any]) -> bool:
    if str(matter_meta.get("key") or "") in dossier.key_matter_keys:
        return True
    subtopic = str(matter_meta.get("subtopic") or "")
    if subtopic == "vorgeschichte":
        return False
    if _is_routine_decision(dossier, subtopic, decision):
        return False
    return (
        str(decision.get("committee") or "") == "Rat"
        and str(decision.get("outcome") or "") in ("accepted", "rejected")
    )


def _primary_decision(decs: list[dict[str, Any]]) -> dict[str, Any]:
    """Der führende Beschluss einer Grundakte: Rat vor Ausschuss, echte
    Abstimmung vor Kenntnisnahme, dann jüngstes Datum."""
    return max(
        decs,
        key=lambda d: (
            str(d.get("committee") or "") == "Rat",
            str(d.get("outcome") or "") in ("accepted", "rejected"),
            str(d.get("session_date") or "")[:10],
            int(d["id"]),
        ),
    )


def _collect_scope_ids(
    store: Any,
    scope: DossierScope,
) -> tuple[dict[int, int], set[int], dict[int, str], set[int], dict[int, int], set[int]]:
    """Sammelt alle IDs aus den Grundakten + Zusatz-Einträgen der Akte.

    Rückgabe:
    ``(dec_to_mid, extra_dec_ids, speech_subtopic, press_ids, delib_to_mid, matters_with_dec)``
    """
    mids = sorted(scope.matters)
    dec_to_mid: dict[int, int] = {}
    speech_subtopic: dict[int, str] = {}
    delib_to_mid: dict[int, int] = {}
    matters_with_dec: set[int] = set()

    for mid, item_type, item_id in store.items_of_matters_with_mid(mids):
        mid = int(mid)
        item_id = int(item_id)
        sub = str(scope.matters[mid]["subtopic"])
        if item_type == "decision":
            if item_id not in scope.dossier.exclude_decision_ids:
                dec_to_mid[item_id] = mid
                matters_with_dec.add(mid)
        elif item_type == "speech":
            if item_id not in scope.dossier.exclude_speech_ids:
                speech_subtopic[item_id] = sub
        elif item_type == "deliberation":
            delib_to_mid[item_id] = mid

    extra_dec_ids: set[int] = set()
    press_ids: set[int] = set()
    for (item_type, item_id), meta in scope.extra_items.items():
        if item_type == "press":
            if item_id not in scope.dossier.exclude_press_ids:
                press_ids.add(item_id)
        elif item_type == "speech":
            if item_id not in scope.dossier.exclude_speech_ids:
                speech_subtopic.setdefault(item_id, str(meta["subtopic"]))
        elif item_type == "decision":
            if item_id not in scope.dossier.exclude_decision_ids:
                extra_dec_ids.add(item_id)

    return dec_to_mid, extra_dec_ids, speech_subtopic, press_ids, delib_to_mid, matters_with_dec


def _select_decisions_budgeted(
    dossier: Themenakte,
    scope: DossierScope,
    all_decisions: list[dict[str, Any]],
    dec_to_mid: dict[int, int],
    matched_subtopics: list[str],
    entry_ids: set[int],
    max_decisions: int,
) -> list[dict[str, Any]]:
    """Wählt aus einer großen Akte gezielt die wichtigsten Beschlüsse aus:

    1. Je Grundakte zunächst nur die führende Station (Rat vor Ausschuss),
       damit Vorberatungen und Doppelungen keine Plätze verdrängen.
    2. Teilthemen-Treffer der Frage zuerst (bei engem Teilthema auch Routine).
    3. Strukturelle Meilensteine (``key_matter_keys`` + nicht-routine
       Ratsbeschlüsse) — sichert Grundsatzbeschluss, B-Plan 831, Vergabe,
       Bürgschaft, Notifizierung usw.
    4. Jüngste nicht-routine Beschlüsse.
    5. Routine-Beschlüsse (Sachstandsberichte, Jahresabschlüsse,
       Wirtschaftspläne) hart gedeckelt (max. 2), sofern nicht gefragt.
    """
    if not all_decisions:
        return []

    by_matter: dict[int, list[dict[str, Any]]] = defaultdict(list)
    singles: list[dict[str, Any]] = []
    for d in all_decisions:
        mid = dec_to_mid.get(int(d["id"]))
        if mid is not None and mid in scope.matters:
            by_matter[mid].append(d)
        else:
            singles.append(d)

    # Je Grundakte die führende Station bestimmen.
    primaries: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for mid, decs in by_matter.items():
        primaries.append((scope.matters[mid], _primary_decision(decs)))
    for d in singles:
        sub = classify_subtopic(dossier, str(d.get("title") or ""))
        primaries.append(({"matter_id": None, "key": f"d:{d['id']}", "subtopic": sub}, d))

    matched_set = set(matched_subtopics)
    routine_requested = (
        "sachstandsberichte" in matched_set
        or "gesellschaft_haushalt" in matched_set
        or bool(_ROUTINE_TITEL_RE.search(" ".join(matched_subtopics)))
    )
    vorgeschichte_requested = "vorgeschichte" in matched_set

    chosen: list[dict[str, Any]] = []
    seen: set[int] = set()

    def add(d: dict[str, Any]) -> bool:
        did = int(d["id"])
        if did in seen or len(chosen) >= max_decisions:
            return False
        seen.add(did)
        chosen.append(d)
        return True

    def rank_key(pair: tuple[dict[str, Any], dict[str, Any]]) -> tuple:
        meta, d = pair
        sub = str(meta["subtopic"])
        routine = _is_routine_decision(dossier, sub, d)
        milestone = _is_milestone(dossier, meta, d)
        return (
            not routine,
            milestone,
            str(d.get("session_date") or "")[:10],
            int(d["id"]),
        )

    # Tier 1: Gefragte Teilthemen (spezifische Teilthemen bis zu 8 Plätze, das
    # breite Standard-Teilthema bis zu 6, damit zentrale Meilensteine aus
    # anderen Teilthemen wie B-Plan 831, Notifizierung und Bürgschaft immer
    # Platz behalten).
    if matched_set:
        only_default = matched_set == {dossier.default_subtopic}
        sub_cap = min(max_decisions, 6 if only_default else (8 if len(matched_set) == 1 else 7))
        sub_pool = [p for p in primaries if p[0]["subtopic"] in matched_set]
        sub_pool.sort(key=rank_key, reverse=True)
        for meta, d in sub_pool:
            if len(chosen) >= sub_cap:
                break
            if not routine_requested and _is_routine_decision(dossier, str(meta["subtopic"]), d):
                continue
            add(d)

    # Tier 2: Zentrale Meilensteine (sichert Kernbeschlüsse über die Jahre).
    milestones = [
        p for p in primaries
        if _is_milestone(dossier, p[0], p[1])
        and (vorgeschichte_requested or p[0]["subtopic"] != "vorgeschichte")
    ]
    milestones.sort(
        key=lambda p: (
            str(p[0].get("key") or "") in dossier.key_matter_keys,
            str(p[1].get("session_date") or "")[:10],
            int(p[1]["id"]),
        ),
        reverse=True,
    )
    for _meta, d in milestones:
        add(d)

    # Tier 3: Einstiegs-Treffer aus der Suche, sofern in der Akte (nicht Routine).
    if entry_ids:
        entry_pool = [
            p for p in primaries
            if int(p[1]["id"]) in entry_ids
            and not _is_routine_decision(dossier, str(p[0]["subtopic"]), p[1])
        ]
        entry_pool.sort(key=rank_key, reverse=True)
        for _meta, d in entry_pool:
            add(d)

    # Tier 4: Übrige nicht-routine Beschlüsse, neueste zuerst (Vorgeschichte nur
    # wenn gefragt oder danach noch Platz).
    rest_non_routine = [
        p for p in primaries
        if not _is_routine_decision(dossier, str(p[0]["subtopic"]), p[1])
        and (vorgeschichte_requested or p[0]["subtopic"] != "vorgeschichte")
    ]
    rest_non_routine.sort(key=rank_key, reverse=True)
    for _meta, d in rest_non_routine:
        add(d)

    # Tier 5: Routine-Beschlüsse streng gedeckelt (max. 2 ohne explizite Nachfrage).
    routine_pool = [
        p for p in primaries
        if _is_routine_decision(dossier, str(p[0]["subtopic"]), p[1])
    ]
    routine_pool.sort(
        key=lambda p: (str(p[1].get("session_date") or "")[:10], int(p[1]["id"])),
        reverse=True,
    )
    routine_limit = max_decisions if routine_requested else 2
    added_routine = 0
    for _meta, d in routine_pool:
        if added_routine >= routine_limit:
            break
        if add(d):
            added_routine += 1

    # Innerhalb der ausgewählten Menge neueste zuerst (wie akte_suche.material).
    chosen.sort(key=lambda d: (str(d.get("session_date") or ""), int(d["id"])), reverse=True)
    return chosen


def _select_press_budgeted(
    scope: DossierScope,
    press_rows: list[dict[str, Any]],
    matched_subtopics: list[str],
    max_press: int,
) -> list[dict[str, Any]]:
    """Wählt Pressemitteilungen aus der kuratierten Akte: Teilthema zuerst,
    dann neueste zuerst."""
    if not press_rows:
        return []
    press_rows = sorted(
        press_rows,
        key=lambda p: (str(p.get("date") or ""), int(p["id"])),
        reverse=True,
    )
    matched_set = set(matched_subtopics)
    chosen: list[dict[str, Any]] = []
    seen: set[int] = set()
    if matched_set:
        sub_cap = min(max_press, 4)
        for p in press_rows:
            if len(chosen) >= sub_cap:
                break
            meta = scope.extra_items.get(("press", int(p["id"])))
            if meta and meta["subtopic"] in matched_set:
                seen.add(int(p["id"]))
                chosen.append(p)
    for p in press_rows:
        if len(chosen) >= max_press:
            break
        if int(p["id"]) not in seen:
            seen.add(int(p["id"]))
            chosen.append(p)
    chosen.sort(key=lambda p: (str(p.get("date") or ""), int(p["id"])), reverse=True)
    return chosen


_FALTEN = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
# Satzgrenze ohne deutsche Abkürzungen/Ordnungszahlen („68 Mio. Euro“, „Nr. 831“, „1. Juni“).
_SENTENCE_SPLIT_RE = re.compile(
    r"(?<!\bMio)(?<!\bMrd)(?<!\bNr)(?<!\bDr)(?<!\bSt)(?<!\brd)(?<!\bca)"
    r"(?<!\bz)(?<!\bB)(?<!\bAbs)(?<!\bArt)(?<!\bS)(?<!\d)"
    r"(?<=[.!?])\s+(?=[A-ZÄÖÜ0-9„\"(])"
)
_EINWOHNER_FRAGE_RE = re.compile(r"(?i)einwohnerfrage|fragestunde|einwohner|anfrage")
_FRAGE_KOPF_RE = re.compile(
    r"(?i)^(?:(?:antwort\s+(?:zu\s+)?)?frage\s+\d+\s*[:.]|zu\s+\d+\s*[:.)]|\d+\.\s+[A-ZÄÖÜ])"
)
_INLINE_FRAGE_SPLIT_RE = re.compile(
    r"(?i)(?<!\bzu)\s+(?=(?:antwort\s+zu\s+)?frage\s+\d+\s*[:.])"
)
_GELD_FRAGE_RE = re.compile(
    r"(?i)kosten|haushalt|finanz|beihilfe|b(?:ü|ue)rgschaft|zuschuss|betrag|budget|geld|euro|mio|fehlbetrag|miete"
)
_GELD_BETRAG_RE = re.compile(r"(?i)\b\d[\d.,]*\s*(?:mio\.?|millionen|mrd\.?|euro|€|prozent|%)\b")
_ALLGEMEIN_QUERY_WOERTER = frozenset("""
    stadion stadionneubau stadionbau oldenburg oldenburger stadt maastrichter
    strasse straße neues neue neuen neuer projekt vorhaben beschluss beschluesse
    aktuell aktuelle aktuellen stand gibt wurde wurden waren habe haben sind wird
    werden welche welcher welches wann warum wieso wieviel hoch hoehe
""".split())


def _query_terms(question: str) -> list[tuple[str, str, float]]:
    """Extrahiert gewichtete Suchstämme ``(stamm, umlaut_mehrzahl, gewicht)``
    aus einer Frage für deterministische Text- und Beitragsauswahl."""
    from council import qa

    raw_words = qa.extract_keywords(question or "")
    out: list[tuple[str, str, float]] = []
    seen: set[str] = set()
    for w in raw_words:
        wl = w.lower().strip()
        if len(wl) < 4 and not re.fullmatch(r"\d{3,4}|ovg|vfb|fnp|eu", wl):
            continue
        f = wl.translate(_FALTEN)
        if f in seen:
            continue
        seen.add(f)
        stamm = f[:-1] if len(f) > 5 and f.endswith("n") else f
        uml = qa._umlaut_mehrzahl(stamm) if len(stamm) >= 4 else ""
        # Spezifische Fragewörter zählen deutlich stärker als das generische
        # Dossier-Wort (z. B. „Normenkontrolle“, „Fehlbetrag“, „Mietgarantie“).
        weight = 0.35 if f in _ALLGEMEIN_QUERY_WOERTER else 1.5
        out.append((stamm, uml, weight))
    return out


def _cut_clean(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit]
    # Bevorzugt an Satzende im letzten Viertel trennen, sonst an Wortgrenze.
    for sep in (". ", "! ", "? "):
        pos = cut.rfind(sep)
        if pos >= int(limit * 0.65):
            return cut[: pos + 1].rstrip()
    pos = cut.rfind(" ")
    if pos >= int(limit * 0.7):
        return cut[:pos].rstrip()
    return cut.rstrip()


def _split_chunks(text: str) -> list[str]:
    """Zerlegt einen Text absatzbewusst in handliche, satzsaubere Blöcke
    (ohne deutsche Abkürzungen wie „68 Mio. Euro“ zu zerschneiden).

    Kurze alleinstehende Abschnitts-Köpfe („Antwort zu Frage 5:“) werden direkt
    mit dem nachfolgenden Antwort-Absatz verbunden, damit Überschrift und Inhalt
    zusammenbleiben.
    """
    normalized = _INLINE_FRAGE_SPLIT_RE.sub("\n", text)
    raw_paras = [" ".join(p.split()) for p in re.split(r"\n+", normalized)]
    raw_paras = [p for p in raw_paras if p]
    merged_paras: list[str] = []
    i = 0
    while i < len(raw_paras):
        p = raw_paras[i]
        if len(p) <= 45 and _FRAGE_KOPF_RE.search(p) and i + 1 < len(raw_paras):
            merged_paras.append(f"{p} {raw_paras[i + 1]}")
            i += 2
        else:
            merged_paras.append(p)
            i += 1

    chunks: list[str] = []
    for para in merged_paras:
        if len(para) < 12:
            continue
        if len(para) <= 520:
            chunks.append(para)
            continue
        buf = ""
        for sent in _SENTENCE_SPLIT_RE.split(para):
            sent = sent.strip()
            if not sent:
                continue
            if buf and len(buf) + 1 + len(sent) > 460:
                chunks.append(buf)
                buf = sent
            else:
                buf = f"{buf} {sent}".strip() if buf else sent
        if buf:
            if len(buf) <= 560:
                chunks.append(buf)
            else:
                for start in range(0, len(buf), 440):
                    part = buf[start : start + 460].strip()
                    if len(part) >= 20:
                        chunks.append(part)
    return chunks


def focused_excerpt(
    text: str,
    question: str,
    *,
    lead_chars: int = 650,
    match_chars: int = 650,
    max_chunks: int = 6,
) -> str:
    """Kombiniert den Textanfang (``lead_chars``) mit den fragerelevantesten
    Passagen aus dem abgeschnittenen Rest (``match_chars``).

    Allgemeine Lösung gegen Informationsverlust bei langen Vorlagen (z. B.
    mehrseitige Fragen-/Antwort-Berichte) und langen Pressemitteilungen:
    - Kurze Texte bleiben unverändert.
    - Absatzgrenzen bleiben für die Segmentierung erhalten; deutsche
      Abkürzungen („68 Mio. Euro“, „Nr. 831“) werden nicht zerschnitten.
    - Bei breiten Übersichts-/Standfragen ohne spezifische Treffer im Resttext
      wird das verbleibende Budget mit dem Einstieg strukturierter Abschnitte
      (z. B. „Frage 2: …“, „Frage 3: …“) oder der Fortsetzung des Textanfangs
      gefüllt, statt das Budget ungenutzt abzuschneiden.
    """
    lines = [" ".join(ln.split()) for ln in (text or "").splitlines()]
    clean_para = "\n".join(ln for ln in lines if ln)
    clean_flat = " ".join(clean_para.split())
    if not clean_flat:
        return ""
    if len(clean_flat) <= lead_chars:
        return clean_flat
    lead = _cut_clean(clean_flat, lead_chars)
    if match_chars <= 0:
        return lead

    # Resttext absatzbewusst ab dem Ende von `lead` ermitteln.
    # Suche die Position des letzten Lead-Wortes in `clean_para`.
    pos = 0
    seen_chars = 0
    for idx_ch, ch in enumerate(clean_para):
        if ch == "\n":
            seen_chars += 1
        else:
            seen_chars += 1
        if seen_chars >= len(lead):
            pos = idx_ch + 1
            break
    tail_para = clean_para[pos:].strip()
    if not tail_para:
        return lead

    chunks = _split_chunks(tail_para)
    if not chunks:
        return lead

    terms = _query_terms(question)
    money_query = bool(_GELD_FRAGE_RE.search(question or ""))
    _q_block_re = re.compile(r"(?i)^frage\s+\d+\s*[:.]")
    _ans_block_re = re.compile(r"(?i)^antwort\s+(?:zu\s+)?frage\s+\d+\s*[:.]")

    scored: list[tuple[float, int]] = []
    if terms or money_query:
        for idx, ch in enumerate(chunks):
            f = ch.lower().translate(_FALTEN)
            score = 0.0
            specific_hits = 0
            for stamm, uml, weight in terms:
                if stamm in f or (uml and uml in f):
                    score += weight
                    if weight >= 1.0:
                        specific_hits += 1
            if money_query and _GELD_BETRAG_RE.search(ch):
                # Bei Kosten-/Haushaltsfragen bezifferte Passagen des Resttexts
                # (z. B. Fehlbetrag, Mittelabfluss, Zahlungsplan) einbeziehen.
                score += 1.05
                specific_hits += 1
            if score > 0 and (specific_hits > 0 or score >= 0.7):
                if re.search(r"\d", ch):
                    score += 0.35
                # Antwort-Abschnitte klar vor bloßen Frage-Wiederholungen der
                # Antragsteller priorisieren.
                if _q_block_re.match(ch):
                    score *= 0.35
                elif _ans_block_re.match(ch):
                    score += 0.45
                scored.append((score, idx))

    # Strukturierte Antwort-Abschnitte („Antwort zu Frage N:“) im Resttext
    # bestimmen, damit keine späte Antwort komplett verdrängt wird.
    ans_starts = [i for i, ch in enumerate(chunks) if _ans_block_re.match(ch)]

    # 1. Nach Relevanz (Score) innerhalb des Budgets auswählen — NICHT zuerst in
    #    Dokumentreihenfolge kürzen, sonst schneiden frühe Abschnitte späte
    #    hochgewichtete Antworten weg.
    selected: dict[int, str] = {}
    used = 0
    if ans_starts:
        # Für strukturierte Berichte mindestens eine kompakte Schicht pro
        # Antwort-Abschnitt reservieren, wenn Budget vorhanden ist.
        score_budget = int(match_chars * 0.70) if scored else 0
    else:
        score_budget = match_chars

    if scored:
        scored.sort(key=lambda t: (-t[0], t[1]))
        for _sc, idx in scored:
            if len(selected) >= max_chunks:
                break
            if idx in selected:
                continue
            ch = chunks[idx]
            add_len = len(ch) + (3 if selected else 0)
            if used + add_len > score_budget:
                continue
            selected[idx] = ch
            used += add_len

    # 2. Verbleibendes Budget gleichmäßig auf noch nicht vertretene Antwort-
    #    Abschnitte verteilen (inkl. der zugehörigen Fortsetzungs-Chunks),
    #    danach ggf. weitere hoch bewertete Treffer nachziehen.
    if ans_starts and used < match_chars - 140:
        # Welche Antwort-Abschnitte haben bereits mindestens einen Chunk in `selected`?
        covered_secs: set[int] = set()
        for idx_pos, si in enumerate(ans_starts):
            next_si = ans_starts[idx_pos + 1] if idx_pos + 1 < len(ans_starts) else len(chunks)
            if any(si <= k < next_si for k in selected):
                covered_secs.add(si)
        unpicked_secs = [si for si in ans_starts if si not in covered_secs]
        if unpicked_secs:
            rem_budget = match_chars - used
            per_sec = max(220, rem_budget // len(unpicked_secs))
            for si in unpicked_secs:
                pos_s = ans_starts.index(si)
                next_si = ans_starts[pos_s + 1] if pos_s + 1 < len(ans_starts) else len(chunks)
                # Nur Antwort-Chunks dieses Abschnitts (ohne nachfolgenden Frage-Kopf).
                sec_chunks = [
                    chunks[k] for k in range(si, min(next_si, si + 4))
                    if not _q_block_re.match(chunks[k])
                ]
                if not sec_chunks:
                    continue
                snip = _cut_clean(" ".join(sec_chunks), per_sec)
                add_len = len(snip) + (3 if selected else 0)
                if used + add_len <= match_chars:
                    selected[si] = snip
                    used += add_len

    # 3. Noch übriges Budget mit den nächsten hoch bewerteten Chunks füllen
    #    (erst Antwort-/Fließtext-Chunks, dann ggf. Frage-Chunks).
    if scored and used < match_chars - 140:
        for _sc, idx in scored:
            if idx in selected or len(selected) >= max_chunks + 4:
                continue
            ch = chunks[idx]
            add_len = len(ch) + (3 if selected else 0)
            if used + add_len <= match_chars:
                selected[idx] = ch
                used += add_len
            elif match_chars - used - (3 if selected else 0) >= 160 and not _q_block_re.match(ch):
                rem = match_chars - used - (3 if selected else 0)
                selected[idx] = _cut_clean(ch, rem) + "…"
                used = match_chars
                break

    if not selected:
        if not ans_starts:
            return _cut_clean(clean_flat, lead_chars + match_chars)
        return lead

    # Erst zum Schluss in Dokumentreihenfolge ausgeben.
    parts = [selected[i] for i in sorted(selected)]
    return f"{lead} […] " + " … ".join(parts)


def _select_speeches_budgeted(
    store: Any,
    question: str,
    beitraege: list[dict[str, Any]],
    speech_subtopic: dict[int, str],
    matched_subtopics: list[str],
    selected_decisions: list[dict[str, Any]],
    max_speeches: int,
    max_admin_speeches: int,
    *,
    newest_decision_date: str = "",
) -> list[dict[str, Any]]:
    """Wählt Wortbeiträge aus einer großen Akte aus:

    1. **Nach-Beschluss-Beiträge** (Sitzungen nach dem letzten protokollierten
       Beschluss der Akte, z. B. aktuelle Einwohnerfragen und
       Verwaltungsantworten) erhalten ein festes Kontingent, damit späte
       Entwicklungen nicht von älteren Großdebatten verdrängt werden.
    2. **Fragebezogene Beiträge** — mit Embeddings über Vektor-Nähe + Frische
       + Teilthema- und Stichwort-Bonus; ohne Embeddings über lexikalische
       Relevanz + Teilthema + Frische mit Deckel je TOP (max. 8), damit eine
       einzelne 200-Beiträge-Debatte nicht alle Plätze belegt.
    3. **Jüngste Aussagen der Verwaltung** (inkl. beantworteter
       Einwohnerfragen) werden immer zusätzlich gesichert.
    """
    from council import akte_suche

    if not beitraege:
        return []
    matched_set = set(matched_subtopics)
    vorgeschichte_requested = "vorgeschichte" in matched_set
    citizen_requested = bool(_EINWOHNER_FRAGE_RE.search(question or ""))
    terms = _query_terms(question)

    def lex_score(w: dict[str, Any]) -> float:
        blob = f"{w.get('top') or ''} {w.get('text') or ''} {w.get('answer') or ''}".lower().translate(_FALTEN)
        sc = 0.0
        for stamm, uml, weight in terms:
            if stamm in blob or (uml and uml in blob):
                sc += weight
        if citizen_requested and w.get("kind") in ("citizen_question", "inquiry"):
            sc += 1.5
        return sc

    # Ohne Nachfrage nach Vorgeschichte ältere 2014–2018-Debatten nachrangig.
    pool = [
        w for w in beitraege
        if vorgeschichte_requested or speech_subtopic.get(int(w["id"])) != "vorgeschichte"
    ]
    if not pool:
        pool = list(beitraege)
    pool.sort(key=lambda w: (str(w.get("session_date") or ""), int(w["id"])), reverse=True)

    gewaehlt: list[dict[str, Any]] = []
    seen: set[int] = set()

    if len(pool) <= max_speeches:
        gewaehlt = list(pool)
        seen = {int(w["id"]) for w in gewaehlt}
    else:
        # Tier S1: Beiträge nach dem jüngsten protokollierten Beschluss (bis zu 12 Plätze).
        if newest_decision_date:
            post_dec = [
                w for w in pool
                if str(w.get("session_date") or "")[:10] > newest_decision_date
            ]
            post_dec.sort(
                key=lambda w: (
                    lex_score(w),
                    str(w.get("session_date") or "")[:10],
                    int(w["id"]),
                ),
                reverse=True,
            )
            for w in post_dec[: min(12, max_speeches)]:
                gewaehlt.append(w)
                seen.add(int(w["id"]))

        rest_budget = max_speeches - len(gewaehlt)
        rest_pool = [w for w in pool if int(w["id"]) not in seen]

        if rest_budget > 0 and rest_pool:
            vec_picked: list[dict[str, Any]] = []
            try:
                from council import embeddings as emb

                ids, mat = emb._wb_matrix(store)
                zeile = {wid: i for i, wid in enumerate(ids)}
                mit = [w for w in rest_pool if w["id"] in zeile]
                if mit:
                    qv = emb.embed([question])[0]
                    werte = mat[[zeile[w["id"]] for w in mit]] @ qv
                    heute = date.today()
                    scores = [
                        float(werte[i])
                        + akte_suche.frische(mit[i], heute)
                        + (0.08 if speech_subtopic.get(int(mit[i]["id"])) in matched_set else 0.0)
                        + min(0.15, 0.04 * lex_score(mit[i]))
                        for i in range(len(mit))
                    ]
                    rang = sorted(range(len(mit)), key=lambda i: -scores[i])[:rest_budget]
                    vec_picked = [mit[i] for i in rang]
            except Exception:  # noqa: BLE001 — ohne Vektoren deterministischer Rückfall
                vec_picked = []

            if vec_picked:
                for w in vec_picked:
                    gewaehlt.append(w)
                    seen.add(int(w["id"]))
            else:
                heute = date.today()
                sel_sitz_top = {
                    (int(d["ksinr"]), str(d.get("item_number") or ""))
                    for d in selected_decisions
                    if d.get("ksinr") is not None
                }

                def fallback_key(w: dict[str, Any]) -> tuple:
                    ls = lex_score(w)
                    sub_hit = 1.0 if speech_subtopic.get(int(w["id"])) in matched_set else 0.0
                    top_hit = 0.4 if (int(w.get("ksinr") or 0), str(w.get("top") or "")) in sel_sitz_top else 0.0
                    fr = akte_suche.frische(w, heute) * 3.0
                    return (
                        ls + sub_hit + top_hit + fr,
                        str(w.get("session_date") or "")[:10],
                        int(w["id"]),
                    )

                ranked = sorted(rest_pool, key=fallback_key, reverse=True)
                per_top: dict[tuple[int, str], int] = defaultdict(int)
                per_top_cap = 8
                overflow: list[dict[str, Any]] = []
                for w in ranked:
                    if len(gewaehlt) >= max_speeches:
                        break
                    top_key = (int(w.get("ksinr") or 0), str(w.get("top") or ""))
                    if per_top[top_key] >= per_top_cap:
                        overflow.append(w)
                        continue
                    per_top[top_key] += 1
                    gewaehlt.append(w)
                    seen.add(int(w["id"]))
                for w in overflow:
                    if len(gewaehlt) >= max_speeches:
                        break
                    gewaehlt.append(w)
                    seen.add(int(w["id"]))

    # Tier S3: Jüngste Aussagen der Verwaltung (inkl. beantworteter Einwohnerfragen).
    admin_pool = [
        w for w in pool
        if akte_suche._ist_verwaltung(w) or (w.get("answer") or "").strip()
    ]
    admin_pool.sort(
        key=lambda w: (
            str(w.get("session_date") or "")[:10] > newest_decision_date if newest_decision_date else False,
            speech_subtopic.get(int(w["id"])) in matched_set,
            str(w.get("session_date") or "")[:10],
            int(w["id"]),
        ),
        reverse=True,
    )
    verwaltung = admin_pool[:max_admin_speeches]
    return gewaehlt + [w for w in verwaltung if int(w["id"]) not in seen]


def _select_announced(
    store: Any,
    scope: DossierScope,
    delib_to_mid: dict[int, int],
    matters_with_dec: set[int],
    newest_decision_date: str,
    matched_subtopics: list[str],
    max_announced: int,
    *,
    question: str = "",
    attach_excerpts: bool = False,
) -> list[dict[str, Any]]:
    """Angekündigte oder noch unprotokollierte Stationen der Themenakte:
    1. Alle Stationen NACH dem jüngsten protokollierten Beschluss der Akte.
    2. Zusätzlich unprotokollierte Vorlagen ohne Beschluss aus den letzten
       zwölf Monaten (z. B. ``26/0360`` Nutzungsvertrag/Mietgarantie), sofern
       keine Routine-Vorlage oder gezielt gefragt.

    Mit ``attach_excerpts=True`` erhalten offene Vorlagen einen fragebezogenen
    Textauszug (``excerpt``) aus ``council_templates.raw_text``, damit späte
    Antwort-Passagen langer Berichte (z. B. Fragen 2–7 in ``26/0944``) nicht
    durch reine 1-Zeilen-Titel oder Anfangskürzungen verloren gehen."""
    if not delib_to_mid:
        return []
    matched_set = set(matched_subtopics)
    routine_requested = "sachstandsberichte" in matched_set or "gesellschaft_haushalt" in matched_set
    cutoff = (
        date.fromisoformat(newest_decision_date) - timedelta(days=365)
        if len(newest_decision_date) == 10
        else date.today() - timedelta(days=365)
    ).isoformat()

    stationen: list[tuple[bool, dict[str, Any]]] = []
    routine_fallback: list[tuple[bool, dict[str, Any]]] = []
    for st in store.deliberations_by_ids(sorted(delib_to_mid)):
        d_str = str(st.get("date") or "")[:10]
        if not d_str:
            continue
        mid = delib_to_mid.get(int(st["id"]))
        meta = scope.matters.get(mid) if mid is not None else None
        sub = str(meta["subtopic"]) if meta else scope.dossier.default_subtopic
        is_routine = (
            bool(scope.dossier.subtopic_map().get(sub) and scope.dossier.subtopic_map()[sub].is_routine)
            or bool(_ROUTINE_TITEL_RE.search(str(st.get("title") or "")))
        )
        if d_str > newest_decision_date:
            if not is_routine or routine_requested:
                stationen.append((is_routine, st))
            else:
                routine_fallback.append((is_routine, st))
        elif (
            mid is not None
            and mid not in matters_with_dec
            and d_str >= cutoff
            and (not is_routine or routine_requested)
        ):
            st["past_unprotocolled"] = True
            stationen.append((is_routine, st))

    if not stationen and routine_fallback:
        stationen = routine_fallback

    stationen.sort(key=lambda pair: (str(pair[1].get("date") or "")[:10], 1 if pair[0] else 0, int(pair[1]["id"])))
    chosen = [st for _, st in stationen[:max_announced]]

    if attach_excerpts and chosen:
        nrs = [str(st.get("template_number") or "").strip() for st in chosen if st.get("template_number")]
        if nrs and hasattr(store, "vorlage_texts_for"):
            try:
                from council import vorlagen as vorlagen_mod

                texts = store.vorlage_texts_for(nrs)
                for st in chosen:
                    nr = str(st.get("template_number") or "").strip()
                    raw = texts.get(nr) if nr else None
                    if raw:
                        sauber = vorlagen_mod.excerpt(raw, None)
                        st["excerpt"] = focused_excerpt(
                            sauber, question, lead_chars=2200, match_chars=4400, max_chunks=16,
                        )
            except Exception:  # noqa: BLE001 — Auszug ist Zusatz, nie Blocker
                pass

    return chosen


def select_material(
    store: Any,
    scope: DossierScope,
    question: str,
    matched_subtopics: list[str],
    entry_ids: list[int] | tuple[int, ...] = (),
    *,
    max_decisions: int = 16,
    max_speeches: int = 50,
    max_admin_speeches: int = 4,
    max_press: int = 8,
    max_announced: int = 6,
) -> dict[str, Any]:
    """Stellt das Material für „Frag den Rat“ aus einer kuratierten Themenakte
    zusammen — im selben Format wie ``akte_suche.material``."""
    dec_to_mid, extra_dec_ids, speech_subtopic, press_ids, delib_to_mid, matters_with_dec = (
        _collect_scope_ids(store, scope)
    )
    all_dec_ids = sorted(set(dec_to_mid) | extra_dec_ids)
    haupt_ids = store.hauptbeschluesse(all_dec_ids)
    all_decisions = store.get_decisions_by_ids(sorted(haupt_ids))

    decisions = _select_decisions_budgeted(
        scope.dossier,
        scope,
        all_decisions,
        dec_to_mid,
        matched_subtopics,
        {int(i) for i in entry_ids if i},
        max_decisions,
    )

    neuester = max((str(d.get("session_date") or "")[:10] for d in all_decisions), default="")

    beitraege = store.wortbeitraege_by_ids(sorted(speech_subtopic))
    speeches = _select_speeches_budgeted(
        store,
        question,
        beitraege,
        speech_subtopic,
        matched_subtopics,
        decisions,
        max_speeches,
        max_admin_speeches,
        newest_decision_date=neuester,
    )

    if hasattr(store, "presse_full_by_ids"):
        presse_alle = store.presse_full_by_ids(sorted(press_ids))
    else:
        presse_alle = store.presse_by_ids(sorted(press_ids))
    presse = _select_press_budgeted(scope, presse_alle, matched_subtopics, max_press)
    for p in presse:
        volltext = p.pop("text", None) or p.get("auszug") or ""
        if volltext:
            p["auszug_kuratiert"] = focused_excerpt(
                str(volltext), question, lead_chars=650, match_chars=650, max_chunks=4,
            )

    announced = _select_announced(
        store, scope, delib_to_mid, matters_with_dec, neuester, matched_subtopics, max_announced,
        question=question, attach_excerpts=True,
    )

    return {
        "decisions": decisions,
        "speeches": speeches,
        "press": presse,
        "announced": announced,
        "curated": True,
        "all_decision_ids": sorted(all_dec_ids),
        "akte": {
            "matters": len(scope.matters),
            "entities": [scope.dossier.title],
            "curated_dossier": scope.dossier.key,
            "subtopics": list(matched_subtopics),
            "decisions": len(decisions),
            "decisions_total": len(all_decisions),
            "speeches": len(beitraege),
            "press": len(presse_alle),
        },
    }


def select_kern(
    store: Any,
    scope: DossierScope,
    cited_ids: list[int],
    question: str,
    matched_subtopics: list[str],
    *,
    max_press: int = 8,
    max_announced: int = 6,
) -> dict[str, Any]:
    """Kuratiertes Gegenstück zu ``akte_suche.kern`` (für „Zuletzt:“,
    Zeitleiste unter der Antwort und Eckdaten): sauber abgegrenzt ohne
    Namensvettern und ohne Lärm durch monatliche Routine-Berichte."""
    dec_to_mid, extra_dec_ids, _speech_sub, press_ids, delib_to_mid, matters_with_dec = (
        _collect_scope_ids(store, scope)
    )
    all_dec_ids = sorted(set(dec_to_mid) | extra_dec_ids)
    all_decisions = store.get_decisions_by_ids(sorted(store.hauptbeschluesse(all_dec_ids)))
    cited_set = {int(i) for i in cited_ids}
    matched_set = set(matched_subtopics)
    routine_requested = "sachstandsberichte" in matched_set or "gesellschaft_haushalt" in matched_set

    by_matter: dict[int, list[dict[str, Any]]] = defaultdict(list)
    singles: list[dict[str, Any]] = []
    for d in all_decisions:
        mid = dec_to_mid.get(int(d["id"]))
        if mid is not None and mid in scope.matters:
            by_matter[mid].append(d)
        else:
            singles.append(d)

    decisions: list[dict[str, Any]] = []
    seen: set[int] = set()
    for mid, decs in by_matter.items():
        sub = str(scope.matters[mid]["subtopic"])
        lead = _primary_decision(decs)
        if not routine_requested and _is_routine_decision(scope.dossier, sub, lead):
            if not any(int(d["id"]) in cited_set for d in decs):
                continue
        if int(lead["id"]) not in seen:
            seen.add(int(lead["id"]))
            decisions.append({**lead, "_curated": True})
        for d in decs:
            if int(d["id"]) in cited_set and int(d["id"]) not in seen:
                seen.add(int(d["id"]))
                decisions.append({**d, "_curated": True})
    for d in singles:
        if int(d["id"]) not in seen:
            seen.add(int(d["id"]))
            decisions.append({**d, "_curated": True})
    decisions.sort(key=lambda d: (str(d.get("session_date") or ""), int(d["id"])), reverse=True)

    presse_alle = store.presse_by_ids(sorted(press_ids))
    presse = [{**p, "_curated": True} for p in _select_press_budgeted(scope, presse_alle, matched_subtopics, max_press)]
    neuester = max((str(d.get("session_date") or "")[:10] for d in all_decisions), default="")
    announced = [
        {**st, "_curated": True}
        for st in _select_announced(
            store, scope, delib_to_mid, matters_with_dec, neuester, matched_subtopics, max_announced,
        )
    ]
    return {"decisions": decisions, "press": presse, "announced": announced}


# --------------------------------------------------------------------------- #
# Prüf- und Evaluations-Schnittstelle
# --------------------------------------------------------------------------- #

def audit_dossier(store: Any, key: str) -> dict[str, Any]:
    """Vollständiger, deterministischer Prüfbericht über Umfang, Teilthemen,
    Quellen, manuelle Ein-/Ausschlüsse und fehlende Schlüssel einer Themenakte.

    Schnittstelle für Evaluation und Abgleich gegen Referenzfälle.
    """
    scope = load_dossier(store, key)
    if scope is None:
        raise KeyError(f"Unbekannte Themenakte: {key!r}")
    dossier = scope.dossier
    all_keys = {str(m["key"]) for m in store.all_matters_meta()}
    dec_to_mid, extra_dec_ids, speech_subtopic, press_ids, delib_to_mid, _ = (
        _collect_scope_ids(store, scope)
    )
    haupt_ids = sorted(store.hauptbeschluesse(sorted(set(dec_to_mid) | extra_dec_ids)))
    decs_by_mid: dict[int, list[int]] = defaultdict(list)
    for did in haupt_ids:
        mid = dec_to_mid.get(did)
        if mid is not None:
            decs_by_mid[mid].append(did)

    subtopic_counts: dict[str, int] = defaultdict(int)
    matters_list: list[dict[str, Any]] = []
    for m in sorted(scope.matters.values(), key=lambda r: (str(r.get("first_date") or ""), int(r["matter_id"]))):
        subtopic_counts[str(m["subtopic"])] += 1
        mid = int(m["matter_id"])
        matters_list.append({
            "matter_id": mid,
            "key": m["key"],
            "title": m["title"],
            "first_date": m["first_date"],
            "last_date": m["last_date"],
            "subtopic": m["subtopic"],
            "source": m["source"],
            "reason": m["reason"],
            "is_milestone_key": str(m["key"]) in dossier.key_matter_keys,
            "decision_ids": decs_by_mid.get(mid, []),
        })

    present_keys = {str(m["key"]) for m in scope.matters.values()}
    return {
        "key": dossier.key,
        "title": dossier.title,
        "aliases": list(dossier.aliases),
        "from_materialized": scope.from_materialized,
        "counts": {
            "matters": len(scope.matters),
            "decisions": len(haupt_ids),
            "press": len(press_ids),
            "speeches": len(speech_subtopic),
            "deliberations": len(delib_to_mid),
        },
        "subtopics": {
            st.key: {"label": st.label, "matters": subtopic_counts.get(st.key, 0),
                     "is_routine": st.is_routine}
            for st in dossier.subtopics
        },
        "matters": matters_list,
        "decision_ids": haupt_ids,
        "press_ids": sorted(press_ids),
        "speech_ids": sorted(speech_subtopic),
        "deliberation_ids": sorted(delib_to_mid),
        "manual_includes_applied": sorted(k for k in dossier.include_matter_keys if k in present_keys),
        "manual_includes_missing": sorted(k for k in dossier.include_matter_keys if k not in all_keys),
        "manual_excludes_applied": sorted(k for k in dossier.exclude_matter_keys if k in all_keys),
        "key_matters_missing": sorted(k for k in dossier.key_matter_keys if k not in present_keys),
    }


# --------------------------------------------------------------------------- #
# Public topic-page view (GET /api/council/themenakte/{key})
# --------------------------------------------------------------------------- #

def _clean_text(text: str | None) -> str:
    return " ".join(str(text or "").split())


def _punkt_href(ksinr: int | None, item_number: str | None) -> str | None:
    if ksinr is None or not item_number or not str(item_number).strip():
        return None
    return f"/council/punkt?ksinr={int(ksinr)}&top={quote(str(item_number).strip(), safe='')}"


_WOCHENTAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")

#: "… - Bericht": what the committee is asked to do, behind a dash at the end.
_PUNKT_ART_RE = re.compile(
    r"\s+[-–]\s+(Bericht|Beschluss|Kenntnisnahme|Information|Mitteilung|Vorberatung|"
    r"Empfehlung|Anhörung|Sachstand|Sachstandsbericht|Vorstellung|Beratung)\s*$"
)
#: "… (Gruppe Zukunft Oldenburg vom 07.12.2026)": who moved it, and when.
_PUNKT_ANTRAG_RE = re.compile(r"\s*\(([^()]*\bvom\s+\d{1,2}\.\d{1,2}\.\d{4})\)\s*$")


def _split_agenda_title(title: str) -> tuple[str, str | None, str | None]:
    """``(subject, mover, kind)`` of an agenda title. The Ratsinfo writes all
    three into one line; on the page the subject is the headline and the rest
    a small line below it."""
    text = _clean_text(title)
    kind = mover = None
    m = _PUNKT_ART_RE.search(text)
    if m:
        kind, text = m.group(1), text[:m.start()].rstrip()
    m = _PUNKT_ANTRAG_RE.search(text)
    if m and m.start() > 0:
        mover, text = m.group(1).strip(), text[:m.start()].rstrip()
    return text, mover, kind


def _upcoming_days(store: Any, scope: DossierScope, today: date) -> list[dict[str, Any]]:
    """Days from today on with a point of this dossier on a public agenda,
    soonest first — the first thing the topic page shows.

    One entry per day and each matter once: a motion that goes through a
    committee at 16:00 and the council at 18:00 is one point with two stops,
    not the same title twice."""
    if not hasattr(store, "upcoming_matter_agenda"):
        return []
    from council import ergebnisse

    days: dict[str, dict[str, Any]] = {}
    for r in store.upcoming_matter_agenda(sorted(scope.matters), today.isoformat()):
        try:
            tag = date.fromisoformat(r["date"])
        except (TypeError, ValueError):
            continue
        n = (tag - today).days
        if n < 0:
            continue
        day = days.setdefault(r["date"], {
            "date": r["date"],
            "date_label": f"{_WOCHENTAGE[tag.weekday()]}, {ergebnisse.datum_lang(r['date'])}",
            "days": n,
            "when_label": "heute" if n == 0 else "morgen" if n == 1 else f"in {n} Tagen",
            "punkte": {},
        })
        mid = int(r["matter_id"])
        punkt = day["punkte"].get(mid)
        if punkt is None:
            subject, mover, kind = _split_agenda_title(r.get("title") or "")
            punkt = day["punkte"][mid] = {
                "matter_key": str((scope.matters.get(mid) or {}).get("key") or ""),
                "title": subject,
                "antragsteller": mover,
                "art": kind,
                "template_number": r.get("template_number"),
                "stationen": [],
            }
        punkt["stationen"].append({
            "ksinr": int(r["ksinr"]),
            "committee": r.get("committee"),
            "time": r.get("time"),
            # "Ö 13.1" → "13.1": every point here is public, the page says "TOP".
            "top": re.sub(r"^Ö\s*", "", str(r["item_number"])),
            "href": _punkt_href(r["ksinr"], r["item_number"]),
        })
    out = []
    for day in sorted(days.values(), key=lambda d: d["date"]):
        punkte = list(day["punkte"].values())
        for p in punkte:
            p["stationen"].sort(key=lambda s: (s["time"] or "99:99", s["ksinr"]))
        # The day in the order things happen: by the first stop of each point.
        punkte.sort(key=lambda p: (p["stationen"][0]["time"] or "99:99", p["stationen"][0]["ksinr"]))
        out.append({**day, "punkte": punkte})
    return out


def pictures(dossier: Themenakte) -> tuple[DossierImage, ...]:
    """Every curated picture of a dossier in the order ``…/bild/{nr}`` counts
    them: the pictures of the head, then those of the chapters. A picture
    that stands in both places counts once."""
    return tuple(dict.fromkeys(
        dossier.images + tuple(ch.image for ch in dossier.chapters if ch.image is not None)))


def picture_mark(img: DossierImage) -> str:
    """Eight characters that change with the picture behind a number. The
    address carries them (``?v=``): the browser keeps ``…/bild/{nr}`` for a
    month, and a new order of the pictures would show the old one."""
    was = f"{img.file}|{img.document_id}|{img.page}|{img.clip}"
    return hashlib.sha256(was.encode()).hexdigest()[:8]


def _timeline(phasen: list[dict[str, Any]], stationen: list[dict[str, Any]],
              today: date) -> list[dict[str, Any]]:
    """The years of the topic, oldest first, each with what happened outside
    the council (``projekt``) and in it (``rat``). A planned step stands in
    the year its plan names; one without a year comes last, under ``None``.
    Years without an entry are left out."""
    jahre: dict[str | None, dict[str, Any]] = {}

    def spalte(jahr: str | None) -> dict[str, Any]:
        return jahre.setdefault(jahr, {
            "jahr": jahr, "aktuell": jahr == str(today.year),
            "geplant": jahr is None or int(jahr) > today.year, "projekt": [], "rat": []})

    for ph in phasen:
        wann = str(ph["date_label"] or "")
        if ph["erreicht"]:
            jahr = str(ph["date"])[:4] if ph["date"] else None
            # The year stands on the axis: "April 2020" → "April".
            kurz = re.sub(r"\s*\b\d{4}$", "", wann).strip() or wann
        else:
            treffer = re.search(r"\b(20\d\d)\b", wann)
            jahr, kurz = (treffer.group(1) if treffer else None), wann
        spalte(jahr)["projekt"].append({
            "title": ph["label"], "wann": kurz or None, "zusatz": ph["detail"],
            "href": ph["href"], "geplant": not ph["erreicht"], "_iso": ph["date"] or "9999"})
    for st in stationen:
        if st["date"]:
            spalte(st["date"][:4])["rat"].append({
                "title": st["title"], "wann": f"{st['committee'] or 'Rat'}, {st['date'][8:10]}.{st['date'][5:7]}.",
                "zusatz": ", ".join(x for x in (st["outcome_label"], st["vote_label"]) if x) or None,
                "href": st["href"], "geplant": st["date"] > today.isoformat(), "_iso": st["date"]})
    out = sorted(jahre.values(), key=lambda s: s["jahr"] or "9999")
    for s in out:
        for seite in ("projekt", "rat"):
            s[seite].sort(key=lambda e: e["_iso"])
            for e in s[seite]:
                del e["_iso"]
    return out


def _party_key(party: str | None) -> str:
    """A group name for comparing: the minutes write "Bündnis 90/ Die Grünen"
    with and without the blank."""
    return re.sub(r"\s+", "", str(party or "")).lower()


def debate_speeches(store: Any, debate: Debate) -> list[dict[str, Any]]:
    """The speeches of the curated debate in the order of the minutes, each
    with the speaker's full name and group **of that day** (attendance list
    of the session — the register of persons only knows today's group), the
    office for members of the administration, and the passage of the minutes
    (``wortlaut``, ``None`` where it cannot be assigned). The stored minutes
    name staff of the administration only as "Die Verwaltung": such a speech
    stands under "Verwaltung" without a name. Any other speech without a named
    speaker ("Mehrere Mitglieder …") is nobody's voice and stays out."""
    if not hasattr(store, "wortbeitraege_am_punkt"):
        return []
    reden = []
    for r in store.wortbeitraege_am_punkt(debate.ksinr, debate.top):
        text = _clean_text(r.get("text"))
        if not text:
            continue
        if str(r.get("speaker") or "").strip():
            reden.append((r, str(r["speaker"])))
        elif text.startswith(minutes_passages.ADMINISTRATION + " "):
            reden.append((r, minutes_passages.ADMINISTRATION))
    if not reden:
        return []
    anwesend: dict[str, list[dict[str, Any]]] = {}
    for a in store.get_attendance(debate.ksinr):
        anwesend.setdefault(minutes_passages.surname(a.get("name")), []).append(a)
    raw = store.protocol_raw_text(debate.ksinr) or ""
    wortlaute = minutes_passages.assign(
        [sprecher for _, sprecher in reden],
        minutes_passages.passages(minutes_passages.point_section(raw, debate.top)))
    out: list[dict[str, Any]] = []
    for nr, ((r, sprecher), wortlaut) in enumerate(zip(reden, wortlaute), start=1):
        ohne_namen = sprecher == minutes_passages.ADMINISTRATION
        treffer = [] if ohne_namen else anwesend.get(minutes_passages.surname(sprecher), [])
        person = treffer[0] if len(treffer) == 1 else None
        verwaltung = ohne_namen or bool(person and person.get("role") == "administration")
        out.append({
            "nr": nr,
            "name": "Verwaltung" if ohne_namen else str(person["name"]) if person else sprecher,
            "party": "Verwaltung" if verwaltung else str((person or {}).get("party") or r.get("party") or ""),
            "amt": minutes_passages.office(wortlaut, sprecher) if verwaltung and not ohne_namen else "",
            "text": _clean_text(r["text"]),
            "seite": int(r["page"]) if r.get("page") else minutes_passages.page_of(raw, wortlaut),
            "wortlaut": wortlaut,
            "committee": r.get("committee"),
            "session_date": r.get("session_date"),
        })
    return out


def debate_silent_groups(store: Any, debate: Debate) -> list[str]:
    """Council groups that sat in the session, in the order of the attendance
    list — the caller drops those that spoke."""
    gruppen: list[str] = []
    for a in store.get_attendance(debate.ksinr):
        party = str(a.get("party") or "").strip()
        if a.get("role") in ("member", "chair") and party and party not in gruppen:
            gruppen.append(party)
    return gruppen


def debate_passages(store: Any, dossier: Themenakte) -> list[dict[str, Any]]:
    """The wording of the minutes for the speeches of the curated debate:
    ``[{nr, wortlaut}]``, numbered like ``debatte.gruppen[].beitraege[].nr``."""
    if dossier.debate is None:
        return []
    return [{"nr": r["nr"], "wortlaut": r["wortlaut"]}
            for r in debate_speeches(store, dossier.debate) if r["wortlaut"]]


def _ordered_subtopics(dossier: Themenakte) -> list[Subtopic]:
    """Display order for topic-page subtopics: default subtopic first, then
    other non-routine subtopics in configured order, then routine subtopics."""
    default_st = [s for s in dossier.subtopics if s.key == dossier.default_subtopic and not s.is_routine]
    other_non_routine = [s for s in dossier.subtopics if s.key != dossier.default_subtopic and not s.is_routine]
    routine = [s for s in dossier.subtopics if s.is_routine]
    return default_st + other_non_routine + routine


def _place(store: Any, dossier: Themenakte) -> dict[str, Any] | None:
    """The place of a topic page for its map: the outline drawn by hand, or
    the one of its development plan from the city's geodata."""
    if dossier.site:
        ring = [list(p) for p in (*dossier.site, dossier.site[0])]
        return {"lat": sum(lat for _, lat in dossier.site) / len(dossier.site),
                "lon": sum(lon for lon, _ in dossier.site) / len(dossier.site),
                "geojson": {"type": "Polygon", "coordinates": [ring]}, "legende": None}
    if not dossier.site_plan:
        return None
    key = bplan.schluessel(dossier.site_plan)
    plan = store.bplan_outlines_by_keys([key]).get(key)
    umriss = json.loads(plan["geojson"]) if plan else {}
    if umriss.get("type") != "Polygon":
        return None
    return {"lat": plan["lat"], "lon": plan["lon"], "geojson": umriss,
            "legende": f"Umrandet: Bebauungsplan {dossier.site_plan}"}


def public_dossier_view(store: Any, scope: DossierScope) -> dict[str, Any]:
    """Build the complete, public, ready-to-render topic-page payload for a
    materialized curated dossier.

    Visibility matches ``GET /api/council/entity/{slug}``:
    - Decisions are restricted to main decisions (``kind = 'decision'``) and
      filtered against non-public agenda items / locked titles.
    - Open templates (matters without a protocolled decision) appear only when
      backed by at least one public deliberation (``is_public = 1``) or public
      agenda item (``is_public = 1``).
    - Press releases are official city publications; speeches are reported as
      counts per subtopic only.
    - No LLM calls, no generated summaries, no cost sums.
    """
    from collections import Counter

    from council import akte_suche, ergebnisse, ris

    dossier = scope.dossier
    dec_to_mid, extra_dec_ids, speech_subtopic, press_ids, _delib_to_mid, _matters_with_dec = (
        _collect_scope_ids(store, scope)
    )

    all_dec_ids = sorted(set(dec_to_mid) | extra_dec_ids)
    haupt_ids = sorted(store.hauptbeschluesse(all_dec_ids))
    non_public = (
        store.non_public_decision_ids(haupt_ids)
        if hasattr(store, "non_public_decision_ids")
        else set()
    )
    public_dec_ids = [did for did in haupt_ids if did not in non_public]
    all_decisions = store.get_decisions_by_ids(public_dec_ids)

    decs_by_mid: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for d in all_decisions:
        mid = dec_to_mid.get(int(d["id"]))
        if mid is not None and mid in scope.matters:
            decs_by_mid[mid].append(d)

    no_dec_mids = sorted(mid for mid in scope.matters if mid not in decs_by_mid)
    open_entries = (
        store.public_open_matter_entries(no_dec_mids)
        if hasattr(store, "public_open_matter_entries")
        else {}
    )
    press_rows = store.presse_by_ids(sorted(press_ids)) if press_ids else []

    def _outcome_label(outcome: str | None) -> str | None:
        return ergebnisse.ERGEBNIS_WORT.get(str(outcome)) if outcome else None

    # Milestones from key_matter_keys, authoritative decision per matter via
    # _primary_decision: the council's side of the timeline, and the context
    # of a question asked on the page (`milestone_lines`).
    key_to_mid = {str(m["key"]): mid for mid, m in scope.matters.items()}
    meilensteine: list[dict[str, Any]] = []
    for mkey in dossier.key_matter_keys:
        mid = key_to_mid.get(mkey)
        if mid is None:
            continue
        if decs_by_mid.get(mid):
            lead = _primary_decision(decs_by_mid[mid])
            iso = str(lead.get("session_date") or "")[:10] or None
            did = int(lead["id"])
            meilensteine.append({
                "matter_key": mkey,
                "date": iso,
                "date_label": ergebnisse.datum_lang(iso) if iso else None,
                "committee": lead.get("committee") or None,
                "title": _clean_text(lead.get("title")),
                "outcome_label": _outcome_label(str(lead["outcome"]) if lead.get("outcome") else None),
                "vote_label": akte_suche._stimmen_text(lead),
                "decision_id": did,
                "template_number": lead.get("template_number") or None,
                "href": f"/council/decision?id={did}",
            })
        elif mid in open_entries:
            op = open_entries[mid]
            iso = op.get("date") or None
            meilensteine.append({
                "matter_key": mkey,
                "date": iso,
                "date_label": ergebnisse.datum_lang(iso) if iso else None,
                "committee": op.get("committee") or None,
                "title": _clean_text(op.get("title")),
                "outcome_label": "noch ohne Protokoll",
                "vote_label": None,
                "decision_id": None,
                "template_number": op.get("template_number") or None,
                "href": _punkt_href(op.get("ksinr"), op.get("item_number")),
            })
    # Newest first; on the same day the curated order of ``key_matter_keys``
    # decides (the main decision before what follows from it).
    rang = {k: i for i, k in enumerate(dossier.key_matter_keys)}
    meilensteine.sort(key=lambda ms: rang.get(ms["matter_key"], len(rang)))
    meilensteine.sort(key=lambda ms: ms["date"] or "", reverse=True)

    # Full uncapped entries per subtopic (decisions, public open templates, press releases).
    entries_by_sub: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for d in all_decisions:
        did = int(d["id"])
        mid = dec_to_mid.get(did)
        if mid is not None and mid in scope.matters:
            sub = str(scope.matters[mid]["subtopic"])
        elif ("decision", did) in scope.extra_items:
            sub = str(scope.extra_items[("decision", did)]["subtopic"])
        else:
            sub = classify_subtopic(dossier, str(d.get("title") or ""))
        iso = str(d.get("session_date") or "")[:10] or None
        outcome = str(d["outcome"]) if d.get("outcome") else None
        entries_by_sub[sub].append({
            "art": "decision",
            "id": did,
            "title": _clean_text(d.get("title")),
            "date": iso,
            "date_label": ergebnisse.datum_lang(iso) if iso else None,
            "committee": d.get("committee") or None,
            "outcome": outcome,
            "outcome_label": _outcome_label(outcome),
            "template_number": d.get("template_number") or None,
            "href": f"/council/decision?id={did}",
        })

    for mid, op in open_entries.items():
        sub = str(scope.matters[mid]["subtopic"])
        iso = op.get("date") or None
        entries_by_sub[sub].append({
            "art": "template",
            "id": int(op["kvonr"]),
            "title": _clean_text(op.get("title")),
            "date": iso,
            "date_label": ergebnisse.datum_lang(iso) if iso else None,
            "committee": op.get("committee") or None,
            "outcome": None,
            "outcome_label": "noch ohne Protokoll",
            "template_number": op.get("template_number") or None,
            "href": _punkt_href(op.get("ksinr"), op.get("item_number")),
        })

    for p in press_rows:
        pid = int(p["id"])
        meta = scope.extra_items.get(("press", pid))
        sub = str(meta["subtopic"]) if meta else classify_subtopic(dossier, str(p.get("title") or ""))
        iso = str(p.get("date") or "")[:10] or None
        entries_by_sub[sub].append({
            "art": "press",
            "id": pid,
            "title": _clean_text(p.get("title")),
            "date": iso,
            "date_label": ergebnisse.datum_lang(iso) if iso else None,
            "committee": None,
            "outcome": None,
            "outcome_label": "Pressemitteilung",
            "template_number": None,
            "href": p.get("url") or None,
        })

    speech_counts = Counter(speech_subtopic.values())
    teilthemen: list[dict[str, Any]] = []
    for st in _ordered_subtopics(dossier):
        items = entries_by_sub.get(st.key, [])
        items.sort(key=lambda e: (e["date"] or "", e["id"]), reverse=True)
        teilthemen.append({
            "key": st.key,
            "label": st.short_label or st.label,
            "is_routine": st.is_routine,
            "wortbeitraege_anzahl": int(speech_counts.get(st.key, 0)),
            "eintraege": items,
        })

    all_dates = [e["date"] for st in teilthemen for e in st["eintraege"] if e.get("date")]
    today_d = date.today()
    anstehend = _upcoming_days(store, scope, today_d)

    def _lead_of(matter_key: str) -> dict[str, Any] | None:
        """The public decision that stands for a base file, or ``None``."""
        mid = key_to_mid.get(matter_key)
        if mid is None or not decs_by_mid.get(mid):
            return None
        return _primary_decision(decs_by_mid[mid])

    def _kurz(iso: str) -> str:
        return f"{iso[8:10]}.{iso[5:7]}.{iso[:4]}" if len(iso) == 10 else ""

    def _source(lead: dict[str, Any], note: str = "") -> dict[str, str]:
        iso = str(lead.get("session_date") or "")[:10]
        return {
            "label": note or " · ".join(x for x in (lead.get("committee") or "", _kurz(iso)) if x),
            "href": f"/council/decision?id={int(lead['id'])}",
        }

    # Curated figures: only with a public decision behind them, and each part
    # that names its own decision only with that one.
    def _matter_source(matter_key: str) -> dict[str, str] | None:
        """Label, title and page of ours for a base file: its public
        decision, or its point on a public agenda. ``None`` when neither is
        public here."""
        mid = key_to_mid.get(matter_key)
        if mid is None:
            return None
        if decs_by_mid.get(mid):
            lead = _primary_decision(decs_by_mid[mid])
            iso = str(lead.get("session_date") or "")[:10]
            teile = (lead.get("template_number") or "", lead.get("committee") or "", _kurz(iso))
            return {"label": " · ".join(x for x in teile if x),
                    "title": _clean_text(lead.get("title")),
                    "href": f"/council/decision?id={int(lead['id'])}"}
        op = open_entries.get(mid)
        href = _punkt_href(op.get("ksinr"), op.get("item_number")) if op else None
        if not op or not href:
            return None
        teile = (op.get("template_number") or "", op.get("committee") or "", _kurz(str(op.get("date") or "")[:10]))
        return {"label": " · ".join(x for x in teile if x),
                "title": _clean_text(op.get("title")), "href": href}

    def _document_href(document_id: int, page: int = 0) -> str:
        return ris.file_url(document_id) + (f"#page={page}" if page else "")

    # Minutes as a source: what was said in a session and stands in no
    # decision (an oral report). Public minutes only; the link opens the page.
    _minutes_ksinrs = sorted(
        {fig.ksinr for fig in dossier.key_figures if fig.ksinr}
        | {fact.ksinr for fact in dossier.facts if fact.ksinr}
        | {src.ksinr for ch in dossier.chapters for src in ch.sources if src.ksinr}
        | {a.ksinr for q in dossier.party_questions for a in q.answers}
        | {st.ksinr for sh in dossier.shifts for st in sh.steps if st.ksinr}
        | {k for stance in dossier.stances for k, _ in stance.sources})
    _minutes_urls = store.protokoll_urls_fuer(list(_minutes_ksinrs)) if _minutes_ksinrs else {}

    def _minutes_source(ksinr: int, page: int = 0) -> dict[str, str] | None:
        url = _minutes_urls.get(ksinr)
        sitzung = store.get_session(ksinr) if url else None
        if not url or not sitzung:
            return None
        iso = str(sitzung.get("session_date") or "")[:10]
        teile = ("Protokoll", sitzung.get("committee") or "", _kurz(iso))
        return {"label": " · ".join(x for x in teile if x),
                "href": url + (f"#page={page}" if page else ""), "basis": url}

    kennzahlen: list[dict[str, Any]] = []
    for fig in dossier.key_figures:
        lead = _lead_of(fig.matter_key) if fig.matter_key else None
        # A figure from an attachment (a business plan) stands as soon as its
        # template is on a public agenda — it need not be decided yet.
        offen = _matter_source(fig.matter_key) if lead is None and fig.matter_key and fig.document_id else None
        protokoll_q = _minutes_source(fig.ksinr, fig.page) if fig.ksinr and not fig.matter_key else None
        seite_q = ({"label": fig.source_note or "Quelle", "href": fig.source_url}
                   if fig.source_url and not fig.matter_key and not fig.ksinr else None)
        if lead is None and offen is None and protokoll_q is None and seite_q is None:
            continue
        if lead is not None:
            quelle0 = _source(lead, fig.source_note)
        elif offen is not None:
            quelle0 = {"label": fig.source_note or offen["label"], "href": offen["href"]}
        elif protokoll_q is not None:
            quelle0 = {"label": fig.source_note or protokoll_q["label"], "href": protokoll_q["href"]}
        else:
            assert seite_q is not None
            quelle0 = seite_q
        if fig.document_id and (lead is not None or offen is not None):
            quelle0["href"] = _document_href(fig.document_id, fig.page)
        quellen = [quelle0]
        teile: list[dict[str, Any]] = []
        for part in fig.parts:
            eigen = _lead_of(part.matter_key) if part.matter_key else None
            if part.matter_key and eigen is None:
                continue
            if eigen is not None:
                quelle = _source(eigen)
                # Two decisions of one evening read the same ("Rat · 01.06.2026"):
                # the line names the session once, each part links its own.
                if all(q["label"] != quelle["label"] for q in quellen):
                    quellen.append(quelle)
            teile.append({
                "label": part.label, "value": part.value, "value_label": part.value_label,
                "href": f"/council/decision?id={int(eigen['id'])}" if eigen is not None else None,
                "gruppe": part.group or None,
            })
        kennzahlen.append({
            "value": fig.value, "unit": fig.unit, "label": fig.label,
            "art": fig.kind, "teile": teile, "quellen": quellen,
            "hinweis": fig.note or None,
        })

    # Where the project stands: a phase is reached once its decision is
    # public and accepted. The state line names the last reached and the
    # first open phase that carry a wording.
    phasen: list[dict[str, Any]] = []
    for ph in dossier.phases:
        lead = _lead_of(ph.matter_key) if ph.matter_key else None
        beschlossen = lead is not None and lead.get("outcome") == "accepted"
        # A step outside the council is reached on its curated date.
        extern = not ph.matter_key and bool(ph.date) and ph.date <= today_d.isoformat()
        erreicht = beschlossen or extern
        iso = (str(lead.get("session_date") or "")[:10] if beschlossen and lead
               else ph.date if extern else "")
        phasen.append({
            "label": ph.label,
            "erreicht": erreicht,
            "aktuell": False,
            "date": iso or None,
            # An open step says when it is expected, if anyone has said so.
            "date_label": ((ph.date_label if extern and ph.date_label else _kurz(iso))
                           or (ph.plan if not erreicht else "") or None),
            "detail": (akte_suche._stimmen_text(lead) if beschlossen and lead else None) or ph.note or None,
            "href": (f"/council/decision?id={int(lead['id'])}" if beschlossen and lead
                     else ph.source_url if extern and ph.source_url else None),
            "_status": ph.status, "_matter": ph.matter_key,
        })
    letzte = max((i for i, ph in enumerate(phasen) if ph["erreicht"]), default=None)
    if letzte is not None:
        phasen[letzte]["aktuell"] = True
    status_teile = [
        next((ph["_status"] for ph in reversed(phasen) if ph["erreicht"] and ph["_status"]), ""),
        next((ph["_status"] for ph in phasen if not ph["erreicht"] and ph["_status"]), ""),
    ]
    # A phase that is a council decision stands on the council's side of the
    # timeline, under the short title of its station. Within a year the order
    # of ``stations`` decides on one and the same day.
    nach_akte = {ms["matter_key"]: ms for ms in meilensteine}
    zeitstrahl = _timeline(
        [ph for ph in phasen if not ph["_matter"]],
        [{**nach_akte[k], "title": titel or nach_akte[k]["title"]}
         for k, titel in dossier.stations or [(k, "") for k in dossier.key_matter_keys] if k in nach_akte],
        today_d)
    for ph in phasen:
        del ph["_status"], ph["_matter"]

    # The fact sheet: a row stands only with its source — the public decision
    # of its base file (or its point on a public agenda, for a report nobody
    # votes on), or the official page it names.
    steckbrief: list[dict[str, Any]] = []
    for fact in dossier.facts:
        if fact.matter_key:
            lead = _lead_of(fact.matter_key)
            offen = _matter_source(fact.matter_key) if lead is None else None
            if lead is not None:
                quelle = _source(lead)
            elif offen is not None:
                # "26/0360 · Ausschuss … · 06.05.2026" → without the number,
                # like the rows around it.
                quelle = {"label": offen["label"].partition(" · ")[2] or offen["label"], "href": offen["href"]}
            else:
                continue
            if fact.document_id:
                # The attachment prints it, not the template: open that page.
                quelle = {"label": fact.source_label or quelle["label"],
                          "href": _document_href(fact.document_id, fact.page)}
        elif fact.source_url:
            quelle = {"label": fact.source_label or "Quelle", "href": fact.source_url}
        elif fact.ksinr and (pq := _minutes_source(fact.ksinr, fact.page)) is not None:
            quelle = {"label": pq["label"].partition(" · ")[2], "href": pq["href"]}
        else:
            continue
        steckbrief.append({"label": fact.label, "value": fact.value, "quelle": quelle})

    # Reading chapters: text as curated, each statement with the numbers of
    # its sources. A source stands only while it is public here — the decision
    # of a base file or its point on a public agenda, an attachment of such a
    # file, or an official page; a marker to anything else is dropped.
    def _chapter_source(src: ChapterSource) -> dict[str, Any] | None:
        if src.matter_key:
            q = _matter_source(src.matter_key)
            if q is None:
                return None
            if src.document_id:
                return {"label": "Anlage zu " + q["label"], "title": src.title or q["title"],
                        "href": _document_href(src.document_id), "seiten": _document_href(src.document_id)}
            return {"label": q["label"], "title": src.title or q["title"], "href": q["href"], "seiten": ""}
        if src.url:
            return {"label": src.label or "Quelle", "title": src.title, "href": src.url, "seiten": ""}
        if src.ksinr:
            pq = _minutes_source(src.ksinr)
            if pq is None:
                return None
            return {"label": pq["label"], "title": src.title, "href": pq["href"], "seiten": pq["basis"]}
        return None

    # A picture with the number of its address. A page of an attachment only
    # while the decision that carries the head's pictures is public; a free
    # photo from the repo always. The credit of an attachment page leads to
    # that page of the document.
    bild_lead = _lead_of(dossier.image_matter_key) if dossier.image_matter_key else None
    _bilder_frei = not dossier.image_matter_key or bild_lead is not None
    _bild_nr = {img: nr for nr, img in enumerate(pictures(dossier), start=1)}

    def _bild(img: DossierImage | None) -> dict[str, Any] | None:
        if img is None or not (img.file or _bilder_frei):
            return None
        href = img.credit_url or (_document_href(img.document_id, img.page) if img.document_id else None)
        return {"nr": _bild_nr[img], "v": picture_mark(img), "alt": img.alt, "hell": img.light,
                "kurz": img.caption or None,
                "nachweis": {"text": img.credit, "href": href} if img.credit else None}

    kapitel: list[dict[str, Any]] = []
    for ch in dossier.chapters:
        offene = {src.ref: q for src in ch.sources if (q := _chapter_source(src)) is not None}
        nummern: dict[str, int] = {}

        def _zitate(marke: str, offene: dict[str, dict[str, Any]] = offene,
                    nummern: dict[str, int] = nummern) -> list[dict[str, Any]]:
            """``"plan:3, vertrag"`` → the numbered citations, in the order of
            first use within the chapter."""
            out: list[dict[str, Any]] = []
            for roh in marke.split(","):
                ref, _, seite = roh.strip().partition(":")
                q = offene.get(ref)
                if q is None:
                    continue
                nr = nummern.setdefault(ref, len(nummern) + 1)
                # A page only where the source is a document that has pages.
                page = int(seite) if seite.isdigit() and q["seiten"] else 0
                out.append({"nr": nr, "seite": page or None,
                            "href": f"{q['seiten']}#page={page}" if page else q["href"]})
            return out

        teile_out: list[dict[str, Any]] = []
        for part in ch.parts:
            stuecke: list[dict[str, Any]] = []
            pos = 0
            for m in CITATION_MARKER.finditer(part.text):
                stuecke.append({"text": part.text[pos:m.start()].strip(), "quellen": _zitate(m.group(1))})
                pos = m.end()
            rest = part.text[pos:].strip()
            if rest:
                stuecke.append({"text": rest, "quellen": []})
            teile_out.append({
                "title": part.title or None,
                "text": " ".join(x["text"] for x in stuecke) or None,
                "stuecke": stuecke,
                "zeilen": [{"label": a, "value": b, "quellen": _zitate(c)} for a, b, c in part.rows],
            })
        # Sources nobody cites keep their place at the end of the list.
        for ref in offene:
            nummern.setdefault(ref, len(nummern) + 1)
        kapitel.append({
            "key": ch.key, "title": ch.title, "frage": ch.question,
            "bild": _bild(ch.image),
            "fakt": {"value": ch.fact[0], "label": ch.fact[1]} if ch.fact[0] else None,
            "teile": teile_out,
            "quellen": [{"nr": nr, "label": offene[ref]["label"], "title": offene[ref]["title"] or None,
                         "href": offene[ref]["href"]}
                        for ref, nr in sorted(nummern.items(), key=lambda x: x[1])],
        })
    kapitel_titel = {ch.key: ch.title for ch in dossier.chapters}

    # Who said what across all sessions: per party and group the lines of
    # the reading register (generated), and above them the position written
    # by hand, where the dossier has one — with the pages of the minutes it
    # rests on. A hand-written position stands only while all its minutes are
    # public. The page carries the newest lines; the rest is fetched.
    haltungen: dict[str, dict[str, Any]] = {}
    for stance in dossier.stances:
        nummern: dict[int, int] = {}
        belege: list[dict[str, Any]] = []
        for ksinr, _ in stance.sources:
            if ksinr in nummern:
                continue
            q = _minutes_source(ksinr)
            if q is None:
                break
            nummern[ksinr] = len(nummern) + 1
            belege.append({"nr": nummern[ksinr], "label": q["label"], "title": None, "href": q["basis"]})
        else:
            stuecke: list[dict[str, Any]] = []
            pos = 0
            for m in MINUTES_MARKER.finditer(stance.text):
                seiten = [x.strip().partition(":") for x in m.group(1).split(",")]
                stuecke.append({"text": stance.text[pos:m.start()].strip(), "quellen": [
                    {"nr": nummern[int(k)], "seite": int(seite), "href": f"{_minutes_urls[int(k)]}#page={seite}"}
                    for k, _, seite in seiten]})
                pos = m.end()
            haltungen[stance.party] = {"stuecke": stuecke, "quellen": belege}

    # The council's questions as the columns of the table, and per party its
    # answer to each — none where the minutes give none, or are not public.
    antworten: dict[str, list[dict[str, Any] | None]] = defaultdict(lambda: [None] * len(dossier.party_questions))
    for i, frage in enumerate(dossier.party_questions):
        for a in frage.answers:
            q = _minutes_source(a.ksinr, a.page)
            if q is not None:
                antworten[a.party][i] = {"art": a.kind, "text": a.text}
    gruppen_alle = themenakten_grundlage.party_lines(store, dossier.key, _public_templates(teilthemen))
    fraktionen: dict[str, Any] | None = None
    if gruppen_alle:
        zeilen_alle = [z for g in gruppen_alle for z in g["zeilen"]]
        fraktionen = {
            "debatten": (themenakten_grundlage.counts(store, dossier.key, _public_templates(teilthemen)) or {}).get("debatten", 0),
            "von": min(z["date"] for z in zeilen_alle)[:4],
            "bis": max(z["date"] for z in zeilen_alle)[:4],
            "fragen": [{"jahr": f.year, "frage": f.question, "ausgang": f.outcome} for f in dossier.party_questions],
            "gruppen": [{
                "key": g["key"], "party": g["party"], "anzahl": g["anzahl"], "von": g["von"], "bis": g["bis"],
                "haltung": haltungen.get(g["key"]),
                "antworten": antworten[g["key"]],
                "zeilen": g["zeilen"][:themenakten_grundlage.ZEILEN_VORAB],
                "weitere": max(len(g["zeilen"]) - themenakten_grundlage.ZEILEN_VORAB, 0),
                # Under questions, a party without a single answer comes last.
            } for g in sorted(gruppen_alle, key=lambda g: bool(dossier.party_questions) and not any(antworten[g["key"]]))],
        }

    # What moved: every announcement of a date or figure as a stroke on the
    # scale of its series; lengths start at zero. The page shows one series at
    # a time, so each has a time axis of its own that fits it closely. A step
    # stands only with a public source, a series only with two steps.
    def _jahr(iso: str) -> float:
        return int(iso[:4]) + (int(iso[5:7]) - 1) / 12 + (int(iso[8:10]) - 1) / 365

    def _shift_href(st: ShiftStep) -> str | None:
        if st.ksinr:
            q = _minutes_source(st.ksinr, st.page)
            return q["href"] if q else None
        return st.source_url or None

    offene_schritte = [(sh, [(st, href) for st in sh.steps if (href := _shift_href(st)) is not None])
                       for sh in dossier.shifts]
    offene_schritte = [(sh, steps) for sh, steps in offene_schritte if len(steps) >= 2]
    verschiebungen: list[dict[str, Any]] = []
    for sh, steps in offene_schritte:
        von, bis = 0.0, max(st.value for st, _ in steps)
        achse: list[dict[str, Any]] = []
        heute = None
        if sh.kind == "dates":
            werte = [x for st, _ in steps for x in (_jahr(st.said), st.value)]
            von, bis = float(math.floor(min(werte))), float(math.ceil(max(werte)))
            schritt = 2 if bis - von <= 14 else 5
            achse = [{"label": str(j), "pos": round((j - von) / (bis - von) * 100, 1)}
                     for j in range(int(von) + 1, int(bis)) if j % schritt == 0]
            jetzt = _jahr(today_d.isoformat())
            heute = round((jetzt - von) / (bis - von) * 100, 1) if von < jetzt < bis else None
        verschiebungen.append({
            "title": sh.title, "art": sh.kind, "hinweis": sh.note or None, "achse": achse, "heute": heute,
            "schritte": [{
                "gesagt": st.said_label, "wert": st.value_label, "href": href,
                "von": round(((_jahr(st.said) if sh.kind == "dates" else 0.0) - von) / (bis - von) * 100, 1),
                "bis": round((st.value - von) / (bis - von) * 100, 1),
                "aktuell": i == len(steps) - 1,
            } for i, (st, href) in enumerate(steps)],
        })

    # The debate: every speech at the curated point, bundled by group. The
    # short text is the automatic summary of the minutes — a paraphrase, never
    # set in quotation marks; the wording of the minutes is fetched on demand
    # (``debate_passages``).
    debatte: dict[str, Any] | None = None
    reden = debate_speeches(store, dossier.debate) if dossier.debate else []
    if dossier.debate and reden:
        deb = dossier.debate
        lead = _lead_of(deb.matter_key) if deb.matter_key else None
        iso = str(reden[0].get("session_date") or "")[:10]
        protokoll = (store.protokoll_urls_fuer([deb.ksinr]).get(deb.ksinr)
                     if hasattr(store, "protokoll_urls_fuer") else None)
        kuratiert = {_party_key(p.party): p for p in deb.positions}
        gruppen: dict[str, dict[str, Any]] = {}
        for r in reden:
            pos = kuratiert.get(_party_key(r["party"]))
            g = gruppen.setdefault(_party_key(r["party"]), {
                "party": r["party"] or "Ohne Fraktion",
                "stance": pos.stance if pos else "",
                "position": pos.text if pos else "",
                "beitraege": [],
            })
            g["beitraege"].append({
                "nr": r["nr"], "name": r["name"], "amt": r["amt"], "text": r["text"],
                "seite": r["seite"],
                "href": f"{protokoll}#page={r['seite']}" if protokoll and r["seite"] else protokoll,
                "wortlaut": bool(r["wortlaut"]),
            })
        rang = {_party_key(p.party): i for i, p in enumerate(deb.positions)}
        debatte = {
            "source_label": " · ".join(x for x in (reden[0].get("committee") or "", _kurz(iso)) if x),
            "href": f"/council/decision?id={int(lead['id'])}" if lead else f"/council/sitzung?ksinr={deb.ksinr}",
            "protokoll_href": protokoll,
            "anzahl": len(reden),
            "gruppen": sorted(gruppen.values(),
                              key=lambda g: rang.get(_party_key(g["party"]), len(rang))),
            "ohne_beitrag": [p for p in debate_silent_groups(store, deb)
                             if _party_key(p) not in gruppen],
        }

    bilder = [b for img in dossier.images if (b := _bild(img)) is not None]
    titelbild = _bild(dossier.images[dossier.title_image]) if dossier.images else None
    bildnachweis = None
    if bilder and dossier.image_credit:
        vorlage = (bild_lead or {}).get("template_number")
        bildnachweis = {
            "text": dossier.image_credit + (f", Anlage zur Vorlage {vorlage}" if vorlage else ""),
            "href": f"/council/decision?id={int(bild_lead['id'])}" if bild_lead else None,
        }

    # "Stand" is the latest thing that has happened. A template on the agenda
    # of a coming session carries that session's date — without the cut-off
    # the page said "Stand 21. Dezember" two days before the meeting.
    today = today_d.isoformat()
    stand = max((d for d in all_dates if d[:10] <= today), default=None)
    public_matter_ids = set(decs_by_mid) | set(open_entries)

    return {
        "grundlage": themenakten_grundlage.counts(store, dossier.key, _public_templates(teilthemen)),
        "key": dossier.key,
        "page_slug": dossier_page_slug(dossier),
        "title": dossier.title,
        "description": dossier.public_description or dossier.description,
        "stand": stand,
        "stand_label": ergebnisse.datum_lang(stand) if stand else None,
        "leitsatz": dossier.public_lead or None,
        "status_label": " · ".join(x for x in status_teile if x) or None,
        "stand_aktuell": status_teile[0] or next((ph["label"] for ph in phasen if ph["aktuell"]), None),
        "bilder": bilder,
        "titelbild": titelbild["nr"] if titelbild else None,
        "bildnachweis": bildnachweis,
        "lage": _place(store, dossier),
        "kurzfassung": list(dossier.public_summary),
        "abschnitte": [{"title": b.title, "text": b.text,
                        "kapitel": ({"key": b.chapter, "title": kapitel_titel[b.chapter]}
                                    if b.chapter in kapitel_titel else None)}
                       for b in dossier.public_blocks],
        "steckbrief": steckbrief,
        "kapitel": kapitel,
        "kapitel_stand_label": _kurz(dossier.chapters_checked) or None,
        "anstehend": anstehend,
        "phasen": phasen,
        "kennzahlen": kennzahlen,
        "debatte": debatte,
        "fraktionen": fraktionen,
        "zeitstrahl": zeitstrahl,
        # For the prompt context only; the response shape does not carry it.
        "meilensteine": meilensteine,
        "projekt_label": dossier.track_label,
        "verschiebungen": verschiebungen,
        "zaehler": {
            "grundakten": len(public_matter_ids),
            "beschluesse": len(all_decisions),
            "pressemitteilungen": len(press_rows),
            "wortbeitraege": len(speech_subtopic),
        },
        "teilthemen": teilthemen,
        "beispielfragen": list(dossier.beispielfragen),
        "beispielfragen_kurz": list(dossier.beispielfragen_kurz or dossier.beispielfragen),
        "frage_zu": dossier.frage_zu or None,
    }


def _public_templates(teilthemen: list[dict[str, Any]]) -> set[str]:
    """The template numbers that stand publicly on the page."""
    return {str(e["template_number"]) for t in teilthemen for e in t["eintraege"] if e.get("template_number")}


def party_lines(store: Any, scope: DossierScope) -> list[dict[str, Any]]:
    """Every line of every party and group on the topic (the reading
    register), for the page to unfold a party — the same public debates the
    page counts."""
    view = public_dossier_view(store, scope)
    return [{"key": g["key"], "zeilen": g["zeilen"]}
            for g in themenakten_grundlage.party_lines(store, scope.dossier.key, _public_templates(view["teilthemen"]))]


def grundlage_lists(store: Any, scope: DossierScope) -> dict[str, list[dict[str, Any]]]:
    """Every debate and every attachment the page was written from (the
    reading register, ``council/themenakten_grundlage.py``) — the same public
    entries the page counts at its foot."""
    view = public_dossier_view(store, scope)
    return themenakten_grundlage.lists(store, scope.dossier.key, _public_templates(view["teilthemen"]))


def milestone_lines(store: Any, scope: DossierScope) -> list[str]:
    """Formatted German milestone lines for page-context prompt blocks."""
    view = public_dossier_view(store, scope)
    out: list[str] = []
    for ms in view["meilensteine"]:
        kopf = ms["date_label"] or "ohne Datum"
        if ms["committee"]:
            kopf += f", {ms['committee']}"
        line = f"{kopf}: „{ms['title']}“"
        if ms["outcome_label"]:
            line += f" — {ms['outcome_label']}"
        if ms["decision_id"]:
            line += f" (Nr. {ms['decision_id']})"
        elif ms["template_number"]:
            line += f" (Vorlage {ms['template_number']})"
        out.append(line)
    return out


def screen_summary(store: Any, scope: DossierScope) -> dict[str, Any]:
    """Compact dossier summary attached to ``screen['themenakte']`` for Lotti's
    page-context prompt block."""
    return {
        "key": scope.dossier.key,
        "title": scope.dossier.title,
        "description": scope.dossier.description,
        "meilensteine": milestone_lines(store, scope),
        # What belongs to the topic, for the judgement whether a question asked
        # on the page means it at all (``qa.analyse_topic_question``).
        "teile": list(dict.fromkeys([ch.title for ch in scope.dossier.chapters]
                                    + [st.label for st in scope.dossier.subtopics])),
    }
