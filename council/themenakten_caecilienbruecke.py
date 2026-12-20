"""Curated dossier: the replacement of the Cäcilienbrücke (content only).

The bridge belongs to the federal waterways administration, so most of what
is known comes from its reports in committee (minutes), from answers of the
city administration and from the city's press releases — not from council
decisions. Held against those sources on 20.12.2026, statement by statement.

Left out on purpose: a current price of the new bridge (none is stated after
the estimate of 2018), the state funding amount for the wider footways (only
a budget change list names it) and the 30 km/h rule of the noise action plan
(its base file is not part of this dossier).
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
    Phase,
    Subtopic,
    TextBlock,
    Themenakte,
)

KEY = "caecilienbruecke"

_PRESSE = "https://www.oldenburg.de/metanavigation/presse/pressemitteilung/news/"
_PM_FREIGABE = _PRESSE + "weg-fuer-neubau-der-caecilienbruecke-ist-frei.html"  # 10.07.2026
_PM_DRUCK = _PRESSE + "stadt-oldenburg-erhoeht-druck-beim-neubau-der-caecilienbruecke.html"  # 01.07.2026
_PM_BUNDESMITTEL = (
    _PRESSE + "stadt-fordert-zuegige-freigabe-der-bundesmittel-fuer-caecilienbruecke.html"  # 28.04.2026
)
_PM_2028 = _PRESSE + "neue-caecilienbruecke-soll-2028-fertiggestellt-sein.html"  # 18.09.2025

_Q_FREIGABE = ChapterSource("freigabe", url=_PM_FREIGABE, label="Stadt Oldenburg · 10.07.2026",
                            title="Weg für Neubau der Cäcilienbrücke ist frei")
_Q_DRUCK = ChapterSource("druck", url=_PM_DRUCK, label="Stadt Oldenburg · 01.07.2026",
                         title="Stadt Oldenburg erhöht Druck beim Neubau der Cäcilienbrücke")
_Q_2028 = ChapterSource("stand2025", url=_PM_2028, label="Stadt Oldenburg · 18.09.2025",
                        title="Neue Cäcilienbrücke soll 2028 fertiggestellt sein")

_POSITIONSPAPIER = 127198  # attachment to 13/0746: the city's position paper of 2013
_WSA_FOLIEN_2024 = 286517  # attachments to the minutes of the traffic committee, 18.11.2024
_M_RAHMEN = "v:13/0746"
_M_RAT_2026 = (
    "t:prüfung und einleitung einer fachaufsichtsbeschwerde wegen der verzögerungen "
    "beim neubau der cäcilienbrücke"
)

_KAPITEL = (
    Chapter(
        key="neubau",
        title="Warum abgerissen wurde und was gebaut wird",
        question="Warum konnte die alte Hubbrücke nicht bleiben, und wie soll die neue aussehen?",
        parts=(
            ChapterPart("Die alte Brücke", (
                "Die Cäcilienbrücke wurde 1927 vom Oldenburger Architekten A. Rauchheld "
                "errichtet. Mit fast 41 Metern Spannweite und 3,5 Metern Hubhöhe war sie "
                "damals die größte elektrisch betriebene Hubbrücke Deutschlands, zuletzt ein "
                "Einzeldenkmal.[[papier:4]] Im Zweiten Weltkrieg wurde die Stahlkonstruktion "
                "gesprengt; 1948 ging die Brücke wieder in Betrieb.[[bericht2009]]"
            )),
            ChapterPart("Die Schäden", (
                "2009 berichtete das Wasser- und Schifffahrtsamt von erheblichen Schäden: "
                "Korrosion drückte auf das Bauwerk, und wegen der Gründung verringerte sich "
                "der Abstand zwischen den Hubtürmen.[[wsa2009:7]] 2019 traten die Probleme "
                "schon bei Temperaturen um 16 Grad auf.[[wsa2019:9]] In 20 Jahren hatte sich "
                "das Bauwerk um dreieinhalb bis vier Zentimeter bewegt.[[wsa2019:11]]"
            )),
            ChapterPart("Erhalten oder neu bauen", (
                "Drei Oldenburger Planer legten ein Konzept vor, die Brücke zu "
                "erhalten.[[bericht2015]] Der Rat forderte die Wasser- und "
                "Schifffahrtsverwaltung am 31.03.2014 einstimmig auf, den Vorschlag fair und "
                "unvoreingenommen zu prüfen.[[resolution2014]] Das Amt hob seinen Wettbewerb "
                "auf; eine Machbarkeitsstudie zum Erhalt sollte folgen.[[stand2014]] Im April "
                "2015 stellte das Amt das Ergebnis vor: Der Teilerhalt sei machbar, aber mit "
                "höheren Kosten und wegen der alten Gründung mit hohen Risiken verbunden; nur "
                "ein Neubau sichere den Betrieb für mindestens 80 Jahre.[[wsa2015:5]] Als "
                "Bundesbehörde müsse es die wirtschaftlichste Variante "
                "umsetzen.[[wsa2015:6]] Auf die Zustimmung der Denkmalbehörden kam es dabei "
                "nicht an: Sie dürfen Anlagen des Bundes an Wasserstraßen unter Schutz "
                "stellen, Umbau oder Abriss aber nicht von ihrer Genehmigung abhängig "
                "machen.[[bericht2013]]"
            )),
            ChapterPart("Der Entwurf", (
                "Im März 2018 stellte das Büro PPL Architektur und Stadtplanung den Entwurf "
                "vor: wieder eine Hubbrücke mit beweglichem Überbau und vier Hubtürmen am "
                "bisherigen Standort. Die Hubhöhe wächst um einen Meter. Wer zu Fuß geht, "
                "kann die Brücke auch im gehobenen Zustand passieren.[[entwurf:14]] Dafür "
                "gibt es Treppen mit Schienen für Fahrräder; ein Aufzug ist nicht "
                "vorgesehen.[[entwurf:15]] Die Türme werden auf Betonbohrpfählen gegründet "
                "statt wie bisher auf Holzpfählen, die Klinker sollen rot sein.[[wsa2021:4]]"
            )),
        ),
        sources=(
            ChapterSource("papier", _M_RAHMEN, document_id=_POSITIONSPAPIER,
                          title="Positionspapier der Stadt: Rahmenbedingungen zum Neubau"),
            ChapterSource("bericht2009", "v:09/0564"),
            ChapterSource("wsa2009", ksinr=1264, title="Bericht des Wasser- und Schifffahrtsamts"),
            ChapterSource("wsa2019", ksinr=3120,
                          title="Bericht des Wasser- und Schifffahrtsamts zum Zustand der Brücke"),
            ChapterSource("bericht2015", "v:15/0181"),
            ChapterSource("resolution2014",
                          "t:resolution cäcilienbrücke|fdp wfo vom 29 03 14 spd vom 30 03 14 "
                          "und bündnis 90 die grünen|2014-03-30"),
            ChapterSource("stand2014", "t:sachstandsbericht cäcilienbrücke"),
            ChapterSource("wsa2015", ksinr=2331,
                          title="Bericht des Wasser- und Schifffahrtsamts: Teilerhalt oder Neubau"),
            ChapterSource("bericht2013", "v:13/0322"),
            ChapterSource("entwurf", ksinr=2904, title="Planung zum Ersatz der Cäcilienbrücke"),
            ChapterSource("wsa2021", ksinr=3693, title="Vortrag des Wasserstraßen- und Schifffahrtsamts"),
        ),
    ),
    Chapter(
        key="bund",
        title="Zuständigkeit, Geld und der Streit mit dem Bund",
        question="Wer entscheidet und bezahlt, und warum wurde der Neubau 2026 erst zurückgestellt?",
        parts=(
            ChapterPart("Wer zuständig ist", (
                "Die Brücke steht im Eigentum und in der Unterhaltungslast der Wasserstraßen- "
                "und Schifffahrtsverwaltung des Bundes.[[bericht2013]] Der Rat entscheidet "
                "über sie nicht, weil es um eine Bundeswasserstraße geht; so sagte es 2019 "
                "der Vorsitzende des Verkehrsausschusses.[[wsa2019:11]] Die Stadt hat dem Amt "
                "2013 ihre Anforderungen an Denkmalpflege, Städtebau und Verkehr "
                "übergeben.[[rahmen]]"
            )),
            ChapterPart("Was die Stadt zahlt", (
                "An den Kosten muss sich die Stadt nur beteiligen, wenn sie mehr Verkehrsraum "
                "auf der Brücke verlangt.[[bericht2013]] Das tut sie mit breiteren Rad- und "
                "Fußwegen; im Haushalt 2023 standen dafür 410.000 €.[[haushalt2023:31]] Das Land wollte "
                "die Verbreiterung nach dem Stand von Dezember 2021 fördern.[[foerderung:4]] "
                "Für den Neubau selbst nannte das Amt 2018 eine Kostenschätzung im unteren "
                "zweistelligen Millionenbereich.[[entwurf:14]]"
            )),
            ChapterPart("2025: Resolution des Rats", (
                "Am 25.08.2025 forderte der Rat das Amt auf, Planung und Bau zu beschleunigen, "
                "mehrheitlich bei 1 Gegenstimme und 2 Enthaltungen.[[resolution2025]] Der "
                "Leiter des Amts antwortete, das Projekt habe weiter hohe Priorität, die "
                "Planungsunterlagen seien nahezu vollständig. Schwierigkeiten im Baugrund, die "
                "bei Bodenuntersuchungen aufgetaucht waren, seien lösbar und führten nicht "
                "zwangsläufig zu weiteren Verzögerungen.[[stand2025]]"
            )),
            ChapterPart("2026: zurückgestellt, dann freigegeben", (
                "Ende 2025 hatte das Amt einen Baubeginn 2026 zugesichert.[[druck]] Im April "
                "2026 wurde bekannt, dass sich die Ausschreibung ins zweite Halbjahr "
                "verschiebt, weil die Mittel des Bundes noch nicht freigegeben "
                "waren.[[bundesmittel]] Am 18.06.2026 teilte das Bundesverkehrsministerium "
                "der Stadt mit, der Neubau müsse zurückgestellt werden; Vorrang hätten "
                "Vorhaben mit vertraglicher Bindung und sicherheitsrelevante "
                "Anlagen.[[druck]] Der Rat beschloss am 29.06.2026 bei einer Gegenstimme, "
                "dass die Verwaltung eine Dienst- und Fachaufsichtsbeschwerde gegen das Amt "
                "einlegt, also eine Beschwerde bei dessen vorgesetzter Behörde, und der Oberbürgermeister mit den Abgeordneten aus Oldenburg auf den "
                "Bundesverkehrsminister einwirkt.[[rat2026]] Eine Vorfinanzierung durch die "
                "Stadt kommt nach dem Beschluss nur in Betracht, wenn der Bund vorher "
                "verbindlich zusagt, alle Kosten zu erstatten.[[druck]] Am 06.07.2026 "
                "beschloss das Bundeskabinett den Entwurf des Bundeshaushalts 2027, der "
                "Ersatzbauten an Bundeswasserstraßen aus dem Sondervermögen für "
                "Infrastruktur finanziert. Am 10.07.2026 gab das Bundesverkehrsministerium "
                "die Mittel frei, am selben Tag wurde die Ausschreibung "
                "veröffentlicht.[[freigabe]]"
            )),
            ChapterPart("Der Zeitplan", (
                "Im September 2025 hielt das Amt noch an einer Fertigstellung bis 2028 "
                "fest.[[stand2025]] Nach dem Stand vom Juli 2026 sollte der Auftrag bis Ende "
                "2026 vergeben werden; der Bau könnte im zweiten Quartal 2027 beginnen und "
                "soll 33 Monate dauern.[[freigabe]]"
            )),
        ),
        sources=(
            ChapterSource("bericht2013", "v:13/0322"),
            ChapterSource("wsa2019", ksinr=3120,
                          title="Bericht des Wasser- und Schifffahrtsamts zum Zustand der Brücke"),
            ChapterSource("rahmen", _M_RAHMEN),
            ChapterSource("haushalt2023", ksinr=3819, title="Haushalt 2023, Teilhaushalt Verkehr und Straßenbau"),
            ChapterSource("foerderung", ksinr=3698, title="Haushalt 2022, Fördermittel des Landes"),
            ChapterSource("entwurf", ksinr=2904, title="Planung zum Ersatz der Cäcilienbrücke"),
            _Q_DRUCK,
            ChapterSource("bundesmittel", url=_PM_BUNDESMITTEL, label="Stadt Oldenburg · 28.04.2026",
                          title="Stadt fordert zügige Freigabe der Bundesmittel für Cäcilienbrücke"),
            ChapterSource("rat2026", _M_RAT_2026),
            _Q_FREIGABE,
            _Q_2028,
            ChapterSource("resolution2025", "t:resolution zur beschleunigung des neubaus der cäcilienbrücke"),
        ),
    ),
    Chapter(
        key="verkehr",
        title="Behelfsbrücke, Abriss und Verkehr",
        question="Was gilt bis zum Neubau, und fahren danach wieder Autos über die Brücke?",
        parts=(
            ChapterPart("Sperrung und Abriss", (
                "Im April 2020 wurde die Brücke für den städtischen Verkehr "
                "stillgelegt.[[stand2025]] Anfang Mai 2020 begann ihr Abbau.[[freigabe]] Den "
                "Neubau an derselben Stelle erlaubt der Planfeststellungsbeschluss vom "
                "10.03.2023, die Genehmigung für ein solches Vorhaben.[[wsa2024:69]] Vor dem "
                "Abriss der Türme mussten Schadstoffe saniert werden, darunter Asbest und "
                "PCB; das Amt rechnete mit rund 12 Tonnen gefährlicher "
                "Abfälle.[[schadstoffe]] Die erste Ausschreibung für den Abriss der Türme "
                "brachte kein Angebot; im zweiten Anlauf ging der Auftrag an eine Firma aus "
                "Wildeshausen.[[wsa2024:70]] Der Rückbau der Türme war bis August 2025 "
                "abgeschlossen.[[freigabe]] Zwischen dem Ausheben des Überbaus und dem Abriss "
                "der Türme lagen fast fünf Jahre.[[stand2025]]"
            )),
            ChapterPart("Die Behelfsbrücke", (
                "Seit der Sperrung führt eine Behelfsbrücke den Fuß- und Radverkehr über den "
                "Kanal.[[stand2025]] Verpflichtet war das Amt dazu nach Angaben der "
                "Stadtverwaltung nicht.[[va2020:11]] Die Behelfsbrücke ist 7,50 Meter breit, "
                "ihre Rampen sind 3 Meter breit und haben 6 % Gefälle. Für einen gemeinsamen "
                "Geh- und Radweg in beiden Richtungen reicht das nach den Regeln nicht; die "
                "Verwaltung lehnte es 2020 deshalb ab, das Radfahren auf den Rampen "
                "freizugeben.[[regel2020]]"
            )),
            ChapterPart("Was die Brücke für den Verkehr bedeutet", (
                "Die Cäcilienbrücke ist eine von sechs Straßenquerungen über Hunte und "
                "Küstenkanal im Stadtgebiet.[[bericht2013]] Für den Radverkehr zwischen der "
                "Innenstadt und den östlichen und südlichen Stadtteilen ist sie die direkte "
                "Verbindung: Die beiden anderen Brücken liegen weiter entfernt oder haben "
                "Rampen mit Steigungen.[[papier:7]] Stadtbusse fuhren nicht über die alte "
                "Brücke, nur eine Regionalbuslinie und am Wochenende ein "
                "Nachtbus.[[bericht2013]]"
            )),
            ChapterPart("Autos auf der neuen Brücke", (
                "Ein Gutachten zum Mobilitätsplan 2030 empfahl, die Brücke später für den "
                "privaten Autoverkehr zu sperren. Der Rat nahm am 26.06.2023 einen "
                "Änderungsantrag an, nach dem diese Empfehlung keine Entscheidung nach sich "
                "zieht; das Thema soll im Teilkonzept Damm betrachtet werden.[[rat2023:28]] "
                "In der Sitzung sprachen sich Linke, CDU und AfD dafür aus, die Brücke wieder "
                "für Autos zu öffnen; die Grünen hielten eine Öffnung nur für Fuß- und "
                "Radverkehr, Busse und Rettungswagen für sinnvoll.[[rat2023:7]] Ein "
                "Änderungsantrag der Linken zum Mobilitätsplan wurde abgelehnt, bei vier "
                "Ja-Stimmen und zehn Enthaltungen.[[rat2023:26]] "
                "Die Planung für dieses Teilkonzept soll voraussichtlich 2027 beauftragt "
                "werden.[[rat2026b:5]]"
            )),
        ),
        sources=(
            _Q_2028,
            _Q_FREIGABE,
            ChapterSource("wsa2024", ksinr=4241,
                          title="Präsentation des Wasserstraßen- und Schifffahrtsamts, Anlage 5 zum Protokoll"),
            ChapterSource("va2020", ksinr=3410, title="Verkehrsregelung auf der Behelfsbrücke"),
            ChapterSource("regel2020", "v:20/0394"),
            ChapterSource("bericht2013", "v:13/0322"),
            ChapterSource("papier", _M_RAHMEN, document_id=_POSITIONSPAPIER,
                          title="Positionspapier der Stadt: Rahmenbedingungen zum Neubau"),
            ChapterSource("rat2023", ksinr=4089, title="Mobilitätsplan Oldenburg 2030, Beschluss"),
            ChapterSource("rat2026b", ksinr=4708, title="Einwohnerfragestunde"),
            ChapterSource("schadstoffe", "v:24/0252"),
        ),
    ),
)

THEMENAKTE = Themenakte(
    key=KEY,
    page_slug=KEY,
    title="Neubau der Cäcilienbrücke",
    description=(
        "Gesamtakte zur Cäcilienbrücke über den Küstenkanal: Zustand und Denkmalschutz der "
        "Hubbrücke von 1927, Erhaltungsdebatte, Entwurf des Ersatzneubaus, Sperrung und "
        "Behelfsbrücke, Abriss, Verzögerungen und Bundesmittel. Bauherr ist der Bund "
        "(Wasserstraßen- und Schifffahrtsamt Weser-Jade-Nordsee). Hart abgegrenzt gegen "
        "Cäcilienschule, Cäcilienplatz, Cäcilienstraße und andere Brücken."
    ),
    public_description=(
        "Neubau der Cäcilienbrücke über den Küstenkanal: Abriss der alten Hubbrücke, "
        "Behelfsbrücke, Entwurf, Bundesmittel und Zeitplan."
    ),
    public_lead="Eine neue Hubbrücke über den Küstenkanal, zwischen Damm und Bremer Straße.",
    public_summary=(
        "Die Cäcilienbrücke von 1927 verband die Innenstadt mit Osternburg. Seit April 2020 "
        "ist sie gesperrt, Überbau und Türme sind abgerissen. An derselben Stelle baut der "
        "Bund eine neue Brücke; bis dahin führt eine Behelfsbrücke den Fuß- und Radverkehr "
        "über den Kanal.",
    ),
    public_blocks=(
        TextBlock(
            "Was gebaut wird",
            "Wieder eine Hubbrücke am alten Standort: ein beweglicher Überbau zwischen vier "
            "Türmen. Sie lässt sich einen Meter höher heben als die alte. Wer zu Fuß "
            "unterwegs ist, kommt auch bei gehobener Brücke hinüber, über Treppen.",
            chapter="neubau",
        ),
        TextBlock(
            "Wer baut",
            "Die Brücke gehört dem Bund. Zuständig ist das Wasserstraßen- und "
            "Schifffahrtsamt Weser-Jade-Nordsee. Der Rat entscheidet über den Bau nicht; "
            "die Stadt hat ihre Anforderungen eingebracht und drängt auf Tempo.",
            chapter="bund",
        ),
        TextBlock(
            "Wer zahlt",
            "Den Neubau bezahlt der Bund. Die Stadt beteiligt sich nur an dem, was sie "
            "zusätzlich verlangt: an breiteren Rad- und Fußwegen auf der neuen Brücke.",
            chapter="bund",
        ),
        TextBlock(
            "Worüber gestritten wird",
            "Bis 2015 ging es darum, ob das Baudenkmal erhalten werden kann. Seit der "
            "Sperrung geht es um die Verzögerungen: Der Rat hat 2025 eine schnellere "
            "Planung gefordert und 2026 eine Dienst- und Fachaufsichtsbeschwerde gegen das "
            "zuständige Amt beschlossen. Offen ist, ob über die neue Brücke wieder Autos "
            "fahren.",
            chapter="verkehr",
        ),
    ),
    facts=(
        Fact("Ort", "Küstenkanal, im Straßenzug Damm–Bremer Straße", _M_RAHMEN,
             document_id=_POSITIONSPAPIER, page=7, source_label="Positionspapier der Stadt, Seite 7"),
        Fact("Zuständiges Amt", "Wasserstraßen- und Schifffahrtsamt Weser-Jade-Nordsee",
             source_url=_PM_2028, source_label="Stadt Oldenburg · 18.09.2025"),
        Fact("Bauart", "Hubbrücke mit vier Türmen", ksinr=2904, page=14),
        Fact("Alte Brücke", "1927 erbaut, seit April 2020 gesperrt",
             source_url=_PM_2028, source_label="Stadt Oldenburg · 18.09.2025"),
        Fact("Bis zum Neubau", "Behelfsbrücke für Fuß- und Radverkehr",
             source_url=_PM_2028, source_label="Stadt Oldenburg · 18.09.2025"),
        Fact("Bauzeit", "33 Monate",
             source_url=_PM_FREIGABE, source_label="Stadt Oldenburg · 10.07.2026"),
    ),
    chapters=_KAPITEL,
    chapters_checked="2026-12-20",
    key_figures=(
        # Position paper of the city (2013), page 7: "werktäglich bis zu
        # 15.000 Fahrräder" and "werktäglich mit ca. 9.000 Kraftfahrzeugen".
        KeyFigure(
            value="15.000", unit="Fahrräder am Werktag",
            label="fuhren höchstens über die alte Brücke, mehr als Autos",
            matter_key=_M_RAHMEN, kind="bars",
            source_note="Positionspapier der Stadt von 2013, Seite 7",
            document_id=_POSITIONSPAPIER, page=7,
            note="Angaben der Stadt aus dem Jahr 2013, vor der Sperrung.",
            parts=(
                FigurePart("Fahrräder, bis zu", 15000, "15.000"),
                FigurePart("Kraftfahrzeuge, rund", 9000, "9.000"),
            ),
        ),
        # Minutes of 16.04.2015, page 7: "Barwert von 13 Mio. Euro und für
        # die Erhaltidee von 17 Mio. Euro", over a cycle of 80 years.
        KeyFigure(
            value="13", unit="Mio. €",
            label="rechnete der Bund 2015 für den Neubau, weniger als für den Teilerhalt",
            matter_key="", kind="bars", ksinr=2331, page=7,
            note="Barwerte über 80 Jahre: Bau und Unterhalt, auf einen Betrag umgerechnet. "
                 "Kein Baupreis und kein heutiger Stand.",
            parts=(
                FigurePart("Neubau", 13, "13 Mio. €"),
                FigurePart("Teilerhalt", 17, "17 Mio. €"),
            ),
        ),
    ),
    phases=(
        Phase("Brücke gesperrt", date="2020-04-30", date_label="April 2020", source_url=_PM_2028),
        Phase("Planfeststellung", date="2023-03-31", date_label="März 2023", source_url=_PM_DRUCK),
        Phase("Türme abgerissen", date="2025-08-31", date_label="August 2025", source_url=_PM_FREIGABE),
        Phase("Bundesmittel frei, Ausschreibung", date="2026-07-10", source_url=_PM_FREIGABE,
              status="Ausschreibung seit Juli 2026"),
        Phase("Baubeginn", status="Baubeginn geplant für das 2. Quartal 2027",
              plan="geplant 2. Quartal 2027"),
        Phase("Fertigstellung", plan="nach 33 Monaten Bauzeit"),
    ),
    # The photo of the old bridge from the title page of the position paper,
    # then the design sketch of the new towers: the title slide of the federal
    # waterways office's presentation in the traffic committee on 18.11.2024
    # (attachment to those minutes), cut out between the slide's texts.
    images=(
        DossierImage(_POSITIONSPAPIER, 1,
                     "Foto: die alte Cäcilienbrücke mit ihren Klinkertürmen, Radfahrende auf der Fahrbahn",
                     clip=(0.317, 0.235, 0.886, 0.60)),
        DossierImage(_WSA_FOLIEN_2024, 68,
                     "Entwurfsskizze: die Türme der neuen Cäcilienbrücke mit Klinkerfassade, "
                     "verglaster Ecke und Treppensteg",
                     clip=(0.07, 0.155, 0.75, 0.665), light=True),
    ),
    # Two documents, so no single base file to link: the credit names both.
    image_credit="Foto: Stadt Oldenburg, 2013 · Skizze: PPL Architektur und Stadtplanung, 2018",
    debate=Debate(
        ksinr=4695, top="14.12", matter_key=_M_RAT_2026,
        positions=(
            DebatePosition(
                "FDP", "dafür",
                "Hat die Beschwerde beantragt: Sie sei das letzte Instrument der Kommunalpolitik, "
                "die Geduld in der Stadt sei erschöpft. Die Fraktion wirbt für ein einstimmiges Votum."),
            DebatePosition(
                "CDU", "dafür",
                "Ergänzt den Antrag: Die Verwaltung soll prüfen, ob die Stadt den Bau "
                "beschleunigen kann, ohne die Aufgabe des Bundes zu übernehmen. Vorfinanzieren "
                "dürfe sie nur, wenn der Bund vorher zusagt, die Kosten zu tragen."),
            DebatePosition(
                "SPD", "dafür",
                "Unterstützt beide Anträge: Der politische Druck müsse bleiben, die Brücke sei "
                "eine wichtige Verbindung."),
            DebatePosition(
                "Bündnis 90/Die Grünen", "dafür",
                "Stimmt beiden Anträgen zu, zweifelt aber an der Umsetzbarkeit. Die "
                "Verantwortung liege bei den Abgeordneten des Bundestags."),
            DebatePosition(
                "BSW", "dafür",
                "Stimmt zu und kritisiert, dass der Bund kein Geld für die Brücke habe, "
                "während der Militärhaushalt steige. Über eine Vorfinanzierung müsse noch "
                "einmal nachgedacht werden."),
            DebatePosition(
                "Für Oldenburg", "dafür",
                "Hält die Beschwerde für sinnvoll und stimmt auch dem Antrag der CDU zu, "
                "bezweifelt aber, dass die Stadt das Geld auslegen kann."),
            DebatePosition(
                "AfD", "",
                "Nennt die Brücke enorm wichtig, erwartet von Resolutionen und von diesem "
                "Beschluss aber nichts: Das Problem sei die Priorisierung der Bundesregierung."),
        ),
    ),
    beispielfragen=(
        "Wie ist der aktuelle Stand beim Neubau der Cäcilienbrücke?",
        "Wer bezahlt die neue Cäcilienbrücke, und was zahlt die Stadt?",
        "Dürfen nach dem Neubau wieder Autos über die Cäcilienbrücke fahren?",
    ),
    aliases=(
        "Cäcilienbrücke",
        "Neubau der Cäcilienbrücke",
        "Ersatzneubau Cäcilienbrücke",
        "Behelfsbrücke Cäcilienbrücke",
    ),
    default_subtopic="neubau",
    min_year=2009,
    subtopics=(
        Subtopic(
            key="bund",
            label="Verzögerungen, Bundesmittel, Resolutionen und Fachaufsichtsbeschwerde",
            short_label="Verzögerung und Bundesmittel",
            matter_patterns=(
                r"resolution\s+zur\s+beschleunigung",
                r"fachaufsichtsbeschwerde",
                r"freigabe\s+der\s+bundesmittel|erhöht\s+druck|keine\s+ausreden|weg\s+für\s+neubau",
            ),
            query_patterns=(
                r"verzöger|verzoeger|bundesmittel|bundesverkehrsminister|fachaufsicht|dienstaufsicht",
                r"wann|zeitplan|fertig|baubeginn|ausschreibung|vergabe|stand",
                r"kosten|bezahl|zahlt|finanz|geld|million|mio|euro",
            ),
        ),
        Subtopic(
            key="verkehr",
            label="Behelfsbrücke, Ampelschaltung und Verkehrsführung",
            short_label="Behelfsbrücke und Verkehr",
            matter_patterns=(
                r"ersatzbrücke\s+der\s+cäcilienbrücke|behelfsbrücke",
                r"ampelschaltung",
                r"^verkehrliche\s+rahmenbedingungen",
                r"rad-?\s*und\s+fußgängerbrücke\s+über\s+den\s+küstenkanal",
                r"sperrung",
            ),
            query_patterns=(
                r"behelfsbrücke|behelfsbruecke|ersatzbrücke|rampe|schieben|radfahr|fahrrad|fußgänger",
                r"auto|pkw|kfz|verkehr|sperrung|gesperrt|umleitung|bus",
            ),
        ),
        Subtopic(
            key="neubau",
            label="Zustand, Denkmalschutz, Entwurf, Abriss und Neubau",
            short_label="Abriss und Neubau",
            matter_patterns=(
                r"denkmal|rahmenbedingungen|wettbewerb|sachstand|abriss|ersatzbau|planung\s+zum\s+ersatz",
            ),
            query_patterns=(
                r"denkmal|erhalt|abriss|abgerissen|türme|tuerme|entwurf|hubbrücke|hubbruecke|aussehen",
                r"planfeststellung|wettbewerb|architekt",
            ),
        ),
    ),
    entity_slugs=("caecilienbruecke",),
    matter_title_patterns=(
        r"cäcilienbrücke",
        r"rad-?\s*und\s+fußgängerbrücke\s+über\s+den\s+küstenkanal",
    ),
    exclude_matter_patterns=(
        r"cäcilienschule|cäcilienplatz|cäcilienstra(?:ß|ss)e|cäcilienhof",
    ),
    key_matter_keys=(
        _M_RAHMEN,
        "v:13/0322",
        "v:24/0252",
        "t:resolution zur beschleunigung des neubaus der cäcilienbrücke",
        _M_RAT_2026,
    ),
    press_title_patterns=(r"cäcilienbrücke",),
    exclude_press_patterns=(
        r"cäcilienschule|cäcilienplatz",
        r"^am\s+(?:montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag)\b.*tagt\b",
    ),
    speech_mention_patterns=(r"cäcilienbrücke",),
    speech_sql_hints=("cäcilienbrücke",),
    query_positive_patterns=(
        r"cäcilienbrücke|caecilienbruecke|cäcilien-brücke",
    ),
    query_hint_patterns=(
        r"hubbrücke|hubbruecke|behelfsbrücke|behelfsbruecke|küstenkanal.{0,20}brücke",
    ),
    query_negative_patterns=(
        r"cäcilienschule|cäcilienplatz|cäcilienstra(?:ß|ss)e|amalienbrücke",
    ),
)
