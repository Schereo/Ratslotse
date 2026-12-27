"""Curated dossier: Klävemann-Stiftung (content only).

The foundation that lets flats at low rents and is run by the city: its
statute, its housing stock, the new buildings in Nadorst and the dispute
about selling single houses. Klävemannstraße and the hall there are a
different different matter and stay outside. Held against the documents on
21.12.2026, statement by statement.

Left out on purpose: the balance sheet total for 2025 (the balance sheet in
the annual accounts is a picture without a text layer), a total cost of the
first building phase (no document adds it up), whether the tenants' council
was elected again after 2017 (nothing found) and photos from the documents
(the only ones sit in an appraisal report whose reuse is reserved).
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
_M_ENTWURF_2027 = "v:26/0835"
_SATZUNGSTEXT = 149571         # attachment to 15/0362/1: the statute, 3 pages
_BERICHT_2025 = 310200         # attachment to 26/0492: annual accounts 2025, 67 pages
_ABSCHLUSS_2011 = 173823       # attachment to 17/0317: annual accounts 2011, partly a scan
_ABSCHLUSS_2017 = 216697       # attachment to 20/0301: annual accounts 2017, partly a scan
_DENKMAL_2018 = 199002         # attachment to 19/0077: why the houses are listed, a scan
_HAUSHALT_2027 = 316454        # attachment to 26/0833: budget 2027 of the foundation
_ENTWURF_2027 = 316678         # attachment to 26/0835: preliminary report and budget of the foundation
_NACHTRAG_2024 = 279642        # attachment to 24/0412: supplementary budget 2024

_Q_SATZUNG = ChapterSource("satzung", _M_SATZUNG)
_Q_SATZUNGSTEXT = ChapterSource("satzungstext", _M_SATZUNG, document_id=_SATZUNGSTEXT,
                                title="Satzung der Klävemann-Stiftung")
_Q_BERICHT_2012 = ChapterSource("bericht2012", "v:12/0671")
_Q_BERICHT_2025 = ChapterSource("bericht2025", _M_ABSCHLUSS_2025, document_id=_BERICHT_2025,
                                title="Jahresabschluss 2025 mit Rechenschaftsbericht")
_Q_ABSCHLUSS_2011 = ChapterSource("abschluss2011", "v:17/0317", document_id=_ABSCHLUSS_2011,
                                  title="Jahresabschluss 2011 der Klävemann-Stiftung")
_Q_ABSCHLUSS_2017 = ChapterSource("abschluss2017", "v:20/0301", document_id=_ABSCHLUSS_2017,
                                  title="Jahresabschluss 2017 der Klävemann-Stiftung")
_Q_SACHSTAND_2026 = ChapterSource("sachstand2026", _M_SACHSTAND_2026)
_Q_PAUL_KLEE = ChapterSource("paulklee", _M_PAUL_KLEE)
_Q_HAUSHALT_2027 = ChapterSource("haushalt2027", _M_HAUSHALT_2027, document_id=_HAUSHALT_2027,
                                 title="Haushaltsplan 2027 der Klävemann-Stiftung, Entwurf")
_Q_ENTWURF_2027 = ChapterSource("entwurf2027", _M_ENTWURF_2027, document_id=_ENTWURF_2027,
                                title="Haushaltsentwurf 2027 der Stadt, rechtsfähige Stiftungen")
_Q_ENTWICKLUNG_2018 = ChapterSource("entwicklung2018", "v:18/0737")
_Q_PM = ChapterSource("pm2026", url=_PM_STILLER_WEG, label="Stadt Oldenburg · 25.08.2026",
                      title="Quartierserneuerung am Stillen Weg macht große Fortschritte")

_Q_RAT_2015 = ChapterSource("rat2015", ksinr=2275, title="Debatte zur neuen Satzung")
_Q_AUSSCHUSS_2019 = ChapterSource("ausschuss2019", ksinr=3224,
                                  title="Antworten der Verwaltung zum Sanierungsstau")
_Q_AUSSCHUSS_2026 = ChapterSource("ausschuss2026", ksinr=4640,
                                  title="Bericht zu preiswerten Wohnungen")

# The documents carry no picture of the houses; these are freely licensed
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
_COMMONS = "https://commons.wikimedia.org/wiki/File:"
_BILD_STIFTER = DossierImage(
    0, 0, "Carl Hermann Klävemann, Stifter der Klävemann-Stiftung",
    file="klaevemann-stifter", credit="Bild: Klaevemann, CC BY 3.0, Ausschnitt",
    credit_url=_COMMONS + "Karl_Hermann_Kl%C3%A4vemann.JPG", caption="Carl Hermann Klävemann")
_BILD_BOGENSTRASSE = DossierImage(
    0, 0, "Haus der Klävemann-Stiftung an der Bogenstraße",
    file="klaevemann-bogenstrasse", credit="Foto: Klaevemann, CC BY-SA 3.0, Ausschnitt",
    credit_url=_COMMONS + "Kl%C3%A4vemann-_Haus_Bogenstra%C3%9Fe.JPG", caption="Bogenstraße")
_BILD_KUHLENWEG = DossierImage(
    0, 0, "Haus der Klävemann-Stiftung am Großen Kuhlenweg, Gartenseite",
    file="klaevemann-kuhlenweg", credit="Foto: Klaevemann, CC BY-SA 3.0, Ausschnitt",
    credit_url=_COMMONS + "Kl%C3%A4vemann_Haus_Gro%C3%9Fer_Kuhlenweg_Kuhlenkamp.JPG",
    caption="Großer Kuhlenweg")
_BILD_KERN = DossierImage(
    0, 0, "Stiftungshäuser an der Donnerschweer Straße, auf dem ersten Grundstück der Stiftung",
    file="klaevemann-donnerschweer-126",
    credit="Foto: JoachimKohler-HB, CC BY-SA 4.0, Ausschnitt",
    credit_url=_COMMONS + "Donnerschweer_Str._126-128_in_Oldenburg_(2024).jpg",
    caption="Donnerschweer Straße")
_BILD_BLUMENHOF = DossierImage(
    0, 0, "Mehrfamilienhaus der Klävemann-Stiftung am Blumenhof",
    file="klaevemann-blumenhof", credit="Foto: Klaevemann, CC BY-SA 3.0, Ausschnitt",
    credit_url=_COMMONS + "Stiftshaus_Blumenhof.JPG", caption="Blumenhof")

_KAPITEL = (
    Chapter(
        key="stiftung",
        title="Stiftung und Satzung",
        question="Woher kommt die Stiftung, und wofür ist sie da?",
        image=_BILD_KERN,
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
                "Gegenstimmen und 3 Enthaltungen.[[satzung]] Abgelehnt wurden dabei Anträge, den "
                "Denkmalschutz in die Satzung zu schreiben und neue Häuser auf höchstens vier "
                "Wohnungen zu begrenzen.[[rat2015:15, rat2015:16]] Die Stiftungsaufsicht "
                "genehmigte die Satzung am 9. Mai 2016.[[fragen2018]]"
            )),
            ChapterPart("Zweck und Vergabe", (
                "Zweck der Stiftung ist die Unterstützung von Menschen mit geringem Einkommen, "
                "durch Wohnraum zu niedriger Miete. Vorrangig sollen Menschen unterstützt "
                "werden, die ihren Bedarf aus eigenem Einkommen decken; einen Rechtsanspruch auf "
                "eine Wohnung gibt es nicht.[[satzungstext:2]] Wer zu viel für einen "
                "Wohnberechtigungsschein verdiente, bekam nach Auskunft der Verwaltung von 2015 "
                "keine Wohnung.[[ausschuss2015:6]] Geprüft werden kann das Einkommen nur beim "
                "Abschluss eines Mietvertrags; eine Mieterhöhung wegen später gestiegenen "
                "Einkommens sieht das Mietrecht nicht vor.[[einkommen]]"
            )),
        ),
        sources=(
            _Q_BERICHT_2012,
            _Q_SATZUNG,
            _Q_RAT_2015,
            ChapterSource("fragen2018", "v:18/0827"),
            _Q_SATZUNGSTEXT,
            ChapterSource("ausschuss2015", ksinr=2323, title="Einkommensgrenzen bei der Vergabe"),
            ChapterSource("einkommen", "v:15/0361"),
        ),
    ),
    Chapter(
        key="bestand",
        title="Häuser und Denkmalschutz",
        question="Was besitzt die Stiftung, und was davon steht unter Denkmalschutz?",
        image=_BILD_BOGENSTRASSE,
        parts=(
            ChapterPart("Der Bestand", (
                "Die Häuser der Stiftung sind über fast das ganze Stadtgebiet verteilt, meist in "
                "größeren zusammenhängenden Quartieren. Es sind vor allem Einfamilien-, Doppel- "
                "und Reihenhäuser; nur 19 der 95 Gebäude sind Mehrfamilienhäuser."
                "[[bericht2025:60]] Im Schnitt ist eine Wohnung 68,64 m² groß.[[bericht2025:66]] "
                "2011 hatte die Stiftung 316 Wohnungen, zehn mehr als Ende 2025.[[abschluss2011:91]]"
            )),
            ChapterPart("Denkmalschutz", (
                "Etwa 35 % der Mietfläche stehen unter Denkmalschutz.[[bericht2025:60]] Seit März "
                "2019 gehören dazu Einfamilienhäuser am Schramperweg, elf besitzt die Stiftung dort "
                "noch 2021.[[schramperweg31]] Sie sind nach Ansicht des Landesamts die einzige "
                "weitgehend unveränderte Sozialsiedlung mit Einfamilienhäusern der 1930er Jahre "
                "in Oldenburg.[[denkmal2018:5]] Eine Erhaltungssatzung, mit der die Stadt das "
                "Bild eines Gebiets schützen kann, hatte die Verwaltung 2018 für das falsche "
                "Mittel gehalten.[[ensemble]] Die Siedlung Großer Kuhlenweg/Kuhlenkamp hielten "
                "Landesamt und Untere Denkmalschutzbehörde 2013 nicht für "
                "schutzwürdig.[[bereisung]]"
            )),
        ),
        sources=(
            _Q_BERICHT_2025,
            _Q_ABSCHLUSS_2011,
            ChapterSource("schramperweg31", "v:21/0700"),
            ChapterSource("denkmal2018", "v:19/0077", document_id=_DENKMAL_2018,
                          title="Stellungnahme des Landesamts für Denkmalpflege zum Schramperweg"),
            ChapterSource("ensemble", "v:18/0111"),
            ChapterSource("bereisung", "v:19/0077"),
        ),
    ),
    Chapter(
        key="mieten",
        title="Mieten",
        question="Wie hoch sind die Mieten, und warum sind sie so niedrig?",
        image=_BILD_BLUMENHOF,
        parts=(
            ChapterPart("Warum die Mieten niedrig sind", (
                "Nach dem Statut von 1876, das bis 2016 galt, sollte die Miete höchstens halb "
                "so hoch sein wie ortsüblich.[[ausschuss2019:13]] 2012 lag sie im Schnitt "
                "unter 4,35 € je m²,[[bericht2012]] 2017 bei 4,75 €, teils einschließlich "
                "Nebenkosten.[[abschluss2017:120]] Nach der "
                "neuen Satzung muss die Stiftung mit den Mieten wirtschaftlich auskommen und ihr "
                "Vermögen erhalten.[[satzungstext:2]] Bis Ende 2018 passte sie die Miete von 120 "
                "Wohnungen an, rund 100 davon durch eine Mieterhöhung.[[ausschuss2018:15]]"
            )),
            ChapterPart("Der Vergleich mit dem Markt", (
                "Der Rechenschaftsbericht 2025 vergleicht mit Angebotsmieten eines "
                "Internetportals, etwa 11,35 € je m² für eine Wohnung mit 60 m², und folgert, "
                "dass die Stiftung weit unter den ortsüblichen Mieten liegt; ein repräsentativer "
                "Mietspiegel sind diese Werte nach dem Bericht nicht.[[bericht2025:67]]"
            )),
            ChapterPart("Mieten im Neubau", (
                "2017 rechnete die Verwaltung für die Neubauten mit mindestens 7,00 € kalt je "
                "m².[[ausschuss2017:12]] Mit der Förderung wurde es weniger: Am Stillen Weg 3, "
                "3a und 3b sind es 6,40 €.[[sachstand2026]] Die NBank, die Förderbank des "
                "Landes, begrenzt die Miete; seit Juli 2026 sind nach Angaben eines "
                "Ratsherrn bis zu 6,80 € zulässig. Nach "
                "zehn Jahren darf die Stiftung die Miete anpassen.[[ausschuss2026:14]]"
            )),
        ),
        sources=(
            _Q_AUSSCHUSS_2019,
            _Q_BERICHT_2012,
            _Q_ABSCHLUSS_2017,
            _Q_SATZUNGSTEXT,
            ChapterSource("ausschuss2018", ksinr=2968, title="Sachstand zu Mieten und Neubau"),
            _Q_BERICHT_2025,
            ChapterSource("ausschuss2017", ksinr=2721, title="Vorstellung des Neubaus in Nadorst"),
            _Q_SACHSTAND_2026,
            _Q_AUSSCHUSS_2026,
        ),
    ),
    Chapter(
        key="sanierung",
        title="Sanierungsstau",
        question="Warum müssen so viele Häuser saniert werden?",
        fact=("20 Mio. €", "Sanierungsbedarf schätzte ein Gutachten 2015"),
        parts=(
            ChapterPart("Wie es dazu kam", (
                "Ein Gutachten von 2015 bezifferte den Sanierungsbedarf auf 20 Mio. "
                "€.[[ausschuss2019:13]] Die Verwaltung nannte 2019 drei Gründe: Baumängel an den "
                "Häusern der 1960er-Jahre in Nadorst, Mieten, die für größere Sanierungen nicht "
                "reichten, und sehr lange Mietverhältnisse. Über 50 bis 70 Jahre sei die "
                "Stiftung nicht professionell geführt worden.[[ausschuss2019:11, "
                "ausschuss2019:12]] Ende 2015 hatte sie gewarnt, ohne Gegensteuern könne die "
                "Stiftung ihren Zweck irgendwann nicht mehr erfüllen.[[ausschuss2015b:4]]"
            )),
            ChapterPart("Warum es langsam geht", (
                "2015 und 2017 stellte die Stiftung größere Bauarbeiten zurück, während "
                "untersucht wurde, wo sich Investitionen lohnen.[[abschluss2015:95, "
                "abschluss2017:118]] "
                "Umfassend saniert werden kann nur, was leer steht.[[ausschuss2019:13]] Am "
                "Von-Alten-Weg bot die Stiftung 2017 eine Komplettsanierung an, die Kaltmiete "
                "wäre bis 2023 von 354 bis 400 € auf 606 € gestiegen; keine Mietpartei nahm "
                "an.[[ausschuss2019:12]] Heute werden Wohnungen bei einem Mieterwechsel saniert, "
                "drei bis vier im Jahr kann die Stiftung bezahlen.[[ausschuss2026:14]]"
            )),
            ChapterPart("Was die Instandhaltung kostet", (
                "Für die Bauunterhaltung stehen seit 2023 je Jahr 463.650 € im Haushalt; mit "
                "jedem fertigen Neubau sollen diese Kosten sinken.[[haushalt2027:2]] "
                "Grundsätzlich will die Stiftung ihre Wohnungen und Häuser grundlegend sanieren, "
                "soweit das wirtschaftlich vertretbar ist.[[sachstand2026]]"
            )),
        ),
        sources=(
            _Q_AUSSCHUSS_2019,
            ChapterSource("ausschuss2015b", ksinr=2392, title="Einwohnerfragen zur Lage der Stiftung"),
            ChapterSource("abschluss2015", "v:18/0392", document_id=192091,
                          title="Jahresabschluss 2015 der Klävemann-Stiftung"),
            _Q_ABSCHLUSS_2017,
            _Q_AUSSCHUSS_2026,
            _Q_HAUSHALT_2027,
            _Q_SACHSTAND_2026,
        ),
    ),
    Chapter(
        key="verkauf",
        title="Verkäufe",
        question="Warum verkauft die Stiftung Häuser, und welche?",
        image=_BILD_KUHLENWEG,
        parts=(
            ChapterPart("Warum verkauft wird", (
                "Die Satzung erlaubt den Verkauf einzelner Immobilien, wenn der Erlös wieder in "
                "den übrigen Bestand fließt.[[satzungstext:2]] Ein Gutachten zum Gebäudebestand "
                "hat empfohlen, einen Teil zu verkaufen, um Investitionen und Sanierungen zu "
                "bezahlen.[[paulklee]] Für die Neubauten in Nadorst fehlten 2018 nach "
                "Rechnung der Verwaltung 1,3 Mio. € an eigenem Geld.[[ausschuss2018d:7]] "
                "Verkauft wird gegen Höchstgebot; ein Verkauf unter dem Marktpreis wäre nicht "
                "zulässig.[[ausschuss2019b:8]]"
            )),
            ChapterPart("Welche Häuser", (
                "Von 2019 bis 2023 verkaufte die Stiftung fünf Häuser.[[entwurf2027:23]] Die ersten "
                "vier brachten zusammen gut eine Million Euro.[[abschluss2020:41, "
                "abschluss2021:39]] Beim Schramperweg 31 scheiterte 2022 ein erster "
                "Versuch.[[abschluss2022:9]] Für 2027 plant sie "
                "300.000 € aus einem Verkauf ein.[[entwurf2027:25]]"
            ), rows=(
                ("2019", "Schramperweg 33: 180.849 €", "schramperweg33, abschluss2019:70, abschluss2020:41"),
                ("2020", "Unterstraße 134 A/136 A: 275.600 €", "unterstrasse, abschluss2020:41, abschluss2020:70"),
                ("2021", "Großer Kuhlenweg 61 und Kuhlenkamp 67a: 612.233 €", "abschluss2021:39, entwurf2027:23"),
                ("2023", "Schramperweg 31", "entwurf2027:23"),
            )),
            ChapterPart("Paul-Klee-Straße 4", (
                "Im Oktober 2026 beschloss der Rat, auch die Paul-Klee-Straße 4 anzubieten, bei einer "
                "Gegenstimme und einer Enthaltung. Vorher ermittelt ein Gutachten den "
                "Mindestpreis.[[rat2026:14]] Um das Haus wieder vermieten zu können, wären geschätzt "
                "218.000 € nötig, davon etwa 80.000 € für die asbesthaltige Fassade und das "
                "Dach.[[paulklee]]"
            )),
        ),
        sources=(
            _Q_SATZUNGSTEXT,
            _Q_PAUL_KLEE,
            ChapterSource("ausschuss2018d", ksinr=2959, title="Einwohnerfragen zu Neubau und Verkäufen"),
            ChapterSource("ausschuss2019b", ksinr=3322, title="Verkauf Unterstraße 134 A/136 A"),
            ChapterSource("schramperweg33", "v:19/0048"),
            ChapterSource("unterstrasse", "v:19/0931"),
            ChapterSource("abschluss2019", "v:21/0241", document_id=232622,
                          title="Jahresabschluss 2019 der Klävemann-Stiftung"),
            ChapterSource("abschluss2020", "v:21/0749", document_id=240597,
                          title="Jahresabschluss 2020 der Klävemann-Stiftung"),
            ChapterSource("abschluss2021", "v:22/0479", document_id=249217,
                          title="Jahresabschluss 2021 der Klävemann-Stiftung"),
            ChapterSource("abschluss2022", "v:23/0532", document_id=265954,
                          title="Rechenschaftsbericht 2022 der Klävemann-Stiftung"),
            _Q_ENTWURF_2027,
            ChapterSource("rat2026", ksinr=4708, title="Beschluss zur Paul-Klee-Straße 4"),
        ),
    ),
    Chapter(
        key="neubau",
        title="Neubau am Stillen Weg",
        question="Was baut die Stiftung in Nadorst?",
        fact=("62", "Wohnungen in den ersten vier Neubauten"),
        parts=(
            ChapterPart("Der Weg zum Neubau", (
                "2011 plante die Stiftung 70 bis 80 neue Wohnungen im Quartier Nadorst. Nach "
                "Protesten einer Bürgerinitiative wurde das Projekt 2012 gestoppt, obwohl das "
                "zuständige Ministerium es für grundsätzlich zulässig erklärt "
                "hatte.[[entwicklung2018]] 2017 folgte ein neues Konzept: Sechs baugleiche "
                "Häuser aus den Jahren 1964 bis 1967 mit zusammen 96 Wohnungen gelten als nicht "
                "mehr wirtschaftlich zu sanieren und werden nach und nach durch zwei- bis "
                "dreigeschossige Neubauten ersetzt.[[konzept2017]] Höher geht es nicht: Einen "
                "Bebauungsplan gibt es dort nicht, die Häuser müssen sich in die Umgebung "
                "einfügen.[[ausschuss2018b:13]]"
            )),
            ChapterPart("Der erste Bauabschnitt", (
                "Seit März 2019 erneuert die Stiftung das Quartier. Im ersten Bauabschnitt "
                "ersetzen vier Neubauten mit 62 Wohnungen drei Altbauten mit 48 Wohnungen, auf "
                "3.431 m² Wohnfläche.[[pm2026]] Das Haus Stiller Weg 7 mit zwölf Wohnungen nahm die "
                "Stadt 2025 als Vorbild für ein Wohnhaus, das sie als Pilotvorhaben auf dem "
                "Fliegerhorst plant.[[hochbau2025:32]] Das letzte Gebäude, Stiller Weg 3, 3a und 3b, "
                "sollte 2025 begonnen werden; der Baubeginn verzögerte sich ins Jahr "
                "2026.[[bericht2025:64]] Deshalb blieben Ende 2025 rund 4,3 Mio. € für Bauten "
                "übrig, die 2026 ausgegeben werden dürfen.[[bericht2025:10]] Seit dem Frühjahr wird gebaut: 16 "
                "Wohnungen auf rund "
                "828 m², bezugsfertig voraussichtlich im Sommer 2027.[[sachstand2026]] Die "
                "Baukosten liegen voraussichtlich bei knapp 3,7 Mio. €.[[pm2026]]"
            )),
            ChapterPart("Der zweite Bauabschnitt", (
                "Danach sollen drei weitere Altbauten an der Von-Halem-Straße abgerissen "
                "werden,[[sachstand2026]] nach der Planung die Nummer 6 schon 2026 und die Nummern 2 und "
                "4 im Jahr 2028.[[entwurf2027:24]] Erst dann wird weiter "
                "geplant; wie viele Wohnungen dort entstehen, steht noch nicht "
                "fest.[[sachstand2026]] Insgesamt sollen die sechs Häuser durch Neubauten mit "
                "mehr als 100 Wohnungen ersetzt werden.[[paulklee]]"
            )),
        ),
        sources=(
            _Q_ENTWICKLUNG_2018,
            ChapterSource("konzept2017", "v:17/0650"),
            ChapterSource("ausschuss2018b", ksinr=2963, title="Weiterentwicklung im Quartier Nadorst"),
            _Q_PM,
            _Q_BERICHT_2025,
            _Q_SACHSTAND_2026,
            _Q_PAUL_KLEE,
            ChapterSource("hochbau2025", ksinr=4400, title="Wohnungsbau der Stadt und Pilotvorhaben, Präsentation"),
            _Q_ENTWURF_2027,
        ),
    ),
    Chapter(
        key="geld",
        title="Kredite, Förderung und Vermögen",
        question="Wie bezahlt die Stiftung ihre Neubauten?",
        fact=("6,9 Mio. €", "Schulden hatte die Stiftung Ende 2025"),
        parts=(
            ChapterPart("Kredite und Förderung", (
                "Die Neubauten werden vor allem mit Förderkrediten der NBank, der Förderbank des "
                "Landes, bezahlt.[[entwurf2027:26]] Einen Teil kann sie erlassen: 2025 waren es "
                "bei einem Kredit 30 % der Darlehenssumme.[[bericht2025:63]] Dazu kommt "
                "Wohnungsbauförderung der Stadt, die nach Baufortschritt ausgezahlt "
                "wird.[[bericht2025:46]] Die Häuser Stiller Weg 5a und 5b wurden so ganz ohne "
                "eigenes Geld der Stiftung bezahlt.[[entwurf2027:26]] Für den vierten Neubau erhöhte der Rat "
                "2024 den Kreditrahmen um 800.000 €: Baukosten und Technik waren teurer "
                "geworden, und einen Zuschuss der KfW wie beim Haus davor gab es "
                "nicht.[[nachtrag2024:5]] Ohne die Förderprogramme könnte die Stiftung nach "
                "Auskunft der Verwaltung nicht mehr bauen.[[ausschuss2026:14]]"
            )),
            ChapterPart("Abschluss 2025 und Vermögen", (
                "2025 blieben 699.866 € übrig. Der größere Teil, 430.939 €, ist der erlassene "
                "Teil eines NBank-Kredits, kein Geld aus Mieten. Der Überschuss geht in die "
                "Rücklagen der Stiftung.[[bericht2025:63]] Das Rechnungsprüfungsamt der Stadt "
                "hatte im Juni 2026 keine Einwände gegen den Abschluss: Der Stiftungszweck sei "
                "erfüllt, das Vermögen dem Nennwert nach erhalten.[[bericht2025:16]] Es "
                "besteht vor allem aus den Immobilien, die mit rund 29,5 Mio. € in der Bilanz "
                "stehen.[[haushalt2027:2]] Der Wert der Grundstücke ist seit der ersten Bilanz "
                "von 2010 gestiegen; abgebildet werden darf das dort nicht.[[ausschuss2018c:11]] "
                "Ende 2025 finanzierte sich die Stiftung zu 76,9 % aus eigenen "
                "Mitteln,[[bericht2025:66]] 2017 noch zu 91 %.[[abschluss2017:120]] Weil die "
                "Neubauten über Kredite bezahlt werden, geht dieser Anteil tendenziell "
                "zurück.[[bericht2025:66]]"
            )),
            ChapterPart("Der Ausblick", (
                "Die Mieteinnahmen steigen, die Kosten steigen nach dem Haushaltsentwurf 2027 "
                "aber stärker: Gehälter, Zinsen und von 2027 an 19 % Umsatzsteuer auf die "
                "Verwaltungsleistungen.[[entwurf2027:24]] Für Neubauten und die Sanierung des "
                "Altbestands werde künftig voraussichtlich kein eigenes Geld mehr übrig sein; "
                "nötig seien zusätzliche Mittel, etwa aus dem Verkauf von Häusern und "
                "Grundstücken. Neue Kredite sind für 2027 nicht geplant.[[entwurf2027:25]] Die "
                "Schulden erreichen 2027 mit rund 10,1 Mio. € ihren Höchststand.[[entwurf2027:27]]"
            )),
        ),
        sources=(
            _Q_BERICHT_2025,
            _Q_ENTWURF_2027,
            ChapterSource("nachtrag2024", "v:24/0412", document_id=_NACHTRAG_2024,
                          title="1. Nachtragshaushaltsplan 2024 der Klävemann-Stiftung"),
            _Q_AUSSCHUSS_2026,
            _Q_HAUSHALT_2027,
            _Q_ABSCHLUSS_2017,
            ChapterSource("ausschuss2018c", ksinr=2965, title="Prüfung des Jahresabschlusses 2015"),
        ),
    ),
    Chapter(
        key="verwaltung",
        title="Verwaltung und Aufsicht",
        question="Wer entscheidet über die Stiftung, und was kostet ihre Verwaltung?",
        fact=("518 €", "Verwaltungskosten je Wohnung im Jahr 2025"),
        parts=(
            ChapterPart("Wer entscheidet", (
                "Die Stiftung ist rechtlich selbstständig. Sie gehört nicht zum Vermögen der "
                "Stadt, wird aber von ihr verwaltet.[[antrag2015]] Zuständig sind Rat, "
                "Verwaltungsausschuss und Oberbürgermeister.[[satzung]] Vermietung und "
                "Unterhaltung der Wohnungen übernimmt der Eigenbetrieb Gebäudewirtschaft und "
                "Hochbau. Das Finanzamt prüft die Gemeinnützigkeit, die Stiftungsaufsicht in "
                "Hannover den Erhalt des Vermögens.[[bericht2025:60]]"
            )),
            ChapterPart("Was die Verwaltung kostet", (
                "Die Stadt lässt sich ihre Kosten, vor allem Personal, von der Stiftung "
                "ersetzen.[[satzungstext:3]] Je Wohnung waren es 2025 rund 518 €, ohne "
                "die Kosten, die der Stadt selbst durch die Stiftung entstehen;[[bericht2025:66, bericht2025:67]] 2017 waren es 633 "
                "€,"
                "[[abschluss2017:121]] 2022 noch 621 €.[[bericht2025:65]] Für frühere Jahre hatte ein Gutachten die Kosten im Vergleich "
                "zu anderen Stiftungen als sehr hoch bezeichnet. Die Stadt schrieb die "
                "Verwaltung daraufhin aus; das einzige Angebot kam von der Wohnungsgesellschaft GSG und "
                "deckte nur einen Teil der Aufgaben ab.[[rat2020b:20, entwicklung2018]]"
            )),
            ChapterPart("Geschäfte mit der Stadt", (
                "Geschäfte zwischen Stadt und Stiftung brauchen die Zustimmung der "
                "Stiftungsaufsicht.[[satzungstext:3]] 2018 kaufte die Stiftung von der Stadt "
                "ein Grundstück am Stillen Weg, für 527.513 €.[[abschluss2018:72]] Im Dezember "
                "2026 ging es umgekehrt: Der Rat stimmte zu, dass die Stadt 52 m² Verkehrsfläche "
                "am Schramperweg kauft, für 11.856 €; das Protokoll steht noch "
                "aus.[[flaechen]]"
            )),
        ),
        sources=(
            ChapterSource("antrag2015", "v:15/0636",
                          title="Stellungnahme der Verwaltung zur Satzungsänderung"),
            _Q_SATZUNG,
            _Q_BERICHT_2025,
            _Q_ABSCHLUSS_2017,
            _Q_SATZUNGSTEXT,
            ChapterSource("rat2020b", ksinr=3456, title="Debatte zum Jahresabschluss 2016"),
            _Q_ENTWICKLUNG_2018,
            ChapterSource("abschluss2018", "v:20/0740", document_id=225988,
                          title="Jahresabschluss 2018 der Klävemann-Stiftung"),
            ChapterSource("flaechen", "v:26/0807"),
        ),
    ),
    Chapter(
        key="mitsprache",
        title="Mitsprache der Mieter",
        question="Was dürfen die Mieterinnen und Mieter mitentscheiden?",
        fact=("112 von 375", "Wahlberechtigten wählten 2017 den Mieterbeirat"),
        parts=(
            ChapterPart("Der Weg zum Mieterbeirat", (
                "Ein erster Anlauf scheiterte 2012; die Bürgerinitiative wollte die Aufgabe "
                "nicht übernehmen.[[ausschuss2012:17]] 2015 lehnte der Rat ein Kuratorium mit "
                "Mitbestimmung ab[[rat2015:17, rat2015:18]] und schrieb stattdessen einen Beirat "
                "der Mieterinnen und Mieter in die Satzung, mit 27 Ja-Stimmen bei 17 "
                "Enthaltungen.[[rat2015:19]] Die Stiftungsaufsicht strich ihn wieder: Der "
                "Stifter habe die Verwaltung durch die Stadt vorgesehen.[[anhoerung]] Der Rat "
                "ließ ihn deshalb 2016 außerhalb der Satzung einrichten, auf Kosten der "
                "Stadt.[[beirat]]"
            )),
            ChapterPart("Die Wahl 2017", (
                "An der Wahl im März 2017 nahmen 112 von 375 Wahlberechtigten teil, das sind "
                "29,9 %.[[wahl]] Der gewählte Beirat arbeitet ehrenamtlich und hatte "
                "zu Beginn weder eigenes Geld noch einen Raum.[[ausschuss2017b:3]]"
            )),
            ChapterPart("Öffentlich oder nichtöffentlich", (
                "Nach einem Prüfauftrag stellte die Verwaltung 2018 fest: Angelegenheiten der "
                "Stiftung können grundsätzlich öffentlich beraten werden. Ausgenommen sind etwa "
                "Mieterdaten und Fälle, in denen wirtschaftliche Interessen der Stiftung zu "
                "schützen sind.[[oeffentlich]] Das Gutachten von 2015 veröffentlichte die Stadt "
                "nicht im Wortlaut, sondern nur die Präsentation dazu.[[ausschuss2015c:6]]"
            )),
        ),
        sources=(
            ChapterSource("ausschuss2012", ksinr=1838, title="Antrag auf einen Mieterbeirat"),
            _Q_RAT_2015,
            ChapterSource("anhoerung", "v:16/0186"),
            ChapterSource("beirat", "v:16/0354"),
            ChapterSource("wahl", "v:17/0236"),
            ChapterSource("ausschuss2017b", ksinr=2718, title="Der Mieterbeirat stellt sich vor"),
            ChapterSource("oeffentlich", "v:18/0736"),
            ChapterSource("ausschuss2015c", ksinr=2324, title="Veröffentlichung des Gutachtens"),
        ),
    ),
)

#: What each party said to the three questions the council argued about most.
#: Every cell was read in the minutes (session, page of the PDF).
_FRAGEN = (
    PartyQuestion("2015", "Kuratorium mit Mietern?", "abgelehnt, dafür ein Mieterbeirat", (
        PartyAnswer("Grüne", "yes", "beantragt", 2275, 13),
        PartyAnswer("Die Linke", "yes", "beantragt", 2275, 12),
        PartyAnswer("Piraten", "yes", "beantragt", 2275, 12),
        PartyAnswer("SPD", "partly", "lieber ein Mieterbeirat", 2275, 12),
        PartyAnswer("FDP", "partly", "mit WFO: erst Mieter hören", 2275, 13),
        PartyAnswer("CDU", "no", "nicht genehmigungsfähig", 2275, 15),
    )),
    PartyQuestion("2019", "Schramperweg 33 verkaufen?", "beschlossen, 8 zu 2 im Ausschuss", (
        PartyAnswer("SPD", "yes", "auch weitere Häuser", 3218, 6),
        PartyAnswer("Die Linke", "yes", "mit Denkmalschutz", 3218, 6),
        PartyAnswer("Piraten", "yes", "mit Denkmalschutz", 3218, 6),
        PartyAnswer("Grüne", "no", "erst Finanzkonzept", 3218, 6),
    )),
    PartyQuestion("2020", "Zwei Häuser am Kuhlenweg verkaufen?", "beschlossen, bei 16 Gegenstimmen", (
        PartyAnswer("SPD", "yes", "bringt Eigenkapital", 3464, 8),
        PartyAnswer("CDU", "yes", "folgerichtiger Schritt", 3464, 9),
        PartyAnswer("Die Linke", "partly", "erst Bebauungsplan", 3464, 8),
        PartyAnswer("Piraten", "partly", "erst Bebauungsplan", 3464, 8),
        PartyAnswer("WFO-LKR", "partly", "enthält sich", 3447, 8),
        PartyAnswer("Grüne", "no", "Bestand behalten", 3464, 8),
    )),
)

_HALTUNGEN = (
    PartyStance("SPD", (
        "2015 setzte sie den Mieterbeirat durch.[[2275:12]] 2018 "
        "erklärte sie, keine Häuser zu verkaufen, in denen noch Mieter leben; stille Reserven "
        "würden die meisten Banken nicht beleihen.[[2919:10]] Dem Verkauf am Schramperweg stimmte sie 2019 "
        "zu[[3218:6]] und dem am Kuhlenweg 2020: Er bringe Eigenkapital für nötige "
        "Sanierungen.[[3464:8]] 2024 sah sie die Aufgabe des Rates darin, die Stiftung und ihr "
        "Vermögen zu erhalten; ein Passivhaus bringe ihr wirtschaftlich nichts.[[4305:11]]")),
    PartyStance("CDU", (
        "2015 stimmte sie für den Mieterbeirat und gegen ein Kuratorium: Der Stifter habe die "
        "Kontrolle durch die Stadt gewollt.[[2275:15]] Das Haus an der Unterstraße nannte sie "
        "2019 eine Schrott-Immobilie.[[3322:8]] Den Verkauf am Kuhlenweg nannte sie 2020 einen "
        "folgerichtigen Schritt der vereinbarten Strategie.[[3464:9]]")),
    PartyStance("Grüne", (
        "2015 beantragte sie ein Kuratorium und ein Vorkaufsrecht für die Mieter.[[2275:13]] Ein "
        "externes Gutachten sollte klären, wie es zum Sanierungsstau kam.[[2327:7]] 2018 "
        "hielt sie Verkäufe für unnötig, solange Kredite und Förderung nicht geprüft "
        "sind.[[2919:9]] Sie stimmte 2019 gegen die Verkäufe am Schramperweg[[3218:6]] und an der "
        "Unterstraße[[3322:8]] und lehnte 2020 auch den am Kuhlenweg ab: Verkaufen könne man nur "
        "einmal.[[3464:8]] 2024 fragte sie, warum die Stiftung kein Passivhaus baut.[[4305:10]] "
        "2026 sagte sie, ihr sei eine längerfristige Strategie wichtig, die auch den Bestand "
        "erhält.[[4640:13, 4640:14]]")),
    PartyStance("Die Linke", (
        "2015 beantragte sie mit den Piraten ein Kuratorium und wollte Häuser vor einem Verkauf "
        "zuerst den Mietern anbieten.[[2275:12]] 2018 sagte sie, die Stiftung sei nicht für "
        "Gewinne da.[[2919:10]] Dem Verkauf am Schramperweg stimmte sie 2019 zu, nachdem der "
        "Denkmalschutz angekündigt war.[[3218:6]] An der Unterstraße wollte sie nicht das Höchstgebot "
        "entscheiden lassen.[[3322:8]] Am Kuhlenweg verlangte sie 2020 zuerst einen "
        "Bebauungsplan.[[3464:8]]")),
    PartyStance("Piraten", (
        "Sie stimmten in der Gruppe mit der Linken ab: 2015 für ein Kuratorium,[[2275:12]] 2019 "
        "für den Verkauf am Schramperweg, als der Denkmalschutz angekündigt war,[[3218:6]] 2020 für einen "
        "Bebauungsplan vor jedem Verkauf am Kuhlenweg.[[3464:8]]")),
    PartyStance("FDP", (
        "2015 schlug die gemeinsame Fraktion von FDP und WFO private Betreiber für die Stiftung "
        "vor und wollte die Satzung vertagen, um die Mieter einzubinden.[[2275:13]]")),
    PartyStance("WFO-LKR", (
        "2018 fand sie, die Verwaltung der Stiftung solle überdacht werden.[[2919:10]] 2020 "
        "enthielt sie sich im Ausschuss zum Verkauf am Kuhlenweg.[[3447:8]]")),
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
    search_terms=("Klävemann",),
    public_lead=(
        "Eine Stiftung von 1871, die in Oldenburg Wohnungen zu niedrigen Mieten vermietet. "
        "Verwaltet wird sie von der Stadt."
    ),
    images=(_BILD_DONNERSCHWEE, _BILD_SCHRAMPERWEG, _BILD_STIFTER),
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
            "Stiftungsaufsicht des Landes wacht über das Vermögen. 2017 wählten die "
            "Mieterinnen und Mieter einen Beirat für alle Quartiere.",
            chapter="verwaltung",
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
            chapter="verkauf",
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
        Fact("Mieterbeirat", "für alle Quartiere, erste Wahl im März 2017", "v:17/0236"),
    ),
    chapters=_KAPITEL,
    chapters_checked="2026-12-24",
    party_questions=_FRAGEN,
    stances=_HALTUNGEN,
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
        # Debt at the end of each year, from the annual accounts: 2019 in
        # 240597, p. 72; 2021 in 249217, p. 66; 2023 in 278184, p. 50; 2025 in
        # 310200, p. 65 ("6.851,413,33 Euro", printed with a comma for the
        # point).
        KeyFigure(
            value="6,9", unit="Mio. €",
            label="Schulden hatte die Stiftung Ende 2025",
            matter_key=_M_ABSCHLUSS_2025, kind="bars",
            source_note="Rechenschaftsbericht 2025, Seite 65", document_id=_BERICHT_2025, page=65,
            note="Mit den Krediten werden vor allem die Neubauten am Stillen Weg bezahlt. Bis Ende 2027 "
                 "sollen die Schulden auf rund 10,1 Mio. € steigen und danach sinken.",
            parts=(
                FigurePart("2019", 2358549, "2,4 Mio. €", matter_key="v:21/0749", document_id=240597, page=72),
                FigurePart("2021", 3681666, "3,7 Mio. €", matter_key="v:22/0479", document_id=249217, page=66),
                FigurePart("2023", 5979231, "6,0 Mio. €", matter_key="v:24/0353", document_id=278184, page=50),
                FigurePart("2025", 6851413, "6,9 Mio. €"),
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
    hide_related_slugs=("abfallwirtschaft", "hafen-der-stadt"),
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
        "v:21/0573",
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
        ("v:21/0573", "Nachtragshaushalt für Stiller Weg 5a und 5b"),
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
