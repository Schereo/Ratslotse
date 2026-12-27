"""Curated dossier: Fliegerhorst (new quarter on the former air base), with
the relief road and the old rifle range.

Held against minutes, templates, attachments and the city's press releases on
22.12.2026, statement by statement.

Read at the sources and worth knowing before changing anything here:

- The press release of 14.04.2026 says plan N-777 G was first adopted in 2022.
  The council did so on 28.09.2020 (3489, page 25). The page uses the latter.
- The template on the redevelopment area (24/0540) and the later ones
  (24/0734, 25/0773) differ by 100,000 € in both sums. The page uses the
  later ones.
- The number of groundwater wells differs between the sources (four, five,
  six): four are new, two older. The page says six (press release 26.11.2026).
- Flats in the old officers' mess: 66 (25/0376, press release 26.08.2025), a
  speech in council says 82. The page uses 66.
- The number of flats planned in total grew from about 950 to 1,100 (traffic
  study of 2025, page 133); the reply to the objections still says 950.
- The minutes of the sessions of 14., 17. and 21.12.2026 (rifle range, street
  names, protection of the Heidbrook) were not out on 22.12.2026.
- The primary school is due in 2031: said in the committee for buildings on
  03.09.2026 (minutes 317322, page 9). Those minutes are not in the store, so
  the page links the document.

Left out on purpose: names of accused persons, companies and witnesses in the
criminal proceedings, and names of residents who raised objections.
"""
from __future__ import annotations

from council import ris
from council.themenakten_modell import (
    Chapter,
    ChapterPart,
    ChapterSource,
    Debate,
    DebatePosition,
    DossierImage,
    Fact,
    FigurePart,
    KeyFigure,
    PartyAnswer,
    PartyQuestion,
    PartyStance,
    Phase,
    Shift,
    ShiftStep,
    Subtopic,
    TextBlock,
    Themenakte,
)

KEY = "fliegerhorst"

#: Minutes of the committee for buildings, 03.09.2026: not in the store.
_PR_BEGH0926 = ris.file_url(317322) + "#page=9"

_PRESSE = "https://www.oldenburg.de/metanavigation/presse/pressemitteilung/news/"
_PM_BUS = _PRESSE + "einsteigen-bitte-vwg-steuert-ab-15-dezember-den-fliegerhorst-an.html"  # 12.12.2024
_PM_HELLEHEIDE = _PRESSE + "reallabor-helleheide-bleibt-impulsgeber-fuer-die-energiewende.html"  # 23.12.2024
_PM_2024 = _PRESSE + "neuer-stadtteil-auf-dem-ehemaligen-fliegerhorst-das-war-2024.html"  # 02.01.2025
_PM_GUTACHTEN = _PRESSE + "ehemaliger-schiessstand-keine-gefaehrdung-kein-sanierungsbedarf.html"  # 12.06.2025
_PM_KASINO = _PRESSE + "altersgerechtes-wohnen-entsteht-im-ehemaligen-offizierskasino.html"  # 26.08.2025
_PM_2025 = (
    _PRESSE + "uhu-nachwuchs-neben-wohnungsbau-und-parkanlagen-das-war-das-fliegerhorst-jahr-2025.html"
)  # 30.12.2025
_PM_VERMARKTUNG = (
    _PRESSE + "vermarktung-von-drei-mehrfamilienhausgrundstuecken-auf-dem-fliegerhorst-gestartet.html"
)  # 10.02.2026
_PM_MINISTERIUM = (
    _PRESSE + "ministerium-bestaetigt-keine-anhaltspunkte-fuer-illegalen-einbau-von-abfaellen-auf-fliegerhorst.html"
)  # 17.02.2026
_PM_MODELLFLIEGER = _PRESSE + "update-vom-fliegerhorst-spatenstich-fuer-wohnprojekt-modellflieger.html"  # 30.03.2026
_PM_BPLAN = (
    _PRESSE + "rat-beschliesst-bebauungsplan-n-777-g-fuer-fliegerhorst-hallensichel-ost-entlastungsstrasse.html"
)  # 14.04.2026
_PM_BAEKEPARK = _PRESSE + "neuer-baekepark-gruenes-herz-fuer-den-fliegerhorst-eroeffnet.html"  # 16.07.2026
_PM_POST = _PRESSE + "folgenutzung-der-halle-4-auf-dem-fliegerhorst-gesichert.html"  # 26.08.2026
_PM_WOHNUNGSBAU = _PRESSE + "staedtischer-wohnungsbau-startet-mit-pilotprojekt-am-fliegerhorst.html"  # 08.10.2026
_PM_KLARHEIT = _PRESSE + "fliegerhorst-stadt-schafft-klarheit.html"  # 12.11.2026
_PM_GRUNDWASSER = _PRESSE + "grundwasser-auf-dem-fliegerhorst-naechste-messergebnisse-liegen-vor.html"  # 26.11.2026
_PM_KONZEPT = _PRESSE + "bodenuntersuchungen-auf-dem-fliegerhorst-erst-konzept-dann-bagger.html"  # 04.12.2026
_PM_BAEKEN = (
    _PRESSE + "fliegerhorst-stadt-veroeffentlicht-zwischenbericht-zu-pak-belastung-in-baeken.html"
)  # 17.12.2026

_M_RAHMENPLAN = "v:07/0394"
_M_MASTERPLAN = "v:16/0381"
_M_MITTELWEG = "v:17/0461"  # N-777 D
_M_NETZ = "v:18/0557"
_M_ALEXANDER = "v:18/0853"  # N-777 E
_M_HELLEHEIDE = "v:19/0268"  # N-777 F
_M_SANIERUNG = "v:19/0463"
_M_STRASSE_2020 = "v:20/0515"
_M_MORATORIUM = "v:22/0257"
_M_FRIST = "v:24/0540"
_M_KOFI = "v:24/0734"
_M_STRASSE = "v:26/0210"
_M_HALLE = "v:26/0089"
_M_PLANUNG_SCHULE = "v:26/0170"
_M_ERWERB = "v:14/0106"
_M_SOLAR = "v:11/0676"  # N-777 A
_M_SCHULE = "v:19/0844"
_M_NSG = "v:14/0069"

_D_BEGRUENDUNG = 304905  # reasons for plan N-777 G, 2026
_D_GUTACHTEN = 299295  # its annexes, with the traffic study of 2025
_D_ABWAEGUNG = 304430  # all objections of 2025 with the answers of the city
_D_LUFTBILD = 182651  # aerial photo of 14.04.1945, attachment to 17/0977
_D_KASINO = 275113
_D_SCHULE = 268961
_D_STABSGEBAEUDE = 273046  # attachment to 23/0869/1; its text layer is garbled, read as OCR
_D_SCHULGUTACHTEN = 209229  # attachment to 19/0844, a scan
_D_VERORDNUNG = 132685
_D_NSG_2013 = 132654  # objections of 2013 to the nature reserve, a scan
_D_STELLUNGNAHMEN = 299303  # statements of authorities of 2019/2020 on the road, a scan
_D_BIOTOPE = 299306  # exemption of 04.11.2025 for two protected biotopes, a scan
_D_MUNITION = 299206  # report on the ordnance clearance 2017-2019 in plan N-777 D, a scan
_D_SOLARPROJEKT = 97326  # project description of the solar park, 2011, a scan
_D_SOLAR = 95157
_D_FAUNA = 181839
_D_TUNNEL = 304423
_D_DOKU = 289183  # documentation of the master plan; 162289 is the same in 74 MB, too large for a preview
_D_KOFI = 284423
_D_GEBAEUDE = 286286

# Sources several chapters cite.
_Q_BEGRUENDUNG = ChapterSource("begruendung", _M_STRASSE, document_id=_D_BEGRUENDUNG,
                               title="Begründung des Bebauungsplans N-777 G")
_Q_ABWAEGUNG = ChapterSource("abwaegung", _M_STRASSE, document_id=_D_ABWAEGUNG,
                             title="Alle Stellungnahmen von 2025 mit Antwort der Stadt")
_Q_VERKEHR = ChapterSource("verkehr", _M_STRASSE, document_id=_D_GUTACHTEN,
                           title="Gutachten zum Bebauungsplan, darin das Verkehrsgutachten")
_Q_SATZUNG = ChapterSource("satzung", _M_STRASSE)
_Q_MORATORIUM = ChapterSource("moratorium", _M_MORATORIUM)
_Q_RAT2026 = ChapterSource("rat2026", ksinr=4687, title="Bebauungsplan N-777 G, Beschluss")
_Q_JAHR2024 = ChapterSource("jahr2024", url=_PM_2024, label="Stadt Oldenburg · 02.01.2025",
                            title="Neuer Stadtteil auf dem ehemaligen Fliegerhorst: Das war 2024")
_Q_JAHR2025 = ChapterSource("jahr2025", url=_PM_2025, label="Stadt Oldenburg · 30.12.2025",
                            title="Das war das Fliegerhorst-Jahr 2025")
_Q_ALTLASTEN = ChapterSource("altlasten", "v:26/0969")
_Q_KLARHEIT = ChapterSource("klarheit", url=_PM_KLARHEIT, label="Stadt Oldenburg · 12.11.2026",
                            title="Fliegerhorst: Stadt schafft Klarheit")
_Q_SACHSTAND = ChapterSource("sachstand", "v:25/0773")
_Q_ERWERB = ChapterSource("erwerb", _M_ERWERB)
_Q_INVEST_2027 = ChapterSource("invest2027", "v:26/0835", document_id=316692,
                               title="Investitionsprogramm im Haushaltsentwurf 2027")

# Title picture and pictures of the council's own attachments; the freely
# licensed photo is listed in council/themenbilder/QUELLEN.md.
_BILD_TOWER = DossierImage(
    0, 0, "Der Kontrollturm des Fliegerhorsts aus rotem Klinker mit verglaster Kanzel, davor eine Wiese",
    file="fliegerhorst-kontrollturm-2021",
    credit="Foto: Jacek Rużyczka, CC BY-SA 4.0",
    credit_url="https://commons.wikimedia.org/wiki/File:Fliegerhorst_Oldenburg_Kontrollturm.jpg",
    caption="Kontrollturm")
_BILD_KASINO = DossierImage(
    _D_KASINO, 1, "Das ehemalige Offizierskasino von oben, ein langer Klinkerbau mit Walmdach",
    clip=(0.1192, 0.3428, 0.881, 0.6376),
    credit="Foto: Stadt Oldenburg", caption="Offizierskasino")
_BILD_SHELTER = DossierImage(
    _D_DOKU, 5, "Ein Flugzeugbunker an der alten Rollbahn im Abendlicht, dahinter der Solarpark",
    clip=(0.0389, 0.0571, 0.9606, 0.9429),
    credit="Foto: Planerteam Zukunftsplan 2030+, aus der Dokumentation zum Masterplan", caption="Flugzeugbunker")
_BILD_TRASSE = DossierImage(
    _D_BEGRUENDUNG, 68,
    "Luftbild mit der geplanten Straße als rote Linie: Sie führt vom Fliegerhorst nach Süden durch Wiesen und Wald",
    clip=(0.1786, 0.0685, 0.8716, 0.4182),
    credit="Karte: Stadt Oldenburg", caption="Variante 5")
_BILD_LUFTBILD = DossierImage(
    _D_LUFTBILD, 1, "Luftbild vom April 1945: zerstörte Gebäude und viele Bombenkrater auf dem Fliegerhorst",
    clip=(0.03, 0.18, 0.9835, 0.62),
    credit="Luftbild vom 14.04.1945, aus den Ratsunterlagen", caption="April 1945")
_BILD_SCHULE = DossierImage(
    _D_SCHULE, 18, "Lageplan der künftigen Grundschule: Baufeld, Sporthalle, Freifläche und Zugänge",
    clip=(0.143, 0.135, 0.894, 0.66), light=True,
    credit="Plan: Institut für Partizipatives Gestalten, 2023", caption="Lageplan")

#: The part of the base inside Oldenburg without the shelters in the north,
#: drawn by hand on the outline of the plans and the redevelopment area.
_LAGE = (
    (8.161993, 53.176711), (8.163036, 53.178063), (8.168012, 53.181632), (8.172317, 53.181220),
    (8.175305, 53.179894), (8.176593, 53.179667), (8.178748, 53.180095), (8.180540, 53.179953),
    (8.180646, 53.180092), (8.180299, 53.180326), (8.183320, 53.180350), (8.185245, 53.179175),
    (8.186210, 53.178755), (8.186778, 53.178533), (8.187191, 53.178703), (8.187158, 53.178274),
    (8.188619, 53.177369), (8.188561, 53.177210), (8.189783, 53.176471), (8.190547, 53.175709),
    (8.188946, 53.174003), (8.190879, 53.172080), (8.188504, 53.171179), (8.187370, 53.172296),
    (8.187400, 53.172446), (8.187185, 53.172489), (8.185125, 53.171020), (8.184585, 53.170515),
    (8.184559, 53.170184), (8.183129, 53.170258), (8.180754, 53.169678), (8.180568, 53.170113),
    (8.178765, 53.171699), (8.175921, 53.171083), (8.174663, 53.170664), (8.172077, 53.170340),
    (8.171706, 53.171743), (8.169953, 53.172041), (8.168456, 53.172730), (8.167581, 53.173817),
    (8.164323, 53.175616),
)

_KAPITEL = (
    Chapter(
        key="strasse",
        title="Die geplante Entlastungsstraße",
        question="Wo soll die Straße verlaufen, und wann wird gebaut?",
        image=_BILD_TRASSE,
        parts=(
            ChapterPart("Was geplant ist", (
                "Die Straße soll auf 2,55 Kilometern die Alexanderstraße mit der Ammerländer "
                "Heerstraße verbinden.[[begruendung:70]] Vorgesehen sind zwei Fahrstreifen und auf "
                "einer Seite ein Gehweg und ein Radweg für beide Richtungen.[[begruendung:113]] Das "
                "erste Stück im Osten, die Straße Am Fliegerhorst, ist seit Herbst 2024 "
                "fertig.[[jahr2024]] Es fehlt der Teil von dort zur Ammerländer Heerstraße. Er führt "
                "durch den Heidbrook, eine Landschaft aus Wald und Wiesen.[[satzung, abwaegung:98]]"
            )),
            ChapterPart("Warum diese Strecke", (
                "Zehn Varianten wurden verglichen.[[begruendung:10]] Sieben schieden aus, weil sie zu mehr "
                "als 30 Prozent über private Grundstücke führen und die Stadt niemanden enteignen "
                "will.[[begruendung:52]] Den Vorzug bekam Variante 5: Sie verbindet beide Hauptstraßen "
                "direkt, ist am kürzesten und führt nur am Rand durch die wertvolle "
                "Natur.[[satzung]] Nach Rechnung der Naturschutzbehörde schneidet sie 8,8 Hektar vom übrigen "
                "Lebensraum ab, bei Variante 4 wären es 25,8 Hektar.[[stellungnahmen:26]] Der Landkreis "
                "Ammerland und die Gemeinde Bad Zwischenahn haben "
                "Bedenken gegen die Einmündung in die Ammerländer Heerstraße[[abwaegung:3]] und wollen "
                "die Straße über den Posthalterweg führen.[[abwaegung:5]]"
            )),
            ChapterPart("Kosten und Zeitplan", (
                "Einen Termin für den Bau gibt es nicht.[[pmbplan]] Die Schätzung von 2020 mit rund "
                "16 Mio. € nannte die Stadt im März 2026 noch relativ verlässlich.[[rat0326:5]] Im "
                "Haushaltsentwurf 2027 stehen für den Bau insgesamt 19,7 Mio. €, die letzte Rate 2030. "
                "Vom Land sind darin 9,2 Mio. € eingerechnet.[[invest2027:12]] 2022 warnte die "
                "Verwaltung, das Land könne die Förderung widerrufen, wenn die Straße nicht bis Ende "
                "2026 durchgehend befahrbar ist.[[moratorium]] Gefördert wird nur die "
                "Verbindung beider Hauptstraßen, nicht die Erschließung des "
                "Gewerbegebiets.[[abwaegung:60]]"
            )),
        ),
        sources=(
            _Q_BEGRUENDUNG, _Q_JAHR2024, _Q_ABWAEGUNG, _Q_SATZUNG, _Q_MORATORIUM, _Q_INVEST_2027,
            ChapterSource("rat0326", ksinr=4628, title="Einwohnerfragestunde"),
            ChapterSource("stellungnahmen", _M_STRASSE, document_id=_D_STELLUNGNAHMEN,
                          title="Stellungnahmen der Behörden zur Entlastungsstraße, 2019 und 2020"),
            ChapterSource("pmbplan", url=_PM_BPLAN, label="Stadt Oldenburg · 14.04.2026",
                          title="Rat beschließt Bebauungsplan N-777 G"),
        ),
    ),
    Chapter(
        key="streit",
        title="Der Streit um die Straße",
        question="Warum musste der Rat zweimal über denselben Plan entscheiden?",
        fact=("23", "Gegenstimmen beim Beschluss 2026"),
        parts=(
            ChapterPart("Worum es geht", (
                "Befürworter wollen die Alexanderstraße entlasten und Gewerbe "
                "ansiedeln,[[rat2026:10]] Gegner halten die Straße für unnötig und schädlich für die "
                "Natur.[[rat2026:11]] Für den Verkehr des neuen Stadtteils ist sie nach Angaben der "
                "Verwaltung nicht zwingend nötig; politisch gewollt sei sie, um das Straßennetz "
                "auszubauen.[[abwaegung:574]] Ein Gutachten erwartet vom Fliegerhorst rund 7.700 "
                "Fahrzeuge am Tag,[[verkehr:134]] je zur Hälfte zur Alexanderstraße und zur "
                "Ammerländer Heerstraße.[[verkehr:136]] Den Verzicht auf die Straße untersuchte die "
                "Stadt nicht, weil er eines ihrer Ziele verfehlt.[[abwaegung:122]]"
            )),
            ChapterPart("2020 bis 2024: Beschluss, Baustopp, Urteil", (
                "Am 28.09.2020 beschloss der Rat den Bebauungsplan N-777 G bei 18 Gegenstimmen und zwei "
                "Enthaltungen.[[rat2020:25]] Dagegen wurde geklagt. Der Rat legte im März 2022 fest, "
                "dass zwischen Quartier und Ammerländer Heerstraße bis zum Urteil nichts gebaut und "
                "kein Baum gefällt wird.[[rat2022:29]] Das Oberverwaltungsgericht Lüneburg erklärte "
                "den Plan am 15.05.2024 für unwirksam: Drei Regeln für das Gewerbegebiet waren nach "
                "der Auslegung geändert worden. Die Straße selbst beanstandete es nicht.[[satzung]]"
            )),
            ChapterPart("2025 bis 2026: der zweite Anlauf", (
                "Der Plan lag 2025 erneut aus, wegen eines Fehlers in der Bekanntmachung sogar zweimal. "
                "In zwei Runden gingen zusammen rund 150 private Stellungnahmen ein, manche "
                "mehrfach.[[satzung]] Am "
                "13.04.2026 beschloss der Rat ihn bei 23 Gegenstimmen. Ein Antrag der Grünen, die "
                "Straße aus dem Plan zu nehmen, scheiterte,[[rat2026:12]] ebenso ein neuer "
                "Baustopp.[[rat2026:13]] Weitere Klagen sind nach Angaben der Verwaltung "
                "angekündigt.[[finanzbericht:19]] Den umstrittenen Abschnitt zur Ammerländer Heerstraße will die Stadt "
                "frühestens 2028 oder 2029 beginnen.[[rat0326:5]] Über die neue Straße soll auch das "
                "geplante Gewerbegebiet Brokhausen erreichbar sein. Die Grünen kritisierten, bisher "
                "sei immer von einer reinen Entlastungsstraße die Rede gewesen.[[bauen0526:17]] Die "
                "ersten Beschlüsse zum Gewerbegebiet vertagte der Ausschuss im August 2026 "
                "erneut.[[brokhausen:19]]"
            )),
        ),
        sources=(
            _Q_RAT2026, _Q_ABWAEGUNG, _Q_VERKEHR,
            ChapterSource("rat2020", ksinr=3489, title="Bebauungsplan N-777 G, erster Beschluss"),
            ChapterSource("rat2022", ksinr=3869, title="Baumoratorium, Beschluss"),
            _Q_SATZUNG,
            ChapterSource("rat0326", ksinr=4628, title="Einwohnerfragestunde"),
            ChapterSource("finanzbericht", "v:26/0636", document_id=312599,
                          title="Finanz- und Leistungsbericht zum 30.06.2026"),
            ChapterSource("bauen0526", ksinr=4605, title="Gewerbegebiet Brokhausen, Beratung im Mai 2026"),
            ChapterSource("brokhausen", ksinr=4607, title="Gewerbegebiet Brokhausen, vertagt"),
        ),
    ),
    Chapter(
        key="schiessstand",
        title="Der ehemalige Schießstand",
        question="Was liegt dort im Boden, und wird es untersucht?",
        fact=("27.000 m³", "Material auf dem Schießstand"),
        parts=(
            ChapterPart("Was dort gebaut wurde", (
                "Auf dem rund 8.000 Quadratmeter großen Gelände liegen Reste von Munition aus dem "
                "Zweiten Weltkrieg, die sich nach Einschätzung der Fachleute nicht vollständig räumen "
                "lassen. Von Februar 2019 bis April 2021 ließ die Stadt es deshalb "
                "auffüllen, damit niemand an die Munition kommt.[[klarheit]] Verwendet wurden rund "
                "27.000 m³ Material vom Fliegerhorst, darunter Stücke von Beton, Ziegeln und "
                "Asphalt.[[gutachten]] Das Gelände ist nicht frei zugänglich.[[altlasten]]"
            )),
            ChapterPart("Der Verdacht und die Ermittlungen", (
                "2024 sagte ein Zeuge in einem Korruptionsverfahren, dort seien unzulässige Abfälle "
                "eingebaut worden. Die Staatsanwaltschaft ließ im Februar 2025 graben.[[altlasten]] Von 33 "
                "Proben waren 14 auffällig, neun enthielten Asbest. Der Gutachter der Stadt "
                "sah keine Gefahr und keinen Beleg für den Verdacht; ob etwas unbefugt "
                "abgelagert wurde, ließ sich aber nicht klären.[[gutachten]] Das Umweltministerium fand "
                "im Februar 2026 keine Hinweise auf illegalen Einbau.[[ministerium]] Das Verfahren wegen "
                "der Abfälle wurde im Juni 2026 eingestellt,[[vorgehen]] das wegen Korruption lief im "
                "November 2026 noch, ohne Anklage.[[altlasten]]"
            )),
            ChapterPart("Was der Rat will und was kommt", (
                "Der Rat beschloss am 25.08.2025, die Stadt solle selbst graben[[rat2025:17]] und die "
                "Verursacher ermitteln.[[rat2025:18]] Die Verwaltung riet davon ab: Das "
                "Material zu trennen, zu entsorgen und die Abdeckung wiederherzustellen koste "
                "vermutlich 4 bis 5 Mio. €.[[vorgehen]] Der neue "
                "Oberbürgermeister Jascha Rohr kündigte im November 2026 Grabungen an; im Haushalt "
                "2026 sind dafür 200.000 € eingeplant.[[klarheit]] Zuerst soll ein Konzept festlegen, wonach gesucht wird; dafür sind "
                "rund drei Monate vorgesehen.[[konzept]]"
            )),
        ),
        sources=(
            _Q_KLARHEIT,
            ChapterSource("gutachten", url=_PM_GUTACHTEN, label="Stadt Oldenburg · 12.06.2025",
                          title="Ehemaliger Schießstand: Keine Gefährdung – kein Sanierungsbedarf"),
            _Q_ALTLASTEN,
            ChapterSource("ministerium", url=_PM_MINISTERIUM, label="Stadt Oldenburg · 17.02.2026",
                          title="Ministerium: Keine Anhaltspunkte für illegalen Einbau von Abfällen"),
            ChapterSource("vorgehen", "v:26/0778"),
            ChapterSource("rat2025", ksinr=4502, title="Umfang und Verursacher der Ablagerungen, Beschluss"),
            ChapterSource("konzept", url=_PM_KONZEPT, label="Stadt Oldenburg · 04.12.2026",
                          title="Bodenuntersuchungen auf dem Fliegerhorst: Erst Konzept, dann Bagger"),
        ),
    ),
    Chapter(
        key="wasser",
        title="Munition, Altlasten und Grundwasser",
        question="Wie belastet sind Boden und Wasser?",
        image=_BILD_LUFTBILD,
        parts=(
            ChapterPart("Bomben im Boden", (
                "1944 warf die britische Luftwaffe rund 1.500 Bomben auf den Fliegerhorst ab, etwa jede "
                "zehnte explodierte nicht.[[altlasten]] Das Luftbild vom April 1945 zeigt die "
                "Krater.[[luftbild:1]] Später wurden darin auch Munition und Waffen "
                "vergraben. Bevor gebaut wird, muss deshalb die ganze Fläche abgesucht "
                "werden.[[faellung]] Auf 3,9 Hektar am früheren Offizierskasino[[munition:9]] fanden sich "
                "von 2017 bis 2019 unter anderem 891 Stück Munition mit zwei Zentimetern Kaliber und zwölf "
                "Handgranaten; sieben der Handgranaten wurden an Ort und Stelle gesprengt.[[munition:15]] Für "
                "die Suche gibt es keine Fördermittel.[[sachstand]] 2018 bewilligte der "
                "Rat zusätzlich 3 Mio. €.[[kampfmittel]]"
            )),
            ChapterPart("Belastete Stellen", (
                "Seit 2013 prüfte die Stadt alle Verdachtsflächen; an drei Stellen musste oder muss der "
                "Boden saniert werden.[[altlasten]]"
            ), rows=(
                ("Tanklager an der Alexanderstraße", "2019 saniert", "altlasten"),
                ("Gebäude 75", "Ausschreibung 2027", "altlasten"),
                ("Übergabestation der NATO", "voraussichtlich 2028/2029", "altlasten"),
            )),
            ChapterPart("Grundwasser und Bäche", (
                "Am Schießstand wird das Grundwasser an sechs Stellen untersucht. An einer davon liegt "
                "Vinylchlorid, ein Schadstoff, seit April 2025 bei jeder Messung über dem Prüfwert, an "
                "den übrigen wurde es nicht gefunden. Woher es kommt, ist unbekannt.[[grundwasser]] In "
                "der Flugplatzbäke ließ ein Verein im August 2026 Proben nehmen, die auffällig viel PAK "
                "enthielten, Schadstoffe, die etwa in Teer vorkommen.[[klarheit]] Die Stadt fand sie "
                "danach an einzelnen Stellen der Flugplatzbäke und der Ofenerdieker Bäke. Eine "
                "allgemeine Gefahr für die Gesundheit sieht sie nicht, eine Entwarnung gibt sie auch "
                "nicht: Kinder sollen nicht im Bachbett spielen. Woher die Stoffe in einem Graben kommen, "
                "der in die Flugplatzbäke fließt, soll 2027 untersucht werden.[[baeken]]"
            )),
        ),
        sources=(
            _Q_ALTLASTEN,
            ChapterSource("luftbild", "v:17/0977", document_id=_D_LUFTBILD, title="Luftbild vom 14.04.1945"),
            ChapterSource("faellung", "v:25/0030"),
            _Q_SACHSTAND,
            ChapterSource("munition", "v:25/0807", document_id=_D_MUNITION,
                          title="Bericht zur Kampfmittelsuche 2017 bis 2019"),
            ChapterSource("kampfmittel", "v:18/0607"),
            ChapterSource("grundwasser", url=_PM_GRUNDWASSER, label="Stadt Oldenburg · 26.11.2026",
                          title="Grundwasser auf dem Fliegerhorst: Nächste Messergebnisse liegen vor"),
            _Q_KLARHEIT,
            ChapterSource("baeken", url=_PM_BAEKEN, label="Stadt Oldenburg · 17.12.2026",
                          title="Zwischenbericht zur PAK-Belastung in Bäken"),
        ),
    ),
    Chapter(
        key="wohnen",
        title="Wohnen auf dem Fliegerhorst",
        question="Wo wird gebaut, und was kostet ein Grundstück?",
        image=_BILD_KASINO,
        parts=(
            ChapterPart("Kasino, Stabsgebäude, städtische Wohnungen", (
                "Im Offizierskasino und einem Neubau daneben sind 66 barrierefreie Wohnungen und eine "
                "Tagespflege geplant.[[kasino]] Weil sich zweimal kein Käufer fand, senkte der Rat "
                "die Quote für preiswerte Wohnungen dort von 50 auf 30 Prozent.[[quote]] Rund um "
                "das alte Stabsgebäude sollen mindestens 69 Wohnungen entstehen.[[jahr2024]] Das Haus von 1936 "
                "soll bleiben; die anderen Kasernen an diesem Platz und die alten Bäume mussten "
                "weg, weil dort nach Munition gesucht wurde.[[stabsgebaeude:4]] Im Oktober 2026 begann "
                "der Bau des ersten städtischen Wohnhauses: zwölf Wohnungen für rund 2,7 Mio. €, fertig "
                "im Juli 2028.[[wohnungsbau]]"
            )),
            ChapterPart("Preise und Erbbaurecht", (
                "15 städtische Grundstücke für Einfamilien- und Doppelhäuser bot die Stadt ab 2023 für "
                "280 € pro Quadratmeter an. Mindestens ein Drittel sollte im Erbbaurecht vergeben werden: Der Boden "
                "bleibt der Stadt, wer baut, zahlt dafür 99 Jahre lang einen "
                "Zins.[[grundstuecke]] Ende 2025 waren alle 15 vergeben.[[jahr2025]] Für drei Grundstücke "
                "mit Mehrfamilienhäusern verlangte die Stadt 2026 zwischen 232 und 320 € pro "
                "Quadratmeter; dazu kommt der Ausgleich, der im Sanierungsgebiet fällig "
                "wird.[[vermarktung]] Weitere Grundstücke kommen später auf den Markt, weil ein "
                "Rechtsstreit mit einer Firma für die Munitionssuche die Erschließung "
                "verzögert.[[haushalt2027:4]] Den Verkauf aller Flächen kritisierten Grüne und "
                "Linke/Piraten schon 2020.[[rat1120:8]]"
            )),
            ChapterPart("Die Baugebiete", (
                "Der Stadtteil soll autoarm werden: Auf den Grundstücken sind weniger Stellplätze nötig als "
                "sonst in Oldenburg, geparkt wird überwiegend in gemeinsamen Garagen.[[jahr2024]]"
            ), rows=(
                ("Am Mittelweg", "bis auf das Kasino bezogen", "jahr2025"),
                ("Nelson-Mandela-Ring und Umgebung", "733 Wohnungen geplant", "moratorium"),
                ("Helleheide", "rund 33 zusätzliche Wohnungen vorgesehen", "bauturbo"),
                ("Modellflieger", "bis zu 90 Wohnungen möglich", "modellflieger"),
            )),
        ),
        sources=(
            _Q_JAHR2024, _Q_JAHR2025, _Q_MORATORIUM,
            ChapterSource("bauturbo", "v:26/0065"),
            ChapterSource("haushalt2027", "v:26/0904", document_id=316568,
                          title="Haushaltsentwurf 2027, Wirtschaftsförderung"),
            ChapterSource("modellflieger", url=_PM_MODELLFLIEGER, label="Stadt Oldenburg · 30.03.2026",
                          title="Spatenstich für Wohnprojekt Modellflieger"),
            ChapterSource("grundstuecke", "v:22/0351"),
            ChapterSource("vermarktung", url=_PM_VERMARKTUNG, label="Stadt Oldenburg · 10.02.2026",
                          title="Vermarktung von drei Mehrfamilienhausgrundstücken gestartet"),
            ChapterSource("rat1120", ksinr=3497, title="Vermarktung eines städtischen Grundstücks, Beschluss"),
            ChapterSource("kasino", url=_PM_KASINO, label="Stadt Oldenburg · 26.08.2025",
                          title="Altersgerechtes Wohnen entsteht im ehemaligen Offizierskasino"),
            ChapterSource("quote", "v:25/0755"),
            ChapterSource("stabsgebaeude", "v:23/0869", document_id=_D_STABSGEBAEUDE,
                          title="Verkaufsunterlage zum Stabsgebäude"),
            ChapterSource("wohnungsbau", url=_PM_WOHNUNGSBAU, label="Stadt Oldenburg · 08.10.2026",
                          title="Städtischer Wohnungsbau startet mit Pilotprojekt am Fliegerhorst"),
        ),
    ),
    Chapter(
        key="energie",
        title="Energie: Helleheide und Solarpark",
        question="Woher kommen Strom und Wärme im neuen Stadtteil?",
        fact=("27 Hektar", "verpachtet für den Solarpark"),
        parts=(
            ChapterPart("Das Quartier Helleheide", (
                "Auf rund vier Hektar entsteht die Helleheide,[[jahr2024]] ein Quartier, das möglichst viel "
                "Energie selbst erzeugen soll. Seit 2018 begleitet ein Forschungsprojekt den Bau, eine "
                "zweite Phase läuft bis 2030.[[helleheide]] Auf neuen Gebäuden muss dort in der Regel "
                "mindestens die Hälfte der technisch nutzbaren Dachfläche Energie "
                "liefern.[[energiekonzept]] 2025 stellte die städtische "
                "Wohnungsgesellschaft GSG dort 35 preisgünstige und 25 kleine Wohnungen "
                "fertig.[[jahr2025]]"
            )),
            ChapterPart("Kein Konzept für das ganze Gelände", (
                "Der Masterplan strebt einen CO₂-neutralen Stadtteil an und lässt offen, wie die Häuser "
                "beheizt werden.[[energiekonzept]] Ein Energiekonzept für das ganze Gelände lehnte der Rat "
                "am 25.02.2019 gegen 15 Stimmen ab.[[rat2019:31]] Erdwärme scheidet aus, weil das "
                "Wasserwerk in der Nähe liegt; welche anderen Wege ohne Öl und Gas möglich sind, zeigt eine "
                "Wärmeplanung von 2024.[[jahr2024]]"
            )),
            ChapterPart("Der Solarpark auf der Landebahn", (
                "Für den Solarpark verpachtete die Stadt 27 Hektar,[[rat2011:6]] zum größten Teil auf der "
                "alten Landebahn.[[rat2011:7]] Der Rat beschloss ihn am 26.09.2011 bei 20 "
                "Gegenstimmen.[[rat2011:8]] Geplant war er für den Strom von rund 2.680 Haushalten "
                "mit drei Personen.[[solarprojekt:1]] Die SPD war dagegen: Sie wollte erst ein Konzept für das "
                "ganze Gelände.[[rat2011:6]] Geplant wurde der Solarpark zunächst für 20 Jahre, bis Ende "
                "2031.[[solarplan:10]]"
            )),
        ),
        sources=(
            _Q_JAHR2024,
            ChapterSource("helleheide", url=_PM_HELLEHEIDE, label="Stadt Oldenburg · 23.12.2024",
                          title="Reallabor Helleheide bleibt Impulsgeber für die Energiewende"),
            ChapterSource("energiekonzept", "v:19/0150"),
            _Q_JAHR2025,
            ChapterSource("rat2019", ksinr=3176, title="Energiekonzept für den Fliegerhorst, abgelehnt"),
            ChapterSource("rat2011", ksinr=1663, title="Photovoltaik-Kraftwerk Fliegerhorst, Beschluss"),
            ChapterSource("solarplan", _M_SOLAR, document_id=_D_SOLAR,
                          title="Begründung des Bebauungsplans N-777 A"),
            ChapterSource("solarprojekt", "v:11/0460", document_id=_D_SOLARPROJEKT,
                          title="Projektbeschreibung des Solarparks, 2011"),
        ),
    ),
    Chapter(
        key="schule",
        title="Schule, Kitas und Busse",
        question="Wann eröffnet die Grundschule?",
        image=_BILD_SCHULE,
        parts=(
            ChapterPart("Die Grundschule", (
                "Ein Gutachten empfahl 2018 eine eigene Grundschule für den "
                "Stadtteil.[[schulgutachten:1]] Der Rat beschloss sie am 25.11.2019 "
                "einstimmig.[[rat1119:14]] Geplant sind acht Klassen in vier Lerndörfern: Je zwei teilen sich "
                "einen Marktplatz, auf dem ebenfalls gelernt wird.[[raumprogramm:7]] Ein einziges Unternehmen soll "
                "planen und bauen, Ziel war das Schuljahr 2029/2030. Bis dahin sollte die Grundschule "
                "Dietrichsfeld die Kinder aufnehmen.[[zeitplan]] Im September 2026 verschob die Verwaltung "
                "den Baubeginn um ein Jahr, fertig sein soll die Schule 2031: Schule und Halle werden "
                "getrennt betrachtet, und der Stadtteil wächst langsamer als angenommen.[[begh0926]]"
            )),
            ChapterPart("Drei Hallenfelder statt eines", (
                "Zur Schule gehört eine Sporthalle. Auf Antrag der CDU beschloss der Rat am 23.02.2026 bei "
                "einer Gegenstimme, sie mit drei statt mit einem Feld zu bauen.[[rat2026halle:17]] In "
                "der ganzen Stadt fehlen Vereinen und anderen Nutzern rund drei Hallenteile. Die Verwaltung wollte lieber an der Kennedystraße "
                "bauen, weil dort auch Schulen eine Halle brauchen.[[halle]] Die Planung von Schule und "
                "Halle ist seit März 2026 beschlossen.[[planung:6]]"
            )),
            ChapterPart("Kitas und Busse", (
                "Drei Kitas mit zusammen zwölf Gruppen sind in Betrieb,[[jahr2024]] im Herbst 2025 waren es rund "
                "275 Kinder.[[sport2025:62]] Seit dem 15.12.2024 "
                "halten die Linien 310 und 322 im Stadtteil,[[bus]] zusammen alle 15 Minuten."
                "[[jahr2024]] Auch eine Station für Carsharing ist vergeben.[[verkehr2026:55]]"
            )),
        ),
        sources=(
            ChapterSource("schulgutachten", "v:19/0844", document_id=_D_SCHULGUTACHTEN,
                          title="Gutachten zur Schulentwicklung, Empfehlungen"),
            ChapterSource("rat1119", ksinr=3184, title="Neue Grundschule Fliegerhorst, Beschluss"),
            ChapterSource("raumprogramm", "v:23/0810", document_id=_D_SCHULE,
                          title="Raumprogramm der Grundschule, Abschlussbericht"),
            ChapterSource("zeitplan", "v:25/0491"),
            ChapterSource("begh0926", url=_PR_BEGH0926,
                          label="Protokoll · Betriebsausschuss Gebäudewirtschaft und Hochbau · 03.09.2026",
                          title="Baubeginn der Grundschule Fliegerhorst, Auskunft im Ausschuss"),
            ChapterSource("rat2026halle", ksinr=4625, title="Dreifeldhalle auf dem Fliegerhorst, Beschluss"),
            ChapterSource("halle", _M_HALLE),
            ChapterSource("planung", ksinr=4657, title="Grundschule und Sporthalle, Planungsbeschluss"),
            _Q_JAHR2024,
            ChapterSource("sport2025", ksinr=4389, title="Bedarf an Sporthallen, Präsentation"),
            ChapterSource("verkehr2026", ksinr=4650, title="Stand des Mobilitätsplans, Präsentation"),
            ChapterSource("bus", url=_PM_BUS, label="Stadt Oldenburg · 12.12.2024",
                          title="VWG steuert ab 15. Dezember den Fliegerhorst an"),
        ),
    ),
    Chapter(
        key="natur",
        title="Natur und Grünflächen",
        question="Welche Flächen sind geschützt?",
        fact=("39 Hektar", "Naturschutzgebiet Alexanderheide"),
        parts=(
            ChapterPart("Naturschutzgebiet Alexanderheide", (
                "Rund 39 Hektar im Norden sind Naturschutzgebiet,[[verordnung:1]] unter anderem wegen des "
                "Sandmagerrasens, einer artenreichen Wiese auf kargem Boden."
                "[[verordnung:2]] Der Rat beschloss es am 26.05.2014 einstimmig,[[rat2014:14]] nachdem jahrelang "
                "darüber beraten worden war.[[rat2014:13]] Bei der südlichen Grenze spielte mit, dass eine "
                "Straße zwischen Metjendorf und Ofen möglich bleiben sollte, schrieb der NABU "
                "2013.[[nabu2013:3]]"
            )),
            ChapterPart("Der Heidbrook", (
                "Durch den Heidbrook soll die Entlastungsstraße führen. Er ist der bedeutendste bekannte "
                "Lebensraum für Amphibien in Oldenburg.[[fauna:6]] Ein Gutachten der Stadt riet 2017 von den "
                "Varianten 4 und 5 ab.[[fauna:13]] Geplant sind Tunnel für Frösche und Kröten, einer alle 50 "
                "Meter.[[tunnel:1]] Dort leben auch 18 Arten von Heuschrecken, vier davon gelten in "
                "Niedersachsen als gefährdet.[[heuschrecken]] Neben der Straße soll ein "
                "Landschaftsschutzgebiet entstehen.[[heidbrook]] Für Straße und Gewerbegebiet dürfen zwei "
                "geschützte Wiesen beseitigt werden, zusammen 5.240 Quadratmeter;[[biotope:2]] als Ausgleich "
                "wird eine andere Fläche nur noch als Mähwiese genutzt.[[biotope:1]]"
            )),
            ChapterPart("Fällungen und neues Grün", (
                "Anfang 2025 ließ die Stadt an den Hallen 1, 2, 6 und 7 Bäume fällen, um nach Munition zu "
                "suchen und Gebäude abzureißen. 87 Bäume waren betroffen, Ersatz ist "
                "geplant.[[faellung, jahr2025]] Seit Juli 2026 ist der Bäkepark geöffnet, 3,5 Hektar groß und mit mehr als 70 "
                "neuen Bäumen.[[baekepark]] Die Ofenerdieker Bäke fließt auf rund 230 Metern wieder "
                "offen statt im Rohr.[[baeke]]"
            )),
        ),
        sources=(
            ChapterSource("verordnung", "v:14/0069", document_id=_D_VERORDNUNG,
                          title="Verordnung über das Naturschutzgebiet Alexanderheide"),
            ChapterSource("nabu2013", "v:14/0069", document_id=_D_NSG_2013,
                          title="Anregungen und Bedenken zum Naturschutzgebiet, 2013"),
            ChapterSource("biotope", _M_STRASSE, document_id=_D_BIOTOPE,
                          title="Ausnahmegenehmigung für zwei geschützte Biotope, 2025"),
            ChapterSource("rat2014", ksinr=2113, title="Naturschutzgebiet Alexanderheide, Beschluss"),
            ChapterSource("fauna", "v:17/0903", document_id=_D_FAUNA,
                          title="Faunistisches Gutachten zur Entlastungsstraße, 2017"),
            ChapterSource("tunnel", _M_STRASSE, document_id=_D_TUNNEL,
                          title="Tunnel für Amphibien an der Entlastungsstraße"),
            ChapterSource("heuschrecken", "v:25/0159"),
            ChapterSource("heidbrook", "v:26/0051"),
            ChapterSource("faellung", "v:25/0030"),
            _Q_JAHR2025,
            ChapterSource("baekepark", url=_PM_BAEKEPARK, label="Stadt Oldenburg · 16.07.2026",
                          title="Neuer Bäkepark: Grünes Herz für den Fliegerhorst eröffnet"),
            ChapterSource("baeke", "v:22/0110"),
        ),
    ),
    Chapter(
        key="geschichte",
        title="Vom Militärflugplatz zum Stadtteil",
        question="Wie kam die Stadt an das Gelände?",
        image=_BILD_SHELTER,
        parts=(
            ChapterPart("1897 bis 2006: Militär", (
                "Seit 1897 nutzte das Militär das Gelände, ab 1934 wurde es zum Fliegerhorst. Von 1945 bis 1956 "
                "waren britische Streitkräfte dort, ab 1957 die Bundeswehr. 2006 endete die militärische "
                "Nutzung.[[altlasten]]"
            )),
            ChapterPart("2007 bis 2014: Plan und Kauf", (
                "Am 09.07.2007 beschloss der Rat einstimmig einen Rahmenplan,[[rat2007:8]] damals noch mit einem "
                "Landschaftspark von 260 Hektar und 600 bis 800 Wohnungen.[[rat2007:6]] Die Stadt kaufte "
                "das Gelände vom Bund[[altlasten]] in zwei Schritten. Seit dem 01.01.2014 gehört ihr der ganze "
                "Oldenburger Teil mit 193 Hektar; der Rest liegt in Wiefelstede und Bad "
                "Zwischenahn.[[erwerb]] Ende September 2014 machte der Rat mit einem "
                "Bebauungsplan den Weg frei, dort Geflüchtete unterzubringen.[[rat0914:7]]"
            )),
            ChapterPart("2015 bis 2016: Masterplan", (
                "Über 1.000 Anregungen kamen per Karte und E-Mail zusammen, im Juni 2015 wurde fünf Tage "
                "lang öffentlich beraten, was entstehen soll. Am 22.08.2016 beschloss der Rat den "
                "Masterplan[[masterplan]] mit bis zu 950 Wohnungen und 21,8 Hektar Geschossfläche für "
                "Gewerbe.[[doku:102]] Inzwischen rechnet die Stadt mit 1.100 Wohnungen.[[verkehr:133]]"
            )),
        ),
        sources=(
            _Q_ALTLASTEN,
            ChapterSource("rat2007", ksinr=1030, title="Rahmenplan Fliegerhorst, Beschluss"),
            _Q_ERWERB,
            ChapterSource("rat0914", ksinr=2125, title="Unterbringung von Geflüchteten, Beschluss"),
            ChapterSource("masterplan", _M_MASTERPLAN),
            ChapterSource("doku", "v:25/0153", document_id=_D_DOKU, title="Dokumentation zum Masterplan"),
            _Q_VERKEHR,
        ),
    ),
    Chapter(
        key="geld",
        title="Sanierungsgebiet und Gewerbe",
        question="Wer bezahlt den Umbau, und welche Firmen kommen?",
        fact=("2032", "bis Ende des Jahres läuft das Sanierungsgebiet"),
        parts=(
            ChapterPart("Das Sanierungsgebiet", (
                "Seit 2019 ist der Kern des Geländes Sanierungsgebiet, rund 78 Hektar.[[sanierung]] So heißt im Baurecht ein "
                "Gebiet, das eine Stadt mit Fördergeld umbaut: Bund und Land zahlen einen Teil der Kosten.[[frist]] Der Rat verlängerte die Frist im September 2024 "
                "einstimmig[[rat0924:22]] von 2027 auf Ende 2032.[[frist]] Bis Ende 2024 waren rund "
                "14,5 Mio. € ausgegeben und 6,55 Mio. € Fördergeld abgerufen.[[stand2025:59]] Wer dort ein Grundstück hat, "
                "zahlt der Stadt einen Ausgleich, wenn der Boden durch die Sanierung wertvoller wird. "
                "Neubauten und die Suche nach Munition werden nicht gefördert.[[sachstand]]"
            )),
            ChapterPart("Gewerbe in den Flugzeughallen", (
                "Bis zu 20 Hektar sind für Gewerbe vorgesehen.[[jahr2024]] Die Hallensichel, ein Bogen aus fünf "
                "alten Flugzeughallen, soll erhalten bleiben. Halle 4 verkaufte die Stadt im August 2026 an "
                "die Deutsche Post, die dort mit rund 80 Beschäftigten Briefe und Pakete für den "
                "Norden der Stadt verteilen will.[[post]]"
            )),
            ChapterPart("Was den Umbau teuer macht", (
                "Viele alte Gebäude ließen sich nicht erhalten.[[kofi:19]] Die größten Posten, die nur "
                "auf einem früheren Militärgelände anfallen, Stand 2024:[[posten:2]]"
            ), rows=(
                ("Munition suchen und räumen", "25 Mio. €", "posten:2"),
                ("Gebäude abreißen", "10 Mio. €", "posten:2"),
                ("Altlasten beseitigen", "2 Mio. €", "posten:2"),
            )),
        ),
        sources=(
            ChapterSource("sanierung", _M_SANIERUNG),
            ChapterSource("rat0924", ksinr=4297, title="Verlängerung der Sanierungsfrist, Beschluss"),
            ChapterSource("frist", _M_FRIST),
            ChapterSource("stand2025", ksinr=4477, title="Stand der Sanierungsgebiete, Präsentation"),
            _Q_SACHSTAND,
            ChapterSource("kofi", _M_KOFI, document_id=_D_GEBAEUDE, title="Zustand der alten Gebäude"),
            ChapterSource("posten", _M_KOFI, document_id=_D_KOFI,
                          title="Kosten- und Finanzierungsübersicht 2024"),
            _Q_JAHR2024,
            ChapterSource("post", url=_PM_POST, label="Stadt Oldenburg · 26.08.2026",
                          title="Folgenutzung der Halle 4 auf dem Fliegerhorst gesichert"),
        ),
    ),
)

# One question per vote whose debate names the parties' answers. No
# unambiguous answer in the minutes = no cell. The cells of FDP and BSW for
# the sports hall are from the committee twelve days before the council.
_FRAGEN = (
    PartyQuestion("2019", "Energiekonzept für das ganze Gelände?", "abgelehnt, 15 Stimmen dafür", (
        PartyAnswer("Grüne", "yes", "beantragt", 3176, 30),
        PartyAnswer("Die Linke", "yes", "senkt Heizkosten", 3176, 30),
        PartyAnswer("SPD", "no", "schon berücksichtigt", 3176, 31),
    )),
    PartyQuestion("2020", "Bebauungsplan mit der Straße beschließen?", "angenommen, 18 Gegenstimmen", (
        PartyAnswer("SPD", "yes", "zwingend nötig", 3489, 24),
        PartyAnswer("CDU", "yes", "entlastet Alexanderstraße", 3489, 23),
        PartyAnswer("WFO-LKR", "yes", "Straße ist überlastet", 3489, 24),
        PartyAnswer("FDP", "partly", "enthält sich", 3489, 23),
        PartyAnswer("Grüne", "no", "zerstört Natur", 3489, 23),
        PartyAnswer("Die Linke", "no", "für Variante 5a", 3489, 23),
        PartyAnswer("AfD", "no", "für Variante 5a", 3489, 24),
    )),
    PartyQuestion("2025", "Schießstand selbst aufgraben?", "angenommen, 10 Gegenstimmen", (
        PartyAnswer("Für Oldenburg", "yes", "beantragt", 4502, 15),
        PartyAnswer("Grüne", "yes", "Umfang klären", 4502, 15),
        PartyAnswer("CDU", "yes", "sofort Klarheit", 4502, 15),
        PartyAnswer("FDP", "yes", "unabhängig ermitteln", 4502, 15),
        PartyAnswer("BSW", "partly", "eigene Fassung", 4502, 15),
        PartyAnswer("SPD", "partly", "erst in den Ausschuss", 4502, 16),
    )),
    PartyQuestion("2026", "Sporthalle mit drei Feldern?", "angenommen, eine Gegenstimme", (
        PartyAnswer("CDU", "yes", "beantragt", 4625, 16),
        PartyAnswer("SPD", "yes", "Bedarf besteht", 4625, 17),
        PartyAnswer("Grüne", "yes", "Chance nutzen", 4625, 17),
        PartyAnswer("Für Oldenburg", "yes", "bald umsetzen", 4625, 17),
        PartyAnswer("FDP", "yes", "auch für Veranstaltungen", 4585, 9),
        PartyAnswer("BSW", "yes", "dafür", 4585, 9),
    )),
    PartyQuestion("2026", "Bebauungsplan erneut beschließen?", "angenommen, 23 Gegenstimmen", (
        PartyAnswer("SPD", "yes", "nötig für Gewerbe", 4687, 11),
        PartyAnswer("CDU", "yes", "entzerrt Verkehr", 4687, 10),
        PartyAnswer("FDP", "yes", "unverzichtbar", 4687, 10),
        PartyAnswer("Grüne", "no", "Straße unnötig", 4687, 10),
        PartyAnswer("BSW", "no", "falsche Trasse", 4687, 11),
        PartyAnswer("Für Oldenburg", "no", "kein Bedarf", 4687, 11),
        PartyAnswer("Volt", "no", "zurzeit unnötig", 4687, 11),
    )),
)

# What moved. School: committee 05.11.2019 (3102, p. 7) and 06.02.2024 (4243,
# p. 8), report 25/0491. Costs of the school without the hall: templates
# 19/0844, 20/0414, 24/0036, 26/0170. Vinyl chloride: all five values in the
# press release of 26.11.2026.
_VERSCHIEBUNGEN = (
    Shift("Fertigstellung der Grundschule", (
        ShiftStep("2019-11-05", "geplant im November 2019", 2026.5, "2026", ksinr=3102, page=7),
        ShiftStep("2024-02-06", "geplant im Februar 2024", 2028.5, "Mitte 2028", ksinr=4243, page=8),
        ShiftStep("2025-07-29", "geplant im Juli 2025", 2029.6, "Schuljahr 2029/2030",
                  matter_key="v:25/0491"),
        ShiftStep("2026-09-03", "geplant im September 2026", 2031.5, "2031", source_url=_PR_BEGH0926),
    )),
    Shift("Kosten der Grundschule", (
        ShiftStep("2019-10-22", "Stand Oktober 2019", 6.4, "6,4 Mio. €", matter_key="v:19/0844"),
        ShiftStep("2020-06-24", "Stand Juni 2020", 7.1, "7,1 Mio. €", matter_key="v:20/0414"),
        ShiftStep("2024-01-26", "Stand Januar 2024", 12.3, "12,3 Mio. €", matter_key="v:24/0036"),
        ShiftStep("2026-02-19", "Stand Februar 2026", 16, "16 Mio. €", matter_key=_M_PLANUNG_SCHULE),
    ), kind="bars", bar_label="geschätzte Kosten ohne Sporthalle",
       note="Die Schätzungen sind unterschiedlich abgegrenzt. Die von 2026 nennt die Verwaltung eine "
            "erste Orientierung."),
    Shift("Vinylchlorid im Grundwasser", (
        ShiftStep("2025-04-28", "April 2025", 3.2, "3,2", source_url=_PM_GRUNDWASSER),
        ShiftStep("2025-08-13", "August 2025", 1.9, "1,9", source_url=_PM_GRUNDWASSER),
        ShiftStep("2025-11-20", "November 2025", 0.7, "0,7", source_url=_PM_GRUNDWASSER),
        ShiftStep("2026-05-27", "Mai 2026", 1.7, "1,7", source_url=_PM_GRUNDWASSER),
        ShiftStep("2026-11-05", "November 2026", 1.5, "1,5", source_url=_PM_GRUNDWASSER),
    ), kind="bars", bar_label="Mikrogramm pro Liter an einer Messstelle am Schießstand",
       note="Der Prüfwert liegt bei 0,5. An den übrigen fünf Messstellen wurde der Stoff nicht gefunden."),
)

# What each party and group said over the years, each statement read at the
# page of the minutes behind it ([[ksinr:page]]). The group of the speaker is
# the one on the attendance list of that day.
_HALTUNGEN = (
    PartyStance("Grüne", (
        "2016 wollte sie die Straße aus dem Masterplan nehmen und getrennt beraten.[[2590:10]] 2018 lehnte "
        "sie die Aufnahme ins Hauptstraßennetz ab: Die Wohngebiete ließen sich ohne die Straße "
        "erschließen.[[2918:11]] 2019 beantragte sie ein Energiekonzept für das ganze "
        "Quartier.[[3176:30]] Gegen den Bebauungsplan stimmte sie 2020, weil der Bau Natur "
        "zerstöre,[[3489:23]] und wieder 2026: Die Straße sei nicht nötig.[[4687:10]] 2025 "
        "unterstützte sie Grabungen am Schießstand,[[4502:15]] 2026 die größere "
        "Sporthalle.[[4625:17]]")),
    PartyStance("SPD", (
        "2011 beantragte sie, die Trasse der Straße planungsrechtlich zu sichern.[[1628:23]] Den Solarpark lehnte sie im "
        "selben Jahr ab, weil ein Konzept für das ganze Gelände fehle.[[1663:6]] Ein eigenes "
        "Energiekonzept hielt sie 2019 für überflüssig.[[3176:31]] Dem Bebauungsplan "
        "stimmte sie 2020 zu,[[3489:24]] trug 2022 den Baustopp bis zum Urteil mit[[3869:28]] und war "
        "2026 wieder für die Straße.[[4687:11]] Die Grabungen am Schießstand wollte sie 2025 zuerst im "
        "Ausschuss beraten.[[4502:16]] 2026 stimmte sie für die größere Sporthalle.[[4625:17]]")),
    PartyStance("CDU", (
        "2018 hielt sie die Straße für nötig und wollte die Natur dabei so weit wie möglich "
        "schützen.[[2918:12]] Variante 5 trug sie damals nicht mit,[[2975:11]] 2020 hielt sie diese für die "
        "beste.[[3489:23]] Beim Baustopp gab sie 2022 die Sorge weiter, er solle die Straße "
        "ganz verhindern.[[3869:28]] 2025 verlangte sie am Schießstand sofortige "
        "Klarheit.[[4502:15]] 2026 setzte sie die Sporthalle mit drei Feldern durch[[4625:16]] und "
        "stimmte für die Straße, um den Verkehr im Norden zu entzerren.[[4687:10]]")),
    PartyStance("FDP", (
        "2020 enthielt sie sich: Variante 5 belaste den Knoten an der Ammerländer Heerstraße, und Klagen "
        "seien zu erwarten.[[3489:23]] 2025 nannte sie die Straße die Grundlage für ein "
        "funktionierendes Quartier[[4417:9]] und unterstützte Grabungen am "
        "Schießstand.[[4502:15]] 2026 war sie für die größere Sporthalle[[4585:9]] und für den "
        "Bebauungsplan.[[4687:10]]")),
    PartyStance("BSW", (
        "2024 bevorzugte sie Variante 5a, weil sie die Natur weniger belaste, und verlangte vor dem Bau "
        "ein Bodengutachten.[[4237:6]] Beim Schießstand legte sie 2025 eine eigene Fassung des "
        "Antrags vor.[[4502:15]] 2026 stimmte sie für die größere Sporthalle,[[4585:9]] aber gegen den "
        "Bebauungsplan: Eine Straße sei sinnvoll, die Trasse falsch.[[4687:11]]")),
    PartyStance("Für Oldenburg", (
        "2025 beantragte sie, den Schießstand vollständig zu untersuchen.[[4502:15]] Dass bis August 2026 "
        "nicht gegraben wurde, kritisierte sie.[[4702:20]] Den Bebauungsplan lehnte sie 2026 ab: Eine "
        "neue Straße passe nicht zu einem Stadtteil mit wenig Autoverkehr.[[4687:11]] Die Sporthalle "
        "mit drei Feldern wollte sie schnell umgesetzt sehen.[[4625:17]]")),
    PartyStance("Volt", (
        "2024 sprach sie sich in der Gruppe mit der FDP für einen längeren Baustopp aus.[[4237:6]] 2026 "
        "lehnte sie den Bebauungsplan ab: Die Straße sei zumindest jetzt nicht nötig.[[4687:11]]")),
    PartyStance("Die Linke", (
        "2007 unterstützte sie den Rahmenplan, vermisste aber bezahlbare Mietwohnungen für "
        "Familien.[[1030:7]] Die Straße befürwortete sie 2018, weil sie Verkehr verringere,[[2918:12]] dem "
        "Bebauungsplan stimmte sie 2020 nicht zu: Variante 5a sei leiser und koste weniger "
        "Bäume.[[3489:23]] 2019 war sie für ein Energiekonzept.[[3176:30]] 2020 wollte sie Grundstücke im "
        "Erbbaurecht vergeben statt verkaufen.[[3497:8]]")),
    PartyStance("AfD", (
        "2020 lehnte sie den Bebauungsplan ab, weil sie Variante 5a für besser hielt. Eine Straße hielt "
        "sie für nötig, sonst fehle Platz für Wachstum und Wohnungen.[[3489:24]]")),
    PartyStance("WFO-LKR", (
        "2007 dankte sie für den Rahmenplan und wollte die Bürgerinnen und Bürger breit "
        "einbinden.[[1030:7]] 2020 stimmte sie für die Straße, weil die Alexanderstraße täglich "
        "überlastet sei.[[3489:24]]")),
)

THEMENAKTE = Themenakte(
    key=KEY,
    page_slug=KEY,
    title="Fliegerhorst",
    description=(
        "Gesamtakte zum neuen Stadtteil auf dem ehemaligen Fliegerhorst im Norden Oldenburgs: Masterplan, "
        "Sanierungsgebiet, Baugebiete N-777 A bis G und Helleheide, die geplante Entlastungsstraße von der "
        "Alexanderstraße zur Ammerländer Heerstraße, der ehemalige Schießstand mit dem Verdacht auf "
        "Abfälle, Munition und Grundwasser, Grundschule und Sporthalle, Naturschutzgebiet Alexanderheide "
        "und Heidbrook. Einrichtungen, die das Gelände nur nebenbei erwähnen, gehören nicht dazu."
    ),
    public_description=(
        "Fliegerhorst Oldenburg: was gebaut wird, wie es mit der Entlastungsstraße weitergeht und was am "
        "alten Schießstand untersucht wird."
    ),
    search_terms=("N-777", "Entlastungsstraße", "ENaQ"),
    public_lead="Ein neuer Stadtteil auf dem früheren Militärflugplatz im Norden der Stadt.",
    public_summary=(
        "Auf dem früheren Fliegerhorst entstehen Wohnungen für rund 3.000 Menschen, dazu Gewerbe, eine "
        "Grundschule und Parks. Die ersten Baugebiete sind bezogen. Gestritten wird über die geplante "
        "Entlastungsstraße, deren Bebauungsplan der Rat im April 2026 zum zweiten Mal beschlossen hat, und "
        "über den ehemaligen Schießstand: Dort will die Stadt untersuchen, was im Boden liegt.",
    ),
    public_blocks=(
        TextBlock(
            "Was entsteht",
            "Wohnungen am Mittelweg, zwischen Alexanderstraße und Helleheide und rund um das alte "
            "Offizierskasino. In den Flugzeughallen soll Gewerbe einziehen. Der Stadtteil soll mit wenig "
            "Autoverkehr auskommen.",
            chapter="wohnen",
        ),
        TextBlock(
            "Was mit der Straße ist",
            "Sie soll die Alexanderstraße mit der Ammerländer Heerstraße verbinden. Das erste Stück ist "
            "fertig, der Rest führt durch den Heidbrook. Der Bebauungsplan ist beschlossen, einen Termin "
            "für den Bau gibt es nicht.",
            chapter="strasse",
        ),
        TextBlock(
            "Was am Schießstand geprüft wird",
            "Unter aufgeschüttetem Material liegt alte Munition. Ein Zeuge sagte, dort seien auch "
            "unzulässige Abfälle verbaut worden. Ein Gutachten der Stadt sah dafür keinen Beleg und keine "
            "Gefahr. Nun soll gegraben werden.",
            chapter="schiessstand",
        ),
        TextBlock(
            "Worüber gestritten wird",
            "Befürworter der Straße wollen die Alexanderstraße entlasten und Gewerbe ansiedeln. Gegner "
            "halten sie für unnötig und schädlich für die Natur, weil sie den Heidbrook zerschneidet.",
            chapter="streit",
        ),
    ),
    facts=(
        Fact("Größe", "193 Hektar in Oldenburg", _M_ERWERB, source_label="Vorlage 14/0106"),
        Fact("Eigentümerin", "Stadt Oldenburg, seit 2014", _M_ERWERB, source_label="Vorlage 14/0106"),
        Fact("Geplant für", "rund 3.000 Menschen",
             source_url=_PM_2024, source_label="Stadt Oldenburg · 02.01.2025"),
        Fact("Sanierungsgebiet", "bis Ende 2032", _M_FRIST, source_label="Vorlage 24/0540"),
        Fact("Buslinien", "310 und 322",
             source_url=_PM_BUS, source_label="Stadt Oldenburg · 12.12.2024"),
        Fact("Militärflugplatz", "bis 2006", "v:26/0969", source_label="Vorlage 26/0969"),
    ),
    chapters=_KAPITEL,
    chapters_checked="2026-12-22",
    party_questions=_FRAGEN,
    shifts=_VERSCHIEBUNGEN,
    stances=_HALTUNGEN,
    key_figures=(
        KeyFigure(
            value="250", unit="Wohnungen",
            label="waren Ende 2025 bezogen, rund 1.100 sind geplant",
            matter_key="", kind="bars", source_url=_PM_2025,
            source_note="Bezogen: 108 bis Ende 2024 und rund 140 im Jahr 2025. Geplant: Verkehrsgutachten von 2025",
            parts=(
                FigurePart("bezogen", 250, "rund 250"),
                FigurePart("geplant", 1100, "rund 1.100"),
            ),
        ),
        KeyFigure(
            value="16,1", unit="Mio. €",
            label="kostet die Entlastungsstraße nach der Schätzung von 2020",
            matter_key="", kind="shares", ksinr=4237, page=30,
            source_note="Protokollnotiz der Verwaltung, Mai 2024",
            note="Im Haushaltsentwurf 2027 stehen für den Bau insgesamt 19,7 Mio. €.",
            parts=(
                FigurePart("Land, zugesagt", 9.3, "9,3 Mio. €"),
                FigurePart("Stadt", 6.8, "6,8 Mio. €"),
            ),
        ),
        KeyFigure(
            value="36", unit="Mio. €",
            label="könnten Grundschule und Sporthalle höchstens kosten",
            matter_key=_M_PLANUNG_SCHULE, from_report=True, kind="shares",
            source_note="Erste Orientierung der Verwaltung, Februar 2026",
            parts=(
                FigurePart("Sporthalle", 20, "knapp 20 Mio. €"),
                FigurePart("Grundschule", 16, "16 Mio. €"),
            ),
        ),
        KeyFigure(
            value="25,8", unit="Mio. €",
            label="stehen bis 2032 für das Sanierungsgebiet bereit, zwei Drittel von Bund und Land",
            matter_key=_M_KOFI, from_report=True, kind="shares",
            source_note="Kosten- und Finanzierungsübersicht 2024",
            parts=(
                FigurePart("Bund und Land", 17.2, "17,2 Mio. €"),
                FigurePart("Stadt", 8.6, "8,6 Mio. €"),
            ),
        ),
    ),
    phases=(
        Phase("Rahmenplan", matter_key=_M_RAHMENPLAN, date="2007-07-09"),
        Phase("Masterplan", matter_key=_M_MASTERPLAN, date="2016-08-22"),
        Phase("Erstes Baugebiet", matter_key=_M_MITTELWEG, date="2017-06-19"),
        Phase("Sanierungsgebiet", matter_key=_M_SANIERUNG, date="2019-06-24"),
        Phase("Plan für die Straße", matter_key=_M_STRASSE, date="2026-04-13",
              status="Im Bau, erste Gebiete bezogen"),
        Phase("Grundschule", plan="Ziel: 2031"),
        Phase("Ende der Sanierung", plan="Ende 2032"),
    ),
    images=(_BILD_TOWER, _BILD_KASINO, _BILD_SHELTER, _BILD_LUFTBILD),
    title_image=0,
    track_label="Fliegerhorst",
    site=_LAGE,
    debate=Debate(
        ksinr=4687, top="6.3", matter_key=_M_STRASSE,
        positions=(
            DebatePosition(
                "Bündnis 90/Die Grünen", "dagegen",
                "Die Straße sei nicht nötig, das zeigten zwei Gutachten. Sie zerschneide "
                "wertvolle Lebensräume, Hunderte Bäume müssten fallen. Mehr als 6.000 Menschen hätten "
                "dagegen unterschrieben. Ein Änderungsantrag soll die Straße aus dem Plan nehmen."),
            DebatePosition(
                "CDU", "dafür",
                "Die Straße sei nötig, um den Verkehr im Norden zu entzerren; an der Alexanderstraße "
                "klagten die Menschen über die Belastung. Die Fehler, die das Gericht beanstandet hat, "
                "seien behoben."),
            DebatePosition(
                "FDP", "dafür",
                "Die Stadt wachse weiter. Der Plan schaffe Platz für Wohnungen und Gewerbe, die Straße "
                "entlaste die bestehenden Stadtteile."),
            DebatePosition(
                "SPD", "dafür",
                "Das Gericht habe weder die Abwägung noch den Ausgleich für die Natur in Frage gestellt. Die "
                "Straße sei für das Gewerbe nötig und entlaste Wohngebiete."),
            DebatePosition(
                "Volt", "dagegen",
                "Seit 2020 gebe es neue Erkenntnisse, die für ein Verschieben sprächen. Zumindest jetzt "
                "sei die Straße nicht nötig, die Prognose zeige sinkende Einwohnerzahlen."),
            DebatePosition(
                "BSW", "dagegen",
                "Eine Entlastungsstraße sei sinnvoll, die gewählte Strecke aber falsch. Variante 5a sei "
                "leiser, führe den Verkehr besser und koste weniger Wald."),
            DebatePosition(
                "Für Oldenburg", "dagegen",
                "Der Fliegerhorst solle ein Gebiet mit weniger Autos werden, eine neue Straße widerspreche "
                "dem. Laut einem Gutachten sei sie nicht notwendig."),
        ),
    ),
    beispielfragen=(
        "Wann wird die Entlastungsstraße am Fliegerhorst gebaut?",
        "Was wurde am Schießstand auf dem Fliegerhorst gefunden?",
        "Wie viele Wohnungen entstehen auf dem Fliegerhorst?",
    ),
    beispielfragen_kurz=(
        "Wann kommt die Straße?",
        "Was liegt am Schießstand?",
        "Wie viele Wohnungen entstehen?",
    ),
    frage_zu="zum Fliegerhorst",
    aliases=("Fliegerhorst", "Helleheide", "Entlastungsstraße Fliegerhorst"),
    default_subtopic="planung",
    min_year=2006,
    subtopics=(
        Subtopic(
            key="strasse",
            label="Entlastungsstraße und Bebauungsplan N-777 G",
            short_label="Entlastungsstraße",
            matter_patterns=(
                r"777\s*-?\s*g\b|entlastungsstra|verbindungsstra|verkehrsverbindung|verkehrsanbindung|baumoratorium|hallensichel"
                r"|heuschrecken|fliegerhorst-?\s?stra(?:ß|ss)e|verkehrsuntersuchung|trasse|tangente|stichstra",
            ),
            query_patterns=(r"entlastungsstra|verbindungsstra|n-?\s?777\s?g|trasse|moratorium|ammerländer|wechloy",),
        ),
        Subtopic(
            key="altlasten",
            label="Schießstand, Altlasten und Kampfmittel",
            short_label="Altlasten",
            matter_patterns=(
                r"schie(?:ß|ss)|altlast|pfc|sondermüll|abfall|korruption|kampfmittel|probebohrung|grundwasser|flugplatzb|hinweisgeberin"
                r"|umsetzung\s+der\s+ratsbeschlüsse|weiteres\s+vorgehen",
            ),
            query_patterns=(r"schie(?:ß|ss)|altlast|pfc|sondermüll|abfall|korruption|kampfmittel|grundwasser|flugplatzb|bäke|asbest",),
        ),
        Subtopic(
            key="natur",
            label="Naturschutzgebiet Alexanderheide, Bäume und Grünflächen",
            short_label="Natur",
            matter_patterns=(
                r"alexanderheide|naturschutz|unterschutz|biotop|pflege-?\s?und|baumfällung|faunist|ökologisch|wildschutz|fledermaus|milieustudie"
                r"|tiergruppen|landschaftspflege|naturerlebnis|heidbrook|landwirtschaft|bäkepark",
            ),
            query_patterns=(r"natur|alexanderheide|tiere|bäume|park|wald|heide",),
        ),
        Subtopic(
            key="schule",
            label="Grundschule, Kitas und Sport",
            short_label="Schule und Sport",
            matter_patterns=(r"schul|kita|kindertag|sport|turnhalle|skater|dreifeld",),
            query_patterns=(r"schule|kita|kindergarten|sport|halle|turnhalle",),
        ),
        Subtopic(
            key="energie",
            label="Quartier Helleheide und Energie",
            short_label="Energie",
            matter_patterns=(r"enaq|energie|smart|photovolta|fotovolta|voltaik|helleheide|777\s*-?\s*f\b",),
            query_patterns=(r"energie|helleheide|enaq|solar|photovolta|wärme|smart",),
        ),
        Subtopic(
            key="wohnen",
            label="Baugebiete, Grundstücke und Offizierskasino",
            short_label="Wohnen",
            matter_patterns=(
                r"777\s*-?\s*[bcde]\b|vermarkt|wohn|kasino|casino|quartiersgarage|quartiersparkplatz|modellflieger|stra(?:ß|ss)enbenennung|erbbau"
                r"|mittelweg|unterflur|investoren|los\s+\d",
            ),
            query_patterns=(r"wohn|grundstück|bauen|miete|kasino|casino|modellflieger|parken|garage",),
        ),
        Subtopic(
            key="planung",
            label="Masterplan, Sanierungsgebiet und Entwicklung des Geländes",
            short_label="Planung",
            matter_patterns=(r"masterplan|rahmenplan|sanierung|stadtumbau|zukunftsplan|werkstatt|fliegerhorst",),
            query_patterns=(r"masterplan|plan|sanierungsgebiet|kosten|fliegerhorst",),
        ),
    ),
    entity_slugs=(
        "entlastungsstrasse-fliegerhorst-wechloy",
        "entlastungsstrasse-fliegerhorst",
        "enaq",
        "smart-city-lab-enaq",
        "bebauungsplan-n-777-b",
        "bebauungsplan-n-777-c",
        "bebauungsplan-n-777-d",
        "bebauungsplan-n-777-e",
        "bebauungsplan-n-777-f",
        "bebauungsplan-n-777-g",
        "photovoltaik-kraftwerk-fliegerhorst",
        "naturschutzgebiet-alexanderheide",
        "grundschule-fliegerhorst",
        "modellflieger",
        "helleheide",
        "sporthalle-fliegerhorst",
        "flugplatzbaeke",
    ),
    matter_title_patterns=(
        r"fliegerhorst",
        r"\bn?\s?-?\s?777\s*-?\s*[a-g]\b",
        r"offiziersk?c?asino",
        r"helleheide|modellflieger|\benaq\b",
        r"alexanderheide",
        r"flugplatzbäke",
        r"entlastungsstraße\s+zwischen\s+alexanderstraße",
        r"schie(?:ß|ss)(?:bahn|stand|anlage).{0,40}fliegerhorst",
        r"gewerbegebiet\s+brokhausen",
        r"unterschutzstellung\s+des\s+heidbrooks?",
    ),
    exclude_matter_patterns=(
        r"fahrradstraßen-?\s?achse|fahrradstraße\s+quellenweg",
        r"maßnahmenplanung\s+für\s+den\s+weiteren\s+ausbau\s+der\s+kindertagesbetreuung",
        r"^wasserläufe,\s+wasserbau",
    ),
    key_matter_keys=(
        _M_RAHMENPLAN,
        _M_NSG,
        _M_MASTERPLAN,
        _M_MITTELWEG,
        _M_NETZ,
        _M_ALEXANDER,
        _M_HELLEHEIDE,
        _M_SANIERUNG,
        _M_SCHULE,
        _M_STRASSE_2020,
        _M_MORATORIUM,
        _M_HALLE,
        _M_STRASSE,
    ),
    stations=(
        (_M_RAHMENPLAN, "Rahmenplan für das ganze Gelände"),
        (_M_NSG, "Naturschutzgebiet Alexanderheide"),
        (_M_MASTERPLAN, "Masterplan für den neuen Stadtteil"),
        (_M_MITTELWEG, "Bebauungsplan für das erste Baugebiet am Mittelweg"),
        (_M_SANIERUNG, "Der Fliegerhorst wird Sanierungsgebiet"),
        (_M_SCHULE, "Eigene Grundschule für den Stadtteil"),
        (_M_STRASSE_2020, "Bebauungsplan mit der Entlastungsstraße, später unwirksam"),
        (_M_MORATORIUM, "Baustopp für die Straße bis zum Urteil"),
        (_M_HALLE, "Sporthalle mit drei Feldern"),
        (_M_STRASSE, "Bebauungsplan mit der Entlastungsstraße, zweiter Beschluss"),
    ),
    press_title_patterns=(
        r"fliegerhorst|helleheide|modellflieger|777|offizierskasino|schie(?:ß|ss)stand|flugplatzbäke|bäkepark",
    ),
    speech_mention_patterns=(
        r"fliegerhorst", r"helleheide", r"entlastungsstra(?:ß|ss)e", r"alexanderheide", r"flugplatzbäke",
    ),
    speech_sql_hints=("fliegerhorst", "helleheide", "entlastungsstra", "alexanderheide", "flugplatzbäke"),
    query_positive_patterns=(r"fliegerhorst|helleheide|entlastungsstra(?:ß|ss)e",),
    query_hint_patterns=(
        r"schie(?:ß|ss)(?:stand|bahn)|flugplatzb(?:ä|ae)ke|alexanderheide|heidbrook|b(?:ä|ae)kepark|offiziers[ck]asino|n-?\s?777",
    ),
)
