"""Curated dossier: Mobilitätsplan Oldenburg 2030 (content only).

The plan itself, its prioritisation and the reports on its implementation.
Single traffic projects that only mention the plan (a cycle street, a
residents' parking zone, park and ride) stay outside — they have files of
their own. Held against the documents and minutes on 21.12.2026, statement by
statement.

Left out on purpose: a total cost of the plan (none exists; costs are
computed per measure), a numeric target for the modal split (the plan sets
none) and the sum of the 2026 budget lines (no document adds them up).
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
    Subtopic,
    TextBlock,
    Themenakte,
)

KEY = "mobilitaetsplan-2030"

#: The city's press release on the survey "Mobilität in Städten – SrV 2023"
#: (17.02.2025): the only public place that prints the modal split.
_PM_SRV = (
    "https://www.oldenburg.de/metanavigation/presse/pressemitteilung/news/"
    "fahrrad-baut-vorsprung-als-verkehrsmittel-nummer-1-aus.html"
)

_PM_PARKEN = (
    "https://www.oldenburg.de/metanavigation/presse/pressemitteilung/news/"
    "parkgebuehren-rat-tritt-auf-die-bremse.html"
)
_M_PLAN = "v:23/0211"      # the plan, decided by the council on 26.06.2023
_M_AUSWAHL = "v:24/0216"   # prioritisation, decided on 27.05.2024
_M_STAND_2026 = "v:26/0190"
_PLAN = 263729             # attachment to 23/0211: the plan document, 110 pages
_AUSWAHL_FOLIEN = 275932   # attachment to 24/0216: the prioritisation slides
_STAND_FOLIEN_2026 = 304730  # attachment to 26/0190: slides of the report of 20.04.2026

_Q_BESCHLUSS = ChapterSource("beschluss", _M_PLAN)
_Q_PLAN = ChapterSource("plan", _M_PLAN, document_id=_PLAN, title="Mobilitätsplan Oldenburg 2030, Planwerk")
_Q_AUSWAHL = ChapterSource("auswahl", _M_AUSWAHL)
_Q_STAND_2026 = ChapterSource("stand2026", _M_STAND_2026)
_Q_VKA2025 = ChapterSource("vka2025", ksinr=4403, title="Stand des Mobilitätsplans und Befragung, Präsentation")
_Q_FOLIEN = ChapterSource("folien", _M_AUSWAHL, document_id=_AUSWAHL_FOLIEN,
                          title="Maßnahmenpriorisierung, Präsentation")

_COMMONS = "https://commons.wikimedia.org/wiki/File:"

# From the slides of the report of April 2026 (attachment to 26/0190): the
# photo on the title slide, the map of the Wallring (slide 8) and the chart
# of the charging points (slide 11), cut out. The visualisations in the plan itself are only 308
# pixels wide — too coarse for the stage.
_BILD_WALLRING = DossierImage(
    _STAND_FOLIEN_2026, 1, "Foto: Bus, Autos und Radfahrende im Herbst, Titelbild des Berichts vom April 2026",
    clip=(0.3083, 0.5296, 0.6927, 0.8556), credit="Foto: Stadt Oldenburg", caption="Titelbild des Berichts")
_BILD_KARTE = DossierImage(
    _STAND_FOLIEN_2026, 8,
    "Karte: der Wallring um die Innenstadt, für den das Umgestaltungskonzept erarbeitet wird",
    clip=(0.0667, 0.2093, 0.4104, 0.9352), light=True,
    credit="Karte: Stadt Oldenburg, Sachstandsbericht vom April 2026", caption="Karte")
_BILD_LADEPUNKTE = DossierImage(
    _STAND_FOLIEN_2026, 11,
    "Diagramm: öffentlich zugängliche Ladepunkte in Oldenburg von 2020 bis 2026",
    clip=(0.0984, 0.2847, 0.7651, 0.938), light=True,
    credit="Grafik: Stadt Oldenburg, Sachstandsbericht vom April 2026", caption="Ladepunkte")
_BILD_DAMM = DossierImage(
    0, 0, "Die Straße Damm mit Bus und Autos, dahinter das Schloss, Dezember 2014",
    file="mobilitaet-damm", credit="Foto: JoachimKohler-HB, CC BY-SA 4.0, Ausschnitt",
    credit_url=_COMMONS + "Blick_von_der_C%C3%A4cilienbr%C3%BCcke_in_die_Stra%C3%9Fe_%22Am_Damm%22_(12-2014).jpg",
    caption="Damm, 2014")
_BILD_SCHLEUSENSTRASSE = DossierImage(
    0, 0, "Die Schleusenstraße, eine der geplanten Fahrradstraßen, Mai 2018",
    file="mobilitaet-schleusenstrasse", credit="Foto: Frank Vincentz, CC BY-SA 3.0, Ausschnitt, Kennzeichen unkenntlich gemacht",
    credit_url=_COMMONS + "Oldenburg_(Oldenburg)_-_Elisabethstra%C3%9Fe_%2B_Schleusenstra%C3%9Fe_01_ies.jpg",
    caption="Schleusenstraße, 2018")
_BILD_JULIUS_MOSEN = DossierImage(
    0, 0, "Blick über die Ofener Straße auf den Julius-Mosen-Platz und die Altstadt, September 2014",
    file="mobilitaet-julius-mosen-platz", credit="Foto: Anaconda74, CC0, Ausschnitt",
    credit_url=_COMMONS + "Oldenburg_Julius-Mosen-Platz.JPG", caption="Julius-Mosen-Platz, 2014")
_BILD_BAHNHOF = DossierImage(
    0, 0, "Fahrräder vor dem Nordeingang des Hauptbahnhofs, daneben ein Linienbus, September 2023",
    file="mobilitaet-bahnhof-nord",
    credit="Foto: JoachimKohler-HB, CC BY-SA 4.0, Ausschnitt, Kennzeichen unkenntlich gemacht",
    credit_url=_COMMONS + "Fahrradparkplatz_Bahnhof_Oldenburg_Nordseite_(2023).jpg",
    caption="Hauptbahnhof Nord, 2023")

_Q_FOLIEN_2026 = ChapterSource(
    "folien2026", _M_STAND_2026, document_id=_STAND_FOLIEN_2026,
    title="Stand der Planungen und Umsetzungen, Präsentation")
# The draft budget for 2027, presented to the Verkehrsausschuss on 14.12.2026.
_Q_HAUSHALT_2027 = ChapterSource(
    "haushalt2027", "v:26/0858", document_id=317158, title="Haushaltsentwurf 2027, Verkehr")

_KAPITEL = (
    Chapter(
        key="ziele",
        title="Ziele und Klima",
        question="Was will der Plan erreichen, und was bringt er für das Klima?",
        image=_BILD_JULIUS_MOSEN,
        parts=(
            ChapterPart("Die Ziele", (
                "Der Plan führt den Strategieplan Mobilität und Verkehr 2025 fort, mit Blick "
                "auf das Ziel der Stadt, bis 2035 klimaneutral zu sein.[[beschluss]] Er soll "
                "Autoverkehr auf umweltfreundliche Verkehrsmittel verlagern, den öffentlichen "
                "Nahverkehr stärken, Fuß- und Radverkehr sowie Sharing fördern, die "
                "Erreichbarkeit sichern und Barrierefreiheit und Verkehrssicherheit "
                "erhöhen.[[plan:11]] Bessere Angebote allein reichen dafür nach dem Plan "
                "nicht aus; er sieht auch Regulierung und Einschränkungen für das Auto "
                "vor.[[plan:102]]"
            )),
            ChapterPart("Was der Plan für das Klima bringt", (
                "Selbst wenn alle Maßnahmen des Klimaschutzplans umgesetzt werden, halten dessen "
                "Gutachter für die ganze Stadt bis 2035 nur 69 % weniger CO₂ als 2018 für "
                "realistisch, über alle Bereiche und nicht nur im Verkehr. Auch die ersten "
                "sechs Teilkonzepte reichen nach dem Plan allein nicht aus, um die "
                "Klimaneutralität 2035 zu erreichen; sie müssen nach und nach durch weitere "
                "Maßnahmen ergänzt werden.[[plan:89]] Wie viel die Teilkonzepte beitragen, "
                "lässt sich nach dem Plan nicht genau beziffern.[[plan:93]]"
            )),
            ChapterPart("Die Frist der EU", (
                "Oldenburg ist einer von sieben städtischen Verkehrsknoten Niedersachsens im "
                "transeuropäischen Verkehrsnetz, dem Netz der wichtigsten Verkehrswege der EU. "
                "Sie müssen bis Ende 2027 einen "
                "Mobilitätsplan nach den Leitlinien der EU erstellen. Die Stadt geht davon "
                "aus, dass der Mobilitätsplan 2030 die wesentlichen Anforderungen erfüllt; "
                "die Checkliste für die Prüfung lag im Frühjahr 2026 noch nicht vor.[[sump]]"
            )),
        ),
        sources=(_Q_BESCHLUSS, _Q_PLAN, ChapterSource("sump", "v:26/0298")),
    ),
    Chapter(
        key="wege",
        title="Wie Oldenburg unterwegs ist",
        question="Womit legen die Menschen ihre Wege zurück, und was brachte der Plan davor?",
        fact=("86 %", "der Wege über zehn Kilometer innerhalb der Stadt mit dem Auto"),
        parts=(
            ChapterPart("Die Befragung von 2023", (
                "Oldenburg nahm 2023 erstmals an der bundesweiten Befragung „Mobilität in "
                "Städten“ der TU Dresden teil; 2.026 Menschen aus der Stadt machten mit. "
                "Das Fahrrad ist danach mit großem Abstand das meistgenutzte Verkehrsmittel "
                "für Wege innerhalb der Stadt. Sind sie fünf bis zehn Kilometer lang, wird für "
                "mehr als die Hälfte das Auto genutzt, bei mehr als zehn Kilometern für "
                "86 %. 17,9 % der Haushalte haben kein Auto.[[befragung]] Im Schnitt kommen auf einen "
                "Haushalt 1,1 Autos und 2,6 Fahrräder.[[vka2025:60]] Die Teilnahme "
                "kostete die Stadt 84.379,77 € brutto.[[srv]]"
            )),
            ChapterPart("Pendeln", (
                "Mitte 2020 pendelten täglich 43.280 Menschen nach Oldenburg ein und "
                "23.780 aus,[[plan:19]] überwiegend mit dem eigenen Auto.[[plan:17]] Der Plan will "
                "sie mit Radrouten bis ins Umland zum Umstieg bewegen: Auch dank Elektrorädern "
                "eigneten sich Strecken bis 20 Kilometer für das Rad.[[plan:19]]"
            )),
            ChapterPart("Der Plan davor", (
                "Der Strategieplan Mobilität und Verkehr 2025 stammt von 2014 und umfasste seit "
                "2018 insgesamt 123 Maßnahmen. Anfang 2021 waren 37 davon abgeschlossen, 44 "
                "liefen, 28 wurden vorbereitet und vier waren nicht begonnen. Zehn verfolgte die "
                "Stadt nicht weiter.[[bilanz:1]]"
            )),
        ),
        sources=(
            ChapterSource("befragung", url=_PM_SRV, label="Stadt Oldenburg · 17.02.2025",
                          title="Fahrrad baut Vorsprung als Verkehrsmittel Nummer 1 aus"),
            ChapterSource("srv", "v:25/0042"),
            _Q_VKA2025,
            _Q_PLAN,
            ChapterSource("bilanz", "v:20/0477", document_id=232148,
                          title="Evaluation Strategieplan Mobilität und Verkehr 2025"),
        ),
    ),
    Chapter(
        key="auswahl",
        title="Beschluss und Auswahl",
        question="Was hat der Rat beschlossen, und was kommt zuerst?",
        fact=("rund 70", "von mehr als 250 Vorschlägen sollen bis 2030 beginnen"),
        parts=(
            ChapterPart("Der Beschluss von 2023", (
                "Mit dem Plan nahm der Rat am 26.06.2023 einen Änderungsantrag von Grünen und "
                "SPD an, bei 17 Gegenstimmen. Danach soll die Fahrgasse von Fahrradstraßen "
                "mindestens 4 Meter breit sein, wo es die Straßenbreite zulässt. Die Cäcilienbrücke "
                "für Autos zu sperren, ist nur eine Empfehlung der Gutachter und noch keine "
                "Entscheidung.[[rat2023:26, rat2023:28]] Die Verwaltung soll am Stadtrand Flächen "
                "für Park & Ride suchen und kaufen. Ein weiteres Teilkonzept für Zufußgehende kommt "
                "hinzu, und die Folgen für den Verkehr in der Innenstadt werden regelmäßig "
                "ausgewertet.[[rat2023:29]] Ein neues "
                "Gutachten, wie es die CDU beantragt hatte, lehnte der Rat ab.[[rat2023:26]]"
            )),
            ChapterPart("Was Vorrang bekam", (
                "Im November 2023 gab der Rat Radverkehr, Ladepunkten und Mobilitätsstationen "
                "Vorrang, mit 32 zu 14 Stimmen. Dazu kamen die technische Planung für den "
                "Wallring und ein neues Teilkonzept zur Aufteilung des Straßenraums am Beispiel "
                "der Straße Damm. Park & Ride, Parken, Bahnhaltepunkte und Fußverkehr stellte er "
                "zunächst zurück; einzelne Maßnahmen daraus laufen trotzdem.[[rat2023b:24]]"
            )),
            ChapterPart("Die Auswahl von 2024", (
                "Die Gutachterbüros hatten mehr als 250 einzelne Maßnahmen vorgeschlagen. Der "
                "Rat wählte im Mai 2024 rund 70 aus, mit deren Umsetzung bis spätestens 2030 "
                "begonnen werden soll.[[auswahl]] Die Fahrradzonen, also ganze Viertel mit "
                "Vorrang für das Rad, entfielen wegen geringer Wirksamkeit.[[folien:6]]"
            )),
        ),
        sources=(
            ChapterSource("rat2023", ksinr=4089, title="Mobilitätsplan Oldenburg 2030, Beschluss"),
            ChapterSource("rat2023b", ksinr=4102, title="Mobilitätsplan Oldenburg 2030, weiteres Vorgehen"),
            _Q_AUSWAHL,
            _Q_FOLIEN,
        ),
    ),
    Chapter(
        key="rad",
        title="Radrouten und Fahrradstraßen",
        question="Welche Strecken sind geplant, und welche sind fertig?",
        image=_BILD_SCHLEUSENSTRASSE,
        parts=(
            ChapterPart("Fahrradstraßen", (
                "Vorgesehen sind vier bestehende Fahrradstraßen nach neuen Standards und neun "
                "neue, darunter Quellenweg, Lindenallee, Herbartstraße, Bismarckstraße, "
                "Schleusenstraße und Herrenweg.[[folien:8]] Der Quellenweg wurde 2024 fertig,[[stand2025]] 2025 "
                "folgten die Neugestaltung von Katharinenstraße und Haareneschstraße und die "
                "Fahrradstraße Würzburger Straße. Für 2026 war die Lindenallee "
                "vorgesehen.[[stand2026]] Ein neuer Leitfaden sieht am Rand der Fahrgasse weiße statt "
                "rote Markierungen vor. Rot bleiben nur Einmündungen.[[vka2026:28]]"
            )),
            ChapterPart("Sieben Premiumrouten", (
                "Premiumrouten sind besonders gut ausgebaute Radverbindungen, die bis ins Umland "
                "reichen.[[plan:19]] Der Zeitplan der Stadt vom April "
                "2026:[[folien2026:5]]"
            ), rows=(
                ("Fliegerhorst", "2023–2027, Teilstücke fertig, verzögert", "folien2026:5"),
                ("Hatten-Sandkrug", "2024–2028, verzögert, zunächst ohne den Abschnitt in Hatten", "folien2026:5"),
                ("Wahnbek", "2024–2028, verzögert", "folien2026:5"),
                ("Bad Zwischenahn", "2025–2028, verzögert", "folien2026:5"),
                ("Tungeln-Wardenburg", "2026–2028", "folien2026:5"),
                ("Ofen", "2027–2029", "folien2026:5"),
                ("Petersfehn, Friedrichsfehn, Edewecht", "ab 2029", "folien2026:5"),
            )),
            ChapterPart("Was sich verzögert", (
                "Von der Route zum Fliegerhorst wurde 2024 der südliche Abschnitt "
                "fertig.[[stand2025]] Für die Routen nach Hatten-Sandkrug, Wahnbek und Bad "
                "Zwischenahn sollten 2026 die Planungsaufträge vergeben werden; bei allen drei "
                "zeichnete sich eine Verzögerung um mindestens ein Jahr ab.[[stand2026]] Der "
                "Planungsauftrag für die Fahrradstraßen auf den Routen nach Wahnbek und Bad "
                "Zwischenahn ist inzwischen vergeben und deutlich billiger als "
                "angenommen.[[wallring]]"
            )),
        ),
        sources=(
            _Q_FOLIEN,
            ChapterSource("stand2025", "v:25/0041"),
            _Q_STAND_2026,
            _Q_PLAN,
            _Q_FOLIEN_2026,
            ChapterSource("wallring", "v:26/0861"),
            ChapterSource("vka2026", ksinr=4650, title="Leitfaden für Fahrradstraßen, Präsentation"),
        ),
    ),
    Chapter(
        key="wallring",
        title="Wallring und Damm",
        question="Wie sollen die Straßen um die Innenstadt aussehen, und wann geht es los?",
        image=_BILD_KARTE,
        parts=(
            ChapterPart("Die Idee für den Wallring", (
                "Die Machbarkeitsstudie sieht auf dem Wallring eine durchgängige Spur für "
                "Busse vor. Auf Theaterwall und Heiligengeistwall bleibt daneben nur eine "
                "weitere Spur; der übrige Verkehr soll dort in einer Richtung fahren, gegen "
                "den Uhrzeigersinn. Alle Parkhäuser bleiben erreichbar.[[plan:40]] Busse wären "
                "nach der Berechnung auf dem Theaterwall 11 und auf dem Heiligengeistwall 19 "
                "Sekunden schneller. Der Verkehr auf der Huntestraße nimmt danach je nach Ausbau "
                "um etwa 20 bis 30 % zu, der auf der Ofener Straße um etwa 20 % ab, wenn die "
                "Cäcilienbrücke für Autos gesperrt bleibt.[[plan:43]]"
            )),
            ChapterPart("Stand am Wallring", (
                "Das Umgestaltungskonzept wurde 2026 beauftragt. Es wird teurer als geschätzt; "
                "der Rat bewilligte dafür am 21.12.2026 weitere 104.525,16 €, gedeckt aus dem "
                "Ansatz für die Premiumrouten. Das Protokoll steht noch aus.[[wallring]] Ab Ende "
                "2027 sollen die Ausführungsplanungen für den Stautorkreisel und den Lappan "
                "beauftragt werden.[[haushalt2027:4]] Das Projekt dauert nach Auskunft "
                "vom Februar 2025 etwa zehn Jahre; vorher müssen eine Tiefgarage und der "
                "Bereich Stautor saniert werden.[[ausschuss2025:8]]"
            )),
            ChapterPart("Die Straße Damm", (
                "Am Damm will die Stadt erproben, wie sich der Straßenraum neu aufteilen lässt: "
                "mit weniger Konflikten, mehr Sicherheit und mehr Aufenthaltsqualität. Bis zum "
                "Frühjahr 2026 konnte die Verwaltung wegen personeller Engpässe nicht damit "
                "beginnen.[[folien2026:10]] Nach ihrer Auskunft vom Oktober 2026 soll die Planung "
                "voraussichtlich 2027 beauftragt werden.[[rat2026:5]] Im Haushaltsentwurf 2027 "
                "stehen dafür 210.000 €.[[haushalt2027:4]]"
            )),
        ),
        sources=(
            _Q_PLAN,
            ChapterSource("wallring", "v:26/0861"),
            ChapterSource("ausschuss2025", ksinr=4403, title="Mobilitätsplan, Stand der Planungen und Umsetzungen"),
            _Q_FOLIEN_2026,
            ChapterSource("rat2026", ksinr=4708, title="Einwohnerfragestunde"),
            _Q_HAUSHALT_2027,
        ),
    ),
    Chapter(
        key="auto",
        title="Laden, Carsharing und Parken",
        question="Was ändert sich für alle, die ein Auto nutzen?",
        image=_BILD_LADEPUNKTE,
        parts=(
            ChapterPart("Ladepunkte", (
                "Der Plan rechnet für 2030 mit einem Bedarf von 2.034 Ladepunkten, die "
                "öffentlich oder etwa auf Supermarktparkplätzen zugänglich sind.[[plan:61]] Im "
                "Herbst 2022 gab es 108 normale und 31 schnelle öffentliche Ladepunkte.[[plan:68]] "
                "Zusammen mit denen etwa auf Supermarktparkplätzen waren es 2026 rund "
                "340.[[folien2026:11]] Die Stadt will Standorte "
                "ausschreiben und strebt 20 neue Ladepunkte je Quartal an; die erste "
                "Ausschreibung war für das dritte Quartal 2026 angekündigt.[[stand2026]]"
            )),
            ChapterPart("Carsharing und Leihräder", (
                "Der Plan empfiehlt 1.090 Carsharing-Autos bis 2030.[[plan:51]] In einer ersten "
                "Runde vergab die Stadt neun Pakete mit 18 Stellflächen im öffentlichen Raum; "
                "den Zuschlag erhielt cambio Carsharing Oldenburg, das einzige Unternehmen mit "
                "einem Angebot. Eine zweite Runde war für die zweite Jahreshälfte 2026 "
                "angekündigt.[[stand2026]] Der Leihrad-Anbieter OLi-Bike gab Ende 2025 "
                "auf,[[folien2026:13]] die Stadt prüft eine Nachfolge.[[folien2026:14]]"
            )),
            ChapterPart("Parken", (
                "Stellplätze an der Straße sollen nach dem Plan dann entfallen, wenn der Platz "
                "für Busse, Rad- und Fußwege oder die Gestaltung der Stadt gebraucht "
                "wird.[[plan:36]] In den Parkhäusern war bei der Zählung für den Plan auch zu Spitzenzeiten "
                "noch Platz.[[plan:31]] Die Bewohnerparkzone Haarenesch gilt seit dem 01.01.2026, "
                "weitere waren für 2026 nicht geplant.[[stand2026]] Die im Februar 2023 "
                "beschlossene Änderung der Parkgebühren ist ausdrücklich nicht Teil des "
                "Plans.[[beschluss]] In der Innenstadt sollten sie bis 2027 in fünf Stufen "
                "steigen.[[rat2023p:32]] Die für 2025 geplante Stufe setzte der Rat bis auf Weiteres "
                "aus.[[pm2024]] Die Verwaltung schlägt für 2027 vor, die Stufen wieder "
                "anzuwenden; darüber könnte der Rat im Frühjahr 2027 entscheiden.[[sparkonzept:44]] "
                "Davon getrennt beschloss er am 21.12.2026 höhere Gebühren, weil auf einem Teil "
                "der Parkplätze ab 2027 Umsatzsteuer anfällt. Das Protokoll steht noch "
                "aus.[[umsatzsteuer]]"
            )),
        ),
        sources=(
            _Q_PLAN, _Q_STAND_2026, _Q_FOLIEN_2026, _Q_BESCHLUSS,
            ChapterSource("rat2023p", ksinr=4073, title="Parkgebühren, Beschluss"),
            ChapterSource("pm2024", url=_PM_PARKEN, label="Stadt Oldenburg · 26.11.2024",
                          title="Parkgebühren: Rat tritt auf die Bremse"),
            ChapterSource("sparkonzept", "v:26/0835", document_id=316684,
                          title="Haushaltssicherungskonzept 2027 bis 2030"),
            ChapterSource("umsatzsteuer", "v:26/0971"),
        ),
    ),
    Chapter(
        key="umsteigen",
        title="Park & Ride, Bahn und Fußwege",
        question="Wie kommt man ohne Auto in die Stadt, und was tut sich zu Fuß?",
        image=_BILD_BAHNHOF,
        parts=(
            ChapterPart("Park & Ride", (
                "Sechs Plätze mit rund 1.400 Stellplätzen gibt es in der Stadt.[[plan:71]] Die "
                "an der A 28 waren bei der Zählung für den Plan nur zu 36 % belegt.[[plan:72]] Am "
                "meisten bringt Park & Ride nach dem Plan weit vor der Stadtgrenze.[[plan:73]] Mit "
                "Hatten, Wardenburg und dem Landkreis wirbt die Stadt beim Land um Hilfe für zwei "
                "Pilotprojekte in den beiden Gemeinden.[[pilot]] "
                "Einen Antrag der FDP auf ein eigenes Konzept lehnte der Rat im Februar 2026 "
                "ab.[[rat2026b:19]] Im August 2026 beschloss er auf Antrag der SPD, die "
                "bestehenden Plätze auszuschildern, unter der Autobahn zu beleuchten und besser zu "
                "bewerben.[[rat2026c:18]] Vier Plätze hat ein Büro untersucht; erste Arbeiten für "
                "29.277,93 € sind beauftragt.[[pr2026:1, pr2026:2]]"
            )),
            ChapterPart("Bike & Ride und Bahn", (
                "An fünf Bushaltestellen am Fliegerhorst und an der Alexanderstraße stehen seit "
                "2025 Fahrradbügel.[[folien2026:15]] Die Landesnahverkehrsgesellschaft hält "
                "einen Bahnhaltepunkt Ofenerdiek für prüfwürdig; ein möglicher Haltepunkt "
                "Kreyenbrück-Bümmerstede/Krusenbusch ist in der Diskussion.[[stand2026]]"
            )),
            ChapterPart("Fußwege", (
                "Das Teilkonzept Fußverkehr, das der Rat 2023 ergänzt hat, ist verzögert, weil "
                "eine Stelle dafür noch nicht besetzt werden konnte. Im August 2025 gab es einen "
                "Rundgang zur Barrierefreiheit mit Menschen mit und ohne "
                "Behinderung.[[stand2026]]"
            )),
        ),
        sources=(
            _Q_PLAN,
            ChapterSource("rat2026b", ksinr=4625, title="P+R-Konzept, Antrag der FDP-Fraktion"),
            ChapterSource("rat2026c", ksinr=4702, title="P+R-Standorte, Antrag der SPD-Fraktion"),
            ChapterSource("pilot", "v:26/0624"),
            ChapterSource("pr2026", "v:26/0948", document_id=316846,
                          title="Evaluierung und Attraktivierung Park+Ride"),
            _Q_FOLIEN_2026,
            _Q_STAND_2026,
        ),
    ),
    Chapter(
        key="umsetzung",
        title="Kosten, Personal und Kontrolle",
        question="Was kostet der Plan, warum dauert manches länger, und wer prüft den Fortschritt?",
        fact=("rund 50", "Maßnahmen bearbeitete der Fachdienst Mobilität im Sommer 2026"),
        parts=(
            ChapterPart("Was es kostet", (
                "Die Kosten der Umsetzung werden je Maßnahme berechnet, wenn sie geplant "
                "wird.[[beschluss]] Für 2026 standen unter anderem 200.000 € für das Konzept "
                "zum Wallring, 200.000 € für die Planung der Premiumrouten, 230.000 € für "
                "Carsharing und Mobilitätsstationen und 300.000 € für die Umsetzung von "
                "Maßnahmen im Haushalt.[[stand2026]] Der Entwurf für 2027 sieht 210.000 € für die "
                "Straße Damm, 200.000 € für die Premiumrouten und 100.000 € für Carsharing und "
                "Mobilitätsstationen vor; beschlossen ist er noch nicht.[[haushalt2027:4]]"
            )),
            ChapterPart("Personal", (
                "Für zusätzliches Personal hatte der Rat Mittel in den Haushalt 2024 "
                "eingestellt; Anfang 2025 liefen Besetzungsverfahren für fünf "
                "Ingenieurstellen, drei zusätzliche und zwei frei gewordene.[[stellen2025]] 2025 wurden drei Stellen besetzt: für "
                "Elektromobilität, für das Projekt Wallring und für die Koordinierung der "
                "baulichen Umsetzung.[[stand2026]] Der Fachdienst Mobilität bearbeitete im "
                "Sommer 2026 rund 50 einzelne Maßnahmen.[[ressourcen]]"
            )),
            ChapterPart("Kontrolle und Beteiligung", (
                "Die Verwaltung berichtet dem Verkehrsausschuss mindestens einmal im Jahr; "
                "größere Maßnahmen brauchen weiter einen Beschluss der Gremien.[[auswahl]] "
                "Die Projektbegleitgruppe traf sich zuletzt im August 2025 und wurde in ihrer "
                "bisherigen Form aufgelöst; ihre Mitglieder werden nun mindestens einmal im "
                "Jahr zu einem Jahrestreffen eingeladen.[[stand2026]] Eine vollständige Liste "
                "aller Maßnahmen mit Terminen hielt die Verwaltung 2025 für sehr aufwändig "
                "und wenig belastbar.[[liste]]"
            )),
        ),
        sources=(
            _Q_BESCHLUSS,
            _Q_STAND_2026,
            _Q_HAUSHALT_2027,
            ChapterSource("stellen2025", "v:25/0110"),
            ChapterSource("ressourcen", "v:26/0625"),
            _Q_AUSWAHL,
            ChapterSource("liste", "v:25/0379"),
        ),
    ),
)

# Where the parties stood, read in the minutes: 22.03.2021 (ksinr 3705, with
# the committee of 15.03.2021, 3692), 26.06.2023 (4089), 27.11.2023 (4102),
# 27.05.2024 (4294), 23.02.2026 (4625) and 31.08.2026 (4702). Factions as in
# the attendance list of each session: the members who left Die Linke speak
# for the BSW from 2024 on. In 2023 the FDP/Volt group voted differently, and
# the minutes name both speakers; it is split here for that reason.
_FRAGEN = (
    PartyQuestion("2021", "Neuen Plan erarbeiten?", "beschlossen, bei 10 Gegenstimmen", (
        PartyAnswer("SPD", "yes", "braucht aktuelle Ideen", 3705, 19),
        PartyAnswer("CDU", "yes", "notwendig", 3705, 19),
        PartyAnswer("Die Linke", "yes", "mit Schwerpunkt Klima", 3705, 18),
        PartyAnswer("AfD", "yes", "neue Lösungen nötig", 3705, 19),
        PartyAnswer("Grüne", "no", "erst das Klimaziel", 3705, 19),
    )),
    PartyQuestion("2023", "Den Plan beschließen?", "beschlossen, bei 17 Gegenstimmen", (
        PartyAnswer("Grüne", "yes", "konkreter als früher", 4089, 22),
        PartyAnswer("SPD", "yes", "Auftakt der Verkehrswende", 4089, 25),
        PartyAnswer("Volt", "yes", "Einstieg in Verkehrswende", 4089, 23),
        PartyAnswer("FDP", "no", "Parkgebühren vorab geändert", 4089, 23),
        PartyAnswer("CDU", "no", "nicht zu Ende gedacht", 4089, 24),
        PartyAnswer("Die Linke", "no", "sozial nicht ausgewogen", 4089, 25),
        PartyAnswer("AfD", "no", "macht Autofahren unattraktiv", 4089, 24),
        PartyAnswer("Piraten", "no", "erst Alternativen schaffen", 4089, 26),
    )),
    PartyQuestion("2024", "Rund 70 Maßnahmen bis 2030 beginnen?", "beschlossen, bei 11 Gegenstimmen", (
        PartyAnswer("Grüne", "yes", "aber zu langsam", 4294, 6),
        PartyAnswer("SPD", "yes", "wichtig fürs Klima", 4294, 6),
        PartyAnswer("Volt", "partly", "Park & Ride fehlt", 4294, 6),
        PartyAnswer("CDU", "no", "lehnt den Plan ab", 4294, 6),
        PartyAnswer("BSW", "no", "Park & Ride fehlt", 4294, 6),
        PartyAnswer("Piraten", "no", "vieles nicht umsetzbar", 4294, 7),
    )),
    PartyQuestion("2026", "Eigenes Konzept für Park & Ride?", "abgelehnt, bei 28 Gegenstimmen", (
        PartyAnswer("FDP", "yes", "beantragt", 4625, 18),
        PartyAnswer("CDU", "yes", "heutige Plätze falsch gelegen", 4625, 18),
        PartyAnswer("BSW", "yes", "schon 2024 gefordert", 4625, 18),
        PartyAnswer("Volt", "yes", "heutige Plätze falsch gelegen", 4625, 18),
        PartyAnswer("Für Oldenburg", "yes", "seit Jahrzehnten Thema", 4625, 19),
        PartyAnswer("SPD", "no", "Verwaltung arbeitet daran", 4625, 18),
        PartyAnswer("Grüne", "no", "kein neuer Beschluss nötig", 4625, 18),
    )),
)

_HALTUNGEN = (
    PartyStance("Grüne", (
        "2021 wollten sie den Auftrag vertagen, bis der Rat ein verbindliches Klimaziel "
        "festgelegt hat.[[3705:19]] 2023 stimmten sie für den Plan, weil er konkreter sei als "
        "frühere Konzepte,[[4089:22]] und forderten eine schnelle Umsetzung und mehr "
        "Personal.[[4102:22]] 2024 trugen sie die Auswahl mit, vermissten aber "
        "Tempo.[[4294:6]] Ein eigenes Konzept für Park & Ride hielten sie 2026 nicht für "
        "nötig.[[4625:18]]")),
    PartyStance("SPD", (
        "2021 war ihr der alte Plan nicht mehr aktuell genug.[[3705:19]] Den neuen nannte sie "
        "2023 den Auftakt der Verkehrswende[[4089:25]] und verlangte mehr Fortschritt für Busse "
        "und Park & Ride.[[4102:23]] 2024 stimmte sie für die Auswahl.[[4294:6]] Den Antrag der "
        "FDP zu Park & Ride lehnte sie im Februar 2026 ab, weil die Verwaltung schon daran "
        "arbeite;[[4625:18]] im August setzte sie den Auftrag durch, die bestehenden Plätze "
        "auszuschildern, zu bewerben und unter der Autobahn zu beleuchten.[[4702:18]]")),
    PartyStance("CDU", (
        "2021 hielt sie einen neuen Plan für notwendig.[[3705:19]] Dem fertigen fehlten ihr 2023 "
        "solide Grundlagen, er sei nicht zu Ende gedacht.[[4089:24]] Deshalb lehnte sie auch die "
        "Schwerpunkte[[4102:22]] und 2024 die Auswahl ab. Solange es keine Alternative gebe, "
        "bleibe das Auto das wichtigste Verkehrsmittel der Region.[[4294:6]] Für Park & Ride wirbt sie seit Langem; die heutigen "
        "Plätze lägen falsch.[[4625:18]]")),
    PartyStance("FDP", (
        "Im Verkehrsausschuss sprach sich die FDP 2021 dafür aus, über den Auftrag für einen neuen "
        "Plan zu entscheiden.[[3692:5]] Beim Beschluss 2023 stimmte der Redner der FDP dagegen, weil die "
        "Parkgebühren vorab geändert wurden.[[4089:23]] Den Schwerpunkten vom November 2023 "
        "stimmte die Gruppe FDP/Volt mit Bedenken zu.[[4102:23]] Ende 2025 beantragte die FDP ein "
        "eigenes Konzept für Park & Ride,[[4625:17, 4625:18]] der Rat lehnte es im Februar 2026 "
        "ab.[[4625:19]]")),
    PartyStance("Volt", (
        "2023 stimmte Volt zu und sah im Plan einen Einstieg in die Verkehrswende.[[4089:23]] "
        "2024 fehlte Volt der Vorrang für Park & Ride.[[4294:6]] 2026 unterstützte Volt deshalb "
        "den Antrag auf ein eigenes Konzept.[[4625:18]]")),
    PartyStance("BSW", (
        "2024 lehnte das BSW die Auswahl ab: Es fehle ein klares Konzept für Park & Ride. Die "
        "Einbahnregelung auf dem Wallring befürwortet es grundsätzlich.[[4294:6]] 2026 stimmte "
        "es für ein eigenes Konzept[[4625:18]] und forderte neue Plätze außerhalb der "
        "Innenstadt.[[4702:18]]")),
    PartyStance("Die Linke", (
        "2021 stimmte sie für einen Plan mit Schwerpunkt Klimaschutz.[[3705:18]] Den fertigen "
        "Plan fand sie 2023 sozial nicht ausgewogen.[[4089:25]] Im November 2023 lehnte sie die "
        "Schwerpunkte ab: Park & Ride, Fußverkehr und Bahnhaltepunkte gehörten nach "
        "vorn.[[4102:22]]")),
    PartyStance("AfD", (
        "2021 stimmte sie dem Auftrag zu, weil Oldenburg neue Lösungen für den Verkehr "
        "brauche.[[3705:19]] Den Plan lehnte sie 2023 ab, er mache das Autofahren "
        "unattraktiver;[[4089:24]] er müsse überarbeitet statt priorisiert werden.[[4102:23]] Park "
        "& Ride nannte sie 2026 einen wichtigen Baustein, der zu spät komme.[[4702:18]]")),
    PartyStance("Piraten", (
        "2023 verlangten sie, zuerst Alternativen zum Auto zu schaffen,[[4089:26]] und "
        "kritisierten die Ausgaben für Fahrradstraßen.[[4102:23]] 2024 stimmten sie gegen die "
        "Auswahl, vieles sei nicht umsetzbar.[[4294:7]]")),
    PartyStance("Für Oldenburg", (
        "2026 stimmte die Gruppe für ein eigenes Konzept: Über Park & Ride werde seit 20 bis 30 "
        "Jahren geredet, passiert sei nichts.[[4625:19]]")),
)

THEMENAKTE = Themenakte(
    key=KEY,
    page_slug=KEY,
    title="Mobilitätsplan Oldenburg 2030",
    description=(
        "Der Mobilitätsplan Oldenburg 2030 (zuvor Arbeitstitel Rahmenplan Mobilität und Verkehr "
        "2030): Aufstellung, Beschluss, Priorisierung der Maßnahmen, Berichte zur Umsetzung, "
        "Verkehrserhebung SrV 2023, Personal und die EU-Anforderung an einen nachhaltigen "
        "urbanen Mobilitätsplan. Nicht dazu gehören einzelne Verkehrsprojekte, die den Plan nur "
        "erwähnen (einzelne Fahrradstraßen, Bewohnerparkzonen, Park & Ride)."
    ),
    public_description=(
        "Mobilitätsplan Oldenburg 2030: Ziele, Teilkonzepte, ausgewählte Maßnahmen und der "
        "Stand der Umsetzung."
    ),
    public_lead="Der Verkehrsplan der Stadt bis 2030: Rad, Bus, Fußwege, Parken und der Wallring.",
    public_summary=(
        "Der Mobilitätsplan Oldenburg 2030 legt fest, wie sich der Verkehr in der Stadt "
        "entwickeln soll. Der Rat hat ihn im Juni 2023 mit sechs Teilkonzepten beschlossen und "
        "im Mai 2024 die Maßnahmen ausgewählt, die bis 2030 begonnen werden sollen.",
    ),
    public_blocks=(
        TextBlock(
            "Was geplant ist",
            "Sechs Teilkonzepte: Radverkehr mit Premiumrouten und Fahrradstraßen, Regeln "
            "für das Parken, eine durchgängige Busspur auf dem Wallring, "
            "Mobilitätsstationen, Ladepunkte für Elektroautos sowie Park & Ride und "
            "Bike & Ride. Weitere kommen hinzu, etwa zur Straße Damm und zum Fußverkehr.",
            chapter="auswahl",
        ),
        TextBlock(
            "Wer zuständig ist",
            "Federführend ist der Fachdienst Mobilität im Amt für Klimaschutz und Mobilität. "
            "Größere Maßnahmen brauchen weiter einen Beschluss der Gremien. Die Verwaltung "
            "berichtet dem Verkehrsausschuss mindestens einmal im Jahr.",
            chapter="umsetzung",
        ),
        TextBlock(
            "Wer zahlt",
            "Die Stadt, aus ihrem Haushalt. Was die einzelnen Maßnahmen kosten, wird erst mit "
            "ihrer Planung berechnet. An der Erarbeitung des Plans hat sich der Bund mit "
            "Fördermitteln beteiligt.",
            chapter="umsetzung",
        ),
        TextBlock(
            "Worüber gestritten wird",
            "Beim Beschluss 2023 ging es darum, ob erst Alternativen zum Auto geschaffen "
            "werden müssen, um die Folgen für die Innenstadt und um die vorab geänderten "
            "Parkgebühren. Seitdem geht es um das Tempo, weil Stellen in der Verkehrsplanung "
            "unbesetzt sind, und um Park & Ride.",
            chapter="umsteigen",
        ),
    ),
    facts=(
        Fact("Zeithorizont", "bis 2030", _M_PLAN),
        Fact("Vorgänger", "Strategieplan Mobilität und Verkehr 2025", _M_PLAN),
        Fact("Federführung", "Amt für Klimaschutz und Mobilität, Fachdienst Mobilität", "v:26/0625"),
        Fact("Teilkonzepte", "sechs beschlossen, weitere geplant", "v:23/0562"),
        Fact("Maßnahmen", "rund 70 ausgewählt, aus mehr als 250 Vorschlägen", _M_AUSWAHL),
        Fact("Bericht", "mindestens einmal im Jahr im Verkehrsausschuss", _M_AUSWAHL),
    ),
    chapters=_KAPITEL,
    chapters_checked="2026-12-22",
    key_figures=(
        # Press release of 17.02.2025: "Radverkehr 2023: 47 Prozent (2009: 43
        # Prozent) Fußverkehr 2023: 21 Prozent (2009: 9 Prozent) MIV 2023: 28
        # Prozent (2009: 43 Prozent) Bus 2023: 4 Prozent (2009: 5 Prozent)".
        KeyFigure(
            value="47", unit="% der Wege mit dem Rad",
            label="so teilen sich die Wege in der Stadt auf",
            matter_key="", kind="shares",
            source_url=_PM_SRV, source_note="Stadt Oldenburg · 17.02.2025",
            note="Wege innerhalb der Stadtgrenzen. Befragung „Mobilität in Städten – SrV 2023“ "
                 "der TU Dresden; die Erhebung davor stammt von 2009.",
            parts=(
                FigurePart("Fahrrad", 47, "47 %", group="2023"),
                FigurePart("Auto", 28, "28 %", group="2023"),
                FigurePart("zu Fuß", 21, "21 %", group="2023"),
                FigurePart("Bus", 4, "4 %", group="2023"),
                FigurePart("Fahrrad", 43, "43 %", group="2009"),
                FigurePart("Auto", 43, "43 %", group="2009"),
                FigurePart("zu Fuß", 9, "9 %", group="2009"),
                FigurePart("Bus", 5, "5 %", group="2009"),
            ),
        ),
        # 23/0211/2, "Finanzielle Auswirkungen": Beratungskosten 542.183,24 €,
        # Fördermittel des BMDV 295.753,53 €.
        KeyFigure(
            value="542.183", unit="€",
            label="kostete die Erarbeitung des Plans, gut die Hälfte kam vom Bund",
            matter_key=_M_PLAN, kind="bars",
            note="Beratungskosten für die Erstellung des Plans. Was die Umsetzung kostet, "
                 "wird je Maßnahme berechnet.",
            parts=(
                FigurePart("Beratungskosten", 542183.24, "542.183 €"),
                FigurePart("davon Fördermittel des Bundes", 295753.53, "295.754 €"),
            ),
        ),
        # 26/0625 (Verkehrsausschuss 24.08.2026): "12 Personalstellen, von
        # denen zurzeit vier Stellen unbesetzt sind".
        KeyFigure(
            value="4 von 12", unit="Stellen",
            label="im Fachdienst Mobilität waren im Sommer 2026 unbesetzt",
            matter_key="v:26/0625", kind="shares",
            note="Die vier Stellen waren zum zweiten Mal ausgeschrieben.",
            parts=(
                FigurePart("besetzt", 8, "8"),
                FigurePart("unbesetzt", 4, "4"),
            ),
        ),
    ),
    phases=(
        Phase("Auftrag an die Verwaltung", "v:20/0477"),
        Phase("Plan beschlossen", _M_PLAN, status="Plan beschlossen"),
        Phase("Maßnahmen ausgewählt", _M_AUSWAHL, status="Maßnahmen ausgewählt, Umsetzung läuft"),
        Phase("Mobilitätsplan nach EU-Leitlinien", plan="Frist Ende 2027"),
        Phase("Ausgewählte Maßnahmen begonnen", plan="bis spätestens 2030"),
    ),
    party_questions=_FRAGEN,
    stances=_HALTUNGEN,
    images=(_BILD_DAMM, _BILD_WALLRING),
    debate=Debate(
        ksinr=4089, top="9.1", matter_key=_M_PLAN,
        positions=(
            DebatePosition(
                "SPD", "dafür",
                "Stimmt zu: Der Plan sei der Auftakt der Verkehrswende und ein Beitrag zur "
                "Klimaneutralität bis 2035. Besser jetzt beginnen und die Wirkung prüfen, als "
                "auf weitere Gutachten zu warten; für den Fußverkehr brauche es ein eigenes "
                "Teilkonzept."),
            DebatePosition(
                "Bündnis 90/Die Grünen", "dafür",
                "Stimmt zu: Der Plan sei konkreter als frühere Konzepte, bei Radstrecken, "
                "Mobilitätsstationen und Park & Ride. Die Änderungsanträge von CDU und Linken "
                "hält die Fraktion für Versuche, die Umsetzung aufzuhalten."),
            DebatePosition(
                "CDU", "dagegen",
                "Lehnt ab: Dem Plan fehlten Fakten und solide Grundlagen, er sei nicht zu Ende "
                "gedacht und sozial wie ökonomisch unverträglich. Die Fraktion wollte ein "
                "weiteres Gutachten."),
            DebatePosition(
                "DIE LINKE.", "dagegen",
                "Hält die Ziele für richtig, viele Maßnahmen aber für unstimmig und den Plan "
                "für sozial nicht ausgewogen. Die Fraktion fordert bessere Angebote für Park & "
                "Ride und Busse und keine Sperrung der Cäcilienbrücke; ohne ihren "
                "Änderungsantrag stimmt sie nicht zu."),
            DebatePosition(
                "FDP/Volt", "",
                "Stimmt geteilt ab. Beide Redner kritisieren, dass die Parkgebühren vorab "
                "geändert wurden. Der eine sieht den Plan dennoch als Einstieg in die "
                "Verkehrswende und stimmt zu, der andere lehnt ab und will an einzelnen "
                "Maßnahmen mitarbeiten."),
            DebatePosition(
                "AfD", "dagegen",
                "Lehnt ab: Ein Premiumnetz für das Rad sei sinnvoll, die Kürzung von "
                "Parkflächen nicht; der Autoverkehr werde unattraktiver gemacht."),
            DebatePosition(
                "Piratenpartei", "",
                "Fordert, zuerst die sanierungsbedürftigen Verkehrswege instand zu setzen und "
                "Alternativen zu schaffen, bevor weitere Maßnahmen folgen."),
        ),
    ),
    beispielfragen=(
        "Wie ist der Stand bei der Umsetzung des Mobilitätsplans 2030?",
        "Welche Premiumrouten und Fahrradstraßen sind bis 2030 geplant?",
        "Was ist für den Wallring und die Straße Damm vorgesehen?",
    ),
    beispielfragen_kurz=(
        "Wie weit ist die Umsetzung?",
        "Welche Fahrradstraßen sind geplant?",
        "Was ist für Wallring und Damm vorgesehen?",
    ),
    frage_zu="zum Mobilitätsplan",
    track_label="Umsetzung",
    aliases=(
        "Mobilitätsplan Oldenburg 2030",
        "Mobilitätsplan 2030",
        "Mobilitätsplan",
        "Rahmenplan Mobilität und Verkehr 2030",
        "RMV 2030",
    ),
    default_subtopic="plan",
    min_year=2020,
    subtopics=(
        Subtopic(
            key="umsetzung",
            label="Priorisierung, Sachstand der Umsetzung, Personal und Kontrolle",
            short_label="Umsetzung",
            matter_patterns=(
                r"priorisierung|umsetzungsplanung|weiteres\s+vorgehen",
                r"sachstand\s+planung\s+und\s+umsetzung|stand\s+der\s+planungen\s+und\s+umsetzungen",
                r"sachstand\s+mobilitätsplan",
                r"darstellung\s+und\s+zuordnung\s+der\s+ma(?:ß|ss)nahmen",
                r"stellenbesetzungsverfahren|aufgaben\s+und\s+ressourcen",
                r"umgestaltung\s+des\s+wallrings",
            ),
            query_patterns=(
                r"stand|umsetzung|umgesetzt|verzöger|verzoeger|priorisier|fertig|wann",
                r"personal|stellen|unbesetzt|kosten|geld|haushalt|million|mio|euro",
                r"premiumroute|fahrradstra(?:ß|ss)e|wallring|damm|carsharing|ladepunkt|ladesäule|park\s*&?\s*ride",
            ),
        ),
        Subtopic(
            key="erhebung",
            label="Verkehrserhebung, Modal Split und EU-Anforderung",
            short_label="Erhebung und EU-Vorgaben",
            matter_patterns=(
                r"modal\s+split|mobilität\s+in\s+städten|srv\s+2023",
                r"nachhaltiger\s+urbaner\s+mobilitätsplan|\bsump\b",
            ),
            query_patterns=(
                r"modal\s*split|verkehrsmittelwahl|befragung|erhebung|\bsrv\b|radverkehrsanteil",
                r"\bsump\b|\beu\b|ten-v|europäisch",
            ),
        ),
        Subtopic(
            key="plan",
            label="Aufstellung und Beschluss des Plans",
            short_label="Plan und Beschluss",
            matter_patterns=(
                r"rahmenplan\s+mobilität\s+und\s+verkehr|\brmv\s+2030",
                r"mobilitätsplan\s+oldenburg\s+2030(?:\s*-\s*beschluss)?\s*$",
            ),
            query_patterns=(
                r"beschluss|beschlossen|ziele?|teilkonzept|abgestimmt|debatte|klima",
            ),
        ),
    ),
    entity_slugs=("mobilitaetsplan-2030",),
    # The plan under its working title, listed here already as aliases.
    hide_related_slugs=("rahmenplan-mobilitaet-und-verkehr-2030", "rmv-2030"),
    matter_title_patterns=(
        r"mobilitätsplan",
        r"rahmenplan\s+mobilität\s+und\s+verkehr",
        r"\brmv\s+2030",
    ),
    key_matter_keys=(
        "v:20/0477",
        _M_PLAN,
        "v:23/0867",
        _M_AUSWAHL,
        "v:25/0041",
        _M_STAND_2026,
    ),
    stations=(
        ("v:20/0477", "Auftrag für einen neuen Rahmenplan"),
        (_M_PLAN, "Plan beschlossen"),
        ("v:23/0867", "Teilkonzept Damm, Planung für den Wallring"),
        (_M_AUSWAHL, "Maßnahmen ausgewählt"),
        ("v:25/0041", "Bericht zum Stand"),
        (_M_STAND_2026, "Bericht zum Stand"),
    ),
    include_matter_keys={
        "v:25/0042": ManualOverride(
            subtopic="erhebung",
            reason="Ergebnisse der Verkehrserhebung SrV 2023 — Teilbaustein des Plans, Titel nennt ihn nicht.",
        ),
        "v:25/0110": ManualOverride(
            subtopic="umsetzung",
            reason="Stellenbesetzung für die Verkehrsplanung zur Umsetzung des Plans.",
        ),
        "v:26/0625": ManualOverride(
            subtopic="umsetzung",
            reason="Aufgaben und Ressourcen des Fachdienstes Mobilität (24.08.2026).",
        ),
        "v:26/0861": ManualOverride(
            subtopic="umsetzung",
            reason="Mehrkosten des Umgestaltungskonzepts Wallring, Teilkonzept des Plans.",
        ),
    },
    press_title_patterns=(
        r"mobilitätsplan",
        r"verkehrsmittel\s+nummer\s+1",
    ),
    speech_mention_patterns=(r"mobilitätsplan",),
    speech_sql_hints=("mobilitätsplan",),
    query_positive_patterns=(
        r"mobilitätsplan|mobilitaetsplan",
        r"rahmenplan\s+mobilität",
    ),
    query_hint_patterns=(
        r"premiumroute|wallring|verkehrswende|modal\s*split",
    ),
)
