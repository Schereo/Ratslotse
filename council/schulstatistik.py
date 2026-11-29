"""Die Schulstatistik der Stadt — Schüler*innen und Klassen je Schule.

Quelle ist das **Statistische Jahrbuch der Stadt Oldenburg, Kapitel 05**
(Amt für Schule und Bildung, Schulstatistik): Einzel-PDFs je Tabelle, jeweils
**nur das aktuelle Schuljahr**. Dazu kommen die Standorte aus dem Open-Data-
Datensatz „Schulstandorte" (Lizenz dl-de/by-2.0).

Welche der Tabellen je Schule berichten (Stand Ausgabe 2025, Schuljahr 2025/26)
-------------------------------------------------------------------------------

======  ====================================================  ===================
Nr.     Inhalt                                                gelesen
======  ====================================================  ===================
0501    Schulformen: Schüler, Ausländeranteil, Klassen        ja (je Schulform)
0502    Entwicklung der Schullandschaft (Text, Grafik)        nein, keine Zahlen
0502-1  Inklusion, 1. und 5. Jahrgang je Schulform            nein, andere Frage
0503    **28 Grundschulen**: Schüler, Klassen                 ja, je Schule
0503-1  Grundschulen im Ganztag (17 Schulen)                  ja, je Schule
0504    Grundschulen insgesamt, **10 Schuljahre**             ja (je Schulform)
0505    **3 Integrierte Gesamtschulen**                       ja, je Schule
0507-1  **4 Oberschulen**                                     ja, je Schule
0508    **6 Gymnasien** (mit Abendgymnasium)                  ja, je Schule
0509    **Förderschulen** (4 Zeilen, nach Förderschwerpunkt)  ja, je Schule
0510    **8 nichtstädtische** allgemeinbildende Schulen       ja, je Schule
0511    **4 Berufsbildende Schulen**, Voll- und Teilzeit      ja, je Schule
0512    Berufsbildende Schulen nach Berufsfeld                nein (nur Summen)
0513    Lehrkräfte (Summen je Schulart)                       nein, nicht je Schule
0514–   Hochschulen, Studierende, Musikschule                 nein, keine Schulen
0528
======  ====================================================  ===================

**Die Grenze, die alles Weitere bestimmt:** Jede Ausgabe führt je Schule nur
das *aktuelle* Schuljahr. Eine Zeitreihe je Schule gibt es deshalb erst, wenn
mehrere Ausgaben vorliegen — und die Stadt hält keine alten online (die
Adresse trägt den Jahrgang: ``0503-2025-az.pdf``; 0503-2024 ist ein 404).
``scripts/archive_statistik.py`` sichert seit 08/2026 täglich jede Ausgabe;
dieses Modul liest **alle** und legt sie zusammen, so wie
``council/steuertabellen.py`` es für die Steuertabellen tut. Die Reihe je
Schule wächst damit um ein Schuljahr je Ausgabe. Die einzige echte Zeitreihe
der Quelle ist Tabelle 0504 — die Grundschulen *zusammen*, zehn Schuljahre.

Die Proben — was nicht aufgeht, wird nicht gespeichert
-------------------------------------------------------
* **Summenzeile.** Die Schulen einer Tabelle ergeben ihre Summenzeile (und
  jede „Zwischensumme a bis b" ihre Zeilen) — für Schüler und Klassen.
* **Schulform gegen Übersicht (0501).** Die Summe der Schulen einer Schulform
  trifft deren Zeile in Tabelle 0501, die auf einem anderen Blatt steht.
* **Reihe gegen Einzeltabelle (0504).** Das jüngste Schuljahr der Reihe ist
  die Summe der Grundschulen aus 0503.
* **Ganztag gegen Einzeltabelle (0503-1).** Die Schülerzahl dort ist die aus
  0503 für dieselbe Schule, der Prozentsatz ist nachgerechnet.
* **Voll- und Teilzeit (0511).** Beide ergeben die Gesamtzahl der Zeile.
* **Überlappung.** Steht ein Schuljahr in zwei Ausgaben, nennen beide dieselben
  Zahlen. Weicht eine ab, wird das Schuljahr dieser Schule **nicht**
  gespeichert und der Fall gemeldet.
* **Zuordnung.** Jeder Schulname einer Tabelle steht in der kuratierten
  Liste :data:`SCHULEN`. Ein Name, der dort fehlt (neue Schule, Umbenennung),
  verwirft die Tabelle — statt eine Schule stillschweigend zu verlieren oder
  zu raten.

Warum „kuratiert"
-----------------
Die Namen schwanken: Tabelle 0503 schreibt „Dietrichsfeld", Tabelle 0503-1
„Drietrichsfeld"; „Eversten" heißt in 0503 die katholische Grundschule, in
0507-1 und 0508 aber die Oberschule und das Gymnasium; „Bürgeresch²" trägt eine
Fußnotenziffer. Der Abgleich läuft deshalb **je Schulform** über die Liste
unten und nie über eine Ähnlichkeit.

Personen
--------
Es werden keine Namen von Schulleitungen oder anderen Personen gespeichert,
auch keine Telefonnummern oder E-Mail-Adressen der Schulen — der Standort ist
Adresse und Koordinate.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from council import schulden

# --- Woher die Tabellen kommen ----------------------------------------------

#: Die Übersichtsseite des Statistischen Jahrbuchs (aus ``council/schulden``
#: importiert statt abgeschrieben — zwei Kopien derselben Adresse laufen
#: auseinander).
JAHRBUCH_URL = schulden.JAHRBUCH_URL

#: Wo die PDFs liegen; ``<Basis><Dateiname>`` ist ihre Adresse. Der Archivordner
#: heißt wie der Dateiname, die Adresse ist daraus also wieder herstellbar.
DATEI_BASIS = ("https://www.oldenburg.de/fileadmin/oldenburg/Benutzer/Dateien/"
               "40_Stadtplanungsamt/402_Geo_und_Daten/Statistik/")


@dataclass(frozen=True)
class Blatt:
    """Ein PDF des Jahrbuchs mit den Tabellen, die darauf stehen."""

    #: Kurzname für Meldungen.
    name: str
    #: Muster auf den Ordnernamen im Archiv (``archiv.neueste_je_datei``).
    #: Der Jahrgang steht als vier Ziffern im Namen, deshalb ``[0-9]``: Nur so
    #: trennt ``0503-2025-az.pdf`` sich von ``0503-1-2025-az.pdf``.
    archiv: str
    #: Linkmuster auf der Übersichtsseite (Groß-/Kleinschreibung egal — die
    #: Stadt schreibt „az" und „AZ" durcheinander).
    link: re.Pattern
    #: Hinterlegte Adresse, wenn die Übersichtsseite den Link nicht mehr führt.
    vorgabe: str
    tabellen: tuple[str, ...]


BLAETTER: tuple[Blatt, ...] = (
    Blatt("0501-0502", "0501-0502-[0-9][0-9][0-9][0-9]-*.pdf",
          re.compile(r'href="([^"]*/0501-0502-[^"]*\.pdf)"', re.I),
          DATEI_BASIS + "0501-0502-2025-az.pdf", ("0501",)),
    Blatt("0503", "0503-[0-9][0-9][0-9][0-9]-*.pdf",
          re.compile(r'href="([^"]*/0503-\d{4}-[^"]*\.pdf)"', re.I),
          DATEI_BASIS + "0503-2025-az.pdf", ("0503",)),
    Blatt("0503-1", "0503-1-[0-9][0-9][0-9][0-9]-*.pdf",
          re.compile(r'href="([^"]*/0503-1-[^"]*\.pdf)"', re.I),
          DATEI_BASIS + "0503-1-2025-az.pdf", ("0503-1",)),
    Blatt("0504-0505", "0504-0505-[0-9][0-9][0-9][0-9]-*.pdf",
          re.compile(r'href="([^"]*/0504-0505-[^"]*\.pdf)"', re.I),
          DATEI_BASIS + "0504-0505-2025-az.pdf", ("0504", "0505")),
    Blatt("0507-1-0508", "0507-1-0508-[0-9][0-9][0-9][0-9]-*.pdf",
          re.compile(r'href="([^"]*/0507-1-0508-[^"]*\.pdf)"', re.I),
          DATEI_BASIS + "0507-1-0508-2025-az.pdf", ("0507-1", "0508")),
    Blatt("0509-0510", "0509-0510-[0-9][0-9][0-9][0-9]-*.pdf",
          re.compile(r'href="([^"]*/0509-0510-[^"]*\.pdf)"', re.I),
          DATEI_BASIS + "0509-0510-2025-az.pdf", ("0509", "0510")),
    Blatt("0511-0512", "0511-0512-[0-9][0-9][0-9][0-9]-*.pdf",
          re.compile(r'href="([^"]*/0511-0512-[^"]*\.pdf)"', re.I),
          DATEI_BASIS + "0511-0512-2025-az.pdf", ("0511",)),
)

#: Die Tabellen, die dieses Modul liest.
TABELLEN: tuple[str, ...] = ("0501", "0503", "0503-1", "0504", "0505", "0507-1",
                             "0508", "0509", "0510", "0511")

# --- Schulformen ------------------------------------------------------------

#: Schlüssel → Bezeichnung im Singular, so wie ein Mensch sie nennt.
FORMEN: dict[str, str] = {
    "primary": "Grundschule",
    "comprehensive": "Integrierte Gesamtschule",
    "lower_secondary": "Oberschule",
    "academic": "Gymnasium",
    "special_needs": "Förderschule",
    "nonmunicipal": "Nichtstädtische allgemeinbildende Schule",
    "vocational": "Berufsbildende Schule",
}

#: Dieselbe Liste im Plural — die Zeilen der Übersichtstabelle 0501 und die
#: Überschriften der Bausteine.
FORMEN_PLURAL: dict[str, str] = {
    "primary": "Grundschulen",
    "comprehensive": "Integrierte Gesamtschulen",
    "lower_secondary": "Oberschulen",
    "academic": "Gymnasien",
    "special_needs": "Förderschulen",
    "nonmunicipal": "Nichtstädtische allgemeinbildende Schulen",
    "vocational": "Berufsbildende Schulen",
}

#: Tabelle → Schulform, deren Schulen sie führt.
TABELLE_FORM: dict[str, str] = {
    "0503": "primary", "0503-1": "primary", "0505": "comprehensive",
    "0507-1": "lower_secondary", "0508": "academic", "0509": "special_needs",
    "0510": "nonmunicipal", "0511": "vocational",
}

#: Tabellen mit je einer Zeile je Schule und genau Schüler/Klassen.
_SCHULTABELLEN = ("0503", "0505", "0507-1", "0508", "0509", "0510")


# --- Die Schulen ------------------------------------------------------------

@dataclass(frozen=True)
class Schule:
    slug: str
    form: str
    #: Der Name, unter dem die Schule angezeigt wird.
    name: str
    #: Wie die Jahrbuch-Tabellen sie nennen — alle Schreibweisen, je Schulform
    #: eindeutig. Verglichen wird nach :func:`norm`.
    namen: tuple[str, ...]
    #: Wörter und Wortgruppen, an denen eine Frage die Schule erkennt
    #: (gefaltet: kleinbuchstaben, ``ae/oe/ue/ss``).
    schluessel: tuple[str, ...]
    #: Die Namen im Open-Data-Datensatz „Schulstandorte" — jede Zeile dort ist
    #: ein Standort (auch Außenstellen).
    standorte: tuple[str, ...] = ()


def _s(slug, form, name, namen, schluessel, standorte=()):
    return Schule(slug, form, name, tuple(namen), tuple(schluessel), tuple(standorte))


#: **Die kuratierte Liste.** Eine Schule, die hier fehlt, wird nicht gespeichert
#: — die Summenprobe der Tabelle reißt, und die Meldung nennt den Namen.
#:
#: Zuordnung der Standorte: nur, wo der Name im Datensatz dieselbe Schule
#: meint. Bei „Heilpädagogischer Zweig Waldorfschule" (Jahrbuch) gegen
#: „Förderschulzweig der Freien Waldorfschule" (Open Data) trägt die Zuordnung
#: die Fußnote von Tabelle 0510 (beide in Trägerschaft des Waldorfschulvereins)
#: und der Standort Stedinger Straße; ein Namensgleichnis ist sie nicht.
SCHULEN: tuple[Schule, ...] = (
    # --- Grundschulen (0503, 0503-1) ---
    _s("gs-alexandersfeld", "primary", "Grundschule Alexandersfeld",
       ["Alexandersfeld"], ["alexandersfeld"], ["GS Alexandersfeld"]),
    _s("gs-auf-der-wunderburg", "primary", "Grundschule Auf der Wunderburg",
       ["Auf der Wunderburg"], ["wunderburg"], ["GS Auf der Wunderburg"]),
    _s("gs-babenend", "primary", "Grundschule Babenend",
       ["Babenend"], ["babenend"], ["GS Babenend"]),
    _s("gs-bloherfelde", "primary", "Grundschule Bloherfelde",
       ["Bloherfelde"], ["bloherfelde"], ["GS Bloherfelde"]),
    _s("gs-buemmerstede", "primary", "Grundschule Bümmerstede",
       ["Bümmerstede"], ["buemmerstede"], ["GS Bümmerstede"]),
    _s("gs-buergeresch", "primary", "Grundschule Bürgeresch",
       ["Bürgeresch"], ["buergeresch"], ["GS Bürgeresch"]),
    # 0503 schreibt „Dietrichsfeld", 0503-1 „Drietrichsfeld" (Tippfehler).
    _s("gs-dietrichsfeld", "primary", "Grundschule Dietrichsfeld",
       ["Dietrichsfeld", "Drietrichsfeld"], ["dietrichsfeld", "drietrichsfeld"],
       ["GS Dietrichsfeld"]),
    _s("gs-donnerschwee", "primary", "Grundschule Donnerschwee",
       ["Donnerschwee"], ["donnerschwee"], ["GS Donnerschwee"]),
    _s("gs-drielake", "primary", "Grundschule Drielake",
       ["Drielake"], ["drielake"], ["GS Drielake"]),
    _s("gs-etzhorn", "primary", "Grundschule Etzhorn",
       ["Etzhorn"], ["etzhorn"], ["GS Etzhorn"]),
    _s("gs-haarentor", "primary", "Grundschule Haarentor",
       ["Haarentor"], ["haarentor"], ["GS Haarentor"]),
    _s("gs-heiligengeisttor", "primary", "Grundschule Heiligengeisttor",
       ["Heiligengeisttor"], ["heiligengeisttor"], ["GS Heiligengeisttor"]),
    _s("gs-hermann-ehlers", "primary", "Hermann-Ehlers-Schule (Grundschule)",
       ["Hermann-Ehlers-Schule"], ["hermann ehlers"], ["GS Hermann-Ehlers-Schule"]),
    _s("gs-hogenkamp", "primary", "Grundschule Hogenkamp",
       ["Hogenkamp"], ["hogenkamp"], ["GS Hogenkamp"]),
    _s("gs-klingenbergstrasse", "primary", "Grundschule Klingenbergstraße",
       ["Klingenbergstraße"], ["klingenbergstrasse"], ["GS Klingenbergstraße"]),
    _s("gs-kreyenbrueck", "primary", "Grundschule Kreyenbrück",
       ["Kreyenbrück"], ["kreyenbrueck"], ["GS Kreyenbrück"]),
    _s("gs-krusenbusch", "primary", "Grundschule Krusenbusch",
       ["Krusenbusch"], ["krusenbusch"], ["GS Krusenbusch"]),
    _s("gs-nadorst", "primary", "Grundschule Nadorst",
       ["Nadorst"], ["nadorst"], ["GS Nadorst"]),
    _s("gs-ofenerdiek", "primary", "Grundschule Ofenerdiek",
       ["Ofenerdiek"], ["ofenerdiek"], ["GS Ofenerdiek"]),
    _s("gs-ohmstede", "primary", "Grundschule Ohmstede",
       ["Ohmstede"], ["ohmstede"], ["GS Ohmstede"]),
    _s("gs-paul-maar", "primary", "Paul-Maar-Schule (Grundschule)",
       ["Paul-Maar-Schule"], ["paul maar"], ["GS Paul-Maar-Schule"]),
    _s("gs-roewekamp", "primary", "Grundschule Röwekamp",
       ["Röwekamp"], ["roewekamp"], ["GS Röwekamp"]),
    _s("gs-staakenweg", "primary", "Grundschule Staakenweg",
       ["Staakenweg"], ["staakenweg"], ["GS Staakenweg"]),
    _s("gs-wallschule", "primary", "Wallschule (Grundschule)",
       ["Wallschule"], ["wallschule"], ["GS Wallschule"]),
    _s("gs-wechloy", "primary", "Grundschule Wechloy",
       ["Wechloy"], ["wechloy"], ["GS Wechloy"]),
    # Katholische Grundschulen (Zwischensumme 26 bis 28 in 0503).
    _s("gs-eversten", "primary", "Katholische Grundschule Eversten",
       ["Eversten"], ["eversten"], ["Kath. GS Eversten"]),
    _s("gs-harlingerstrasse", "primary", "Katholische Grundschule Harlingerstraße",
       ["Harlingerstraße", "Harlingerstraße (katholische Grundschule)"],
       ["harlingerstrasse"], ["Kath. GS Harlingerstraße"]),
    _s("gs-unter-dem-regenbogen", "primary", "Katholische Grundschule Unter dem Regenbogen",
       ["Unter dem Regenbogen"], ["regenbogen"], ["Kath. GS Unter dem Regenbogen"]),
    # --- Integrierte Gesamtschulen (0505) ---
    _s("igs-floetenteich", "comprehensive", "IGS Flötenteich",
       ["Integrierte Gesamtschule Flötenteich"], ["floetenteich"],
       ["IGS Flötenteich"]),
    _s("igs-helene-lange", "comprehensive", "IGS Helene-Lange-Schule",
       ["Helene-Lange-Schule"], ["helene lange"], ["IGS Helene-Lange-Schule"]),
    _s("igs-kreyenbrueck", "comprehensive", "IGS Kreyenbrück",
       ["Integrierte Gesamtschule Kreyenbrück"], ["kreyenbrueck"],
       ["IGS Kreyenbrück", "Außenstelle IGS Kreyenbrück"]),
    # --- Oberschulen (0507-1) ---
    _s("obs-alexanderstrasse", "lower_secondary", "Oberschule Alexanderstraße",
       ["Oberschule Alexanderstraße"], ["alexanderstrasse"], ["OBS Alexanderstraße"]),
    _s("obs-eversten", "lower_secondary", "Oberschule Eversten",
       ["Oberschule Eversten"], ["eversten"], ["OBS Eversten"]),
    _s("obs-ofenerdiek", "lower_secondary", "Oberschule Ofenerdiek",
       ["Oberschule Ofenerdiek"], ["ofenerdiek"], ["OBS Ofenerdiek"]),
    _s("obs-osternburg", "lower_secondary", "Oberschule Osternburg",
       ["Oberschule Osternburg"], ["osternburg"], ["OBS Osternburg"]),
    # --- Gymnasien (0508) ---
    _s("gym-abendgymnasium", "academic", "Abendgymnasium",
       ["Abendgymnasium"], ["abendgymnasium"], ["Abendgymnasium"]),
    # „Außenstelle Altes Gymnasium Oldenburg" ist ein Standort des Alten
    # Gymnasiums nach dem Namen im Datensatz.
    _s("gym-altes", "academic", "Altes Gymnasium",
       ["Altes Gymnasium"], ["altes gymnasium"],
       ["Altes Gymnasium Oldenburg", "Außenstelle Altes Gymnasium Oldenburg"]),
    _s("gym-caecilienschule", "academic", "Cäcilienschule",
       ["Cäcilienschule"], ["caecilienschule"], ["Cäcilienschule"]),
    # Tabelle 0508 nennt die Außenstellen von Gymnasium Eversten (an der
    # Oberschule Eversten) und Herbartgymnasium (Hauptstraße) selbst.
    _s("gym-eversten", "academic", "Gymnasium Eversten",
       ["Gymnasium Eversten"], ["gymnasium eversten", "eversten"],
       ["Gymnasium Eversten", "Außenstelle Gymnasium Eversten"]),
    _s("gym-herbart", "academic", "Herbartgymnasium",
       ["Herbartgymnasium"], ["herbartgymnasium", "herbart"],
       ["Herbartgymnasium", "Außenstelle Herbartgymnasium"]),
    _s("gym-neues", "academic", "Neues Gymnasium",
       ["Neues Gymnasium"], ["neues gymnasium"], ["Neues Gymnasium"]),
    # --- Förderschulen (0509) ---
    _s("foe-kleiststrasse", "special_needs", "Schule an der Kleiststraße",
       ["Schule an der Kleiststraße"], ["kleiststrasse"],
       ["Schule an der Kleiststraße"]),
    _s("foe-borchersweg", "special_needs", "Schule Borchersweg",
       ["Schule Borchersweg"], ["borchersweg"], ["Schule Borchersweg"]),
    _s("foe-sandkruger-strasse", "special_needs", "Schule Sandkruger Straße",
       ["Schule Sandkruger Straße"], ["sandkruger"], ["Schule Sandkruger Straße"]),
    # Keine Schule, sondern Klassen an der Grundschule Bürgeresch — ohne
    # eigenen Standort im Datensatz (und keine Zuordnung geraten).
    _s("foe-sprache-buergeresch", "special_needs",
       "Förderklassen Sprache an der Grundschule Bürgeresch",
       ["Förderklassen Sprache Grundschule Bürgeresch"],
       ["foerderklassen sprache"]),
    # --- Nichtstädtische allgemeinbildende Schulen (0510) ---
    _s("ns-paulusschule", "nonmunicipal", "Paulusschule",
       ["Paulusschule"], ["paulusschule", "paulus schule"], ["Paulus-Schule"]),
    _s("ns-graf-anton-guenther", "nonmunicipal", "Graf-Anton-Günther-Schule",
       ["Graf-Anton-Günther-Schule"], ["graf anton guenther"],
       ["Graf-Anton-Günther-Schule"]),
    _s("ns-liebfrauenschule", "nonmunicipal", "Liebfrauenschule",
       ["Liebfrauenschule"], ["liebfrauenschule"], ["Liebfrauenschule"]),
    _s("ns-waldorfschule", "nonmunicipal", "Freie Waldorfschule",
       ["Freie Waldorfschule"], ["waldorfschule", "waldorf"],
       ["Freie Waldorfschule"]),
    _s("ns-waldorf-foerderzweig", "nonmunicipal",
       "Heilpädagogischer Zweig der Waldorfschule",
       ["Heilpädagogischer Zweig Waldorfschule"],
       ["heilpaedagogischer zweig", "foerderschulzweig"],
       ["Förderschulzweig der Freien Waldorfschule"]),
    _s("ns-lbz-hoergeschaedigte", "nonmunicipal",
       "Landesbildungszentrum für Hörgeschädigte",
       ["Landesbildungszentrum für Hörgeschädigte"],
       ["landesbildungszentrum", "hoergeschaedigte"],
       ["Landesbildungszentrum für Hörgeschädigte"]),
    _s("ns-oldenburg-kolleg", "nonmunicipal", "Oldenburg-Kolleg",
       ["Oldenburg-Kolleg"], ["oldenburg kolleg"], ["Oldenburg-Kolleg"]),
    _s("ns-freie-schule", "nonmunicipal", "Freie Schule Oldenburg",
       ["Freie Schule Oldenburg"], ["freie schule"], ["Freie Schule Oldenburg"]),
    # --- Berufsbildende Schulen (0511) ---
    _s("bbs-haarentor", "vocational", "Berufsbildende Schulen Haarentor",
       ["Berufsbildende Schulen Haarentor"], ["haarentor"], ["BBS Haarentor"]),
    # Zwei Standorte im Datensatz, ohne Angabe, welcher der Hauptsitz ist —
    # beide werden geführt, keiner als „der" Standort.
    _s("bbs-3", "vocational", "Berufsbildende Schulen 3",
       ["Berufsbildende Schulen 3"], ["bbs 3", "bbs iii", "berufsbildende schulen 3"],
       ["BBS III Ammerländer Heerstraße", "BBS III Maastrichter Straße"]),
    _s("bbs-wechloy", "vocational", "Berufsbildende Schulen Wechloy",
       ["Berufsbildende Schulen Wechloy"], ["wechloy"], ["BBS Wechloy"]),
    # Die Tabelle bricht den Namen um („… für Technik" / „und Gestaltung").
    _s("bbs-bztg", "vocational", "Bildungszentrum für Technik und Gestaltung",
       ["Bildungszentrum für Technik und Gestaltung",
        "Bildungszentrum für Technik"], ["bildungszentrum", "bztg"],
       ["Bildungszentrum für Technik und Gestaltung (BZTG) Ehnernstraße",
        "Bildungszentrum für Technik und Gestaltung (BZTG) Straßburger Straße"]),
)

SCHULE: dict[str, Schule] = {s.slug: s for s in SCHULEN}
assert len(SCHULE) == len(SCHULEN), "doppelter Slug in SCHULEN"


#: Die Themen-Seiten (``council_entities.slug``), die eine Schule meinen →
#: Slug der Schule. Von Hand geführt: Die Themen entstehen aus den Beschlüssen
#: (Modell-Extraktion), ihre Namen schwanken („Integrierte Gesamtschule
#: Kreyenbrück" und „IGS Kreyenbrück" sind zwei Einträge, einer davon als Alias
#: zusammengeführt). Eine Seite, die hier fehlt, zeigt den Block nicht — es
#: gibt keinen Namensabgleich, der eine falsche Schule an ein Thema hängt.
#: Bewusst nicht dabei: „Förderschule Lernen" (2021/22 ausgelaufen),
#: „Grundschule Fliegerhorst" und „Schule am Bürgerbusch" (stehen nicht in der
#: Schulstatistik 2025/26) und alles, was keine einzelne Schule ist.
THEMEN: dict[str, str] = {
    "altes-gymnasium": "gym-altes",
    "bbs-haarentor": "bbs-haarentor",
    "berufsbildende-schulen-3": "bbs-3",
    "caecilienschule": "gym-caecilienschule",
    "grundschule-auf-der-wunderburg": "gs-auf-der-wunderburg",
    "grundschule-buergeresch": "gs-buergeresch",
    "grundschule-dietrichsfeld": "gs-dietrichsfeld",
    "grundschule-hogenkamp": "gs-hogenkamp",
    "grundschule-kreyenbrueck": "gs-kreyenbrueck",
    "grundschule-ohmstede": "gs-ohmstede",
    "grundschule-roewekamp": "gs-roewekamp",
    "grundschule-wechloy": "gs-wechloy",
    "gymnasium-eversten": "gym-eversten",
    "helene-lange-schule": "igs-helene-lange",
    "herbartgymnasium": "gym-herbart",
    "hermann-ehlers-schule": "gs-hermann-ehlers",
    "igs-floetenteich": "igs-floetenteich",
    "igs-kreyenbrueck": "igs-kreyenbrueck",
    "integrierte-gesamtschule-kreyenbrueck": "igs-kreyenbrueck",
    "oberschule-alexanderstrasse": "obs-alexanderstrasse",
    "oberschule-eversten": "obs-eversten",
    "oberschule-ofenerdiek": "obs-ofenerdiek",
    "oberschule-osternburg": "obs-osternburg",
    "schule-an-der-kleiststrasse": "foe-kleiststrasse",
    "schule-sandkruger-strasse": "foe-sandkruger-strasse",
}


def norm(text: str) -> str:
    """Name → Vergleichsform: ohne Fußnotenziffer, klein, Umlaute aufgelöst.

    Die Fußnote hängt in den PDFs am Namen: „Bürgeresch²" als Hochzahl,
    „Helene-Lange-Schule2" als nackte Ziffer. Gestrichen wird nur eine Ziffer,
    die **direkt an einem Buchstaben** klebt — „Berufsbildende Schulen 3" mit
    Leerzeichen bleibt, wie es ist."""
    text = unicodedata.normalize("NFC", text).strip().lstrip(".")
    text = re.sub(r"[¹²³⁰⁴⁵⁶⁷⁸⁹]+$", "", text).strip()
    text = re.sub(r"(?<=[A-Za-zÄÖÜäöüß)])\d$", "", text).strip()
    text = text.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def _name_index() -> dict[tuple[str, str], str]:
    ind: dict[tuple[str, str], str] = {}
    for s in SCHULEN:
        for n in s.namen:
            key = (s.form, norm(n))
            assert key not in ind, f"Name doppelt in SCHULEN: {key}"
            ind[key] = s.slug
    return ind


_NAMEN = _name_index()


def schule_zu_namen(form: str, name: str) -> str | None:
    """Der Slug zu einem gedruckten Schulnamen — je Schulform, sonst ``None``."""
    return _NAMEN.get((form, norm(name)))


def schulen_der_form(form: str) -> list[Schule]:
    return [s for s in SCHULEN if s.form == form]


# --- Zahlen und Zeilen ------------------------------------------------------

_ZAHL = re.compile(r"^-?\d{1,3}(?:\.\d{3})*(?:,\d+)?%?$|^-?\d+(?:,\d+)?%?$")
_UEBERSCHRIFT = re.compile(
    r"^\s*(?P<nr>0501|0503-1|0503|0504|0505|0507-1|0508|0509|0510|0511)\s{2,}\S")
_NUMMER = re.compile(r"^(\d{1,2})\s+(?=\D)")
_SUMME = re.compile(r"^(?:zwischen)?summe\b", re.I)


def zahl(feld: str) -> float | int:
    """„5.578" → 5578, „20,7" → 20.7, „80,4%" → 80.4."""
    t = feld.replace("%", "").replace(".", "")
    if "," in t:
        return float(t.replace(",", "."))
    return int(t)


def _zeile(zeile: str) -> tuple[str, list[float | int]] | None:
    """Eine Tabellenzeile → ``(Name, Zahlen)``; ``None``, wenn keine Zahl hinten steht.

    Das Layout des PDF trennt Spalten mit mehreren Leerzeichen; die Zahlen
    stehen am Zeilenende, der Name davor."""
    teile = re.split(r"\s{2,}", zeile.strip())
    zahlen: list[str] = []
    while teile:
        t = teile[-1]
        if _ZAHL.match(t):
            zahlen.insert(0, t)
            teile.pop()
        elif len(teile) > 1 and all(_ZAHL.match(p) for p in t.split(" ")):
            zahlen[0:0] = t.split(" ")
            teile.pop()
        else:
            break
    if not zahlen or not teile:
        return None
    return " ".join(teile), [zahl(z) for z in zahlen]


def blocke(text: str) -> dict[str, list[str]]:
    """Die Tabellen eines Blatts: ``{nr: [Zeilen]}`` von der Überschrift bis
    zur „Quelle:"-Zeile (ausschließlich). Ein Blatt trägt eine oder zwei."""
    aus: dict[str, list[str]] = {}
    nr: str | None = None
    for zeile in text.splitlines():
        if not zeile.strip():
            continue
        m = _UEBERSCHRIFT.match(zeile)
        if m:
            nr = str(m.group("nr"))
            aus[nr] = [zeile]
            continue
        if nr is None:
            continue
        if zeile.strip().startswith("Quelle"):
            nr = None
            continue
        aus[nr].append(zeile)
    return aus


def schuljahr(zeilen: list[str]) -> int | None:
    """Der Beginn des Schuljahrs aus der Überschrift — „im Schuljahr 2025/2026"
    steht teils erst in der zweiten Zeile. ``None``, wenn nicht eindeutig
    (oder wenn das Folgejahr nicht stimmt)."""
    kopf = " ".join(zeilen[:4])
    treffer = {(int(a), int(b)) for a, b in
               re.findall(r"Schuljahr\s+(\d{4})/(\d{4})", kopf)}
    if len(treffer) != 1:
        return None
    a, b = next(iter(treffer))
    return a if b == a + 1 else None


@dataclass
class Tabelle:
    nr: str
    year: int | None = None
    #: Zeilen je Schule (``slug``, ``name``, ``pupils``, ``classes`` …); bei
    #: 0501 je Schulform (``form``), bei 0504 je Schuljahr (``year``).
    zeilen: list[dict] = field(default_factory=list)
    #: Die Summenzeile der Tabelle, falls sie eine hat.
    summe: dict | None = None
    proben: list[str] = field(default_factory=list)
    #: Gründe, aus denen die Tabelle verworfen wurde (leer = in Ordnung).
    fehler: list[str] = field(default_factory=list)
    #: Messwerte der Proben für den Herkunftsnachweis.
    messung: list[str] = field(default_factory=list)
    #: „Zwischensumme a bis b“-Zeilen: (Name, von, bis, Zahlen).
    zwischen: list[tuple[str, int, int, dict]] = field(default_factory=list)


# --- Die Schultabellen --------------------------------------------------------

def _lies_schulzeilen(nr: str, zeilen: list[str], t: Tabelle, felder: tuple[str, ...]) -> None:
    """Die Zeilen je Schule: Name zuordnen, Zahlen den ``felder`` geben."""
    form = TABELLE_FORM[nr]
    gesehen: set[str] = set()
    for roh in zeilen[1:]:
        z = _zeile(roh)
        if z is None:
            continue
        name, werte = z
        if len(werte) != len(felder):
            # Eine Fußzeile mit Zahlen („Die Klassenstärke beträgt 20,3 …") hat
            # nie die Spaltenzahl der Tabelle; alles andere ist eine Ausgabe
            # mit anderem Aufbau.
            if _SUMME.match(name) or schule_zu_namen(form, _ohne_nr(name)[1]) or \
                    re.match(r"^\d{1,2}\s", name):
                t.fehler.append(f"Zeile „{name}“ hat {len(werte)} Zahlen statt "
                                f"{len(felder)} — die Tabelle ist anders gebaut als bisher.")
            continue
        row: dict[str, Any] = dict(zip(felder, werte))
        if _SUMME.match(name) or name.lower().startswith("alle "):
            zw = re.search(r"(\d+)\s+bis\s+(\d+)", name)
            if name.lower().startswith("zwischen") and zw:
                t.zwischen.append((name, int(zw.group(1)), int(zw.group(2)), row))
            else:
                t.summe = row
            continue
        nummer, rein = _ohne_nr(name)
        slug = schule_zu_namen(form, rein)
        if slug is None:
            t.fehler.append(f"Schule nicht in der Liste (council/schulstatistik.SCHULEN): "
                            f"„{rein}“")
            continue
        if slug in gesehen:
            t.fehler.append(f"Schule doppelt in der Tabelle: „{rein}“")
            continue
        gesehen.add(slug)
        row.update(slug=slug, name=SCHULE[slug].name, printed=rein, no=nummer)
        t.zeilen.append(row)


def _ohne_nr(name: str) -> tuple[int | None, str]:
    m = _NUMMER.match(name)
    if m:
        return int(m.group(1)), name[m.end():].strip()
    return None, name.strip()


def _summenprobe(t: Tabelle, felder: tuple[str, ...]) -> None:
    """Die Schulen ergeben die Summenzeile — und jede „Zwischensumme a bis b"."""
    if t.summe is None:
        t.fehler.append("Die Tabelle hat keine Summenzeile — ohne sie lässt sich nichts prüfen.")
        return
    for f in felder:
        s = sum(r[f] for r in t.zeilen)
        if s != t.summe[f]:
            t.fehler.append(f"Summenprobe gerissen: Schulen ergeben {s} {f}, "
                            f"die Summenzeile nennt {t.summe[f]}.")
    for name, von, bis, row in t.zwischen:
        teil = [r for r in t.zeilen if r.get("no") and von <= r["no"] <= bis]
        for f in felder:
            s = sum(r[f] for r in teil)
            if s != row[f]:
                t.fehler.append(f"Zwischensumme „{name}“ gerissen: {s} {f} gegen {row[f]}.")
    if not t.fehler:
        t.proben.append("school_total_row")
        t.messung.append(
            f"{len(t.zeilen)} Schulen = Summenzeile ({t.summe['pupils']} Schüler*innen"
            + (f", {t.summe['classes']} Klassen" if "classes" in felder else "") + ")")


def lies_schultabelle(nr: str, zeilen: list[str]) -> Tabelle:
    """0503, 0505, 0507-1, 0508, 0509, 0510: Schule, Schüler, Klassen."""
    t = Tabelle(nr, year=schuljahr(zeilen))
    if t.year is None:
        t.fehler.append("Das Schuljahr in der Überschrift ist nicht eindeutig.")
    felder = ("pupils", "classes")
    _lies_schulzeilen(nr, zeilen, t, felder)
    if not t.fehler:
        _summenprobe(t, felder)
    return t


def lies_0503_1(zeilen: list[str]) -> Tabelle:
    """Grundschulen im Ganztag: Schüler, davon im Ganztag, Prozent."""
    t = Tabelle("0503-1", year=schuljahr(zeilen))
    if t.year is None:
        t.fehler.append("Das Schuljahr in der Überschrift ist nicht eindeutig.")
    felder = ("pupils", "ganztag", "share")
    _lies_schulzeilen("0503-1", zeilen, t, felder)
    if t.fehler:
        return t
    if t.summe is None:
        t.fehler.append("Die Tabelle hat keine Summenzeile — ohne sie lässt sich nichts prüfen.")
        return t
    for f in ("pupils", "ganztag"):
        s = sum(r[f] for r in t.zeilen)
        if s != t.summe[f]:
            t.fehler.append(f"Summenprobe gerissen: Schulen ergeben {s} ({f}), "
                            f"die Zeile „alle Ganztagsgrundschulen“ nennt {t.summe[f]}.")
    for r in t.zeilen + [t.summe]:
        if r["pupils"] and abs(round(r["ganztag"] / r["pupils"] * 100, 1) - r["share"]) > 0.051:
            t.fehler.append(f"Prozentprobe gerissen bei „{r.get('printed', 'alle')}“: "
                            f"{r['ganztag']}/{r['pupils']} ≠ {r['share']} %.")
    if not t.fehler:
        t.proben += ["school_total_row", "school_share_check"]
        t.messung.append(f"{len(t.zeilen)} Ganztagsschulen = Zeile „alle Ganztagsgrundschulen“ "
                         f"({t.summe['pupils']} Schüler*innen, {t.summe['ganztag']} im Ganztag)")
    return t


def lies_0511(zeilen: list[str]) -> Tabelle:
    """Berufsbildende Schulen: gesamt, davon Vollzeit, davon Teilzeit."""
    t = Tabelle("0511", year=schuljahr(zeilen))
    if t.year is None:
        t.fehler.append("Das Schuljahr in der Überschrift ist nicht eindeutig.")
    felder = ("pupils", "classes", "fulltime", "fulltime_classes",
              "parttime", "parttime_classes")
    _lies_schulzeilen("0511", zeilen, t, felder)
    if t.fehler:
        return t
    _summenprobe(t, ("pupils", "classes"))
    for r in t.zeilen + ([t.summe] if t.summe else []):
        if r["fulltime"] + r["parttime"] != r["pupils"] or \
                r["fulltime_classes"] + r["parttime_classes"] != r["classes"]:
            t.fehler.append(f"Voll- plus Teilzeit ergibt nicht die Gesamtzahl bei "
                            f"„{r.get('printed', 'Summe')}“.")
    if not t.fehler:
        t.proben.append("school_track_split")
    return t


# --- Tabelle 0501: die Schulformen -------------------------------------------

_FORM_NACH_ZEILE = {norm(v): k for k, v in FORMEN_PLURAL.items()}


def lies_0501(zeilen: list[str]) -> Tabelle:
    """Übersicht je Schulform: Schüler, davon Ausländer*innen, Prozent, Klassen."""
    t = Tabelle("0501", year=schuljahr(zeilen))
    if t.year is None:
        t.fehler.append("Das Schuljahr in der Überschrift ist nicht eindeutig.")
    felder = ("pupils", "foreign", "foreign_share", "classes")
    for roh in zeilen[1:]:
        z = _zeile(roh)
        if z is None or len(z[1]) != len(felder):
            continue
        name, werte = z
        row: dict[str, Any] = dict(zip(felder, werte))
        if _SUMME.match(name):
            t.summe = row
            continue
        form = _FORM_NACH_ZEILE.get(norm(name))
        if form is None:
            t.fehler.append(f"Schulform nicht bekannt: „{name}“")
            continue
        row["form"] = form
        t.zeilen.append(row)
    if t.fehler:
        return t
    if t.summe is None or not t.zeilen:
        t.fehler.append("Die Übersicht hat keine Summenzeile.")
        return t
    for f in ("pupils", "foreign", "classes"):
        s = sum(r[f] for r in t.zeilen)
        if s != t.summe[f]:
            t.fehler.append(f"Summenprobe gerissen: Schulformen ergeben {s} ({f}), "
                            f"die Summenzeile nennt {t.summe[f]}.")
    for r in t.zeilen + [t.summe]:
        if r["pupils"] and abs(round(r["foreign"] / r["pupils"] * 100, 1)
                               - r["foreign_share"]) > 0.051:
            t.fehler.append(f"Prozentprobe gerissen bei „{r.get('form', 'Summe')}“.")
    if not t.fehler:
        t.proben += ["school_total_row", "school_share_check"]
        t.messung.append(f"{len(t.zeilen)} Schulformen = Summenzeile "
                         f"({t.summe['pupils']} Schüler*innen)")
    return t


# --- Tabelle 0504: Grundschulen über zehn Schuljahre -------------------------

_REIHENZEILE = re.compile(r"^\s*(\d{4})/(\d{2})\s{2,}(\S+)\s{2,}(\S+)(?:\s{2,}.*)?$")


def lies_0504(zeilen: list[str]) -> Tabelle:
    """Die Reihe der Grundschulen zusammen: Schuljahr, Schüler, Klassen."""
    t = Tabelle("0504")
    kopf = " ".join(zeilen[:3])
    span = re.search(r"(\d{4})/(\d{4})\s+bis\s+(\d{4})/(\d{4})", kopf)
    for roh in zeilen[1:]:
        m = _REIHENZEILE.match(roh)
        if not m or not _ZAHL.match(m.group(3)) or not _ZAHL.match(m.group(4)):
            continue
        a, b = int(m.group(1)), int(m.group(2))
        if b != (a + 1) % 100:
            t.fehler.append(f"Schuljahr „{m.group(1)}/{m.group(2)}“ ist keine Folge von zwei Jahren.")
            continue
        t.zeilen.append({"form": "primary", "year": a,
                         "pupils": zahl(m.group(3)), "classes": zahl(m.group(4))})
    if not t.zeilen:
        t.fehler.append("Keine Schuljahre gefunden.")
        return t
    jahre = [r["year"] for r in t.zeilen]
    if jahre != list(range(jahre[0], jahre[0] + len(jahre))):
        t.fehler.append(f"Die Schuljahre sind nicht lückenlos aufsteigend: {jahre}.")
    if span and (int(span.group(1)) != jahre[0] or int(span.group(3)) != jahre[-1]):
        t.fehler.append("Die Reihe reicht nicht so weit, wie die Überschrift sagt "
                        f"({span.group(1)}–{span.group(3)} gegen {jahre[0]}–{jahre[-1]}).")
    elif span is None:
        t.fehler.append("Die Überschrift nennt keine Spanne der Schuljahre.")
    t.year = jahre[-1]
    if not t.fehler:
        t.proben.append("school_series_span")
        t.messung.append(f"{len(jahre)} Schuljahre {jahre[0]}/{(jahre[0] + 1) % 100:02d}–"
                         f"{jahre[-1]}/{(jahre[-1] + 1) % 100:02d}, lückenlos, so wie die "
                         f"Überschrift sie nennt")
    return t


# --- Ein Blatt lesen ----------------------------------------------------------

def lies_blatt(text: str) -> dict[str, Tabelle]:
    """Alle bekannten Tabellen eines Blatts (Layout-Text, s. ``scripts``)."""
    aus: dict[str, Tabelle] = {}
    for nr, zeilen in blocke(text).items():
        if nr == "0501":
            aus[nr] = lies_0501(zeilen)
        elif nr == "0503-1":
            aus[nr] = lies_0503_1(zeilen)
        elif nr == "0504":
            aus[nr] = lies_0504(zeilen)
        elif nr == "0511":
            aus[nr] = lies_0511(zeilen)
        elif nr in _SCHULTABELLEN:
            aus[nr] = lies_schultabelle(nr, zeilen)
    return aus


# --- Zusammenlegen und gegenprüfen -------------------------------------------

PROBEN_KURZ: dict[str, str] = {
    "school_total_row": "Summenzeile",
    "school_share_check": "Prozentspalte",
    "school_track_split": "Voll- plus Teilzeit",
    "school_series_span": "Reihe gegen Überschrift",
    "school_series_latest": "Reihe gegen Einzeltabelle 0503",
    "school_form_total": "Schulform gegen Übersicht 0501",
    "school_ganztag_pupils": "Schülerzahl gegen 0503",
    "school_locations_match": "Zuordnung der Standorte",
}


def schuljahr_text(year: int) -> str:
    """2025 → „2025/26“."""
    return f"{year}/{(year + 1) % 100:02d}"


@dataclass
class Bestand:
    """Was nach allen Proben gespeichert werden darf — und was nicht."""

    #: ``{(slug, year): Zeile}`` mit ``pupils``, ``classes`` (+ BBS-Felder),
    #: ``ausgabe``, ``tabelle``.
    schulen: dict[tuple[str, int], dict] = field(default_factory=dict)
    ganztag: dict[tuple[str, int], dict] = field(default_factory=dict)
    formen: dict[tuple[str, int], dict] = field(default_factory=dict)
    #: Je ``(ausgabe, tabelle)`` die bestandenen Proben samt Messung.
    proben: dict[tuple[str, str], dict] = field(default_factory=dict)
    #: Was gerissen ist oder nicht prüfbar war — Wortlaut für den Bericht.
    gerissen: list[str] = field(default_factory=list)
    nicht_pruefbar: list[str] = field(default_factory=list)


def _legen(ziel: dict, schluessel: tuple, wert: dict, felder: tuple[str, ...],
           bestand: Bestand, sperre: set, was: str) -> None:
    """Eine Zeile einfügen — gleiche Zahlen aus zwei Ausgaben bestätigen sich,
    abweichende sperren das Schuljahr dieser Schule (nichts wird gespeichert)."""
    if schluessel in sperre:
        return
    alt = ziel.get(schluessel)
    if alt is not None:
        diff = [f for f in felder if alt.get(f) != wert.get(f)]
        if diff:
            bestand.gerissen.append(
                f"Überlappung gerissen — {was} {schluessel}: Ausgabe {alt['ausgabe']} "
                f"nennt {', '.join(f'{f} {alt.get(f)}' for f in diff)}, Ausgabe "
                f"{wert['ausgabe']} nennt {', '.join(f'{f} {wert.get(f)}' for f in diff)}. "
                f"Nicht gespeichert.")
            ziel.pop(schluessel, None)
            sperre.add(schluessel)
            return
        wert = {**alt, **{k: v for k, v in wert.items() if v is not None}}
        wert["bestaetigt_durch"] = sorted({alt["ausgabe"], wert["ausgabe"]}
                                          | set(alt.get("bestaetigt_durch", ())))
    ziel[schluessel] = wert


def zusammenlegen(ausgaben: list[tuple[str, dict[str, Tabelle]]]) -> Bestand:
    """Alle gelesenen Blätter aller Ausgaben zu **einem** Bestand — mit den
    Proben, die über Tabellen hinweg gehen.

    ``ausgaben`` ist ``[(Dateiname der Ausgabe, {Tabellennummer: Tabelle})]``,
    älteste Ausgabe zuerst. Verworfene Tabellen (``fehler``) gehen gar nicht
    erst hinein und stehen in ``gerissen``."""
    b = Bestand()
    sperre_s: set = set()
    sperre_g: set = set()
    sperre_f: set = set()
    karte_0501: list[tuple[str, Tabelle]] = []
    karte_0504: list[tuple[str, Tabelle]] = []
    for ausgabe, tabellen in ausgaben:
        for nr, t in tabellen.items():
            if t.fehler:
                b.gerissen.append(f"Tabelle {nr} ({ausgabe}): " + " ".join(t.fehler))
                continue
            b.proben[(ausgabe, nr)] = {"proben": list(t.proben), "messung": list(t.messung)}
            if nr in _SCHULTABELLEN or nr == "0511":
                for r in t.zeilen:
                    zeile = {"slug": r["slug"], "year": t.year, "name": r["name"],
                             "form": TABELLE_FORM[nr], "pupils": r["pupils"],
                             "classes": r["classes"], "ausgabe": ausgabe, "tabelle": nr,
                             "fulltime": r.get("fulltime"), "parttime": r.get("parttime")}
                    _legen(b.schulen, (r["slug"], t.year), zeile,
                           ("pupils", "classes", "fulltime", "parttime"), b, sperre_s, "Schule")
            elif nr == "0503-1":
                for r in t.zeilen:
                    zeile = {"slug": r["slug"], "year": t.year, "pupils": r["pupils"],
                             "ganztag": r["ganztag"], "ausgabe": ausgabe, "tabelle": nr}
                    _legen(b.ganztag, (r["slug"], t.year), zeile,
                           ("pupils", "ganztag"), b, sperre_g, "Ganztag")
            elif nr == "0501":
                karte_0501.append((ausgabe, t))
            elif nr == "0504":
                karte_0504.append((ausgabe, t))

    # Der Ganztag trägt die Schülerzahl aus 0503 — fehlt die Schule dort oder
    # weicht die Zahl ab, kommt die Zeile nicht herein.
    for k in list(b.ganztag):
        g = b.ganztag[k]
        s = b.schulen.get(k)
        if s is None:
            b.nicht_pruefbar.append(f"Ganztag {k}: Die Grundschultabelle 0503 desselben "
                                    f"Schuljahrs fehlt — nicht gespeichert.")
            del b.ganztag[k]
        elif s["pupils"] != g["pupils"]:
            b.gerissen.append(f"Ganztag {k}: 0503-1 nennt {g['pupils']} Schüler*innen, "
                              f"0503 nennt {s['pupils']}. Nicht gespeichert.")
            del b.ganztag[k]
        else:
            b.proben.setdefault((g["ausgabe"], "0503-1"), {"proben": [], "messung": []})
            m = b.proben[(g["ausgabe"], "0503-1")]
            if "school_ganztag_pupils" not in m["proben"]:
                m["proben"].append("school_ganztag_pupils")

    def schulsumme(form: str, year: int) -> tuple[int, int] | None:
        """Summe der Schulen einer Schulform — nur, wenn **jede** Schule der
        Liste in diesem Schuljahr da ist."""
        erwartet = [s.slug for s in schulen_der_form(form)]
        zeilen: list[dict] = []
        for slug in erwartet:
            z = b.schulen.get((slug, year))
            if z is None:
                return None
            zeilen.append(z)
        return sum(z["pupils"] for z in zeilen), sum(z["classes"] for z in zeilen)

    # 0501: die Summe der Schulen einer Form trifft deren Zeile.
    for ausgabe, t in karte_0501:
        year = t.year
        assert year is not None          # sonst stünde die Tabelle in `fehler`
        for r in t.zeilen:
            form = r["form"]
            summe = schulsumme(form, year)
            if summe is None:
                b.nicht_pruefbar.append(
                    f"Schulform {FORMEN_PLURAL[form]} {schuljahr_text(year)} (0501): Die "
                    f"Einzeltabelle fehlt oder ist unvollständig — nicht gespeichert.")
                continue
            if summe != (r["pupils"], r["classes"]):
                b.gerissen.append(
                    f"Schulform {FORMEN_PLURAL[form]} {schuljahr_text(year)}: Die Schulen "
                    f"ergeben {summe[0]} Schüler*innen und {summe[1]} Klassen, die "
                    f"Übersicht 0501 nennt {r['pupils']} und {r['classes']}. Nicht gespeichert.")
                continue
            zeile = {"form": form, "year": year, "pupils": r["pupils"],
                     "classes": r["classes"], "foreign": r["foreign"],
                     "ausgabe": ausgabe, "tabelle": "0501"}
            _legen(b.formen, (form, year), zeile,
                   ("pupils", "classes", "foreign"), b, sperre_f, "Schulform")
            m = b.proben[(ausgabe, "0501")]
            if "school_form_total" not in m["proben"]:
                m["proben"].append("school_form_total")

    # 0504: das jüngste Jahr der Reihe ist die Summe aus 0503; die älteren
    # Jahre stehen unter der Überlappungsprobe zwischen den Ausgaben.
    for ausgabe, t in karte_0504:
        letzte = t.zeilen[-1]
        summe = schulsumme("primary", letzte["year"])
        if summe is None:
            b.nicht_pruefbar.append(
                f"Reihe 0504 ({ausgabe}): Die Grundschultabelle 0503 für "
                f"{schuljahr_text(letzte['year'])} fehlt — die Reihe ist nicht gegenprüfbar "
                f"und wird nicht gespeichert.")
            continue
        if summe != (letzte["pupils"], letzte["classes"]):
            b.gerissen.append(
                f"Reihe 0504 ({ausgabe}): Das jüngste Schuljahr nennt {letzte['pupils']} "
                f"Schüler*innen, die Grundschulen aus 0503 ergeben {summe[0]}. "
                f"Nicht gespeichert.")
            continue
        for r in t.zeilen:
            zeile = {"form": "primary", "year": r["year"], "pupils": r["pupils"],
                     "classes": r["classes"], "foreign": None,
                     "ausgabe": ausgabe, "tabelle": "0504"}
            # Eine Zeile aus 0501 (mit Ausländeranteil) bleibt die führende.
            alt = b.formen.get(("primary", r["year"]))
            if alt is not None and alt["tabelle"] == "0501":
                if (alt["pupils"], alt["classes"]) != (r["pupils"], r["classes"]):
                    b.gerissen.append(
                        f"Überlappung gerissen — Grundschulen {schuljahr_text(r['year'])}: "
                        f"0501 nennt {alt['pupils']}/{alt['classes']}, 0504 ({ausgabe}) "
                        f"{r['pupils']}/{r['classes']}. Nicht gespeichert.")
                    del b.formen[("primary", r["year"])]
                    sperre_f.add(("primary", r["year"]))
                continue
            _legen(b.formen, ("primary", r["year"]), zeile,
                   ("pupils", "classes"), b, sperre_f, "Grundschulen")
        m = b.proben[(ausgabe, "0504")]
        if "school_series_latest" not in m["proben"]:
            m["proben"].append("school_series_latest")
            m["messung"].append(
                f"jüngstes Schuljahr {letzte['pupils']} Schüler*innen = Summe der 28 "
                f"Grundschulen aus 0503")
    return b


# --- Standorte (Open Data) ---------------------------------------------------

#: Der ArcGIS-Dienst hinter dem Datensatz „Schulstandorte" (Hub-Dienst, ID
#: ``27b1d1b584bd46189b8eb57f69c9c93c_0``; Lizenz dl-de/by-2.0).
STANDORTE_DIENST = ("https://services5.arcgis.com/kqBnwL0FsBhsJf2P/arcgis/rest/"
                    "services/Schulen/FeatureServer/0/query")
STANDORTE_SEITE = "https://opendata.oldenburg.de/dataset/schulstandorte"

_STANDORT_SLUG: dict[str, str] = {
    n.strip(): s.slug for s in SCHULEN for n in s.standorte}


def ordne_standorte(features: list[dict]) -> tuple[list[dict], list[str]]:
    """Open-Data-Standorte den Schulen der Liste zuordnen.

    ``features`` sind die ArcGIS-Features (``attributes`` + ``geometry``).
    Zurück: ``(Zeilen, nicht_zugeordnet)``. Ein Standort, dessen Name in
    :data:`SCHULEN` nicht vorkommt, wird **nicht** gespeichert — keine
    Ähnlichkeitssuche — und steht in ``nicht_zugeordnet``."""
    zeilen: list[dict] = []
    offen: list[str] = []
    for f in features:
        a = f.get("attributes") or {}
        g = f.get("geometry") or {}
        name = (a.get("Name") or "").strip()
        slug = _STANDORT_SLUG.get(name)
        if slug is None:
            offen.append(name or "(ohne Namen)")
            continue
        if g.get("x") is None or g.get("y") is None:
            offen.append(f"{name} (ohne Koordinate)")
            continue
        strasse = " ".join(str(p).strip() for p in (a.get("Strasse"), a.get("Hausnummer")) if p)
        plz = a.get("Plz")
        zeilen.append({
            "slug": slug, "site": name,
            "address": f"{strasse}, {plz} {a.get('Ort') or 'Oldenburg'}".strip(", ") if strasse else None,
            "lon": round(float(g["x"]), 6), "lat": round(float(g["y"]), 6),
            "info_url": a.get("URL") or None,
        })
    return sorted(zeilen, key=lambda z: (z["slug"], z["site"])), sorted(offen)
