"""Curated dossier: the tree protection statute (Baumschutzsatzung), content only.

Held against minutes, templates, attachments and the city's press releases on
22.12.2026, statement by statement.

Read at the sources and worth knowing before changing anything here:

- The administration's report on the first year (26/0595) says the statute
  came into force on 1 July 2025. It did on 19 July 2025 (official gazette
  18.07.2025, press release of the same day, template 25/0872). The page uses
  the latter.
- The report counts 118 closed procedures, but 99 approvals and 15 refusals.
  The page names the two outcomes, not the total.
- Two numbers exist for the signatures of spring 2024: "more than 4,000"
  (25/0387) and "almost 6,000" (strategy, page 22). The page says "several
  thousand".
- The proposals of 2026 to change the statute were taken off the agenda or
  postponed every time (4665, 4695, 4666, 4667); nothing is decided.

Left out on purpose: the date of the first referendum (only newspapers name
the day), the opening steps for single protected trees (only the changes of
that statute are in scope) and tree felling at single building sites.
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

KEY = "baumschutzsatzung"

_PRESSE = "https://www.oldenburg.de/metanavigation/presse/pressemitteilung/news/"
_PM_BESCHLUSS = _PRESSE + "oldenburg-bekommt-eine-baumschutzsatzung.html"  # 01.07.2025
_PM_IN_KRAFT = _PRESSE + "baumschutzsatzung-tritt-am-19-juli-in-kraft.html"  # 18.07.2025
_PM_BEGEHREN = _PRESSE + "stadt-bereitet-buergerentscheid-zur-baumschutzsatzung-vor.html"  # 02.12.2025
_PM_ABSTIMMUNG = (
    _PRESSE + "buergerentscheid-zur-baumschutzsatzung-letzte-infos-vor-der-abstimmung-am-sonntag.html"
)  # 18.02.2026
_PM_ERGEBNIS = (
    _PRESSE + "buergerentscheid-zur-baumschutzsatzung-wahlausschuss-bestaetigt-ergebnis.html"
)  # 24.02.2026
_PM_JAHR = _PRESSE + "baumschutzsatzung-hat-sich-im-ersten-jahr-bewaehrt.html"  # 13.08.2026

_M_STRATEGIE_2021 = "t:baumerhalt und stadtgrünstrategie|spd fraktion|2021-05-25"
_M_AUFTRAG_2024 = "t:baumerhalt und entwicklungsstrategie auf den weg bringen und konsequent umsetzen"
_M_SATZUNG = "v:25/0387"
_M_STRATEGIE = "v:25/0388"
_M_BEGEHREN = "v:25/0872"
_M_KRONEN = "v:26/0446"
_M_JAHR = "v:26/0595"
_M_AENDERUNG = "v:26/0613"

_D_SATZUNG = 293488  # the text the council decided on, attachment to 25/0387
_D_BEGRUENDUNG = 293489
_D_ZETTEL = 278068  # photos of the posters, evenings of February and March 2024, handwriting
_D_ENTWURF = 289631  # the draft of March 2025, attachment to 25/0124
_D_STRATEGIE = 293180
_D_KOSTEN = 293203
#: All 487 statements with the answers of the administration. "Knapp 200 im
#: gleichen Wortlaut": the item "Hoher Bürokratieaufwand" of the shared list
#: stands under 193 numbers of the 133 pages (counted 22.12.2026).
_D_SYNOPSE = 293493

# Sources several chapters cite.
_Q_SATZUNG = ChapterSource("satzung", _M_SATZUNG, document_id=_D_SATZUNG,
                           title="Satzungstext, Anlage zum Beschluss des Rates")
_Q_BEGRUENDUNG = ChapterSource("begruendung", _M_SATZUNG, document_id=_D_BEGRUENDUNG,
                               title="Begründung der Satzung")
_Q_VORLAGE = ChapterSource("vorlage", _M_SATZUNG)
_Q_SYNOPSE = ChapterSource("synopse", _M_SATZUNG, document_id=_D_SYNOPSE,
                           title="Alle Stellungnahmen mit Antwort der Verwaltung")
_Q_STRATEGIE = ChapterSource("strategie", _M_STRATEGIE, document_id=_D_STRATEGIE,
                             title="Baumerhalt- und Entwicklungsstrategie")
_Q_JAHR = ChapterSource("jahr", _M_JAHR)
_Q_AENDERUNG = ChapterSource("aenderung", _M_AENDERUNG)
_Q_RAT2021 = ChapterSource("rat2021", ksinr=3708, title="Baumerhalt- und Stadtgrünstrategie, Beschluss")
_Q_RAT2024 = ChapterSource("rat2024", ksinr=4297,
                           title="Baumerhalt- und Entwicklungsstrategie auf den Weg bringen, Beschluss")
_Q_RAT2025 = ChapterSource("rat2025", ksinr=4499, title="Baumschutzsatzung, Beschluss")
_Q_ASUK0625 = ChapterSource("ausschuss0625", ksinr=4439, title="Baumschutzsatzung, Vorberatung")
_Q_ASUK0325 = ChapterSource("ausschuss0325", ksinr=4436, title="Einleitung des Verfahrens für die Satzung")
# The minutes of 10.09.2026 came out after 90 days, too late for the daily
# reader of minutes: linked by their document until the store has them.
_PR_ASUK0926 = ris.file_url(317863)
_Q_ASUK0926 = ChapterSource("ausschuss0926", url=_PR_ASUK0926,
                            label="Protokoll · Ausschuss für Stadtgrün, Umwelt und Klima · 10.09.2026",
                            title="Änderungen der Baumschutzsatzung, zurückgezogen")
_Q_RAT2026 = ChapterSource("rat2026", ksinr=4702, title="Kompensation bei städtischen Baumfällungen, Beschluss")

# Title picture and two more freely licensed photos (council/themenbilder/
# QUELLEN.md); the stumps are the city's own photo in the strategy, page 12.
_BILD_EICHE = DossierImage(
    0, 0, "Eine große Eiche auf der Wiese im Oldenburger Schlossgarten, dahinter weitere alte Bäume",
    file="baumschutz-schlossgarten-2025",
    credit="Foto: JoachimKohler-HB, CC BY-SA 4.0",
    credit_url="https://commons.wikimedia.org/wiki/File:B%C3%A4ume_im_Schlossgarten_Oldenburg_i._O._(2025).jpg",
    caption="Schlossgarten")
_BILD_STUEMPFE = DossierImage(
    _D_STRATEGIE, 12, "Stümpfe mehrerer gefällter Eichen auf einer Wiese neben einer Halle",
    clip=(0.2333, 0.149, 0.7667, 0.4314),
    credit="Foto: Stadt Oldenburg, aus der Strategie von 2025",
    caption="Gefällte Eichen")
_BILD_EVERSTEN = DossierImage(
    0, 0, "Ein Weg mit Herbstlaub zwischen hohen Bäumen im Eversten Holz",
    file="baumschutz-eversten-holz-2024",
    credit="Foto: Bernd Blaseio, CC0, Ausschnitt",
    credit_url="https://commons.wikimedia.org/wiki/File:Eversten_Holz_im_November_2024.jpeg",
    caption="Eversten Holz")
_BILD_MAMMUTBAUM = DossierImage(
    0, 0, "Blick am Stamm eines Mammutbaums hinauf in die Krone",
    file="baumschutz-mammutbaum-2017",
    credit="Foto: Firetrucker79, CC BY-SA 4.0",
    credit_url="https://commons.wikimedia.org/wiki/File:Mammutbaum_Oldenburg.jpg",
    caption="Mammutbaum")

_KAPITEL = (
    Chapter(
        key="schutz",
        title="Was die Satzung schützt",
        question="Welche Bäume sind geschützt, und was ist verboten?",
        image=_BILD_STUEMPFE,
        parts=(
            ChapterPart("Geschützte Bäume", (
                "Geschützt sind Laubbäume sowie Eiben, Lärchen und Kiefern, deren Stamm in einem "
                "Meter Höhe mindestens 100 Zentimeter Umfang hat.[[satzung:1]] Eine Birke "
                "braucht dafür im Mittel 38 Jahre, eine Buche 59, eine Eiche "
                "79.[[ausschuss0325:56]] Bei mehrstämmigen "
                "Bäumen zählt die Summe der Stämme, wenn einer davon mindestens 30 Zentimeter "
                "Umfang hat. Ersatzbäume sind unabhängig von ihrer Größe geschützt.[[satzung:2]] "
                "Das gilt im ganzen Stadtgebiet, auf privaten wie auf öffentlichen "
                "Flächen.[[begruendung:3]] Vorher war ein Baum nur geschützt, wenn das "
                "Naturschutzrecht oder ein Bebauungsplan es vorsah; in den meisten Bebauungsplänen "
                "fehlen solche Vorgaben.[[strategie:9]]"
            )),
            ChapterPart("Was nicht unter die Satzung fällt", (
                "Ausgenommen sind Obstbäume außer Walnuss, Esskastanie und Baumhasel, dazu Wald und "
                "Bäume in Baumschulen und Gärtnereien. Bäume, die schon das Naturschutzrecht oder "
                "ein Bebauungsplan schützt, behalten ihren eigenen Schutz.[[satzung:2]] Fichten und "
                "andere Nadelbäume fehlen, weil sie das Ortsbild nach Ansicht der Verwaltung nicht "
                "maßgeblich prägen.[[begruendung:3]]"
            )),
            ChapterPart("Was verboten ist und was erlaubt bleibt", (
                "Verboten ist es, einen geschützten Baum zu beseitigen, zu zerstören oder zu "
                "beschädigen, etwa ihn zu kappen oder den Boden über den Wurzeln zu "
                "versiegeln.[[satzung:2]] Der geschützte Wurzelbereich reicht anderthalb Meter über "
                "die Krone hinaus.[[begruendung:3]] Erlaubt bleiben sachgerechte Pflege, das "
                "Entfernen abgestorbener Äste und der Schnitt von Formgehölzen. Bei akuter Gefahr "
                "darf sofort gehandelt werden; die Stadt muss spätestens am nächsten Werktag davon "
                "erfahren.[[satzung:3]] Wer lebende Äste kürzen will, die dicker als fünf Zentimeter "
                "sind, braucht eine Ausnahme.[[jahr]]"
            )),
        ),
        sources=(_Q_SATZUNG, _Q_ASUK0325, _Q_BEGRUENDUNG, _Q_STRATEGIE, _Q_JAHR),
    ),
    Chapter(
        key="antrag",
        title="Einen Baum fällen",
        question="Wie bekommt man eine Genehmigung, und was kostet sie?",
        fact=("25 €", "kostet ein Antrag, auch für mehrere Bäume"),
        parts=(
            ChapterPart("Der Antrag", (
                "Wer einen geschützten Baum fällen will, beantragt schriftlich und mit Begründung eine "
                "Ausnahme. Baumart, Stammumfang und Standort gehören dazu, der Standort in einem "
                "Lageplan.[[satzung:4]] Ein Antrag kostet 25 €, auch für "
                "mehrere Bäume; die Beratung ist kostenlos.[[aenderung]] Die Stadt muss die Ausnahme "
                "erteilen, wenn der Baum Menschen oder wertvolle Sachen gefährdet und sich das nicht "
                "mit zumutbarem Aufwand anders beheben lässt.[[satzung:3]] Dasselbe gilt, wenn er "
                "mit zumutbarem Aufwand nicht mehr zu erhalten ist oder ein zulässiges Bauvorhaben "
                "nicht um ihn herum geplant werden kann.[[satzung:4]]"
            )),
            ChapterPart("Ersatz oder Zahlung", (
                "Neue Bäume kommen auf dasselbe Grundstück, in Ausnahmefällen auf ein anderes in "
                "Oldenburg.[[satzung:5]] Geht beides nicht, sind 1.500 € je fehlendem Baum fällig. "
                "Das Geld ist zweckgebunden, vor allem für neue Bäume und für den Erhalt "
                "vorhandener. Auch wer ohne Genehmigung fällt, muss Ersatz pflanzen oder "
                "zahlen.[[satzung:6]] Dazu kann ein Bußgeld von bis zu 25.000 € "
                "kommen.[[satzung:7]]"
            )),
            ChapterPart("Wie viele Bäume nachgepflanzt werden", (
                "Als Ersatz zählen standortgerechte Laubbäume mit mindestens 20 bis 25 Zentimetern "
                "Stammumfang. Fehlt der Platz, genügt die halbe Zahl mit 30 bis 35 Zentimetern. Ist "
                "ein Baum von selbst abgestorben oder im Sturm umgestürzt, muss niemand "
                "nachpflanzen.[[satzung:5]]"
            ), rows=(
                ("Stammumfang 100 bis 120 cm", "1 Ersatzbaum", "satzung:5"),
                ("über 120 bis 170 cm", "2 Ersatzbäume", "satzung:5"),
                ("über 170 bis 220 cm", "3 Ersatzbäume", "satzung:5"),
                ("je weitere angefangene 50 cm", "1 Ersatzbaum mehr", "satzung:5"),
            )),
        ),
        sources=(_Q_SATZUNG, _Q_AENDERUNG),
    ),
    Chapter(
        key="erstesjahr",
        title="Das erste Jahr in Zahlen",
        question="Wie viele Anträge gab es, und wie schnell entschied die Stadt?",
        fact=("270", "Bäume in 127 Anträgen"),
        parts=(
            ChapterPart("Wer Anträge stellte", (
                "Im ersten Jahr gingen 127 Anträge für 270 Bäume ein: 92 von Privatpersonen, 18 von "
                "Unternehmen, 10 von öffentlichen Trägern und 7 von der Stadt selbst. Nach "
                "höchstens fünf Arbeitstagen waren 100 davon entschieden, fünf Verfahren dauerten länger "
                "als 16 Tage. Sechsmal wurde ein Härtefall anerkannt.[[jahr]] Nur in vier Fällen "
                "wurde gezahlt statt gepflanzt,[[aenderung]] zusammen 11.000 €.[[jahr]] Vor dem Beschluss "
                "hatte die Verwaltung Vergleichswerte genannt, die auf mehrere Hundert Anträge pro Jahr "
                "hindeuteten.[[synopse:77]]"
            )),
            ChapterPart("Was die Verwaltung daraus schließt", (
                "Verzögerungen gab es nach dem Bericht vor allem, wenn Fotos, Baumart oder Lageplan "
                "fehlten. Ein Teil der Bevölkerung habe die Satzung als Verbot der Gartenpflege "
                "missverstanden. "
                "Mehrere Fällungen ohne Genehmigung wurden festgestellt. Ab Herbst 2026 sollte ein "
                "Online-Assistent durch den Antrag führen, über Gefahrenbäume will die Stadt in der "
                "Regel binnen 24 Stunden entscheiden. Geändert werden müsse die Satzung dafür "
                "nicht.[[jahr]]"
            )),
        ),
        sources=(_Q_JAHR, _Q_AENDERUNG, _Q_SYNOPSE),
    ),
    Chapter(
        key="entscheid",
        title="Der Bürgerentscheid 2026",
        question="Warum gilt die Satzung weiter, obwohl eine Mehrheit dagegen stimmte?",
        fact=("22.02.2026", "Bürgerentscheid"),
        parts=(
            ChapterPart("Das Bürgerbegehren", (
                "Am 21.08.2025, gut einen Monat nach dem Inkrafttreten, wurde ein Bürgerbegehren zur "
                "Aufhebung der Satzung angezeigt. Bis zum 20.10.2025 kamen 13.068 gültige "
                "Unterschriften zusammen, nötig waren 10.138.[[begehren]] Der Verwaltungsausschuss "
                "erklärte das Begehren am 01.12.2025 für zulässig.[[pmbegehren]] Einen Flyer der Stadt "
                "mit Argumenten beider Seiten, den die Grünen beantragt hatten, lehnte der "
                "Ausschuss für Allgemeine Angelegenheiten ab.[[ausschuss1225:5]] Für die "
                "Durchführung plante die Stadt 160.000 € ein.[[pmbegehren]]"
            )),
            ChapterPart("Die Abstimmung", (
                "Die Frage am 22.02.2026 lautete: „Sind Sie dafür, dass die Baumschutzsatzung der "
                "Stadt Oldenburg aufgehoben wird?“ 27,24 Prozent der Stimmberechtigten nahmen teil, "
                "60,58 Prozent der gültigen Stimmen lauteten Ja.[[ergebnis]] Abstimmen durfte, wer "
                "mindestens 16 Jahre alt ist, die deutsche oder eine andere EU-Staatsangehörigkeit "
                "hat und seit drei Monaten in Oldenburg gemeldet ist.[[ablauf]]"
            )),
            ChapterPart("Warum die Satzung bleibt", (
                "Eine Mehrheit allein reicht nicht: Die Ja-Stimmen müssen mindestens 20 Prozent der "
                "Wahlberechtigten der letzten Kommunalwahl ausmachen.[[ablauf]] Diese Zahl wurde "
                "verfehlt, die Satzung blieb bestehen.[[ergebnis]] Als der Rat tags darauf über das "
                "Stadion stritt, verwies die CDU auf die Mehrheit der Teilnehmenden gegen die "
                "Satzung.[[rat0226:21]]"
            )),
        ),
        sources=(
            ChapterSource("begehren", _M_BEGEHREN),
            ChapterSource("pmbegehren", url=_PM_BEGEHREN, label="Stadt Oldenburg · 02.12.2025",
                          title="Stadt bereitet Bürgerentscheid zur Baumschutzsatzung vor"),
            ChapterSource("ausschuss1225", ksinr=4511, title="Durchführung des Bürgerentscheids, Beschluss"),
            ChapterSource("ablauf", url=_PM_ABSTIMMUNG, label="Stadt Oldenburg · 18.02.2026",
                          title="Letzte Infos vor der Abstimmung am Sonntag"),
            ChapterSource("ergebnis", url=_PM_ERGEBNIS, label="Stadt Oldenburg · 24.02.2026",
                          title="Wahlausschuss bestätigt Ergebnis"),
            ChapterSource("rat0226", ksinr=4625, title="Debatte zur Bürgerbefragung über das Stadion"),
        ),
    ),
    Chapter(
        key="aenderungen",
        title="Was geändert werden sollte",
        question="Welche Vorschläge gab es, und was wurde daraus?",
        fact=("10.09.2026", "beide Änderungsanträge zurückgezogen"),
        parts=(
            ChapterPart("Vorschlag von SPD und BSW", (
                "SPD und BSW beantragten im Mai 2026, kleinere Ersatzbäume zuzulassen und die Zahlung "
                "zu senken. Außerdem sollte die Satzung Härtefälle ausdrücklich nennen. Die "
                "Verwaltung hielt das meiste für schon gängige Praxis und die vorgeschlagene Zahlung "
                "für deutlich zu niedrig: Ein neuer Baum koste mit Pflanzung und Pflege etwa "
                "1.500 €.[[aenderung]]"
            ), rows=(
                ("Stammumfang neuer Bäume, heute", "20 bis 25 cm", "satzung:5"),
                ("Stammumfang neuer Bäume, Vorschlag", "12 bis 14 cm", "aenderung"),
                ("Zahlung je fehlendem Baum, heute", "1.500 €", "satzung:6"),
                ("Zahlung je fehlendem Baum, Vorschlag", "400 €", "aenderung"),
            )),
            ChapterPart("Vorschlag der CDU", (
                "Die CDU wollte die Satzung ab Juli 2026 aussetzen, bis sie grundlegend überarbeitet "
                "ist. Einen Vorschlag dafür sollte die Verwaltung bis Ende 2026 vorlegen und dabei "
                "unter anderem Bürgervereine, die Initiatoren des Bürgerbegehrens und die "
                "Umweltverbände beteiligen. Die Verwaltung nannte eine Aussetzung weder fachlich "
                "noch rechtlich geboten.[[cdu2026]]"
            )),
            ChapterPart("Was daraus wurde", (
                "Abgestimmt wurde darüber nicht. Der Ausschuss für Stadtgrün, Umwelt und Klima vertagte die "
                "Anträge am 11.06.2026,[[ausschuss0626:15]] der Rat nahm sie am 29.06.2026 von der "
                "Tagesordnung.[[rat0626:22]] Am 10.09.2026 waren beide Anträge "
                "zurückgezogen. Die CDU erklärte, eine Beratung in den letzten "
                "Wochen vor dem neuen Rat sei nicht mehr nötig; an ihrer Haltung zur Satzung ändere das "
                "nichts. Die Satzung gilt unverändert.[[ausschuss0926]]"
            )),
        ),
        sources=(
            _Q_AENDERUNG,
            _Q_SATZUNG,
            ChapterSource("cdu2026", "v:26/0631"),
            ChapterSource("ausschuss0626", ksinr=4665, title="Änderungen der Baumschutzsatzung, vertagt"),
            ChapterSource("rat0626", ksinr=4695, title="Änderungen der Baumschutzsatzung, abgesetzt"),
            _Q_ASUK0926,
        ),
    ),
    Chapter(
        key="stadt",
        title="Bäume der Stadt und der Bahn",
        question="Gelten die Regeln auch für die Stadt selbst?",
        fact=("79", "Bäume in Anträgen der Stadt"),
        parts=(
            ChapterPart("Fällungen der Stadt", (
                "Auch die Stadt muss Anträge stellen.[[ausschuss0226:20]] Im ersten Jahr ging es dabei "
                "um 79 Bäume, 74 davon für Bauvorhaben wie Kitas, Schulen und Radwege.[[jahr]] Nach "
                "Angaben der Grünen betrifft das 29 Prozent aller Fällungen.[[rat2026:9]] Dass "
                "die meisten Bäume von der Stadt selbst gefällt würden, war 2025 ein Argument der "
                "CDU gegen die Satzung.[[rat2025:20]] Zwei Platanen vor dem Stadtmuseum, die gefällt "
                "werden sollten, rettete der Rat im September 2025.[[rat0925:24]]"
            )),
            ChapterPart("Mehr Ersatz als vorgeschrieben", (
                "Bis 2025 bemaß die Stadt den Ersatz für ihre Bäume nach dem Volumen der Krone. Die "
                "Satzung zählt nach dem Stammumfang und verlangt meist weniger.[[kronen]] Seit dem "
                "31.08.2026 gilt für städtische Bauvorhaben wieder das alte Maß: Neue Bäume sollen das verlorene "
                "Kronenvolumen binnen zehn Jahren ausgleichen. Der Rat beschloss das einstimmig bei "
                "zwei Enthaltungen.[[rat2026:9]]"
            )),
            ChapterPart("Fällungen an der Bahn", (
                "Für Bäume an Bahnstrecken gilt nach Angaben der Verwaltung nationales Recht: Die "
                "Bahn braucht keinen Antrag, sie muss die Stadt nur informieren, und das geschehe "
                "teils erst nach Beginn der Arbeiten. Für Fällungen am Bahndamm, um die es im April "
                "2026 im Ausschuss ging, war sie zu einem Ausgleich bereit; einen Zeitplan gab es "
                "noch nicht.[[ausschuss0426:5]]"
            )),
        ),
        sources=(
            ChapterSource("ausschuss0226", ksinr=4663, title="Bericht zum Stand der Anträge"),
            _Q_JAHR,
            _Q_RAT2026,
            _Q_RAT2025,
            ChapterSource("kronen", _M_KRONEN),
            ChapterSource("rat0925", ksinr=4505, title="Schutz der Platanen am Stadtmuseum, Beschluss"),
            ChapterSource("ausschuss0426", ksinr=4664, title="Einwohnerfragestunde"),
        ),
    ),
    Chapter(
        key="weg",
        title="Der Weg zur Satzung",
        question="Wie kam es nach einem Vierteljahrhundert zu einer neuen Satzung?",
        fact=("30.06.2025", "vom Rat beschlossen"),
        parts=(
            ChapterPart("2020 bis 2021: erst eine Strategie", (
                "2020 beantragte der Naturschutzbund (NABU), einen Vertreter der "
                "Stadt Hildesheim zu deren Baumschutzsatzung zu hören.[[ausschuss2020:12]] Seinen "
                "eigenen Antrag auf eine Satzung zog er 2021 zugunsten eines gemeinsamen Vorschlags "
                "mit der SPD zurück.[[ausschuss0621:9]] Der Rat beschloss am 28.06.2021 bei "
                "18 Gegenstimmen, eine Strategie für den Baumerhalt erarbeiten zu lassen, mit einem "
                "Schutzkonzept auch für größere Bäume auf privaten Grundstücken.[[rat2021:25]] Einen "
                "Entwurf sollte erst der neu gewählte Rat beraten.[[rat2021:23]]"
            )),
            ChapterPart("2023: Eckpunkte und Streit um das Verfahren", (
                "Im Juni 2023 legte die Verwaltung Eckpunkte vor: Schutz ab 80 Zentimetern "
                "Stammumfang.[[ausschuss2023:50]] Ein fertiger Satzungsentwurf fehlte, weil er noch "
                "nicht mit dem Rechtsamt abgestimmt war.[[ausschuss2023:13]] Der Rat verwies den "
                "Antrag von Grünen und SPD am 26.06.2023 einstimmig in den Ausschuss; die Verwaltung "
                "wollte erst vorschlagen, wie die Öffentlichkeit beteiligt wird.[[rat2023:34]]"
            )),
            ChapterPart("2024 bis 2025: Auftrag und Beschluss", (
                "Am 30.09.2024 beauftragte der Rat die Verwaltung bei 13 Gegenstimmen und einer "
                "Enthaltung mit einer Strategie,[[rat2024:26]] die auch Regeln für Bäume auf privaten "
                "Grundstücken enthält.[[rat2024:25]] Die Satzung beschloss er am 30.06.2025 bei "
                "15 Gegenstimmen; einen Antrag, die Entscheidung zu vertagen, lehnte er vorher "
                "ab.[[rat2025:21]] Seit dem 19.07.2025 ist sie in Kraft.[[inkraft]]"
            )),
        ),
        sources=(
            ChapterSource("ausschuss2020", ksinr=3416, title="Baumschutzsatzung, Antrag des Naturschutzbunds"),
            ChapterSource("ausschuss0621", ksinr=3718, title="Baumschutz in der Stadt Oldenburg, Bericht und Anträge"),
            _Q_RAT2021,
            ChapterSource("ausschuss2023", ksinr=4022, title="Baumerhalt- und Stadtgrünstrategie, mit Präsentation"),
            ChapterSource("rat2023", ksinr=4089, title="Baumerhalt- und Stadtgrünstrategie, verwiesen"),
            _Q_RAT2024,
            _Q_RAT2025,
            ChapterSource("inkraft", url=_PM_IN_KRAFT, label="Stadt Oldenburg · 18.07.2025",
                          title="Baumschutzsatzung tritt am 19. Juli in Kraft"),
        ),
    ),
    Chapter(
        key="beteiligung",
        title="Was die Öffentlichkeit gesagt hat",
        question="Wer wurde gefragt, und was hat sich dadurch geändert?",
        fact=("487", "Stellungnahmen zum Entwurf"),
        parts=(
            ChapterPart("2024: Abende und Online-Beteiligung", (
                "Vom 6. Februar bis zum 15. März 2024 konnten alle online mitreden, dazu gab es vier "
                "Abende an verschiedenen Orten.[[bericht2024]] Sie zählten zusammen rund 180 "
                "Teilnahmen, "
                "online gingen 166 Beiträge ein.[[strategie:20]] Die Mehrzahl an den Abenden wünschte "
                "sich verbindliche Regeln für öffentliche und private Flächen.[[vorlage]] Genannt "
                "wurden auch höhere Strafen für verbotenes Fällen und Hilfe beim Laub für "
                "Ältere.[[zettel2024:13]] Die Umweltverbände "
                "sammelten im selben Frühjahr mehrere Tausend Unterschriften für eine "
                "Satzung.[[vorlage]]"
            )),
            ChapterPart("2025: Der Entwurf liegt aus", (
                "Vom 31.03. bis zum 23.05.2025 lag der Satzungsentwurf aus, 487 Stellungnahmen gingen "
                "ein.[[vorlage]] 64 Prozent davon waren nach Auswertung der Stadt gegen die Satzung, "
                "32 Prozent dafür.[[ausschuss0625:66]] Knapp 200 zählen im gleichen Wortlaut "
                "dieselben Einwände auf, darunter Bürokratie, zusätzliche Kosten und das Betreten der "
                "Grundstücke.[[synopse:130]] Die FDP beklagte, viele ablehnende "
                "Stellungnahmen seien ignoriert worden. Die SPD zog einen eigenen Antrag zurück, "
                "weil die Verwaltung die gewünschten Änderungen übernommen "
                "hatte.[[ausschuss0625:12]]"
            )),
            ChapterPart("Was sich am Text änderte", (
                "Der Entwurf vom März 2025 erlaubte es Bediensteten der Stadt, für die Satzung "
                "Grundstücke zu betreten.[[entwurf:6]] In der beschlossenen Fassung fehlt dieser "
                "Paragraf;[[satzung:6]] die SPD hatte ihn als großen Einwand aus den Stellungnahmen "
                "genannt.[[ausschuss0625:12]] Gestrichen ist auch das Verbot, einen geschützten Baum zu "
                "verändern. Auch sollte der Betrag für nicht gepflanzte Ersatzbäume jedes Jahr mit den "
                "Baupreisen steigen; das entfiel ebenfalls.[[ausschuss0625:69]] Beim Stammumfang blieb es bei "
                "100 Zentimetern, obwohl "
                "ein beratendes Mitglied für eine Unterscheidung nach Baumarten "
                "warb.[[ausschuss0325:10]]"
            )),
        ),
        sources=(
            ChapterSource("bericht2024", "v:24/0368"),
            ChapterSource("zettel2024", "v:24/0368", document_id=_D_ZETTEL,
                          title="Fotos der Plakate von den vier Abenden"),
            _Q_STRATEGIE,
            _Q_VORLAGE,
            _Q_ASUK0625,
            ChapterSource("entwurf", "v:25/0124", document_id=_D_ENTWURF, title="Satzungsentwurf vom März 2025"),
            _Q_SATZUNG,
            _Q_ASUK0325,
            _Q_SYNOPSE,
        ),
    ),
    Chapter(
        key="strategie",
        title="Die Strategie hinter der Satzung",
        question="Was hat die Stadt außer der Satzung für ihre Bäume vor?",
        image=_BILD_EVERSTEN,
        parts=(
            ChapterPart("Vier Säulen", (
                "Die Satzung ist ein Teil der Baumerhalt- und Entwicklungsstrategie, die der Rat am "
                "selben Tag beschlossen hat.[[rat2025:21]] Sie steht auf vier Säulen: vorhandene Bäume "
                "erhalten, neue pflanzen, Eigentümerinnen und Eigentümer unterstützen, beraten und "
                "informieren.[[strategie:21]] Vorgesehen sind zum Beispiel konsequenter Ersatz für "
                "gefällte Bäume, bessere Standorte und ein digitales Baumkataster, also ein Verzeichnis der "
                "städtischen Bäume.[[strategie:23]] Nach etwa drei Jahren soll geprüft werden, was "
                "umgesetzt ist und gewirkt hat.[[strategie:29]]"
            )),
            ChapterPart("Kosten nach Schätzung der Verwaltung", (
                "Personal, einmalige und jährliche Kosten gelten für den Fall, dass die ganze "
                "Strategie umgesetzt wird.[[kosten:3]] Die "
                "Ersatzpflanzungen kommen hinzu; ihre Kosten hängen davon ab, wie viele Bäume "
                "gefällt werden.[[kosten:1]]"
            ), rows=(
                ("Personal mit Satzung", "4,5 Stellen", "kosten:3"),
                ("einmalig", "199.500 €", "kosten:3"),
                ("jährlich mindestens", "80.000 €", "kosten:3"),
                ("Ersatzpflanzungen pro Jahr", "300.000 bis 500.000 €", "kosten:1"),
            )),
            ChapterPart("Stand der Umsetzung", (
                "Das digitale Baumkataster war im Dezember 2025 in der Beschaffung.[[ausschuss1225:4]] Erste "
                "Verbesserungen an vorhandenen Baumstandorten wertete die Verwaltung im Sommer 2026 "
                "als Erfolg.[[standorte]] Ein eigenes Förderprogramm für die Pflege von Bäumen, das "
                "die CDU im Januar 2025 beantragt hatte, lehnte der Ausschuss ab.[[ausschuss0325:15]]"
            )),
        ),
        sources=(
            _Q_RAT2025,
            _Q_STRATEGIE,
            ChapterSource("kosten", _M_STRATEGIE, document_id=_D_KOSTEN,
                          title="Zusammenfassung der Instrumente mit Kosten"),
            ChapterSource("ausschuss1225", ksinr=4511, title="Bericht zum digitalen Baumkataster"),
            ChapterSource("standorte", "v:26/0634"),
            ChapterSource("ausschuss0325", ksinr=4436, title="Förderprogramm Baumerhalt, Antrag der CDU"),
        ),
    ),
    Chapter(
        key="frueher",
        title="Die Satzung von 1997",
        question="Warum gab es schon einmal eine Baumschutzsatzung, und was galt danach?",
        image=_BILD_MAMMUTBAUM,
        parts=(
            ChapterPart("Beschlossen und abgeschafft", (
                "1997 beschloss der Rat schon einmal eine Baumschutzsatzung.[[rat2025:20]] 1998 wurde "
                "sie durch einen Bürgerentscheid abgeschafft, nach Angaben der CDU mit rund "
                "70 Prozent der Stimmen. Die SPD nannte es 2021 einen Fehler, dass die "
                "Bürgerinnen und Bürger damals erst nach dem Beschluss beteiligt "
                "wurden.[[rat2021:24]]"
            )),
            ChapterPart("Schutz einzelner Bäume", (
                "Einzelne Bäume kann die Stadt als geschützte Landschaftsbestandteile ausweisen. Im "
                "März 2007 waren das 20 Bäume und Baumgruppen.[[ausschuss0307:6]] Als die Verwaltung "
                "die Satzung dafür, die von 1994 stammt, ergänzen wollte, sprach die CDU von einer "
                "Baumschutzsatzung durch die Hintertür.[[rat2007:5]] Der Rat ließ das Verfahren im "
                "September 2007 bei 13 Gegenstimmen einleiten.[[rat2007:6]] Die "
                "Liste wächst weiter, zuletzt im Februar 2026 um sieben Eichen an der "
                "Dornstede.[[eichen]]"
            )),
            ChapterPart("Bis 2019 ohne Mehrheit", (
                "Im Januar 2019 nannte die Verwaltung eine Baumschutzsatzung politisch nicht "
                "mehrheitsfähig.[[ausschuss0119:12]] Im Dezember 2019 sprachen sich "
                "die Grünen dafür aus, das Thema neu zu diskutieren.[[ausschuss1219:13]]"
            )),
        ),
        sources=(
            _Q_RAT2025,
            _Q_RAT2021,
            ChapterSource("ausschuss0307", ksinr=999, title="Satzung zum Schutz von Gehölzbeständen, Beratung"),
            ChapterSource("rat2007", ksinr=1031, title="Satzung zum Schutz von Gehölzbeständen, Beschluss"),
            ChapterSource("eichen", "v:26/0132"),
            ChapterSource("ausschuss0119", ksinr=3241, title="Anfragen und Anregungen"),
            ChapterSource("ausschuss1219", ksinr=3210, title="Erhöhung des Baumbestands in Oldenburg"),
        ),
    ),
)

# What the council had to answer, and what each group said — read at the
# minutes page by page on 22.12.2026: Rat 28.06.2021 (3708, TOP 12.3),
# 30.09.2024 (4297, TOP 15.3), 30.06.2025 (4499, TOP 11.1) and 31.08.2026
# (4702, TOP 6.1). In 2024 FDP and Volt were one group. No unambiguous
# answer: no cell.
_FRAGEN = (
    PartyQuestion("2021", "Strategie für den Baumerhalt erarbeiten?", "angenommen, 18 Gegenstimmen", (
        PartyAnswer("SPD", "yes", "beantragt", 3708, 23),
        PartyAnswer("Grüne", "yes", "dafür, will mehr", 3708, 23),
        PartyAnswer("Die Linke", "yes", "ja, mit Satzung", 3708, 23),
        PartyAnswer("CDU", "no", "Bevormundung", 3708, 23),
    )),
    PartyQuestion("2024", "Regeln auch für private Grundstücke?", "angenommen, 13 Gegenstimmen", (
        PartyAnswer("SPD", "yes", "Regelwerk erforderlich", 4297, 25),
        PartyAnswer("Grüne", "yes", "gleiche Voraussetzungen", 4297, 25),
        PartyAnswer("BSW", "yes", "mit Augenmaß", 4297, 25),
        PartyAnswer("CDU", "no", "ohne Satzung", 4297, 25),
        PartyAnswer("FDP", "no", "nicht verbindlich", 4297, 25),
        PartyAnswer("AfD", "no", "mehr Bürokratie", 4297, 25),
    )),
    PartyQuestion("2025", "Baumschutzsatzung beschließen?", "angenommen, 15 Gegenstimmen", (
        PartyAnswer("Grüne", "yes", "einheitliche Regeln", 4499, 20),
        PartyAnswer("SPD", "yes", "verbindlich, bürgerfreundlich", 4499, 20),
        PartyAnswer("BSW", "partly", "erst vertagen", 4499, 20),
        PartyAnswer("CDU", "no", "schürt Misstrauen", 4499, 20),
        PartyAnswer("AfD", "no", "Anreize statt Verbote", 4499, 20),
        PartyAnswer("FDP", "no", "Zahlen fehlen", 4499, 21),
    )),
    PartyQuestion("2026", "Satzung wieder ändern?", "Anträge zurückgezogen", (
        PartyAnswer("SPD", "yes", "mit beantragt", 4702, 9),
        PartyAnswer("BSW", "yes", "mit beantragt", 4702, 9),
        PartyAnswer("CDU", "yes", "nachteilig, mit eigenem Antrag", 4702, 9),
    )),
)

# What moved. Threshold: slide of the administration in the committee on
# 08.06.2023 (4022, p. 50, "ab Stammumfang 80 cm") and the statute in force
# (press release 18.07.2025). Applications: committee 11.12.2025 (4444,
# p. 13), 12.02.2026 (4663, p. 20) and the press release of 13.08.2026.
_VERSCHIEBUNGEN = (
    Shift("Geschützt ab Stammumfang", (
        ShiftStep("2023-06-08", "Eckpunkte vom Juni 2023", 80, "80 cm", ksinr=4022, page=50),
        ShiftStep("2025-07-19", "in Kraft seit Juli 2025", 100, "100 cm", source_url=_PM_IN_KRAFT),
    ), kind="bars", bar_label="Stammumfang in einem Meter Höhe",
       note="Je höher der Wert, desto weniger Bäume sind geschützt."),
    Shift("Anträge seit Juli 2025", (
        ShiftStep("2025-12-11", "Stand Dezember 2025", 67, "67", ksinr=4444, page=13),
        ShiftStep("2026-02-11", "Stand Februar 2026", 90, "90", ksinr=4663, page=20),
        ShiftStep("2026-08-13", "nach einem Jahr", 127, "127", source_url=_PM_JAHR),
    ), kind="bars", bar_label="eingegangene Anträge"),
)

# What each party and group said over the years, each statement read at the
# page of the minutes behind it ([[ksinr:page]]). The group of the speaker is
# the one on the attendance list of that day.
_HALTUNGEN = (
    PartyStance("Grüne", (
        "2020 warb sie im Ausschuss für eine Satzung, weil der Bestand in Privatgärten "
        "abnehme.[[3416:11]] 2021 stimmte sie der Strategie zu, hielt aber mehr Baumschutz für "
        "möglich.[[3708:23]] 2023 beantragte sie mit der SPD einen Entwurf: Die Bäume seien "
        "unzureichend geschützt.[[4089:33]] Eine Satzung schaffe gleiche Voraussetzungen für "
        "alle,[[4297:25]] sagte sie 2024; 2025 verwies sie auf Grundstücke, auf denen Bäume neuen "
        "Bauten weichen mussten.[[4499:20]] Den strengeren Ersatz für städtische Bäume unterstützte "
        "sie 2026.[[4702:9]]")),
    PartyStance("SPD", (
        "2020 hatte sie sich mit einer Satzung noch nicht befasst.[[3416:12]] 2021 beantragte sie mit dem "
        "Naturschutzbund eine Strategie, die erst der neue Rat beraten sollte.[[3708:23]] 2024 nannte "
        "sie ein Regelwerk zwingend erforderlich.[[4297:25]] 2025 warb sie für die Satzung, die im "
        "Vergleich zu anderen Kommunen sehr bürgerfreundlich sei.[[4499:20]] 2026 beantragte sie mit "
        "dem BSW Änderungen.[[4702:9]]")),
    PartyStance("CDU", (
        "Schon 2007 lehnte sie eine Baumschutzsatzung durch die Hintertür ab, als es um den Schutz "
        "einzelner Bäume ging.[[1031:5]] 2021 lehnte sie die Strategie ab: Unterstützung statt "
        "Bevormundung.[[3708:23]] 2024 blieb sie bei Baumschutz ohne Satzung.[[4297:25]] 2025 hielt sie "
        "der Stadt vor, selbst die meisten Bäume zu fällen,[[4499:20]] und wollte den Beschluss "
        "vertagen.[[4499:21]] 2026 nannte sie die Satzung nachteilig für die Bürgerinnen und "
        "Bürger, ging den Antrag von SPD und BSW aber nicht mit.[[4702:9]]")),
    PartyStance("FDP", (
        "2023 wandte sich die Gruppe FDP/Volt dagegen, eine Satzung ohne Beteiligung der "
        "Öffentlichkeit mit der Ratsmehrheit durchzusetzen.[[4089:33]] 2024 sprach sie sich gegen "
        "eine verbindliche Regelung aus.[[4297:25]] 2025 lehnte die FDP Satzung und Strategie ab: Es "
        "fehlten belastbare Zahlen, belastet würden vor allem private Eigentümer.[[4499:21]]")),
    PartyStance("BSW", (
        "2024 befürwortete sie Regeln mit Augenmaß, weil Eigentum verpflichte.[[4297:25]] 2025 wollte sie den "
        "Beschluss vertagen: Die neue Fassung sei schärfer als die von 1997, und Einwände seien "
        "nicht ausreichend berücksichtigt.[[4499:20]] 2026 sah sie die Satzung kritisch und "
        "beantragte mit der SPD Änderungen.[[4702:9]]")),
    PartyStance("AfD", (
        "2024 warnte sie vor mehr Bürokratie und wollte sensibilisieren statt regulieren.[[4297:25]] "
        "2025 sah sie in Oldenburg keine flächendeckenden Fällungen und verlangte Anreize statt "
        "Verbote.[[4499:20]]")),
    PartyStance("Die Linke", (
        "2007 unterstützte sie den Schutz einzelner Bäume.[[1031:5]] 2021 bezweifelte sie, dass "
        "Freiwilligkeit genügt, und verlangte eine verbindliche Satzung, über die ein "
        "Bürgerentscheid befinden sollte.[[3708:23]] 2023 wollte sie erst einen Entwurf und dann die "
        "Beteiligung.[[4089:33]]")),
    PartyStance("WFO-LKR", (
        "2020 stand sie einer Satzung kritisch gegenüber: Über ihre Bäume sollten die Bürger selbst "
        "entscheiden.[[3416:12]] 2021 warnte sie, aus Sorge vor einer Satzung würden schon kleine "
        "Wäldchen abgeholzt.[[3708:24]]")),
)

THEMENAKTE = Themenakte(
    key=KEY,
    page_slug=KEY,
    title="Baumschutzsatzung",
    description=(
        "Gesamtakte zum Baumschutz in Oldenburg: die Baumschutzsatzung von 2025 (Schutz ab 100 cm "
        "Stammumfang, Ausnahmen, Ersatzpflanzungen), der Bürgerentscheid vom 22.02.2026, die "
        "Baumerhalt- und Entwicklungsstrategie, die Änderungsanträge von 2026, der Ersatz für "
        "städtische Bäume und der Schutz einzelner Bäume als geschützte Landschaftsbestandteile. "
        "Einzelne Fällungen auf Baustellen gehören nicht dazu."
    ),
    public_description=(
        "Baumschutzsatzung in Oldenburg: welche Bäume geschützt sind, wie eine Fällung genehmigt "
        "wird und wie der Bürgerentscheid ausging."
    ),
    search_terms=("Baumschutz",),
    public_lead="Regeln für große Bäume in der ganzen Stadt, auch in privaten Gärten.",
    public_summary=(
        "Seit Juli 2025 sind in Oldenburg große Laubbäume sowie Eiben, Lärchen und Kiefern "
        "geschützt. Wer einen solchen Baum fällen will, braucht eine Ausnahme und muss in der "
        "Regel neu pflanzen. Ein Bürgerentscheid, der die Satzung abschaffen sollte, scheiterte "
        "im Februar 2026 an der nötigen Stimmenzahl. Die Satzung gilt weiter.",
    ),
    public_blocks=(
        TextBlock(
            "Was geschützt ist",
            "Laubbäume sowie Eiben, Lärchen und Kiefern ab einem Meter Stammumfang, gemessen in "
            "einem Meter Höhe. Das gilt für die ganze Stadt, für Privatleute, Unternehmen und die "
            "Stadt selbst. Wald und die meisten Obstbäume sind ausgenommen.",
            chapter="schutz",
        ),
        TextBlock(
            "Was für eine Fällung nötig ist",
            "Ein Antrag bei der Unteren Naturschutzbehörde. Sie muss die Fällung erlauben, wenn "
            "der Baum gefährlich oder nicht mehr zu erhalten ist oder ein zulässiger Bau anders "
            "nicht möglich wäre. Beratung ist kostenlos.",
            chapter="antrag",
        ),
        TextBlock(
            "Wie der Bürgerentscheid ausging",
            "Die Mehrheit der Teilnehmenden wollte die Satzung abschaffen. Es waren aber weniger "
            "Ja-Stimmen, als das Gesetz verlangt: mindestens ein Fünftel aller Wahlberechtigten.",
            chapter="entscheid",
        ),
        TextBlock(
            "Worüber gestritten wird",
            "Gegner sehen einen Eingriff ins Eigentum und mehr Bürokratie, Befürworter gleiche "
            "Regeln für alle und Schutz für alte Bäume. Anträge vom Mai und Juni 2026, die "
            "Satzung zu lockern oder auszusetzen, wurden im September zurückgezogen.",
            chapter="aenderungen",
        ),
    ),
    facts=(
        Fact("In Kraft seit", "19.07.2025",
             source_url=_PM_IN_KRAFT, source_label="Stadt Oldenburg · 18.07.2025"),
        Fact("Geschützt ab", "100 cm Stammumfang, gemessen in 1 m Höhe", _M_SATZUNG,
             document_id=_D_SATZUNG, page=1, source_label="Satzung, Seite 1"),
        Fact("Zuständig", "Untere Naturschutzbehörde der Stadt",
             source_url=_PM_BESCHLUSS, source_label="Stadt Oldenburg · 01.07.2025"),
        Fact("Beschlossen", "vom Rat am 30.06.2025", ksinr=4499, page=21),
        Fact("Bürgerentscheid", "22.02.2026, Satzung bleibt",
             source_url=_PM_ERGEBNIS, source_label="Stadt Oldenburg · 24.02.2026"),
        Fact("Bußgeld", "bis zu 25.000 €", _M_SATZUNG,
             document_id=_D_SATZUNG, page=7, source_label="Satzung, Seite 7"),
    ),
    chapters=_KAPITEL,
    chapters_checked="2026-12-22",
    party_questions=_FRAGEN,
    shifts=_VERSCHIEBUNGEN,
    stances=_HALTUNGEN,
    key_figures=(
        # Official final result of 24.02.2026.
        KeyFigure(
            value="22.560", unit="Ja-Stimmen",
            label="für die Abschaffung, 27.035 wären nötig gewesen",
            matter_key="", kind="bars", source_url=_PM_ERGEBNIS,
            source_note="Amtliches Endergebnis des Bürgerentscheids vom 22.02.2026",
            parts=(
                FigurePart("Ja, abschaffen", 22560, "22.560"),
                FigurePart("Nein, behalten", 14682, "14.682"),
                FigurePart("Nötige Ja-Stimmen", 27035, "27.035"),
            ),
        ),
        KeyFigure(
            value="87", unit="Prozent",
            label="der entschiedenen Anträge wurden im ersten Jahr genehmigt",
            matter_key=_M_JAHR, from_report=True, kind="shares",
            source_note="Erfahrungsbericht der Verwaltung, Juli 2026",
            parts=(
                FigurePart("genehmigt", 99, "99"),
                FigurePart("abgelehnt", 15, "15"),
            ),
        ),
        KeyFigure(
            value="499", unit="neue Bäume",
            label="verlangte die Stadt im ersten Jahr als Ersatz",
            matter_key=_M_JAHR, from_report=True, kind="shares",
            source_note="Erfahrungsbericht der Verwaltung, Juli 2026",
            parts=(
                FigurePart("Privatgrundstücke", 291, "291"),
                FigurePart("städtische Flächen", 145, "145"),
                FigurePart("Unternehmen", 46, "46"),
                FigurePart("andere öffentliche Träger", 17, "17"),
            ),
        ),
    ),
    phases=(
        Phase("Auftrag für eine Strategie", matter_key=_M_STRATEGIE_2021, date="2021-06-28"),
        Phase("Auftrag: auch private Bäume", matter_key=_M_AUFTRAG_2024, date="2024-09-30"),
        Phase("Satzung beschlossen", matter_key=_M_SATZUNG, date="2025-06-30"),
        Phase("In Kraft", date="2025-07-19", source_url=_PM_IN_KRAFT),
        Phase("Bürgerentscheid", date="2026-02-22", source_url=_PM_ERGEBNIS),
        Phase("Änderungsanträge zurückgezogen", date="2026-09-10", source_url=_PR_ASUK0926,
              status="In Kraft seit Juli 2025"),
    ),
    images=(_BILD_EICHE, _BILD_STUEMPFE, _BILD_EVERSTEN, _BILD_MAMMUTBAUM),
    title_image=0,
    track_label="Satzung",
    debate=Debate(
        ksinr=4499, top="11.1", matter_key=_M_SATZUNG,
        positions=(
            DebatePosition(
                "Bündnis 90/Die Grünen", "dafür",
                "Auf vielen Grundstücken seien schützenswerte Bäume neuen Bauten gewichen. Die Satzung treffe vor "
                "allem große Investoren und schaffe eine einheitliche Regel für alle. Zu ihr seien "
                "häufig falsche Informationen verbreitet worden."),
            DebatePosition(
                "SPD", "dafür",
                "Ein verbindliches Regelwerk habe sich als nötig erwiesen. Der Entwurf sei mit "
                "Fachleuten abgestimmt und im Vergleich zu anderen Kommunen sehr bürgerfreundlich. "
                "Auch mehrere Tausend Menschen hätten für eine Satzung unterschrieben."),
            DebatePosition(
                "CDU", "dagegen",
                "Die Satzung verallgemeinere Einzelfälle, die meisten Bäume fälle die Stadt selbst. "
                "Zusätzliche Vorschriften schürten Misstrauen. Die Fraktion will vertagen, um eine "
                "Veranstaltung der Bürgervereine abzuwarten."),
            DebatePosition(
                "FDP", "dagegen",
                "Lehnt Satzung und Strategie ab: Belastbare Zahlen fehlten, belastet würden vor allem "
                "private Eigentümer. Genehmigungen dürften nicht zu langen Wartezeiten führen."),
            DebatePosition(
                "AfD", "dagegen",
                "Sieht keine flächendeckenden Fällungen und fürchtet, dass weniger neue Bäume "
                "gepflanzt werden. Statt Verboten sollten Anreize und Förderungen geschaffen werden."),
            DebatePosition(
                "BSW", "",
                "Beantragt die Vertagung: Die neue Fassung sei schärfer als die von 1997, die ein "
                "Bürgerentscheid aufhob, und Einwände aus der Bevölkerung seien nicht ausreichend "
                "berücksichtigt."),
        ),
    ),
    beispielfragen=(
        "Darf ich in Oldenburg einen Baum in meinem Garten fällen?",
        "Wie ging der Bürgerentscheid zur Baumschutzsatzung aus?",
        "Welche Änderungen an der Baumschutzsatzung waren beantragt?",
    ),
    beispielfragen_kurz=(
        "Darf ich meinen Baum fällen?",
        "Wie ging der Bürgerentscheid aus?",
        "Was sollte geändert werden?",
    ),
    frage_zu="zur Baumschutzsatzung",
    aliases=(
        "Baumschutzsatzung",
        "Baumschutz in Oldenburg",
        "Baumerhalt- und Entwicklungsstrategie",
        "Bürgerentscheid Baumschutzsatzung",
    ),
    default_subtopic="satzung",
    min_year=2006,
    subtopics=(
        Subtopic(
            key="buergerentscheid",
            label="Bürgerbegehren und Bürgerentscheid zur Aufhebung der Satzung",
            short_label="Bürgerentscheid",
            matter_patterns=(r"bürgerbegehren|bürgerentscheid",),
            query_patterns=(r"bürgerbegehren|buergerbegehren|bürgerentscheid|buergerentscheid|abstimmung|quorum|unterschrift",),
        ),
        Subtopic(
            key="einzelschutz",
            label="Einzelne Bäume als geschützte Landschaftsbestandteile",
            short_label="Einzelne Bäume",
            matter_patterns=(r"landschaftsbestandteil|gehölzbest[aä]nd",),
            query_patterns=(r"landschaftsbestandteil|naturdenkmal|gehölzbest[aä]nd|einzelne\s+bäume|glb\b",),
        ),
        Subtopic(
            key="satzung",
            label="Baumschutzsatzung: Regeln, Anträge und Änderungen",
            short_label="Satzung",
            matter_patterns=(
                r"baumsch[ua]tzsatzung|satzung\s+zum\s+schutz,|kompensation\s+bei\s+städtischen|baumschutz\s+in\s+der\s+stadt",
            ),
            query_patterns=(
                r"baumschutzsatzung|baumsatzung|genehmig|ausnahme|fällen|faellen|fällung|stammumfang|ersatz|bußgeld|gebühr|kosten",
            ),
        ),
        Subtopic(
            key="strategie",
            label="Baumerhalt- und Entwicklungsstrategie und Beteiligung",
            short_label="Strategie",
            matter_patterns=(r"strategie|förderprogramm|baumbestandes|vortrag\s+zum\s+baumschutz",),
            query_patterns=(r"strategie|förder|foerder|baumkataster|pflanz|beteiligung",),
        ),
    ),
    entity_slugs=(
        "baumschutzsatzung",
        "baumerhalt-und-stadtgruenstrategie",
        "baumerhalt-und-entwicklungsstrategie",
    ),
    # Neighbours by word vectors that are about single fellings, not the rules.
    hide_related_slugs=("grosser-buergerbusch", "feuerwache-ohmstede", "rohrdommelweg"),
    matter_title_patterns=(
        r"baumsch[ua]tzsatzung",
        r"baumerhalts?-?\s*(?:und|,)",
        r"baumerhaltstrategie",
        r"baumschutz\s+in\s+der\s+stadt\s+oldenburg",
        r"förderprogramm\s+baumerhalt",
        r"satzung\s+zum\s+schutz,\s+zum\s+erhalt",
        r"satzung\s+zum\s+schutz\s+von\s+gehölzbeständen",
        r"nachtragssatzung\s+zum\s+schutze\s+von\s+gehölzbeständen",
        r"landschaftsbestandteile?\b.*nachtragssatzung",
        r"unterschutzstellung\s+von\s+bäumen\s+als\s+geschützte",
        r"erhöhung\s+des\s+baumbestandes\s+in\s+oldenburg",
        r"kompensation\s+bei\s+städtischen\s+baumfällungen",
        r"^bürgerbegehren\s+-\s+entscheidung\s+über\s+die\s+zulässigkeit",
        r"^durchführung\s+des\s+bürgerentscheides",
        r"vortrag\s+zum\s+baumschutz",
    ),
    key_matter_keys=(
        _M_STRATEGIE_2021,
        _M_AUFTRAG_2024,
        _M_SATZUNG,
        _M_STRATEGIE,
        _M_BEGEHREN,
        _M_KRONEN,
        _M_AENDERUNG,
    ),
    stations=(
        (_M_STRATEGIE_2021, "Auftrag: eine Strategie für den Baumerhalt"),
        (_M_AUFTRAG_2024, "Auftrag: Regeln auch für private Grundstücke"),
        (_M_SATZUNG, "Baumschutzsatzung"),
        (_M_BEGEHREN, "Ausschuss hält das Bürgerbegehren für zulässig"),
        (_M_KRONEN, "Stadt gleicht eigene Fällungen stärker aus"),
    ),
    press_title_patterns=(
        r"baumschutzsatzung",
        r"baumerhalt",
        r"oldenburg\s+macht\s+sich\s+für\s+bäume\s+stark",
    ),
    exclude_press_patterns=(
        r"^am\s+(?:montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag)\b.*tagt\b",
    ),
    speech_mention_patterns=(r"baumschutzsatzung", r"baumerhalt"),
    speech_sql_hints=("baumschutzsatzung", "baumerhalt"),
    query_positive_patterns=(r"baumschutzsatzung|baumsatzung",),
    query_hint_patterns=(
        r"baumschutz|baumerhalt|bäum\w*\s+.{0,25}fällen|baum\s+.{0,25}fällen|baumfällung|geschützte\w*\s+b[aä]um",
    ),
    query_negative_patterns=(r"stadion|fliegerhorst|cäcilienbrücke",),
)
