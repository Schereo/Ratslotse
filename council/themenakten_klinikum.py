"""Curated dossier: Klinikum Oldenburg, the municipal hospital: the new
buildings, the losses, what the city pays and the way to a university hospital.

Held against minutes, templates, attachments and the city's press releases on
22.12.2026, statement by statement.

Read at the sources and worth knowing before changing anything here:

- What the city paid per year is not in one place. 2021 and 2022: the capital
  programmes of the budgets (15 Mio. € each) plus the 5 Mio. € of 22/0916;
  2023 and 2024: 23/0811 and 24/0520; 2025: the answers of 02.12.2026
  (316942, page 1). The sum for 2021 to 2024 is 90.3 Mio. €, the figure the
  FDP names in its request (316510, page 1).
- For 2027 the city's draft budget says 35.0 Mio. €, the plan of the hospital
  34.2 (316942, page 2). The page uses 35 for the city and 34.2 for the plan.
- 2027 was planned with 25 Mio. € at the end of 2024 (budget amendments 2025),
  with 27.8 at the end of 2025.
- The 346 Mio. € of 2022 are what had to be financed, with price rises and a
  buffer for risks. The planned costs are the 249 Mio. € of 2019.
- 832 beds is the number of the plan in 2014 and 2020; the template of 2025
  says "more than 800".
- On 22.10.2018 the council voted on the statute (casting vote, instructions),
  not on the second board member: that was decided in the session before.
- The minutes of the sessions of 02., 08., 10. and 21.12.2026 were not out on
  22.12.2026. That the council passed the motion of 07.12.2026 on to the
  finance committee is from the recording of the session.

Left out on purpose: the murders by a former nurse. The council's papers
mention them once, in passing; the page is about the hospital as the city's
institution. Names of board members and patients are left out too.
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

KEY = "klinikum"

_PRESSE = "https://www.oldenburg.de/metanavigation/presse/pressemitteilung/news/"
_PM_STRASSE = _PRESSE + "verbindungsstrasse-zum-klinikum-erster-bauabschnitt-abgeschlossen.html"  # 22.05.2025
_PM_2026 = _PRESSE + "haushalt-2026-verabschiedet-oldenburg-bleibt-fels-in-der-brandung.html"  # 10.02.2026
_PM_MEDITECH = _PRESSE + "start-der-vermarktung-im-sondergebiet-meditech-oldenburg.html"  # 13.10.2026
_PM_BILANZ = _PRESSE + "zwoelf-jahre-an-der-spitze-oldenburgs-juergen-krogmann-zieht-bilanz.html"  # 22.10.2026
_PM_2027 = _PRESSE + "haushaltsentwurf-2027-oldenburg-spannt-den-schutzschirm.html"  # 23.11.2026

_M_PARKEN = "v:13/0632"
_M_AOER = "v:16/0070"
_M_STRASSE_NAME = "v:17/0863"
_M_WEISUNG = "v:18/0478"
_M_VORSTAND = "v:18/0723"
_M_BETRAUUNG = "v:19/0147"
_M_NEUBAU = "v:20/0053"
_M_ABSICHERUNG = "v:20/0916"
_M_RETTUNG = "v:21/0792"
_M_BUERGSCHAFT = "v:22/0348"
_M_2022 = "v:22/0916"
_M_2023 = "v:23/0811"
_M_BAUM = "v:24/0436"
_M_2024 = "v:24/0520"
_M_UNI = "v:25/0421"
_M_UMO = "v:26/0064"
_M_KREDITRAHMEN = "v:26/0525"
_M_KLIMA = "v:26/0706"
_M_FINANZLAGE = "v:26/0941"

_D_VORTRAG = 157986  # slides of the hospital for the council, 13.01.2016
_D_FAQ = 157975
_D_RETTUNG = 241571  # agreement on the rescue service
_D_SATZUNG = 294221  # statute the council passed in 2025, in force with the title
_D_ANFRAGE = 316510
_D_ANTWORTEN = 316942  # answers of hospital and city, 02.12.2026
_D_BUERGSCHAFTEN = 316943
_D_MEDITECH = 313655
_D_ZUKUNFT = 317906  # motion of the group Zukunft Oldenburg, version of 18.12.2026

#: Attachments of templates outside this dossier.
_PROGRAMM_2021 = ris.file_url(224267) + "#page=18"
_PROGRAMM_2022 = ris.file_url(241228) + "#page=16"
_QUARTAL_2025 = ris.file_url(304363) + "#page=4"
_ANTWORTEN = ris.file_url(_D_ANTWORTEN)

# Sources several chapters cite.
_Q_NEUBAU = ChapterSource("neubau", _M_NEUBAU)
_Q_BUERGSCHAFT = ChapterSource("buergschaft", _M_BUERGSCHAFT, decided_on="2022-06-27")
_Q_ANTWORTEN = ChapterSource("antworten", _M_FINANZLAGE, document_id=_D_ANTWORTEN,
                             title="Antworten des Klinikums und der Stadt zur Finanzlage, Dezember 2026")
_Q_BILANZ = ChapterSource("bilanz", url=_PM_BILANZ, label="Stadt Oldenburg · 22.10.2026",
                          title="Zwölf Jahre an der Spitze Oldenburgs: Jürgen Krogmann zieht Bilanz")
_Q_UNI = ChapterSource("uni", _M_UNI)
_Q_SATZUNG = ChapterSource("satzung", _M_UNI, document_id=_D_SATZUNG,
                           title="Satzung für das Universitätsklinikum, 2025 beschlossen")
_Q_FAQ = ChapterSource("faq", _M_AOER, document_id=_D_FAQ, title="Fragen und Antworten zur Rechtsform, 2016")
_Q_ABSICHERUNG = ChapterSource("absicherung", _M_ABSICHERUNG)
_Q_KLIMA = ChapterSource("klima", _M_KLIMA)
_Q_RAT2018 = ChapterSource("rat2018", ksinr=2920, title="Neue Satzung in der Krise, Debatte im Rat")
_Q_RAT2022 = ChapterSource("rat2022", ksinr=3879, title="Bürgschaft für den Neubau, Debatte und Beschluss im Rat")

# The freely licensed photo is listed in council/themenbilder/QUELLEN.md.
_BILD_BAUSTELLE = DossierImage(
    0, 0, "Baustelle am Klinikum: ein mehrgeschossiger Neubau hinter Gerüsten, darüber ein Kran vor blauem Himmel",
    file="klinikum-baustelle-2026",
    credit="Foto: Sipalius, CC BY-SA 4.0",
    credit_url="https://commons.wikimedia.org/wiki/File:KlinikumOldenburg_-_BaustelleSudenKran001.jpg",
    caption="Baustelle 2026")
_BILD_LUFTBILD = DossierImage(
    _D_VORTRAG, 11, "Luftbild vom Klinikum: Gebäude aus rotem Klinker und graue Neubauten zwischen Bäumen, dahinter ein Teich",
    clip=(0.1433, 0.2225, 0.6300, 0.8530),
    credit="Foto aus einem Vortrag des Klinikums, 2016", caption="Luftbild")
_BILD_EINGANG = DossierImage(
    _D_VORTRAG, 1, "Der Haupteingang des Klinikums, ein geschwungener Klinkerbau, davor ein Rettungswagen",
    clip=(0.5842, 0.0809, 0.8778, 0.4300),
    credit="Foto aus einem Vortrag des Klinikums, 2016", caption="Haupteingang")
_BILD_MEDITECH = DossierImage(
    _D_MEDITECH, 1, "Das Gelände MediTech von oben: alte Kasernen aus rotem Klinker um eine freie Fläche",
    clip=(0.1183, 0.3600, 0.8798, 0.6415),
    credit="Foto: Stadt Oldenburg", caption="MediTech")

#: The hospital grounds, drawn by hand on the outline of the open map.
_LAGE = (
    (8.21920, 53.11029), (8.22029, 53.11191), (8.22034, 53.11199), (8.22034, 53.11203), (8.22031, 53.11205),
    (8.21844, 53.11249), (8.21825, 53.11250), (8.21782, 53.11250), (8.21760, 53.11253), (8.21736, 53.11258),
    (8.21506, 53.11311), (8.21401, 53.11166), (8.21390, 53.11148), (8.21392, 53.11149), (8.21479, 53.11128),
    (8.21443, 53.11066), (8.21511, 53.11075), (8.21624, 53.11082), (8.21668, 53.11085), (8.21732, 53.11072),
    (8.21852, 53.11048),
)

_KAPITEL = (
    Chapter(
        key="neubau",
        title="Herz- und Notfallzentrum und Perinatalzentrum",
        question="Was wird gebaut, und wann ist es fertig?",
        fact=("März 2027", "sollen die Neubauten fertig sein"),
        parts=(
            ChapterPart("Was gebaut wird", (
                "Das Klinikum bekommt zwei neue Häuser: ein Herz- und Notfallzentrum und ein "
                "Perinatalzentrum, also für Geburten, Früh- und kranke Neugeborene.[[buergschaft]] Zwei neue Hauptwege sollen Alt und Neu verbinden, ein Teil des alten Gebäudes wird "
                "umgebaut.[[neubau]] Operationssäle und Intensivstationen in den Neubauten werden "
                "gekühlt.[[klima]]"
            )),
            ChapterPart("Warum neu gebaut wird", (
                "Bei einer Untersuchung der Gebäude zeigten sich veraltete Strukturen, Mängel in den Abläufen "
                "und ein Rückstand bei Sanierungen von über 200 Mio. €. Weitere kleine Anbauten waren nicht mehr "
                "möglich.[[neubau]] Schon 2016 stellte das Klinikum im Ausschuss vor, wie es sich bis 2030 "
                "entwickeln will.[[asb2016:19]]"
            )),
            ChapterPart("Vom Beschluss bis zur Eröffnung", (
                "Im Februar 2026 lagen die Neubauten nach Angaben der Stadt im Zeit- und "
                "Kostenrahmen.[[haushalt2026]] Im März 2027 sollen sie fertig sein[[bilanz]] und im Lauf des "
                "Jahres in Betrieb gehen.[[klima]]"
            ), rows=(
                ("24.02.2020", "Rat sichert den Eigenanteil zu", "neubau"),
                ("27.06.2022", "Rat bürgt für den Kredit", "buergschaft"),
                ("März 2027", "Neubauten sollen fertig sein", "bilanz"),
            )),
        ),
        sources=(
            _Q_NEUBAU, _Q_BUERGSCHAFT, _Q_KLIMA, _Q_BILANZ,
            ChapterSource("asb2016", ksinr=2418, title="Entwicklung auf dem Gelände des Klinikums, Bericht"),
            ChapterSource("haushalt2026", url=_PM_2026, label="Stadt Oldenburg · 10.02.2026",
                          title="Haushalt 2026 verabschiedet"),
        ),
    ),
    Chapter(
        key="baukosten",
        title="Was der Neubau kostet",
        question="Wie viel zahlt das Land, und was bleibt am Klinikum hängen?",
        fact=("228 Mio. €", "erwartet das Klinikum vom Land"),
        parts=(
            ChapterPart("Von 249 auf 346 Millionen", (
                "2019 wurden die Kosten auf 249 Mio. € geschätzt. Aufschläge von 82 Mio. € für Baupreise und "
                "Risiken waren schon damals genannt, aber nicht eingerechnet.[[neubau]] Für die Finanzierung "
                "kamen 2022 44 Mio. € für steigende Baupreise und 53 Mio. € als Puffer für Risiken dazu, "
                "zusammen 346 Mio. €.[[buergschaft]]"
            )),
            ChapterPart("Was das Land gibt", (
                "Für Investitionen in Krankenhäuser ist das Land zuständig, sein Geld reicht aber bei weitem "
                "nicht aus.[[neubau]] 2022 hatte es 167,5 Mio. € zugesagt.[[buergschaft]] Inzwischen rechnet "
                "das Klinikum mit 228 Mio. €. Bescheide lagen Ende 2026 über 163 Mio. € vor. Bis die "
                "restlichen da sind, steht die Stadt noch für 60,5 Mio. € ein.[[antworten:4]]"
            )),
            ChapterPart("Wie der Neubau finanziert ist", (
                "Für den Kredit bürgt die Stadt seit 2022 gegenüber drei Banken, bis 2052.[[rat2022:12]] Ab "
                "2027 kostet er knapp 7 Mio. € im Jahr.[[rat2022:9]]"
            ), rows=(
                ("Land, 2022 zugesagt", "167,5 Mio. €", "buergschaft"),
                ("Kredit des Klinikums", "116,5 Mio. €", "buergschaft"),
                ("Planung, vom Klinikum schon bezahlt", "9,2 Mio. €", "buergschaft"),
                ("2022 noch offen", "52,8 Mio. €", "buergschaft"),
            )),
        ),
        sources=(_Q_NEUBAU, _Q_BUERGSCHAFT, _Q_ANTWORTEN, _Q_RAT2022),
    ),
    Chapter(
        key="defizit",
        title="Warum das Klinikum Verlust macht",
        question="Woran liegt es, und wann wird es besser?",
        fact=("23,7 Mio. €", "Verlust im Jahr 2025"),
        parts=(
            ChapterPart("Die Krise von 2017 und 2018", (
                "2017 gingen die Belegungen zurück, und das Klinikum rutschte ins Minus.[[betrauung]] Rückblickend "
                "nennt es diese Krise selbst verursacht.[[antworten:6]] 2019 fehlten 17,6 Mio. €.[[absicherung]] Mit "
                "der Sanierung wurde es besser, bis die Corona-Pandemie dazwischenkam.[[antworten:8]]"
            )),
            ChapterPart("Warum es trotz mehr Umsatz nicht reicht", (
                "Der Umsatz stieg von 232 Mio. € im Jahr 2018 auf 369 Mio. € im Jahr 2025.[[antworten:8]] Die "
                "Kosten für Personal und Material stiegen ebenfalls, 2024 stärker als geplant.[[mittel2024]] "
                "2023 fehlte außerdem Geld des Landes für den Betrieb der Universitätsmedizin.[[mittel2023]] Im "
                "Oktober 2026 endete ein befristeter Zuschlag auf alle Rechnungen, und ein Bundesgesetz vom Juli "
                "2026 begrenzt von 2027 an die Einnahmen der Krankenhäuser.[[antworten:2]] Allein das Gesetz kostet das "
                "Klinikum 2027 nach eigener Schätzung rund 10 Mio. €. Den fehlenden Zuschlag hatte es zuletzt "
                "mit rund 8 Mio. € angesetzt.[[antworten:3]]"
            )),
            ChapterPart("Das Ergebnis im laufenden Betrieb", (
                "Rechnet man ohne Zinsen und Abschreibungen, also ohne die Kosten für Gebäude und Geräte, fällt der "
                "Verlust kleiner aus. Das für 2028 geplante Plus wird nicht erreicht.[[antworten:4]]"
            ), rows=(
                ("2019", "−10,4 Mio. €", "antworten:8"),
                ("2021", "+1,4 Mio. €", "antworten:8"),
                ("2023", "−16,9 Mio. €", "antworten:8"),
                ("2025", "−10,6 Mio. €", "antworten:8"),
                ("2027, geplant", "−17,7 Mio. €", "antworten:8"),
            )),
        ),
        sources=(
            _Q_ANTWORTEN, _Q_ABSICHERUNG,
            ChapterSource("betrauung", _M_BETRAUUNG),
            ChapterSource("mittel2023", _M_2023),
            ChapterSource("mittel2024", _M_2024),
        ),
    ),
    Chapter(
        key="zuschuss",
        title="Was die Stadt zuschießt",
        question="Wie viel zahlt Oldenburg, und warum muss die Stadt das?",
        fact=("35 Mio. €", "plant die Stadt für 2027 ein"),
        parts=(
            ChapterPart("Von Krediten zu Zuschüssen", (
                "Bis 2019 gab die Stadt nur Kredite und Bürgschaften.[[afb2019:17]] 2020 verzichtete sie "
                "erstmals auf die Rückzahlung und wandelte 15 Mio. € in Eigenkapital um.[[absicherung]] Bis 2024 kam "
                "jedes Jahr weiteres Eigenkapital dazu, 2024 waren es 28,5 Mio. €.[[plan2021, plan2022, mittel2023, mittel2024]] Seit 2025 gleicht die Stadt den Verlust des "
                "Jahres direkt aus.[[antworten:1]]"
            )),
            ChapterPart("Warum nur die Stadt zahlt", (
                "Das Klinikum gehört allein der Stadt.[[betrauung]] Rund 70 Prozent der Patientinnen und "
                "Patienten kamen nach Angaben des damaligen Oberbürgermeisters 2022 aus dem Umland, das nicht "
                "mitzahlt.[[rat2022:9]] Eine Klage gegen das "
                "Land wegen zu geringer Förderung ließ der Finanzausschuss 2024 nicht prüfen; die CDU hatte das "
                "beantragt.[[afb2024:17]]"
            )),
            ChapterPart("Was in den nächsten Jahren geplant ist", (
                "Für 2027 stehen 35 Mio. € im Entwurf für den Haushalt der Stadt.[[antworten:2]] Der Rat "
                "entscheidet Anfang 2027 darüber.[[entwurf2027]] Die Gruppe Zukunft Oldenburg beantragte im Dezember 2026 "
                "einen Bericht bis Ende März 2027 und ein Urteil von unabhängigen Fachleuten.[[zukunft]] Der "
                "Antrag wurde am 21.12.2026 in den Finanzausschuss verwiesen, dort geht es im Februar 2027 weiter; das "
                "Protokoll steht noch aus. Die Tabelle zeigt, womit das Klinikum selbst rechnet: Ende 2026 war es für jedes "
                "Jahr mehr als Ende 2025.[[antworten:2]]"
            ), rows=(
                ("2027", "34,2 statt 27,8 Mio. €", "antworten:2"),
                ("2028", "33,2 statt 25,3 Mio. €", "antworten:2"),
                ("2029", "28,8 statt 23,2 Mio. €", "antworten:2"),
                ("2030", "23,9 statt 23,1 Mio. €", "antworten:2"),
            )),
        ),
        sources=(
            _Q_ANTWORTEN, _Q_ABSICHERUNG,
            ChapterSource("afb2019", ksinr=3222, title="Fragen zum Vorstand des Klinikums, Ausschuss"),
            ChapterSource("plan2021", url=_PROGRAMM_2021, label="Haushaltsplan 2021, Investitionen, S. 18",
                          title="Kapital für das Klinikum 2021"),
            ChapterSource("plan2022", url=_PROGRAMM_2022, label="Haushaltsplan 2022, Investitionen, S. 16",
                          title="Kapital für das Klinikum 2022"),
            ChapterSource("mittel2023", _M_2023),
            ChapterSource("mittel2024", _M_2024),
            ChapterSource("betrauung", _M_BETRAUUNG),
            _Q_RAT2022,
            ChapterSource("afb2024", ksinr=4308, title="Klage gegen das Land prüfen, abgelehnt"),
            ChapterSource("zukunft", url=ris.file_url(_D_ZUKUNFT), label="Gruppe Zukunft Oldenburg · 18.12.2026",
                          title="Bericht zur Lage und unabhängige Bewertung, Antrag"),
            ChapterSource("entwurf2027", url=_PM_2027, label="Stadt Oldenburg · 23.11.2026",
                          title="Haushaltsentwurf 2027: Oldenburg spannt den Schutzschirm"),
        ),
    ),
    Chapter(
        key="buergschaften",
        title="Wofür die Stadt haftet",
        question="Was passiert, wenn das Klinikum nicht mehr zahlen kann?",
        fact=("201,2 Mio. €", "Haftung am 30.09.2026"),
        parts=(
            ChapterPart("Bürgschaften und Kreditrahmen", (
                "Seit Ende der 2010er Jahre verlangen alle Banken, dass die Stadt für die Kredite des Klinikums "
                "bürgt.[[antworten:6]] Am 30.09.2026 bürgte sie für 161,2 Mio. €.[[bestand:1]] Dazu kommt ein "
                "eigener Kreditrahmen von 40 Mio. €, den der Rat im September 2026 bis Ende 2029 "
                "verlängerte.[[rahmen]] Ende November nutzte das Klinikum davon 6 Mio. €, für 2027 rechnet es mit "
                "rund 25 Mio. €. Seit 2021 ist die Haftung um 144,5 Mio. € gewachsen, vor allem durch den "
                "Neubau.[[antworten:5]] Nicht mitgezählt sind die 60,5 Mio. €, für die sie einsteht, bis die "
                "restlichen Bescheide des Landes da sind.[[antworten:4, antworten:6]]"
            )),
            ChapterPart("Wie sicher das Klinikum ist", (
                "Der Wirtschaftsprüfer bestätigte den Abschluss für 2025, warnte aber: Der Bestand sei "
                "gefährdet, falls das Geld knapper wird als geplant und keine weitere Finanzierung "
                "zustande kommt.[[antworten:1]] Bei der jüngsten Bürgschaft über 13,5 Mio. € erwartete "
                "das Klinikum im September 2026 nicht, dass die Stadt zahlen muss.[[afb2026:9]]"
            )),
            ChapterPart("Wenn das Geld ausgeht", (
                "Ein normales Insolvenzverfahren gibt es für das Klinikum nicht, zahlungsunfähig werden kann es "
                "trotzdem. Von Gesetzes wegen haftet die Stadt für seine Schulden nicht.[[antworten:6]] Sie "
                "hat den Banken aber zugesagt, das Klinikum immer so auszustatten, dass es die Raten für den "
                "Neubau zahlen kann.[[buergschaft]]"
            )),
        ),
        sources=(
            _Q_ANTWORTEN,
            ChapterSource("bestand", _M_FINANZLAGE, document_id=_D_BUERGSCHAFTEN,
                          title="Übersicht der Bürgschaften am 30.09.2026"),
            ChapterSource("rahmen", _M_KREDITRAHMEN),
            ChapterSource("afb2026", ksinr=4640, title="Weitere Bürgschaft, Beratung im Ausschuss"),
            _Q_BUERGSCHAFT,
        ),
    ),
    Chapter(
        key="universitaet",
        title="Der Weg zum Universitätsklinikum",
        question="Was ändert der Titel, und wann kommt er?",
        fact=("200", "Studierende fangen pro Jahr an"),
        parts=(
            ChapterPart("Medizin studieren in Oldenburg", (
                "Seit Oktober 2012 bildet die Universität Ärztinnen und Ärzte aus, zusammen mit vier "
                "Krankenhäusern: dem Klinikum, dem Evangelischen Krankenhaus, dem Pius-Hospital und der "
                "Karl-Jaspers-Klinik.[[uni]] Im November 2026 begannen 200 Studierende, vorher waren es 120 im "
                "Jahr.[[antworten:10]] Das Klinikum stellt etwa drei Viertel der "
                "Professuren.[[uni]]"
            )),
            ChapterPart("Was der Titel ändert", (
                "Mehr Geld bringt der Titel nicht, aber Ansehen und Vorteile bei der Suche nach "
                "Fachkräften.[[uni]] Die Universität bekommt mehr Einfluss: Die Dekanin oder der Dekan der "
                "Medizin gehört dann zum Vorstand[[satzung:6]] und kann Beschlüsse verhindern, die Forschung und Lehre "
                "wesentlich betreffen.[[satzung:7]] Die Präsidentin oder der Präsident der Universität kommt in den "
                "Verwaltungsrat.[[satzung:8]] Es bleibt ein Krankenhaus der Stadt. Über eine Übernahme durch "
                "das Land gab es bisher keine konkreten Gespräche, wohl aber darüber, ob sich andere am Klinikum "
                "beteiligen können. Dafür bräuchte es ein Gesetz des Landes.[[antworten:10, antworten:11]]"
            )),
            ChapterPart("Stand des Antrags", (
                "Der Rat stimmte am 30.06.2025 einstimmig zu.[[rat2025:26]] Der Antrag ging im Mai 2026 an das "
                "Land. Fachleute haben ihn bewertet, am 25.11.2026 bereitete das Ministerium den Bescheid "
                "vor.[[antworten:10]] Für Forschung und Lehre bekam das Klinikum lange kein Geld.[[uni]] "
                "2024 bekam es einmalig 3,1 Mio. €,[[afb2025:29]] 2026 zahlt das Land dafür 6,3 Mio. €.[[antworten:9]]"
            )),
        ),
        sources=(
            _Q_UNI, _Q_ANTWORTEN, _Q_SATZUNG,
            ChapterSource("rat2025", ksinr=4499, title="Entwicklung der Universitätsmedizin, Beschluss"),
            ChapterSource("afb2025", ksinr=4552, title="Entwicklung der Universitätsmedizin, Präsentation"),
        ),
    ),
    Chapter(
        key="entscheidet",
        title="Wer im Klinikum entscheidet",
        question="Was bestimmt der Rat, was der Vorstand?",
        image=_BILD_EINGANG,
        parts=(
            ChapterPart("Vorstand und Verwaltungsrat", (
                "Ein Vorstand aus zwei Personen führt das Klinikum, eine für die Medizin, eine für die "
                "Finanzen.[[uni]] Der Verwaltungsrat kontrolliert ihn: neun Mitglieder,[[uni]] darunter drei "
                "Beschäftigte.[[satzung:8]] Er entscheidet auch über den jährlichen "
                "Wirtschaftsplan.[[antworten:2]] Der Rat beschließt die Satzung[[rat2018satzung]] und die Bürgschaften "
                "der Stadt.[[buergschaft]]"
            )),
            ChapterPart("Die Rechtsform", (
                "Von 1999 bis 2016 war das Klinikum eine gemeinnützige GmbH.[[faq:1]] Seitdem ist es eine Anstalt "
                "öffentlichen Rechts, eine eigene Einrichtung der Stadt. Das sollte die Arbeit mit "
                "der Universität erleichtern: In der GmbH fiel dafür Umsatzsteuer an. Anteile zu "
                "verkaufen ist in dieser Form nur noch eingeschränkt möglich.[[faq:2]]"
            )),
            ChapterPart("Der Streit von 2018", (
                "In der Krise gab sich der Rat das Recht, den Mitgliedern des Verwaltungsrats in wichtigen Fragen "
                "Weisungen zu erteilen.[[rat2018satzung]] Im Oktober 2018 änderte er die Satzung noch einmal, damit ein "
                "zweiter Vorstand die Sanierung leiten konnte.[[sanierer]] SPD, CDU und FDP waren dafür. Grüne, "
                "Linke/Piraten und WFO-LKR lehnten die Änderung ab: Sie nehme Verwaltungsrat und Beschäftigten "
                "Einfluss. Es gab 18 Gegenstimmen.[[rat2018:13, rat2018:14, rat2018:15, rat2018:16]]"
            )),
        ),
        sources=(
            _Q_UNI, _Q_SATZUNG, _Q_ANTWORTEN,
            ChapterSource("rat2018satzung", _M_WEISUNG),
            _Q_BUERGSCHAFT,
            _Q_FAQ,
            ChapterSource("sanierer", _M_VORSTAND),
            _Q_RAT2018,
        ),
    ),
    Chapter(
        key="sanierung",
        title="Die Sanierung seit 2018",
        question="Was hat das Klinikum geändert, um weniger Verlust zu machen?",
        fact=("30 bis 50", "Betten mehr belegt seit 2025"),
        parts=(
            ChapterPart("Drei Gutachten", (
                "Das erste ließ die Stadt 2018 von der Boston Consulting Group erstellen, zwei weitere das "
                "Klinikum bis 2021 und 2022 von PwC. Alle drei sind vertraulich.[[antworten:9]] Das "
                "Gutachten von 2021 verlangten die Banken für neue Kredite.[[absicherung]]"
            )),
            ChapterPart("Was sich geändert hat", (
                "Eine zentrale Stelle verteilt die Betten; seit 2025 sind 30 bis 50 mehr belegt.[[antworten:6]] Die "
                "Herzmedizin wurde ausgebaut. Für Honorarkräfte gab das Klinikum 2023 "
                "9,8 Mio. € aus, 2026 noch 2 Mio. €.[[antworten:7]] Die Leistung lag 2025 wieder so hoch wie vor "
                "der Pandemie.[[antworten:8]]"
            )),
            ChapterPart("Was noch kommt", (
                "Für 2027 sind Einsparungen bei Personal und Material geplant.[[antworten:3]] Mit der "
                "Krankenhausreform des Bundes werden Behandlungen in 66 Gruppen eingeteilt, die ein Haus "
                "beantragen muss. Das Klinikum hat 45 davon beantragt.[[antworten:7]]"
            )),
        ),
        sources=(_Q_ABSICHERUNG, _Q_ANTWORTEN),
    ),
    Chapter(
        key="versorgung",
        title="Welche Rolle das Klinikum spielt",
        question="Wen behandelt das Klinikum, und was machen die anderen Krankenhäuser?",
        image=_BILD_LUFTBILD,
        parts=(
            ChapterPart("Krankenhaus für den Nordwesten", (
                "Das Klinikum ist ein Maximalversorger, die höchste Stufe: Es behandelt auch sehr schwere und "
                "seltene Fälle. Es hat 21 Kliniken und hatte im Jahr 2020 832 Betten. Sein Einzugsgebiet umfasst "
                "rund 2 Mio. Menschen.[[neubau]] Außerdem ist es der größte Arbeitgeber "
                "der Stadt.[[antworten:6]]"
            )),
            ChapterPart("Notärzte und die anderen Häuser", (
                "Das Klinikum stellt seit 1977 die Notärztinnen und Notärzte für den "
                "Rettungsdienst.[[rettung:1]] Krankenhäuser in der Nähe sind das Pius-Hospital, das Evangelische "
                "Krankenhaus und die Karl-Jaspers-Klinik.[[afb2021:4]]"
            )),
            ChapterPart("Hitze in den Zimmern", (
                "Gekühlt werden im alten Gebäude nur Operationssäle, Intensivstationen und ähnliche Bereiche. "
                "Mehr nachzurüsten gilt dort wegen der niedrigen Decken als kaum möglich. In den Neubauten alle "
                "Zimmer zu kühlen, würde 15 bis 20 Mio. € kosten und die Eröffnung verzögern. Das Land fördert es "
                "nicht.[[klima]]"
            )),
        ),
        sources=(
            _Q_NEUBAU, _Q_ANTWORTEN,
            ChapterSource("rettung", _M_RETTUNG, document_id=_D_RETTUNG, title="Vereinbarung zum Rettungsdienst"),
            ChapterSource("afb2021", ksinr=3683, title="Lage des Klinikums, Beratung im Ausschuss"),
            _Q_KLIMA,
        ),
    ),
    Chapter(
        key="umgebung",
        title="Straße, Parken und das Gelände MediTech",
        question="Was verändert sich rund um das Klinikum?",
        image=_BILD_MEDITECH,
        parts=(
            ChapterPart("Die Dr.-Elise-Troschel-Straße", (
                "Eine neue Straße soll das Klinikum mit der Cloppenburger Straße verbinden, damit Rettungswagen "
                "schneller ankommen und weniger Autos durch die Wohnstraßen fahren.[[baum]] Das erste Stück ist seit "
                "April 2025 fertig. Der Anschluss an die Cloppenburger Straße folgt, wenn dort ein Neubau mit "
                "Supermarkt und 33 Wohnungen steht.[[strasse]]"
            )),
            ChapterPart("Parken am Klinikum", (
                "Über zugeparkte Wohnstraßen klagten Bürgervereine schon 2013.[[parken]] 2016 plante "
                "das Klinikum ein Parkhaus mit 500 zusätzlichen Plätzen,[[asb2016:19]] neben dem "
                "Haupteingang.[[asb2017:13]] 2020 war es nicht ausgelastet. Ein Grund könnten die Preise sein, "
                "sagte die Verwaltung.[[verkehr2020:9]]"
            )),
            ChapterPart("MediTech und Universität", (
                "Neben dem Klinikum entwickelt die Stadt auf 6,3 Hektar das Gelände MediTech für Firmen und Praxen "
                "aus der Medizin. Den Anfang macht ein Nierenzentrum, Baustart ist spätestens Anfang "
                "2027.[[meditech]] Für die Medizin an der Universität sind im Technologiepark drei "
                "neue Gebäude geplant.[[umo]]"
            )),
        ),
        sources=(
            ChapterSource("baum", _M_BAUM),
            ChapterSource("strasse", url=_PM_STRASSE, label="Stadt Oldenburg · 22.05.2025",
                          title="Verbindungsstraße zum Klinikum: Erster Bauabschnitt abgeschlossen"),
            ChapterSource("parken", _M_PARKEN),
            ChapterSource("asb2016", ksinr=2418, title="Entwicklung auf dem Gelände des Klinikums, Bericht"),
            ChapterSource("asb2017", ksinr=2649, title="Bebauungsplan für die Verbindungsstraße, Beratung"),
            ChapterSource("verkehr2020", ksinr=3406, title="Parken im Haareneschviertel und am Klinikum, Beratung"),
            ChapterSource("meditech", url=_PM_MEDITECH, label="Stadt Oldenburg · 13.10.2026",
                          title="Start der Vermarktung im Sondergebiet MediTech Oldenburg"),
            ChapterSource("umo", _M_UMO),
        ),
    ),
)

# One question per vote whose debate names the parties' answers. No
# unambiguous answer in the minutes = no cell. The AfD joined the speech of
# WFO-LKR in 2018 but argued for instructions by the council: no cell.
_FRAGEN = (
    PartyQuestion("2018", "Satzung für die Sanierung ändern?", "angenommen, 18 Gegenstimmen", (
        PartyAnswer("SPD", "yes", "Rat muss lenken", 2920, 13),
        PartyAnswer("CDU", "yes", "Eigentümerin gefragt", 2920, 16),
        PartyAnswer("FDP", "yes", "als Notmaßnahme", 2920, 15),
        PartyAnswer("Grüne", "no", "zu viel Misstrauen", 2920, 15),
        PartyAnswer("Die Linke", "no", "falsche Richtung", 2920, 13),
        PartyAnswer("WFO-LKR", "no", "verwischt Zuständigkeit", 2920, 14),
    )),
    PartyQuestion("2020", "Eigenanteil am Neubau zusichern?", "angenommen, eine Gegenstimme", (
        PartyAnswer("SPD", "yes", "Klinikum zukunftsfähig", 3456, 16),
        PartyAnswer("CDU", "yes", "Chancen überwiegen", 3456, 17),
        PartyAnswer("FDP", "yes", "Zukunft als Uniklinik", 3456, 16),
        PartyAnswer("Grüne", "yes", "trotz der Risiken", 3456, 18),
        PartyAnswer("Die Linke", "yes", "Land muss mehr zahlen", 3456, 17),
    )),
    PartyQuestion("2024", "Klage gegen das Land prüfen?", "im Ausschuss abgelehnt", (
        PartyAnswer("CDU", "yes", "beantragt", 4308, 16),
        PartyAnswer("BSW", "yes", "Land muss zahlen", 4308, 16),
        PartyAnswer("FDP", "yes", "schließt sich an", 4308, 16),
        PartyAnswer("SPD", "no", "falsches Signal", 4308, 16),
        PartyAnswer("Grüne", "no", "Gespräche laufen", 4308, 16),
    )),
    PartyQuestion("2024", "9 Mio. € zusätzlich?", "angenommen, elf Enthaltungen", (
        PartyAnswer("SPD", "yes", "steht zum Klinikum", 4300, 34),
        PartyAnswer("Grüne", "yes", "alternativlos", 4300, 33),
        PartyAnswer("BSW", "yes", "Land säumig", 4300, 34),
        PartyAnswer("CDU", "partly", "enthält sich", 4300, 34),
        PartyAnswer("Für Oldenburg", "partly", "enthält sich", 4300, 34),
    )),
    PartyQuestion("2025", "Titel Universitätsklinikum beantragen?", "einstimmig angenommen", (
        PartyAnswer("CDU", "yes", "gut für die Region", 4499, 25),
        PartyAnswer("BSW", "yes", "großer Erfolg", 4499, 25),
        PartyAnswer("SPD", "yes", "gemeinsamer Erfolg", 4499, 26),
        PartyAnswer("Grüne", "yes", "gewinnt Fachkräfte", 4499, 26),
        PartyAnswer("FDP", "yes", "fragt nach Einfluss", 4499, 26),
        PartyAnswer("AfD", "yes", "begrüßt Landesgeld", 4499, 26),
    )),
)

# What moved. The yearly payments: see the docstring. The subsidy for 2027:
# amendments to the budget 2025, answers of 02.12.2026 (page 2) and the press
# release on the draft budget 2027.
_VERSCHIEBUNGEN = (
    Shift("Was die Stadt jedes Jahr zuschießt", (
        ShiftStep("2020-12-31", "2020", 15, "15 Mio. €", matter_key=_M_ABSICHERUNG),
        ShiftStep("2021-12-31", "2021", 15, "15 Mio. €", source_url=_PROGRAMM_2021),
        ShiftStep("2022-12-31", "2022", 20, "20 Mio. €", source_url=_PROGRAMM_2022),
        ShiftStep("2023-12-31", "2023", 26.8, "26,8 Mio. €", matter_key=_M_2023),
        ShiftStep("2024-12-31", "2024", 28.5, "28,5 Mio. €", matter_key=_M_2024),
        ShiftStep("2025-12-31", "2025", 23.7, "23,7 Mio. €", source_url=_ANTWORTEN + "#page=1"),
        ShiftStep("2026-12-31", "2026, geplant", 21.4, "21,4 Mio. €", source_url=_PM_2026),
        ShiftStep("2027-12-31", "2027, geplant", 35, "35 Mio. €", source_url=_PM_2027),
    ), kind="bars", bar_label="Zuschuss der Stadt im Jahr",
       note="Bis 2024 als Eigenkapital, seit 2025 als Ausgleich des Verlusts. 2022: 15 Mio. € aus dem Haushalt "
            "und 5 Mio. €, die der Rat im Dezember zusätzlich beschloss."),
    Shift("Studienplätze pro Jahr", (
        ShiftStep("2012-10-01", "Oktober 2012", 40, "40", matter_key=_M_UNI),
        ShiftStep("2019-10-01", "2019", 80, "80", matter_key=_M_UNI),
        ShiftStep("2020-10-01", "2020", 120, "120", matter_key=_M_UNI),
        ShiftStep("2026-11-01", "November 2026", 200, "200", source_url=_ANTWORTEN + "#page=10"),
    ), kind="bars", bar_label="Studierende, die Medizin beginnen"),
)

# What each party and group said over the years, each statement read at the
# page of the minutes behind it ([[ksinr:page]]). The group of the speaker is
# the one on the attendance list of that day.
_HALTUNGEN = (
    PartyStance("SPD", (
        "2016 warb sie für die Anstalt öffentlichen Rechts,[[2440:9]] 2018 trug sie die neue Satzung mit, die dem "
        "Rat mehr Einfluss gab.[[2920:13]] Den Neubau unterstützte sie 2020[[3456:16]] und 2022.[[3879:11]] "
        "2023 schlug sie vor, die Landkreise an den Kosten zu beteiligen.[[4105:18]] Eine Klage gegen das Land "
        "wollte sie 2024 nicht prüfen lassen: Das sei ein falsches Signal.[[4308:16]] Dem zusätzlichen Geld "
        "stimmte sie zu.[[4300:34]] Den Antrag auf den Titel nannte sie 2025 einen gemeinsamen "
        "Erfolg.[[4499:26]]")),
    PartyStance("CDU", (
        "2018 war sie für die neue Satzung: In der Krise müsse der Rat die Verantwortung übernehmen.[[2920:16]] Eine Privatisierung lehnte sie 2019 ab.[[3177:18]] "
        "Beim Neubau sah sie 2020 mehr Chancen als Risiken,[[3456:17]] bei der Bürgschaft gab sie 2022 die "
        "Abstimmung frei.[[3879:10]] Eine Klage gegen das Land wollte sie prüfen lassen.[[4308:16]] 2024 verlangte "
        "sie, dass der Zuschuss sinkt,[[4309:10]] und enthielt sich beim zusätzlichen Geld.[[4300:34]] Den Antrag auf "
        "den Titel unterstützte sie 2025, trotz eines finanziellen Restrisikos.[[4499:25]]")),
    PartyStance("Grüne", (
        "2016 wollte sie vor dem Wechsel der Rechtsform erst die anderen Krankenhäuser anhören.[[2440:10]] Die "
        "neue Satzung lehnte sie 2018 ab, weil sie von Misstrauen geprägt sei.[[2920:15]] Den "
        "Neubau unterstützte sie 2020 trotz der Risiken[[3456:18]] und nannte ihn 2022 eine einmalige "
        "Chance.[[3879:10]] Das zusätzliche Geld hielt sie 2024 für alternativlos.[[4300:33]] Eine Klage gegen das "
        "Land wollte sie nicht prüfen, solange mit ihm über eine Übernahme gesprochen werde.[[4308:16]] Vom Titel erhoffte sie sich 2025 mehr Fachkräfte.[[4499:26]]")),
    PartyStance("BSW", (
        "2024 war sie dafür, eine Klage gegen das Land zu prüfen,[[4308:16]] und stimmte dem zusätzlichen Geld "
        "zu.[[4300:34]] 2025 nannte sie den Titel einen großen Erfolg und wünschte sich, dass die Krankenhäuser der "
        "Region zusammenarbeiten.[[4499:25]]")),
    PartyStance("FDP", (
        "2018 stimmte sie der neuen Satzung als Notmaßnahme zu und wollte auf Dauer einen Vorstand mit "
        "mindestens drei Personen.[[2920:15]] Private Träger müssten nicht schlecht sein, sagte sie 2019.[[3177:17]] Hinter "
        "dem Neubau stand sie 2020[[3456:16]] und 2022.[[3879:10]] 2024 war sie dafür, eine Klage gegen das Land zu "
        "prüfen.[[4308:16]] 2025 fragte sie, ob die Stadt mit der neuen "
        "Satzung Einfluss an die Universität abgibt.[[4499:26]]")),
    PartyStance("Für Oldenburg", (
        "2024 sagte sie dem Klinikum Unterstützung zu, kritisierte aber, dass der Bedarf ständig "
        "wachse.[[4309:10]] Beim zusätzlichen Geld enthielt sie sich: Die Zahlungen hätten nichts verbessert, die "
        "Strukturen müssten sich ändern.[[4300:34]]")),
    PartyStance("AfD", (
        "2018 verlangte sie, dass Mitglieder des Verwaltungsrats den Weisungen des Rates folgen.[[2920:14]] 2025 "
        "freute sie sich über die finanzielle Unterstützung des Landes für die Universitätsmedizin.[[4499:26]]")),
    PartyStance("Die Linke", (
        "2016 war sie für die Anstalt öffentlichen Rechts, unter anderem weil sie eine Privatisierung "
        "verhindere.[[2440:8]] Die neue Satzung lehnte sie 2018 ab: Sie greife in die Belange von Vorstand und "
        "Verwaltungsrat ein.[[2920:13]] Den Neubau unterstützte sie 2020; die Sanierung "
        "dürfe nicht zulasten der Beschäftigten gehen.[[3456:17]] 2023 stimmte sie zusätzlichem Geld zu und sah "
        "die Fehler nicht beim Klinikum, sondern vor allem bei der Finanzierung durch die Länder.[[4105:19]]")),
    PartyStance("WFO-LKR", (
        "2018 lehnte sie die neue Satzung ab, weil der Rat nicht in das Tagesgeschäft eingreifen "
        "solle.[[2920:14]] 2019 wollte sie andere Träger nicht ausschließen,[[3177:17]] 2021 sagte sie, das Klinikum "
        "habe sich Vertrauen erworben.[[3683:5]]")),
)

THEMENAKTE = Themenakte(
    key=KEY,
    page_slug=KEY,
    title="Klinikum Oldenburg",
    description=(
        "Gesamtakte zum Klinikum Oldenburg, dem Krankenhaus der Stadt in Kreyenbrück: Neubau von Herz- und "
        "Notfallzentrum und Perinatalzentrum, Verluste, Zuschüsse, Bürgschaften und Kredite der Stadt, "
        "Rechtsform, Vorstand und Verwaltungsrat, Universitätsmedizin und der Titel Universitätsklinikum, dazu "
        "Parken und die Verbindungsstraße zur Cloppenburger Straße. Andere Krankenhäuser gehören nicht dazu."
    ),
    public_description=(
        "Klinikum Oldenburg: wann der Neubau fertig ist, was die Stadt jedes Jahr zuschießt und wann das "
        "Krankenhaus Universitätsklinikum wird."
    ),
    search_terms=("Uniklinikum",),
    public_lead="Das Krankenhaus der Stadt in Kreyenbrück, für rund 2 Millionen Menschen im Nordwesten.",
    public_summary=(
        "Das Klinikum behandelt auch sehr schwere und seltene Fälle und bildet zusammen mit der Universität "
        "Ärztinnen und Ärzte aus. Im März 2027 sollen das neue Herz- und Notfallzentrum und das Perinatalzentrum "
        "fertig sein. "
        "Die Stadt gleicht die Verluste des Klinikums aus. Für 2027 ist dafür so viel Geld wie noch nie geplant. Ob es sich "
        "Universitätsklinikum nennen darf, entscheidet das Land.",
    ),
    public_blocks=(
        TextBlock(
            "Was gebaut wird",
            "Ein Zentrum für Herzkrankheiten und Notfälle und ein Zentrum für Geburten, Früh- und Neugeborene. Das "
            "alte Gebäude ließ sich nicht weiter ausbauen.",
            chapter="neubau",
        ),
        TextBlock(
            "Warum die Stadt zahlt",
            "Sie ist die einzige Eigentümerin und gleicht den Verlust aus. Die Kosten steigen, neue Regeln des Bundes "
            "begrenzen die Einnahmen. Das Umland zahlt nicht mit.",
            chapter="defizit",
        ),
        TextBlock(
            "Was der Titel bedeutet",
            "Als Universitätsklinikum gewinnt das Haus an Ansehen, und die Universität entscheidet mit. Es bleibt "
            "ein Krankenhaus der Stadt.",
            chapter="universitaet",
        ),
        TextBlock(
            "Worüber gestritten wird",
            "Wie lange die Stadt das bezahlen kann. Die CDU wollte prüfen lassen, ob sich das Land verklagen lässt, "
            "weil es Krankenhäuser zu wenig fördert. SPD und Grüne waren dagegen. Die Gruppe Zukunft Oldenburg verlangt "
            "ein Urteil von unabhängigen Fachleuten.",
            chapter="zuschuss",
        ),
    ),
    facts=(
        Fact("Eigentümerin", "Stadt Oldenburg, zu 100 Prozent", _M_BETRAUUNG, source_label="Vorlage 19/0147"),
        Fact("Rechtsform", "Anstalt öffentlichen Rechts", _M_AOER, source_label="Vorlage 16/0070"),
        Fact("Betten", "832, Stand 2020", _M_NEUBAU, source_label="Vorlage 20/0053"),
        Fact("Stationär behandelt", "35.365 Menschen im Jahr 2025",
             source_url=_QUARTAL_2025, source_label="Bericht zum 4. Quartal 2025"),
        Fact("Einzugsgebiet", "rund 2 Mio. Menschen", _M_NEUBAU, source_label="Vorlage 20/0053"),
        Fact("Medizinstudium", "seit 2012", _M_UNI, source_label="Vorlage 25/0421"),
    ),
    chapters=_KAPITEL,
    chapters_checked="2026-12-24",
    party_questions=_FRAGEN,
    shifts=_VERSCHIEBUNGEN,
    stances=_HALTUNGEN,
    key_figures=(
        KeyFigure(
            value="35", unit="Mio. €",
            label="will die Stadt 2027 zuschießen",
            matter_key="", kind="bars", source_url=_PM_2027,
            source_note="Entwurf für den Haushalt 2027",
            parts=(
                FigurePart("2026", 21.4, "21,4 Mio. €"),
                FigurePart("2027", 35, "35 Mio. €"),
            ),
        ),
        KeyFigure(
            value="346", unit="Mio. €",
            label="sind für den Neubau eingeplant, mit Preissteigerungen und Puffer",
            matter_key=_M_BUERGSCHAFT, decided_on="2022-06-27", from_report=True, kind="shares",
            source_note="Finanzierung des Neubaus, Juni 2022",
            parts=(
                FigurePart("Baukosten", 249, "249 Mio. €"),
                FigurePart("Preissteigerung", 44, "44 Mio. €"),
                FigurePart("Puffer", 53, "53 Mio. €"),
            ),
        ),
        KeyFigure(
            value="201,2", unit="Mio. €",
            label="Haftung der Stadt aus Bürgschaften und ihrem Kreditrahmen",
            matter_key=_M_FINANZLAGE, document_id=_D_BUERGSCHAFTEN, page=1, kind="shares",
            source_note="Übersicht der Bürgschaften am 30.09.2026",
            parts=(
                FigurePart("Bürgschaften", 161.2, "161,2 Mio. €"),
                FigurePart("Kreditrahmen der Stadt", 40, "40 Mio. €"),
            ),
        ),
        KeyFigure(
            value="200", unit="Studierende",
            label="beginnen seit 2026 jedes Jahr ihr Medizinstudium",
            matter_key=_M_FINANZLAGE, document_id=_D_ANTWORTEN, page=10, kind="bars",
            source_note="Antworten des Klinikums, Dezember 2026",
            parts=(
                FigurePart("bis 2025", 120, "120"),
                FigurePart("seit 2026", 200, "200"),
            ),
        ),
    ),
    phases=(
        Phase("Anstalt der Stadt", matter_key=_M_AOER, date="2016-02-29"),
        Phase("Ja zum Neubau", matter_key=_M_NEUBAU, date="2020-02-24"),
        Phase("Bürgschaft", matter_key=_M_BUERGSCHAFT, date="2022-06-27"),
        Phase("Ja zum Antrag auf den Titel", matter_key=_M_UNI, date="2025-06-30",
              status="Im Bau, Titel beantragt"),
        Phase("Neubauten fertig", plan="Ziel: März 2027"),
        Phase("Universitätsklinikum", plan="Bescheid des Landes offen"),
    ),
    images=(_BILD_BAUSTELLE, _BILD_LUFTBILD, _BILD_EINGANG, _BILD_MEDITECH),
    title_image=0,
    track_label="Klinikum",
    site=_LAGE,
    debate=Debate(
        ksinr=4300, top="11.9", matter_key=_M_2024,
        positions=(
            DebatePosition(
                "Bündnis 90/Die Grünen", "dafür",
                "Das Geld sei alternativlos, das Krankenhaus für die Versorgung unverzichtbar. Bund und "
                "Land deckten die gestiegenen Kosten nicht."),
            DebatePosition(
                "BSW", "dafür",
                "Das Klinikum sei fachlich gut aufgestellt. Nicht hinnehmbar sei, dass das Land seiner Pflicht nicht "
                "nachkomme. Eine Klage gegen das Land hätte die Fraktion prüfen lassen."),
            DebatePosition(
                "CDU", "",
                "Sie enthielt sich. Die Fraktion stehe hinter dem Klinikum, aber so dürfe es nicht "
                "weitergehen. Bund, Land und das Klinikum selbst seien gefordert."),
            DebatePosition(
                "SPD", "dafür",
                "Die Sanierung habe in einigen Bereichen etwas verbessert, die steigenden Kosten seien "
                "aber nicht gedeckt. Das Klinikum versorge auch Menschen außerhalb Oldenburgs."),
            DebatePosition(
                "Für Oldenburg", "",
                "Sie enthielt sich. Gutachten hätten seit Jahren auf die schlechte Lage hingewiesen, die Zahlungen "
                "hätten nichts verbessert. Die Strukturen müssten sich verändern."),
        ),
    ),
    beispielfragen=(
        "Wann ist der Neubau am Klinikum Oldenburg fertig?",
        "Wie viel Geld zahlt die Stadt für das Klinikum?",
        "Wann wird das Klinikum Oldenburg Universitätsklinikum?",
    ),
    beispielfragen_kurz=(
        "Wann ist der Neubau fertig?",
        "Was zahlt die Stadt?",
        "Wann kommt der Titel?",
    ),
    frage_zu="zum Klinikum",
    aliases=("Klinikum", "Klinikum Oldenburg", "Universitätsklinikum Oldenburg", "Perinatalzentrum"),
    default_subtopic="finanzen",
    min_year=2006,
    subtopics=(
        Subtopic(
            key="bauen",
            label="Neubau, Gebäude und Umgebung",
            short_label="Neubau",
            matter_patterns=(
                r"erweiterungsbau|perinatal|neubau|bebauungsplan|parkhaus|parkpalette|parksituation|hubschrauber|landeplatz"
                r"|bewegungsbad|stellpl|verbindungsstra|klimaanlage|auf\s+dem\s+gelände",
            ),
            query_patterns=(r"neubau|bau|perinatal|notfallzentrum|geburt|parken|parkhaus|hubschrauber|straße",),
        ),
        Subtopic(
            key="unimedizin",
            label="Universitätsmedizin",
            short_label="Unimedizin",
            matter_patterns=(r"universit|unimedizin|medizincampus|telemedizin",),
            query_patterns=(r"universit|unimedizin|unikli|studium|studier|titel|pius|evangelisch",),
        ),
        Subtopic(
            key="organisation",
            label="Satzung, Verwaltungsrat und Vorstand",
            short_label="Organisation",
            matter_patterns=(
                r"satzung|verwaltungsrat|aufsichtsrat|vorstand|umwandlung|arbeitnehmervertret|beschäftigtenvertret",
            ),
            query_patterns=(r"vorstand|verwaltungsrat|satzung|rechtsform|aufsicht|privatisier",),
        ),
        Subtopic(
            key="finanzen",
            label="Zuschüsse, Bürgschaften und Kredite",
            short_label="Finanzen",
            matter_patterns=(
                r"bürgschaft|liquidit|eigenkapital|kapitalstärkung|darlehen|bewilligung|finanzlage|wirtschaft|patronat"
                r"|betrauung|klinikum",
            ),
            query_patterns=(r"geld|kosten|defizit|verlust|schulden|bürgschaft|zuschuss|finanz|pleite",),
        ),
    ),
    entity_slugs=("klinikum",),
    hide_related_slugs=("olb",),
    matter_title_patterns=(r"klinikums?\b", r"perinatalzentrum", r"universitätsmedizin|medizincampus"),
    exclude_matter_patterns=(
        r"cybersicherheit|umbesetzung\s+von\s+gremien",
        r"krebszentrum\s+dalian",
    ),
    key_matter_keys=(
        _M_AOER,
        _M_WEISUNG,
        _M_VORSTAND,
        _M_BETRAUUNG,
        _M_NEUBAU,
        _M_ABSICHERUNG,
        _M_BUERGSCHAFT,
        _M_2022,
        _M_2023,
        _M_2024,
        _M_UNI,
        _M_KREDITRAHMEN,
    ),
    stations=(
        (_M_AOER, "Das Klinikum wird eine Anstalt öffentlichen Rechts"),
        (_M_WEISUNG, "Der Rat darf dem Verwaltungsrat Weisungen geben"),
        (_M_VORSTAND, "Neue Satzung für einen zweiten Vorstand, der die Sanierung leitet"),
        (_M_BETRAUUNG, "Grundlage dafür, dass die Stadt Verluste ausgleichen darf"),
        (_M_NEUBAU, "Die Stadt sichert den Eigenanteil am Neubau zu"),
        (_M_ABSICHERUNG, "Die Stadt bürgt voll für Kredite bei vier Banken"),
        (_M_BUERGSCHAFT, "Bürgschaft für den Kredit zum Neubau"),
        (_M_2024, "Zusätzliches Geld für das Klinikum"),
        (_M_UNI, "Der Rat ist für den Antrag auf den Titel Universitätsklinikum"),
        (_M_KREDITRAHMEN, "Kreditrahmen der Stadt bis 2029 verlängert"),
    ),
    press_title_patterns=(r"klinikum|universitätsmedizin|medizincampus|meditech|troschel",),
    speech_mention_patterns=(r"klinikums?\b", r"universitätsklinik", r"perinatalzentrum", r"universitätsmedizin"),
    speech_sql_hints=("klinikum", "universitätsklinik", "perinatal", "universitätsmedizin"),
    query_positive_patterns=(r"klinikum|universitätsklinik|uniklinik|perinatalzentrum",),
    query_hint_patterns=(r"krankenhaus|universitätsmedizin|notfallzentrum|meditech|elise-?troschel",),
)
