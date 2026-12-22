"""Curated dossier: Flötenteichbad, the new sports and health pool on the
site of the old open-air pool: the building, the costs, the opening, the
energy concept and who controls the city's pools.

Held against minutes, templates, attachments and the city's press releases on
22.12.2026, statement by statement.

Read at the sources and worth knowing before changing anything here:

- The costs are net amounts and do not cover the same things over time: since
  the end of 2022 with the energy concept, since May 2025 with campsite and
  car park (293973, page 1). The budget of 82 Mio. € in the plan for 2027 is
  the pool alone (316859, page 9).
- The losses are those of the operating company for all pools of the city.
  The owner leases them at cost, so the new building shows up there too. The
  city covers them up to the planned amount: in 2025 6.2 of 10.4 Mio. €.
- The plan for 2027 still lists money for the floating solar plant (316859,
  page 5) although the city wants to replace it (press release 25.02.2026).
- The drilling depth was 1,000 m in the energy concept of 2023 and was raised
  to 1,200 m (4441, page 11).
- 26/0922 is a proposal: the prices per lane rise anyway, the council decides
  what the city pays for schools and clubs. The minutes of the sessions of
  02., 09., 17. and 21.12.2026 (plans for 2027, prices, district pools,
  trees) were not out on 22.12.2026; the vote on 26/0922 is from the
  recording of the council.
- In August 2026 a council member spoke of an economic catastrophe; that was
  Für Oldenburg (4702, page 8), the SPD spoke of many mistakes.

Left out on purpose: the names of the former managing director and of the
residents who asked questions. The investigation is reported as the city
reported it; no verdict was found.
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

KEY = "floetenteichbad"

_PRESSE = "https://www.oldenburg.de/metanavigation/presse/pressemitteilung/news/"
_PM_2024 = _PRESSE + "oberbuergermeister-krogmann-2024-hat-uns-einiges-abverlangt.html"  # 30.12.2024
_PM_FREISTELLUNG = _PRESSE + "geschaeftsfuehrer-der-baederbetriebsgesellschaft-freigestellt.html"  # 24.01.2025
_PM_DICHTFEST = _PRESSE + "dichtfest-im-neuen-floetenteichbad-eintauchen-in-moderne-wasserwelt.html"  # 08.05.2025
_PM_QUALITAET = _PRESSE + "neues-floetenteichbad-qualitaet-geht-vor-schnelligkeit.html"  # 04.09.2025
_PM_2026 = _PRESSE + "haushalt-2026-verabschiedet-oldenburg-bleibt-fels-in-der-brandung.html"  # 10.02.2026
_PM_ZUSAMMEN = _PRESSE + "stadt-oldenburg-will-ihre-baeder-organisatorisch-neu-aufstellen.html"  # 27.10.2026
_PM_LAERMSCHUTZ = _PRESSE + (
    "strom-fuers-floetenteichbad-soll-kuenftig-aus-laermschutzwaenden-fliessen.html")  # 25.02.2026

_M_STRATEGIE = "v:18/0889"
_M_NEUBAU = "v:19/0832"
_M_ENTWURF = "v:22/0488"
_M_FERIEN = "v:22/0720"
_M_BAEUME = "v:22/0935"
_M_ENERGIE = "v:23/0716"
_M_BPLAN = "v:24/0600"
_M_PARKPLATZ = "v:25/0063"
_M_PLAN_2025 = "v:25/0339"
_M_REVISION = "v:25/0447"
_M_BTB = "v:26/0353"
_M_ABSCHLUSS_BBO = "v:26/0736"
_M_ABSCHLUSS = "v:26/0737"
_M_ZUSAMMEN = "v:26/0738"
_M_PLAN_2027 = "v:26/0898"
_M_ENTGELTE = "v:26/0922"
_M_STADTTEILE = "v:26/0939"
_M_BOHRPLATZ = "v:26/0989"

_D_FOLIEN = 248674  # slides of the architects, 2022
_D_BERICHT = 293972  # why the plan for 2025 had to change
_D_KOSTEN = 293973  # costs from 2018 to May 2025, one page
_D_LAGE = 314572  # situation report 2025 of the operating company
_D_PLAN_2027 = 316859  # plan for 2027 of the owner
_D_PREISE = 316628  # prices per lane, one page

_KOSTEN = ris.file_url(_D_KOSTEN) + "#page=1"
#: Plan for 2026 of the operating company, notes on staff costs.
_PLAN_2026 = ris.file_url(300202) + "#page=3"

# Sources several chapters cite.
_Q_DICHTFEST = ChapterSource("dichtfest", url=_PM_DICHTFEST, label="Stadt Oldenburg · 08.05.2025",
                             title="Dichtfest im neuen Flötenteichbad")
_Q_NEUBAU = ChapterSource("neubau", _M_NEUBAU)
_Q_ENTWURF = ChapterSource("entwurf", _M_ENTWURF)
_Q_STRATEGIE = ChapterSource("strategie", _M_STRATEGIE)
_Q_KOSTEN = ChapterSource("kosten", _M_PLAN_2025, document_id=_D_KOSTEN,
                          title="Kosten des Flötenteichbads von 2018 bis Mai 2025")
_Q_BERICHT = ChapterSource("bericht", _M_PLAN_2025, document_id=_D_BERICHT,
                           title="Bericht der Betriebsleitung zum Plan für 2025")
_Q_PLAN2027 = ChapterSource("plan2027", _M_PLAN_2027, document_id=_D_PLAN_2027,
                            title="Plan des Bäderbetriebs für 2027")
_Q_LAGE = ChapterSource("lage", _M_ABSCHLUSS, document_id=_D_LAGE,
                        title="Lagebericht der Bäderbetriebsgesellschaft für 2025")
_Q_ABSCHLUSS = ChapterSource("abschluss", _M_ABSCHLUSS)
_Q_ABSCHLUSS_BBO = ChapterSource("abschlussbbo", _M_ABSCHLUSS_BBO)
_Q_ZUSAMMEN = ChapterSource("zusammen", _M_ZUSAMMEN)
_Q_AFB062025 = ChapterSource("afb062025", ksinr=4416, title="Stand des Neubaus, Debatte im Finanzausschuss")
_Q_AFB2025 = ChapterSource("afb2025", ksinr=4552, title="Angepasster Plan für 2025, Debatte im Finanzausschuss")
_Q_SPORT2023 = ChapterSource("sport2023", ksinr=4113, title="Stand des Neubaus, Präsentation im Sportausschuss")
_Q_AFB2026 = ChapterSource("afb2026", ksinr=4641, title="Jahresabschluss der Bäder und Stand des Baus, Beratung")
_Q_SPORT2021 = ChapterSource("sport2021", ksinr=3626, title="Zeitplan und Wertkarten, Bericht im Sportausschuss")
_Q_RAT2022 = ChapterSource("rat2022", ksinr=3889, title="Einwohnerfragen zum Abriss, Debatte im Rat")

_Q_BOHRPLATZ = ChapterSource("bohrplatz", _M_BOHRPLATZ)
_Q_RAT2025 = ChapterSource("rat2025", ksinr=4499, title="Angepasster Plan für 2025, Debatte im Rat")

_NACHWEIS = "Entwurf: Geising + Böker, 2022"
_BILD_SEESEITE = DossierImage(
    _D_FOLIEN, 2, "Entwurf vom Flötenteichbad: flaches Gebäude mit Solardach am Wasser, davor zwei Außenbecken und Liegen",
    clip=(0.0, 0.10, 1.0, 0.875), credit=_NACHWEIS, caption="Seeseite")
_BILD_EINGANG = DossierImage(
    _D_FOLIEN, 1, "Entwurf vom Eingang: zweigeschossiger Klinkerbau, davor ein Platz mit Baum und Beeten",
    clip=(0.0, 0.0, 1.0, 0.875), credit=_NACHWEIS, caption="Eingang")
_BILD_LUFT = DossierImage(
    _D_FOLIEN, 3, "Entwurf von oben: das Bad am Ufer des Flötenteichs, links daneben ein Becken für Kinder",
    clip=(0.0, 0.20, 1.0, 0.875), credit=_NACHWEIS, caption="Von oben")
_BILD_GRUNDRISS = DossierImage(
    _D_FOLIEN, 5, "Grundriss des Bads: oben das Sportbecken, in der Mitte Lehr- und Kursbecken, unten Solebecken und Außenbecken",
    clip=(0.20, 0.02, 0.66, 0.875), credit=_NACHWEIS, caption="Grundriss")
_BILD_LAGEPLAN = DossierImage(
    _D_FOLIEN, 4, "Lageplan: das Bad am Teich, im Norden ein Becken für Kinder, im Osten der Campingplatz",
    clip=(0.33, 0.0, 0.85, 0.875), credit=_NACHWEIS, caption="Lageplan")
# The freely licensed photo is listed in council/themenbilder/QUELLEN.md.
_BILD_FREIBAD = DossierImage(
    0, 0, "Das alte Freibad am Flötenteich aus der Luft: zwei große Becken, eine blaue Rutsche und das flache Gebäude",
    file="floetenteich-freibad-2010",
    credit="Foto: Bin im Garten, CC BY-SA 3.0, Ausschnitt",
    credit_url="https://commons.wikimedia.org/wiki/File:Oldenburg_Luftaufnahme_PD_019.JPG",
    caption="Freibad 2010")

#: The pool grounds, drawn by hand on the outline of the open map.
_LAGE = (
    (8.23358, 53.16647), (8.23289, 53.16597), (8.23270, 53.16570), (8.23267, 53.16564), (8.23309, 53.16572),
    (8.23339, 53.16582), (8.23358, 53.16588), (8.23375, 53.16591), (8.23391, 53.16613), (8.23414, 53.16626),
    (8.23439, 53.16633), (8.23475, 53.16635), (8.23453, 53.16658), (8.23455, 53.16666), (8.23462, 53.16668),
    (8.23480, 53.16671), (8.23483, 53.16675), (8.23410, 53.16803), (8.23356, 53.16795), (8.23334, 53.16791),
    (8.23339, 53.16775), (8.23345, 53.16745), (8.23357, 53.16706), (8.23332, 53.16696),
)

_KAPITEL = (
    Chapter(
        key="bad",
        title="Becken, Sauna und Sole",
        question="Was gibt es im neuen Bad?",
        image=_BILD_GRUNDRISS,
        parts=(
            ChapterPart("Zum Schwimmen", (
                "Das große Becken ist 25 Meter lang. Es hat acht Bahnen und eine neunte mit einem Steg, der sich "
                "versenken lässt, und ist für Wettkämpfe geeignet. Schulen und Vereine bekommen einen eigenen "
                "Eingang. In der Halle reinigen Brom und Ozon das Wasser statt Chlor.[[dichtfest]]"
            )),
            ChapterPart("Sole, Sauna und draußen", (
                "Ein Becken mit Salzwasser, ein Raum zum Inhalieren und eine Textilsauna sollen vor allem der "
                "Gesundheit dienen. Draußen gibt es ein tiefes Becken, ein Außenbecken, ein Kinderbecken und einen "
                "Wasserspielplatz. Im Sommer lassen sich die großen Glasfronten öffnen.[[dichtfest]]"
            )),
            ChapterPart("Wie groß die Becken sind", (
                "Das ist der Stand vom April 2023.[[sport2023:19]]"
            ), rows=(
                ("Becken mit Salzwasser, drinnen", "185 m²", "sport2023:19"),
                ("Becken mit Salzwasser, draußen", "118 m², das ganze Jahr", "sport2023:19"),
                ("Lehrschwimmbecken", "9 × 12,50 m", "sport2023:19"),
                ("Kursbecken", "8 × 12,50 m", "sport2023:19"),
                ("Becken für Eltern und Kinder", "60 m²", "sport2023:19"),
                ("Spaßbecken draußen", "280 m², nur im Sommer", "sport2023:19"),
                ("Schwimmbecken draußen", "185 m², nur im Sommer", "sport2023:19"),
            )),
        ),
        sources=(_Q_DICHTFEST, _Q_SPORT2023),
    ),
    Chapter(
        key="eroeffnung",
        title="Wann das Bad öffnet",
        question="Warum dauert es länger als geplant?",
        fact=("Ende 2027", "oder Anfang 2028 soll es öffnen"),
        parts=(
            ChapterPart("Warum sich die Eröffnung verschiebt", (
                "Im September 2025 sagte die neue Leitung der Bäder, der 1. Juli 2026 sei kaum zu halten, ohne an der "
                "Qualität zu sparen.[[qualitaet]] Was am Bau zur Sicherung der Qualität festgelegt ist, wird Punkt für "
                "Punkt geprüft und, wo nötig, nachgebessert, zum Beispiel der Schutz vor Rost.[[afb2026:13]]"
            )),
            ChapterPart("Was noch fehlt", (
                "Ende 2025 war das Bad zu 72 Prozent fertig.[[lage:5]] Im Herbst 2026 ging es vor allem um "
                "die Beschichtung der Becken, eine Stützwand und die Außenanlagen.[[plan2027:9]] Vereinbart war mit der "
                "Baufirma der Juni 2026, für die Zeit danach fehlt ein Vertrag. Je länger der Bau dauert, desto "
                "teurer wird er.[[afb2026:13]]"
            )),
            ChapterPart("Vom Auftrag bis zur Eröffnung", (
                "Der Rat beschloss den Neubau 2019.[[neubau]] Bis zum Baubeginn vergingen gut vier "
                "Jahre.[[bilanz2024]]"
            ), rows=(
                ("Dezember 2023", "Auftrag an die Baufirma", "lage:3"),
                ("09.02.2024", "Erster Spatenstich", "bilanz2024"),
                ("08.05.2025", "Die Gebäudehülle steht", "dichtfest"),
                ("Ende 2027 oder Anfang 2028", "Eröffnung geplant", "plan2027:3"),
            )),
        ),
        sources=(
            ChapterSource("qualitaet", url=_PM_QUALITAET, label="Stadt Oldenburg · 04.09.2025",
                          title="Neues Flötenteichbad: Qualität geht vor Schnelligkeit"),
            _Q_AFB2026, _Q_LAGE, _Q_PLAN2027, _Q_NEUBAU, _Q_DICHTFEST,
            ChapterSource("bilanz2024", url=_PM_2024, label="Stadt Oldenburg · 30.12.2024",
                          title="Oberbürgermeister Krogmann: 2024 hat uns einiges abverlangt"),
        ),
    ),
    Chapter(
        key="kosten",
        title="Was das Bad kostet",
        question="Warum ist es so viel teurer als 2019 gedacht?",
        fact=("101 Mio. €", "kostet das Projekt, Stand Mai 2025"),
        parts=(
            ChapterPart("Was teurer wurde", (
                "2019 rechnete der Rat mit 20,7 Mio. €.[[neubau]] Danach stiegen die Baupreise bis Ende 2023 um "
                "51 Prozent, der Entwurf wurde genauer, und das Energiekonzept kam dazu.[[dichtfest]] Im November "
                "2024 stand die Rechnung bei 57,6 Mio. €.[[kosten:1]]"
            )),
            ChapterPart("Was in der Rechnung fehlte", (
                "2025 ließ die Stadt alles neu berechnen. Die alte Rechnung beruhte auf Zahlen von 2021 und 2022. "
                "In der Beschreibung der Arbeiten fehlte vieles, daraus wurden mehr als 30 Nachträge für rund "
                "10 Mio. €. Der Campingplatz war gar nicht eingerechnet.[[bericht:1]] Für das Bad selbst reicht "
                "das Geld laut Plan für 2027 aus.[[plan2027:9]]"
            )),
            ChapterPart("Wofür das Geld gedacht ist", (
                "Die Beträge sind ohne Mehrwertsteuer.[[kosten:1]]"
            ), rows=(
                ("Bad", "82,2 Mio. €", "bericht:1"),
                ("Erdwärme und Solarstrom", "12,4 Mio. €", "bericht:1"),
                ("Campingplatz", "4,2 Mio. €", "bericht:1"),
                ("Parkplätze", "2,2 Mio. €", "bericht:1"),
                ("Zusammen", "101 Mio. €", "bericht:2"),
            )),
        ),
        sources=(_Q_NEUBAU, _Q_DICHTFEST, _Q_KOSTEN, _Q_BERICHT, _Q_PLAN2027),
    ),
    Chapter(
        key="fehler",
        title="Der frühere Geschäftsführer und die Kontrolle",
        question="Was wird ihm vorgeworfen, und was hat die Stadt geändert?",
        fact=("Januar 2025", "wurde der Geschäftsführer freigestellt"),
        parts=(
            ChapterPart("Was bekannt ist", (
                "Die Stadt stellte den Geschäftsführer der Bäder im Januar 2025 frei. Die Staatsanwaltschaft "
                "ermittelte gegen ihn, vorgeworfen wird ihm Bestechlichkeit.[[freistellung]] Ein Urteil ist nicht "
                "bekannt; bis dahin gilt er als unschuldig. Nach Angaben der Stadt hat er bei Aufträgen gegen Vorgaben und "
                "Gesetze verstoßen. Deshalb verweigerte ihm der Rat im Oktober 2026 die "
                "Entlastung, also die förmliche Billigung seiner Arbeit.[[abschlussbbo]]"
            )),
            ChapterPart("Warum es lange nicht auffiel", (
                "Der Geschäftsführer leitete zugleich den Bäderbetrieb, dem die Gebäude gehören, und die Gesellschaft, die "
                "sie betreibt. Damit fehlte nach Ansicht der Grünen das "
                "Vier-Augen-Prinzip.[[afb2025:5]] Eine interne Revision, also eine eigene Prüfstelle, gab es im "
                "Bäderbetrieb nicht.[[revision]] Die Wirtschaftsprüfer sehen nur Stichproben, die betroffenen "
                "Rechnungen waren zunächst nicht darunter.[[afb122025:10]] Den Abschluss des Bäderbetriebs für 2024 "
                "bestätigten sie nur mit Einschränkung.[[afb122025:36]] Die CDU sagte, weder Controlling noch Ratsmitglieder hätten genug "
                "vom Bauen verstanden.[[afb2025:5]]"
            )),
            ChapterPart("Was seitdem anders ist", (
                "Das Bauprojekt leitet jetzt ein Büro von außen, begleitet von einem Bauingenieur im eigenen "
                "Haus.[[plan2027:3]] Ob die Stadt Geld zurückfordern kann, lässt sie prüfen.[[haushalt2026]] Seit "
                "April 2026 gilt eine neue Regel für große Bauprojekte: Der Bäderbetrieb muss dem zuständigen Ausschuss "
                "laufend darüber berichten.[[controlling, afb042026:12]]"
            ), rows=(
                ("23.01.2025", "Geschäftsführer freigestellt", "freistellung"),
                ("01.04.2026", "Neue Leitung für beide Betriebe", "plan2027:2"),
                ("26.10.2026", "Rat will beide Betriebe zusammenlegen", "zusammen"),
            )),
        ),
        sources=(
            ChapterSource("freistellung", url=_PM_FREISTELLUNG, label="Stadt Oldenburg · 24.01.2025",
                          title="Geschäftsführer der Bäderbetriebsgesellschaft freigestellt"),
            _Q_ABSCHLUSS_BBO, _Q_AFB2025,
            ChapterSource("revision", _M_REVISION),
            ChapterSource("afb122025", ksinr=4432, title="Jahresabschluss 2024 der Bäder, Debatte im Finanzausschuss"),
            ChapterSource("controlling", url=ris.template_url(29678), label="Vorlage 26/0229",
                          title="Controlling von Großprojekten"),
            ChapterSource("afb042026", ksinr=4637, title="Controlling von Großprojekten, Beschluss im Finanzausschuss"),
            _Q_PLAN2027,
            ChapterSource("haushalt2026", url=_PM_2026, label="Stadt Oldenburg · 10.02.2026",
                          title="Haushalt 2026 verabschiedet"),
            _Q_ZUSAMMEN,
        ),
    ),
    Chapter(
        key="zuschuss",
        title="Was die Bäder die Stadt jedes Jahr kosten",
        question="Warum wächst der Verlust, und wer zahlt ihn?",
        fact=("10,4 Mio. €", "Verlust aller Bäder im Jahr 2025"),
        parts=(
            ChapterPart("Wer den Verlust trägt", (
                "Schwimmbäder nehmen weniger ein, als sie kosten. Die Stadt gleicht den Verlust bis zur geplanten "
                "Höhe aus. 2025 waren das 6,2 von 10,4 Mio. €, der Rest blieb in der Bilanz der "
                "Bädergesellschaft stehen.[[abschluss]]"
            )),
            ChapterPart("Was nach der Eröffnung kommt", (
                "2019 rechnete die Stadt für das neue Bad mit gut 1 Mio. € Zuschuss im Jahr.[[neubau]] 2022 waren es "
                "schon knapp 1,5 Mio. €.[[entwurf]] Für 2028 erwartet sie bei allen Bädern zusammen "
                "13,9 Mio. € Verlust. Darin stecken höhere Abschreibungen durch den Neubau und rund 4 Mio. € "
                "Zinsen, 2027 sind es 2,9 Mio. €.[[plan2027:4]]"
            )),
            ChapterPart("Warum 2025 so teuer war", (
                "Ein Teil waren Korrekturen, die nur einmal anfallen. Ein Gutachten hatte ergeben, dass das neue Bad "
                "weniger wert ist, als bis dahin ausgegeben worden war.[[lage:5]]"
            ), rows=(
                ("Wert des neuen Bads gesenkt", "1,7 Mio. €", "abschlussbbo"),
                ("Umbau der Sauna im OLantis falsch gebucht", "0,9 Mio. €", "abschlussbbo"),
                ("Abrechnung mit der Stadt für frühere Jahre", "0,8 Mio. €", "lage:6"),
                ("Vorsorge für weitere Verluste beim Bau", "0,7 Mio. €", "abschlussbbo"),
                ("Technik hält kürzer als angesetzt", "0,5 Mio. €", "abschlussbbo"),
            )),
        ),
        sources=(_Q_ABSCHLUSS, _Q_NEUBAU, _Q_ENTWURF, _Q_PLAN2027, _Q_LAGE, _Q_ABSCHLUSS_BBO),
    ),
    Chapter(
        key="energie",
        title="Erdwärme und Solarstrom",
        question="Womit wird das Bad geheizt, und woher kommt der Strom?",
        fact=("1.200 Meter", "tief soll nach Erdwärme gebohrt werden"),
        parts=(
            ChapterPart("Der Plan von 2023", (
                "Das Bad soll möglichst klimaneutral laufen. Erdwärme sollte den ganzen Wärmebedarf decken, "
                "Solarmodule auf dem Dach und auf dem Teich rund 70 Prozent des Stroms. Dämmung und eine Zisterne, in "
                "die nachts das Wasser der Außenbecken läuft, sparen Energie.[[energie]]"
            )),
            ChapterPart("Warum die Erdwärme dauert", (
                "Der Bohrplatz liegt in einem Wasserschutzgebiet. Deshalb verlangt das Landesamt für Bergbau eine "
                "Umweltprüfung und ein großes Genehmigungsverfahren.[[asuk082025:12]] Den Auftrag für den Bericht dazu "
                "vergab der Bäderbetrieb im Oktober 2026.[[bohrplatz]] Die Bohrung soll 1.200 Meter "
                "tief werden.[[asuk092025:11]] Allein die Phase der Suche dauert erfahrungsgemäß drei bis fünf "
                "Jahre, zur Eröffnung wird die Erdwärme also nicht fertig.[[asuk092025:12]] An die Bohrfirma hat "
                "die Stadt schon 3,1 Mio. € vorausgezahlt.[[afb062025:15]]"
            )),
            ChapterPart("Woher Wärme und Strom kommen sollen", (
                "Zum Start heizen drei Blockheizkraftwerke mit Gas, die zugleich Strom liefern.[[afb062025:14]] Im "
                "Februar 2026 schlug die Stadt vor, Solarmodule statt auf dem Teich an den neuen Lärmschutzwänden der "
                "Nordtangente anzubringen. Das würde etwa ein Fünftel kosten und rund ein Drittel des Bedarfs "
                "decken.[[laermschutz]] Der Plan für 2027 führt noch beides auf.[[plan2027:5]]"
            ), rows=(
                ("Kraftwerke mit Gas", "von Anfang an", "dichtfest"),
                ("Solarmodule auf dem Dach", "geplant", "dichtfest"),
                ("Module an Lärmschutzwänden", "Baubeginn Ende 2027 möglich", "laermschutz"),
                ("Erdwärme", "Genehmigung offen", "asuk092025:12"),
                ("Module auf dem Teich", "könnten entfallen", "laermschutz"),
            )),
        ),
        sources=(
            ChapterSource("energie", _M_ENERGIE),
            ChapterSource("asuk082025", ksinr=4440, title="Genehmigung für die Erdwärme, Bericht im Umweltausschuss"),
            ChapterSource("asuk092025", ksinr=4441, title="Stand der Erdwärme, Debatte im Umweltausschuss"),
            _Q_AFB062025,
            ChapterSource("laermschutz", url=_PM_LAERMSCHUTZ, label="Stadt Oldenburg · 25.02.2026",
                          title="Strom fürs Flötenteichbad aus Lärmschutzwänden"),
            _Q_DICHTFEST, _Q_BOHRPLATZ, _Q_PLAN2027,
        ),
    ),
    Chapter(
        key="freibad",
        title="Vom Freibad zum Ganzjahresbad",
        question="Warum wurde das alte Freibad abgerissen?",
        image=_BILD_FREIBAD,
        parts=(
            ChapterPart("Warum neu gebaut wird", (
                "Ein Gutachten ergab 2017, dass im Norden der Stadt ein Bad für das ganze Jahr fehlt.[[strategie]] Es "
                "empfahl, das Freibad und das Hallenbad Eversten dafür aufzugeben.[[sport2017:5]] "
                "Das Freibad aus den 1960er Jahren[[dichtfest]] ließ sich nach Angaben der SPD nur an 123 Tagen im Jahr nutzen.[[rat2022:8]] Eine "
                "Sanierung wäre nach Angaben der Stadt trotzdem nötig gewesen.[[rat2022:10]]"
            )),
            ChapterPart("Festes Dach statt Cabriodach", (
                "Ein Cabriodach brachte 2017 die Gruppe aus Linken und Piraten ins Gespräch.[[sport2017:5]] 2019 beschloss der Rat ein Dach, das sich öffnen "
                "lässt, damit das Bad im Sommer ein Freibad bleibt.[[neubau]] 2022 entschied er sich dagegen, mit 14 Gegenstimmen.[[rat072022:12]] Auf ein "
                "festes Dach passen 1.040 Quadratmeter mehr Solarmodule. Dafür kam ein weiteres Außenbecken "
                "dazu.[[entwurf]]"
            )),
            ChapterPart("Der Streit um den Abriss", (
                "Im September 2022 gab es dazu im Rat Fragen von Einwohnerinnen.[[rat2022:8]] Die Linke wollte "
                "den Abriss stoppen, die CDU nannte den Verlust des Freibads nicht hinnehmbar. SPD, Grüne und "
                "FDP/Volt verteidigten den Neubau.[[rat2022:9]] BSW und Für Oldenburg nannten es 2025 einen "
                "Fehler, das alte Bad aufzugeben. Die Grünen hielten dagegen, auch sein Erhalt hätte Millionen "
                "gekostet.[[rat2025:24, rat2025:25]]"
            )),
        ),
        sources=(
            _Q_STRATEGIE, _Q_DICHTFEST, _Q_RAT2022, _Q_NEUBAU, _Q_ENTWURF,
            ChapterSource("sport2017", ksinr=2623, title="Gutachten zu den Bädern, Beratung im Sportausschuss"),
            ChapterSource("rat072022", ksinr=3882, title="Entwurf ohne Cabriodach, Debatte im Rat"),
            _Q_RAT2025,
        ),
    ),
    Chapter(
        key="gelaende",
        title="Bäume, Campingplatz und Zufahrt",
        question="Was ändert sich rund um das Bad?",
        image=_BILD_LAGEPLAN,
        parts=(
            ChapterPart("Bäume und Hecken", (
                "Für den Neubau fallen 51 Bäume und 45 Meter Wallhecke, also eine Hecke auf einem Erdwall. Geplant "
                "sind dafür 242 neue Bäume und rund 114 Meter neue Wallhecke.[[baeume]] Die Hecke entsteht auf einer "
                "anderen Fläche.[[asuk2022:6]] Am Parkplatz werden 20 Bäume durch 42 neue ersetzt.[[parkplatz]]"
            )),
            ChapterPart("Der Bohrplatz am Ufer", (
                "Für den Bohrplatz durften 23 Bäume gefällt werden, dafür sind 79 neue zu pflanzen. Zwei weitere "
                "Eichen waren schon vorher ohne Genehmigung gefällt worden. Wer das war, konnte die Stadt nicht "
                "ermitteln; mit dem Bohrplatz hatte es nach ihren Angaben nichts zu tun.[[bohrplatz]] Um das "
                "Schilf am Ufer will sie sich kümmern, wenn die Bohrung abgeschlossen ist.[[asuk2026:20]]"
            )),
            ChapterPart("Campingplatz und Zufahrt", (
                "Der Campingplatz dient als Lager für die Baustelle. Danach bekommt er eine neue Zufahrt vom "
                "Mühlenhofsweg,[[baeume]] ein eigenes Servicegebäude[[neubau]] und soll das ganze Jahr öffnen.[[entwurf]] "
                "Der Parkplatz bekommt 152 Stellplätze, 60 davon für die Schule nebenan.[[afb062025:48]] Die bisherige "
                "Zufahrt wird nach der Eröffnung eine Sackgasse, durch die nur noch Rad- und Fußwege führen.[[sport2023:21]] "
                "Für Solarmodule auf dem Teich braucht es einen neuen Bebauungsplan. Auch der Landschaftsschutz "
                "steht ihnen entgegen.[[bplan]]"
            )),
        ),
        sources=(
            ChapterSource("baeume", _M_BAEUME),
            ChapterSource("asuk2022", ksinr=3853, title="Bäume und Wallhecken am Flötenteich, Bericht im Umweltausschuss"),
            ChapterSource("parkplatz", _M_PARKPLATZ),
            _Q_BOHRPLATZ,
            ChapterSource("asuk2026", ksinr=4664, title="Fragen zum Ufer des Flötenteichs, Umweltausschuss"),
            _Q_NEUBAU, _Q_ENTWURF, _Q_AFB062025, _Q_SPORT2023,
            ChapterSource("bplan", _M_BPLAN),
        ),
    ),
    Chapter(
        key="stadtteile",
        title="Die Bäder in Eversten und Kreyenbrück",
        question="Wann werden die Stadtteilbäder erneuert?",
        fact=("2029", "Kreyenbrück, 2030 dann Eversten"),
        parts=(
            ChapterPart("Bleiben und erneuern", (
                "Ein Gutachter schlug 2017 vor, Eversten zu schließen.[[sport2017:5]] 2019 beschloss der Rat, beide "
                "Bäder zu erhalten und umfassend zu sanieren.[[strategie]] Als im "
                "Herbst 2022 Gas gespart werden sollte, lehnte der Finanzausschuss es ab, sie über Weihnachten zu "
                "schließen.[[afb2022:13]] Im Jahr 2025 kamen knapp 46.000 Gäste nach Eversten und knapp 37.000 nach "
                "Kreyenbrück.[[lage:3]]"
            )),
            ChapterPart("Warum es später wird", (
                "Alle Kräfte der Bädergesellschaft arbeiten am Flötenteichbad, erst ab Mitte 2027 wird es etwas "
                "ruhiger. Ein Gutachten ermittelt gerade neu, was beide Stadtteile brauchen, danach entscheidet "
                "der Rat. Bisher sind je Bad "
                "rund 12 Mio. € vorgesehen, das wird überprüft.[[stadtteile]] Bis dahin hilft das Bad "
                "des Vereins BTB aus, die Stadt bezuschusst es bis 2030.[[btb]]"
            )),
            ChapterPart("Wann die Bäder dran sind", (
                "Der Plan von 2019 sah die Arbeiten für 2024 und 2026 vor.[[strategie]]"
            ), rows=(
                ("Kreyenbrück, Plan von 2019", "2024", "strategie"),
                ("Kreyenbrück, heutiger Plan", "2029", "stadtteile"),
                ("Eversten, Plan von 2019", "2026", "strategie"),
                ("Eversten, heutiger Plan", "2030", "stadtteile"),
            )),
        ),
        sources=(
            _Q_STRATEGIE,
            ChapterSource("afb2022", ksinr=3938, title="Schließung in den Weihnachtsferien, Beratung im Finanzausschuss"),
            ChapterSource("sport2017", ksinr=2623, title="Gutachten zu den Bädern, Beratung im Sportausschuss"),
            _Q_LAGE,
            ChapterSource("stadtteile", _M_STADTTEILE),
            ChapterSource("btb", _M_BTB),
        ),
    ),
    Chapter(
        key="preise",
        title="Eintritt und Preise für Vereine",
        question="Was kostet das Schwimmen?",
        fact=("54 €", "kostet eine Bahn pro Stunde ab Februar 2027"),
        parts=(
            ChapterPart("Eintritt", (
                "Im Oktober 2022 plante die Stadt 5 € für Erwachsene und 3 € für Kinder und Jugendliche, für den "
                "Bereich mit dem Solebecken 9 und 6 €. Über die Preise entscheidet der Rat.[[anfrage2022:10]] Was auf "
                "alten Wertkarten für das Freibad übrig ist, soll man sich auszahlen lassen können.[[sport2021:7]]"
            )),
            ChapterPart("Schulen und Vereine", (
                "Die Preise für eine Bahn sind seit 2009 gleich und steigen im Februar 2027 stark. Für die Schulen "
                "zahlt weiter die Stadt. Die Vereine zahlen ab Mai 2027 mehr selbst, den größten Teil "
                "übernimmt die Stadt. Der Rat stimmte dem am 21.12.2026 zu, das Protokoll "
                "steht noch aus. Für Schulen und Vereine zusammen gibt die Stadt rund 879.000 € mehr im Jahr "
                "aus.[[entgelte]]"
            )),
            ChapterPart("Was eine Bahn pro Stunde kostet", (
                "Die Preise gelten für Bahnen mit 25 Metern.[[entgelte]]"
            ), rows=(
                ("Bis Januar 2027", "21,40 €", "preise:1"),
                ("Ab Februar 2027", "54 €", "preise:1"),
                ("Im Flötenteichbad", "59 €", "preise:1"),
                ("Anteil der Vereine heute", "1 €", "entgelte"),
                ("Anteil der Vereine ab Mai 2027", "4 €", "entgelte"),
            )),
        ),
        sources=(
            ChapterSource("anfrage2022", ksinr=3934, title="Antwort der Stadt auf Einwohnerfragen, Oktober 2022"),
            _Q_SPORT2021,
            ChapterSource("entgelte", _M_ENTGELTE),
            ChapterSource("preise", _M_ENTGELTE, document_id=_D_PREISE, title="Alte und neue Preise für Bahnen und Becken"),
        ),
    ),
    Chapter(
        key="entscheidet",
        title="Wem die Bäder gehören",
        question="Wer baut, wer betreibt, wer entscheidet?",
        fact=("855.847", "Besuche in allen Bädern im Jahr 2025"),
        parts=(
            ChapterPart("Zwei Betriebe der Stadt", (
                "Dem Bäderbetrieb gehören die Gebäude, er baut auch das neue Bad. Die Bäderbetriebsgesellschaft "
                "mietet die Bäder und betreibt sie. Beide gehören der Stadt.[[plan2027:2]] Sie sollen zu einer "
                "Gesellschaft werden.[[zusammen]] Wann, ist offen: Vorher muss das Finanzamt sagen, was das für die "
                "Steuern bedeutet.[[neuaufstellung]] Die Grünen beantragten im November 2026, auch einen anderen Weg "
                "zu prüfen: die Gesellschaft in den Betrieb der Stadt einzugliedern.[[gruene2026]]"
            )),
            ChapterPart("Was der Rat entscheidet", (
                "Der Rat beschließt jedes Jahr den Plan mit allen Investitionen, vorher berät ihn der "
                "Finanzausschuss.[[plan2025]] Weil der Neubau so viel Aufmerksamkeit band, blieben nach Angaben der "
                "neuen Leitung dringende Reparaturen im OLantis liegen.[[bericht:2]]"
            )),
            ChapterPart("Wie viele Menschen kommen", (
                "2025 waren es über 8 Prozent mehr als im Jahr davor.[[lage:2]]"
            ), rows=(
                ("OLantis, Erlebnisbad", "493.377", "lage:3"),
                ("OLantis, Sauna", "128.349", "lage:3"),
                ("OLantis, Freibad", "48.582", "lage:3"),
                ("Hallenbad Eversten", "45.998", "lage:3"),
                ("Hallenbad Kreyenbrück", "36.843", "lage:3"),
                ("Alle Angebote zusammen", "855.847", "lage:3"),
            )),
        ),
        sources=(
            _Q_PLAN2027, _Q_ZUSAMMEN,
            ChapterSource("neuaufstellung", url=_PM_ZUSAMMEN, label="Stadt Oldenburg · 27.10.2026",
                          title="Stadt will ihre Bäder organisatorisch neu aufstellen"),
            ChapterSource("gruene2026", url=ris.file_url(316786), label="Fraktion Bündnis 90/Die Grünen · 18.11.2026",
                          title="Eingliederung der Bädergesellschaft prüfen, Antrag"),
            ChapterSource("plan2025", _M_PLAN_2025),
            _Q_BERICHT, _Q_LAGE,
        ),
    ),
)

# One question per vote whose debate names the parties' answers. No
# unambiguous answer in the minutes = no cell. On 30.06.2025 the finance
# committee and the council met on the same day; where a party answered in
# the committee, the cell points there.
_FRAGEN = (
    PartyQuestion("2019", "Große Lösung mit mehr Becken?", "angenommen, zwölf Gegenstimmen", (
        PartyAnswer("SPD", "yes", "gut für den Norden", 3175, 7),
        PartyAnswer("CDU", "yes", "mit SPD beantragt", 3175, 7),
        PartyAnswer("FDP", "yes", "acht Bahnen und Freibad", 3175, 8),
        PartyAnswer("Die Linke", "yes", "Bedarf ist da", 3175, 6),
        PartyAnswer("WFO-LKR", "yes", "breites Angebot", 3175, 8),
        PartyAnswer("Grüne", "no", "Betriebskosten unklar", 3175, 8),
    )),
    PartyQuestion("2022", "Festes Dach statt Cabriodach?", "angenommen, 14 Gegenstimmen", (
        PartyAnswer("SPD", "yes", "spart Energie", 3882, 10),
        PartyAnswer("Grüne", "yes", "mehr Solarstrom", 3882, 10),
        PartyAnswer("FDP", "yes", "Kosten und Energie", 3882, 11),
        PartyAnswer("CDU", "no", "Freibad geht verloren", 3882, 11),
        PartyAnswer("Die Linke", "no", "Cabriodach war Kompromiss", 3882, 11),
        PartyAnswer("Piraten", "no", "Bad zu groß geplant", 3882, 11),
    )),
    PartyQuestion("2023", "Erdwärme und Solarstrom für das Bad?", "angenommen, eine Enthaltung", (
        PartyAnswer("SPD", "yes", "zukunftssicher", 4097, 28),
        PartyAnswer("Grüne", "yes", "nötig fürs Klimaziel", 4097, 28),
        PartyAnswer("CDU", "yes", "trotz der Kosten", 4097, 29),
        PartyAnswer("Die Linke", "yes", "Konzept überzeugt", 4097, 29),
    )),
    PartyQuestion("2025", "Den teureren Plan mittragen?", "angenommen, vier Gegenstimmen", (
        PartyAnswer("SPD", "yes", "aus Fehlern lernen", 4552, 4),
        PartyAnswer("CDU", "yes", "sonst Bauruine", 4499, 24),
        PartyAnswer("Grüne", "yes", "Bau muss weitergehen", 4552, 4),
        PartyAnswer("Für Oldenburg", "yes", "Erdwärme weit vorbereitet", 4499, 25),
        PartyAnswer("FDP", "yes", "Bad wird gebraucht", 4552, 6),
        PartyAnswer("BSW", "no", "Kosten vervierfacht", 4552, 4),
    )),
    PartyQuestion("2025", "Auf Erdwärme und Solarmodule im Teich verzichten?", "abgelehnt", (
        PartyAnswer("CDU", "yes", "zwei Jahre Verzögerung", 4499, 24),
        PartyAnswer("BSW", "yes", "von Anfang an dagegen", 4552, 6),
        PartyAnswer("FDP", "partly", "erst Risiken klären", 4499, 24),
        PartyAnswer("SPD", "no", "langfristig denken", 4552, 4),
        PartyAnswer("Grüne", "no", "nötig fürs Klimaziel", 4499, 24),
        PartyAnswer("Für Oldenburg", "no", "Erdwärme sinnvoll", 4499, 25),
    )),
)

# What moved. All costs from the list of the city (293973, page 1); the losses
# from the annual accounts and, for 2026 to 2028, the plan for 2027 (page 4).
_VERSCHIEBUNGEN = (
    Shift("Wann es öffnen sollte", (
        ShiftStep("2019-01-14", "geplant im Januar 2019", 2024.0, "2023", matter_key=_M_STRATEGIE),
        ShiftStep("2021-09-08", "geplant im September 2021", 2024.1, "Ende 2023 oder Anfang 2024", ksinr=3626, page=6),
        ShiftStep("2023-04-12", "erwartet im April 2023", 2025.4, "Frühjahr 2025", ksinr=4113, page=4),
        ShiftStep("2024-12-30", "angekündigt Ende 2024", 2026.5, "Mai oder Juni 2026", source_url=_PM_2024),
        ShiftStep("2025-12-03", "geplant Ende 2025", 2027.9, "zweites Halbjahr 2027", source_url=_PLAN_2026),
        ShiftStep("2026-10-30", "geplant im Oktober 2026", 2028.1, "Ende 2027 oder Anfang 2028",
                  matter_key=_M_PLAN_2027),
    )),
    Shift("Was es kosten sollte", (
        ShiftStep("2018-09-30", "September 2018", 20.7, "20,7 Mio. €", source_url=_KOSTEN),
        ShiftStep("2021-03-31", "März 2021", 26.6, "26,6 Mio. €", source_url=_KOSTEN),
        ShiftStep("2022-02-28", "Februar 2022", 28.9, "28,9 Mio. €", source_url=_KOSTEN),
        ShiftStep("2022-12-31", "Dezember 2022", 44.9, "44,9 Mio. €", source_url=_KOSTEN),
        ShiftStep("2023-12-31", "Dezember 2023", 52.7, "52,7 Mio. €", source_url=_KOSTEN),
        ShiftStep("2024-11-30", "November 2024", 57.6, "57,6 Mio. €", source_url=_KOSTEN),
        ShiftStep("2025-05-31", "Mai 2025", 101.1, "101,1 Mio. €", source_url=_KOSTEN),
    ), kind="bars", bar_label="Kosten ohne Mehrwertsteuer",
       note="Seit Dezember 2022 mit dem Energiekonzept, seit Mai 2025 mit Campingplatz und Parkplätzen."),
    Shift("Verlust aller Bäder", (
        ShiftStep("2018-12-31", "2018", 2.5, "2,5 Mio. €", matter_key="v:19/0406"),
        ShiftStep("2020-12-31", "2020", 3.4, "3,4 Mio. €", matter_key="v:21/0510"),
        ShiftStep("2022-12-31", "2022", 4.8, "4,8 Mio. €", matter_key="v:23/0486"),
        ShiftStep("2023-12-31", "2023", 5.2, "5,2 Mio. €", matter_key="v:24/0455"),
        ShiftStep("2024-12-31", "2024", 5.7, "5,7 Mio. €", matter_key="v:25/0821"),
        ShiftStep("2025-12-31", "2025", 10.4, "10,4 Mio. €", matter_key=_M_ABSCHLUSS),
        ShiftStep("2026-12-31", "2026, erwartet", 7.9, "7,9 Mio. €", matter_key=_M_PLAN_2027),
        ShiftStep("2027-12-31", "2027, geplant", 9.6, "9,6 Mio. €", matter_key=_M_PLAN_2027),
        ShiftStep("2028-12-31", "2028, geplant", 13.9, "13,9 Mio. €", matter_key=_M_PLAN_2027),
    ), kind="bars", bar_label="Verlust aller Bäder im Jahr",
       note="Das neue Bad steckt schon vor der Eröffnung darin, mit Zinsen und Korrekturen am Wert."),
)

# What each party and group said over the years, each statement read at the
# page of the minutes behind it ([[ksinr:page]]). The group of the speaker is
# the one on the attendance list of that day.
_HALTUNGEN = (
    PartyStance("SPD", (
        "2019 setzte sie zusammen mit der CDU die große Lösung durch.[[3175:7]] Das Cabriodach hielt sie 2022 für "
        "überholt, weil es mehr Energie verbraucht.[[3882:10]] 2023 stimmte sie dem Energiekonzept zu.[[4097:28]] "
        "Den teureren Plan trug sie 2025 mit, an der Erdwärme wollte sie festhalten.[[4552:4]] Aus der Fraktion kamen "
        "im September 2025 auch Zweifel an der Bohrung.[[4441:10]] 2026 führte sie die Probleme auf kriminelles "
        "Verhalten einzelner Personen zurück[[4637:11]] und sprach von vielen Fehlern.[[4702:8]]")),
    PartyStance("CDU", (
        "2018 wollte sie ein neues Bad nur, wenn Eversten und Kreyenbrück bleiben.[[2917:6]] 2019 beantragte sie mit "
        "der SPD die große Lösung.[[3175:7]] Den Entwurf ohne Cabriodach lehnte sie 2022 ab, "
        "weil das Freibad verloren gehe.[[3882:11]] Dem Energiekonzept stimmte sie 2023 trotz der Kosten "
        "zu.[[4097:29]] 2025 trug sie den teureren Plan mit, damit keine Bauruine bleibt, wollte aber auf Erdwärme "
        "und Solarmodule im Teich verzichten.[[4499:24]] Sie forderte bezahlbaren Eintritt.[[4552:4]]")),
    PartyStance("Grüne", (
        "2019 war sie gegen die große Lösung, weil die Kosten für den Betrieb nicht bekannt seien.[[3175:8]] Den Neubau "
        "unterstützte sie nur mit erneuerbarer Energie.[[3184:24]] Das feste Dach begrüßte sie 2022, weil es mehr "
        "Solarstrom bringt.[[3882:10]] Dem Energiekonzept stimmte sie 2023 zu[[4097:28]] und hielt 2025 daran "
        "fest.[[4499:24]] Dem teureren Plan stimmte sie zu, damit der Bau weitergeht.[[4552:4]] Kraftwerke mit Gas "
        "seien keine Lösung auf Dauer.[[4416:14]] 2026 schlug sie vor, Aufträge für große Bauten in Stufen zu "
        "vergeben.[[4637:11]]")),
    PartyStance("BSW", (
        "2025 lehnte sie den teureren Plan ab[[4552:4]] und wollte wie die CDU auf Erdwärme und Solarmodule im Teich "
        "verzichten.[[4552:6]] Das alte Freibad aufzugeben nannte sie einen Fehler.[[4499:24]] Das neue Bad verteidigte "
        "sie trotzdem: Es sei kein Wellnessbad.[[4388:9]] Im Februar 2026 war sie "
        "gegen das Geld für den Bau.[[4726:12]] Die Kosten seien vor allem durch Sonderwünsche der Grünen gestiegen, "
        "sagte sie im Juni 2026.[[4692:16]]")),
    PartyStance("FDP", (
        "2018 begrüßte sie den Plan, im Norden neu zu bauen und das Freibad zu behalten.[[2917:7]] 2019 war sie für die große "
        "Lösung; das Solebad könne auch ein privater Investor bauen.[[3175:8]] 2022 stimmte "
        "sie dem festen Dach zu[[3882:11]] und wollte in der Gruppe mit Volt Preise, die sich alle leisten können.[[3889:10]] Den teureren Plan "
        "trug sie 2025 mit.[[4552:6]] Vor einem Verzicht auf die Erdwärme wollte sie erst die Risiken "
        "klären,[[4499:24]] später war sie skeptisch, ob sich die Bohrung lohnt.[[4441:11]] 2026 fragte sie, ob eine "
        "Person an der Spitze der Bäder genügt.[[4708:11]]")),
    PartyStance("Für Oldenburg", (
        "2025 stimmte sie dem teureren Plan zu. Die Erdwärme hielt sie für sinnvoll, Solarmodule im Teich für "
        "kritisch, den Abriss des Freibads für einen Fehler.[[4499:25]] Zwei kleinere Bäder in den Stadtteilen wären "
        "sinnvoller gewesen.[[4388:9]] 2026 widersprach sie der SPD: Alles auf eine "
        "einzelne Person zu schieben greife zu kurz.[[4637:12]] Im August 2026 sprach sie von einer wirtschaftlichen "
        "Katastrophe.[[4702:8]]")),
    PartyStance("AfD", (
        "2018 sollten Schwimmkurse und Zeiten für Vereine Vorrang vor einem Gesundheitsbad haben.[[2917:7]] 2025 "
        "zweifelte sie am Nutzen des Energiekonzepts für das Klima und bemängelte, dass niemand die Kosten "
        "überwacht habe.[[4499:25]]")),
    PartyStance("Die Linke", (
        "2017 schlug sie vor, das Freibad mit einem Cabriodach zu überdecken.[[2623:5]] 2019 unterstützte sie in der Gruppe mit "
        "den Piraten die große Lösung.[[3175:6]] 2022 wollte sie das Cabriodach behalten[[3882:11]] und den "
        "Abriss des Freibads vorerst stoppen.[[3889:9]] Dem Energiekonzept stimmte sie 2023 zu, obwohl sie gegen den "
        "Neubau gewesen sei.[[4097:29]]")),
    PartyStance("Piraten", (
        "2022 nannten sie das Bad zu groß geplant[[3882:11]] und regten an, das Projekt zu "
        "überdenken.[[3931:8]] Das Freibad wollten sie erhalten und ein Hallenbad an "
        "anderer Stelle bauen.[[3889:10]] 2023 kritisierten sie die Entwicklung der Kosten.[[4097:29]]")),
    PartyStance("WFO-LKR", (
        "2018 warnte sie, eine große Lösung erhöhe den Zuschuss deutlich.[[2917:7]] 2019 war sie trotzdem dafür. "
        "Den höheren Zuschuss nannte sie eine Herausforderung, aber "
        "verkraftbar.[[3175:8]]")),
)

THEMENAKTE = Themenakte(
    key=KEY,
    page_slug=KEY,
    title="Flötenteichbad",
    description=(
        "Gesamtakte zum Flötenteichbad, dem neuen Sport- und Gesundheitsbad im Norden Oldenburgs: Bäderstrategie, "
        "Neubau und Abriss des Freibads, Kosten, Bauzeit, Energiekonzept mit Erdwärme und Solarstrom, Bäderbetrieb "
        "und Bäderbetriebsgesellschaft mit Wirtschaftsplänen und Jahresabschlüssen, Stadtteilbäder Eversten und "
        "Kreyenbrück, Entgelte. Die Schule am Flötenteich (IGS) und ihre Sporthalle gehören nicht dazu."
    ),
    public_description=(
        "Flötenteichbad in Oldenburg: wann das neue Bad öffnet, was es kostet, was es dort gibt und warum der Bau "
        "so lange dauert."
    ),
    public_lead="Ein Bad für das ganze Jahr am Flötenteich, mit Becken drinnen und draußen.",
    public_summary=(
        "Das alte Freibad ist abgerissen, an seiner Stelle baut die Stadt das neue Bad. Es soll Ende 2027 oder "
        "Anfang 2028 öffnen, später als geplant, und wird viel teurer: 2025 stellte sich heraus, dass vieles nicht "
        "eingerechnet war. Gegen den früheren Geschäftsführer der Bäder wurde wegen Bestechlichkeit ermittelt.",
    ),
    public_blocks=(
        TextBlock(
            "Was es dort gibt",
            "Ein Becken mit neun Bahnen, Becken zum Schwimmenlernen, ein Solebecken, eine Sauna und mehrere Becken "
            "draußen am Wasser.",
            chapter="bad",
        ),
        TextBlock(
            "Warum es teurer wird",
            "Die Baupreise stiegen, das Energiekonzept kam dazu, und in der ersten Rechnung fehlten viele "
            "Arbeiten.",
            chapter="kosten",
        ),
        TextBlock(
            "Womit geheizt wird",
            "Zuerst mit Gas. Die geplante Erdwärme braucht noch eine Genehmigung und wird zur Eröffnung nicht fertig.",
            chapter="energie",
        ),
        TextBlock(
            "Worüber gestritten wird",
            "Ob der Abriss des Freibads ein Fehler war und ob sich die Erdwärme lohnt. CDU und BSW wollten 2025 auf "
            "sie verzichten, die Mehrheit im Rat nicht.",
            chapter="freibad",
        ),
    ),
    facts=(
        Fact("Bauherr", "Bäderbetrieb der Stadt Oldenburg", _M_NEUBAU, source_label="Vorlage 19/0832"),
        Fact("Betreiberin", "Bäderbetriebsgesellschaft Oldenburg", _M_ZUSAMMEN, source_label="Vorlage 26/0738"),
        Fact("Entwurf", "Geising + Böker", _M_ENTWURF, source_label="Vorlage 22/0488"),
        Fact("Baufirma", "Ludwig Freytag, Oldenburg", source_url=_PM_DICHTFEST,
             source_label="Mitteilung der Stadt, 08.05.2025"),
        Fact("Sportbecken", "25 Meter, neun Bahnen", _M_NEUBAU, source_label="Vorlage 19/0832"),
        Fact("Baubeginn", "9. Februar 2024", source_url=_PM_2024, source_label="Mitteilung der Stadt, 30.12.2024"),
    ),
    chapters=_KAPITEL,
    chapters_checked="2026-12-22",
    party_questions=_FRAGEN,
    shifts=_VERSCHIEBUNGEN,
    stances=_HALTUNGEN,
    key_figures=(
        KeyFigure(
            value="101", unit="Mio. €",
            label="kostet das ganze Projekt ohne Mehrwertsteuer",
            matter_key=_M_PLAN_2025, document_id=_D_BERICHT, page=2, from_report=True, kind="shares",
            source_note="Neue Berechnung vom Mai 2025",
            parts=(
                FigurePart("Bad", 82.2, "82,2 Mio. €"),
                FigurePart("Energie", 12.4, "12,4 Mio. €"),
                FigurePart("Campingplatz und Parkplätze", 6.4, "6,4 Mio. €"),
            ),
        ),
        KeyFigure(
            value="72", unit="%",
            label="des Bads waren Ende 2025 fertig",
            matter_key=_M_ABSCHLUSS, document_id=_D_LAGE, page=5, from_report=True, kind="shares",
            source_note="Lagebericht für 2025",
            parts=(
                FigurePart("fertig", 72, "72 %"),
                FigurePart("offen", 28, "28 %"),
            ),
        ),
        KeyFigure(
            value="10,4", unit="Mio. €",
            label="Verlust machten alle Bäder der Stadt 2025",
            matter_key=_M_ABSCHLUSS, kind="bars",
            source_note="Jahresabschlüsse 2018 und 2025",
            parts=(
                FigurePart("2018", 2.5, "2,5 Mio. €", "v:19/0406"),
                FigurePart("2025", 10.4, "10,4 Mio. €"),
            ),
        ),
        KeyFigure(
            value="54", unit="€",
            label="kostet eine Bahn pro Stunde ab Februar 2027",
            matter_key=_M_ENTGELTE, document_id=_D_PREISE, page=1, kind="bars",
            source_note="Preise für Schulen und Vereine, 25-Meter-Bahn",
            parts=(
                FigurePart("seit 2009", 21.4, "21,40 €"),
                FigurePart("ab 2027", 54, "54 €"),
            ),
        ),
    ),
    phases=(
        Phase("Ja zum Neubau", matter_key=_M_NEUBAU, date="2019-11-25"),
        Phase("Entwurf ohne Cabriodach", matter_key=_M_ENTWURF, date="2022-07-11"),
        Phase("Baubeginn", date="2024-02-09", source_url=_PM_2024),
        Phase("Kosten neu berechnet", matter_key=_M_PLAN_2025, date="2025-06-30",
              status="Im Bau, Eröffnung verschoben"),
        Phase("Eröffnung", plan="Ende 2027 oder Anfang 2028"),
        Phase("Erdwärme", plan="Genehmigung offen"),
    ),
    images=(_BILD_SEESEITE, _BILD_EINGANG, _BILD_LUFT, _BILD_FREIBAD),
    title_image=0,
    track_label="Flötenteichbad",
    site=_LAGE,
    debate=Debate(
        ksinr=4499, top="14.2", matter_key=_M_PLAN_2025,
        positions=(
            DebatePosition(
                "SPD", "",
                "Warum manches in der Beschreibung der Arbeiten fehlte, lasse sich nicht mehr erklären. Entscheidend sei, "
                "dass das Bad rechtzeitig fertig werde."),
            DebatePosition(
                "BSW", "",
                "Das gut besuchte Freibad aufzugeben sei ein Fehler gewesen. Verantwortlich sei vor allem die frühere "
                "Geschäftsführung, versagt hätten aber auch andere. Erdwärme und schwimmende Solaranlage seien "
                "Prestigeprojekte."),
            DebatePosition(
                "FDP/Volt", "",
                "Vor einem Verzicht auf die Erdwärme müsse geklärt werden, was das kostet und wie lange es den Bau "
                "aufhält."),
            DebatePosition(
                "CDU", "dafür",
                "Ohne Ja zum Plan bleibe eine Bauruine. Auf Erdwärme und schwimmende Solaranlage solle der Rat verzichten, "
                "allein die Erdwärme verzögere alles um zwei Jahre."),
            DebatePosition(
                "Bündnis 90/Die Grünen", "",
                "Dem Neubau hätten sie nur zugestimmt, weil er möglichst klimaneutral laufen soll. Auch der Erhalt des alten "
                "Bads hätte Millionen gekostet. Künftig brauche es Fachleute von außen und mehr Kontrolle."),
            DebatePosition(
                "AfD", "",
                "Für das Klima mache das Energiekonzept kaum einen Unterschied. Es fehle an Kontrolle der Kosten."),
            DebatePosition(
                "Für Oldenburg", "dafür",
                "Die Erdwärme sei weit vorbereitet und senke auf Dauer die Kosten. Die schwimmende Solaranlage sei wegen des "
                "Naturschutzes kritisch, der Abriss des Freibads ein Fehler gewesen."),
        ),
    ),
    beispielfragen=(
        "Wann öffnet das neue Flötenteichbad in Oldenburg?",
        "Warum ist das Flötenteichbad so viel teurer geworden?",
        "Was gibt es im neuen Flötenteichbad?",
    ),
    beispielfragen_kurz=(
        "Wann öffnet das Bad?",
        "Warum wird es teurer?",
        "Was gibt es dort?",
    ),
    frage_zu="zum Flötenteichbad",
    aliases=("Flötenteichbad", "Sport- und Gesundheitsbad", "Freibad Flötenteich", "Freibad am Flötenteich"),
    default_subtopic="neubau",
    min_year=2006,
    subtopics=(
        Subtopic(
            key="energie",
            label="Energiekonzept und Erdwärme",
            short_label="Energie",
            matter_patterns=(r"energiekonzept|geotherm|erdwärme|wärmepumpe|lärmschutzw|floating",),
            query_patterns=(r"energie|geotherm|erdwärme|heiz|klima|solar|photovoltaik",),
        ),
        Subtopic(
            key="gelaende",
            label="Bebauungsplan, Bäume und Campingplatz",
            short_label="Gelände",
            matter_patterns=(r"bebauungsplan|bauleitplanung|flächennutzungsplan|baum|neuplanung|parkpl|stellpl|camping",),
            query_patterns=(r"baum|bäume|parkpl|liegewiese|camping|wallheck",),
        ),
        Subtopic(
            key="neubau",
            label="Neubau, Kosten und Zeitplan",
            short_label="Neubau",
            matter_patterns=(
                r"sport-?\s?(?:und|u\.)\s+(?:gesundheits|freizeit)bad|akteneinsicht|neubau|anpassung\s+wirtschaftsplan\s+2025"
                r"|flötenteichbad|bad\s+(?:am\s+)?flötenteich",
            ),
            query_patterns=(r"neubau|kosten|eröffn|wann|fertig|teuer|bad",),
        ),
        Subtopic(
            key="baeder",
            label="Bäderstrategie, Stadtteilbäder, Pläne und Preise",
            short_label="Bäder der Stadt",
            matter_patterns=(r"bäder|bad|schwimm|tarif|eintritt|sauna|entgelt",),
            query_patterns=(r"eversten|kreyenbrück|stadtteilbad|eintritt|preis|olantis|sauna|schwimmkurs|verlust|zuschuss",),
        ),
    ),
    entity_slugs=(
        "sport-und-gesundheitsbad-am-floetenteich",
        "sport-und-gesundheitsbad-floetenteich",
        "floetenteichbad",
    ),
    hide_related_slugs=("fridays-for-future", "propeller"),
    matter_title_patterns=(
        r"sport-?\s?(?:und|u\.)\s+(?:gesundheits|freizeit)bad",
        r"flötenteichbad|(?:frei|schwimm|hallen)bad\s+(?:am\s+)?flötenteich|bäder(?:neubau)?\s+am\s+flötenteich",
        r"bäderlandschaft|bäderkonzept|bäderstrategie|saunastrategie|stadtteilbäder|städtischen\s+bäder",
        r"bäderbetrieb",
        r"hallenbad(?:es)?\s+(?:eversten|kreyenbrück)|schwimmbäder\s+kreyenbrück|oldenburger\s+schwimmbädern",
        r"neuplanung\s+des\s+flötenteichs|(?:bebauungsplan\s+864|bauleitplanung\s+flötenteich)",
        r"schwimmbad\s+btb|lärmschutzwände\s+an\s+der\s+nordtangente",
    ),
    exclude_matter_patterns=(
        r"nutzungsverträgen\s+mit\s+den\s+schwimmsport",
        r"ausschuss\s+für\s+integration",
        r"igs\s+flötenteich|schule\s+am\s+flötenteich|sporthalle|kunstrasen",
        r"umbesetzung\s+von\s+gremien",
    ),
    key_matter_keys=(
        _M_STRATEGIE,
        _M_NEUBAU,
        _M_ENTWURF,
        _M_ENERGIE,
        _M_BPLAN,
        _M_PLAN_2025,
        _M_ABSCHLUSS_BBO,
        _M_ZUSAMMEN,
        _M_PLAN_2027,
        _M_ENTGELTE,
        _M_STADTTEILE,
    ),
    stations=(
        (_M_STRATEGIE, "Rat will ein Bad für das ganze Jahr im Norden"),
        (_M_NEUBAU, "Becken und Ausstattung festgelegt"),
        (_M_ENTWURF, "Entwurf mit festem Dach und Solarmodulen"),
        (_M_ENERGIE, "Erdwärme und Solarstrom beschlossen"),
        (_M_PLAN_2025, "Mehr Geld, nachdem die Kosten neu berechnet wurden"),
        (_M_ABSCHLUSS_BBO, "Keine Entlastung für den früheren Geschäftsführer"),
        (_M_ZUSAMMEN, "Bäderbetrieb und Bädergesellschaft sollen eins werden"),
    ),
    press_title_patterns=(
        r"flötenteichbad|gesundheitsbad|bäderbetrieb|(?:frei|hallen)bad|stadtteilb(?:ad|äder)|bäder\s+(?:auf|organisatorisch)"
        r"|bädersanierung|floating",
    ),
    speech_mention_patterns=(
        r"flötenteichbad", r"(?:sport-?\s?und\s+)?gesundheitsbad", r"bäderbetrieb", r"(?:frei|hallen)bad",
        r"stadtteilb(?:ad|äder)", r"bäderstrategie",
    ),
    speech_sql_hints=("flötenteich", "gesundheitsbad", "bäderbetrieb", "freibad", "hallenbad", "stadtteilb", "bäderstrategie"),
    query_positive_patterns=(r"flötenteichbad|gesundheitsbad|(?:frei)?bad\s+(?:am\s+)?flötenteich",),
    query_hint_patterns=(r"freibad|hallenbad|schwimmbad|bäderbetrieb|stadtteilbad",),
)
