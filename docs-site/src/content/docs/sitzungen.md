---
title: Sitzung & Tagesordnungspunkt
description: Sitzungsübersicht, Dossiers, Anträge und Argumente je Tagesordnungspunkt sowie Mitlesen und Live-Verfolgung der Ratssitzung.
---

Die Sitzungsseite zeigt dieselbe Tagesordnung in drei Phasen. Vor der
Sitzung stehen die Unterlagen bereit, währenddessen hebt die Seite den
laufenden Tagesordnungspunkt hervor und nach der Sitzung zeigt sie
die Ergebnisse.

Alles hier liegt hinter [Feature-Schaltern](/docs/referenz/feature-schalter/).
Der Abschnitt nennt jeweils den Schalter; ohne ihn zeigt die Oberfläche die
ältere Fassung oder die Karte nicht.

| Teil | Schalter | Wo im Code |
|---|---|---|
| Sitzungsseite als Kurs | `sitzung-kurs` | `council/course.py`, `CouncilStore.session_course` |
| Seite je Tagesordnungspunkt | `punkt-seite` | `GET /api/council/session/{ksinr}/item` |
| Dossier aus den Unterlagen | `aus-den-unterlagen`, `folgetexte-aus-dossier` | `council/template_dossier.py`, `council/evidence.py` |
| Änderungsanträge | `aenderungsantraege` | `council/motions.py` |
| Argumente und Fraktionen | `punkt-argumente` | `council/arguments.py` |
| Kasten „Im Haushalt“ | `haushalt-am-punkt` | `council/punkt_haushalt.py` |
| Fachwörter aus der Vorlage | `begriffe-aus-vorlage` | `council/vorlage_begriffe.py` |
| Umfeld: Ort, Ähnliches, Video, Beteiligung | `punkt-umfeld` | `council/punkt_umfeld.py` |
| Wahlprogramme zum Punkt | `wahlprogramm-am-punkt` | `council/programm_bezug.py` |
| Mitlesen und eigener Mitschrieb | `mitlesen`, `mitschrieb` | `app/(app)/council/sitzung/mitlesen/` |

## Kurs der Sitzung

Die Sitzungsseite (`/council/sitzung`) zeigt eine Sitzung als Linie mit Bojen:
Jede Boje steht für einen Tagesordnungspunkt, jedes Band für eine Etappe.
Der Server berechnet die Zuordnung. `council/course.py` bildet die Zeilen
der Tagesordnung und vorberechnete Angaben aus dem Store ohne Seiteneffekte
auf ein Dictionary gemäß `SessionCourse` (`web/backend/app/antworten.py`) ab.
Web und App übernehmen die Darstellung.

**Nur Rubriken eröffnen eine Etappe.** Der erste Entwurf machte aus jedem
Oberpunkt ohne Vorlage eine Etappe. Der Bauausschuss vom 27.08.2026 trägt
aber elf Überschriften der Art „Bauleitplanung Meerweg“ mit je zwei
Unterpunkten; daraus wären elf Etappen mit zwei Bojen geworden. Solche
Überschriften benennen ein Vorhaben. Ihre Punkte bleiben in „Beschlüsse und
Berichte“ und tragen die Gruppe als Feld. Eine Etappe eröffnen nur Rubriken
wie „Anträge der Fraktionen“ oder die Ausschuss-Abschnitte im Rat.

**Beschluss und Punkt gehören über die Nummer zusammen — mit einer Ausnahme.**
In 15 Sitzungen seit 2018 enthält das Protokoll eine zweite Liste mit eigener
Nummerierung. Allein über die Nummer bekam „Genehmigung des Protokolls“ am
18.12.2023 den Beschluss zum Haushalt 2024. Verfahrenspunkte und
Ausschuss-Überschriften nehmen deshalb nur einen Beschluss an, der ein Wort mit
ihnen teilt (`course.py::decision_fits`).

**Lottis Satz zur Sitzung.** Den Kopf der Seite trägt ein Satz, der sagt, was
ansteht. Es gibt ihn zweimal: gerechnet (`course.py::summary_sentence`,
zuverlässig, klingt aber wie ein Formular) und von einem Modell geschrieben
(`council/session_summary.py`), aus genau denselben Angaben: Titel, Art,
„wichtig“ samt Grund, Kurzfassung je Punkt und nach dem Protokoll das
Ergebnis. Der geschriebene Satz entsteht beim Eintreffen der Tagesordnung und
noch einmal mit dem Protokoll. Die Seite zeigt ihn, solange er zum Stand der
Tagesordnung passt, sonst den gerechneten.

**Wann das Protokoll kommt.** Nach der Sitzung nennt die Seite eine Schätzung
(`council/protokoll_erwartung.py`). Ein Protokoll wird in der nächsten Sitzung
desselben Gremiums genehmigt und erscheint meist wenige Tage danach: Von 20
Protokollen mit echtem Eingangsdatum kamen 17 ein bis vier Tage nach der
nächsten Sitzung (gemessen am 12.11.2026). Ferien stecken damit schon im
Kalender. Steht die nächste Sitzung noch nicht fest, schätzt der Code ihren
Abstand aus derselben Jahreszeit früherer Jahre.

**Fragen in der Einwohnerfragestunde** heißen auf der Seite nach ihrem Betreff
(„Einwohnerfrage 3: Lärmschutz am Schlossplatz“). Die Stadt nennt die Dateien
manchmal nach der Person, die fragt. Dieser Name kommt nicht in die Datenbank:
Der Scraper ersetzt ihn beim Einlesen (`council/citizen_questions.py`), also
fehlt er auch im MCP-Dienst, in Änderungsmails und in „Frag den Rat“. Ohne
lesbaren Betreff bleibt „Einwohnerfrage 3“.

### Die Tagesordnung als Liste

Schalter `tagesordnung-liste`. Dieselbe Tagesordnung in zwei Ansichten: die
Karten auf der Linie (`session-page.tsx`) und eine Liste mit einer Zeile je
Punkt (`components/session/agenda-list.tsx`). Was beide brauchen, steht in
`components/session/agenda-context.ts`.

- **Vorgabe**: unter 744 px die Liste, darüber die Karten. Die eigene Wahl
  liegt im Browser (`ratslotse.agenda-view`) und gilt für jede Sitzung
  (`lib/agenda-view.ts`). Der Server liefert immer die Karten aus, weil in
  ihnen der Text steht, den Suchmaschinen lesen.
- **Sprünge**: Zeilen und Karten tragen dieselben Kennungen (`topDomId`,
  `stageDomId`). Geteilte Punkte, die Bojen des Kurses und die Etappenleiste
  führen deshalb in beiden Ansichten ans Ziel.
- **Suche**: ab zehn öffentlichen Punkten, im Browser und ohne eigene Abfrage.
  Alle Wörter müssen vorkommen, in Titel, Nummer, Antragsteller, Etappe,
  Kurzfassung, Vorlagennummer oder im Titel einer Unterlage; den Text der
  Unterlagen liest sie nicht. Steht das Wort nicht in der Zeile, zeigt sie die
  Fundstelle. Das Suchwort steht in der Adresse (`?suche=`), damit die Treffer
  nach dem Zurück aus einem Punkt wieder da sind.
- **Titel**: `listTitle` lässt weg, was an jedem Punkt gleich ist („der Stadt
  Oldenburg (Oldb)“), und stellt bei über- und außerplanmäßigen Ausgaben den
  Betrag voran. Karten und Punkt-Seiten behalten den vollen Titel.

## Die Punkt-Seite

Jeder Tagesordnungspunkt hat eine eigene Seite (`/council/punkt`) mit
Kurzfassung, Vorgeschichte, Unterlagen und „Frag den Rat“ zu genau diesem
Punkt. Die Karten der Sitzungsseite führen dorthin. Beide Seiten lassen sich
drucken; der Titel trägt dafür die Klasse `print-keep`, weil der Druck sonst
jede Kopfzeile ausblendet.

Die Lesespalte steht in Reitern: Überblick (Kurzfassung, Dossier, Haushalt,
Wahlprogramme, Ähnliches), Argumente, Fraktionen, Vorgeschichte, Unterlagen
und, hinter dem Schalter `notizen`, Meine Notiz. „Frag den Rat“ steht am
Handy direkt unter dem Titel, auf breiten Bildschirmen in der Seitenspalte, die
beim Lesen mitläuft. Es antwortet zuerst aus den
[Unterlagen des Punkts](/docs/frag-den-rat/#auf-der-seite-eines-beschlusses-oder-punkts).
So stehen Notiz und Chat nebeneinander, und die Notiz bleibt
beim Scrollen neben einem langen Chat stehen. Nur der Notiz-Reiter wird
gemerkt (`sessionStorage`): Wer eine Sitzung Punkt für Punkt mitschreibt,
landet mit „Weiter“ wieder in der Notiz. Die folgenden Abschnitte sind die
Bausteine dieser Seite. Sie haben eine gemeinsame Regel: Was ein
Modell schreibt, wird im Code gegen die Quelle geprüft, und was sich nicht
belegen lässt, erscheint nicht.

### Beschluss und Punkt: ein Kopf, dann Reiter

Schalter `beschluss-kopf`. Die Seite eines Beschlusses (`/council/decision`) und
die eines Punkts bekommen denselben kurzen Kopf und dieselben Reiter
(`web/frontend/components/council-detail/`): Überblick, Vorlage, Verlauf,
Unterlagen, Meine Notiz, am Punkt dazu Argumente und Fraktionen. Eckdaten, Karte
und „Frag den Rat“ stehen am Rechner daneben. Ohne den Schalter gelten die
beiden Ansichten in `app/(app)/council/decision/view.tsx` und
`app/(app)/council/punkt/view.tsx`; die Bausteine sind dieselben.

- **Alle Reiter stehen im ausgelieferten HTML,** geschlossene mit
  `display: none`. Suchmaschinen lesen sie, und beim Drucken über den Browser
  stehen sie untereinander. Nur die Notiz wartet, bis sie jemand öffnet.
- **Adressen von außen:** `#verlauf`, `#unterlagen`, `#notiz` und die übrigen
  Namen öffnen den Reiter; ein Ziel innerhalb eines Reiters (`#antraege`,
  `#abstimmung`, `#warum`) öffnet ihn und rollt dorthin. Der offene Reiter steht
  in der Adresse, damit der Weg zurück wieder dort ankommt.
- **Das Ergebnis** nennt die gezählten Stimmen mit dem Wort des Protokolls.
  Auf welcher Seite die Gegenstimmen eines abgelehnten Antrags standen, sagt nur
  der Reiter „Verlauf“, und nur, wo das Protokoll es hergibt
  (`council/dissent.py`).
- **Orte am Beschluss** (`places`) kommen aus derselben Rechnung wie am Punkt
  (`council/punkt_umfeld.py`).
- **Messung** `beschluss-kopf`: ob nach dem Öffnen ein weiterer Reiter oder eine
  Quelle geöffnet wird, je Aufruf höchstens einmal, ohne zu speichern welche.

### Was vor und nach der Sitzung liegt

Schalter `sitzung-vorbereitung`, Daten aus `council/store_outlook.py`. Der
Kurs bekommt sie nur auf Nachfrage (`session_course(ksinr, outlook=True)`);
Mails und der Satz zur Sitzung rechnen weiter ohne sie.

- **Nächste Stationen** (`next_stops`): Steht dieselbe Sache schon auf einer
  späteren Tagesordnung, führt die Station dorthin. Sonst gilt der Plan aus
  dem Kopf der Vorlage („Beratungsfolge“, `report_facts.planned_sequence`),
  aber nur, wenn die Sitzung selbst darin steht, der Punkt hier weder vertagt
  noch zurückgezogen wurde und nichts dagegen spricht, was seitdem geschah:
  eine Vertagung unterwegs, eine andere Tagesordnung desselben Gremiums, ein
  Beschluss des Rats, der Sitzungskalender. Ein geplanter Termin, der schon
  vorbei ist, erscheint nie als Plan. Nachgerechnet an den Sitzungen von 2026:
  192 von 198 geplanten öffentlichen Stationen kamen so, sechs wurden vertagt
  oder umgelenkt. Der Verwaltungsausschuss steht als nichtöffentlich da. Im
  Kalender fehlt er fast immer; er tagt am Abend des Rats und fällt mit dessen
  Termin weg.
- **Vorgeschichte über Nummern hinweg**: „26/0681“ und „26/0681/1“ sind eine
  Sache, ebenso ein Antrag ohne Vorlage, der mit gleichem Titel, Absender und
  Datum in mehreren Gremien steht (`course.motion_stem`). Zwei Monatsberichte
  teilen sich das Jahr über eine Nummer (26/0019, 26/0019/1 …) und werden am
  Titel erkannt und nicht verbunden. Die Zahl der Fassungen taugt dafür nicht:
  Der Neubau der Grundschule Wechloy (24/0264) hat vier und ist eine Sache.
  Innerhalb eines Tages entscheidet die Uhrzeit, der Ausschuss um 16 Uhr steht
  vor dem Rat um 18 Uhr.
- **In der Vorlage genannt** (`cited_templates`): frühere Vorlagen, deren
  Nummer im Text dieser Vorlage steht, höchstens drei, mit dem festgehaltenen
  Ergebnis. Ähnliches wird hier nicht gesucht.
- **Themenseite**: Der Verweis erscheint, wenn der Titel das Thema beim Namen
  nennt und die Regeln der Themenakte ihn annehmen
  (`themenakten.dossier_link_for_title`).
- **Nächste Sitzung** (`next_scheduled`): der Termin aus dem Kalender, solange
  es zu ihm noch keine Tagesordnung gibt. `next_session` bleibt der Verweis
  auf eine Sitzung mit Kennung; die App liest dort eine Nummer.

Steht ein Termin schon als Station da, lässt das Dossier seinen Satz dazu weg
(„Der Rat berät am …“). Nennt der Satz ein Gremium, das an dem Tag nicht unter
den Stationen ist, bleibt er stehen.

### Aus den Unterlagen: das Dossier

Ziel ist, dass man die Unterlagen nur noch zum Gegenlesen braucht. Je Vorlage
schreibt **ein** Modellaufruf alle Abschnitte: Beschlussvorschlag in einfachen
Worten, Kosten, Änderungen, Betroffene, Kennzahlen, Haltung der Verwaltung,
was danach passiert, dazu einen Inhaltssatz je Unterlage. Ein Aufruf statt
mehrerer ist rund 70 % günstiger.

Davor steht eine Vor-Ernte ohne Modell (`council/dossier_harvest.py`):

- die **Form** der Vorlage aus Vorlagenart, Titelendung und den Typen der
  Anlagen. Sie steht als feste Tatsache im Prompt; Berichte und Anfragen (F7)
  bekommen dazu einen eigenen Auftrag (s. u.).
- **Kandidaten mit Seite**: Beträge, Daten, Paragrafen. Sie stehen als feste
  Fakten im Prompt, und ein Betrag oder Datum im Dossier muss unter ihnen sein.

Danach prüft `council/evidence.py` jede Aussage, ebenfalls ohne Modell. Eine
Aussage bleibt nur, wenn alles gilt:

1. Die Quelle ist bekannt (`V1`, `A1` …).
2. Das Zitat steht wörtlich in der Quelle, mindestens 30 Zeichen lang. Die
   Seitenzahl wird aus der Fundstelle berichtigt, nicht vom Modell übernommen.
   Verglichen wird ohne Leerraum, Trennstriche, Anführungs- und
   Aufzählungszeichen, Ligaturen aufgelöst. Trägt eine Ligatur im PDF gar kein
   Zeichen („bestägt“), gilt im zweiten Versuch ein Zitat, das bis auf die
   Ligatur-Paare (`ti`, `tt`, `ft` …) stimmt; Ziffern müssen weiter genau
   stimmen.
3. Jede Mengenangabe des Satzes steht im Zitat.
4. Wertungs- und Ergebniswörter nur, wenn das Zitat sie trägt.
5. Keine Aktenzeichen in Klammern, höchstens 220 Zeichen.
6. Keine Person mit Anrede, die nicht im Zitat steht.
7. Im Satz keine Adresse, kein `@`, keine Telefonnummer.

Ein Abschnitt, dessen Aussagen alle fallen, steht auf `unsupported` und nie
auf „steht nicht drin“. Das ist ein Unterschied: Das eine heißt „wir konnten
es nicht belegen“, das andere wäre eine Behauptung über die Vorlage.

**Berichte (Form F7).** Ein Bericht beschließt nichts, sein Inhalt sind seine
Befunde. Ohne eigenen Auftrag hatte er im Schema keinen Ort dafür: „Zahlen“
schloss Geld aus, „Kosten“ meint nur den Beschluss. Beim Quartalsbericht der
Beteiligungen (26/0818) standen deshalb drei Zahlen und Sätze über den
Vorgang da, wo elf Gesellschaften und Betriebe mit Plan und Hochrechnung
berichten. Seit 11/2026 hängt an der Eingabe einer F7-Vorlage der Zusatz
`template_dossier_report` (`kern/prompts.py`): unter „Was berichtet wird“
(bis 8) erst der Auftrag, dann das Gesamtergebnis, dann die Kernbefunde mit
ihrer Zahl; Folgen und Ursachen unter „Was sich daraus ergibt“; unter „Zahlen“
auch Geld (bis 10); Termine einer Terminliste (bis 8, `GRENZEN_FORM`). Die
Kandidaten einer Anlage reichen bei Berichten bis 80 je Art statt 25 — vorher
endete die Liste des Quartalsberichts auf Seite 4 von 14. Nur die Prüfsumme der
F7-Dossiers ändert sich (`BERICHT_VERSION`), der übrige Bestand läuft nicht neu.

Gemessen am 23.11.2026 an 25 Berichten, je zwei Läufe alt und neu, blind
verglichen von Gutachter-Agenten gegen die Quelltexte: neu besser in 37 von 50
Vergleichen, alt in 12; Kernabdeckung im Mittel 2,2 → 2,9 von 5, Füllstoff
3,2 → 2,3. Bei Finanz- und Quartalsberichten gewann neu alle 14 Vergleiche.
Der Preis: mehr Aussagen, mehr Fehler — bestätigt 10 gegen 5, fast immer eine
Zahl, die einem Teil gehört und dem Ganzen zugeschrieben wird.

**Viele Anlagen: Vorrang statt reihum.** Das Lesebudget (110.000 Zeichen) geht
reihum an die Lese-Anlagen, die kürzeste zuerst. Beim Haushaltsentwurf 2027
(26/0835: 30 Anlagen, 2,2 Mio. Zeichen, 20 davon Lesestoff) bekamen so die
kleinen Änderungslisten ihren Anteil und der Vorbericht nichts. Reicht das
Budget nicht für `ANLAGE_MIN` je Anlage, lesen seit 11/2026 nur die mit dem
höchsten `vorrang` — Label (Vorbericht, Zusammenfassung, Konzept,
Änderungsliste …) plus Anteil an Fließtext; Teilhaushalte sind Tabellen —,
so viele, dass jede `ANLAGE_KNAPP` (15.000) bekommt. Die übrigen stehen mit
ihrem Kopf im Belegmaterial. Ergebnis am Haushaltsentwurf: Fehlbedarf
170.145.721 € aus dem Vorbericht statt Randzahlen aus den Teilhaushalten.

**Inhaltssätze für jede Anlage mit Text**, auch fürs Belegmaterial (aus dem
Kopf). Belegt werden dürfen sie mit dem Titel der Titelseite
(`GIST_QUOTE_MIN`, 15 statt 30 Zeichen). Die Gegenlese-Liste zeigt sie unter
dem Namen der Unterlage, mit KI-Stern. `max_tokens` wächst mit der Zahl der
Unterlagen (je 150, höchstens 16.000).

**Eine leere Antwort ist kein Dossier.** Trägt die Antwort keinen einzigen
Abschnitt (leer oder kein JSON), endet der Aufruf mit `LeeresDossier` und die
Zeile auf `failed`; der nächste Lauf holt sie nach. Bis 11/2026 entstand
daraus ein Dossier aus lauter „steht nicht drin“ (im Messlauf 3 von 50
Antworten).

**Vergangene Stationen.** Eine Sitzung, die vorbei ist, zeigt das Dossier
zum Sitzungstag — keine Unterlage, die erst danach kam. Wurde dasselbe Material
später nur neu gelesen (gleiche Dokumente, neuer Auftrag oder reparierter
Text), gilt die neuere Lesung (`item_dossier_view`).

Gespeichert wird je Quellenlage eine Zeile in `template_dossiers`
(Schlüssel: Gegenstand plus Hash der Quellen). Kommt eine Anlage dazu,
entsteht eine neue Fassung, die alte bleibt als Geschichte stehen.
„Danach dazugekommen“ nennt, was die gezeigte Fassung nicht kannte: Verglichen
werden die Dokumente mit ihrer Liste `material`, nicht Daten. Ältere Dossiers
ohne diese Liste zeigen die Zeile nicht.

Der Cron `scripts/vorlagen_dossiers.py` baut die Dossiers für die Vorlagen von
drei Tagen zurück bis 21 Tage voraus, mit einer Kostengrenze je Lauf
(`DOSSIER_MAX_USD`). Vorher holt er Vorlagen und Punkt-Texte nach, die erst
nach dem Morgenlauf auf die Tagesordnung kamen: Der Haushaltsentwurf 2027
(26/0835) wurde am Sitzungstag nachgetragen, die Vorlage holte nur
`check_protocols` am nächsten Morgen — dann lag die Sitzung schon außerhalb
des Fensters, und es entstand nie ein Dossier. Mit dem
Schalter `folgetexte-aus-dossier` lesen auch Kartentext und Tragweite die
belegten Dossier-Zeilen statt des Rohtexts der Vorlage.

### Änderungsanträge

`council/motions.py` liest je Antrag, was er an welcher Stelle will: alt
gegen neu, mit Belegen. Ein Modellaufruf je Antrag, sobald er eintrifft. Die
Basis, gegen die geändert wird, löst der Code auf, wo er kann:

- **Paragraf als Anker.** Nennt der Antrag „§ 24 Absatz 2“ und liegt das
  Regelwerk am Punkt, holt der Code den geltenden Wortlaut selbst. Das „alt“
  ist dann kein Modelltext, und der Wortvergleich zeigt die Änderung Wort für
  Wort („zwei Tage“ wird „eine Woche“).
- **Beschlussvorschlag.** Ersetzt der Antrag ihn, steht er als Quelle daneben.
- **Andere Fassung.** Nennt der Antrag eine andere Fassung derselben Vorlage
  („26/0351/1“ am Punkt 26/0351/2) oder nennt er eine Nummer selbst als seinen
  Gegenstand („Änderungsantrag zur Vorlage …“, „… (Vorlage 16/0667) wird wie
  folgt ergänzt“), ist sie die Basis, und das Ergebnis sagt das. Jede andere Nummer im Text ist nur ein Verweis.

Zwei Angaben liest der Code bei jeder Anzeige frisch aus dem Text, ohne Modell:

- **Absender** (`applicants`): der Name der Datei, sonst Briefkopf und
  Unterschrift. Eine Fraktion, die der Antrag nur erwähnt oder auf deren Antrag
  er antwortet, ist kein Absender. Stellt laut Tagesordnung ein beratendes
  Mitglied den Antrag, steht dort keine Fraktion.
  Bei gemeinsamen Anträgen zählt der ganze Anfang, und eine Ratsgruppe steht
  für ihre Mitglieder.
- **Beschlussvorschlag im Wortlaut** (`wording`): von der Überschrift bis zur
  Zeile „Begründung“, ein Punkt je Zeile. Fehlt eine der beiden Zeilen, gibt es
  keinen Wortlaut, sondern nur das belegte Zitat und den Link zum PDF.

Jede Aussage des Modells geht durch dieselbe Belegprüfung wie das Dossier.
Lieber ein leeres Feld als ein falsches Alt-neu-Paar.

Anträge kommen oft erst kurz vor der Sitzung. Der Cron
`scripts/antraege_nachzuegler.py` liest deshalb an Sitzungstagen und am Tag
davor die Tagesordnung viermal neu und lädt, was dazugekommen ist. Nach dem
Protokoll trägt die Seite das Ergebnis je Antrag nach.

### Argumente und Fraktionen

Zwei Reiter, mit Absicht verschieden gebaut (`council/arguments.py`):

- **Fraktionen entstehen ohne Modell.** Die Wortbeiträge in `council_speeches`
  sind schon Paraphrasen aus dem Protokoll. Sie werden nur nach Fraktion
  geordnet. Was das Protokoll keiner Fraktion zuordnet, steht unter „Fraktion
  im Protokoll nicht genannt“.
- **Argumente ordnet ein Modell** zu Streitpunkten mit Dafür und Dagegen. Es
  bekommt nummerierte Quellen und muss zu jeder Aussage die Kennung nennen.
  Nach dem Parsen übernimmt Ratslotse Person, Fraktion, Gremium, Datum und
  Seite direkt aus dem Wortbeitrag. Aussagen ohne gültige Kennung und
  Streitpunkte ohne beide Seiten entfallen.

Rund die Hälfte der Wortbeiträge trägt im Protokoll keine Partei. Steht die
Person eindeutig in der Anwesenheitsliste derselben Sitzung und sitzt dort für
eine Fraktion, kommt die Zuordnung von dort (`fill_factions`), ohne Modell.

### Im Haushalt

Der Kasten zeigt Zahlenreihen aus dem [Haushalts-Bestand](/docs/haushalt/) zu
dem, was die Vorlage nennt, damit ein Betrag eine Größenordnung bekommt:
481.300 Euro mehr für den Rettungsdienst stehen dann neben 65 Millionen im
Teilhaushalt. Von 983 öffentlichen Punkten mit Vorlage seit 11/2025 nennt
rund jeder sechste etwas, wozu es eine Reihe gibt.

`council/punkt_haushalt.py` arbeitet ohne Modell und ordnet nur zu, was die
Vorlage ausdrücklich nennt:

- die Nummer eines Teilhaushalts oder Produkts, aber nicht aus dem Satz zur
  Deckung („gedeckt durch Mehrerträge im Teilhaushalt 04“ ist die Quelle des
  Geldes, nicht der Gegenstand),
- den Namen eines städtischen Betriebs zusammen mit einem Finanzwort,
- eine Steuer, die Schulden oder den Haushalt als Ganzes im Titel.

Der Kasten ist für alle sichtbar, wie der ganze Haushalt seit 12/2026.

**Entwurf und Ergebnis** (Schalter `sitzung-vorbereitung`). Im Herbst 2026 war
jeder zweite Punkt zu einem Teilhaushalt der Entwurf für 2027 selbst, und der
Kasten endete bei 2026. Mit dem Schalter kommt dazu:

- **Die Zeile des Entwurfs**, als solche gekennzeichnet. Sie stammt aus den
  gedruckten Summenzeilen des Teilhaushaltsplans
  (`budget_accounts.printed_totals`), nicht aus der Summe der Konten: Der
  Parser lässt Posten mit uneindeutigen Spalten weg, und beim
  Teilhaushalt 02 fehlten dadurch 200.000 €. Die Zeile erscheint nur, wenn der
  Entwurf für das Vorjahr denselben Ansatz druckt wie der beschlossene
  Haushalt. Ist der Haushalt beschlossen, ersetzt ihn die normale Planzeile.
- **Was umgezogen ist.** „Kultur, Museen, Sport“ heißt im Entwurf 2027
  „Kultur und Museen“ und fällt von 39,7 auf 27,4 Mio. €. Das sähe nach einer
  Kürzung aus, tatsächlich steht der Sport jetzt im Teilhaushalt 12.
  `sub_budget_renamed` liest das aus den Namen: Ein Wort verschwindet hier und
  taucht im selben Jahr bei genau einem anderen auf. Ändert sich nur die
  Schreibweise, steht nichts da.
- **Was aus dem Plan wurde**, unter der Tabelle: für abgeschlossene Jahre die
  Aufwendungen aus dem Jahresabschluss, für offene die jüngste Prognose aus den
  Finanz- und Leistungsberichten. Die Abweichung kommt aus der Quelle.
  Vergleicht sie mit einem anderen Plan als dem in der Tabelle (die Abschlüsse
  2018 und 2020 zählen Nachträge und Reste mit), nennt der Satz diesen Plan.

Alle Zahlen des Kastens zu einem Teilhaushalt sind **ordentliche**
Aufwendungen. Die Übersichtstabelle der Finanz- und Leistungsberichte
(`council_budget_execution`) zählt außerordentliche mit und taugt deshalb nicht
zum Vergleich: Am 30.09.2026 lag Teilhaushalt 06 dort genau im Plan, auf seiner
eigenen Seite im selben Bericht eine halbe Million darüber. Der Kasten liest
daher die Zeile „ordentliche Aufwendungen“ von dieser Seite
(`budgetberichte.printed_ordinary_expenses`) und zeigt sie nur, wenn der Ansatz
darin der beschlossene ist.

Zahlen zu einem **Produkt** stammen in jedem Jahr aus dem Entwurf der
Verwaltung, nicht aus dem beschlossenen Haushalt; die Zeile unter der
Überschrift sagt das.

Die Nummer eines Teilhaushalts steht nur in den Produktlisten, der
Haushaltsplan führt Namen. `teilhaushalt_plan` ordnet sie über alle Jahre zu
und gleicht Schreibweisen an („Personal- u.“ und „Personal- und“). Von 2020 bis
2026 findet so jede der dreizehn Nummern genau einen Bereich.

### Fachwörter aus der Vorlage

Das geprüfte Glossar (`kern/glossar.py`) deckt, was oft vorkommt. Was nur in
einer Vorlage steht („Rotor-out-Planung“, „Komplementärin“), steht dort nie.
`council/vorlage_begriffe.py` ergänzt das je Vorlage mit zwei Modellen, weil
eines nicht reicht. Gemessen an 20 Vorlagen mit 49 Begriffen: Das kleine
Modell findet die richtigen Wörter, aber jede 25. Erklärung ist falsch und
jeder neunte Begriff allgemein bekannt. Also schlägt das kleine vor
(`COUNCIL_TERMS_MODEL`), und ein größeres (`COUNCIL_TERMS_VERIFY_MODEL`) lässt
nur durch, was fachlich stimmt und erklärungsbedürftig ist. Dazwischen prüft
Code: Das Wort steht wörtlich in den Lesetexten, das Zitat wörtlich in der
Vorlage.

Gespeichert wird je Vorlage in `template_terms`, neu nur bei geänderter
Quellenlage. Die Seite kennzeichnet diese Erklärungen als KI-erzeugt. Kosten:
rund 0,004 $ je Vorlage, gedeckelt je Cron-Lauf über `TERMS_MAX_USD`.

### Das Umfeld

Vier Angaben aus Daten, die es schon gibt (`council/punkt_umfeld.py`, ohne
Modell):

- **Ort mit Karte**: die belegten Orte der Beschlüsse zu dieser Vorlage. Gibt
  es noch keinen Beschluss, ein Straßenname aus dem Titel, aber nur ganze
  Namen mit Straßen-Endung, damit „Markt“ nicht jede Marktgebühr verortet.
- **Ähnliche frühere Beschlüsse**: die vorberechneten Nachbarn
  (`council_similar`), nur frühere.
- **Sprung in die Aufzeichnung**: die Fundstelle aus `council_video_results`.
  Die gibt es nur für Ratssitzungen, andere Gremien werden nicht übertragen.
- **Laufende Bürgerbeteiligung**: über die Plan-Nummer im Titel, wie auf der
  Beschluss-Seite.

### Was die Wahlprogramme dazu sagen

Je Liste im Rat höchstens eine Einordnung: Ihr Programm zur Ratswahl 2026
spricht für oder gegen das Anliegen des Punkts, mit der wörtlichen Stelle und
der Seitenzahl. Keine Wahrscheinlichkeit, keine Vorhersage einer Abstimmung.
Die ließe sich nicht belegen, das Zitat schon. Schweigt ein Programm, steht
die Liste unter „keine Aussage“.

Ein Zitat einer Partei ist ein Urteil über sie, deshalb vier Stufen
(`council/programm_bezug.py`):

1. **Suchen ohne Modell**: je Liste die Abschnitte, die dem Punkt am nächsten
   sind (Einbettungen), plus solche, die ein markantes Wort des Titels
   wörtlich tragen.
2. **Einordnen** mit dem kleinen Modell (`COUNCIL_PROGRAM_MODEL`): dafür,
   dagegen oder keine Aussage, je mit wörtlicher Stelle.
3. **Prüfen im Code**: Das Zitat steht wörtlich im Programm dieser Liste. Die
   Seitenzahl kommt aus der Fundstelle.
4. **Prüfen mit dem größeren Modell** (`COUNCIL_PROGRAM_VERIFY_MODEL`): Trägt
   die Stelle die Einordnung, und meint sie dieselbe Maßnahme?

Stufe 4 gibt es wegen einer Messung an zwölf Punkten: Zu „Preiswerte
Wohnungen“ fand Stufe 2 bei acht von neun Listen ein „dafür“, weil jedes
Programm günstigen Wohnraum will. Das ist keine Aussage zu dieser Maßnahme.
Die Kosten je Cron-Lauf deckelt `PROGRAM_MAX_USD`.

### Was der Haushaltsentwurf zeigt

Am Punkt zum Haushaltsentwurf steht zuerst ein Abriss: wozu es einen Haushalt
gibt (fester Text), ein Satz aus dem Vorbericht, der über allem steht —
bisher die Haushaltssicherung, wörtlich und ohne Modell gesucht
(`notice`) —, dann das Gesamtbild in drei bis fünf Sätzen, jeder mit
wörtlichem Zitat, und drei, vier Eckzahlen. Darunter bis zu zehn Befunde aus
den Grafiken des Vorberichts: je ein Titel, die eine Zahl, ein Satz, die neu
gezeichnete Grafik und der Weg zur Seite im PDF. Säulen tragen ihre Art sichtbar (Ist
voll, Prognose schraffiert, Plan mit Rand, Finanzplanung hell), damit ein
Planwert für 2030 nicht wie ein Ergebnis aussieht.

Drei Stufen, jede kann einen Befund kippen:

1. **Lesen ohne Modell** (`council/budget_charts.py`): Jede „Grafik n-m“
   des Vorberichts wird zu Daten. Tabellen liest PyMuPDF zellgenau; bei
   Diagrammen gehört jeder beschriftete Wert zu der Kategorie, über der er
   steht — die Textebene führt die Werte nicht in Jahresfolge. Diagramme ohne
   Wertbeschriftung und Bilder bleiben Lücken.
2. **Vorschlagen** mit dem kleinen Modell (`COUNCIL_FINDINGS_MODEL`) und
   **prüfen im Code**: Jede Zahl in Titel, Satz, Kennzahl und Grafik steht in
   der genannten Grafik (auch in Mio. € umgerechnet), im wörtlichen Zitat,
   oder ist Summe bzw. Differenz von Werten derselben Grafik. Die Art jeder
   Säule setzt der Code aus Kopf und Bildunterschrift.
3. **Prüfen mit dem größeren Modell** (`COUNCIL_FINDINGS_VERIFY_MODEL`):
   Trägt die Grafik die Deutung? Das Gesamtbild prüft es in einem Aufruf,
   Satz für Satz gegen die zitierten Seiten. Im Prototyp hielten 20 von 40 Funden nicht
   stand, fast immer wegen der Deutung, nicht der Zahl — etwa eine Teilzahl,
   die dem ganzen Haushalt zugeschrieben wurde.

Eine Zahl daraus kann die **Zahl der Woche** auf „Heute“ werden: Der Lauf
`zahl_der_woche` (`council/week_number.py`) nimmt die geprüften Befunde,
Eckzahlen und Sätze eines Entwurfs, der höchstens sieben Tage entfernt beraten
wird, zu seinen Kandidaten.

Gespeichert wird je Vorbericht (`budget_draft_findings`, Schlüssel ist die
Dokumentnummer); er hängt oft an mehreren Punkten. Erzeugt werden die
Befunde im Lauf `vorlagen_dossiers` für Vorberichte an Punkten im selben
Fenster wie die Dossiers, gedeckelt von `FINDINGS_MAX_USD`. Für den Bestand:
`scripts/vorlagen_dossiers.py --bestand --haushaltsentwurf [--schreiben]`.

### Frag den Rat am Punkt

Auf Punkt- und Beschluss-Seite entsteht die Antwort an Ort und Stelle, mit
dem Punkt als Gegenstand, statt auf die Fragen-Seite zu springen. Die
Vorschlagsfragen darunter schreibt ein Modell passend zu genau diesem
Gegenstand. Beides steht unter
[Frag den Rat](/docs/frag-den-rat/#auf-der-seite-eines-beschlusses-oder-punkts).

Fragt jemand aus einem Verweis in der eigenen Notiz („Im Chat fragen“), steht
über dem Feld ein Bezug auf eine Unterlage und Seite. Die Frage trägt dann
`refs.document_id` und `page`; der Server schlägt den Text der Seite nach und
gibt ihn dem Modell als feste Stelle mit (`qa.stelle_block`). Fehlt der Text
(Scan, noch nicht geladen), sagt die Antwort das, statt ihn zu erraten. Den
Weg in der Notiz beschreibt
[Notizen](/docs/app-und-konten/#notizen-auf-dem-gerät-verschlüsselt).

## Die Sitzungsmappe

`/werkzeuge/mappe` stellt eine Sitzung als ein Dokument zusammen, für Konten
mit dem Recht `council_tools`: oben die Tagesordnung mit Art und Kosten je
Punkt, darunter ein Blatt je Punkt mit dem Vorschlag, den Kosten, den
Änderungsanträgen, den offenen Fragen, der Vorgeschichte, den nächsten
Stationen und den Unterlagen. Formalien wie die Genehmigung der Tagesordnung
stehen nur in der Übersicht, der nichtöffentliche Teil gar nicht.

Die Mappe erzeugt keinen eigenen Text. `web/backend/app/session_folder.py`
liest dieselben Quellen wie die [Punkt-Seite](#die-punkt-seite): das
[Dossier](#aus-den-unterlagen-das-dossier), die
[Änderungsanträge](#änderungsanträge) und die Felder der Vorlage. Fehlt das
Dossier, stehen der Beschlussvorschlag und die Kostenzeile der Vorlage da. Die
Klammer hinter einem Satz, etwa `[1, S. 9]`, nennt die Nummer in der Liste der
Unterlagen und die Seite, sofern das Dossier sie kennt.

`GET /api/tools/session-folders` listet die kommenden Sitzungen mit
Tagesordnung, die eigenen Gremien zuerst; steht gerade keine an, die letzten
sechs. `GET /api/tools/session-folders/{ksinr}` liefert eine Mappe.

„Drucken oder als PDF“ öffnet den Druckdialog des Browsers. Die Druckfassung
liegt als Stilblock in `components/werkzeuge/session-folder.tsx`: A4 mit
Seitenzahlen, ohne Karten und Knöpfe, auf Wunsch mit Linien für Notizen nach
jedem Punkt.

Der Weg in die Mappe steht auf der Übersicht der Werkzeuge, an den eigenen
Gremien und auf der Seite einer Sitzung, dort bis das Protokoll vorliegt.
Alles steht hinter dem Schalter `sitzungsmappe`.

Die App baut die Mappe aus derselben Antwort selbst
(`ios/Packages/RatslotseFeatures/Sources/RatslotseFeatures/SessionFolderView.swift`).
Auf dem iPad im Querformat steht die Tagesordnung links neben den Blättern, auf
dem iPhone darüber. Die Klammer hinter einem Satz öffnet das Dokument auf der
genannten Seite, und unter jedem Punkt steht die eigene Notiz. „Als PDF“ setzt
die Mappe als A4-Dokument (`SessionFolderPaper.swift`): mit Schreiblinien, mit
den eigenen Notizen oder ohne beides. Die Datei entsteht auf dem Gerät. Weil
eigene Notizen lesbar darin stehen, löscht die App sie nach dem Teilen, beim
Sperren der Notizen und beim nächsten Start.

## Mitlesen

Die Ansicht `/council/sitzung/mitlesen` geht die Sitzung Punkt für Punkt
durch: der Kurs oben, darunter der aktuelle Punkt, Zurück und Weiter. Im Rat
folgt die Seite der Übertragung, also dem Punkt, den die
[Live-Verfolgung](#live-verfolgung-der-ratssitzung) gerade meldet.

**Mein Mitschrieb** (Schalter `mitschrieb`) hält je Punkt die eigene
Einschätzung fest, was passiert ist, und einen freien Text. Er ist auf dem
Gerät verschlüsselt wie die
[Notizen](/docs/app-und-konten/#notizen-auf-dem-gerät-verschlüsselt): Der
Server speichert nur Geheimtext. Die Einschätzung färbt die Bojen, aber nur
im eigenen Kurs.

Wer zu einem Punkt schon eine Notiz hat, sieht sie beim Mitlesen darüber,
sobald der Punkt dran ist (`components/notiz/notiz-beim-mitlesen.tsx`). Sie
liegt hinter demselben Schloss wie der Mitschrieb und ist zuerst nur zu
lesen; „Bearbeiten“ setzt die Notizkarte der Punkt-Seite an ihre Stelle.
Lesen und Bearbeiten laufen nie nebeneinander, weil jede Karte ihre eigene
Fassung des Texts hält.

In der App ist die Ansicht nativ (`FollowAlongView`, Schritte in
`ios/Packages/RatslotseAPI/Sources/RatslotseAPI/FollowAlong.swift`). Während der Sitzung bleibt der Bildschirm
an. Wer gerade schreibt oder auf eine Antwort wartet, bleibt beim Punkt, auch
wenn die Übertragung weiterzieht. Von „Meine Notizen“ führt ein Mitschrieb
zurück an seinen Punkt im Mitlesen.

## Live-Verfolgung der Ratssitzung

Nur der Rat wird übertragen (oldenburg eins, O1). Daraus entstehen zwei
Dinge: während der Sitzung die Live-Karte („Welcher Punkt läuft, wer
spricht?“) und noch am selben Abend vorläufige Abstimmungsergebnisse. Das
amtliche Protokoll braucht ein bis zwei Monate.

```
O1-Stream (HLS) ──► Transkript ──► Live-Verfolgung ──► council_live_state ──► Live-Karte
                        │
                        └────────► Ergebnis-Extraktion ──► council_video_results (vorläufig)
```

**Mitschnitt.** `scripts/record_council_livestream.py` startet täglich und
nimmt auf, wenn eine Ratssitzung läuft. Der Stream ist selbst gehostetes HLS
und vom Server frei abrufbar. Es gibt zwei Wege zum Text:

- **Streaming** (`council/stream_stt.py`): Das Audio läuft als Strom an einen
  Transkriptionsdienst in der EU-Region (Gladia, `GLADIA_API_KEY`). Eine
  fertige Äußerung kommt im Median 5,2 Sekunden nach ihrem Ende zurück.
- **Audio-Stücke** (`council/livestream.py`): Ohne den Schlüssel schneidet
  ffmpeg Stücke von `COUNCIL_CHUNK_SECONDS` Länge, die ein Modell mit
  Audio-Eingang transkribiert (`COUNCIL_STT_MODEL`). Der Verzug ist dann
  mindestens die Stücklänge.

Bei `temperature=0` gerät das Modell bei Audio in Wiederholungsschleifen.
Die Transkription verwendet daher 0,3 und prüft zusätzlich auf Schleifen.
Bei Audio ohne Sitzungsbeiträge, etwa Musik in einer Warteschleife, kann das
Modell eine Sitzung bis zum Token-Limit erfinden. Die Pipeline prüft deshalb
die Länge des Texts (höchstens rund 25 Zeichen je Audiosekunde) und
schneidet Text mit Zeitmarken hinter dem Ende des Audioabschnitts ab.

Die Aufnahme endet mit der Schlussformel der Sitzungsleitung, spätestens
nach der konfigurierten Höchstdauer (`COUNCIL_RECORD_MAX_HOURS`).

**Verfolgung.** `council/livetracker.py` bekommt das Transkript in Fenstern
(`COUNCIL_LIVE_WINDOW_SECONDS`, dazu sofort, wenn ein Punkt aufgerufen oder
das Wort erteilt wird), zusammen mit der Tagesordnung, dem
Sprecher-Verzeichnis und dem letzten Stand. Ein schnelles Modell
(`COUNCIL_LIVE_TRACKER_MODEL`) antwortet, welcher Punkt am Ende des Fensters
läuft, in welcher Phase, und wer das Wort hat. Das Ergebnis ist eine Zeile je
Sitzung in `council_live_state`. Gemessen an der Ratssitzung vom 31.08.2026
(3 h 49 min): Ein Aufruf steht rund sieben Sekunden nach dem Satz auf der
Karte, die Verfolgung kostete 1,06 $ für die ganze Sitzung. Die Grenze ist
die Zeitauflösung: Formalien, die im Block in einer Minute durchlaufen,
erscheinen nicht einzeln. Die Karte sagt dann „TOP 9.4–9.8“.

Wer spricht, liest `council/live_floor.py` ohne Modell aus den festen
Formeln der Sitzungsleitung. Der Aufruf („jetzt wäre Herr Peusch dran“) setzt
den Namen, der Dank danach („Besten Dank, Herr Peusch“) bestätigt oder
berichtigt ihn, auch rückwirkend für schon geprüfte Aussagen. Widersprechen
sich beide, steht kein Name da. „Herr“ und „Frau“ müssen zur Person passen;
die Anrede kommt aus den Anwesenheitslisten der Protokolle. Verhörte Namen
findet ein Abgleich nach Schreibweise und Klang („Barg“ für Baak).
Einwohnerinnen und Einwohner nennt die Karte nie.

Gemessen an drei Sitzungen mit von Hand notierten Rednern, gewichtet nach
Redezeit (`eval/run_live_speakers.py`, ohne Modellaufruf):

| Sitzung | Modell allein, richtig / falsch | Formeln, richtig / falsch |
|---|---|---|
| 21.12.2026 | 59 / 11 % | 92 / 1,5 % |
| 30.11.2026 | 52 / 11 % | 100 / 0 % |
| 02.11.2026 | 48 / 7 % | 85 / 0 % |

Die Regeln entstanden an den ersten beiden Sitzungen. Die dritte lag beim
ersten Versuch bei 74 / 8 %, bevor auch ihre Fehler behoben waren.
Gesichter oder Stimmen erkennt Ratslotse nicht: Das wären biometrische Daten,
und am selben Pult stehen Einwohnerinnen und Einwohner.

**Wortliste der Spracherkennung.** Gladia bekommt die Nachnamen des
Verzeichnisses mit (`council/stream_stt.py::vocabulary`), mehr nicht. Jeder
Eintrag zieht auch ähnlich Klingendes an sich: Mit Wendungen in der Liste
stand „der VfB Für Oldenburg“ im Transkript, mit dem Namen Rohr
„400.000 Rohr“ statt Euro. Namen, die wie Alltagssprache klingen, stehen
deshalb in `MAGNET_NAMES` und fehlen in der Liste.

**Nur eine Ratssitzung wird verfolgt.** Am 28.09.2026 fiel die Übertragung
aus, der Sender zeigte sechs Stunden Ersatzprogramm, und der Tracker machte
aus den Publikumsfragen einer Kinder-Uni die Einwohnerfragestunde. Seitdem
gelten drei Regeln:

- Das Modell beurteilt je Fenster, ob überhaupt eine Ratssitzung läuft.
- Ein Wechsel des Punkts braucht einen **Aufruf**: ein wörtliches Zitat aus
  dem Fenster, das den Punkt beim Namen nennt (Nummer oder ein Wort aus dem
  Titel). Ein Thema, das zum Titel passt, reicht nicht.
- Gezeigt wird erst ab dem ersten solchen Aufruf. Läuft eine Weile etwas
  anderes, wird der Stand zurückgezogen. Bleibt es dabei, gilt die Sitzung
  als beendet, und der Mitschnitt hört auf.

**Änderungen der Tagesordnung** (seit 11/2026). Bei der Feststellung der
Tagesordnung sagt die Sitzungsleitung, welche Punkte heute abgesetzt, vertagt
oder zurückgezogen sind; das Ratsinfo weiß davon am Abend nichts.
`council/live_agenda.py` hört im Tracker mit: Fällt im Fenster ein
Änderungswort („abgesetzt“, „vertagt“, „zurückgezogen“ …), fragt es 15
Sekunden später ein Modell nach den betroffenen Punkten. Gilt nur mit
wörtlichem Zitat, das das Änderungswort trägt und den Punkt nennt: Nummer
(auch „147, 148, 149 und 1410“ oder „61 bis 63“), ein Wort aus dem Titel oder
„alle weiteren unter 15“ für die Unterpunkte nach dem laufenden. Die Zeilen
stehen in `council_live_agenda_changes`. Die Sitzungsseite zeigt sie als
vorläufige Ergebnisse „Abgesetzt“, „Vertagt“ oder „Zurückgezogen“, solange weder Mitschnitt
noch Protokoll etwas zum Punkt sagen. Gemessen an fünf Ratssitzungen
(16.03.–30.11.2026): 22 von 22 Änderungen gefunden, keine falsche, mit 38
Modellaufrufen für zusammen rund 13 Stunden Sitzung.

**Vorläufige Ergebnisse.** `council/videos.py` liest aus dem Transkript die
Abstimmungsergebnisse in die Tabelle `council_video_results`, ausdrücklich als
vorläufig. Gemessen gegen 120 protokollierte Hauptabstimmungen aus sechs
Sitzungen: 111 als gesichert ausgegeben, 111 davon richtig. Der Preis sind
drei Sicherungen:

1. Der Prompt darf schweigen und muss jedes Ergebnis mit einem wörtlichen
   Zitat belegen.
2. Jeder Beleg wird mechanisch im Transkript wiedergefunden. Was nicht
   dasteht, ist erfunden und fliegt raus.
3. Zwei Durchläufe mit versetzten Schnittkanten. Nur wo beide dasselbe
   Ergebnis nennen, gilt es als gesichert.

Beim Zusatz „einstimmig“ oder „mehrheitlich“ gilt: nur behaupten, was der
Wortlaut trägt. Gegenstimmen werden per Handzeichen gezählt und fast nie
ausgesprochen. Das Feld bleibt deshalb leer, wo weder eine gezählte
Gegenstimme noch das Wort „einstimmig“ im Beleg steht.

Die Ergebnisse aus dem Livestream tragen noch keinen Sprung ins Video. Tags
darauf steht die Aufzeichnung online; `scripts/check_council_videos.py` liest
sie mit demselben Verfahren und ersetzt die Zeilen samt echten Zeitmarken.
Kommt später das Protokoll, ersetzt sein Ergebnis beides.

## Bericht vom Abend

Hinter dem Schalter `sitzungsbericht`. Nach dem Mitschnitt schreibt
`council/session_highlight.py` aus dem Transkript je behandeltem
Tagesordnungspunkt einen Kurztext (die Langfassung) und wählt daraus zwei bis
vier für die Kurzfassung mit Überschrift. Beides steht in
`council_session_reports`, eine Zeile je Sitzung. Wer den Rat abonniert hat,
bekommt den Bericht als Meldung (`n9_session_report`,
`council/session_highlight_mail.py`): bei einem Sitzungsende vor 21 Uhr am
selben Abend, sonst am Morgen danach. Die erste Berichtsmail eines Kontos
trägt oben einen Kasten „Neu“: was die Mail ist, warum sie kommt und wo sie
sich abschalten lässt. Ob es die erste ist, sagt dieselbe Marke, die das
doppelte Einreihen verhindert (`evening_notices_sent`). Der Link zum Abschalten
hebt die Einstellung in „Mein Konto“ hervor und wird für sich gezählt, als Summe
ohne Konto (`MAIL_LINKS_EIGENS` in `kern/store.py`).

Auf „Heute“ steht derselbe Bericht als Karte „Aus dem Rat“
(`GET /council/session-report`, `components/sitzungsbericht-widget.tsx`),
solange die Sitzung höchstens fünf Tage zurückliegt: oben die Kurzfassung,
hinter „Weitere Punkte“ die Langfassung und was an dem Abend von der
Tagesordnung genommen wurde. Mail und Karte lesen dieselbe Aufteilung
(`council/session_report.py`), auch die Stellen, an denen im Text ein
Parteiname steht. Die Ergebnisse tragen auf der Karte den gestrichelten Chip
der Sitzungsseite, die Überschrift den KI-Stern. Beim allerersten Bericht
(`first`: keine frühere Sitzung hat einen) steht „Neu“ im Kopf und ein Satz,
was die Karte ist.

Vier Stufen, alle auf `COUNCIL_SESSION_HIGHLIGHT_MODEL`:

1. **Entwurf.** Ein Aufruf liest den ganzen Abend: Tagesordnung, vorläufige
   Ergebnisse, live gehörte Änderungen, das Verzeichnis von Rat und
   Verwaltung und das Transkript mit den Punkt-Marken der Live-Verfolgung.
   Er schreibt je Punkt ein Stichwort und ein bis zwei Sätze. Zu
   Mitteilungen und Einwohnerfragestunde bis zu drei Texte, je Thema einer.
2. **Faktencheck.** Ein zweiter Aufruf mit frischem Kontext zerlegt jeden
   Text in Einzelaussagen (Zahl, Name, Fraktion, Ausgang, Frist) und belegt
   jede wörtlich aus dem Material. Er darf korrigieren oder streichen. Die
   Texte gehen in Paketen zu acht hinein, jedes mit dem ganzen Material.
3. **Gegenprobe.** Was korrigiert wurde oder dessen Beleg der Code nicht
   fand, geht noch einmal durch den Faktencheck. Jetzt wird nichts mehr
   korrigiert; was nicht besteht, entfällt.
4. **Auswahl.** Ein letzter Aufruf sieht nur die bestandenen Texte, wählt die
   wichtigsten und schreibt die Überschrift. Die Kurzfassung ist eine Auswahl
   aus der Langfassung und sagt deshalb nichts, was der Faktencheck nicht
   gesehen hat.

Was der Code prüft und kein Modell: Jeder Beleg muss im Transkript oder als
Zeile im Material stehen. Ein Text entfällt, wenn sein Punkt nicht auf der
öffentlichen Tagesordnung steht, wenn er eine Zahl trägt, die weder im
Transkript noch in den Ergebnissen vorkommt, oder wenn er einen Ausgang
formuliert, den die vorläufigen Ergebnisse nicht tragen (abgelehnt als
beschlossen, „einstimmig“ bei gezählten Gegenstimmen, ein Ergebnis ohne
erfasstes Ergebnis). Die Überschrift fällt auf die Stichwörter der ersten
beiden Punkte zurück, wenn sie eine Zahl oder einen Beschluss nennt, den die
gewählten Texte nicht haben.

Die Spracherkennung läuft mit einer Namensliste und setzt Namen mitunter an
falsche Stellen („2,73 Rohr im Monat“ für Euro). Beide Prompts
nennen das Muster. Wer gewählt, benannt oder bestätigt wird, steht deshalb nie
mit Namen im Text: Solche Namen fallen nur einmal, und in der Sitzung vom
30.11.2026 stand an genau so einer Stelle ein Ratsmitglied einer anderen
Fraktion.

Gemessen an der Ratssitzung vom 30.11.2026 (drei Stunden Transkript): 17
Texte, davon 5 im Faktencheck korrigiert und in der Gegenprobe bestanden,
0,31 $ und 92 Sekunden im Flex-Tarif. Von acht absichtlich eingebauten Fehlern
(falscher Ausgang, erfundener Betrag, Prüfauftrag als Umsetzung, falsche
Fraktion) fand der Faktencheck acht und beanstandete keinen der acht
unveränderten Texte zu Unrecht.

Die Mail trägt beide Fassungen: oben „Das Wichtigste“, darunter die übrigen
Punkte in der Reihenfolge der Tagesordnung, am Ende die abgesetzten, vertagten
und zurückgezogenen. Jeder Punkt mit vorläufigem Ergebnis zeigt es als Marke
in den Farben der Sitzungsseite, Fraktionen tragen ihren Farbpunkt, und vor dem
ersten Punkt steht der Vorbehalt: vorläufig, aus der Übertragung, das Protokoll
folgt. `python scripts/sitzungs_highlight.py --ksinr <nr>` schreibt den Bericht
von Hand, ohne ihn zu speichern; `--mail <datei>` legt die Mail als Datei ab,
`--speichern` und `--melden` holen einen ausgefallenen Lauf nach.

### Fassung für Instagram

Der Social-Media-Bot (Repo `ratslotse-social`) macht aus dem Bericht ein
Karussell. Dafür schreibt `council/session_instagram.py` die ausgewählten Punkte
und die Überschrift noch einmal, nachdem Mail und Karte draußen sind. Die Mail
sagt nüchtern „Parkgebühren und Grundschulessen werden teurer“, Instagram zeigt
an derselben Entscheidung die gute Seite, wo es eine gibt: „Parken: 5 statt 10
Cent mehr“. Der Vergleichswert steht in der Vorlage, deshalb liest diese Stufe
sie mit.

- **Schreiben und prüfen.** Ein Aufruf formuliert, ein zweiter mit frischem
  Kontext belegt jede Aussage wörtlich aus Mailtext, Ergebnis oder Vorlage und
  sucht nach Beschönigung: Heißt eine Erhöhung noch Erhöhung? Stand der
  Vergleichswert zur Wahl? Steht der wichtigste Beschluss in der Überschrift?
  Fehlt die Gegenposition einer Fraktion?
- **Der Code** verlangt, dass jeder Beleg und jede Zahl im Material des Punkts
  steht (gerechnet werden darf nur der Unterschied zweier benachbarter
  Beträge), dass der Ausgang stimmt, dass eine Erhöhung so heißt, und lässt
  keine lobenden Wörter durch.
- **Was zweimal durchfällt**, behält den Text der Mail, Punkt für Punkt.
  Scheitert die ganze Stufe, bleibt es bei der Mailfassung; der Bericht selbst
  hängt nicht daran.

Gemessen an der Ratssitzung vom 21.12.2026: 0,03 bis 0,08 $ und rund 30
Sekunden, in vier Läufen bestanden alle vier Punkte. Von vier absichtlich
beschönigten Texten beanstandete die Prüfung vier, von zwei richtigen keinen.

Die Fassung steht in `council_session_reports.instagram`. Der Bot holt sie mit
dem Bericht über `GET /api/social/session-report` und legt daraus einen Entwurf
an; veröffentlicht wird er erst, wenn ein Mensch ihn freigibt.
`python scripts/sitzungs_highlight.py --ksinr <nr> --instagram` schreibt die
Fassung zum gespeicherten Bericht von Hand, mit `--speichern` legt sie sie ab.

## Live-Faktencheck

Während eine Ratssitzung über oldenburg eins läuft, prüft der Live-Faktencheck
(Schalter `live-faktencheck`, nur für Admins sichtbar) Tatsachenbehauptungen
aus den Redebeiträgen binnen Sekunden gegen die Unterlagen des laufenden
Tagesordnungspunkts. Die geprüften Aussagen landen in `council_live_claims`,
der Stand des Laufs (gehörte Fenster, Fehler, Kosten, zu Ende oder nicht) in
`council_live_claim_runs`.

**Die Seite** steht unter Admin → Inhalte → Faktencheck (`/admin/faktencheck`,
Endpunkte `/api/admin/fact-check/*` in `routers/fact_check.py`). Oben der Stand:
laufender Punkt, wer spricht, wie viele Widersprüche, Hinweise, Bestätigungen
und Aussagen ohne Fund. Jeder Widerspruch ist eine Karte mit dem Gesagten und
der Stelle in den Unterlagen, die entscheidenden Zahlen sind markiert
(`claim_check.figure_marks`). „Richtig erkannt“ und „Fehlalarm“ speichern die
Bewertung, aus der die Wirkungsmessung zählt. Daneben liegen die Unterlagen je
Punkt schon vor dem Aufruf bereit. Während der Sitzung fragt die Seite alle drei
Sekunden nach.

**Sprecher von Hand.** Wer spricht, liest die Aufnahme aus den Worten der
Sitzungsleitung (`live_floor.ChairFloor`). Fehlt der Name oder ist er falsch,
lässt er sich auf der Seite setzen: ein Ratsmitglied, die Sitzungsleitung, ein
Gast oder niemand. Seite und Aufnahme teilen sich nur die Datenbank: Die Seite
legt die Änderung in `council_live_speaker_fixes` ab, die Aufnahme übernimmt sie
mit den nächsten gehörten Worten und schreibt den Stand in `council_live_floor`.
Die Änderung gilt für den ganzen Redebeitrag, auch für schon geprüfte Aussagen
daraus; hat die Sitzungsleitung unbemerkt gewechselt, erst ab dem letzten Dank.
Mit dem nächsten Aufruf zählt wieder, was die Sitzungsleitung sagt. An der
Sitzung vom 21.12.2026 nachgespielt (`eval/run_live_speakers.py --by-hand 20`):
Sieben Änderungen heben den Anteil der Redezeit mit richtigem Namen von 92 auf
98 Prozent, der falsche Name fällt von 1,5 auf 0,3 Prozent.

**Vorbereitung je Punkt.** `council/item_brief.py` stellt für jeden
öffentlichen Punkt eine Mappe aus vier Quellenkreisen zusammen: die eigenen
Unterlagen des Punkts (`item`), Nachbarpunkte desselben Fachamts unter
demselben Oberpunkt (`sibling`), im Text genannte Vorlagen (`referenced`, bis
zu fünf) und die Vorjahresfassung derselben wiederkehrenden Vorlage
(`predecessor`). Die Einwohnerfragestunde bekommt zusätzlich die Unterlagen der
Punkte, nach denen gefragt wird: genannt („zu TOP 15.5“) oder am Betreff der
eingereichten Frage erkannt, höchstens drei. Alle Mappen einer Sitzung entstehen zu Beginn der Aufnahme in
unter einer Sekunde im Speicher und werden bei neuen Punkten (etwa
Dringlichkeitsanträgen) sowie höchstens alle zehn Minuten nachgebaut.

**Vier Schritte je Transkript-Fenster** (`council/claim_check.py`, im
Hintergrund-Faden `council/live_claims.py::ClaimWatch`). Ein Fenster endet mit
dem Satz, sobald genug gesagt ist, oder wenn der Redner eine Pause macht
(`live_floor.SentenceWindows`, gefüttert aus `LiveTracker.on_segment`). Ein Satz
über zwei Fenster wird mitgenommen. Was die Sitzungsleitung sagt, etwa
vorgelesene Titel und Mehrheiten, wird nicht geprüft:

1. **Vorfilter (`live_claim_gate`):** Jedes Fenster mit mindestens 40 Zeichen
   Text geht direkt an die Decisions-API (`COUNCIL_CLAIM_GATE_MODEL`), die
   bewertet, ob überhaupt eine konkrete, prüfbare Tatsachenbehauptung enthalten
   ist. Unter dem Schwellenwert 0,1 entfällt die Erkennung; fällt der Filter
   aus (`None`), greift als Rückfall der Wort- und Zahlentreffer
   (`is_candidate`).
2. **Erkennung (`live_claim_detect`):** `COUNCIL_CLAIM_DETECT_MODEL` zieht
   prüfbare Aussagen (Beträge, Anteile, Anzahlen, Termine, Beschlüsse,
   Abstimmungen) mit wörtlichem Zitat aus dem Fenster; Meinungen, Forderungen,
   Verfahrensansagen und abgebrochene Sätze bleiben außen vor.
3. **Prüfung (`live_claim_check`):** `COUNCIL_CLAIM_CHECK_MODEL` (Denkaufwand
   `COUNCIL_CLAIM_CHECK_EFFORT`) prüft jede Behauptung parallel gegen den
   Text der Mappe und urteilt `matches`, `partly`, `differs` oder `not_found`
   samt Dokument-Kennung und wörtlichen Belegstellen.
4. **Zweitprüfung (`live_claim_confirm`):** Nur ein `differs` fragt ein
   zweites Modell einer anderen Familie (`COUNCIL_CLAIM_CONFIRM_MODEL`,
   Denkaufwand `COUNCIL_CLAIM_CONFIRM_EFFORT`) vier getrennte Ja/Nein-Fragen
   (`satz_vollstaendig`, `gleicher_gegenstand`, `gleicher_bezug`,
   `werte_verschieden`). Es sieht dazu Dokumenttitel, Tabellenkopf und den
   Text um die Fundstelle, denn das Jahr steht oft zwei Sätze davor. Drei
   Stimmen parallel; nur mit Mehrheit überlebt `differs`.

**Schutz gegen falsche Korrekturen.** Kein Urteil überlebt ungeprüft:

- In der Erkennung fliegen Aussagen ohne wörtliches Zitat im Fenster oder mit
  `complete: false` raus.
- Jede Belegstelle muss im genannten Dokument stehen (wörtlich, unscharf oder
  als Tabellenzellen in einer Zeile). Silbentrennung und ein Seitenumbruch
  mitten im Satz zählen nicht als Abweichung. Steht sie vollständig in einem anderen
  Dokument der Mappe, gilt dieses als Quelle, nie aber die
  Vorjahresfassung. Fehlt sie überall, wird das Urteil zu `not_found`
  (`guard="quote"`).
- Bei numerischen Aussagen prüft ein mechanischer Zahlenabgleich über die
  gefundenen Belegstellen (inklusive Spannen und „über/unter“-Schranken), ob
  die Zahlen tatsächlich passen oder abweichen. Ein `matches`, dessen eigene
  Notiz „steht dort aber nicht“ sagt oder sich nur auf das Transkript beruft,
  wird zu `not_found` (`note_denies`).
- **Nur eine falsche Zahl ist ein Widerspruch.** Ein `differs` wird zum Hinweis
  (`partly`), wenn die Aussage keine Zahl und kein Jahr trägt (`no_figure`:
  Rechtsansichten, verhörte Namen), wenn die Zahl stimmt und nur etwas drum
  herum nicht (`numbers_agree`), wenn der Redner eine fremde Zahl selbst
  zurückweist (`speaker_disputes`: „die 700 waren völlig überzogen“) oder wenn
  die Fundstelle nur sagt, wie viele das Gesetz höchstens zulässt, nicht wie
  viele es gab (`legal_limit`).
- Verneint die Zweitprüfung bei `differs` dieselbe Größe (`not_same_fact`) oder
  antwortet sie gar nicht (`confirm_failed`, mit Warnung im Log), bleibt
  ebenfalls nur ein Hinweis mit Quelle.

Ein zweiter Anlauf der Prüfung folgt nur, wenn die Belegstelle nirgends steht,
eine Zahl als „nicht belegt“ durchfällt oder die Prüfung nichts gefunden haben
will, obwohl die Zahl in der Mappe steht. Der Anlauf bekommt diese Stelle dann
genannt.

**Treffsicherheit** (22.12.2026). Zehn Aussagen mit eingebautem Fehler, drei
Läufe: 30 von 30 erkannt. Acht verfälschte Zahlen in einer echten Debatte: 6
gefunden. Zwei Stunden unveränderte Debatte, aus denen keine der Regeln stammt:
62 Aussagen, kein Widerspruch gemeldet, also auch kein falscher; zu 58 davon
stand nichts in der Mappe, vor allem in der aktuellen Stunde und bei Personalien.
In hundert weiteren Minuten, aus denen die letzten Regeln stammen, blieb ein
Widerspruch: „über 3,5 Millionen“, in der Vorlage 3.389.100 €. Vom letzten Wort
eines Fensters bis zum Urteil vergehen im Mittel ein bis zwei Sekunden, in jedem
zehnten Fenster mehr als zwei bis neun. Dazu kommt die Spracherkennung.

Die ganze Sitzung vom 21.12.2026 nachgespielt (18:24 bis zum Ende, 0,75 $): 205
Aussagen, 61 bestätigt, 29 Hinweise, 114 ohne Fund und ein Widerspruch. Der war
richtig: „10 Prozent“ statt 10 Cent, sechs Minuten später im Rat selbst
berichtigt. Zwei der 61 Bestätigungen tragen nicht: eine Wertung, und die Aussage,
die Beihilfen für das Stadion seien EU-Mittel. Die EU hat sie nur genehmigt.

In einer laufenden Sitzung ist das noch nicht gemessen, deshalb bleibt der Faktencheck
intern.

**Kostengrenze und Entkopplung.** `ClaimWatch` arbeitet in einem eigenen
Daemon-Faden mit eigener Datenbankverbindung und einer Warteschlange von
höchstens 40 Fenstern (bei Rückstau fällt das älteste weg); Fehler dort
stören weder Aufnahme noch Live-Verfolgung. Sobald die Modellkosten der
Sitzung `COUNCIL_CLAIM_MAX_USD` erreichen (Vorgabe `3` USD), stoppt die Wache
weitere Modellaufrufe; die Seite sagt es, das Log auch. Die Grenze gilt für die
Sitzung, auch wenn die Aufnahme zwischendurch neu startet. Doppelte
Zitate derselben Sitzung (`UNIQUE (ksinr, quote_key)`) werden vor der Prüfung
übersprungen.

**Replay an alten Mitschnitten.** Zum Messen und Prüfen ohne Live-Stream
spielt `eval/run_live_claims.py` gespeicherte Transkripte aus
`data/transkripte/` gegen die gespeicherten Live-Wechsel ab — mit `--dry`
vollständig offline, mit `--through-watch` über `ClaimWatch` in eine
temporäre Kopie der Datenbank, und mit Abgleich gegen die handgeprüften Fälle
in `eval/cases_live_claims.json`:

```bash
python eval/run_live_claims.py data/transkripte/rat-2026-11-30-4712.txt --dry
python eval/run_live_claims.py data/transkripte/rat-2026-11-30-4712.txt --from 19:44 --to 20:05 --through-watch
python eval/run_live_claims.py --planted     # zehn Aussagen mit eingebautem Fehler
python eval/run_live_claims.py --confirm     # die Zweitprüfung an markierten Paaren
python eval/run_live_speakers.py             # wer hatte das Wort
```
