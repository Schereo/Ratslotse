"""Curated dossier: the new stadium on the Maastrichter Straße (content only).

The pilot of the curated topic pages; the rules for matching files, press and
speeches stand at the end of ``THEMENAKTE``. Chapters, positions and the
table of the parties were held against the documents on 21.12.2026, statement
by statement — each one names its source.

Left out on purpose: the "ceiling of 55.44 Mio. €" and the "3.5 % higher
rent" (both only stand in a group's question, 26/0944); the number of bomb
craters (the evaluation is a map, not a count); a date for the opening after
"Anfang 2029".
"""
from __future__ import annotations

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
    ManualOverride,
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

KEY = "stadion-maastrichter-strasse"

#: Press releases of the city that state what no council decision does.
_PRESSE = "https://www.oldenburg.de/metanavigation/presse/pressemitteilung/news/"
_PM_ENTWURF = _PRESSE + "neue-hoelle-des-nordens-so-soll-der-stadion-neubau-aussehen.html"  # 08.05.2026
_PM_BEGEHREN = _PRESSE + "angezeigtes-buergerbegehren-zum-stadion-neubau-ist-unzulaessig.html"  # 11.05.2026
_PM_VERTRAG = _PRESSE + "vertrag-fuer-bau-des-neuen-stadions-unter-dach-und-fach.html"  # 05.06.2026
_PM_EU = _PRESSE + "stadion-neubau-eu-und-kommunalaufsicht-geben-endgueltig-gruenes-licht.html"  # 12.08.2026
_PM_SPATENSTICH = _PRESSE + "neue-arena-nimmt-gestalt-an.html"  # 02.10.2026
_PM_VERWEISUNG = _PRESSE + "stadion-neubau-beschaeftigt-den-rat-auch-ohne-eigenen-tagesordnungspunkt.html"  # 22.12.2026

_WIRTSCHAFTSPLAN = 316389  # attachment to 26/0901, tables on pages 3 and 8

# Sources several chapters cite. The report 22/0905 of 18.11.2022 has no
# decision of its own; it is attached to 22/1006.
_Q_VERTRAG = ChapterSource("vertrag", "v:26/0396")
_Q_NEUBAU = ChapterSource("neubau", "v:24/0158")
_Q_ANFRAGE = ChapterSource("anfrage", "v:26/0944")
_Q_BUERG = ChapterSource("buerg", "v:26/0374")
_Q_PAUSE = ChapterSource("pause", "v:26/1009")
_Q_AUSSTIEG = ChapterSource("ausstieg", "v:26/1009", document_id=317888,
                            title="Stellungnahme der Stadiongesellschaft vom 18.12.2026")
_Q_BERICHT = ChapterSource("bericht", "v:22/1006", document_id=257543,
                           title="Bericht der Verwaltung vom 18.11.2022: Vorgeschichte und Marschwegstadion")
_Q_BEGRUENDUNG = ChapterSource("begruendung", "v:26/0172", document_id=304856,
                               title="Begründung zum Bebauungsplan 831, Februar 2026")
_Q_ENTWURF = ChapterSource("entwurf", url=_PM_ENTWURF, label="Stadt Oldenburg · 08.05.2026",
                           title="Neue „Hölle des Nordens“: So soll der Stadion-Neubau aussehen")
_Q_RECHTSKRAFT = ChapterSource("rechtskraft", url=_PM_VERTRAG, label="Stadt Oldenburg · 05.06.2026",
                               title="Vertrag für Bau des neuen Stadions unter Dach und Fach")
_Q_VERWEISUNG = ChapterSource("verweisung", url=_PM_VERWEISUNG, label="Stadt Oldenburg · 22.12.2026",
                              title="Stadion-Neubau beschäftigt den Rat auch ohne eigenen Tagesordnungspunkt")
_Q_SPATENSTICH = ChapterSource("spatenstich", url=_PM_SPATENSTICH, label="Stadt Oldenburg · 02.10.2026",
                               title="Neue Arena nimmt Gestalt an")

# Attachment "Visualisierungen Stadionneubau" to 26/0396. Page 1 is the
# aerial view with the seat numbers printed on it; page 5 is the same view
# without them. The strip at the foot of every page carries the logo of the
# company; cut to the shape of the page it would stand there halved, so it
# stays out and the credit names them.
_OHNE_LOGO = (0.0, 0.0, 1.0, 0.912)
_VISUALISIERUNG = "Visualisierung: Stadion Oldenburg GmbH & Co. KG"
_BILD_LUFT = DossierImage(
    309093, 5, "Visualisierung: das geplante Stadion aus der Luft, daneben Weser-Ems-Hallen und Parkplatz",
    clip=_OHNE_LOGO, credit=_VISUALISIERUNG, caption="Von oben")
_BILD_VORPLATZ = DossierImage(
    309093, 2, "Visualisierung: Vorplatz und Eingang Nord-West",
    clip=_OHNE_LOGO, credit=_VISUALISIERUNG, caption="Vorplatz")
_BILD_TRIBUENE = DossierImage(
    309093, 3, "Visualisierung: Tribüne am Eingang Nord-Ost",
    clip=_OHNE_LOGO, credit=_VISUALISIERUNG, caption="Tribüne")
_BILD_INNEN = DossierImage(
    309093, 4, "Visualisierung: Blick ins Stadion",
    clip=_OHNE_LOGO, credit=_VISUALISIERUNG, caption="Innen")
_BILD_MARSCHWEG = DossierImage(
    0, 0, "Das Marschwegstadion aus der Luft, davor das Freizeitbad Olantis, dahinter Wohnhäuser",
    file="marschwegstadion-luftbild-2010",
    credit="Foto: Bin im Garten, CC BY-SA 3.0, Ausschnitt",
    credit_url="https://commons.wikimedia.org/wiki/File:Oldenburg_Luftaufnahme_PD_151.JPG",
    caption="2010")
# Title page of the species protection report (attachment to 26/0172): the
# photo of the site from the air, taken before the clearing.
_BILD_GELAENDE = DossierImage(
    304863, 1, "Das Baufeld aus der Luft: ein Wall mit Büschen und Bäumen, dahinter Gebäude und Parkplätze",
    clip=(0.434, 0.2475, 0.916, 0.4735),
    credit="Foto: planungsgruppe grün, Artenschutzbeitrag 2026")

# At most three parts per chapter (Tim, 21.12.2026). Amounts that "In Zahlen"
# shows (price, loan, grant, yearly deficits) are not repeated here.
_KAPITEL = (
    Chapter(
        key="kosten",
        title="Der Preis und was er abdeckt",
        question="Was ist im Preis enthalten, was fehlt, und kann er noch steigen?",
        fact=("50,4 Mio. €", "waren 2024 für den Bau veranschlagt"),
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
                "Die Kosten der Inbetriebnahme fallen ab 2028 an. Beziffert sind sie noch nicht "
                "verlässlich, im Beihilfeverfahren standen 2,2 Mio. € als Platzhalter;[[anfrage]] "
                "über eine Bürgschaft dafür soll der Rat später "
                "entscheiden.[[vertrag, buerg]] Die Sanierung der Altlasten auf dem Grundstück "
                "bezahlt die Stadt selbst, aus einer Rückstellung von 8,7 Mio. € und aus "
                "Fördermitteln der NBank, der Förderbank des Landes.[[anfrage]] Die Grundstücke bringen die Stadt und "
                "die Weser-Ems Halle GmbH & Co. KG in die Stadiongesellschaft ein.[[grund]]"
            )),
            ChapterPart("Mehrkosten und Ausstieg", (
                "Steigt der Baupreisindex um mehr als 3 % im Jahr, trägt die Gesellschaft "
                "die Steigerung darüber für 70 % des Pauschalpreises.[[vertrag]] Nachträge "
                "sind außerdem möglich, wenn Risiken eintreten, die vorher nicht erkennbar "
                "waren, etwa im Boden.[[vertrag]] Im Dezember 2026 beantragte die Gruppe Zukunft "
                "Oldenburg, alle Kosten aufzustellen, auch die einer Unterbrechung und eines "
                "Ausstiegs.[[pause, verweisung]] "
                "Bis Ende Februar 2027 sind nach Angaben der Gesellschaft rund 18,96 Mio. € "
                "ausgegeben oder fest gebunden; ein Ausstieg würde darüber hinaus "
                "voraussichtlich einen zweistelligen Millionenbetrag kosten.[[ausstieg:5]]"
            )),
        ),
        sources=(
            _Q_VERTRAG,
            _Q_ENTWURF,
            _Q_BUERG,
            _Q_ANFRAGE,
            ChapterSource("grund", "v:26/0398"),
            _Q_PAUSE,
            _Q_VERWEISUNG,
            _Q_AUSSTIEG,
        ),
    ),
    Chapter(
        key="stadt",
        title="Was die Stadt zahlt und wofür sie haftet",
        question="Wofür steht die Stadt ein, was zahlt sie jedes Jahr, und was hat die EU genehmigt?",
        fact=("bis 2039", "sind Zuschüsse zum Betrieb von der EU genehmigt"),
        parts=(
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
                "Gesellschaft den Betrieb aus eigenen Einnahmen bezahlen.[[vertrag]] Der "
                "vorsichtig gerechnete Plan für die EU kommt bis 2060 auf Zuschüsse von "
                "zusammen 70,7 Mio. € in der 3. Liga und 88,0 Mio. € in der 4. Liga.[[ausstieg:5]]"
            ), rows=(
                ("Einnahmen 2029", "1,77 Mio. €", "plan:3"),
                ("Kosten 2029", "5,59 Mio. €", "plan:3"),
                ("davon Zinsen", "1,86 Mio. €", "plan:3"),
                ("davon Abschreibungen", "1,58 Mio. €", "plan:3"),
            )),
            ChapterPart("Was die EU genehmigt hat", (
                "2024 wollte der Rat den Bauauftrag erst vergeben, wenn die EU-Kommission die "
                "Beihilfe freigegeben hat.[[neubau]] Im Juni 2026 stimmte er dem Vertrag vorher zu, "
                "mit der Bedingung, dass er bei einem Nein aus Brüssel entfällt.[[vertrag]] "
                "Am 12.08.2026 genehmigte die Kommission Beihilfen von 75 Mio. € für Bau und "
                "Betrieb; die Stadt nennt das eine vorsorgliche Größenordnung mit "
                "Puffern.[[eu]] Darin stecken Pauschalpreis, Nebenkosten, Inbetriebnahme "
                "und 10 % Puffer für höhere Baukosten, dazu das Grundstück mit "
                "7,4 Mio. €.[[anfrage]] Zuschüsse zum Betrieb sind bis längstens 2039 "
                "genehmigt; angemeldet waren dafür, bei einem VfB in der 4. Liga, "
                "3,53 Mio. € für 2029 bis 3,07 Mio. € für 2039.[[anfrage]] Der neuere "
                "Wirtschaftsplan rechnet für 2029 mit 3,83 Mio. €.[[plan:3]]"
            )),
        ),
        sources=(
            _Q_BUERG,
            _Q_ANFRAGE,
            _Q_VERTRAG,
            ChapterSource("plan", "v:26/0901", document_id=_WIRTSCHAFTSPLAN,
                          title="Wirtschaftsplan 2027 der Stadion Oldenburg GmbH & Co. KG"),
            _Q_NEUBAU,
            ChapterSource("eu", url=_PM_EU, label="Stadt Oldenburg · 12.08.2026",
                          title="Stadion-Neubau: EU und Kommunalaufsicht geben endgültig grünes Licht"),
            _Q_AUSSTIEG,
        ),
    ),
    Chapter(
        key="betrieb",
        title="Betreiberin, VfB und andere Nutzungen",
        question="Wem gehört das Stadion, wer spielt dort, und was findet sonst statt?",
        fact=("rund 100", "Veranstaltungen sind neben dem Fußball geplant"),
        parts=(
            ChapterPart("Die Gesellschaft", (
                "Eigentümerin und Betreiberin soll die 2024 gegründete Stadion Oldenburg "
                "GmbH & Co. KG werden.[[grund]] Die Stadt ist Kommanditistin, also "
                "Gesellschafterin mit begrenzter Haftung; voll haftet die Stadion "
                "Oldenburg Beteiligungs-GmbH, die frühere "
                "Stadionplanungsgesellschaft.[[gruendung]] Die Rechte der Stadt übt ein "
                "Gremium aus dem Oberbürgermeister und elf Ratsmitgliedern "
                "aus.[[gruendung]] Einen privaten Betreiber hielt das Betriebskonzept von 2023 für "
                "nahezu ausgeschlossen, weil sich der Betrieb kaum lohnt.[[konzept:112]] "
                "Angestrebt ist, die Gesellschaft später mit der Weser-Ems Hallen GmbH & Co. KG "
                "zu verschmelzen.[[neubau]]"
            )),
            ChapterPart("Der VfB", (
                "Ankermieterin, also wichtigste Mieterin, soll die VfB Oldenburg Fußball GmbH werden. Mit ihr ist eine "
                "Einigung über Nutzungsumfang, Laufzeit und Entgelte erzielt; die Inhalte "
                "sind vertraulich.[[vfb]] Der VfB soll eine marktübliche Miete zahlen, was "
                "ein externer Dienstleister prüft.[[fragen]] Weil der Bau teurer wird als "
                "2024 angesetzt, hat der VfB eine höhere Miete angeboten; die Gesellschaft "
                "hat das angenommen.[[anfrage]]"
            )),
            ChapterPart("Andere Nutzungen", (
                "Das Betriebskonzept von 2023 sieht vor allem ein Fußballstadion, keine "
                "multifunktionale Veranstaltungsstätte; alles andere soll das Angebot der "
                "Weser-Ems-Hallen ergänzen.[[konzept:60]] Es rechnet mit 19 Heimspielen des VfB, "
                "100 Tagen mit Tagungen und Firmenveranstaltungen und zwei Konzerten im "
                "Jahr.[[konzept:57]] Die Gesellschaft plant ebenfalls rund 100 Veranstaltungen neben "
                "dem Fußball, betreut von sieben Beschäftigten.[[fragen]] Für Konzerte bietet das "
                "Stadion mit dem Innenraum Platz für rund 15.000 Menschen.[[entwurf]]"
            )),
        ),
        sources=(
            ChapterSource("grund", "v:26/0398"),
            ChapterSource("gruendung", "v:24/0283"),
            ChapterSource("konzept", "v:24/0158", document_id=275028,
                          title="Nutzungs- und Betriebskonzept vom 20.11.2023"),
            _Q_NEUBAU,
            ChapterSource("vfb", "v:26/0360"),
            ChapterSource("fragen", "v:26/0042"),
            _Q_ANFRAGE,
            _Q_ENTWURF,
        ),
    ),
    Chapter(
        key="bauwerk",
        title="Entwurf, Ausbau und Energie",
        question="Wie soll das Stadion aussehen, und lässt es sich später vergrößern?",
        image=_BILD_INNEN,
        parts=(
            ChapterPart("Der Entwurf", (
                "Der Entwurf hat die Form eines Achtecks: vier Tribünen mit einem Rang dicht am "
                "Spielfeld, ein rundum geschlossenes Dach und verglaste Ecken, die auch den "
                "Schall dämmen. Vor der Westtribüne liegt das Hauptgebäude mit Umkleiden, "
                "Medienräumen, Gastronomie und Logen. Die Heimfans stehen auf der Nordtribüne, "
                "die Gäste haben im Süden einen eigenen Eingang.[[entwurf]]"
            )),
            ChapterPart("Ausbau auf 15.000 Plätze", (
                "Der Rat hat 2024 ein Stadion für 10.000 Menschen mit einer Reserve für bis zu "
                "15.000 beschlossen.[[neubau]] So viele Plätze verlangt die 2. Bundesliga.[[bericht:2]] "
                "Nach der Planung von 2024 würden dafür die Ecken ausgebaut, die Öffnung über "
                "dem Spielfeld verkleinert und Steh- und Sitzplätze neu verteilt.[[funktion:8]] "
                "Nördlich des Stadions wäre dann ein Parkhaus mit rund 600 Stellplätzen "
                "vorgesehen.[[begruendung:20]]"
            )),
            ChapterPart("Energie", (
                "Auf den Tribünendächern sind Photovoltaikanlagen geplant, dazu Wärmepumpen und "
                "begrünte Dächer, die Regenwasser zurückhalten.[[entwurf]] Der Betrieb soll "
                "klimaneutral sein.[[vertrag]] Die Klimastudie von 2024 nennt dafür Bedingungen: "
                "Mit dem üblichen deutschen Strommix gelingt das rechnerisch erst ab 2050, mit der "
                "Hälfte mehr Photovoltaikfläche ab 2035, mit Ökostrom von Beginn an.[[klima:37]]"
            )),
        ),
        sources=(
            _Q_ENTWURF,
            _Q_NEUBAU,
            _Q_BERICHT,
            ChapterSource("funktion", "v:24/0158", document_id=275026,
                          title="Funktionalplanung und Standortkonzept vom 27.02.2024"),
            _Q_BEGRUENDUNG,
            _Q_VERTRAG,
            ChapterSource("klima", "v:24/0158", document_id=275030,
                          title="Studie zu Nachhaltigkeit und Klimaneutralität, 2024"),
        ),
    ),
    Chapter(
        key="marschweg",
        title="Warum nicht am Marschweg",
        question="Warum wird das Marschwegstadion nicht ausgebaut?",
        image=_BILD_MARSCHWEG,
        parts=(
            ChapterPart("Anstoßzeiten", (
                "Für das Marschwegstadion gilt eine Baugenehmigung von 1994. Sie regelt die "
                "Zeiten für 18 besonders laute Veranstaltungen im Jahr: An keinem Tag darf eine "
                "davon nach 18:30 Uhr beginnen.[[bericht:4]] Für Abendspiele müsste ein Gutachten "
                "nachweisen, dass sie der Nachbarschaft zuzumuten sind; das hält die Verwaltung "
                "für unwahrscheinlich.[[bericht:5]]"
            )),
            ChapterPart("Parken und Anfahrt", (
                "Schon für 7.500 Plätze wären 500 bis 600 Stellplätze nötig, vorhanden sind rund "
                "250. Die Zufahrt führt durch ein Wohngebiet, und bei mehr als 5.000 Menschen im "
                "Stadion werden der Marschweg und die Autobahnabfahrt gesperrt.[[bericht:4]]"
            )),
            ChapterPart("Was ein Umbau gebracht hätte", (
                "2022 rechnete die Verwaltung mit rund 7,32 Mio. €, unter anderem für Flutlicht, "
                "Rasenheizung und Sitzschalen.[[umbau2022:5]] Ein vollständig drittligataugliches "
                "Stadion ließe sich dort trotzdem nicht bauen, schrieb sie im selben "
                "Jahr.[[bericht:5]] Im Rat vermissten die Grünen 2022 eine offene Prüfung, ob sich "
                "das Marschwegstadion sanieren lässt;[[rat2022:16]] 2023 fragte ein Ratsherr der "
                "Piraten, warum es nicht erweitert wird.[[rat2023:15]] Von Juli 2022 "
                "bis August 2024 flossen dort rund 3,85 Mio. € in Verbesserungen.[[sport2024:22]]"
            )),
        ),
        sources=(
            _Q_BERICHT,
            ChapterSource("umbau2022", ksinr=3936, title="Bericht zum Marschwegstadion"),
            ChapterSource("rat2022", ksinr=3874, title="Bebauungsplan 831, Beginn des Verfahrens"),
            ChapterSource("rat2023", ksinr=4073, title="Stadionneubau, Auftrag zur Planung"),
            ChapterSource("sport2024", ksinr=4326, title="Nutzung des Marschwegstadions, Präsentation"),
        ),
    ),
    Chapter(
        key="vorgeschichte",
        title="Die Suche nach dem Standort",
        question="Warum die Maastrichter Straße, und seit wann wird geplant?",
        fact=("9 Standorte", "ließ die Stadt 2014 vergleichen"),
        parts=(
            ChapterPart("Der Vergleich von 2014", (
                "Von neun Standorten schieden vier früh aus, weil die Nachbarschaft zu "
                "empfindlich oder die Fläche nicht verfügbar war: Abfahrt Hafen, Edewechter "
                "Landstraße, Borchersweg und das Marschwegstadion. Am Krugweg und in Wechloy "
                "reichte die Fläche nicht.[[bericht:2]] Am besten geeignet erschienen Fliegerhorst, "
                "Maastrichter Straße und Holler Landstraße. Für die Maastrichter Straße sprachen "
                "die Nähe zu den Weser-Ems-Hallen und die Anbindung an Bus, Bahn und Radwege, "
                "dagegen die enge Fläche, der Verdacht auf Altlasten und eine "
                "Hochspannungsleitung im Boden.[[standorte:21]]"
            )),
            ChapterPart("Die Machbarkeitsstudie von 2017", (
                "Im April 2016 beauftragte der Rat einstimmig eine Studie zum Standort "
                "Maastrichter Straße.[[rat2016:10]] Sie hielt einen Neubau für machbar und rechnete mit "
                "19,0 Mio. € netto, mit der nötigen Infrastruktur 31,0 Mio. €; Gründung, "
                "Altlasten und Erschließung waren darin nicht enthalten.[[studie:237]] Den Nutzen "
                "für die Wirtschaft der Stadt nannte sie sehr gering: weniger als zehn zusätzliche "
                "Arbeitsplätze, 8.000 bis 21.000 € Steuern je Saison.[[studie:283]] Im August 2017 "
                "forderten Vertreter von 33 Sportvereinen einstimmig, kein öffentliches Geld mehr dafür "
                "auszugeben;[[sportbund2017:1]] ein privat bezahltes Stadion begrüßten "
                "sie.[[sportbund2017:2]] Über den Antrag des Stadtsportbunds entschied der "
                "Sportausschuss nicht; er vertagte ihn auf dessen Bitte.[[sport2017:10]] Über den Bau "
                "wurde damals nicht entschieden, weil der VfB nicht in die 3. Liga "
                "aufstieg.[[bericht:2]]"
            )),
            ChapterPart("Der zweite Anlauf ab 2022", (
                "Im Sommer 2022 stieg der VfB auf.[[bericht:3]] Kurz davor, im Mai, hatte der Rat das "
                "Verfahren für den Bebauungsplan 831 begonnen.[[aufstellung]] Im Februar 2023 "
                "beauftragte er die Planung für einen Neubau,[[planung]] im April 2024 beschloss "
                "er den Bau.[[neubau]]"
            )),
        ),
        sources=(
            _Q_BERICHT,
            ChapterSource("standorte", "v:25/0547", document_id=295441,
                          title="Stadionstandorte Oldenburg, Untersuchung von Albert Speer & Partner 2014"),
            ChapterSource("rat2016", ksinr=2442, title="Stadionneubau, Auftrag für die Machbarkeitsstudie"),
            ChapterSource("studie", "v:22/0362", document_id=176297, title="Machbarkeitsstudie vom 30.05.2017"),
            ChapterSource("sportbund2017", "v:17/0726", document_id=179145,
                          title="Antrag des Stadtsportbundes vom 29.08.2017"),
            ChapterSource("sport2017", ksinr=2621, title="Antrag des Stadtsportbundes zum Stadion, vertagt"),
            ChapterSource("aufstellung", "v:22/0362"),
            ChapterSource("planung", "v:22/1006"),
            _Q_NEUBAU,
        ),
    ),
    Chapter(
        key="verkehr",
        title="Verkehr und Parken",
        question="Wie viele Autos kommen, und wo sollen sie stehen?",
        fact=("1.029 Autos", "erwartet das Gutachten bei ausverkauftem Spiel"),
        parts=(
            ChapterPart("Autos und Kreuzungen", (
                "Das Verkehrsgutachten rechnet bei 10.000 Plätzen mit 1.029 Autos je "
                "ausverkauftem Spiel, bei 15.000 Plätzen mit 1.529.[[verkehr:12]] Die untersuchten "
                "Kreuzungen bewältigen das. An ihre Grenze kommen sie, wenn zugleich in den "
                "Weser-Ems-Hallen Veranstaltungen laufen und zusammen 23.000 Menschen "
                "anreisen.[[verkehr:49]]"
            )),
            ChapterPart("Parkplätze", (
                "Durch den Bau fallen rund 900 Stellplätze der Weser-Ems-Hallen weg, allein 706 auf dem "
                "Parkplatz P1.2.[[verkehr:40]] Von den 2.842 Plätzen rund um die Hallen waren 2019 "
                "höchstens 1.921 belegt.[[verkehr2026:56]] Knapp wird es nach dem Mobilitätskonzept erst, wenn Stadion, Weser-Ems-Halle "
                "und EWE-Arena zugleich ausverkauft sind.[[verkehr2026:68]] Am Stadion entstehen 347 Parkplätze und 1.665 "
                "Fahrradstellplätze.[[entwurf]] Die Bauordnung verlangt 1.029 "
                "Stellplätze.[[begruendung:39]] Davon sollen 370 baurechtlich gesichert "
                "werden,[[verkehr:40]] für die übrigen 659 soll "
                "ein Mobilitätskonzept Ersatz schaffen. Parken lässt sich im Normalfall bei "
                "den Hallen, nur sind diese Plätze baurechtlich den Hallen zugeordnet.[[verkehr:44]] "
                "Ein Parkhaus hielt das Gutachten für unwirtschaftlich, weil es an mindestens 350 "
                "Tagen im Jahr leer stünde.[[verkehr:47]]"
            )),
            ChapterPart("Nach dem Abpfiff", (
                "Das Gutachten empfiehlt, die Route über die Kreuzung Straßburger "
                "Straße/Maastrichter Straße in den ersten 30 Minuten nach dem Ende zu sperren, "
                "weil dann sehr viele Menschen zu Fuß und mit dem Rad unterwegs "
                "sind.[[verkehr:49]] Für ihre Sicherheit schlug es dort eine Ampel "
                "vor;[[verkehr:37]] im Februar 2026 war sie im Bau.[[begruendung:39]]"
            )),
        ),
        sources=(
            ChapterSource("verkehr", "v:26/0200", document_id=304717,
                          title="Verkehrsgutachten Stadion, Endbericht vom 07.08.2025"),
            ChapterSource("verkehr2026", ksinr=4649, title="Verkehrskonzept zum Stadion, Präsentation"),
            _Q_ENTWURF,
            _Q_BEGRUENDUNG,
        ),
    ),
    Chapter(
        key="laerm",
        title="Lärm bei Spielen und Konzerten",
        question="Wie laut wird es in der Nachbarschaft, und wann?",
        fact=("22 Uhr", "ab dann überschreitet ein Torschrei den Grenzwert"),
        parts=(
            ChapterPart("Spiele am Tag", (
                "Am Tag bleibt der Lärm der Spiele nach dem Schallgutachten an allen untersuchten "
                "Orten unter den zulässigen Werten, auch an Sonntagen.[[laerm:69]] Der Verkehrslärm "
                "nimmt an keinem Straßenabschnitt um mehr als 1 Dezibel zu.[[laerm:71]]"
            )),
            ChapterPart("Spiele nach 22 Uhr", (
                "In der Nacht überschreitet ein Torschrei den zulässigen Spitzenpegel, auch bei "
                "10.000 Menschen im Stadion. In der 3. Liga und in der Regionalliga sind Spiele bis in die "
                "Nacht nach dem Gutachten nicht nötig; es ginge um einzelne, etwa im "
                "DFB-Pokal.[[laerm:46]] Für Abendspiele der 2. Bundesliga blieben die Spitzen "
                "auch mit Schallschutz am Stadion 1 bis 12 Dezibel zu laut, einhalten ließe sich "
                "der Wert nur mit geschlossenem Dach. Bei höchstens zwei solchen Spielen im "
                "Jahr hält der Gutachter das für zumutbar.[[laerm:69]]"
            )),
            ChapterPart("Konzerte und Kramermarkt", (
                "Konzerte sind als seltene Ereignisse bis 22 Uhr möglich, im Einzelfall bis 24 Uhr. "
                "Festivals würden die Werte im Umfeld wahrscheinlich überschreiten, "
                "Nachtkonzerte sind ausgeschlossen.[[laerm:71]] Der Kramermarkt nebenan nutzt die "
                "höheren Werte für seltene Ereignisse schon an 11 Tagen im Jahr; das Gutachten "
                "betrachtet deshalb alle Veranstaltungen gemeinsam.[[laerm:20]]"
            )),
        ),
        sources=(
            ChapterSource("laerm", "v:26/0172", document_id=304876,
                          title="Schalltechnisches Gutachten vom 18.02.2026"),
        ),
    ),
    Chapter(
        key="boden",
        title="Altlasten, Wasser und Natur",
        question="Was liegt im Boden, und was geht auf dem Gelände verloren?",
        image=_BILD_GELAENDE,
        parts=(
            ChapterPart("Altlasten", (
                "Das ganze Plangebiet ist als Altlast eingestuft. Dort lagen eine Deponie, ein "
                "Bahnbetriebswerk und ein Becken für Klärschlamm.[[begruendung:27]] Unter 2 bis "
                "5 Metern Auffüllung liegt Torf, der die Schadstoffe von den tieferen Schichten "
                "trennt und deshalb erhalten bleiben muss. An mehreren Stellen werden Kampfmittel "
                "vermutet.[[begruendung:25]] Das Klärschlammbecken war im Oktober 2026 saniert; als "
                "Nächstes sind Flächen mit Hausmüll an der Reihe.[[spatenstich]]"
            )),
            ChapterPart("Leitung und Regenwasser", (
                "Durch das Gelände führt eine Starkstromleitung. Die neue Trasse wird seit Anfang "
                "2026 gebaut, die alte Leitung soll bis Juni 2027 entfernt "
                "sein.[[spatenstich]] Regenwasser darf wegen der Altlasten nicht versickern. Es wird "
                "zurückgehalten und langsam abgeleitet; der Zuggraben, der über das Grundstück "
                "läuft, wird durch einen Kanal ersetzt.[[begruendung:42, spatenstich]] Das Gelände liegt in einem "
                "Hochwasserrisikogebiet.[[plan2026:26]] Für die Nachbarschaft steigt die Gefahr einer "
                "Überflutung nach Angaben der Verwaltung nicht.[[plan2026:30]]"
            )),
            ChapterPart("Pflanzen und Tiere", (
                "Rund 3,7 Hektar werden zusätzlich versiegelt, voraussichtlich 29 Einzelbäume "
                "gefällt.[[fnp:31]] Gezählt wurden 33 Vogel- und sieben Fledermausarten; rund "
                "1.060 m² sind gesetzlich geschützte Biotope.[[begruendung:23]] Für die 18 "
                "Libellenarten hat das Gelände eine hohe Bedeutung.[[begruendung:114]] Ein Teil "
                "ihres Lebensraums wird überbaut;[[begruendung:115]] Regenbecken neben dem Gelände "
                "können Ersatz bieten, wenn sie naturnah angelegt werden.[[begruendung:139]] Der "
                "Ausgleich liegt "
                "überwiegend außerhalb des Geländes, unter anderem in Osternburg, Hude und "
                "Wardenburg.[[begruendung:67, begruendung:68]]"
            )),
        ),
        sources=(
            _Q_BEGRUENDUNG,
            _Q_SPATENSTICH,
            ChapterSource("plan2026", ksinr=4604, title="Ergebnisse der Beteiligung zum Bebauungsplan, Präsentation"),
            ChapterSource("fnp", "v:26/0173", document_id=304849,
                          title="Begründung zur Änderung 82 des Flächennutzungsplans, Februar 2026"),
        ),
    ),
    Chapter(
        key="beteiligung",
        title="Befragung, Bürgerbegehren und Klage",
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
            ChapterPart("Bebauungsplan und Klage", (
                "Der Bebauungsplan 831 umfasst rund 8,47 Hektar; zum Entwurf gingen 1.050 "
                "Stellungnahmen ein.[[bplan]] Seit dem 04.06.2026 ist er rechtskräftig.[[rechtskraft]] "
                "Seit Oktober 2026 ist beim Niedersächsischen Oberverwaltungsgericht ein "
                "Normenkontrollantrag anhängig, also der Antrag, den Plan gerichtlich zu "
                "überprüfen. Nach Angaben der Verwaltung hält er das "
                "Projekt nicht automatisch auf; eine Unterbrechung könnte zu Verzögerungen "
                "und höheren Kosten führen.[[anfrage]]"
            )),
        ),
        sources=(
            ChapterSource("befragung24", "v:24/0144"),
            ChapterSource("befragung26", "t:einwohnerbefragung zur finanzierung des stadions sowie vorbehalt der mittelbewilligung"),
            ChapterSource("anzeige", "v:26/0399"),
            ChapterSource("unzulaessig", url=_PM_BEGEHREN, label="Stadt Oldenburg · 11.05.2026",
                          title="Angezeigtes Bürgerbegehren zum Stadion-Neubau ist unzulässig"),
            ChapterSource("bplan", "v:26/0172"),
            _Q_RECHTSKRAFT,
            _Q_ANFRAGE,
        ),
    ),
)

# The four questions, read at the minutes of Rat 27.02.2023 (4073, pages
# 12–15), 15.04.2024 (4293, 8–12), 23.02.2026 (4625, 20–21) and 01.06.2026
# (4692, 10–15). The survey of 2024 (4292, 27–29) ended the same way; its
# speakers stand in the texts below. Für Oldenburg spoke on the survey of
# 2026 without a clear yes or no, so its cell stays empty; Volt was part of
# the group FDP/Volt until 2025.
_FRAGEN = (
    PartyQuestion("2023", "Neubau planen?", "beschlossen, bei 18 Gegenstimmen", (
        PartyAnswer("SPD", "yes", "jetzt entscheiden", 4073, 14),
        PartyAnswer("CDU", "yes", "Fußball Perspektive geben", 4073, 14),
        PartyAnswer("FDP", "yes", "zustimmen, Kosten später klären", 4073, 13),
        PartyAnswer("Die Linke", "yes", "Weichen heute stellen", 4073, 14),
        PartyAnswer("AfD", "yes", "dafür", 4073, 14),
        PartyAnswer("Grüne", "partly", "Stadt höchstens 30 %", 4073, 16),
        PartyAnswer("Piraten", "no", "Marschweg erweitern", 4073, 15),
    )),
    PartyQuestion("2024", "Stadion bauen?", "beschlossen, bei 18 Gegenstimmen", (
        PartyAnswer("SPD", "yes", "10.000 Plätze ohne Parkdeck", 4293, 9),
        PartyAnswer("CDU", "yes", "mit Bericht über Mehrkosten", 4293, 9),
        PartyAnswer("FDP", "yes", "für alle in Oldenburg", 4293, 9),
        PartyAnswer("BSW", "yes", "Stadt kann es bezahlen", 4293, 8),
        PartyAnswer("AfD", "yes", "dafür", 4293, 10),
        PartyAnswer("Grüne", "no", "höchstens 30 % fördern", 4293, 10),
        PartyAnswer("Piraten", "no", "lieber Marschweg umbauen", 4293, 12),
    )),
    PartyQuestion("Feb. 2026", "Einwohner befragen?", "abgelehnt, wie schon 2024", (
        PartyAnswer("Grüne", "yes", "beantragt", 4625, 20),
        PartyAnswer("SPD", "no", "dagegen", 4625, 21),
        PartyAnswer("CDU", "no", "dagegen", 4625, 21),
        PartyAnswer("BSW", "no", "Zurück schadet der Stadt", 4625, 20),
        PartyAnswer("FDP", "no", "Mehrheiten akzeptieren", 4625, 21),
        PartyAnswer("Volt", "no", "Entscheidung akzeptieren", 4625, 21),
    )),
    PartyQuestion("Juni 2026", "Bauvertrag schließen?", "beschlossen, bei 18 Gegenstimmen", (
        PartyAnswer("SPD", "yes", "Preis vertretbar", 4692, 12),
        PartyAnswer("CDU", "yes", "mehrheitlich dafür", 4692, 13),
        PartyAnswer("FDP", "yes", "mit Berichtspflichten", 4692, 12),
        PartyAnswer("BSW", "yes", "dafür", 4692, 11),
        PartyAnswer("AfD", "yes", "mit eigenem Controlling", 4692, 12),
        PartyAnswer("Grüne", "no", "nicht nur mit Stadtgeld", 4692, 10),
        PartyAnswer("Für Oldenburg", "no", "erst EU-Freistellung", 4692, 11),
    )),
)

# The opening moved, the price rose. Opening: council 15.04.2024 (4293, p. 8:
# "Als Ziel sei das Jahr 2027 zu nennen"), press release 05.06.2026 ("Ende
# 2028/Anfang 2029"), since 02.10.2026 "Anfang 2029". On 07.05.2025 (4413,
# p. 5) the administration called 2027 no longer possible, without a new year
# for the opening. "Not before 2026" (3894, p. 13) was a remark of the CDU,
# not a plan. Price: council 28.10.2024 (4298, p. 12: "der geplanten Summe
# von 50,4 Millionen Euro"), press release 05.06.2026.
_VERSCHIEBUNGEN = (
    Shift("Fertigstellung", (
        ShiftStep("2024-04-15", "Ziel beim Beschluss im April 2024", 2027.5, "2027", ksinr=4293, page=8),
        ShiftStep("2026-10-02", "angekündigt zum Spatenstich im Oktober 2026", 2029.0, "Anfang 2029",
                  source_url=_PM_SPATENSTICH),
    )),
    Shift("Kosten des Baus mit Nebenkosten, netto", (
        ShiftStep("2024-10-28", "geplant im Oktober 2024", 50.4, "50,4 Mio. €", ksinr=4298, page=12),
        ShiftStep("2026-06-01", "beschlossen im Juni 2026", 59.7, "59,7 Mio. €", matter_key="v:26/0396"),
    ), kind="bars", bar_label="genannte Kosten", note="2026: 57,3 Mio. € Pauschalpreis der Baufirma und 2,4 Mio. € Baunebenkosten. Altlasten und "
            "Grundstück kommen jeweils dazu."),
)

# What each party and group said over the years, each statement read at the
# page of the minutes behind it ([[ksinr:page]]): Rat 25.04.2016 (2442),
# 30.05.2022 (3874), 27.02.2023 (4073), 26.02.2024 (4292), 15.04.2024 (4293),
# 28.10.2024 (4298), 23.02.2026 (4625), 13.04.2026 (4687), 01.06.2026 (4692)
# and the traffic committee of 09.03.2026 (4649). The group of the speaker is
# the one on the attendance list of that day.
_HALTUNGEN = (
    PartyStance("SPD", (
        "2016 sprach sie sich für ein neues Stadion aus, das Marschwegstadion sollte dem Breitensport "
        "erhalten bleiben.[[2442:9]] 2023 warb sie dafür, jetzt zu entscheiden: Bauen werde nicht "
        "billiger.[[4073:14]] 2024 stimmte sie dem Bau zu, für 10.000 Plätze ohne Parkdeck.[[4293:9]] "
        "Eine Befragung lehnte sie 2026 ab, weil der Rat damit seinen eigenen Beschluss infrage "
        "stelle.[[4625:21]] Den Preis hielt sie für vertretbar.[[4692:12]]")),
    PartyStance("CDU", (
        "2016 unterstützte sie eine Machbarkeitsstudie und wollte auch einen Hotelbau prüfen "
        "lassen.[[2442:9]] 2023 stimmte sie der Planung zu, um dem Fußball eine Perspektive zu "
        "geben.[[4073:14]] 2024 stimmte sie dem Bau zu; bei Mehrkosten von 10 % sollte der Rat sofort "
        "einen Bericht bekommen.[[4293:9]] Den Zuschuss der Stadt zum Eigenkapital der Gesellschaft sah "
        "sie kritisch.[[4298:8]] 2026 "
        "lehnte sie eine Befragung ab[[4625:21]] und stimmte dem Bauvertrag mehrheitlich "
        "zu.[[4692:13]]")),
    PartyStance("Grüne", (
        "2016 unterstützte sie die Machbarkeitsstudie und schlug einen Bürgerentscheid vor.[[2442:9]] "
        "2022 vermisste sie eine offene Prüfung, ob das Marschwegstadion saniert werden "
        "kann.[[3874:15, 3874:16]] Einen Neubau wollte sie 2023 nicht verhindern,[[4073:14]] die Stadt "
        "solle aber höchstens 30 % bezahlen;[[4073:16]] aus diesem Grund stimmte sie 2024 gegen den "
        "Bau.[[4293:10]] Eine Einwohnerbefragung beantragte sie 2024 und "
        "2026.[[4292:27, 4625:20]] Den Bauvertrag lehnte sie ab, weil die Stadt das Stadion "
        "vollständig finanziere[[4692:10]] und die Entscheidung der EU noch ausstand.[[4692:11]]")),
    PartyStance("FDP", (
        "2016 fand sie einen Bürgerentscheid gut und wollte nicht, dass das Stadion zulasten des "
        "übrigen Sports geht.[[2442:9]] Als Gruppe FDP/Volt stimmte sie 2022 bis 2024 für Planung und "
        "Bau.[[3874:16, 4073:13, 4293:9]] 2026 lehnte sie eine Befragung ab: Demokratie heiße auch, "
        "Mehrheiten zu akzeptieren.[[4625:21]] Dem Bauvertrag stimmte sie zu und verlangte, dass die "
        "Gesellschaft über Abweichungen berichtet.[[4692:12]]")),
    PartyStance("BSW", (
        "2024 stimmte sie dem Bau zu: Oldenburg sei in der Lage, das Stadion zu bezahlen.[[4293:8]] Den "
        "Zuschuss der Stadt zum Eigenkapital verteidigte sie, weil er Zinsen spart.[[4298:9]] 2026 "
        "warnte sie, ein Zurück nach einer Befragung schade der Stadt,[[4625:20]] und stimmte dem "
        "Bauvertrag zu.[[4692:11]]")),
    PartyStance("AfD", (
        "2022 begrüßte sie die Idee eines Neubaus, wollte ihn aber nicht mit Schulden "
        "bezahlen.[[3874:17]] 2023 stimmte sie der Planung[[4073:14]] und 2024 dem Bau zu,[[4293:10]] 2026 dem "
        "Bauvertrag; sie forderte "
        "ein eigenes Controlling dafür.[[4692:12]]")),
    PartyStance("Für Oldenburg", (
        "2026 lehnte sie den Bebauungsplan ab: Oldenburg habe ein funktionierendes "
        "Stadion.[[4687:9]] Auch den Bauvertrag lehnte sie ab, weil die Vergabe erst nach der "
        "Freistellung durch die EU erlaubt sei[[4692:11]] und die Haushaltslage so hohe Ausgaben nicht "
        "zulasse.[[4692:15]]")),
    PartyStance("Volt", (
        "Bis 2025 gehörte sie mit der FDP zu einer Gruppe, die für den Neubau stimmte.[[4293:9]] 2026 "
        "lehnte sie eine Befragung ab: Die Entscheidung sei gefallen und zu akzeptieren.[[4625:21]] "
        "Wegen der besseren Anbindung an Bus und Bahn erwartete sie, dass mehr Menschen ohne Auto "
        "kommen als am Marschweg.[[4649:12]]")),
    PartyStance("Die Linke", (
        "2016 warb sie für einen Neubau, weil die Zuschauer im Marschwegstadion zu weit vom Spielfeld "
        "entfernt sitzen.[[2442:8]] 2022 stimmte sie dem Beginn der Planung zu, die Stadt dürfe aber "
        "nicht ins finanzielle Risiko gehen.[[3874:16]] 2023 wollte sie die Weichen für den Neubau "
        "stellen.[[4073:14]]")),
    PartyStance("Piraten", (
        "2023 wollte sie statt eines Neubaus das Marschwegstadion erweitern.[[4073:15]] 2024 "
        "stimmte sie gegen den Bau und beantragte, die Entscheidung zu vertagen.[[4293:12]]")),
)

THEMENAKTE = Themenakte(
    key=KEY,
    page_slug=KEY,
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
    search_terms=("Stadion", "831"),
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
            chapter="bauwerk",
        ),
        TextBlock(
            "Wer baut und betreibt",
            "Bauherrin und spätere Betreiberin ist die Stadion Oldenburg GmbH & Co. KG, "
            "eine Gesellschaft der Stadt. Sie hat im Juni 2026 die Baugesellschaft "
            "Walter Hellmich mbH mit Planung und Bau beauftragt, zum Pauschalpreis. "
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
            chapter="stadt",
        ),
        TextBlock(
            "Worüber gestritten wird",
            "In den Beratungen geht es vor allem um Kosten und Haftung der Stadt, "
            "daneben um den Verkehr und um die Frage, ob die Einwohnerinnen und "
            "Einwohner abstimmen sollen. Ein Bürgerbegehren zu den Kosten hat der "
            "Verwaltungsausschuss im Mai 2026 für unzulässig erklärt; gegen den "
            "Bebauungsplan läuft seit Oktober 2026 ein Verfahren vor Gericht. Im Dezember 2026 "
            "beantragte die Gruppe Zukunft Oldenburg zunächst, die Arbeiten zu unterbrechen. Das zog sie vor der "
            "Sitzung zurück und verlangt nun eine Aufstellung aller Kosten. Der Ausschuss für Allgemeine "
            "Angelegenheiten verwies den Antrag am 21. Dezember in den Finanzausschuss, der ihn am 3. Februar 2027 "
            "behandeln soll.",
            chapter="beteiligung",
        ),
    ),
    # No amounts here: money has its home in the figures below.
    facts=(
        Fact("Ort", "Maastrichter Straße, neben den Weser-Ems-Hallen", "v:24/0158"),
        Fact("Bauherrin", "Stadion Oldenburg GmbH & Co. KG; die Stadt ist Kommanditistin",
             "v:24/0283"),
        Fact("Baufirma", "Baugesellschaft Walter Hellmich mbH, Totalunternehmer",
             source_url=_PM_VERTRAG, source_label="Stadt Oldenburg · 05.06.2026"),
        Fact("Ankermieterin", "VfB Oldenburg Fußball GmbH", "v:26/0360"),
        Fact("Grundstück", "rund 68.000 m², davon rund 42.000 m² von der Stadt", "v:26/0398"),
        Fact("Ausbau", "Reserve für bis zu 15.000 Plätze", "v:24/0158"),
    ),
    chapters=_KAPITEL,
    chapters_checked="2026-12-24",
    party_questions=_FRAGEN,
    shifts=_VERSCHIEBUNGEN,
    stances=_HALTUNGEN,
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
            value="3,8", unit="Mio. €",
            label="gleicht die Stadt nach dem Plan im ersten Betriebsjahr aus",
            matter_key="v:26/0901", kind="bars",
            source_note="Wirtschaftsplan 2027 der Stadiongesellschaft, Seite 3",
            document_id=_WIRTSCHAFTSPLAN, page=3,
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
              date="2026-08-12", source_url=_PM_EU),
        Phase("Erster Spatenstich", status="Vorarbeiten begonnen", date="2026-10-01", source_url=_PM_SPATENSTICH,
              note="Altlasten und Leitungen zuerst"),
        Phase("Baubeginn", status="Baubeginn geplant für Juli 2027", plan="geplant 01.07.2027"),
        # "Ende 2028/Anfang 2029" until summer 2026; since 02.10.2026 the city
        # and 26/0944 (27.11.2026) say "Anfang 2029".
        Phase("Fertigstellung", plan="Anfang 2029"),
    ),
    images=(_BILD_LUFT, _BILD_VORPLATZ, _BILD_TRIBUENE, _BILD_INNEN),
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
        "v:26/0901",  # Wirtschaftsplan 2027 der Stadiongesellschaft (12/2026)
        "v:26/1009",  # Antrag der Gruppe Zukunft Oldenburg, Kostenaufstellung (12/2026)
    ),
    stations=(
        ("v:22/0362", "Bebauungsplan 831 begonnen"),
        ("v:22/1006", "Planung für ein klimafreundliches Stadion"),
        ("v:23/0139", "Planungsgesellschaft gegründet"),
        ("v:24/0158", "Neubau beschlossen"),
        ("v:24/0283", "Stadiongesellschaft gegründet"),
        ("v:24/0511", "Zuschuss der Stadt, Verfahren bei der EU"),
        ("v:25/0625", "Bericht zum überarbeiteten Businessplan"),
        ("v:26/0172", "Bebauungsplan 831 beschlossen"),
        ("v:26/0399", "Bericht zum Bürgerbegehren"),
        ("v:26/0396", "Bauvertrag"),
        ("v:26/0374", "Ausfallbürgschaft"),
        ("v:26/0944", "Bericht zu Gesamtkosten und EU-Beihilfe"),
        ("v:26/0901", "Wirtschaftsplan 2027 der Stadiongesellschaft"),
        ("v:26/1009", "Antrag auf eine Aufstellung aller Kosten"),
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

