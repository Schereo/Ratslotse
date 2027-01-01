"""Curated dossier: the replacement of the Cäcilienbrücke (content only).

The bridge belongs to the federal waterways administration, so most of what
is known comes from its reports in committee (minutes), from answers of the
city administration and from the city's press releases — not from council
decisions. Held against those sources on 21.12.2026 and again on 22.12.2026,
statement by statement; the city's page about the works (state 17.12.2026)
names the contractor and the new dates.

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

KEY = "caecilienbruecke"

_PRESSE = "https://www.oldenburg.de/metanavigation/presse/pressemitteilung/news/"
_PM_FREIGABE = _PRESSE + "weg-fuer-neubau-der-caecilienbruecke-ist-frei.html"  # 10.07.2026
_PM_DRUCK = _PRESSE + "stadt-oldenburg-erhoeht-druck-beim-neubau-der-caecilienbruecke.html"  # 01.07.2026
_PM_BUNDESMITTEL = (
    _PRESSE + "stadt-fordert-zuegige-freigabe-der-bundesmittel-fuer-caecilienbruecke.html"  # 28.04.2026
)
_PM_2028 = _PRESSE + "neue-caecilienbruecke-soll-2028-fertiggestellt-sein.html"  # 18.09.2025

# The city's page about the works, "Zuletzt geändert am 17. Dezember 2026":
# contract awarded "Ende 2026" to Ludwig Freytag, works from "Beginn des
# Frühjahrs 2027", opening "voraussichtlich im Jahr 2029".
_BAUSTELLE = "https://www.oldenburg.de/startseite/stadtraum/verkehr-mobilitaet/baustellen/neubau-caecilienbruecke.html"
_STAND_BAUSTELLE = "Stadt Oldenburg · Stand 17.12.2026"

_Q_BAUSTELLE = ChapterSource("baustelle", url=_BAUSTELLE, label=_STAND_BAUSTELLE, title="Neubau Cäcilienbrücke")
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
_D_ANTRAG_2013 = 119893  # attachment to 13/0322, a scan
_M_RESOLUTION_2025 = "t:resolution zur beschleunigung des neubaus der cäcilienbrücke"

# Sources several chapters cite.
_Q_PAPIER = ChapterSource("papier", _M_RAHMEN, document_id=_POSITIONSPAPIER,
                          title="Positionspapier der Stadt: Rahmenbedingungen zum Neubau")
_Q_WSA2009 = ChapterSource("wsa2009", ksinr=1264, title="Bericht des Wasser- und Schifffahrtsamts")
_Q_WSA2019 = ChapterSource("wsa2019", ksinr=3120,
                           title="Bericht des Wasser- und Schifffahrtsamts zum Zustand der Brücke")
_Q_ENTWURF = ChapterSource("entwurf", ksinr=2904, title="Planung zum Ersatz der Cäcilienbrücke")
_Q_BERICHT2013 = ChapterSource("bericht2013", "v:13/0322")
_Q_ASB2013 = ChapterSource("asb2013", ksinr=1862,
                           title="Antrag zur Cäcilienbrücke, Bericht der Verwaltung")
_Q_RAT2019 = ChapterSource("rat2019", ksinr=3182, title="Einwohnerfragestunde")
_Q_RAT2023 = ChapterSource("rat2023", ksinr=4089, title="Mobilitätsplan Oldenburg 2030, Beschluss")
_Q_ASB2026 = ChapterSource("asb2026", ksinr=4606,
                           title="Antrag auf Prüfung einer Fachaufsichtsbeschwerde, mit Protokollnotiz zur Amalienbrücke")

# The pictures of the head, shared with the chapters: three freely licensed
# photos (council/themenbilder/QUELLEN.md) and the design sketch of the new
# towers — the title slide of the federal waterways office's presentation in
# the traffic committee on 18.11.2024 (attachment to those minutes), cut out
# between the slide's texts. The photo from the title page of the position
# paper is too coarse for the stage; it stands on a tile.
_BILD_1939 = DossierImage(
    0, 0, "Die Cäcilienbrücke im Jahr 1939, davor ein Lastkahn auf dem Kanal",
    file="caecilienbruecke-1939",
    credit="Foto: Historisches Bildarchiv der Bundeswasserstraßen, CC BY 4.0, Ausschnitt",
    credit_url="https://commons.wikimedia.org/wiki/File:C%C3%A4cilienbr%C3%BCcke_Oldenburg_1939_HB01383.jpg",
    caption="1939")
_BILD_2013 = DossierImage(
    0, 0, "Die angehobene Cäcilienbrücke im Jahr 2013, darunter fährt ein Frachtschiff durch",
    file="caecilienbruecke-gehoben-2013",
    credit="Foto: JoachimKohler-HB, CC BY-SA 4.0, Ausschnitt",
    credit_url="https://commons.wikimedia.org/wiki/File:MS_Veronika_passiert_die_gehobene_C%C3%A4cilienbr%C3%BCcke_in_Oldenburg.jpg",
    caption="2013")
_BILD_2021 = DossierImage(
    0, 0, "Der Kanal im Jahr 2021 ohne die Brücke, an beiden Ufern stehen die Türme",
    file="caecilienbruecke-turmstuempfe-2021",
    credit="Foto: JoachimKohler-HB, CC BY-SA 4.0, Ausschnitt",
    credit_url="https://commons.wikimedia.org/wiki/File:Oldenburg_OHNE_C%C3%A4cilienbr%C3%BCcke_(2021).jpg",
    caption="2021")
_BILD_ENTWURF = DossierImage(
    _WSA_FOLIEN_2024, 68,
    "Entwurfsskizze: die Türme der neuen Cäcilienbrücke mit Klinkerfassade, verglaster Ecke und Treppensteg",
    clip=(0.07, 0.155, 0.75, 0.665), light=True,
    credit="Skizze: PPL Architektur und Stadtplanung, 2018",
    caption="Entwurf")
_BILD_POSITIONSPAPIER = DossierImage(
    _POSITIONSPAPIER, 1,
    "Die alte Cäcilienbrücke mit ihren Klinkertürmen, Radfahrende auf der Fahrbahn",
    clip=(0.317, 0.235, 0.886, 0.60),
    credit="Foto: Stadt Oldenburg, 2013")

# A chapter has at most three parts (Tim, 21.12.2026); what the reading
# register added got chapters of its own instead of filling up the old ones.
_KAPITEL = (
    Chapter(
        key="schaeden",
        title="Die alte Brücke und ihre Schäden",
        question="Warum konnte die Hubbrücke von 1927 nicht in Betrieb bleiben?",
        image=_BILD_POSITIONSPAPIER,
        parts=(
            ChapterPart("Die alte Brücke", (
                "Die Cäcilienbrücke wurde 1927 vom Oldenburger Architekten A. Rauchheld "
                "errichtet. Mit fast 41 Metern Spannweite und 3,5 Metern Hubhöhe war sie "
                "damals die größte elektrisch betriebene Hubbrücke Deutschlands, zuletzt ein "
                "Einzeldenkmal.[[papier:4]] Im Zweiten Weltkrieg wurde die Stahlkonstruktion "
                "gesprengt; 1948 ging die Brücke wieder in Betrieb.[[bericht2009]] Die "
                "Fahrbahn war 5,50 Meter breit, Radwege gab es nicht; für Fahrzeuge über "
                "7,5 Tonnen war die Brücke gesperrt, Linienbusse ausgenommen.[[papier:7]]"
            )),
            ChapterPart("Was die Gutachter fanden", (
                "2009 berichtete das Wasser- und Schifffahrtsamt von erheblichen Schäden: "
                "Rost drückte auf das Bauwerk, und wegen des Fundaments rückten die "
                "Hubtürme näher zusammen. Ein Gutachter empfahl, die vier Türme "
                "zwischen 2016 und 2021 neu aufzubauen; ein zweiter hielt es für zwingend, "
                "den Antrieb binnen drei bis fünf Jahren zu ersetzen.[[wsa2009:7]] 2013 "
                "hielt ein Gutachter die Brücke nicht mehr für erhaltbar: Sie klemme zwischen den "
                "Widerlagern, die Türme seien einander näher gekommen.[[wsa2013:8]]"
            )),
            ChapterPart("Die letzten Jahre im Betrieb", (
                "2018 ließ sich die Brücke an 80 Tagen nicht wie vorgesehen betreiben, vor "
                "allem bei mehr als 25 Grad. Ende Februar 2019 entstand ein größerer "
                "Schaden: Der bewegliche Teil schleifte an den Türmen, Mauerwerk löste "
                "sich.[[wsa2019:8]] 2019 traten die Probleme schon bei Temperaturen um "
                "16 Grad auf.[[wsa2019:9]] In 20 Jahren hatte sich das Bauwerk um "
                "dreieinhalb bis vier Zentimeter bewegt.[[wsa2019:11]] Im Juni 2019 wurde "
                "bekannt, dass das Amt den Überbau um 1,60 Meter anheben wollte; Fuß- und "
                "Radverkehr sollten bis zur Behelfsbrücke über eine Rampe und Stufen "
                "geführt werden.[[va2019:5]] Die Verwaltung hielt die Rampe mit "
                "1,50 Metern für zu schmal.[[va2019:6]]"
            )),
        ),
        sources=(
            _Q_PAPIER,
            ChapterSource("bericht2009", "v:09/0564"),
            _Q_WSA2009,
            ChapterSource("wsa2013", ksinr=1881,
                          title="Bericht des Wasser- und Schifffahrtsamts und des Gutachters"),
            _Q_WSA2019,
            ChapterSource("va2019", ksinr=3121, title="Bericht der Verwaltung zur Planung des Amts"),
        ),
    ),
    Chapter(
        key="erhalt",
        title="Erhalten oder neu bauen",
        question="Warum wurde das Baudenkmal nicht erhalten?",
        image=_BILD_1939,
        parts=(
            ChapterPart("Denkmalschutz", (
                "Auf die Zustimmung der Denkmalbehörden kam es nicht an: Sie dürfen Anlagen "
                "des Bundes an Wasserstraßen unter Schutz stellen, Umbau oder Abriss aber "
                "nicht von ihrer Genehmigung abhängig machen.[[bericht2013]] Das "
                "Landesministerium für Wissenschaft und Kultur stimmte 2013 einem Abriss "
                "zu; die Stadt hatte nach Angaben der Verwaltung nicht "
                "zugestimmt.[[asb2013:12]]"
            )),
            ChapterPart("Das Konzept der Oldenburger Planer", (
                "Drei Oldenburger Planer legten ein Konzept vor, die Brücke zu "
                "erhalten.[[bericht2015]] Der Rat forderte die Wasser- und "
                "Schifffahrtsverwaltung am 31.03.2014 mehrheitlich bei fünf Enthaltungen auf, "
                "den Vorschlag fair und unvoreingenommen zu prüfen.[[rat2014:30]] Am 03.04.2014 beauftragte "
                "der Ausschuss für Stadtplanung und Bauen die Verwaltung mehrheitlich, mit "
                "dem Amt über eine Unterbrechung des laufenden Planungswettbewerbs und über "
                "die Veröffentlichung der Gutachten zu verhandeln.[[asb2014:21]] Das Amt hob "
                "seinen Wettbewerb auf; eine Machbarkeitsstudie zum Erhalt sollte "
                "folgen.[[stand2014]]"
            )),
            ChapterPart("Die Entscheidung 2015", (
                "Im April 2015 stellte das Amt das Ergebnis vor: Der Teilerhalt sei machbar, "
                "aber mit höheren Kosten und wegen des alten Fundaments mit hohen Risiken "
                "verbunden; nur ein Neubau sichere den Betrieb für mindestens "
                "80 Jahre.[[wsa2015:5]] Als Bundesbehörde müsse es die wirtschaftlichste "
                "Variante umsetzen.[[wsa2015:6]]"
            )),
        ),
        sources=(
            _Q_BERICHT2013,
            _Q_ASB2013,
            ChapterSource("bericht2015", "v:15/0181"),
            ChapterSource("rat2014", ksinr=2108, title="Resolution zur Cäcilienbrücke"),
            ChapterSource("asb2014", ksinr=2170, title="Dringlichkeitsantrag zum Verfahren Cäcilienbrücke"),
            ChapterSource("stand2014", "t:sachstandsbericht cäcilienbrücke"),
            ChapterSource("wsa2015", ksinr=2331,
                          title="Bericht des Wasser- und Schifffahrtsamts: Teilerhalt oder Neubau"),
        ),
    ),
    Chapter(
        key="entwurf",
        title="Der Entwurf der neuen Brücke",
        question="Wie soll die neue Brücke aussehen, und was bekommt sie nicht?",
        image=_BILD_ENTWURF,
        parts=(
            ChapterPart("Der Entwurf", (
                "Im März 2018 stellte das Büro PPL Architektur und Stadtplanung den Entwurf "
                "vor: wieder eine Hubbrücke mit beweglichem Überbau und vier Hubtürmen am "
                "bisherigen Standort. Die Hubhöhe wächst um einen Meter. Wer zu Fuß geht, "
                "kann die Brücke auch im gehobenen Zustand passieren.[[entwurf:14]] Die "
                "Türme werden auf Betonbohrpfählen gegründet statt wie bisher auf "
                "Holzpfählen, die Klinker sollen rot sein. Die Durchfahrtshöhe liegt auf "
                "dem Niveau der Amalienbrücke.[[wsa2021:4]]"
            )),
            ChapterPart("Was die Brücke nicht bekommt", (
                "Eine Fernsteuerung war angedacht und wurde nach einer Untersuchung "
                "verworfen.[[entwurf:14]] Einen Aufzug auf den Steg gibt es nicht: Er sei "
                "technisch nicht möglich, und die Sperrzeiten seien kurz. Ist die Brücke "
                "unten, können auch Menschen mit eingeschränkter Mobilität sie nutzen; an den "
                "Treppen sind Schienen für Fahrräder vorgesehen.[[entwurf:15]]"
            )),
            ChapterPart("Breite der Wege", (
                "2013 sah die Stadt keinen Anlass für andere Maße: Fahrbahn und Wege "
                "könnten sich an der alten Brücke orientieren.[[papier:8]] 2021 kündigte "
                "der Stadtbaurat an, dass die Brücke verbreitert werde. Die Wege neben der "
                "Fahrbahn sollen 2,00 Meter breit werden statt der vorgesehenen "
                "1,46 Meter; die Stadt erklärte sich grundsätzlich bereit, die Mehrkosten "
                "dafür zu übernehmen.[[aaa2021:4]]"
            )),
        ),
        sources=(
            _Q_ENTWURF,
            ChapterSource("wsa2021", ksinr=3693, title="Vortrag des Wasserstraßen- und Schifffahrtsamts"),
            _Q_PAPIER,
            ChapterSource("aaa2021", ksinr=3661, title="Anfrage zur Cäcilienbrücke, mit Protokollnotiz"),
        ),
    ),
    Chapter(
        key="zustaendig",
        title="Wer zuständig ist und wer zahlt",
        question="Wer entscheidet über die Brücke, und was zahlt die Stadt?",
        fact=("410.000 €", "standen 2023 für breitere Wege im Haushalt"),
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
                "An der Instandhaltung der alten Brücke musste sich die Stadt nicht beteiligen, "
                "weil die Brücke ganz dem Bund gehörte.[[wsa2009:7]] Beim Neubau zahlt sie "
                "nur, wenn sie mehr Verkehrsraum auf der Brücke verlangt.[[bericht2013]] Das "
                "tut sie mit breiteren Rad- und Fußwegen; im Haushalt 2023 standen dafür "
                "410.000 €, die Hälfte davon als Fördermittel des "
                "Landes.[[haushalt2023:31, invest2023:52, invest2023:53, foerderung:4]] Für den Neubau selbst "
                "nannte das Amt 2018 eine Kostenschätzung im unteren zweistelligen "
                "Millionenbereich.[[entwurf:14]]"
            )),
        ),
        sources=(
            _Q_BERICHT2013,
            _Q_WSA2019,
            ChapterSource("rahmen", _M_RAHMEN),
            _Q_WSA2009,
            ChapterSource("haushalt2023", ksinr=3819, title="Haushalt 2023, Teilhaushalt Verkehr und Straßenbau"),
            ChapterSource("invest2023", "v:22/0756", document_id=253106,
                          title="Investitionsprogramm 2023, Verkehr und Straßenbau"),
            ChapterSource("foerderung", ksinr=3698, title="Haushalt 2022, Fördermittel des Landes"),
            _Q_ENTWURF,
        ),
    ),
    Chapter(
        key="bund",
        title="Der Streit mit dem Bund",
        question="Warum wurde der Neubau 2026 erst zurückgestellt, und was hat der Rat unternommen?",
        fact=("Juli 2026", "Bundesmittel freigegeben"),
        parts=(
            ChapterPart("2025: Resolution des Rats", (
                "Am 25.08.2025 forderte der Rat das Amt auf, Planung und Bau zu beschleunigen, "
                "mehrheitlich bei 1 Gegenstimme und 2 Enthaltungen.[[resolution2025]] Der "
                "Leiter des Amts antwortete, das Projekt habe weiter hohe Priorität, die "
                "Planungsunterlagen seien nahezu vollständig. Schwierigkeiten im Baugrund, die "
                "bei Bodenuntersuchungen aufgetaucht waren, seien lösbar und führten nicht "
                "zwangsläufig zu weiteren Verzögerungen.[[stand2025]]"
            )),
            ChapterPart("2026: zurückgestellt", (
                "Ende 2025 hatte das Amt einen Baubeginn 2026 zugesichert.[[druck]] Im April "
                "2026 wurde bekannt, dass sich die Ausschreibung ins zweite Halbjahr "
                "verschiebt, weil die Mittel des Bundes noch nicht freigegeben "
                "waren.[[bundesmittel]] Am 18.06.2026 teilte das Bundesverkehrsministerium "
                "der Stadt mit, der Neubau müsse zurückgestellt werden; Vorrang hätten "
                "Vorhaben mit vertraglicher Bindung und sicherheitsrelevante "
                "Anlagen.[[druck]] Am selben Tag berichtete die Stadtbaurätin im Ausschuss "
                "für Stadtplanung und Bauen, Gespräche des Oberbürgermeisters mit dem "
                "Bundesverkehrsminister hätten bisher nicht das gewünschte Ergebnis "
                "gebracht; auf Bundesebene sei die Brücke eher ein unwichtigeres Projekt. "
                "Auf eine Dienstaufsichtsbeschwerde des Bürgervereins Osternburg hin war "
                "nach Angaben der SPD festgestellt worden, dass für den Neubau nicht genug "
                "Geld bereitstehe und die Verzögerungen keine technischen Gründe "
                "hätten.[[asb2026:20]]"
            )),
            ChapterPart("Beschwerde, Freigabe und Auftrag", (
                "Der Rat beschloss am 29.06.2026 bei einer Gegenstimme, "
                "dass die Verwaltung eine Dienst- und Fachaufsichtsbeschwerde gegen das Amt "
                "einlegt, also eine Beschwerde bei dessen vorgesetzter Behörde, und der "
                "Oberbürgermeister mit den Abgeordneten aus Oldenburg auf den "
                "Bundesverkehrsminister einwirkt.[[rat2026]] Eine Vorfinanzierung durch die "
                "Stadt kommt nach dem Beschluss nur in Betracht, wenn der Bund vorher "
                "verbindlich zusagt, alle Kosten zu erstatten.[[druck]] Am 06.07.2026 "
                "beschloss das Bundeskabinett den Entwurf des Bundeshaushalts 2027, der "
                "Ersatzbauten an Bundeswasserstraßen aus dem Sondervermögen für "
                "Infrastruktur finanziert. Kurz darauf gab das Bundesverkehrsministerium die "
                "Mittel frei, am 10.07.2026 wurde der Bau ausgeschrieben; er soll 33 Monate "
                "dauern.[[freigabe]] Ende 2026 bekam das Oldenburger Unternehmen Ludwig "
                "Freytag den Auftrag. Die Arbeiten sollen zu Beginn des Frühjahrs 2027 "
                "anfangen, die Brücke soll 2029 freigegeben werden. Für das Frühjahr plant "
                "das Amt eine Veranstaltung für die Bürgerinnen und Bürger.[[baustelle]]"
            )),
        ),
        sources=(
            ChapterSource("resolution2025", _M_RESOLUTION_2025),
            _Q_2028,
            _Q_DRUCK,
            ChapterSource("bundesmittel", url=_PM_BUNDESMITTEL, label="Stadt Oldenburg · 28.04.2026",
                          title="Stadt fordert zügige Freigabe der Bundesmittel für Cäcilienbrücke"),
            _Q_ASB2026,
            ChapterSource("rat2026", _M_RAT_2026),
            _Q_FREIGABE,
            _Q_BAUSTELLE,
        ),
    ),
    Chapter(
        key="abriss",
        title="Sperrung, Abriss und Behelfsbrücke",
        question="Was ist seit 2020 passiert, und was gilt bis zum Neubau?",
        image=_BILD_2021,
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
                "Wildeshausen.[[wsa2024:70]] Der Boden an beiden Ufern ist frei von Kampfmitteln, im "
                "Wasser wird vor dem Bau noch gemessen.[[wsa2024:72]] Der Rückbau der Türme war bis August 2025 "
                "abgeschlossen.[[freigabe]] Zwischen dem Ausheben des Überbaus und dem Abriss "
                "der Türme lagen fast fünf Jahre.[[stand2025]]"
            )),
            ChapterPart("Die Behelfsbrücke", (
                "Seit der Sperrung führt eine Behelfsbrücke den Fuß- und Radverkehr über den "
                "Kanal.[[stand2025]] Gefordert hatte sie der Ausschuss für Stadtplanung und "
                "Bauen schon 2013, auf Antrag von CDU und FW-BFO.[[antrag2013:1, asb2013:12]] Verpflichtet war "
                "das Amt dazu nach Angaben der "
                "Stadtverwaltung nicht; die Breite der Behelfsbrücke sei durch das "
                "Landschaftsschutzgebiet begrenzt.[[va2020:11]] Sie ist 7,50 Meter breit, "
                "ihre Rampen sind 3 Meter breit und haben 6 % Gefälle. Für einen gemeinsamen "
                "Geh- und Radweg in beiden Richtungen reichen die Rampen nach den Regeln "
                "nicht; die Verwaltung lehnte es 2020 deshalb ab, das Radfahren dort "
                "freizugeben.[[regel2020]] Räder müssen über die ganze Behelfsbrücke geschoben "
                "werden.[[baustelle]]"
            )),
        ),
        sources=(
            _Q_2028,
            _Q_FREIGABE,
            ChapterSource("wsa2024", ksinr=4241,
                          title="Präsentation des Wasserstraßen- und Schifffahrtsamts, Anlage 5 zum Protokoll"),
            ChapterSource("schadstoffe", "v:24/0252"),
            ChapterSource("antrag2013", "v:13/0322", document_id=_D_ANTRAG_2013,
                          title="Antrag der Gruppe CDU/FW-BFO vom 25.04.2013"),
            _Q_ASB2013,
            ChapterSource("va2020", ksinr=3410, title="Verkehrsregelung auf der Behelfsbrücke"),
            ChapterSource("regel2020", "v:20/0394"),
            _Q_BAUSTELLE,
        ),
    ),
    Chapter(
        key="autos",
        title="Autos auf der neuen Brücke",
        question="Fahren nach dem Neubau wieder Autos über die Brücke?",
        image=DossierImage(0, 0, "Radfahrende warten 2014 an der Ampel vor einem Turm der Cäcilienbrücke",
                           file="caecilienbruecke-radverkehr-2014",
                           credit="Foto: JoachimKohler-HB, CC BY-SA 4.0, Ausschnitt",
                           credit_url="https://commons.wikimedia.org/wiki/File:Radfahrer_zuerst._C%C3%A4cilienbr%C3%BCcke_in_Oldenburg.jpg"),
        parts=(
            ChapterPart("Was die Brücke für den Verkehr bedeutet", (
                "Die Cäcilienbrücke ist eine von sechs Straßenquerungen über Hunte und "
                "Küstenkanal im Stadtgebiet.[[bericht2013]] Für den Radverkehr zwischen der "
                "Innenstadt und den östlichen und südlichen Stadtteilen ist sie die direkte "
                "Verbindung: Die beiden anderen Brücken liegen weiter entfernt oder haben "
                "Rampen mit Steigungen.[[papier:7]] Stadtbusse fuhren nicht über die alte "
                "Brücke, nur eine Regionalbuslinie und am Wochenende ein "
                "Nachtbus.[[bericht2013]] 2018 wurden täglich 9.545 Fahrten von "
                "Kraftfahrzeugen über die Brücke gezählt.[[rat2019:5]] Nach dem "
                "Positionspapier der Stadt von 2013 sollte die Straße keine Hauptachse für "
                "den Autoverkehr werden.[[papier:8]]"
            )),
            ChapterPart("Empfehlung und Beschluss 2023", (
                "Ein Gutachten zum Mobilitätsplan 2030 empfahl, die Brücke später für den "
                "privaten Autoverkehr zu sperren. Der Rat nahm am 26.06.2023 einen "
                "Änderungsantrag an, nach dem diese Empfehlung keine Entscheidung nach sich "
                "zieht; das Thema soll im Teilkonzept Damm betrachtet werden.[[rat2023:28]] "
                "In der Sitzung hielt die SPD eine genauere Prüfung für "
                "nötig.[[rat2023:6]] Linke, CDU, AfD und Piratenpartei sprachen sich dafür "
                "aus, die Brücke wieder für Autos zu öffnen; FDP/Volt war für eine "
                "ergebnisoffene Prüfung. Die Grünen hielten eine Öffnung nur für Fuß- und "
                "Radverkehr, Busse und Rettungswagen für sinnvoll.[[rat2023:7]] Ein "
                "Änderungsantrag der Linken zum "
                "Mobilitätsplan wurde abgelehnt, bei vier Ja-Stimmen und zehn "
                "Enthaltungen.[[rat2023:26]]"
            )),
            ChapterPart("Stand 2026", (
                "Wie der Platz auf der Straße Damm aufgeteilt wird, soll ein eigenes Konzept "
                "klären; die Planung dafür wird voraussichtlich 2027 beauftragt. Eine eigene Berechnung der Luftschadstoffe für die Fälle Freigabe "
                "und dauerhafte Sperrung ist derzeit nicht vorgesehen.[[rat2026b:5]]"
            )),
        ),
        sources=(
            _Q_BERICHT2013,
            _Q_PAPIER,
            _Q_RAT2019,
            _Q_RAT2023,
            ChapterSource("rat2026b", ksinr=4708, title="Einwohnerfragestunde"),
        ),
    ),
    Chapter(
        key="amalienbruecke",
        title="Die Amalienbrücke als Ausweichstrecke",
        question="Wie steht es um die Brücke, über die der Autoverkehr seit 2020 ausweicht?",
        fact=("2027/28", "Sanierung geplant"),
        parts=(
            ChapterPart("Mehr Verkehr seit der Sperrung", (
                "Die Amalienbrücke hebt sich nicht und war schon vor der Sperrung die "
                "Hauptverbindung für den Autoverkehr zwischen Innenstadt, Osten und "
                "Süden.[[papier:8]] Nach der Sperrung der Cäcilienbrücke nahm der Verkehr "
                "rund um die Amalienbrücke nach Angaben der SPD zu.[[rat2023:6]] Die Grünen "
                "nannten die Lage dort schon vor der Sperrung unerträglich und verwiesen "
                "auf ihren früheren Antrag für Tempo 30.[[rat2023:7]]"
            )),
            ChapterPart("Zustand und Sanierung", (
                "Die Stadt prüft ihre Brücken regelmäßig nach DIN 1076. Bei der letzten "
                "Prüfung der Amalienbrücke 2024 wurden keine Probleme mit Tragfähigkeit "
                "oder Verkehrssicherheit festgestellt. Wegen ihres Alters stehen "
                "Sanierungen an: 2027 zuerst an der Übergangskonstruktion im Bereich der "
                "Wege neben der Fahrbahn, 2028 an Abdichtung, Fahrbahnübergängen und "
                "Asphalt.[[asb2026:20]]"
            )),
        ),
        sources=(
            _Q_PAPIER,
            _Q_RAT2023,
            _Q_ASB2026,
        ),
    ),
)

# What the council had to answer, and what each group said — read at the
# minutes page by page on 21.12.2026. The preservation of the old bridge:
# Ausschuss für Allgemeine Angelegenheiten (2106) and Rat (2108), both on
# 31.03.2014; the resolution was adopted with five abstentions (2108, p. 30).
# Cars on the new bridge: Rat 26.06.2023 (4089), in the question time. The
# resolution of 25.08.2025 (4502): four groups brought it in (agenda title on
# p. 6), the BSW spoke for its urgency (p. 4). The complaint: Rat 29.06.2026
# (4695). In 2014 Die Linke and Piratenpartei were one group.
_FRAGEN = (
    PartyQuestion("2014", "Alte Brücke erhalten?", "Resolution dafür, gebaut wird neu", (
        PartyAnswer("CDU", "yes", "Erhalt vor Neubau", 2106, 7),
        PartyAnswer("Grüne", "yes", "für den Erhalt", 2108, 28),
        PartyAnswer("SPD", "yes", "erhalten, wenn möglich", 2108, 28),
        PartyAnswer("FDP", "yes", "Prüfung beantragt", 2108, 28),
        PartyAnswer("Die Linke", "partly", "im Wettbewerb prüfen", 2106, 7),
        PartyAnswer("Piraten", "partly", "im Wettbewerb prüfen", 2106, 7),
    )),
    PartyQuestion("2023", "Wieder Autos auf der Brücke?", "noch offen", (
        PartyAnswer("CDU", "yes", "öffnen", 4089, 7),
        PartyAnswer("Die Linke", "yes", "öffnen", 4089, 7),
        PartyAnswer("AfD", "yes", "öffnen", 4089, 7),
        PartyAnswer("Piraten", "yes", "öffnen", 4089, 7),
        PartyAnswer("Grüne", "partly", "nur Rad, Fuß, Bus, Rettung", 4089, 7),
        PartyAnswer("SPD", "partly", "genauer prüfen", 4089, 6),
        PartyAnswer("FDP", "partly", "ergebnisoffen prüfen", 4089, 7),
    )),
    PartyQuestion("2025", "Resolution: schneller bauen", "angenommen", (
        PartyAnswer("Grüne", "yes", "mit beantragt", 4502, 6),
        PartyAnswer("SPD", "yes", "mit beantragt", 4502, 6),
        PartyAnswer("CDU", "yes", "mit beantragt", 4502, 6),
        PartyAnswer("FDP", "yes", "mit beantragt", 4502, 6),
        PartyAnswer("BSW", "yes", "hält sie für dringlich", 4502, 4),
        PartyAnswer("AfD", "no", "wirkungslos", 4502, 6),
        PartyAnswer("Volt", "yes", "mit beantragt", 4502, 6),
        PartyAnswer("Für Oldenburg", "partly", "Symbolpolitik, enthalten", 4502, 6),
    )),
    PartyQuestion("2026", "Beschwerde gegen das Amt", "angenommen", (
        PartyAnswer("FDP", "yes", "beantragt", 4695, 23),
        PartyAnswer("CDU", "yes", "dafür, mit Prüfauftrag", 4695, 23),
        PartyAnswer("SPD", "yes", "dafür", 4695, 24),
        PartyAnswer("Grüne", "yes", "dafür, mit Zweifeln", 4695, 24),
        PartyAnswer("BSW", "yes", "dafür", 4695, 24),
        PartyAnswer("Für Oldenburg", "yes", "sinnvoll", 4695, 24),
        PartyAnswer("AfD", "no", "wirkungslos", 4695, 24),
    )),
)

# What moved. Start of construction: traffic committee 11.02.2013 (p. 8),
# press release 01.07.2026 ("noch Ende 2025 … Baubeginn für 2026
# zugesichert"), the city's page about the works. Completion: council 30.09.2019
# (p. 5, "voraussichtlich bis 2024"), resolution of 25.08.2025 (p. 6, "2021
# wurde verkündet … Ende 2025"), traffic committee 18.11.2024 (p. 17), the
# city's page about the works (17.12.2026). Construction time:
# 15.03.2018 (p. 14, "2 ½ Jahre"), 18.11.2024 (p. 18), 10.07.2026.
_VERSCHIEBUNGEN = (
    Shift("Fertigstellung", (
        ShiftStep("2019-09-30", "erwartet im September 2019", 2025.0, "bis 2024", ksinr=3182, page=5),
        ShiftStep("2021-07-01", "verkündet 2021", 2026.0, "Ende 2025", ksinr=4502, page=6),
        ShiftStep("2024-11-18", "genannt im November 2024", 2028.5, "2028", ksinr=4241, page=17),
        ShiftStep("2026-12-17", "angekündigt im Dezember 2026", 2029.5, "2029", source_url=_BAUSTELLE),
    ), note="Die Angabe von 2021 nennt die Resolution des Rats vom 25.08.2025."),
    Shift("Baubeginn", (
        ShiftStep("2013-02-11", "angekündigt im Februar 2013", 2017.5, "2017", ksinr=1881, page=8),
        ShiftStep("2025-12-15", "zugesichert Ende 2025", 2026.5, "2026", source_url=_PM_DRUCK),
        ShiftStep("2026-12-17", "angekündigt im Dezember 2026", 2027.25, "Frühjahr 2027", source_url=_BAUSTELLE),
    )),
    Shift("Bauzeit", (
        ShiftStep("2018-03-15", "genannt im März 2018", 30, "2 ½ Jahre", ksinr=2904, page=14),
        ShiftStep("2024-11-18", "genannt im November 2024", 30, "30 Monate", ksinr=4241, page=18),
        ShiftStep("2026-07-10", "genannt im Juli 2026", 33, "33 Monate", source_url=_PM_FREIGABE),
    ), kind="bars"),
)

# What each party and group said over the years, each statement read at the
# page of the minutes behind it ([[ksinr:page]]): Verkehrsausschuss
# 11.02.2013 (1881) and 20.05.2019 (3120), Ausschuss für Allgemeine
# Angelegenheiten 29.04.2013 (1962) and 31.03.2014 (2106), Rat 31.03.2014
# (2108), 26.06.2023 (4089), 25.08.2025 (4502) and 29.06.2026 (4695),
# Verkehrsausschuss 11.09.2023 (4064). The group of the speaker is the one
# on the attendance list of that day. Parties with one or two lines only
# (WFO-LKR, Piratenpartei) stand with their lines, without a text here.
_HALTUNGEN = (
    PartyStance("CDU", (
        "2013 beantragte sie, dass Stadt und Bevölkerung beim Entwurf der neuen Brücke mitreden und "
        "die Hunte während des Baus überquert werden kann.[[1862:12]] "
        "2014 gab sie dem Erhalt der Brücke Vorrang vor einem Neubau.[[2106:7]] 2023 sprach sie sich "
        "dafür aus, die neue Brücke wieder für Autos zu öffnen.[[4089:7]] Die Resolution von 2025 "
        "beantragte sie mit.[[4502:6]] 2026 wollte sie prüfen lassen, ob die Stadt den Bau "
        "beschleunigen kann; eine Vorfinanzierung komme nur mit einer Kostenzusage des Bundes in "
        "Betracht.[[4695:23]]")),
    PartyStance("Die Linke", (
        "2013 hielt sie die technischen Gründe für den Neubau für hinzunehmen und wollte beim Ersatz "
        "mitreden.[[1962:3]] 2014 fand sie es sinnvoll, den Vorschlag zum Erhalt in den Wettbewerb "
        "aufzunehmen,[[2106:7]] eine Resolution des Rats hielt sie danach für unnötig.[[2108:29]] 2023 sprach sie sich dafür aus, die neue Brücke wieder für Autos zu "
        "öffnen:[[4089:7]] Eine Sperrung benachteilige Osternburg und führe zu mehr "
        "Ausweichverkehr.[[4064:8]]")),
    PartyStance("Grüne", (
        "2013 fragte sie, ob das denkmalgeschützte Bauwerk abgerissen werden darf,[[1881:7]] und sagte "
        "2014 zu, die Haltung des Rats für den Erhalt in der Jury des Wettbewerbs zu "
        "vertreten.[[2108:28]] 2023 hielt sie eine Öffnung nur für Fuß- und Radverkehr, Busse und "
        "Rettungswagen für sinnvoll.[[4089:7]] Die Resolution von 2025 beantragte sie mit.[[4502:6]] "
        "Den Anträgen von 2026 stimmte sie zu, mit Zweifeln an der Umsetzbarkeit.[[4695:24]]")),
    PartyStance("SPD", (
        "2014 warb sie für eine Resolution, die Brücke wenn möglich zu erhalten.[[2108:28]] 2023 hielt "
        "sie eine genauere Prüfung für nötig, bevor über Autos auf der neuen Brücke entschieden "
        "wird.[[4089:6]] Die Resolution von 2025 beantragte sie mit.[[4502:6]] Die "
        "Fachaufsichtsbeschwerde von 2026 unterstützte sie.[[4695:24]]")),
    PartyStance("FDP", (
        "2014 beantragte sie im Rat, den Erhalt der Brücke fair und neutral zu prüfen.[[2108:27, 2108:28]] 2023 war die "
        "Gruppe FDP/Volt dafür, eine Sperrung für Autos ergebnisoffen zu prüfen.[[4089:7]] Die "
        "Resolution von 2025 beantragte die Fraktion mit,[[4502:6]] 2026 beantragte sie die "
        "Fachaufsichtsbeschwerde gegen das Wasserstraßenamt.[[4695:23]]")),
    PartyStance("BSW", (
        "2025 hielt sie die Resolution für dringlich: Die Stadt dürfe sich die Entwicklung nicht mehr "
        "gefallen lassen.[[4502:4]] 2026 nannte sie es einen Skandal, dass der Bund kein Geld für die "
        "Brücke bereitstellt, und stimmte der Fachaufsichtsbeschwerde zu. Über eine Vorfinanzierung "
        "müsse noch einmal nachgedacht werden.[[4695:24]]")),
    PartyStance("AfD", (
        "2019 fragte sie, warum trotz lange bekannter Schäden nicht rechtzeitig geplant "
        "wurde.[[3120:10]] 2023 war sie dafür, die neue Brücke für Autos zu öffnen.[[4089:7]] Die "
        "Resolution von 2025[[4502:6]] und den Beschluss von 2026 hielt sie für "
        "wirkungslos.[[4695:24]]")),
    PartyStance("Für Oldenburg", (
        "2025 enthielt sich die Gruppe bei der Resolution, die sie für Symbolpolitik hielt.[[4502:6]] "
        "2026 hielt sie die Fachaufsichtsbeschwerde für sinnvoll und bezweifelte, dass die Stadt die "
        "Finanzierung auslegen kann.[[4695:24]]")),
)

# Where the bridge stood and the new one is built: between the end of the
# street Damm (53.133374, 8.219828) and the start of the Bremer Straße
# (53.132969, 8.220165) in OpenStreetMap, 50 m apart across the canal, drawn
# 10 m wide. The geocoder's hit for the name is a law office next to it.
_LAGE = (
    (8.2198950, 53.1333941),
    (8.2202320, 53.1329891),
    (8.2200980, 53.1329489),
    (8.2197610, 53.1333539),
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
        "Behelfsbrücke, Entwurf, Auftrag, Zeitplan und Kosten."
    ),
    search_terms=("Hubbrücke",),
    public_lead="Eine neue Hubbrücke über den Küstenkanal, zwischen Damm und Bremer Straße.",
    public_summary=(
        "Die Cäcilienbrücke von 1927 verband die Innenstadt mit Osternburg. Seit April 2020 "
        "ist sie gesperrt, Überbau und Türme sind abgerissen. An derselben Stelle lässt der "
        "Bund eine neue Brücke bauen, der Auftrag ist vergeben. Bis sie fertig ist, führt "
        "eine Behelfsbrücke zu Fuß über den Kanal; Räder werden geschoben.",
    ),
    public_blocks=(
        TextBlock(
            "Was gebaut wird",
            "Wieder eine Hubbrücke am alten Standort: ein beweglicher Überbau zwischen vier "
            "Türmen. Sie lässt sich einen Meter höher heben als die alte. Wer zu Fuß "
            "unterwegs ist, kommt auch bei gehobener Brücke hinüber, über Treppen.",
            chapter="entwurf",
        ),
        TextBlock(
            "Wer baut",
            "Die Brücke gehört dem Bund. Zuständig ist das Wasserstraßen- und "
            "Schifffahrtsamt Weser-Jade-Nordsee, gebaut wird vom Oldenburger Unternehmen Ludwig "
            "Freytag. Der Rat entscheidet über den Bau nicht; die Stadt hat ihre "
            "Anforderungen eingebracht und drängt auf Tempo.",
            chapter="zustaendig",
        ),
        TextBlock(
            "Wer zahlt",
            "Den Neubau bezahlt der Bund. Die Stadt beteiligt sich nur an dem, was sie "
            "zusätzlich verlangt: an breiteren Rad- und Fußwegen auf der neuen Brücke.",
            chapter="zustaendig",
        ),
        TextBlock(
            "Worüber gestritten wird",
            "Bis 2015 ging es darum, ob das Baudenkmal erhalten werden kann. Seit der "
            "Sperrung geht es um die Verzögerungen: Der Rat hat 2025 eine schnellere "
            "Planung gefordert und 2026 eine Dienst- und Fachaufsichtsbeschwerde gegen das "
            "zuständige Amt beschlossen. Offen ist, ob über die neue Brücke wieder Autos "
            "fahren.",
            chapter="bund",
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
        Fact("Baufirma", "Ludwig Freytag, Oldenburg", source_url=_BAUSTELLE, source_label=_STAND_BAUSTELLE),
        Fact("Bis zum Neubau", "Behelfsbrücke, Räder werden geschoben",
             source_url=_BAUSTELLE, source_label=_STAND_BAUSTELLE),
        Fact("Bauzeit", "33 Monate",
             source_url=_PM_FREIGABE, source_label="Stadt Oldenburg · 10.07.2026"),
    ),
    chapters=_KAPITEL,
    chapters_checked="2026-12-22",
    party_questions=_FRAGEN,
    shifts=_VERSCHIEBUNGEN,
    stances=_HALTUNGEN,
    site=_LAGE,
    key_figures=(
        # Position paper of the city (2013), page 7: "werktäglich bis zu
        # 15.000 Fahrräder" and "werktäglich mit ca. 9.000 Kraftfahrzeugen".
        KeyFigure(
            value="15.000", unit="Fahrräder am Werktag",
            label="fuhren höchstens über die alte Brücke, zeitweise mehr als Autos",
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
            label="rechnete der Bund 2015 für einen Nachbau, weniger als für den Teilerhalt",
            matter_key="", kind="bars", ksinr=2331, page=7,
            note="Kosten über 80 Jahre, auf einen Betrag umgerechnet. Verglichen wurde ein "
                 "Nachbau der alten Brücke, nicht der heutige Entwurf.",
            parts=(
                FigurePart("Nachbau", 13, "13 Mio. €"),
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
        Phase("Auftrag vergeben", date="2026-12-17", date_label="Ende 2026", source_url=_BAUSTELLE,
              status="Auftrag vergeben"),
        Phase("Baubeginn", status="Baubeginn voraussichtlich im Frühjahr 2027",
              plan="voraussichtlich Frühjahr 2027"),
        Phase("Freigabe", plan="voraussichtlich 2029"),
    ),
    images=(_BILD_1939, _BILD_2013, _BILD_2021, _BILD_ENTWURF),
    title_image=1,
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
    beispielfragen_kurz=(
        "Wie ist der aktuelle Stand?",
        "Wer bezahlt die neue Brücke?",
        "Dürfen später wieder Autos fahren?",
    ),
    frage_zu="zur Cäcilienbrücke",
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
    hide_related_slugs=("seebruecke", "muehlenhunte"),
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
        _M_RESOLUTION_2025,
        _M_RAT_2026,
    ),
    stations=(
        (_M_RAHMEN, "Rahmenbedingungen für den Wettbewerb"),
        ("v:24/0252", "Sachstandsbericht zu Abriss und Neubau"),
        (_M_RESOLUTION_2025, "Resolution: schneller planen und bauen"),
        (_M_RAT_2026, "Beschwerde gegen das zuständige Amt"),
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
