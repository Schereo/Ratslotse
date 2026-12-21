"""Curated dossier: Mobilitätsplan Oldenburg 2030 (content only).

The plan itself, its prioritisation and the reports on its implementation.
Single traffic projects that only mention the plan (a cycle street, a
residents' parking zone, park and ride) stay outside — they have files of
their own. Held against the documents on 20.12.2026, statement by statement.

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

# Both from the slides of the report of April 2026 (attachment to 26/0190):
# the photo on the title slide and the map of the Wallring on slide 8, cut
# out. The visualisations in the plan itself are only 308 pixels wide — too
# coarse for the stage.
_BILD_WALLRING = DossierImage(
    _STAND_FOLIEN_2026, 1, "Foto: Bus, Autos und Radfahrende auf dem Wallring im Herbst",
    clip=(0.3083, 0.5296, 0.6927, 0.8556), caption="Wallring")
_BILD_KARTE = DossierImage(
    _STAND_FOLIEN_2026, 8,
    "Karte: der Wallring um die Innenstadt, für den das Umgestaltungskonzept erarbeitet wird",
    clip=(0.0667, 0.2093, 0.4104, 0.9352), light=True,
    credit="Karte: Stadt Oldenburg, Sachstandsbericht vom April 2026", caption="Karte")

_KAPITEL = (
    Chapter(
        key="ziele",
        title="Ziele, Verkehrsmittel und Klima",
        question="Was will der Plan erreichen, und wie sind die Menschen in Oldenburg unterwegs?",
        fact=("86 %", "der Wege über zehn Kilometer mit dem Auto"),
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
            ChapterPart("Wie die Menschen unterwegs sind", (
                "Oldenburg nahm 2023 erstmals an der bundesweiten Befragung „Mobilität in "
                "Städten“ der TU Dresden teil; 2.026 Menschen aus der Stadt machten mit. "
                "Das Fahrrad ist danach mit großem Abstand das meistgenutzte Verkehrsmittel "
                "für Wege in der Stadt. Auf Strecken zwischen fünf und zehn Kilometern wird "
                "für mehr als die Hälfte der Wege das Auto genutzt, über zehn Kilometer für "
                "86 %. 17,9 % der Haushalte haben kein Auto.[[befragung]] Die Teilnahme "
                "kostete die Stadt 84.379,77 € brutto.[[srv]]"
            )),
            ChapterPart("Was der Plan für das Klima bringt", (
                "Die ersten sechs Teilkonzepte reichen nach dem Plan allein nicht aus, um die "
                "Klimaneutralität 2035 zu erreichen; sie müssen nach und nach durch weitere "
                "Maßnahmen ergänzt werden.[[plan:89]] Wie viel die Teilkonzepte beitragen, "
                "lässt sich nach dem Plan nicht genau beziffern.[[plan:93]]"
            )),
        ),
        sources=(
            _Q_BESCHLUSS,
            _Q_PLAN,
            ChapterSource("befragung", url=_PM_SRV, label="Stadt Oldenburg · 17.02.2025",
                          title="Fahrrad baut Vorsprung als Verkehrsmittel Nummer 1 aus"),
            ChapterSource("srv", "v:25/0042"),
        ),
    ),
    Chapter(
        key="teilkonzepte",
        title="Die Teilkonzepte und was daraus wurde",
        question="Was ist geplant, was ist umgesetzt, und was verzögert sich?",
        image=_BILD_KARTE,
        parts=(
            ChapterPart("Was der Rat 2023 ergänzt hat", (
                "Mit dem Plan nahm der Rat am 26.06.2023 einen Änderungsantrag von Grünen und "
                "SPD an, bei 17 Gegenstimmen: Die Fahrgasse von Fahrradstraßen soll "
                "grundsätzlich mindestens 4 Meter breit sein.[[rat2023:26, rat2023:28]] Ein "
                "weiteres "
                "Teilkonzept für Zufußgehende kommt hinzu, und die Folgen für den Verkehr in "
                "der Innenstadt werden regelmäßig ausgewertet.[[rat2023:29]] Im November 2023 "
                "beauftragte der Rat ein neues Teilkonzept zur Neuaufteilung des Straßenraums "
                "am Beispiel der Straße Damm und die technische Planung für den Wallring, bei "
                "14 Gegenstimmen. Vorrang erhielten Radverkehr, Ladeinfrastruktur und "
                "Mobilitätsstationen.[[vorgehen]]"
            )),
            ChapterPart("Die Auswahl", (
                "Die Gutachterbüros hatten mehr als 250 einzelne Maßnahmen vorgeschlagen. Der "
                "Rat wählte im Mai 2024 rund 70 aus, mit deren Umsetzung bis spätestens 2030 "
                "begonnen werden soll.[[auswahl]] Höchste Priorität haben Radverkehr, "
                "Wallring, Ladeinfrastruktur und Mobilitätsstationen; die Fahrradzonen "
                "entfielen wegen geringer Wirksamkeit.[[folien:6]]"
            )),
            ChapterPart("Radverkehr", (
                "Vorgesehen sind sieben Premiumrouten, vier bestehende Fahrradstraßen nach "
                "neuen Standards und neun neue Fahrradstraßen.[[folien:8]] 2024 wurden die "
                "Fahrradstraße Quellenweg und der südliche Abschnitt der Premiumroute von der "
                "Innenstadt Richtung Fliegerhorst fertig.[[stand2025]] 2025 folgten die "
                "Neugestaltung von Katharinenstraße und Haareneschstraße und die "
                "Fahrradstraße Würzburger Straße. Bei den Premiumrouten nach Hatten-Sandkrug, "
                "Wahnbek und Bad Zwischenahn zeichnete sich im Frühjahr 2026 eine Verzögerung "
                "um mindestens ein Jahr ab.[[stand2026]]"
            )),
            ChapterPart("Wallring und Damm", (
                "Die Machbarkeitsstudie sieht auf dem Wallring eine durchgängige Spur für "
                "Busse vor. Auf Theaterwall und Heiligengeistwall bleibt daneben nur eine "
                "weitere Spur; der übrige Verkehr soll dort in einer Richtung fahren, gegen "
                "den Uhrzeigersinn.[[plan:40]] Das Umgestaltungskonzept für den Wallring "
                "wurde 2026 beauftragt. Es wird teurer als geschätzt; die Verwaltung hat "
                "dafür 104.525,16 € zusätzlich beantragt, gedeckt aus dem Ansatz für die "
                "Premiumrouten.[[wallring]] Mit dem Teilkonzept für die Straße Damm konnte "
                "die Verwaltung bis zum Frühjahr 2026 wegen personeller Engpässe nicht "
                "beginnen.[[stand2026]] Nach ihrer Auskunft vom Oktober 2026 soll die Planung "
                "dafür voraussichtlich 2027 beauftragt werden.[[rat2026:5]]"
            )),
            ChapterPart("Carsharing, Laden, Parken", (
                "Für Carsharing-Stellflächen im öffentlichen Raum vergab die Stadt in einer "
                "ersten Runde neun Pakete mit 18 Stellflächen; den Zuschlag erhielt cambio "
                "Carsharing Oldenburg. Für öffentliche Ladepunkte war die erste Ausschreibung "
                "für das dritte Quartal 2026 angekündigt; angestrebt sind 20 neue Ladepunkte "
                "je Quartal. Die Bewohnerparkzone Haarenesch gilt seit dem "
                "01.01.2026.[[stand2026]] Die im Februar 2023 beschlossene Änderung der "
                "Parkgebühren ist ausdrücklich nicht Teil des Plans.[[beschluss]]"
            )),
            ChapterPart("Park & Ride, Bahn und Fußverkehr", (
                "An fünf Standorten entstanden 2025 Abstellplätze für Bike & Ride, weitere "
                "sollen 2026 folgen. Für mehr Park & Ride strebt die Stadt eine Kooperation "
                "mit den Gemeinden Wardenburg und Hatten an. Die Landesnahverkehrsgesellschaft "
                "hält einen Bahnhaltepunkt Ofenerdiek für prüfwürdig; ein möglicher Haltepunkt "
                "Kreyenbrück-Bümmerstede/Krusenbusch ist in der Diskussion. Das Teilkonzept "
                "Fußverkehr ist verzögert, weil eine Stelle dafür noch nicht besetzt werden "
                "konnte.[[stand2026]]"
            )),
        ),
        sources=(
            _Q_AUSWAHL,
            ChapterSource("folien", _M_AUSWAHL, document_id=_AUSWAHL_FOLIEN,
                          title="Maßnahmenpriorisierung, Präsentation"),
            ChapterSource("stand2025", "v:25/0041"),
            _Q_STAND_2026,
            _Q_PLAN,
            ChapterSource("wallring", "v:26/0861"),
            _Q_BESCHLUSS,
            ChapterSource("rat2023", ksinr=4089, title="Mobilitätsplan Oldenburg 2030, Beschluss"),
            ChapterSource("vorgehen", "v:23/0867"),
            ChapterSource("rat2026", ksinr=4708, title="Einwohnerfragestunde"),
        ),
    ),
    Chapter(
        key="umsetzung",
        title="Kosten, Personal und Kontrolle",
        question="Was kostet der Plan, warum dauert manches länger, und wer prüft den Fortschritt?",
        fact=("rund 50", "Maßnahmen im Sommer 2026 in Arbeit"),
        parts=(
            ChapterPart("Was es kostet", (
                "Die Kosten der Umsetzung werden je Maßnahme berechnet, wenn sie geplant "
                "wird.[[beschluss]] Für 2026 standen unter anderem 200.000 € für das Konzept "
                "zum Wallring, 200.000 € für die Planung der Premiumrouten und 300.000 € für "
                "die Umsetzung von Maßnahmen im Haushalt.[[stand2026]]"
            )),
            ChapterPart("Personal", (
                "Für zusätzliches Personal hatte der Rat Mittel in den Haushalt 2024 "
                "eingestellt; Anfang 2025 liefen Besetzungsverfahren für fünf "
                "Ingenieurstellen.[[stellen2025]] 2025 wurden drei Stellen besetzt: für "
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
            ChapterPart("Die Frist der EU", (
                "Oldenburg ist einer von sieben städtischen Verkehrsknoten Niedersachsens im "
                "transeuropäischen Verkehrsnetz, dem Netz der wichtigsten Verkehrswege der EU. "
                "Sie müssen bis Ende 2027 einen "
                "Mobilitätsplan nach den Leitlinien der EU erstellen. Die Stadt geht davon "
                "aus, dass der Mobilitätsplan 2030 die wesentlichen Anforderungen erfüllt; "
                "die Checkliste für die Prüfung lag im Frühjahr 2026 noch nicht vor.[[sump]]"
            )),
        ),
        sources=(
            _Q_BESCHLUSS,
            _Q_STAND_2026,
            ChapterSource("stellen2025", "v:25/0110"),
            ChapterSource("ressourcen", "v:26/0625"),
            _Q_AUSWAHL,
            ChapterSource("liste", "v:25/0379"),
            ChapterSource("sump", "v:26/0298"),
        ),
    ),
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
        "im Mai 2024 die Maßnahmen ausgewählt, die bis 2030 begonnen werden.",
    ),
    public_blocks=(
        TextBlock(
            "Was geplant ist",
            "Sechs Teilkonzepte: Radverkehr mit Premiumrouten und Fahrradstraßen, Regeln "
            "für das Parken, eine durchgängige Busspur auf dem Wallring, "
            "Mobilitätsstationen, Ladepunkte für Elektroautos sowie Park & Ride und "
            "Bike & Ride. Weitere kommen hinzu, etwa zur Straße Damm und zum Fußverkehr.",
            chapter="teilkonzepte",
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
            "Parkgebühren. Seitdem geht es um das Tempo: Mehrere Vorhaben sind verzögert, "
            "weil Stellen in der Verkehrsplanung unbesetzt sind.",
            chapter="teilkonzepte",
        ),
    ),
    facts=(
        Fact("Zeithorizont", "bis 2030", _M_PLAN),
        Fact("Vorgänger", "Strategieplan Mobilität und Verkehr 2025", _M_PLAN),
        Fact("Federführung", "Amt für Klimaschutz und Mobilität, Fachdienst Mobilität", "v:26/0625"),
        Fact("Teilkonzepte", "sechs beschlossen, weitere in Arbeit", "v:23/0562"),
        Fact("Maßnahmen", "rund 70 ausgewählt, aus mehr als 250 Vorschlägen", _M_AUSWAHL),
        Fact("Bericht", "mindestens einmal im Jahr im Verkehrsausschuss", _M_AUSWAHL),
    ),
    chapters=_KAPITEL,
    chapters_checked="2026-12-20",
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
    images=(_BILD_WALLRING, _BILD_KARTE),
    image_credit="Foto und Karte: Stadt Oldenburg. Aus dem Sachstandsbericht vom April 2026",
    image_matter_key=_M_STAND_2026,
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
