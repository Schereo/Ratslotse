"""Curated dossier: Klävemann-Stiftung (content only).

The foundation that lets flats at low rents and is run by the city: its
statute, its housing stock, the new buildings in Nadorst and the dispute
about selling single houses. Klävemannstraße and the hall there are a
different matter and stay outside. Held against the documents on
20.12.2026, statement by statement.

Left out on purpose: the balance sheet total for 2025 (the balance sheet in
the annual accounts is a picture without a text layer), a total cost of the
first building phase (no document adds it up) and photos (the only ones sit
in an appraisal report whose reuse is reserved).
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

KEY = "klaevemann-stiftung"

#: The city's press release on the renewal at Stiller Weg (25.08.2026).
_PM_STILLER_WEG = (
    "https://www.oldenburg.de/metanavigation/presse/pressemitteilung/news/"
    "klaevemann-stiftung-quartierserneuerung-am-stillen-weg-macht-grosse-fortschritte.html"
)

_M_SATZUNG = "v:15/0362"       # statute, decided by the council on 28.09.2015
_M_ABSCHLUSS_2025 = "v:26/0492"
_M_SACHSTAND_2026 = "v:26/0700"
_M_PAUL_KLEE = "v:26/0645"
_M_KUHLENWEG = "v:20/0140"
_M_HAUSHALT_2027 = "v:26/0833"
_SATZUNGSTEXT = 149571         # attachment to 15/0362/1: the statute, 3 pages
_BERICHT_2025 = 310200         # attachment to 26/0492: annual accounts 2025, 67 pages
_HAUSHALT_2027 = 316454        # attachment to 26/0833: budget 2027 of the foundation
_NACHTRAG_2024 = 279642        # attachment to 24/0412: supplementary budget 2024

_Q_SATZUNG = ChapterSource("satzung", _M_SATZUNG)
_Q_SATZUNGSTEXT = ChapterSource("satzungstext", _M_SATZUNG, document_id=_SATZUNGSTEXT,
                                title="Satzung der Klävemann-Stiftung")
_Q_BERICHT_2012 = ChapterSource("bericht2012", "v:12/0671")
_Q_BERICHT_2025 = ChapterSource("bericht2025", _M_ABSCHLUSS_2025, document_id=_BERICHT_2025,
                                title="Jahresabschluss 2025 mit Rechenschaftsbericht")
_Q_SACHSTAND_2026 = ChapterSource("sachstand2026", _M_SACHSTAND_2026)
_Q_PAUL_KLEE = ChapterSource("paulklee", _M_PAUL_KLEE)
_Q_HAUSHALT_2027 = ChapterSource("haushalt2027", _M_HAUSHALT_2027, document_id=_HAUSHALT_2027,
                                 title="Haushaltsplan 2027 der Klävemann-Stiftung, Entwurf")
_Q_ENTWICKLUNG_2018 = ChapterSource("entwicklung2018", "v:18/0737")
_Q_PM = ChapterSource("pm2026", url=_PM_STILLER_WEG, label="Stadt Oldenburg · 25.08.2026",
                      title="Quartierserneuerung am Stillen Weg macht große Fortschritte")

# The documents carry no picture of the houses; these two are freely licensed
# photos from Wikimedia Commons (council/themenbilder/QUELLEN.md).
_BILD_DONNERSCHWEE = DossierImage(
    0, 0, "Doppelhäuser der Klävemann-Stiftung an der Donnerschweer Straße",
    file="klaevemann-donnerschweer-strasse",
    credit="Foto: JoachimKohler-HB, CC BY-SA 4.0, Ausschnitt",
    credit_url="https://commons.wikimedia.org/wiki/File:Donnerschweer_Str._146-148_in_Oldenburg_(2024).jpg",
    caption="Donnerschwee")
_BILD_SCHRAMPERWEG = DossierImage(
    0, 0, "Siedlungshäuser der Klävemann-Stiftung am Schramperweg",
    file="klaevemann-schramperweg",
    credit="Foto: Klaevemann, CC BY-SA 3.0, Ausschnitt",
    credit_url="https://commons.wikimedia.org/wiki/File:Stifth%C3%A4user_Schramperweg.JPG",
    caption="Schramperweg")

_KAPITEL = (
    Chapter(
        key="stiftung",
        title="Stiftung, Satzung und Aufsicht",
        question="Wem gehört die Stiftung, wofür ist sie da, und wer entscheidet über sie?",
        fact=("1871", "Testament von Carl Hermann Klävemann"),
        parts=(
            ChapterPart("Das Vermächtnis", (
                "Carl Hermann Klävemann bestimmte in seinem Testament vom 12. Juni 1871 "
                "50.000 Reichstaler für eine Stiftung, die kleine Wohnungen baut und unterhält; "
                "das Kerngrundstück liegt an der Donnerschweer Straße. Sein Bruder Dietrich "
                "Klävemann, gestorben 1889, vermachte der Stiftung 150.000 Mark und ein "
                "Grundstück an der heutigen Nadorster Straße.[[bericht2012]]"
            )),
            ChapterPart("Die neue Satzung", (
                "Im September 2012 stellte das niedersächsische Innenministerium fest, dass die "
                "Satzung von 1952, nach der 60 Jahre lang entschieden worden war, keine gültige "
                "Rechtsgrundlage ist; maßgeblich blieb das Statut von 1876.[[bericht2012]] Der "
                "Rat beschloss am 28. September 2015 eine neue Satzung, mit 26 Ja-Stimmen, 15 "
                "Gegenstimmen und 3 Enthaltungen.[[satzung]] Sie wurde am 9. Mai 2016 "
                "genehmigt.[[fragen2018]]"
            )),
            ChapterPart("Zweck und Mieten", (
                "Zweck der Stiftung ist die Unterstützung von Menschen mit geringem Einkommen, "
                "durch Wohnraum zu niedriger Miete. Die Mieten müssen so bemessen sein, dass "
                "die Stiftung wirtschaftlich auskommt und ihr Vermögen erhalten bleibt. "
                "Vorrangig sollen Menschen unterstützt werden, die ihren Bedarf aus eigenem "
                "Einkommen decken; einen Rechtsanspruch auf eine Wohnung gibt es "
                "nicht.[[satzungstext:2]] Das Einkommen lässt sich nach Auskunft der Verwaltung "
                "nur prüfen, wenn ein Mietvertrag neu geschlossen wird; eine Mieterhöhung wegen "
                "später gestiegenen Einkommens sieht das Mietrecht nicht vor.[[einkommen]]"
            )),
            ChapterPart("Wer verwaltet und wer die Aufsicht führt", (
                "Die Stiftung ist rechtlich selbstständig. Sie gehört nicht zum Vermögen der "
                "Stadt, wird aber von ihr verwaltet.[[antrag2015]] Zuständig sind nach dem "
                "Kommunalverfassungsgesetz Rat, Verwaltungsausschuss und "
                "Oberbürgermeister.[[satzung]] Was die Verwaltung die Stadt kostet, vor allem "
                "Personal, muss die Stiftung ersetzen.[[satzungstext:3]] "
                "Vermietung und Unterhaltung der Wohnungen übernimmt der Eigenbetrieb "
                "Gebäudewirtschaft und Hochbau. Das Finanzamt prüft die Gemeinnützigkeit, die "
                "Stiftungsaufsicht in Hannover den Erhalt des Vermögens.[[bericht2025:60]] "
                "Geschäfte zwischen Stadt und Stiftung brauchen die Zustimmung der "
                "Stiftungsaufsicht.[[satzungstext:3]] So liegt den Gremien im Dezember 2026 der "
                "Verkauf von 52 m² Verkehrsfläche am Schramperweg an die Stadt vor, für "
                "11.856 €; die Aufsicht hat am 30. September 2026 zugestimmt.[[flaechen]]"
            )),
            ChapterPart("Der Mieterbeirat", (
                "Der Rat hatte 2015 einen Beirat der Mieterinnen und Mieter in die Satzung "
                "geschrieben.[[satzung]] Die Stiftungsaufsicht strich den Paragrafen: Der "
                "Stifter habe die Verwaltung durch die Stadt vorgesehen, Wünsche nach einer "
                "Beteiligung der Mieter seien nicht erkennbar.[[anhoerung]] Der Rat beauftragte "
                "die Verwaltung daraufhin im Juni 2016, die Wahl eines Mieterbeirats außerhalb "
                "der Satzung zu organisieren; die Kosten trägt der städtische Haushalt, nicht "
                "die Stiftung.[[beirat]] An der Wahl im März 2017 nahmen 112 von 375 "
                "Wahlberechtigten teil, das sind 29,9 %.[[wahl]]"
            )),
        ),
        sources=(
            _Q_BERICHT_2012,
            _Q_SATZUNG,
            ChapterSource("fragen2018", "v:18/0827"),
            _Q_SATZUNGSTEXT,
            ChapterSource("einkommen", "v:15/0361"),
            ChapterSource("antrag2015", "v:15/0636",
                          title="Stellungnahme der Verwaltung zur Satzungsänderung"),
            _Q_BERICHT_2025,
            ChapterSource("flaechen", "v:26/0807"),
            ChapterSource("anhoerung", "v:16/0186"),
            ChapterSource("beirat", "v:16/0354"),
            ChapterSource("wahl", "v:17/0236"),
        ),
    ),
    Chapter(
        key="bestand",
        title="Wohnungen, Mieten und Denkmalschutz",
        question="Was besitzt die Stiftung, wie hoch sind die Mieten, und was steht unter Denkmalschutz?",
        image=_BILD_SCHRAMPERWEG,
        parts=(
            ChapterPart("Der Bestand", (
                "Die Häuser der Stiftung sind über fast das ganze Stadtgebiet verteilt, meist in "
                "größeren zusammenhängenden Quartieren. Es sind vor allem Einfamilien-, Doppel- "
                "und Reihenhäuser; nur 19 der 95 Gebäude sind Mehrfamilienhäuser."
                "[[bericht2025:60]] Im Schnitt ist eine Wohnung 68,64 m² groß.[[bericht2025:66]]"
            )),
            ChapterPart("Die Mieten", (
                "2012 lag die Miete im Schnitt unter 4,35 € je m², teils einschließlich "
                "Nebenkosten.[[bericht2012]] Auch im heutigen Durchschnitt stecken Nebenkosten: "
                "Rund ein Drittel der Mieten beruht auf alten Verträgen, die sie enthalten; die "
                "Nettokaltmiete liegt also darunter.[[bericht2025:66]] Der Rechenschaftsbericht "
                "2025 vergleicht mit Angebotsmieten eines Internetportals, etwa 11,35 € je m² "
                "für eine Wohnung mit 60 m², und folgert, dass die Stiftung weit unter den "
                "ortsüblichen Mieten liegt; ein repräsentativer Mietspiegel sind diese Werte "
                "nach dem Bericht nicht.[[bericht2025:67]] In den Neubauten am Stillen Weg 3, "
                "3a und 3b beträgt die Nettokaltmiete 6,40 € je m².[[sachstand2026]]"
            )),
            ChapterPart("Denkmalschutz", (
                "Etwa 35 % der Mietfläche stehen unter Denkmalschutz.[[bericht2025:60]] Die "
                "Siedlung am Schramperweg wurde im März 2019 als Baudenkmal "
                "eingetragen.[[schramperweg31]] Eine Erhaltungssatzung, mit der die Stadt das "
                "Bild eines Gebiets schützen kann, hatte die Verwaltung 2018 für das falsche "
                "Mittel gehalten.[[ensemble]] Die Siedlung "
                "Großer Kuhlenweg/Kuhlenkamp hielten Landesamt und Untere Denkmalschutzbehörde "
                "2013 nicht für schutzwürdig.[[bereisung]]"
            )),
            ChapterPart("Instandhaltung", (
                "Seit 2014 werden frei werdende Wohnungen vor der Neuvermietung umfangreicher "
                "renoviert oder saniert. Für die Bauunterhaltung stehen seit 2023 je Jahr "
                "463.650 € im Haushalt; mit jedem fertigen Neubau sollen diese Kosten "
                "sinken.[[haushalt2027:2]] Grundsätzlich will die Stiftung ihre Wohnungen und "
                "Häuser grundlegend sanieren, soweit das wirtschaftlich vertretbar "
                "ist.[[sachstand2026]]"
            )),
        ),
        sources=(
            _Q_BERICHT_2025,
            _Q_BERICHT_2012,
            _Q_SACHSTAND_2026,
            ChapterSource("schramperweg31", "v:21/0700"),
            ChapterSource("ensemble", "v:18/0111"),
            ChapterSource("bereisung", "v:19/0077"),
            _Q_HAUSHALT_2027,
        ),
    ),
    Chapter(
        key="neubau",
        title="Neubau in Nadorst und Finanzierung",
        question="Was baut die Stiftung am Stillen Weg, und wie bezahlt sie es?",
        fact=("62", "Wohnungen in den vier Neubauten des ersten Bauabschnitts"),
        parts=(
            ChapterPart("Der erste Anlauf", (
                "2011 plante die Stiftung 70 bis 80 neue Wohnungen im Quartier Nadorst, auch als "
                "Ersatz für viergeschossige Laubenganghäuser am Ende ihrer Nutzungsdauer. Nach "
                "Protesten "
                "einer Bürgerinitiative wurde das Projekt 2012 gestoppt, obwohl das zuständige "
                "Ministerium es für grundsätzlich zulässig erklärt hatte.[[entwicklung2018]]"
            )),
            ChapterPart("Das Konzept von 2017", (
                "Sechs baugleiche Häuser aus den Jahren 1964 bis 1967 mit zusammen 96 Wohnungen "
                "gelten als technisch abgängig, also am Ende ihrer Nutzungsdauer, und nicht "
                "mehr wirtschaftlich zu sanieren. Das "
                "Konzept sieht vor, sie nach und nach abzureißen und durch zwei- bis "
                "dreigeschossige Neubauten zu ersetzen; die Verwaltung rechnete 2017 mit rund "
                "12,7 Mio. €.[[konzept2017]] Für den Kauf eines Grundstücks bewilligte der Rat "
                "2018 außerplanmäßig 500.000 €.[[grundstueck]]"
            )),
            ChapterPart("Der erste Bauabschnitt", (
                "Seit März 2019 erneuert die Stiftung das Quartier. Im ersten Bauabschnitt "
                "ersetzen vier Neubauten mit 62 Wohnungen drei Altbauten mit 48 Wohnungen, die "
                "abgerissen wurden; das sind 14 Wohnungen mehr, auf 3.431 m² "
                "Wohnfläche.[[pm2026]] Das letzte Gebäude, Stiller Weg 3, 3a und 3b, ist seit "
                "Frühjahr 2026 im Bau: 16 Wohnungen auf rund 828 m², bezugsfertig "
                "voraussichtlich im Sommer 2027.[[sachstand2026]] Die Baukosten liegen "
                "voraussichtlich bei knapp 3,7 Mio. €.[[pm2026]]"
            )),
            ChapterPart("Der zweite Bauabschnitt", (
                "Danach sollen zunächst drei weitere Altbauten abgerissen werden. Erst dann "
                "wird weiter geplant; wie viele Wohnungen dort entstehen, steht noch nicht "
                "fest.[[sachstand2026]] Insgesamt sollen die sechs Häuser durch Neubauten mit "
                "mehr als 100 Wohnungen ersetzt werden.[[paulklee]]"
            )),
            ChapterPart("Kredite und Förderung", (
                "Die Neubauten werden mit Förderkrediten der NBank finanziert, die einen Teil "
                "der Schuld erlässt: 30 % der Darlehenssumme.[[bericht2025:63]] Dazu kommt "
                "Wohnungsbauförderung der Stadt, die nach Baufortschritt ausgezahlt "
                "wird.[[bericht2025:46]] Für den Neubau Stiller Weg 7 ging 2025 eine weitere "
                "Rate von knapp 300.000 € ein.[[bericht2025:64]] Für das Gebäude Stiller Weg 3, "
                "3a und 3b erhöhte der Rat 2024 mit einem Nachtragshaushalt den Betrag, bis zu "
                "dem die Stiftung Kredite aufnehmen darf, um 800.000 €. Baukosten und Technik waren teurer geworden, "
                "und ein Zuschussprogramm der KfW wie beim Neubau davor gab es "
                "nicht.[[nachtrag2024:5]] Die Schulden der Stiftung sanken 2025 von "
                "7.232.085 € auf 6.851.413 €.[[bericht2025:65]] Für 2027 sind keine neuen "
                "Kredite geplant: Durch Neubauten und Sanierungen sinken die liquiden Mittel, "
                "die Verwaltung will zunächst die finanzielle Lage betrachten.[[haushalt2027:2]]"
            )),
            ChapterPart("Das Vermögen", (
                "Das Vermögen der Stiftung besteht aus ihren Immobilien, die mit rund "
                "29,5 Mio. € in der Bilanz stehen.[[haushalt2027:2]] Ende 2025 finanzierte sie "
                "sich zu 76,9 % aus eigenen Mitteln. Weil die Neubauten über Kredite bezahlt "
                "werden, geht diese Eigenkapitalquote tendenziell zurück.[[bericht2025:66]]"
            )),
        ),
        sources=(
            _Q_ENTWICKLUNG_2018,
            ChapterSource("konzept2017", "v:17/0650"),
            ChapterSource("grundstueck", "v:18/0187"),
            _Q_PM,
            _Q_SACHSTAND_2026,
            _Q_PAUL_KLEE,
            _Q_BERICHT_2025,
            ChapterSource("nachtrag2024", "v:24/0412", document_id=_NACHTRAG_2024,
                          title="1. Nachtragshaushaltsplan 2024 der Klävemann-Stiftung"),
            _Q_HAUSHALT_2027,
        ),
    ),
    Chapter(
        key="streit",
        title="Verkäufe, Beteiligung und Öffentlichkeit",
        question="Warum verkauft die Stiftung Häuser, und worüber streitet der Rat?",
        fact=("Oktober 2026", "Bieterverfahren für die Paul-Klee-Straße 4"),
        parts=(
            ChapterPart("Warum verkauft wird", (
                "Die Satzung erlaubt den Verkauf einzelner Immobilien, wenn der Erlös wieder in "
                "den übrigen Bestand fließt.[[satzungstext:2]] Ein Gutachten zum Gebäudebestand "
                "hat empfohlen, einen Teil zu verkaufen, um Investitionen und Sanierungen zu "
                "bezahlen: Der hohe Anteil an Einfamilien-, Doppel- und Reihenhäusern mache "
                "Bewirtschaftung und Verwaltung teuer.[[paulklee]]"
            )),
            ChapterPart("Welche Häuser", (
                "Verkauft wird im Bieterverfahren gegen Höchstgebot. Der Finanzausschuss gab "
                "2019 das Haus Schramperweg 33 frei[[schramperweg33]] und stimmte im Dezember "
                "2019 einem Bieterverfahren für Unterstraße 134 A/136 A zu, bei 3 Gegenstimmen "
                "und 1 Enthaltung.[[unterstrasse]] Der Rat beschloss 2020 Bieterverfahren für "
                "Kuhlenkamp 67a und Großer Kuhlenweg 61; für das Areal sollte zugleich ein "
                "Bebauungsplan geprüft und vorbereitet werden.[[kuhlenweg]] Im "
                "Oktober 2026 folgte Paul-Klee-Straße 4: Die Sanierung würde rund 218.000 € "
                "kosten, davon etwa 80.000 € für die asbesthaltige Fassade und das "
                "Dach.[[paulklee]]"
            )),
            ChapterPart("Was die Fraktionen dazu sagen", (
                "Im Rat am 27. April 2020 sprachen sich die Grünen gegen eine schrittweise "
                "Veräußerung aus: Verkaufen könne man nur einmal. Stattdessen solle das "
                "Vermögen als Sicherheit dienen, das Mietniveau geprüft und Förderung "
                "ausgeschöpft werden. Die SPD hielt dagegen, der Verkauf bringe Eigenkapital "
                "für dringend nötige Sanierungen. Die Gruppe DIE LINKE./Piratenpartei verlangte "
                "vorher einen Bebauungsplan und eine Gestaltungssatzung.[[rat2020:8]] Von einem "
                "Ausverkauf könne keine Rede sein, so die SPD.[[rat2020:9]] 2018 hatte sie "
                "erklärt, keine Gebäude zu verkaufen, in denen noch Mieter leben.[[rat2018:10]]"
            )),
            ChapterPart("Die Satzungsdebatte 2015", (
                "Die Gruppe DIE LINKE./Piratenpartei wollte ein Kuratorium, ein Gremium, das "
                "den Mieterinnen und Mietern Mitbestimmung gibt.[[rat2015:12]] Auch die Grünen "
                "beantragten ein Kuratorium.[[rat2015:13]] Die Linke hielt es zudem für "
                "rechtswidrig, vorrangig Menschen mit eigenem Einkommen zu "
                "berücksichtigen.[[rat2015:14]] Beide Anträge lehnte der Rat ab.[[rat2015:17, rat2015:18]] "
                "Angenommen wurde der Antrag der SPD für einen Beirat der Mieterinnen und "
                "Mieter, mit 27 Ja-Stimmen bei 17 Enthaltungen.[[rat2015:19]]"
            )),
            ChapterPart("Öffentlich oder nichtöffentlich", (
                "Nach einem Prüfauftrag stellte die Verwaltung 2018 fest: Angelegenheiten der "
                "Stiftung können grundsätzlich öffentlich behandelt werden. Ausgenommen sind "
                "etwa Mieterdaten und Fälle, in denen wirtschaftliche Interessen der Stiftung "
                "zu schützen sind.[[oeffentlich]] Im selben Jahr hielt sie fest, dass es nicht "
                "zum Stiftungszweck gehört, mit Krediten möglichst viele Wohnungen zu "
                "schaffen.[[entwicklung2018]]"
            )),
        ),
        sources=(
            _Q_SATZUNGSTEXT,
            _Q_PAUL_KLEE,
            ChapterSource("schramperweg33", "v:19/0048"),
            ChapterSource("unterstrasse", "v:19/0931"),
            ChapterSource("kuhlenweg", _M_KUHLENWEG),
            ChapterSource("rat2020", ksinr=3464, title="Debatte zum Verkauf am Großen Kuhlenweg"),
            ChapterSource("rat2018", ksinr=2919, title="Debatte zur Entwicklung der Stiftung"),
            ChapterSource("rat2015", ksinr=2275, title="Debatte zur neuen Satzung"),
            ChapterSource("oeffentlich", "v:18/0736"),
            _Q_ENTWICKLUNG_2018,
        ),
    ),
)

THEMENAKTE = Themenakte(
    key=KEY,
    page_slug=KEY,
    title="Klävemann-Stiftung",
    description=(
        "Die Klävemann-Stiftung, eine von der Stadt Oldenburg verwaltete rechtlich selbstständige "
        "Stiftung mit Wohnungen zu niedrigen Mieten: Satzung und Stiftungsaufsicht, Mieterbeirat, "
        "Wohnungsbestand und Mieten, Denkmalschutz der Siedlungen, Neubauten im Quartier Nadorst "
        "(Stiller Weg, von-Halem-Straße, Deelweg), Verkäufe einzelner Häuser, Haushaltspläne und "
        "Jahresabschlüsse. Nicht dazu gehören die Klävemannstraße und die Halle dort."
    ),
    public_description=(
        "Klävemann-Stiftung: Wohnungen zu niedrigen Mieten, Neubau in Nadorst, Verkäufe einzelner "
        "Häuser und die Finanzen der Stiftung."
    ),
    public_lead=(
        "Eine Stiftung von 1871, die in Oldenburg Wohnungen zu niedrigen Mieten vermietet. "
        "Verwaltet wird sie von der Stadt."
    ),
    images=(_BILD_DONNERSCHWEE, _BILD_SCHRAMPERWEG),
    public_summary=(
        "Die Klävemann-Stiftung vermietet Wohnungen an Menschen mit geringem Einkommen. Sie ist "
        "rechtlich selbstständig und gehört nicht der Stadt, wird aber von Rat und Verwaltung "
        "geführt. Seit 2019 ersetzt sie in Nadorst nach und nach sechs Wohnhäuser aus den "
        "1960er-Jahren durch Neubauten.",
    ),
    public_blocks=(
        TextBlock(
            "Was die Stiftung besitzt",
            "Häuser in fast allen Teilen der Stadt, vor allem Einfamilien-, Doppel- und "
            "Reihenhäuser, dazu einige Mehrfamilienhäuser. Größere Quartiere liegen in Nadorst, "
            "in Donnerschwee, am Großen Kuhlenweg und am Schramperweg. Ein gutes Drittel der "
            "Mietfläche steht unter Denkmalschutz.",
            chapter="bestand",
        ),
        TextBlock(
            "Wer entscheidet",
            "Der Rat beschließt Satzung, Haushaltsplan und Jahresabschluss. Vermietung und "
            "Unterhaltung übernimmt der Eigenbetrieb Gebäudewirtschaft und Hochbau. Die "
            "Stiftungsaufsicht des Landes wacht über das Vermögen; ein gewählter Mieterbeirat "
            "vertritt die Mieterinnen und Mieter.",
            chapter="stiftung",
        ),
        TextBlock(
            "Was gebaut wird",
            "Am Stillen Weg entstehen im ersten Bauabschnitt vier Neubauten anstelle von drei "
            "Altbauten; der letzte ist im Bau. Danach folgen drei weitere Altbauten. Bezahlt "
            "wird mit Förderkrediten, Wohnungsbauförderung der Stadt und eigenem Geld, auch aus "
            "dem Verkauf einzelner Häuser.",
            chapter="neubau",
        ),
        TextBlock(
            "Worüber gestritten wird",
            "Über den Verkauf einzelner sanierungsbedürftiger Häuser: Die einen sehen darin das "
            "nötige Eigenkapital für Neubau und Sanierung, die anderen wollen den Bestand "
            "erhalten und stärker über Kredite und Förderung finanzieren. Dazu kommen die "
            "Mitsprache der Mieter und die Frage, was öffentlich beraten wird.",
            chapter="streit",
        ),
    ),
    facts=(
        Fact("Rechtsform", "rechtlich selbstständige Stiftung des Privatrechts", _M_SATZUNG,
             document_id=_SATZUNGSTEXT, page=1, source_label="Satzung, Seite 1"),
        Fact("Gegründet", "Testament von Carl Hermann Klävemann, 12. Juni 1871", _M_SATZUNG,
             document_id=_SATZUNGSTEXT, page=1, source_label="Satzung, Seite 1"),
        Fact("Verwaltung", "Stadt Oldenburg; Vermietung durch den Eigenbetrieb "
                           "Gebäudewirtschaft und Hochbau", _M_ABSCHLUSS_2025,
             document_id=_BERICHT_2025, page=60, source_label="Rechenschaftsbericht 2025, Seite 60"),
        Fact("Aufsicht", "Stiftungsaufsicht des Landes Niedersachsen", _M_SATZUNG,
             document_id=_SATZUNGSTEXT, page=3, source_label="Satzung, Seite 3"),
        Fact("Gebäude", "95, davon 19 Mehrfamilienhäuser", _M_ABSCHLUSS_2025,
             document_id=_BERICHT_2025, page=60, source_label="Rechenschaftsbericht 2025, Seite 60"),
        Fact("Mieterbeirat", "seit 2017, von den Mieterinnen und Mietern gewählt", "v:17/0236"),
    ),
    chapters=_KAPITEL,
    chapters_checked="2026-12-20",
    key_figures=(
        # 310200, p. 65: "Anzahl Wohneinheiten 327 295 306 306 … kleiner als
        # 50 m² 63 63 69 69 zwischen 50 bis 70 m² 143 110 115 115 größer als
        # 70 m² 121 122 122 122"; p. 66: "Die 306 Wohneinheiten haben
        # insgesamt eine Wohnfläche von 21.003 m²".
        KeyFigure(
            value="306", unit="Wohnungen",
            label="gehören der Stiftung, die meisten mit mehr als 50\u00a0m²",
            matter_key=_M_ABSCHLUSS_2025, kind="shares",
            source_note="Rechenschaftsbericht 2025, Seite 65", document_id=_BERICHT_2025, page=65,
            note="Stand Ende 2025, zusammen 21.003 m² Wohnfläche.",
            parts=(
                FigurePart("kleiner als 50 m²", 69, "69"),
                FigurePart("50 bis 70 m²", 115, "115"),
                FigurePart("größer als 70 m²", 122, "122"),
            ),
        ),
        # Same page: "Durchschnittliche Miete 4,80 Euro/m² 5,32 Euro/m² 5,19
        # Euro/m² 5,29 Euro/m²" for 2022 to 2025.
        KeyFigure(
            value="5,29", unit="€ je m²",
            label="betrug die durchschnittliche Miete 2025",
            matter_key=_M_ABSCHLUSS_2025, kind="bars",
            source_note="Rechenschaftsbericht 2025, Seiten 65 und 66",
            document_id=_BERICHT_2025, page=65,
            note="Rund ein Drittel der Mieten enthält Nebenkosten, weil alte Verträge sie "
                 "einschließen. Die Nettokaltmiete liegt darunter.",
            parts=(
                FigurePart("2022", 4.80, "4,80 €"),
                FigurePart("2023", 5.32, "5,32 €"),
                FigurePart("2024", 5.19, "5,19 €"),
                FigurePart("2025", 5.29, "5,29 €"),
            ),
        ),
        # 26/0492: "Jahresüberschuss von 699.865,89 Euro … ordentlichen
        # Ergebnis von 268.926,90 Euro und einem außerordentlichen Ergebnis
        # von 430.938,99 Euro"; 310200, p. 63: the extraordinary income is the
        # NBank's repayment waiver, the surplus goes to the reserves.
        KeyFigure(
            value="699.866", unit="€",
            label="Überschuss 2025, der größere Teil aus einem erlassenen Förderkredit",
            matter_key=_M_ABSCHLUSS_2025, kind="shares",
            source_note="Rechenschaftsbericht 2025, Seite 63", document_id=_BERICHT_2025, page=63,
            note="Das außerordentliche Ergebnis ist ein Tilgungsnachlass der NBank. Der "
                 "Überschuss bleibt in der Stiftung und geht in ihre Rücklagen.",
            parts=(
                FigurePart("ordentliches Ergebnis", 268926.90, "268.927 €",
                           matter_key=_M_ABSCHLUSS_2025),
                FigurePart("außerordentliches Ergebnis", 430938.99, "430.939 €"),
            ),
        ),
    ),
    phases=(
        Phase("Neue Satzung beschlossen", _M_SATZUNG),
        Phase("Erneuerung in Nadorst begonnen", date="2019-03-01", date_label="März 2019",
              source_url=_PM_STILLER_WEG),
        Phase("Nachtragshaushalt für den vierten Neubau", "v:24/0412"),
        Phase("Baubeginn Stiller Weg 3, 3a und 3b", date="2026-04-01", date_label="Frühjahr 2026",
              source_url=_PM_STILLER_WEG, status="Vierter Neubau am Stillen Weg im Bau"),
        Phase("Erster Bauabschnitt bezugsfertig", plan="voraussichtlich Sommer 2027"),
        Phase("Zweiter Bauabschnitt: Abriss von drei Altbauten", plan="nach dem ersten Bauabschnitt"),
    ),
    debate=Debate(
        ksinr=3464, top="6.2", matter_key=_M_KUHLENWEG,
        positions=(
            DebatePosition(
                "SPD", "dafür",
                "Stimmt zu: Der Verkauf der beiden maroden Häuser bringe Eigenkapital für "
                "dringend nötige Sanierungen; aus eigenen Mitteln könne die Stiftung sie nicht "
                "sanieren. Von einem Ausverkauf könne keine Rede sein."),
            DebatePosition(
                "CDU", "dafür",
                "Stimmt zu: Die Vorlage sei der folgerichtige Schritt der vereinbarten "
                "Strategie und des Sanierungskonzepts für die Stiftung."),
            DebatePosition(
                "Bündnis 90/Die Grünen", "dagegen",
                "Lehnt ab: Verkaufen könne man nur einmal, das komme erst nach allen anderen "
                "Wegen in Betracht. Das Vermögen solle als Sicherheit dienen, das Mietniveau "
                "geprüft und Förderung genutzt werden; das Areal solle ganz in der Stiftung "
                "bleiben."),
            DebatePosition(
                "Gruppe DIE LINKE./Piratenpartei", "",
                "Verlangt vor einem Verkauf einen Bebauungsplan und eine Gestaltungssatzung, "
                "die den Charakter der Siedlung sichern."),
            DebatePosition(
                "Verwaltung", "",
                "Schließt sich der SPD an: Ein Bebauungsplan könne als Satzung nicht "
                "Bestandteil eines Kaufvertrags sein."),
        ),
    ),
    beispielfragen=(
        "Wie viele Wohnungen hat die Klävemann-Stiftung, und wie hoch sind die Mieten?",
        "Wie ist der Stand beim Neubau am Stillen Weg?",
        "Warum verkauft die Klävemann-Stiftung einzelne Häuser?",
    ),
    beispielfragen_kurz=(
        "Wie hoch sind die Mieten?",
        "Wie steht es um den Neubau am Stillen Weg?",
        "Warum werden Häuser verkauft?",
    ),
    frage_zu="zur Stiftung",
    aliases=(
        "Klävemann-Stiftung",
        "Klävemannstiftung",
        "Klävemann Stiftung",
        "Klävemann-Siedlung",
    ),
    default_subtopic="stiftung",
    min_year=2012,
    subtopics=(
        Subtopic(
            key="neubau",
            label="Neubau im Quartier Nadorst (Stiller Weg, von-Halem-Straße, Deelweg)",
            short_label="Neubau Nadorst",
            matter_patterns=(
                r"stiller\s+weg|von-halem|deelweg",
                r"investitionsma(?:ß|ss)nahmen|nachtragshaushalt",
                r"preiswerte\s+wohnungen",
            ),
            query_patterns=(
                r"neubau|gebaut|baut|bauabschnitt|abriss|abgerissen|fertig|bezug",
                r"stiller\s+weg|nadorst|von-halem|deelweg",
            ),
        ),
        Subtopic(
            key="verkauf",
            label="Verkäufe einzelner Häuser und Denkmalschutz der Siedlungen",
            short_label="Verkäufe und Denkmalschutz",
            matter_patterns=(
                r"bieterverfahren|verkauf|veräußerung|grundstücksan",
                r"schramperweg|kuhlenweg|kuhlenkamp|unterstra(?:ß|ss)e|paul-klee",
                r"ensembleschutz",
            ),
            query_patterns=(
                r"verkauf|verkäuf|verkauft|veräußer|bieterverfahren|höchstgebot",
                r"denkmal|ensemble|schramperweg|kuhlenweg|kuhlenkamp|paul-klee",
            ),
        ),
        Subtopic(
            key="finanzen",
            label="Haushaltspläne, Jahresabschlüsse und Vermögen",
            short_label="Finanzen",
            matter_patterns=(
                r"jahresabschluss|haushaltsplan|eröffnungsbilanz|rechtsfähige\s+stiftungen",
                r"umschuldung|bewilligung|entwicklung\s+des\s+vermögens",
            ),
            query_patterns=(
                r"jahresabschluss|haushalt|überschuss|schulden|kredit|vermögen|rücklage|bilanz",
                r"miete|mieten|kosten|geld|euro|million|mio",
            ),
            is_routine=True,
        ),
        Subtopic(
            key="stiftung",
            label="Satzung, Stiftungszweck, Aufsicht und Mieterbeirat",
            short_label="Satzung und Mieterbeirat",
            matter_patterns=(
                r"satzung|mieterbeirat|einkommensobergrenzen",
                r"öffentliche\s+behandlung|nachhaltige\s+entwicklung|weiterentwicklung",
            ),
            query_patterns=(
                r"satzung|stiftungszweck|stifter|aufsicht|mieterbeirat|beirat|kuratorium",
                r"wem\s+gehört|wer\s+entscheidet|rechtsform|gegründet",
            ),
        ),
    ),
    entity_slugs=("klaevemann-stiftung",),
    exclude_entity_slugs=("klaevemannstrasse",),
    matter_title_patterns=(
        r"klävemann[\s-]*stiftung",
        r"klävemann[\s-]*siedlung",
    ),
    exclude_matter_patterns=(
        r"klävemannstra(?:ß|ss)e",
        r"klävemannhalle",
    ),
    key_matter_keys=(
        "v:12/0671",
        _M_SATZUNG,
        "v:16/0354",
        "v:17/0650",
        _M_KUHLENWEG,
        "v:24/0412",
        _M_ABSCHLUSS_2025,
        _M_PAUL_KLEE,
        _M_SACHSTAND_2026,
    ),
    stations=(
        (_M_SATZUNG, "Neue Satzung"),
        ("v:16/0354", "Mieterbeirat soll gewählt werden"),
        ("v:17/0650", "Bericht zum Neubau in Nadorst"),
        (_M_KUHLENWEG, "Zwei Häuser im Quartier Kuhlenweg zum Verkauf"),
        ("v:24/0412", "Nachtragshaushalt für den vierten Neubau"),
        (_M_SACHSTAND_2026, "Bericht zu preiswerten Wohnungen"),
        (_M_PAUL_KLEE, "Paul-Klee-Straße 4 zum Verkauf"),
    ),
    include_matter_keys={
        _M_HAUSHALT_2027: ManualOverride(
            subtopic="finanzen",
            reason="Haushaltsplan 2027 der Klävemann-Stiftung im Bericht zu den rechtsfähigen "
                   "Stiftungen; der Titel nennt sie nicht.",
        ),
    },
    press_title_patterns=(r"klävemann[\s-]*stiftung",),
    speech_mention_patterns=(r"klävemann[\s-]*stiftung",),
    speech_sql_hints=("klävemann",),
    query_positive_patterns=(
        r"klävemann[\s-]*stiftung|klaevemann[\s-]*stiftung",
        r"klävemann[\s-]*siedlung",
    ),
    query_hint_patterns=(
        r"stiller\s+weg|mieterbeirat|schramperweg",
    ),
    query_negative_patterns=(
        r"klävemannstra(?:ß|ss)e|klävemannhalle",
    ),
)
