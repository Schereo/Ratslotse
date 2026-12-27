"""Curated dossier: level crossings in Oldenburg: Am Stadtrand (Ofenerdiek),
Alexanderstraße, Stedinger Straße with the bridge over the Hunte, Krusenbusch
and Klingenbergstraße, and the trains to the port of Wilhelmshaven that keep
the barriers closed.

Held against minutes, templates, attachments and the city's press releases on
22.12.2026, statement by statement.

Read at the sources and worth knowing before changing anything here:

- The press release of 18.06.2026 puts the remaining pavement at Am Stadtrand
  on the south side. That is wrong: template 26/0537 (page 1) and the plan
  shown to the committee (313102, page 49) have it on the north side.
- The 20 million euros a council member named for Alexanderstraße (3705, page
  13) are the city's third under the old law, before the state's subsidy of up
  to 75 percent (template 19/0356). They are not what the city saved.
- 29.06.2026: the council took 26/0537 off the agenda; the report was noted by
  the committee on 11.05.2026 (4651, item 6.5).
- The press release also promises shorter closing times; the head of the
  building department said in the committee that they were not the aim
  (4651, page 12). Both stand on the page.
- 24/0255 exists in three versions. The council decided on version 2; only
  the first names the 15 to 20 years for an underpass (page 2).
- The seconds the city's traffic model uses (29 and 76) came from the railway
  in 2022. The 80 and 106 seconds were measured by residents at two other
  crossings (284134) and are attributed to them.
- Freight trains: 39 a day were the railway's forecast for 2030 in the
  procedure of 2019 (77 for 2025 in the plans before, lawyers' letter 207939,
  page 5), 31 a day the count for 2024 and 76 the expectation for
  2030 of Wilhelmshaven's business development agency (minutes 4238, page 23,
  a slide without text layer; its last circle, 93, stands between 2035 and
  2040).
- Costs 2012 for Am Stadtrand and the thirds for city, railway and state were
  the law before 13.03.2020. Since then the city pays nothing when a crossing
  is removed, but it does pay for a new crossing.
- The costs of Alexanderstraße rose from version to version and do not cover
  the same construction (2009 without ancillary costs).

Left out on purpose: names of residents and of advisory members who speak for
an association, and everything about the crossings outside the city.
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

KEY = "bahnuebergaenge"

_PRESSE = "https://www.oldenburg.de/metanavigation/presse/pressemitteilung/news/"
_PM_UNFAELLE = _PRESSE + "oberbuergermeister-fordert-deutsche-bahn-zu-mehr-verantwortung-auf.html"  # 20.01.2025
_PM_ABSENKUNG = _PRESSE + "startschuss-fuer-strassenbauarbeiten-an-der-alexanderstrasse.html"  # 10.03.2025
_PM_SPERRUNG = _PRESSE + "sperrung-der-alexanderstrasse-bis-19-september-verlaengert.html"  # 17.07.2025
_PM_SANIERUNG = _PRESSE + (
    "fussgaengerbruecke-krusenbusch-sanierungsarbeiten-erhalten-bauwerk-fuer-fuenf-weitere-jahre.html")  # 22.09.2025
_PM_HALT_SUED = _PRESSE + "bahnhalt-im-stadtsueden-stadt-will-fruehzeitig-richtige-weichen-stellen.html"  # 04.11.2025
_PM_RISS = _PRESSE + "stadt-fordert-neubau-der-maroden-eisenbahnbruecke.html"  # 07.11.2025
_PM_RESOLUTION = _PRESSE + "rascher-neubau-der-huntebruecke-rat-macht-mit-resolution-druck.html"  # 02.12.2025
_PM_LUECKE = _PRESSE + "lueckenschluss-alexanderstrasse-bau-in-abschnitten-statt-langer-vollsperrung.html"  # 05.02.2026
_PM_KLAPPBRUECKE = _PRESSE + "eisenbahnklappbruecke-ueber-die-hunte-gesperrt.html"  # 04.05.2026
_PM_STADTRAND = _PRESSE + (
    "bahnuebergang-am-stadtrand-sicherheit-jetzt-statt-perfekter-loesung-irgendwann.html")  # 18.06.2026
_PM_PHASE_2 = _PRESSE + "lueckenschluss-alexanderstrasse-zweite-bauphase-steht-vor-dem-abschluss.html"  # 17.09.2026
_SEITE_HUNTE = (
    "https://www.oldenburg.de/startseite/stadtraum/verkehr-mobilitaet/oeffentliche-verkehrsmittel/bahn/neuigkeiten/"
    "sanierung-und-ersatz-der-eisenbahnklappbruecke.html")  # 26.01.2026
_PM_PHASE_3 = _PRESSE + "arbeiten-an-der-alexanderstrasse-gehen-in-den-dritten-bauabschnitt-ueber.html"  # 27.10.2026

_M_VARIANTEN = "v:12/0220"
_M_KLAGE = "v:19/0714"
_M_ALEXANDER = "v:21/0225"
_M_STADTRAND = "v:24/0255"
_M_ZEITEN = "v:24/0744"
_M_STEDINGER = "v:24/0756"
_M_HALT = "v:26/0372"
_M_SUED = "v:26/0429"
_M_FRAGEN = "v:26/0537"

_D_MESSUNG = 284134  # request with the closing times residents measured
_D_VEREINBARUNG = 231563  # agreement on the bridge at Alexanderstraße

# Sources several chapters cite.
_Q_STADTRAND = ChapterSource("stadtrand", url=_PM_STADTRAND, label="Stadt Oldenburg · 18.06.2026",
                             title="Bahnübergang Am Stadtrand: Sicherheit jetzt")
_Q_FRAGEN = ChapterSource("fragen", _M_FRAGEN)
_Q_SACHSTAND = ChapterSource("sachstand", url=ris.template_url(26803), label="Vorlage 24/0255",
                             title="Bahnübergang Am Stadtrand: Sachstand")
_Q_BESCHLUSS = ChapterSource("beschluss", _M_STADTRAND)
_Q_RAT2024 = ChapterSource("rat2024", ksinr=4294, title="Zwischenlösung Am Stadtrand, Debatte im Rat")
_Q_VA2022 = ChapterSource("va2022", ksinr=3819, title="Gutachten zur Unterführung, Verkehrsausschuss November 2022")
_Q_VA2023 = ChapterSource("va2023", ksinr=4066, title="Varianten für den Übergang, Verkehrsausschuss Dezember 2023")
_Q_VA2024 = ChapterSource("va2024", ksinr=4241, title="Stedinger Straße und Schranken, Verkehrsausschuss November 2024")
_Q_VA2025 = ChapterSource("va2025", ksinr=4420, title="Brücke Krusenbusch, Debatte im Verkehrsausschuss August 2025")
_Q_VA1125 = ChapterSource("va1125", ksinr=4430, title="Huntebrücke und Krusenbusch, Verkehrsausschuss November 2025")
_Q_VA0326 = ChapterSource("va0326", ksinr=4649, title="Am Stadtrand und Huntebrücke, Verkehrsausschuss März 2026")
_Q_VA0526 = ChapterSource("va0526", ksinr=4651, title="Debatte über den Gehweg, Verkehrsausschuss Mai 2026")
_Q_VA0626 = ChapterSource("va0626", ksinr=4652, title="Neue Brücke im Süden, Verkehrsausschuss Juni 2026")
_Q_AUDIT = ChapterSource("audit", ksinr=4653, title="Ergebnis der Sicherheitsprüfung, Verkehrsausschuss August 2026")
_Q_VEREINBARUNG = ChapterSource("vereinbarung", _M_ALEXANDER)
_Q_HALT = ChapterSource("halt", _M_HALT)
_Q_SUED = ChapterSource("sued", _M_SUED)
_Q_STEDINGER = ChapterSource("stedinger", _M_STEDINGER)

_BILD_STADTRAND = DossierImage(
    256539, 45, "Bahnübergang Am Stadtrand mit offenen Schranken, Ampeln und Lärmschutzwänden",
    clip=(0.222, 0.366, 0.778, 0.765), credit="Foto: Bernard Gruppe, 2021", caption="Stadtrand")
_BILD_LAGEPLAN = DossierImage(
    313102, 49, "Lageplan: der Bahnübergang Am Stadtrand mit neuer Straße neben den Gleisen, Zebrastreifen und einem Gehweg",
    clip=(0.055, 0.19, 0.71, 0.86), light=True, credit="Plan: Stadt Oldenburg, Mai 2026", caption="Plan für Am Stadtrand")
# The freely licensed photos are listed in council/themenbilder/QUELLEN.md.
_BILD_ALEXANDER = DossierImage(
    0, 0, "Der frühere Bahnübergang Alexanderstraße mit geschlossenen Schranken, davor warten Autos",
    file="bahnuebergang-alexanderstrasse-2018",
    credit="Foto: JoachimKohler-HB, 2018, CC BY-SA 4.0, Ausschnitt",
    credit_url="https://commons.wikimedia.org/wiki/File:Beschrankter_Bahn%C3%BCbergang_Alexanderstra%C3%9Fe_in_Oldenburg.jpg",
    caption="Alexanderstr.")
_BILD_HUNTE = DossierImage(
    0, 0, "Ein roter Regionalzug fährt über die Klappbrücke der Bahn an der Hunte",
    file="huntebruecke-2026",
    credit="Foto: JoachimKohler-HB, 2026, CC BY-SA 4.0, Ausschnitt",
    credit_url="https://commons.wikimedia.org/wiki/File:DB_RE1_auf_der_Rollklappbr%C3%BCcke_in_Oldenburg_(2026).jpg",
    caption="Hunte")
_BILD_ZUG = DossierImage(
    0, 0, "Ein Zug der Nordwestbahn auf der Strecke in Ofenerdiek",
    file="zug-ofenerdiek-2015",
    credit="Foto: JoachimKohler-HB, 2015, CC BY-SA 4.0, Ausschnitt",
    credit_url="https://commons.wikimedia.org/wiki/File:Alstom_Coradia_Lint_41_NWB_VT647_378_in_Oldenburg-Ofenerdiek.jpg",
    caption="Ofenerdiek")

_KAPITEL = (
    Chapter(
        key="umbau",
        title="Der Umbau Am Stadtrand",
        question="Was wird in Ofenerdiek gebaut, und wann?",
        fact=("April 2027", "soll der Umbau beginnen"),
        parts=(
            ChapterPart("Automatische Schranken", (
                "Heute werden die Schranken von Hand bedient, und die alte Anlage ist anfällig für Störungen. Künftig "
                "schließen sie automatisch wie am Karuschenweg.[[stadtrand]] Dazu kommen eine Ampel und ein Gerät, das "
                "meldet, ob der Übergang frei ist.[[va0526:52]]"
            )),
            ChapterPart("Eine neue Straße neben den Gleisen", (
                "Östlich der Bahn entsteht eine Straße parallel zur Ofenerdieker Straße. Dort können Autos auf 160 "
                "Metern warten, ohne die große Kreuzung mit Bardieksweg und Weißenmoorstraße zu blockieren. Wer der "
                "neuen Straße folgt, hat Vorfahrt. Das verlangt die Bahn, damit niemand mehr auf den Gleisen auf eine "
                "Lücke wartet.[[stadtrand]]"
            )),
            ChapterPart("Vom Beschluss bis zur Fertigstellung", (
                "So ein Umbau dauert sonst mindestens fünf Jahre, hier sollen zweieinhalb reichen. Für die Schranken "
                "braucht die Bahn etwa sechs Wochen.[[va0526:46]] Dafür wird der Übergang 2027 "
                "voll gesperrt.[[va0526:11]]"
            ), rows=(
                ("27.05.2024", "Rat lässt den Umbau vorbereiten", "rat2024:8"),
                ("Mai 2026", "Genehmigung für die Bahn liegt vor", "va0526:10"),
                ("April 2027", "Die Bahn beginnt mit den Schranken", "va0526:10"),
                ("Dezember 2027", "Alles soll fertig sein", "stadtrand"),
            )),
        ),
        sources=(_Q_STADTRAND, _Q_VA0526, _Q_RAT2024),
    ),
    Chapter(
        key="weg",
        title="Ein Gehweg statt zwei",
        question="Warum gibt es Kritik am Umbau?",
        image=_BILD_LAGEPLAN,
        parts=(
            ChapterPart("Zu Fuß nur noch auf der Nordseite", (
                "Der schmale Weg auf der Südseite fällt weg und wird mit einer Schranke gesperrt. Die Bahn verlangt, "
                "dass sich zwei Lastwagen auf dem Übergang begegnen können. Dafür wird der Platz gebraucht. Den "
                "Übergang selbst zu verbreitern ginge frühestens in fünf Jahren.[[fragen]]"
            )),
            ChapterPart("Rad und Zebrastreifen", (
                "Fahrräder bekommen einen Schutzstreifen auf der Straße und eigene Flächen zum Warten, es gilt "
                "Tempo 30.[[fragen]] Zu Fuß geht es an zwei beleuchteten Zebrastreifen und einem rot markierten Überweg "
                "über die Straße.[[stadtrand]]"
            )),
            ChapterPart("Was dagegen gesagt wird", (
                "Rund zwei Drittel gehen heute auf der Südseite und müssten künftig zweimal die Straße queren, sagte ein "
                "beratendes Mitglied im Verkehrsausschuss.[[va0526:11]] Auch der Bürgerverein Ofenerdiek hat Vorbehalte. "
                "Der Fahrradclub ADFC trägt den Umbau trotz Bedenken mit.[[va0626:17]] Fachleute von außen haben den Plan "
                "auf seine Sicherheit geprüft. Ihren Rat, einen Überweg anzuheben, lehnte die Stadt ab, weil dort "
                "jeden Tag rund 250 Busse fahren.[[audit:57]] Zur Sorge um den Schulweg sagt sie, über den Übergang führe "
                "kein regulärer Weg zu einer Grundschule.[[stadtrand]]"
            )),
        ),
        sources=(_Q_FRAGEN, _Q_STADTRAND, _Q_VA0526, _Q_VA0626, _Q_AUDIT),
    ),
    Chapter(
        key="tunnel",
        title="Warum es keinen Tunnel gibt",
        question="Weshalb wird Am Stadtrand nicht gleich eine Unterführung gebaut?",
        fact=("15 bis 20 Jahre", "würde eine Unterführung dauern"),
        parts=(
            ChapterPart("Was dagegen spricht", (
                "Die Bahn rechnet mit 15 bis 20 Jahren und setzt ihr Geld zurzeit an anderen Stellen "
                "ein.[[sachstand]] Ein Gutachten zeigte 2022 außerdem, dass viele Wege mit der damals geplanten "
                "Unterführung länger würden: mit dem Rad im Norden mehr als fünf statt knapp zwei "
                "Minuten.[[va2022:39]] Der Stau würde sich eher verlagern als auflösen.[[va2022:8]]"
            )),
            ChapterPart("Das Ziel bleibt", (
                "Der Rat hat 2024 beides beschlossen: erst die neuen Schranken, auf lange Sicht ein Weg unter den Gleisen "
                "hindurch. Dafür lässt die Stadt eine weitere Variante untersuchen, mit eigenen Tunneln für Fuß und Rad "
                "am Stadtrand und am Karuschenweg.[[beschluss]]"
            )),
            ChapterPart("Was die Lösungen 2012 gekostet hätten", (
                "Damals hätten sich Bahn, Bund und Stadt die Kosten geteilt.[[varianten]]"
            ), rows=(
                ("Übergang verbessern", "3,7 Mio. €", "varianten"),
                ("Straße unter die Bahn", "20 bis 27,2 Mio. €", "varianten"),
                ("Straße über die Bahn", "20,7 Mio. €", "varianten"),
                ("Bahn höher legen", "42,9 Mio. €", "varianten"),
                ("Bahn tiefer legen", "87,8 Mio. €", "varianten"),
            )),
        ),
        sources=(_Q_SACHSTAND, _Q_VA2022, _Q_BESCHLUSS, ChapterSource("varianten", _M_VARIANTEN)),
    ),
    Chapter(
        key="schranken",
        title="Wie lange die Schranken zu sind",
        question="Warum wartet man so lange, und wird es besser?",
        fact=("20 bis 25 Minuten", "pro Stunde zu, erwartete Pro Bahn 2023 für Am Stadtrand"),
        parts=(
            ChapterPart("Gerechnet und gemessen", (
                "Das Gutachten für die Stadt rechnet mit 29 Sekunden für einen Personenzug und 76 für einen Güterzug. Die "
                "Zahlen stammen von der Bahn.[[zeiten]] Bürgerverein und Pro Bahn haben an zwei anderen Übergängen selbst "
                "gemessen und kamen auf 80 Sekunden für Personenzüge und 106 für Güterzüge.[[messung:2]] Mit den erwarteten Zügen seien die Schranken "
                "Am Stadtrand künftig 20 bis 25 Minuten pro Stunde zu, sagte Pro Bahn 2023.[[va2023:8]] Eine Grenze, wie lange Schranken zu sein dürfen, gibt es "
                "nicht.[[grenze]]"
            )),
            ChapterPart("Was der Umbau bringt", (
                "Automatische Schranken sind kürzer zu, sagt die Stadt.[[stadtrand]] Das Ziel des Umbaus sei das aber "
                "nicht. Es gehe darum, Staus und Unfälle zu vermeiden.[[va0526:12]]"
            )),
            ChapterPart("Züge bei offenen Schranken", (
                "Schon 2015 am Hemmelsbäker Kanalweg[[hemmelsbaeker:1]] und 2018 am Bürgerbuschweg[[bahn0918:10]] fuhren "
                "Züge durch, ohne dass die Schranken geschlossen waren. Im Januar 2025 wurde die Anlage Am Stadtrand repariert, Mitarbeitende der "
                "Bahn sicherten den Übergang von Hand.[[unfaelle]]"
            ), rows=(
                ("11.01.2025", "Zu früh freigegeben, ein Zug erfasst ein Auto, zwei Verletzte", "unfaelle"),
                ("16./17.01.2025", "Güterzüge fahren nachts bei offenen Schranken durch", "unfaelle"),
                ("19.01.2025", "Offenbar fährt auch ein Personenzug bei offenen Schranken durch", "unfaelle"),
            )),
        ),
        sources=(
            ChapterSource("zeiten", _M_ZEITEN),
            ChapterSource("messung", _M_ZEITEN, document_id=_D_MESSUNG, title="Gemessene Schließzeiten, Anlage zum Antrag"),
            _Q_VA2023,
            ChapterSource("grenze", url=ris.template_url(9894), label="Vorlage 11/0767",
                          title="Schrankenschließungen im Stadtgebiet"),
            _Q_STADTRAND, _Q_VA0526,
            ChapterSource("hemmelsbaeker", "v:15/0467", document_id=149900, title="Antwort der Bahn vom Juni 2015"),
            ChapterSource("bahn0918", ksinr=2942, title="Störungen am Bürgerbuschweg, Bahnausschuss September 2018"),
            ChapterSource("unfaelle", url=_PM_UNFAELLE, label="Stadt Oldenburg · 20.01.2025",
                          title="Oberbürgermeister fordert Deutsche Bahn zu mehr Verantwortung auf"),
        ),
    ),
    Chapter(
        key="alexanderstrasse",
        title="Die Brücke an der Alexanderstraße",
        question="Was ist fertig, und wann ist die Straße wieder frei?",
        image=_BILD_ALEXANDER,
        parts=(
            ChapterPart("Zug oben, Straße unten", (
                "Hier fuhren täglich rund 21.000 Autos und 3.300 Fahrräder über die Gleise, mehr als an jedem "
                "anderen Übergang in Oldenburg.[[vereinbarung]] Jetzt fährt der Zug über eine Brücke, und "
                "2025 wurde die Straße darunter tiefer gelegt.[[absenkung]]"
            )),
            ChapterPart("Was noch gebaut wird", (
                "Zwischen der Brücke und der Bürgerfelder Straße werden Kanäle und Straße erneuert.[[luecke]] Weil die "
                "Arbeiten an den Kanälen aufwendiger waren als gedacht, wird die Straße nicht mehr 2026 "
                "frei.[[phase2]]"
            )),
            ChapterPart("Wann was gesperrt ist", (
                "Zu Fuß kommt man an der Baustelle vorbei, für Autos und Fahrräder sind Umleitungen "
                "ausgeschildert.[[phase3]]"
            ), rows=(
                ("24.03.2025", "Straße unter der Brücke gesperrt", "absenkung"),
                ("Juli 2025", "Sperrung bis zum 19.09.2025 verlängert", "sperrung"),
                ("Bis 29.01.2027", "Bürgerfelder Straße bis Feldstraße für Autos gesperrt", "phase3"),
                ("Februar 2027", "Eine Spur soll frei sein", "phase2"),
                ("Frühjahr 2027", "Alles soll fertig sein", "phase2"),
            )),
        ),
        sources=(
            _Q_VEREINBARUNG,
            ChapterSource("absenkung", url=_PM_ABSENKUNG, label="Stadt Oldenburg · 10.03.2025",
                          title="Startschuss für Straßenbauarbeiten an der Alexanderstraße"),
            ChapterSource("luecke", url=_PM_LUECKE, label="Stadt Oldenburg · 05.02.2026",
                          title="Lückenschluss Alexanderstraße: Bau in Abschnitten"),
            ChapterSource("phase2", url=_PM_PHASE_2, label="Stadt Oldenburg · 17.09.2026",
                          title="Lückenschluss Alexanderstraße: Zweite Bauphase"),
            ChapterSource("phase3", url=_PM_PHASE_3, label="Stadt Oldenburg · 27.10.2026",
                          title="Alexanderstraße: Dritter Bauabschnitt beginnt"),
            ChapterSource("sperrung", url=_PM_SPERRUNG, label="Stadt Oldenburg · 17.07.2025",
                          title="Sperrung der Alexanderstraße bis 19. September verlängert"),
        ),
    ),
    Chapter(
        key="hunte",
        title="Stedinger Straße und Huntebrücke",
        question="Warum hängt der Übergang in Osternburg an einer Brücke?",
        image=_BILD_HUNTE,
        parts=(
            ChapterPart("Eine höhere Brücke würde die Übergänge ersetzen", (
                "Die Klappbrücke der Bahn über die Hunte ist rund 70 Jahre alt.[[riss]] Die Bahn plant daneben "
                "eine neue, feste Brücke.[[va0326:27]] Sie wird höher, damit Schiffe hindurchpassen. Dann lägen die "
                "Gleise auch an der Stedinger Straße so hoch, dass die Straße darunter Platz hat.[[va0326:28]] Fertig "
                "sein soll sie zwischen Mitte der 2030er-Jahre und 2040.[[va0326:7]]"
            )),
            ChapterPart("Bis dahin neue Technik", (
                "Eine Unterführung für die Straße lohnt sich deshalb nach Ansicht der Stadt kaum noch. Die "
                "Bahn erneuert zuerst die Technik der Schranken, für die Strecke nach Bremen bis 2029, für die nach "
                "Osnabrück bis 2030.[[stedinger]]"
            )),
            ChapterPart("Lange aufgeschoben, jetzt beschädigt", (
                "Schon 2012 untersuchten Stadt, Bahn und Schifffahrtsverwaltung eine feste Brücke.[[va0712:9]] 2019 sah die "
                "Bahn auf lange Sicht keinen technischen Grund, die alte zu ersetzen. Zahlen sollte, wer eine neue haben "
                "will.[[bahn2019:1]] Der Rat forderte im Dezember 2025 einstimmig, sofort eine feste Brücke mit drei Gleisen "
                "zu planen.[[resolution]] Im Januar 2026 sagte die Bahn zu, die Planung aufzunehmen. Die alte Brücke setzt sie bis "
                "dahin instand.[[neubauhunte]] Zwei Gleise hält sie bisher für ausreichend.[[va0326:6]]"
            ), rows=(
                ("November 2025", "Riss, wochenlang fallen Züge aus", "riss"),
                ("Januar 2026", "Die Brücke klappt für Schiffe nicht mehr auf", "klappbruecke"),
                ("März 2026", "Schaden an einem Träger", "klappbruecke"),
                ("17. bis 21.05.2026", "Reparatur, kein Zug fährt", "klappbruecke"),
            )),
        ),
        sources=(
            ChapterSource("riss", url=_PM_RISS, label="Stadt Oldenburg · 07.11.2025",
                          title="Stadt fordert Neubau der maroden Eisenbahnbrücke"),
            _Q_VA0326, _Q_STEDINGER,
            ChapterSource("neubauhunte", url=_SEITE_HUNTE, label="Stadt Oldenburg · 26.01.2026",
                          title="Sanierung und Ersatz der Eisenbahnklappbrücke"),
            ChapterSource("va0712", ksinr=1821, title="Machbarkeit einer festen Brücke, Verkehrsausschuss Juli 2012"),
            ChapterSource("bahn2019", "v:19/0157", document_id=199866, title="Antwort der Bahn vom Februar 2019"),
            ChapterSource("resolution", url=_PM_RESOLUTION, label="Stadt Oldenburg · 02.12.2025",
                          title="Rascher Neubau der Huntebrücke: Rat macht Druck"),
            ChapterSource("klappbruecke", url=_PM_KLAPPBRUECKE, label="Stadt Oldenburg · 04.05.2026",
                          title="Eisenbahnklappbrücke über die Hunte gesperrt"),
        ),
    ),
    Chapter(
        key="krusenbusch",
        title="Krusenbusch und Klingenbergstraße",
        question="Wo kommt man im Süden künftig über die Gleise?",
        fact=("471-mal", "am Tag wird die Brücke genutzt"),
        parts=(
            ChapterPart("Die alte Brücke hält nicht mehr lange", (
                "Die Brücke für Fuß und Rad verbindet Krusenbusch mit Bümmerstede. 2025 wurde sie saniert und hält "
                "damit mindestens fünf weitere Jahre.[[sanierung]] An einem Werktag wird sie 471-mal "
                "genutzt.[[va0626:86]]"
            )),
            ChapterPart("Der Tunnel ist vom Tisch", (
                "Lange plante die Stadt hier eine Unterführung.[[tunnel]] 2020 gab der Rat dafür weiteres Geld "
                "frei.[[planung]] Statt der anfangs geschätzten 5,35 Mio. € sollte sie 2024 aber rund 22 Mio. € "
                "kosten.[[va0424:68]] Deshalb und wegen der Eingriffe in die Natur verfolgt die Stadt sie nicht "
                "weiter.[[va0626:87]]"
            )),
            ChapterPart("Eine neue Brücke, aber an welcher Stelle?", (
                "Die Stadt empfiehlt die Klingenbergstraße, gut einen Kilometer entfernt.[[va0626:94]] Dort ließe sich "
                "ein Bahnhalt mitdenken,[[sued]] und es wäre Platz für flache Rampen von gut 200 Metern Länge.[[va0925:13]] Am alten Ort reicht "
                "der Platz auf einer Seite nicht für eine solche Rampe.[[va0925:12]] Der Bürgerverein Krusenbusch möchte "
                "die Brücke trotzdem dort behalten, mit Rampen statt Aufzügen.[[va1125:18]] Beide Stellen liegen im "
                "Naturschutzgebiet.[[va0626:15]] Im Juni 2026 war noch nicht entschieden. Beginnt "
                "das Genehmigungsverfahren 2027, rechnet die Stadt bis zum Baubeginn mit zwei bis zweieinhalb "
                "Jahren.[[va0626:14]] Einen neuen Übergang mit "
                "Schranken lehnt die Bahn aus Sicherheitsgründen ab.[[va2025:7]]"
            )),
        ),
        sources=(
            ChapterSource("sanierung", url=_PM_SANIERUNG, label="Stadt Oldenburg · 22.09.2025",
                          title="Fußgängerbrücke Krusenbusch: Sanierungsarbeiten"),
            _Q_VA0626,
            ChapterSource("tunnel", "v:15/0899"),
            ChapterSource("planung", "v:20/0693"),
            ChapterSource("va0424", ksinr=4227, title="Varianten für Krusenbusch, Verkehrsausschuss April 2024"),
            _Q_SUED,
            ChapterSource("va0925", ksinr=4424, title="Varianten für die Brücke, Verkehrsausschuss September 2025"),
            _Q_VA1125, _Q_VA2025,
        ),
    ),
    Chapter(
        key="strecke",
        title="Die Klage und die Güterzüge",
        question="Wie viele Züge fahren zum Hafen, und was wollte die Stadt?",
        fact=("über 9.000", "Einwendungen kamen gegen den Ausbau"),
        parts=(
            ChapterPart("Klage gegen den Ausbau", (
                "Die Bahn baut die Strecke nach Wilhelmshaven für den Hafen aus.[[rat2019:20]] Über den Lärmschutz "
                "einigten sich Stadt und Bahn 2012 vor Gericht. Die Bahn schlug danach Wände vor, die an Wohngebieten meist "
                "4 Meter hoch sind.[[vergleich:1]] Gegen den Plan für die Stadt mit 8 Kilometern solcher Wände[[plan2019:5]] gab es "
                "über 9.000 Einwendungen.[[rat2019:21]] Der Rat zog 2019 vor Gericht, vor allem weil er die erwartete Zahl der "
                "Güterzüge für zu niedrig hielt.[[rat2019:19]] Im Oktober 2020 wies das Bundesverwaltungsgericht die "
                "Klage ab.[[urteil]]"
            )),
            ChapterPart("Die Umfahrung kam nicht", (
                "Im November 2012 forderte der Rat, dass Güterzüge auf einer neuen Strecke an der Autobahn 29 um Oldenburg "
                "herumfahren.[[rat2012:28]] Ein Vergleich kam damals auf 224 bis 344 Mio. € für die Umfahrung und 276 bis "
                "299 Mio. € für den Ausbau in der Stadt mit einer neuen Huntebrücke.[[umfahrung:20]] 2018 rechnete die Stadt "
                "mit 550 Mio. € für die Umfahrung, Bahn und Bund mit 825 Mio. €.[[bahn0818:6]] Geld gaben Bund und Land "
                "dafür nicht.[[rat2019:20]]"
            )),
            ChapterPart("Wie viele Güterzüge am Tag", (
                "Die Bahn rechnete 2019 mit 39 Güterzügen am Tag für das Jahr 2030.[[rat2019:19]] In den Plänen davor standen 77 "
                "für 2025.[[anwalt:5]] Die Wirtschaftsförderung von Wilhelmshaven erwartet mehr als die 39.[[hafen:23]]"
            ), rows=(
                ("2024", "31", "hafen:23"),
                ("2030, erwartet", "76", "hafen:23"),
                ("Nach 2035, erwartet", "93", "hafen:23"),
            )),
        ),
        sources=(
            ChapterSource("rat2019", ksinr=3182, title="Klage gegen den Ausbau der Strecke, Debatte im Rat"),
            ChapterSource("vergleich", "v:13/0054", document_id=116277, title="Schreiben der Bahn zum Vergleich von 2012"),
            ChapterSource("urteil", url=ris.template_url(23514), label="Vorlage 21/0137",
                          title="Auswertung des Urteils vom 15.10.2020"),
            ChapterSource("plan2019", ksinr=3229, title="Der genehmigte Plan für die Stadt, Bahnausschuss August 2019"),
            ChapterSource("rat2012", ksinr=1758, title="Forderung nach einer Umfahrung, Rat im November 2012"),
            ChapterSource("umfahrung", ksinr=1722, title="Vergleich von Ausbau und Umfahrung, Beratung 2012"),
            ChapterSource("bahn0818", ksinr=2941, title="Kosten der Umfahrung, Bahnausschuss August 2018"),
            ChapterSource("anwalt", _M_KLAGE, document_id=207939, title="Möglichkeiten einer Klage, Schreiben der Anwälte 2019"),
            ChapterSource("hafen", ksinr=4238, title="Güterverkehr zum Hafen, Vortrag aus Wilhelmshaven im Juni 2024"),
        ),
    ),
    Chapter(
        key="geld",
        title="Wer bezahlt und wer entscheidet",
        question="Was kostet es die Stadt, einen Bahnübergang zu ersetzen?",
        fact=("0 €", "zahlt die Stadt, wenn ein Übergang ersetzt wird"),
        parts=(
            ChapterPart("Ersetzen kostet die Stadt nichts mehr", (
                "Wird ein Übergang durch Brücke oder Tunnel ersetzt, zahlen seit März 2020 der Bund die Hälfte, die Bahn "
                "ein Drittel und das Land ein Sechstel.[[vereinbarung]] Deshalb zahlt die Stadt für die Brücke an der "
                "Alexanderstraße nichts. Vorher hätte sie ein Drittel übernehmen müssen, bis zu drei Viertel davon konnte "
                "das Land fördern.[[altesrecht]] Bleibt der Übergang, kann das anders sein.[[va2023:7]]"
            )),
            ChapterPart("Wer was entscheidet", (
                "Gleise und Schranken sind Sache der Bahn, das Eisenbahn-Bundesamt muss zustimmen.[[va0526:10]] Um die "
                "Straße davor kümmert sich die Stadt.[[sachstand]] Größere Arbeiten an den Gleisen gehen nur, wenn die "
                "Strecke gesperrt ist. Am Stadtrand wäre das nach Angaben der Stadt frühestens ab 2031 wieder "
                "möglich.[[stadtrand]]"
            )),
            ChapterPart("Was die Stadt selbst bezahlt", (
                "Wo ein neuer Weg über die Gleise dazukommt, zahlt die Stadt. Fördergeld ist möglich.[[neubau:7]]"
            ), rows=(
                ("Neue Straße Am Stadtrand", "1,26 Mio. €, Haushaltsentwurf 2027", "entwurf2027"),
                ("Neue Brücke an der Klingenbergstraße", "10,7 Mio. €", "va0626:87"),
                ("Neue Brücke in Krusenbusch", "10 Mio. €", "va0626:87"),
            )),
        ),
        sources=(
            _Q_VEREINBARUNG,
            ChapterSource("altesrecht", url=ris.template_url(17628), label="Vorlage 19/0356",
                          title="Aufhebung des Bahnübergangs Alexanderstraße, Kosten nach altem Recht"),
            _Q_VA2023, _Q_VA0526, _Q_SACHSTAND, _Q_STADTRAND,
            ChapterSource("neubau", ksinr=2040, title="Unterführung und neue Querungen, Verkehrsausschuss Mai 2014"),
            ChapterSource("entwurf2027", url=ris.file_url(317267) + "#page=45", label="Haushaltsentwurf 2027",
                          title="Investitionen, Bahnübergang Am Stadtrand"),
            _Q_VA0626,
        ),
    ),
    Chapter(
        key="weitere",
        title="Bahnhalt, zweiter Weg über die Hunte, andere Übergänge",
        question="Was ist sonst an den Gleisen geplant?",
        image=_BILD_ZUG,
        parts=(
            ChapterPart("Bahnhalte in Ofenerdiek und im Süden", (
                "Darüber entscheidet die Landesnahverkehrsgesellschaft. Den Halt in Ofenerdiek hielt sie 2018 für nicht machbar, weil der "
                "Fahrplan keinen weiteren Halt zulasse.[[lnvg:1]] Den Bau schätzte sie auf mehr als 5 Mio. €.[[lnvg:2]] Im Umkreis "
                "von anderthalb Kilometern leben rund 15.200 Menschen.[[lnvg:4]] Inzwischen prüft die Landesgesellschaft die nächsten Schritte. Voraussetzung "
                "ist, dass der Regionalzug RS3 jede Stunde bis Wilhelmshaven fährt.[[halt]] Der Umbau Am Stadtrand steht "
                "dem Halt nicht im Weg.[[va0326:9]] Einen Halt in Krusenbusch lehnte die Gesellschaft 2023 ab. Planung und Bau "
                "eines Halts dauern nach ihren Angaben rund zehn Jahre.[[va0423:4]] Im Süden sieht die Stadt nun die "
                "Klingenbergstraße als möglichen Ort. Der Halt würde grob geschätzt 3,5 Mio. € kosten und muss noch geprüft "
                "werden.[[va0626:90]]"
            )),
            ChapterPart("Ein zweiter Weg über die Hunte", (
                "Zu Fuß und mit dem Rad geht es heute nur auf der Ostseite über die Klappbrücke. Die Stadt möchte "
                "auch den Dienstweg der Bahn auf der Westseite öffnen. So entstünde eine Runde um den Alten "
                "Stadthafen.[[westweg]] Die Bahn sah 2018 zusätzliche Schranken als offene Frage[[dienstweg:1]] und verlangte, dass sich die "
                "Stadt dauerhaft an den Kosten beteiligt.[[dienstweg:2]] Ob das technisch geht, soll ein Gutachten "
                "klären.[[va2024:19]]"
            )),
            ChapterPart("Drögen-Hasen-Weg, Schützenweg und Artillerieweg", (
                "Am Drögen-Hasen-Weg wollte die Bahn 2021 die Technik erneuern. Die Straße muss dafür 7 Meter breit sein, "
                "damit sich zwei Lastwagen begegnen können. Zwei Bäume standen dem im Weg.[[droegen]] Am Schützenweg und "
                "am Artillerieweg fehlt der Platz für einen Radfahrstreifen, der zu einer eigenen Wartefläche führen "
                "könnte, stellte die Stadt 2021 fest.[[schuetzen]]"
            )),
        ),
        sources=(
            ChapterSource("lnvg", "v:19/0286", document_id=201811, title="Prüfung der Landesnahverkehrsgesellschaft, 2018"),
            _Q_HALT, _Q_VA0326, _Q_VA0626,
            ChapterSource("va0423", ksinr=4061, title="Bahnverkehr in der Region, Vortrag im Verkehrsausschuss 2023"),
            ChapterSource("westweg", "v:23/0123"),
            ChapterSource("dienstweg", "v:19/0033", document_id=198287, title="Antwort der Bahn vom November 2018"),
            _Q_VA2024,
            ChapterSource("droegen", url=ris.template_url(24201), label="Vorlage 21/0615/1",
                          title="Baumfällungen am Bahnübergang Drögen-Hasen-Weg"),
            ChapterSource("schuetzen", url=ris.template_url(24011), label="Vorlage 21/0560",
                          title="Flächen für Radfahrende an Schützenweg und Artillerieweg"),
        ),
    ),
)

# One question per vote or debate whose minutes name the parties' answers. No
# unambiguous answer = no cell. December 2023 was a debate without a vote.
_FRAGEN_PARTEIEN = (
    PartyQuestion("2012", "Eine Umfahrung an der Autobahn fordern?", "angenommen, eine Gegenstimme, 20 Enthaltungen", (
        PartyAnswer("Grüne", "yes", "einzig sinnvolle Lösung", 1758, 22),
        PartyAnswer("Die Linke", "yes", "seit 2007 gefordert", 1758, 23),
        PartyAnswer("CDU", "yes", "gegen hohe Schutzwände", 1758, 24),
        PartyAnswer("SPD", "partly", "Stadtstrecke weiter planen", 1758, 23),
        PartyAnswer("FDP", "partly", "Stadtstrecke weiter planen", 1758, 24),
    )),
    PartyQuestion("2019", "Gegen den Ausbau der Strecke klagen?", "angenommen, zwei Gegenstimmen", (
        PartyAnswer("Die Linke", "yes", "Prognose zu niedrig", 3182, 19),
        PartyAnswer("CDU", "yes", "Lärmschutz reicht nicht", 3182, 20),
        PartyAnswer("SPD", "yes", "zweifelt an den Zahlen", 3182, 20),
        PartyAnswer("FDP", "yes", "trotz großer Zweifel", 3182, 21),
        PartyAnswer("Grüne", "yes", "volle Unterstützung", 3182, 21),
        PartyAnswer("AfD", "yes", "Stadt muss klagen", 3182, 22),
    )),
    PartyQuestion("2021", "Brücke an der Alexanderstraße bauen?", "einstimmig angenommen", (
        PartyAnswer("SPD", "yes", "hilft den Anwohnern", 3705, 14),
        PartyAnswer("CDU", "yes", "hilft den Anwohnern", 3705, 14),
        PartyAnswer("Die Linke", "yes", "Stadt zahlt nichts", 3705, 13),
        PartyAnswer("WFO-LKR", "yes", "seit 60 Jahren gefordert", 3705, 14),
    )),
    PartyQuestion("2023", "Am Stadtrand gleich eine Unterführung?", "beraten, nicht abgestimmt", (
        PartyAnswer("CDU", "yes", "Schranken bald meist zu", 4066, 7),
        PartyAnswer("Die Linke", "partly", "neigt zur Unterführung", 4066, 8),
        PartyAnswer("FDP", "yes", "langfristig denken", 4066, 8),
        PartyAnswer("Grüne", "partly", "Kosten und Nutzen abwägen", 4066, 7),
    )),
    PartyQuestion("2024", "Erst neue Schranken, später die Unterführung?", "einstimmig angenommen", (
        PartyAnswer("SPD", "yes", "endlich eine Lösung", 4294, 7),
        PartyAnswer("Grüne", "yes", "Vorschläge der Vereine", 4294, 7),
        PartyAnswer("CDU", "yes", "hofft auf Unterführung", 4294, 8),
        PartyAnswer("BSW", "yes", "Unterführung weit weg", 4294, 8),
        PartyAnswer("FDP", "yes", "hofft auf Unterführung", 4294, 8),
    )),
    PartyQuestion("2026", "Am Stadtrand nur noch ein Gehweg?", "beraten, nicht abgestimmt", (
        PartyAnswer("Grüne", "yes", "Sicherheit geht vor", 4652, 17),
        PartyAnswer("CDU", "yes", "bringt eine Verbesserung", 4651, 11),
        PartyAnswer("BSW", "yes", "Platz ist zu eng", 4651, 11),
        PartyAnswer("SPD", "partly", "Kritik am Gehweg bleibt", 4651, 10),
    )),
    PartyQuestion("2026", "Die neue Brücke im Süden verlegen?", "beraten, noch offen", (
        PartyAnswer("CDU", "yes", "liegt in der Mitte", 4652, 14),
        PartyAnswer("FDP", "yes", "liegt in der Mitte", 4652, 15),
        PartyAnswer("Grüne", "yes", "und Krusenbusch erhalten", 4652, 14),
        PartyAnswer("BSW", "partly", "Naturschutz fraglich", 4652, 15),
    )),
)

# What moved: the finish at Am Stadtrand and the costs of Alexanderstraße.
_VERSCHIEBUNGEN = (
    Shift("Umbau Am Stadtrand fertig", (
        ShiftStep("2024-05-27", "geschätzt im Mai 2024", 2028.9, "in 4 bis 5 Jahren", matter_key=_M_STADTRAND),
        ShiftStep("2026-05-11", "geplant im Mai 2026", 2027.55, "Juli 2027", ksinr=4651, page=53),
        ShiftStep("2026-06-18", "geplant im Juni 2026", 2027.95, "Dezember 2027", source_url=_PM_STADTRAND),
    )),
    Shift("Kosten der Brücke Alexanderstraße", (
        ShiftStep("2009-05-18", "Mai 2009", 26.3, "26,3 Mio. €", ksinr=1261, page=4),
        ShiftStep("2019-05-20", "Mai 2019", 40, "40 Mio. €", ksinr=3120, page=20),
        ShiftStep("2021-03-22", "März 2021", 59.05, "59 Mio. €", matter_key=_M_ALEXANDER),
    ), kind="bars", bar_label="Erwartete Kosten",
       note="Die Zahlen von 2019 und 2021 enthalten Mehrwertsteuer und Verwaltung."),
)

# What each party and group said over the years, each statement read at the
# page of the minutes behind it ([[ksinr:page]]). The group of the speaker is
# the one on the attendance list of that day.
_HALTUNGEN = (
    PartyStance("SPD", (
        "An der Alexanderstraße war sie 2009 für die Lösung, die dann gebaut wurde,[[1261:4]] und stimmte 2021 im Rat "
        "dafür.[[3705:14]] 2012 forderte sie eine Umfahrung für Güterzüge, wollte aber zugleich die Strecke in der Stadt "
        "weiter planen.[[1758:23]] 2019 wollte sie bei der Bahn eine Kreuzung Am Stadtrand ohne Schranken "
        "beantragen.[[3122:17]] Im selben Jahr stimmte sie für die Klage gegen den Ausbau.[[3182:20]] Die kleine Lösung "
        "für Ofenerdiek reichte ihr Anfang 2024 nicht,[[4226:17]] im Mai trug sie den Beschluss mit.[[4294:7]] 2026 "
        "blieb sie bei ihrer Kritik am einseitigen Gehweg,[[4651:10]] lobte aber später, wie die Stadt vor Ort "
        "informierte.[[4653:17]] In Krusenbusch hielt sie 2025 einen Tunnel für teurer, aber besser als eine "
        "Brücke.[[4424:10]] Neue Schranken dort sind ihr zu gefährlich.[[4420:8]] Für die Huntebrücke regte sie an, dass die "
        "Stadt Geld für die Planung vorstreckt.[[4513:27]]")),
    PartyStance("CDU", (
        "Der Umbau der Alexanderstraße sollte 2009 nur der erste Schritt sein.[[1261:5]] Als die Bahn 2012 ihre "
        "Lärmschutzwände gezeigt hatte, forderte sie eine Umfahrung an der Autobahn.[[1758:24]] 2021 stimmte sie der Brücke zu "
        "und wollte auch andere Übergänge ersetzen.[[3705:14]] Die Klage gegen den Ausbau nannte sie 2019 "
        "unausweichlich.[[3182:20]] Für Ofenerdiek wollte sie 2023 schnell elektrische Schranken,[[4062:4]] Ende des "
        "Jahres lieber gleich eine Unterführung.[[4066:7]] Dem Beschluss von 2024 stimmte sie in der Hoffnung auf eine "
        "spätere Unterführung zu.[[4294:8]] Den Umbau hält sie für eine Verbesserung.[[4651:11]] Bei der Huntebrücke "
        "fürchtet sie, dass es noch 20 bis 30 Jahre dauert.[[4513:27]] Einen Tunnel in Krusenbusch findet sie zu "
        "teuer.[[4424:11]] Die neue Brücke soll an die Klingenbergstraße.[[4652:14]]")),
    PartyStance("Grüne", (
        "2012 hielt sie eine Umfahrung für Güterzüge für nötig, weil sich nicht alle Übergänge ersetzen "
        "ließen,[[1723:12]] und beantragte im Rat, nur noch darauf zu setzen.[[1758:22]] Die Klage unterstützte sie 2019 voll.[[3182:21]] In Ofenerdiek war sie im Frühjahr 2023 für "
        "elektrische Schranken als Zwischenlösung.[[4062:4]] Ende des Jahres wollte sie bei der Unterführung Kosten und "
        "Nutzen abwägen,[[4066:7]] 2024 stimmte sie den Schranken zu.[[4294:7]] Den Umbau mit einem Gehweg trägt sie "
        "wegen der Sicherheit mit.[[4652:17]] Damit die Schranken an der Stedinger Straße früher neue Technik bekommen, "
        "sollte die Stadt der Bahn Geld anbieten.[[4241:19]] Die neue Huntebrücke soll drei Gleise "
        "bekommen.[[4513:27]] Im Süden will sie die neue Brücke und die alte behalten.[[4652:14]]")),
    PartyStance("BSW", (
        "2024 stimmte sie den neuen Schranken in Ofenerdiek zu, nannte die weit entfernte Unterführung aber keinen "
        "Zustand für den Stadtteil.[[4294:8]] 2026 sagte sie, man müsse mit dem engen Platz "
        "auskommen.[[4651:11]] Für Krusenbusch drängte sie 2025 auf eine schnelle Lösung.[[4420:7]] Bei der "
        "Klingenbergstraße fragte sie, ob im Naturschutzgebiet gebaut werden darf.[[4652:15]] Der Bahn warf sie vor, nur "
        "in kleinen Abschnitten zu denken.[[4513:27]] Dass die Stadt Geld für die Huntebrücke vorstreckt, sah sie "
        "skeptisch.[[4513:28]]")),
    PartyStance("FDP", (
        "Sich 2011 auf eine Umfahrung an der Autobahn festzulegen, war ihr zu klein gedacht. Sie wollte eine Lösung "
        "mit dem Umland.[[1663:19]] Ein Jahr später wollte sie die Umfahrung und zugleich weitere Pläne für die Strecke in der "
        "Stadt.[[1758:24]] Der Klage stimmte sie 2019 trotz großer Zweifel zu.[[3182:21]] Für Ofenerdiek wollte sie "
        "2023, damals in einer Gruppe mit Volt, gleich eine Unterführung[[4066:8]] und stimmte 2024 der Zwischenlösung zu.[[4294:8]] 2026 warnte sie, dass "
        "die Bahn bei zu viel Widerstand abspringen könnte.[[4651:12]] Eine Brücke mit Aufzügen findet sie nicht "
        "barrierefrei genug.[[4420:8]] Im Süden ist sie für die Klingenbergstraße.[[4652:15]]")),
    PartyStance("Für Oldenburg", (
        "Gegen einen Tunnel in Krusenbusch wandte sie 2025 ein, dass der Rat ihn nie beschlossen habe und viele Frauen "
        "sich im Dunkeln in Tunneln unwohl fühlten.[[4424:11]] Der Forderung nach einer neuen Huntebrücke stimmte sie "
        "zu, glaubte aber nicht an eine Wirkung.[[4513:27]]")),
    PartyStance("AfD", (
        "2019 sah sie die Stadt in der Pflicht, gegen den Ausbau zu klagen.[[3182:22]] 2024 kritisierte sie, dass in "
        "Ofenerdiek lange der Mut zu Entscheidungen gefehlt habe.[[4294:7]]")),
    PartyStance("Die Linke", (
        "Nach eigenen Angaben forderte sie seit 2007 als erste eine Strecke für Güterzüge an der Autobahn.[[1758:23]] 2012 "
        "lehnte sie deshalb auch einzelne Lösungen für Am Stadtrand[[1809:13]] und die Stedinger Straße ab.[[1721:20]] Bei der Klage 2019 "
        "sah sie gute Chancen.[[3182:19]] Der Brücke an der Alexanderstraße stimmte sie 2021 zu.[[3705:13]] In "
        "Ofenerdiek neigte sie 2023 zu einer Unterführung, ohne sich festzulegen.[[4066:8]]")),
    PartyStance("WFO-LKR", (
        "Nach dem Urteil wollte sie 2021, dass die Bahn schnell weiterbaut.[[3741:4]] Der Brücke an der "
        "Alexanderstraße stimmte sie zu.[[3705:14]]")),
)

THEMENAKTE = Themenakte(
    key=KEY,
    page_slug=KEY,
    title="Bahnübergänge",
    description=(
        "Gesamtakte zu den Bahnübergängen in Oldenburg: Am Stadtrand in Ofenerdiek mit Zwischenlösung und Unterführung, "
        "Brücke und Straßenbau an der Alexanderstraße, Stedinger Straße und Klappbrücke der Bahn über die Hunte, "
        "Fußgängerbrücke Krusenbusch und Klingenbergstraße, Schließzeiten, Ausbau der Strecke Oldenburg–Wilhelmshaven "
        "mit Klage und Umfahrung, Bahnhalte. Die Cäcilienbrücke und andere Straßenbrücken gehören nicht dazu."
    ),
    public_description=(
        "Bahnübergänge in Oldenburg: was Am Stadtrand gebaut wird, wann die Alexanderstraße wieder frei ist und wie es "
        "an der Stedinger Straße und in Krusenbusch weitergeht."
    ),
    search_terms=("Bahnübergang",),
    public_lead=(
        "Am Stadtrand in Ofenerdiek kommen 2027 automatische Schranken. An der Alexanderstraße fährt der Zug schon über "
        "eine Brücke."
    ),
    public_summary=(
        "In Oldenburg kreuzen viele Straßen die Gleise, und oft steht man lange vor der Schranke. Ersetzt wurde bisher "
        "der Übergang an der Alexanderstraße. In Ofenerdiek soll eine Unterführung erst später folgen, in Osternburg "
        "hängt alles an einer neuen Brücke über die Hunte.",
    ),
    public_blocks=(
        TextBlock(
            "Was Am Stadtrand gebaut wird",
            "Automatische Schranken und eine neue Straße neben den Gleisen, damit wartende Autos die Kreuzung nicht mehr "
            "blockieren.",
            chapter="umbau",
        ),
        TextBlock(
            "Warum kein Tunnel kommt",
            "Eine Unterführung würde nach Angaben der Bahn 15 bis 20 Jahre dauern. Sie bleibt das Ziel, die Schranken "
            "sind eine Zwischenlösung.",
            chapter="tunnel",
        ),
        TextBlock(
            "Wann die Alexanderstraße frei ist",
            "Im Februar 2027 soll eine Spur öffnen, im Frühjahr die ganze Straße. Bis dahin werden Kanäle und Fahrbahn "
            "erneuert.",
            chapter="alexanderstrasse",
        ),
        TextBlock(
            "Worüber gestritten wird",
            "Am Stadtrand gibt es künftig nur noch auf einer Seite einen Gehweg. Viele nutzen heute die andere.",
            chapter="weg",
        ),
    ),
    facts=(
        Fact("Am Stadtrand", "Umbau ab April 2027", source_url=_PM_STADTRAND,
             source_label="Mitteilung der Stadt, 18.06.2026", place=(8.2014, 53.1859)),
        Fact("Alexanderstraße", "Brücke fertig, Straße bis Frühjahr 2027 im Bau", source_url=_PM_PHASE_2,
             source_label="Mitteilung der Stadt, 17.09.2026", place=(8.2009, 53.1657)),
        Fact("Stedinger Straße", "Neue Technik bis 2030, später eine Brücke", _M_STEDINGER,
             source_label="Vorlage 24/0756", place=(8.2365, 53.1377)),
        Fact("Klingenbergstraße", "Neue Brücke für Fuß und Rad vorgeschlagen", _M_SUED,
             source_label="Vorlage 26/0429", place=(8.2404, 53.1088)),
        Fact("Krusenbusch", "Alte Brücke, 2025 saniert", source_url=_PM_SANIERUNG,
             source_label="Mitteilung der Stadt, 22.09.2025", place=(8.2418, 53.0970)),
    ),
    chapters=_KAPITEL,
    chapters_checked="2026-12-22",
    party_questions=_FRAGEN_PARTEIEN,
    shifts=_VERSCHIEBUNGEN,
    stances=_HALTUNGEN,
    key_figures=(
        KeyFigure(
            value="7.800", unit="Kfz",
            label="fahren am Tag über die Straße Am Stadtrand",
            matter_key="", ksinr=4653, page=53, kind="bars",
            source_note="Sicherheitsprüfung 2026, gezählt im Februar 2025",
            parts=(
                FigurePart("Am Stadtrand", 7800, "7.800"),
                FigurePart("Weißenmoorstraße", 7200, "7.200"),
                FigurePart("Ofenerdieker Straße", 4600, "4.600"),
            ),
        ),
        KeyFigure(
            value="10,7", unit="Mio. €",
            label="würde die neue Brücke an der Klingenbergstraße kosten",
            matter_key="", ksinr=4652, page=87, kind="bars",
            source_note="Schätzung der Stadt, Juni 2026",
            parts=(
                FigurePart("Klingenbergstraße", 10.7, "10,7 Mio. €"),
                FigurePart("Krusenbusch", 10, "10 Mio. €"),
            ),
        ),
        KeyFigure(
            value="59", unit="Mio. €",
            label="sollte die Brücke an der Alexanderstraße kosten",
            matter_key=_M_ALEXANDER, document_id=_D_VEREINBARUNG, page=4, kind="shares",
            source_note="Vereinbarung von 2021",
            parts=(
                FigurePart("Bund", 29.5, "29,5 Mio. €"),
                FigurePart("Bahn", 19.7, "19,7 Mio. €"),
                FigurePart("Land", 9.8, "9,8 Mio. €"),
            ),
        ),
        KeyFigure(
            value="76", unit="Güterzüge",
            label="am Tag erwartet die Wirtschaftsförderung Wilhelmshaven für 2030",
            matter_key="", ksinr=4238, page=23, kind="bars",
            source_note="Wirtschaftsförderung Wilhelmshaven, Juni 2024",
            parts=(
                FigurePart("2024", 31, "31"),
                FigurePart("2030", 76, "76"),
            ),
        ),
    ),
    phases=(
        Phase("Klage gegen den Ausbau", matter_key=_M_KLAGE, date="2019-09-30", status="Im Oktober 2020 abgewiesen"),
        Phase("Ja zur Brücke Alexanderstraße", matter_key=_M_ALEXANDER, date="2021-03-22"),
        Phase("Zwischenlösung Am Stadtrand", matter_key=_M_STADTRAND, date="2024-05-27",
              status="Umbau genehmigt, Baubeginn im April 2027"),
        Phase("Alexanderstraße fertig", plan="Frühjahr 2027"),
        Phase("Umbau Am Stadtrand", plan="April bis Dezember 2027"),
        Phase("Neue Huntebrücke", plan="Mitte der 2030er bis 2040"),
    ),
    images=(_BILD_STADTRAND, _BILD_ALEXANDER, _BILD_HUNTE, _BILD_ZUG),
    title_image=0,
    track_label="Bahnübergänge",
    debate=Debate(
        ksinr=4651, top="6.5/6.6/6.8",
        positions=(
            DebatePosition(
                "Verwaltung", "dafür",
                "Die derzeitige Lage sei nicht länger tragbar, eine Unterführung könne noch Jahre oder Jahrzehnte "
                "dauern. Für einen Gehweg auf beiden Seiten fehle der Platz, der heutige Weg im Süden sei eher ein "
                "Trampelpfad."),
            DebatePosition(
                "SPD", "",
                "Anregungen aus dem März seien aufgenommen worden, die Kritik am einseitigen Gehweg bleibe aber. Der "
                "Schulweg müsse sicher sein, und die Stadt solle die Menschen im Stadtteil noch einmal informieren."),
            DebatePosition(
                "CDU", "dafür",
                "Der Vorschlag stelle nicht alle zufrieden, verbessere aber die Lage. Weitere Ideen seien willkommen, "
                "solange sie das Projekt nicht gefährden."),
            DebatePosition(
                "Bündnis 90/Die Grünen", "",
                "Der schmale Weg werde viel genutzt, die Vorgaben für die Planung ließen ihn aber nicht zu. Das müsse die Stadt "
                "den Betroffenen verständlich erklären."),
            DebatePosition(
                "BSW", "dafür",
                "Der enge Platz müsse akzeptiert werden. In der Vergangenheit seien vielleicht falsche Erwartungen "
                "geweckt worden."),
            DebatePosition(
                "FDP", "",
                "Offene Fragen müssten geklärt werden. Sei der Widerstand zu groß, verfolge die Bahn solche Vorhaben "
                "erfahrungsgemäß nicht weiter."),
        ),
    ),
    beispielfragen=(
        "Wann wird der Bahnübergang Am Stadtrand in Oldenburg umgebaut?",
        "Warum wird am Bahnübergang in Ofenerdiek kein Tunnel gebaut?",
        "Wann ist die Alexanderstraße in Oldenburg wieder frei?",
    ),
    beispielfragen_kurz=(
        "Wann wird Am Stadtrand gebaut?",
        "Warum kein Tunnel?",
        "Wann ist die Alexanderstraße frei?",
    ),
    frage_zu="zu den Bahnübergängen",
    aliases=(
        "Bahnübergänge", "Bahnübergang Am Stadtrand", "Bahnübergang Ofenerdiek", "Bahnübergang Alexanderstraße",
        "Bahnübergang Stedinger Straße",
    ),
    default_subtopic="strecke",
    min_year=2006,
    subtopics=(
        Subtopic(
            key="stadtrand",
            label="Bahnübergang Am Stadtrand in Ofenerdiek",
            short_label="Am Stadtrand",
            matter_patterns=(r"am\s+stadtrand|ofenerdiek|weißenmoor|karuschen",),
            query_patterns=(r"stadtrand|ofenerdiek|weißenmoor|karuschen",),
        ),
        Subtopic(
            key="alexanderstrasse",
            label="Bahnübergang Alexanderstraße",
            short_label="Alexanderstraße",
            matter_patterns=(r"alexanderstra|feldstra",),
            query_patterns=(r"alexanderstra|feldstra",),
        ),
        Subtopic(
            key="osternburg",
            label="Stedinger Straße, Huntebrücke, Krusenbusch und Klingenbergstraße",
            short_label="Osternburg und Süden",
            matter_patterns=(
                r"stedinger|osternburg|krusenbusch|bümmerstede|klingenberg|sprungweg|dwaschweg|hemmelsbäker|klappbrücke"
                r"|huntebrücke",
            ),
            query_patterns=(r"stedinger|osternburg|krusenbusch|bümmerstede|sprungweg|hemmelsbäker|klappbrücke|hunte",),
        ),
        Subtopic(
            key="strecke",
            label="Bahnstrecke Oldenburg–Wilhelmshaven und weitere Übergänge",
            short_label="Bahnstrecke",
            matter_patterns=(r"planfeststellung|stadtstrecke|umfahrung|umgehung|bürgerbusch|drögen|schützenweg|artillerie|bahn|pfa",),
            query_patterns=(r"bahn|zug|züge|schranke|lärm|güterzug|umfahrung|wilhelmshaven",),
        ),
    ),
    entity_slugs=(
        "bahnuebergang-am-stadtrand",
        "bahnuebergang-alexanderstrasse",
        "bahnuebergang-ofenerdiek",
        "bahnuebergang-buergerbuschweg",
        "bahnquerung-krusenbusch",
        "bahnunterfuehrung-krusenbusch-kreyenbrueck",
        "eisenbahnueberfuehrung-krusenbusch",
        "eisenbahnbruecke-ueber-die-hunte",
        "eisenbahnklappbruecke",
        "stadtteilbahnhoefe",
        "bahnhof-ofenerdiek",
        "ofenerdieker-bahnhof",
        "bahnumgehung",
        "bahnumfahrung",
        "bahnumfahrung-a-29",
        "eisenbahnumfahrung",
        "eisenbahn-gueterumgehungsstrecke",
        "bahnstrecke-ol-whv",
        "bahnstrecke-wilhelmshaven",
        "eisenbahn-ausbaustrecke-ol-whv",
    ),
    matter_title_patterns=(
        r"bahnüberg[aä]ng",
        r"\bbü[\s-]+(?:alexanderstra|am\s+stadtrand)",
        r"bahnquerung|straßenverbindung\s+kreyenbrück",
        r"eisenbahnkreuzungsvereinbarung",
        r"schrankenschlie(?:ß|ss)",
        r"(?:tunnel|querung|unterführung|überführung|fußgängerbrücke|bahndurchstich).{0,60}krusenbusch",
        r"krusenbusch.{0,60}(?:tunnel|unterführung|überführung|fußgängerbrücke)",
        r"huntebrücke|klappbrücke|bahnunterführung",
        r"bahnhaltepunkt|bahnstationen|bahnhof\s+ofenerdiek|haltepunkt.{0,20}ofenerdiek",
        r"planfeststellung.{0,60}(?:eisenbahn|bahnstrecke|stadtstrecke|\bpfa\b|\babs\b)",
        r"(?:eisenbahn|bahnstrecke|stadtstrecke|\bpfa\b).{0,60}planfeststellung",
        r"ausbau\s+der\s+(?:stadt|bahn|eisenbahn)strecke|gesamtbahnkonzept|schienenausbau|bahndrehkreuz",
        r"bahnstrecke\s+(?:1522|oldenburg|wilhelmshaven|zwischen\s+wilhelmshaven|whv|ol\b)",
        r"(?:eisen)?bahn(?:güter)?-?(?:umgehung|umfahrung)|umgehungstrasse|umgehungsstrecke|bahnvergleich",
        r"stadtteilbahnh|eisenbahnbrücke\s+über\s+die\s+hunte",
    ),
    exclude_matter_patterns=(
        r"autobahn|bremsvorgänge|küstenkanal|cäcilienbrücke|wanderweg|wendestelle|rastanlage",
        r"parksituation|parkplatzsituation|bebauungsplan|oskar-homt|^anfragen\s+und\s+anregungen",
        r"lärmschutzmaßnahmen\s+für\s+die\s+umgehungstrasse",
    ),
    key_matter_keys=(
        _M_KLAGE,
        _M_ALEXANDER,
        _M_STADTRAND,
        _M_ZEITEN,
        _M_STEDINGER,
        _M_HALT,
        _M_SUED,
        _M_FRAGEN,
    ),
    stations=(
        (_M_KLAGE, "Rat klagt gegen den Ausbau der Strecke"),
        (_M_ALEXANDER, "Vereinbarung über die Brücke Alexanderstraße"),
        (_M_STADTRAND, "Rat beschließt neue Schranken Am Stadtrand"),
        (_M_STEDINGER, "Neue Technik statt Unterführung an der Stedinger Straße"),
        (_M_SUED, "Zwei Standorte für die Brücke im Süden verglichen"),
    ),
    press_title_patterns=(
        r"bahnüberg|bahnquerung|\bbü\b|krusenbusch|stadtrand|stadtstrecke|alexanderstraße|klappbrücke|huntebrücke"
        r"|eisenbahnbrücke|bahnhalt",
    ),
    speech_mention_patterns=(
        r"bahnüberg[aä]ng", r"schrankenschlie", r"huntebrücke", r"klappbrücke", r"umgehungstrasse", r"krusenbusch",
        r"klingenbergstraße",
    ),
    speech_sql_hints=(
        "bahnüberg", "schrankenschlie", "huntebrücke", "klappbrücke", "umgehungstrasse", "krusenbusch", "klingenberg",
    ),
    query_positive_patterns=(r"bahnüberg[aä]ng|schranken?(?:schlie|zeit)|fußgängerbrücke\s+krusenbusch",),
    query_hint_patterns=(r"schranke|klappbrücke|huntebrücke|umfahrung|alexanderstraße|ofenerdiek",),
)
