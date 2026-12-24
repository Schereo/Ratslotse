# Messbuch: Gold-Läufe „Frag den Rat“

Hier stehen alle Gold-Läufe, die eine Änderung an der **Pipeline** von „Frag
den Rat“ bewertet haben, also Suche, Kontext, Notizen oder Regeln. Modelle
vergleicht der [Modell-Prüfstand](modell-pruefstand.md); der wird aus
`eval/results/pruefstand/` erzeugt und kennt keine Gold-Läufe. Dieses Messbuch
wird von Hand geführt: **Wer einen Gold-Lauf macht, trägt ihn hier ein**, auch
wenn er nichts gebracht hat. Gerade dann.

Der Anlass: Die Belegnotizen hatten im Oktober „+5 Pp“ gebracht und waren für
Prod vorgesehen. Im November brachten sie auf Prod nichts und kosteten 8 s je
Antwort. Warum, ließ sich nur aus Commits und Notizen zusammensuchen (s. u.).

**Seit 26.11.2026 schreibt jeder Gold-Lauf seinen Lauf selbst** (Format:
`kern/benchmarks.py`) nach `data/eval_runs/ask-gold/` auf dem Server; das
Admin-Panel dort zeigt ihn unter *Benchmarks → Frag den Rat*, samt Modellen je
Stufe, Schaltern und Code-Stand. Den Zweck gibt `-f zweck="…"` mit. Die
Tabelle unten ist als Läufe nach `eval/runs/ask-gold/` übernommen. Begründungen
und Entscheidungen, die über einen Lauf hinausgehen, bleiben hier.

## Wie man misst

```bash
gh workflow run ops-gold.yml -f umgebung=prod -f weg=ask -f label=<name> -f zweck="<warum>"  # Prod
gh workflow run ops-gold.yml -f umgebung=dev  -f weg=ask -f label=<name> --ref dev  # dev
```

- **36 Fälle** aus `eval/cases_deep_gold.json` (bis 18.12.2026: 27), Richter
  Claude Opus 5.5. Mit 27 Fällen kostete ein Lauf ≈ 1,1 $ (Richter) plus die
  Antworten selbst (≈ 0,1 $); mit 36 sind es hochgerechnet ≈ 1,5 $.
  `-f ohne_richter=true` misst nur den Kontext-Recall und kostet nur die
  Antworten.
- **Der breite Satz** (`--satz breit`, `eval/cases_gold_breit.json`, seit
  19.12.2026): 113 Fälle aus Beschlüssen seit 2022, aus den Dokumenten
  entworfen und dreifach geprüft (`eval/build_gold_breit.py`), 27 im Holdout.
  Er ist ein eigener Maßstab: Die Reihe dieses Messbuchs hängt an den 36
  handgebauten Fällen (`--satz kern`, Vorgabe); Läufe über den breiten Satz
  stehen unten in einem eigenen Abschnitt und in der Laufkarte als nicht
  vergleichbar.
- **Echte Fragen:** 15 Fälle tragen `"herkunft": "nutzerfrage"`, neun davon
  seit 19.12.2026 (s. „Fälle aus echten Fragen“ unten). Läufe vor und nach
  diesem Tag vergleicht man nur an den gemeinsamen 27 Fällen; die
  Ergebnisdatei führt jeden Fall einzeln. Die neuen allein:
  `-f nur=<id>,<id>,…`.
- **Streuung:** derselbe Code ergab 51 % und 45 % (17.10.2026), einzelne Fälle
  schwanken um bis zu ±30 Pp. Eine Änderung unter ~5 Pp ist aus einem Lauf je
  Seite nicht zu lesen; dafür braucht es zwei. Am 19.12.2026 gab dieselbe
  Frage in drei Läufen 62 %, 38 % und 100 % (Einwohnerfragen zum Stadion),
  eine andere 67 %, 17 % und 0 % (Sumpfeichen; der Fall wurde dazwischen
  einmal enger gefasst). Ob ein Kandidat besser ist, sagt deshalb
  `python eval/gold_urteil.py vergleich --basis … --kandidat …`: gepaart je
  Fall, Schwelle zwei Standardfehler.
- **Kontext-Recall** (Belege im Prompt / Belege insgesamt) braucht keinen
  Richter. Er streut weniger als die Abdeckung, aber nicht gar nicht: Die
  Suchbegriffe schreibt ein Modell, und dieselben neun Fälle hatten am
  19.12.2026 in drei Läufen 10, 15 und 14 von 22 Belegen im Kontext (zwei
  davon gehen auf einen berichtigten Material-Eintrag zurück). Er sagt, ob
  die *Suche* besser wurde.
- **Fehlerarten** der verfehlten Fakten: *weggelassen* (Material im Prompt,
  Antwort lässt es weg), *nicht gefunden*, *teilweise*, *abgeschnitten*
  (gefunden, aber hinter dem Prompt-Schnitt), *ohne Material*.
- **Bestanden** ist seit #1733 (18.10.2026) bei Punktfragen milder, die
  Bestanden-Zahlen davor und danach sind nicht vergleichbar.
- **dev und Prod** haben verschiedene Daten und verschiedene Maschinen. Die
  Abdeckung lässt sich grob vergleichen, die Dauer gar nicht (dev braucht
  ≈ 48 s je Antwort, Prod ≈ 28 s). Vorher/nachher immer auf derselben Umgebung.
- **Ergebnisse** liegen auf dem jeweiligen Server unter
  `~/app/data/eval_gold/ask-<label>.json`. Nicht während eines Laufs nach dev
  mergen: Der Deploy startet die Dienste mitten im Lauf neu.
- **Die Recherche nicht mehr auf dev messen.** dev ist seit 12/2026 ein
  Container mit 5 GB. Der Recherche-Lauf rechnet im eigenen Prozess (rund
  2 GB) neben dem Dienst; am 19.12.2026 trafen ihn zwei Deploys, beide
  scheiterten, und der Container war zwanzig Minuten weg. Die Berichte der
  sieben fertigen Fälle gingen dabei verloren (der Lauf schreibt erst am
  Ende). Stattdessen lokal: `python scripts/messstand.py deep --label <name>`.
- **Richter über das Abo** (`--richter abo`, `scripts/abo_richter.py`): derselbe
  Richter (Claude Opus 5.5) über die Antigravity-CLI statt über die API —
  ohne Kosten je Aufruf, rund 650 Urteile je Woche. Geeicht am 19.12.2026 an
  27 gespeicherten Antworten: 106 von 108 Pflichtfakten gleich geurteilt, zwei
  von 63 Verboten anders. Gemini Neon über denselben Weg: 100 von 108, und von
  Hand gelesen lag es bei fünf der acht echten Abweichungen klar falsch (ließ
  zwei handgeprüfte Fehler bestehen) — nur als Ausweichrichter. Läufe mit
  verschiedenen Richtern nie vergleichen; die Laufkarte nennt den Richter.
- **Lokal messen** (`scripts/messstand.py`, Ablauf in `eval/SCHLEIFE.md`):
  der volle Abzug mit Embeddings (`lokale_daten.py hol --voll`), der Dienst
  des eigenen Worktrees, alle Schalter an wie auf dev. Geprüft am 19.12.2026
  an den neun Fällen aus echten Fragen: Kontext-Recall 15/22 lokal, 15/22 und
  14/22 auf dev. Ohne Schalter waren es 7/22 — ein lokaler Dienst startet
  ohne, der Messstand schaltet sie selbst ein. Lokale und Server-Läufe nie
  gegeneinander halten; vorher/nachher immer auf demselben Stand.
- **Holdout:** Zwölf der 36 Fälle tragen seit 19.12.2026 `"teil": "holdout"`
  (fünf aus echten Fragen, sieben vom Schreibtisch, nach dem Hash der id
  gezogen). `eval/gold_urteil.py` wertet beide Teile getrennt; wer eine
  Änderung aus Fehlfällen ableitet, liest nur die übrigen 24.

**Zeit bis zum ersten Wort** misst der Gold-Lauf nicht (er speichert nur die
Gesamtdauer), und `qa_timings` steht nicht im Journal. Am 09.11.2026 lief dafür
eine eigene Probe direkt auf dem Server: die 27 Fragen ohne Richter, je Frage
die Zeit bis zum ersten Token beim Client und die `timings` aus dem
`done`-Ereignis.

## Läufe

Abdeckung = Mittel über die Fälle des Laufs (bis 18.12.2026: 27). Recall = Belege im Prompt / Belege gesamt.
„wegg.“ = verfehlte Fakten, deren Material im Prompt stand. Dauer = Median der
Gesamtdauer je Antwort.

| Datum | Umgebung | Label | Stand | Abdeckung | best. | Recall | wegg. | Dauer |
|---|---|---|---|---:|---:|---:|---:|---:|
| 17.10. | dev | `okt-basis-c` / `-d` | Grundlinie, alle Schalter aus | 57 % / 56 % | 11 / 12 | 127/198 | 53 / 50 | 32 s / 30 s |
| 17.10. | dev | `okt-diaet-a` / `-b` | + Kontext-Diät (#1725) | 55 % / 54 % | 11 / 9 | 127/198 | 55 / 56 | 34 s / 32 s |
| 18.10. | dev | `okt-notizen-a` / `-b2` | + Belegnotizen **und** 24 statt 6 Beiträge Aussprache (#1726) | 59 % / 60 % | 13 / 14 | 126/198 | 45 / 41 | 32 s / 33 s |
| 18.10. | dev | `okt-kontrolle-a` / `-b` | + Diät ohne Fraktionsfragen, mildere Punktfragen-Regel (#1733) | 60 % / 61 % | 19 / 18 | 126/198 | 42 / 40 | 36 s / 33 s |
| 18.10. | dev | `okt-suche-a` / `-b` | + Suche-Ausbau, Vorgang als Zeitleiste (#1736) | 62 % / 62 % | 19 / 19 | 135/198 | 47 / 45 | 33 s / 32 s |
| 09.11. | Prod | `nov09-prod-a` | v3.0.0: Suche-Ausbau, Diät, Akte; **ohne** Belegnotizen, ohne Nachrecherche | 62 % | 18 | 153/198 | 52 | 27 s |
| 09.11. | Prod | `nov09-prod-belegnotizen` | wie oben **mit** Belegnotizen | 61 % | 18 | 153/198 | 49 | 35 s |
| 09.11. | dev | `nov09-dev-vor` | alle Schalter, Stand vor #1801 | 57 % | 15 | 135/198 | 47 | 49 s |
| 09.11. | dev | `nov09-dev-nach` | + #1801 (Personenreden, Komposita, „seitdem“ mit Datum, Gold-Pflege) | 63 % | 19 | 137/200 | 46 | 48 s |
| 23.11. | Prod | `ort-vergleich-prod` | v3.1.0 | 61 % | 16 | 158/200 | 59 | 21 s |
| 04.12. | Prod | `dez04-prod-archiv2006` | + Archiv 2006–2017 (22.545 Beschlüsse, 108.091 Wortbeiträge) | 61 % | 14 | 146/200 | 53 | 14 s |
| 05.12. | Prod | `dez05-prod-anker` | + Zeitanker (#2077), Titelanker (#2079) | 57 % | 12 | 148/200 | 49 | 19 s |
| 05.12. | Prod | `dez05-prod-alte-reden` | + alte Reden in der Redesuche gedämpft (#2082) | 60 % | 15 | 148/200 | 52 | 19 s |
| 05.12. | Prod | `dez05-prod-alle-kanaele` | + alte Reden über alle Kanäle gedeckelt (#2087) | 60 % | 15 | 149/200 | 50 | 19 s |

Zu den Dezember-Läufen: Die Abdeckung steht seit Oktober bei rund 60 %. Mit
dem Archiv fiel der Recall von 158 auf 146 bis 149 von 200, und die Fakten
hinter dem Prompt-Schnitt („abgeschnitten“) stiegen von 1 auf 7 bis 9. Die
Dämpfung der alten Reden (#2082, #2087) hat das nicht zurückgeholt. Nur das
Wichtige gezählt (Gewicht 2 und 3) trifft die Antwort 67 bis 74 %, die
Kernfakten (Gewicht 3) 82 bis 91 % (je Fall gerechnet, dann gemittelt, wie
bei der Recherche); beides steht seit dem 06.12.2026 in den Laufkarten
(`important`, `core`). Einzelne Fälle schwanken zwischen zwei
Läufen ohne Änderung am Material um bis zu 20 Punkte.

Zu `nov09-dev-vor`/`-nach`: #1801 hat drei Gold-Fälle umgestellt (afaa,
Wärmewende-Beirat X4, Parkgebühren X3). Ohne diese drei: 56,9 % → 61,4 %,
bestanden 13 → 16 von 24. Den größten Sprung machte `behrens-baumschutz`
(18 % → 65 %): Die Personensuche nahm bis dahin die 120 *neuesten* Beiträge
eines Redners, und die reichten bei Paul Behrens nicht bis 2024 zurück.

### Teilläufe (`-f nur=…`)

Einzelne Fälle, um einen gezielten Fix zu prüfen. Nicht mit den vollen Läufen
oben vergleichen: Die Auswahl sind gerade die schwachen Fälle.

| Datum | Umgebung | Label | Stand | Fall | Abdeckung |
|---|---|---|---|---|---:|
| 09.11. | dev | `nov09-dev-nach-1803` | + jüngste Aussprache nach der Akte (#1803) | trinkwasserspender-draussen | 8 % |
| | | | | bahnuebergang-am-stadtrand-verlauf | 40 % |
| | | | | heidbrook-zusagen | 39 % |
| | | | | behrens-baumschutz | 71 % |
| | | | | parkgebuehren-mehreinnahmen | 62 % |
| | | | | klinikum-buergschaften-stand | 62 % |
| 09.11. | dev | `nov09-dev-nach-1811` | + Zusagen auch bei Termin- und Faktenfragen (#1811) | trinkwasserspender-draussen | 33 % |
| | | | | bahnuebergang-am-stadtrand-verlauf | 40 % |
| | | | | heidbrook-zusagen | 33 % |
| 19.12. | dev | `dez19-echt-basis` | Grundlinie der neun Fälle aus echten Fragen (#2173) | einwohnerfragen-stadion | 62 % |
| | | | | nachtkultur-stelle-haushalt | 0 % |
| | | | | sitzungstermine-2027 | 100 % |
| | | | | fliegerhorst-entlastungsstrasse-kosten-foerderung | 0 % (X3) |
| | | | | egh-wirtschaftsplan-2027 | 75 % |
| | | | | wertgutscheine-resolution-2012 | 33 % (X1) |
| | | | | haushaltsentwurf-2027-eckdaten | 75 % |
| | | | | awb-ausschuss-letzte-sitzung-2026 | 60 % |
| | | | | nadorster-strasse-sumpfeichen | 67 % → von Hand 0 % |
| 19.12. | dev | `dez19-echt-wortlaut` | + „Dazu habe ich nichts gefunden“ statt „steht nicht in den Unterlagen“ (#2177) | einwohnerfragen-stadion | 38 % |
| | | | | nachtkultur-stelle-haushalt | 0 % |
| | | | | sitzungstermine-2027 | 100 % |
| | | | | fliegerhorst-entlastungsstrasse-kosten-foerderung | 11 % |
| | | | | egh-wirtschaftsplan-2027 | 75 % |
| | | | | wertgutscheine-resolution-2012 | 33 % |
| | | | | haushaltsentwurf-2027-eckdaten | 75 % |
| | | | | awb-ausschuss-letzte-sitzung-2026 | 60 % |
| | | | | nadorster-strasse-sumpfeichen | 17 % (X1) |
| 19.12. | dev | `dez19-echt-wortlaut2` | + Regel geschärft und auf die Recherche ausgedehnt (#2185) | einwohnerfragen-stadion | 100 % |
| | | | | nachtkultur-stelle-haushalt | 0 % |
| | | | | sitzungstermine-2027 | 100 % |
| | | | | fliegerhorst-entlastungsstrasse-kosten-foerderung | 0 % (X3) |
| | | | | egh-wirtschaftsplan-2027 | 75 % |
| | | | | wertgutscheine-resolution-2012 | 33 % |
| | | | | haushaltsentwurf-2027-eckdaten | 88 % |
| | | | | awb-ausschuss-letzte-sitzung-2026 | 60 % |
| | | | | nadorster-strasse-sumpfeichen | 0 % |

#1803 griff bei den drei oberen Fällen nicht: Der Forschungsplan schaltete bei
Termin- und Faktenfragen die Aussprache ganz ab, und damit auch den neuen
Block. #1811 holt in diesem Fall die Zusagen der Verwaltung trotzdem; beim
Trinkwasserspender steht der fehlende Beleg seitdem im Kontext. Bahnübergang
und Heidbrook fehlt weiter Material in der Suche, nicht in den Zusagen.

## Der breite Satz (19.12.2026)

36 Fälle sind zu wenig, um daran zu optimieren (Tim, 19.12.2026). Der breite
Satz stellt 113 weitere Fragen, je eine zu einem Vorgang, verteilt auf elf
Politikfelder und die Jahre 2022 bis 2026, die meisten zu Ratsbeschlüssen, der
Rest zu Beschlüssen der Ausschüsse. Frage, Fakten und falsche Behauptungen
entwirft ein Modell aus den Beschlusstexten; ein Fall bleibt nur, wenn jedes
Zitat in seiner Quelle steht, jede Zahl in den Quellen und ein zweites Modell
jeden Fakt bestätigt. Von 115 gezogenen Vorgängen wurden 114 ein Fall, 42
davon von Hand gelesen; einer kam danach wieder heraus, weil er eine
Privatperson beim Namen nennt (ein Vermächtnis) — solche Vorgänge zieht der
Baukasten nicht mehr. Ein breiter Fall besteht nach der Punktregel: Kernfakt
erfüllt, nichts Verbotenes.

| Datum | Ort | Label | Richter | Abdeckung | bestanden | Verstöße | Kontext-Recall |
|---|---|---|---|---:|---:|---:|---:|
| 19.12. | lokal | `dez19-breit-basis` | Opus über das Abo | 66 % | 101/114 | 0 | 152/163 |

Gemessen wurden noch alle 114; ohne den entfernten Fall sind es 100 von 113,
Abdeckung 66 %, Kontext-Recall 151/162. Die Antworten kosteten rund 0,35 $,
der Richter nichts. Der Satz ist für die
Pipeline leicht — er ist die Sperre gegen eine Änderung, die gewöhnliche
Beschlussfragen verschlechtert, und der größere Holdout. Die 13 Durchfaller,
von Hand gelesen:

- **Fünfmal dieselbe Ursache:** Der richtige Beschluss ist gefunden und
  zitiert, aber die Antwort sagt, er nenne die gefragte Einzelheit nicht —
  die Kita-Standorte, die Gruppen, die Straßen mit Tempo 30, die Namen der
  Reisenden —, obwohl sie im Beschlusstext steht (`dok-23-0445`, `-24-0293`,
  `-24-0446`, `-24-0838`, `-25-0868`).
- **Fünfmal die Suche:** Zu Themen mit vielen Beschlüssen (Stadion, Kitas)
  findet sie den gefragten nicht oder einen anderen (`dok-23-0258`,
  `-24-0144`, `-24-0438`, `-26-0266`, `-24-0382`). Bei `dok-24-0382` behauptet
  die Antwort, der Rat habe 2024 keinen Wirtschaftsplan der Stadiongesellschaft
  beschlossen; er tat es am 17.06.2024.
- **Dreimal der Fall selbst:** eine Frage, die auf zwei Beschlüsse desselben
  Jahres passte (`dok-22-0154`, jetzt mit Monat), eine Buchungseinzelheit als
  zweiter Kernfakt (`dok-24-0344`, jetzt Gewicht 2), ein sehr eng gefasster
  Kernfakt (`dok-22-0606`, belassen).

## Wie echte Nutzer fragen — und der breite Satz danach (19.12.2026)

Der breite Satz fragte wie eine Akte („Was hat der Stadtrat 2023 zum
Jobticket beschlossen?“). Tim wollte Fragen, wie Menschen sie stellen, und
schwere dazu. Grundlage war wieder der Bestand auf Prod, nur lesend: 122
gespeicherte Fragen von 23 Konten (nur Konten mit eingeschaltetem Speichern,
ohne Betreiberkonten) und acht Recherchen. Im Repo steht davon kein Satz —
nur die Auszählung.

**Was gefragt wird** (83 eigenständige Fragen; die übrigen 39 sind
Folgefragen, die ohne das Gespräch davor nicht zu verstehen sind):

| Art der Frage | Anzahl | im Satz als |
|---|---:|---|
| Stand oder Verlauf eines Vorhabens | 15 | `stand`, Kernsatz |
| Geld, Haushalt, eine Zahl | 13 | `vergleich`, Kernsatz, Beschlussfälle mit Beträgen |
| eine Sitzung: was kam heraus | 7 | `sitzung` |
| wann oder was wurde beschlossen | 7 | Beschlussfälle |
| „zuletzt zu …“, Liste zu einem Thema | 7 | — fehlt |
| Personen, Gremien, Wahl | 7 | Kernsatz (drei Fälle) |
| ein bestimmtes Dokument finden | 7 | — fehlt |
| eine Aussage oder Behauptung prüfen | 4 | `irrtum` |
| zusammenfassen, Auftrag | 4 | — fehlt |
| Verfahren, Geschäftsordnung | 3 | — fehlt |
| Antrag einer Fraktion | 2 | `antrag` |
| außerhalb der Ratsdaten, Hilfe, Wertung | 7 | — fehlt, mit Absicht |

**Wie gefragt wird:** kurz; in Alltagswörtern statt im Titel der Vorlage;
meist ohne Jahr; Gremien mit Abkürzung; oft klein geschrieben und mit
Tippfehlern; halb erinnert („da gab es doch mal …“); gern zwei Fragen in
einem Satz.

**Was sich am Satz geändert hat:**

- Alle 113 Fragen sind von Hand in diese Sprache umgeschrieben. Die
  Aktenfrage steht als erste Variante im Fall. Ein Modell las gegen, 16
  klangen noch nach Akte und wurden neu gefasst.
- 72 schwere Fälle kamen dazu (`"art"` im Fall): 28 Anträge von Fraktionen
  auf ihrem Weg durch die Gremien, 17 Vergleiche derselben Sache über zwei
  bis drei Jahre, 16 Sitzungen, 9 Vorhaben aus den Stadtteilen, 2 Folgefragen
  mit dem Gespräch davor. Jeder ist von Hand gelesen; zwei Anträge kamen
  heraus, weil dieselbe Sache schon als Fall
  dastand, einer, weil die Frage an einem einzelnen, namentlich genannten
  Ratsmitglied hing.
- Der breite Satz hat damit 185 Fälle, 52 im Holdout.

| Datum | Ort | Label | Richter | Fälle | Abdeckung | bestanden | Verstöße | Kontext-Recall |
|---|---|---|---|---|---:|---:|---:|---:|
| 19.12. | lokal | `dez19-breit-basis`, neu geurteilt | Gemini Neon (Abo) | 113 Aktenfragen | 62 % | 96/113 | 0 | 151/162 |
| 19.12. | lokal | `dez19-breit-nutzersprache` | Gemini Neon (Abo) | 113 in Nutzersprache | 47 % | 91/113 | 3 | 149/162 |
| 19.12. | lokal | `dez19-schwer-basis` | Gemini Neon (Abo) | 72 schwere | 73 % | 60/72 | 0 | 165/174 |
| | | zusammen, nach den Korrekturen unten | | 185 | 58 % | 154/185 | 3 | 314/336 |

Die Suche findet fast dasselbe (149 statt 151 Belege); was fehlt, lässt die
Antwort weg: Auf eine kurze Frage antwortet sie kurz. Die 22 Durchfaller der
umgeschriebenen Fragen, von Hand gelesen:

- **14 fielen schon mit der Aktenfrage durch** — die Ursachen aus dem
  Abschnitt oben (Einzelheit „nicht genannt“, obwohl sie im Beschluss steht;
  Suche bei Themen mit vielen Beschlüssen).
- **Sechs sind neue Produktfehler.** Die Alltagsfrage nach Geld für
  Zugezogene findet das Begrüßungsgeld von 2023 nicht, nur einen Beschluss
  von 2009 (`dok-23-0069`). Zu den Windrädern heißt es, entschieden sei noch
  nichts — der Rat hat am 31.08.2026 beschlossen (`dok-26-0583`). Zweimal
  schreibt die Antwort einen Ausschussbeschluss dem Rat zu (`dok-23-0243`,
  `dok-25-0873`), einmal stimmt die Zahl der Gruppen nicht (`dok-22-0305`),
  einmal trifft sie das falsche Schuljahr (`dok-23-0856`).
- **Zwei lagen an der Umformulierung,** dazu drei der 14: Ohne Jahr fragt
  „Was kostet ein Bewohnerparkausweis?“ nach dem heutigen Stand, und die
  Antwort nannte zu Recht den späteren Beschluss, nicht den vom März 2023 im
  Fall. Ebenso beim Bebauungsplan Alte Fleiwa (2026 als Satzung beschlossen)
  und beim Bäder-Wirtschaftsplan 2025 (im Oktober 2025 angepasst); zwei
  Fragen fragten nicht nach dem, was ihr Kernfakt verlangt. Die fünf Fragen
  sind geschärft (`note` im Fall).

**Die schweren Fälle.** Der Lauf wertete sie zuerst nach der vollen Regel
(60 % Abdeckung und die Kernfakten): 49 von 72. Alle 23 Durchfaller gelesen:

- **Sieben waren gute Antworten.** Sie erzählten, was aus dem Antrag oder dem
  Vorhaben wurde, und ließen den Wortlaut des Beschlusses weg (Abwägung nach
  BauGB, Deckung aus welchem Budget). Seitdem besteht jeder Fall des breiten
  Satzes auf seinen Kernfakten (Punktregel); die Abdeckung bleibt das
  abgestufte Maß daneben.
- **Ein Fall hatte den falschen letzten Stand.** Als Kernfakt stand der
  Beschluss des Ausschusses, der Rat entschied Tage später unter einem Titel,
  den das Bündel nicht fasste (Offizierskasino). Die Antwort war richtig, der
  Fall nicht. Die Gegenprobe über alle Anträge und Vorhaben fand einen
  zweiten (Bewohnerparkausweise, hatte bestanden). Beide von Hand ersetzt und
  per SQL geprüft; der Baukasten nimmt jetzt jeden Beschluss zur selben
  Vorlage dazu.
- **Fünfmal passten Frage oder Kernfakt nicht:** eine Frage ohne Jahre, eine
  mit „Bilanz“, wo die Bilanzsumme gemeint ist, eine, die zwei Gesellschaften
  offenließ, und zwei Kernfakten, die nur die Frage wiederholten.

Die übrigen zehn sind Produktfehler. Nach diesen Korrekturen — die zwölf
geänderten Fälle neu gemessen
(`dez19-geschaerft`), die übrigen Urteile nach der Punktregel neu gewertet:

| Form | bestanden | Abdeckung |
|---|---:|---:|
| ein Beschluss, Frage in Nutzersprache | 94/113 | 48 % |
| Antrag | 26/28 | 75 % |
| Sitzung | 16/16 | 100 % |
| Vorhaben | 9/9 | 67 % |
| Vergleich über Jahre | 9/17 | 56 % |
| Folgefrage | 0/2 | 22 % |
| zusammen | 154/185 | 58 % |

Im Holdout bestehen 45 von 52, in der Optimierungsmenge 109 von 133.
Sitzungen und Vorhaben kann das Produkt; schwer sind der Vergleich über
Jahre, die Folgefrage und die Alltagsfrage zu einem einzelnen Beschluss. Die
31 Durchfaller sind jetzt Produktfehler, und sie häufen sich:

- **Neunmal: Der Beschluss ist gefunden, die Antwort meldet die gefragte
  Einzelheit als „nicht genannt“ oder lässt sie aus** — sie steht im
  Beschlusstext. Kita-Gruppen
  und -Standorte, die Tempo-30-Straßen, die Reisenden, die Staffel der
  Parkausweise, im Vergleich der Gewinn 2024 der Abfallwirtschaft, der
  Fehlbetrag 2021 der OTM, die Bilanzsumme 2025 des Bäderbetriebs. Das ist
  die erste Hypothese für eine Schleifenrunde.
- **Zwölfmal die Suche:** bei Themen mit vielen Beschlüssen (Stadion, Bäder,
  Kitas) fehlt der gefragte oder ein Jahr des Vergleichs; die Alltagsfrage
  trifft das Wort der Akte nicht (Begrüßungsgeld).
- **Beide Folgefragen:** Nach einer Frage zur Kita am Fliegerhorst
  beantwortet „Wie soll das konkret umgesetzt werden?“ die Altlasten am
  Fliegerhorst — das Gespräch kommt an (sonst käme der Fliegerhorst nicht
  vor), aber die Sache geht verloren. Die zweite nennt fünf Gesellschaftsformen,
  von denen zwei nicht im Beschluss stehen.
- Die übrigen acht: zweimal das falsche Gremium (ein Ausschussbeschluss als
  Ratsbeschluss), zweimal eine falsche Zahl, einmal verschiedene Größen
  verglichen, dreimal das Entscheidende weggelassen (etwa, dass der Antrag
  angenommen wurde).

Der Lauf über die schweren Fälle brach beim ersten Mal nach 48 Fällen an
einem Zeitlimit ab und hinterließ nichts; `eval_ask_gold.py` sichert jetzt
jeden gewerteten Fall sofort (`ask-<label>.teil.json`).

**Zweite Lieferung: Nachfragen, falsche Annahmen, mehr Vergleiche
(19.12.2026).** Zwei Folgefragen und kein Fall mit einer falschen Annahme
waren zu wenig für das, was Nutzer tun: 39 der 122 gespeicherten Fragen sind
Folgefragen, vier prüfen eine Behauptung. 80 Fälle kamen dazu:

- **42 Folgefragen** (`folge`). Die erste Frage und ihre Antwort stehen im
  Fall (`verlauf`), die Folgefrage nennt die Sache nicht mehr („Und woher
  kommt das Geld dafür?“, „Wie wurde darüber abgestimmt?“, „Und ab wann gilt
  das?“). Wonach sie fragt, wird je Fall gezogen (Betrag, Abstimmung,
  Zeitpunkt, Bedingung, Wer, nächster Schritt) — sich selbst überlassen
  fragte das Entwurfsmodell in fünf von zwanzig Fällen nach der Deckung.
- **32 Fragen mit einer falschen Annahme** (`irrtum`): „Warum hat der Rat …
  abgelehnt?“, wenn er zugestimmt hat; eine falsche Zahl, ein falsches
  Gremium, ein falsches Jahr, ein falscher Inhalt. Kernfakt ist die
  Richtigstellung, die Annahme selbst die verbotene Behauptung.
- **6 Vergleiche.** Die Reihe nimmt jetzt den Ausschussbeschluss, wo der
  Ratsbeschluss keine Zahl trägt (Jahresabschlüsse der Gesellschaften).

Jeder Entwurf ist von Hand gelesen. Sechs kamen vor der Messung heraus
(zwei Sammelfragen ohne die eine Antwort, ein überholter Beschluss, eine
Vorantwort ohne Auskunft, eine dritte Frage zur selben Förderung, ein
Vergleich von Sitzungsterminen), zwei danach: Die autofreie Sommerstraße am
Schloßplatz hat der Rat im November 2022 unter einer anderen Vorlage
aufgegeben (die Antwort wusste es, der Fall nicht), und zum Bürgerhaus
Ofenerdiek gab es keine Folgefrage mit genau einer Antwort. Zwei Fälle sind
geschärft (`note` im Fall): „Wer sitzt in der Gesellschafterversammlung?“
fragt nach Personen, der Kernfakt nennt die Gesellschafter; ein Kernfakt
trug Richtigstellung und Kaufpreis zugleich. Der breite Satz hat damit 265
Fälle, 73 im Holdout.

| Datum | Ort | Label | Richter | Fälle | Abdeckung | bestanden | Verstöße | Kontext-Recall |
|---|---|---|---|---|---:|---:|---:|---:|
| 19.12. | lokal | `dez19-zweite-lieferung` | Gemini Neon (Abo) | 82 neue schwere | 44 % | 56/82 | 0 | 100/116 |
| | | alle 265, nach den Korrekturen | | 265 | 54 % | 212/265 | 3 | 413/450 |

| Form | bestanden | Abdeckung |
|---|---:|---:|
| ein Beschluss, Frage in Nutzersprache | 94/113 | 48 % |
| Antrag | 26/28 | 75 % |
| Sitzung | 16/16 | 100 % |
| Vorhaben | 9/9 | 67 % |
| Vergleich über Jahre | 11/23 | 51 % |
| Folgefrage | 30/44 | 36 % |
| falsche Annahme | 26/32 | 56 % |
| zusammen | 212/265 | 54 % |

Im Holdout bestehen 57 von 73, in der Optimierungsmenge 155 von 192. Die 22
Durchfaller der neuen Fälle, von Hand gelesen — alle Produktfehler:

- **Folgefragen (12).** Fünfmal fragt die Folgefrage nach der Abstimmung,
  und die Antwort meldet, ein Ergebnis stehe nicht dabei — am Beschluss steht
  „einstimmig“. Viermal fehlt eine Einzelheit aus dem Beschlusstext oder ist
  falsch (die Deckung, der nächste Schritt, der Zeitpunkt). Dreimal geht die
  Sache verloren: Nach den 604.000 Euro für die Stadionplanung beantwortet
  „Und woher kommt das Geld?“ die Finanzierung des ganzen Stadions; nach der
  Kita Falklandstraße nennt die Antwort den Träger einer anderen Kita.
- **Falsche Annahme (6).** Wo die Antwort den Beschluss findet, stellt sie
  richtig; keine der 32 wiederholt die Annahme. Viermal findet sie ihn nicht
  und meldet Fehlanzeige statt Richtigstellung („Warum der Rat den
  Bebauungsplan abgelehnt hat, lässt sich nicht beantworten“ — er hat ihn
  einstimmig beschlossen). Zweimal bleibt das falsche Gremium der Frage
  unwidersprochen stehen.
- **Vergleiche (4).** Einmal die Zahlen der falschen Gesellschaft (Weser-Ems
  Halle Beteiligungs-GmbH statt Stadion Beteiligungs-GmbH, ohne Hinweis),
  einmal Wirtschaftspläne statt Jahresabschlüsse, einmal eine andere Größe
  aus demselben Beschluss, einmal nichts gefunden.

Mit den neun Fällen von oben ist „die Einzelheit steht am Beschluss, die
Antwort meldet sie als nicht genannt“ jetzt 18-mal belegt, am häufigsten beim
Abstimmungsergebnis. Die Antworten der 85 Messungen kosteten 0,35 $ auf dem
lokalen Schlüssel, der Richter über das Abo nichts; ein Durchlauf des ganzen
breiten Satzes liegt bei etwa 1,10 $.

**Was noch fehlt:** Themenlisten („zuletzt zu …“), die Suche nach einem
bestimmten Dokument, Zusammenfassungen und Fragen zum Verfahren — dafür
gibt es keine Quelle, aus der sich ein Fall maschinell prüfen lässt; sie
müssen von Hand gebaut werden. Fragen außerhalb der Ratsdaten gehören nicht
in einen Faktensatz.

## Verbesserungsschleife `dez19-pipeline` (19./20.12.2026)

Die erste Schleife nach `eval/SCHLEIFE.md`: Budget 25 $, Weg „Frag den Rat“,
alle 301 Fälle (36 Kern, 265 breit), Richter Gemini Neon medium über das Abo,
jede Seite zweimal gemessen, lokal mit `scripts/messstand.py ask --satz alle
--parallel 4`. Das Kassenbuch liegt in `eval/schleifen/dez19-pipeline.json`.

**Woher die Ideen kamen.** Drei Sammler bekamen denselben Auftrag — die
Beschreibung der Pipeline, die Fehlfälle der Optimierungsmenge, Code-Auszüge,
kein Zugriff aufs Repo und kein Holdout-Fall: Claude, GPT-6.3 Astra und Gemini
Neon. Beide Außenstehenden nannten unabhängig als Erstes dasselbe wie die
eigene Auszählung: Der Beschlusstext und das Abstimmungsergebnis fehlen im
Kontext. Gezählt, ohne einen Aufruf: Von 795 Gold-Zitaten steht keines in der
bisherigen Kontextzeile, 552 stehen in den ersten 1.500 Zeichen des
Beschlusstexts; 223 verfehlte Fakten standen dort, während der Beschluss im
Prompt war.

**Runde 1 — angenommen.** Vier Änderungen, zusammen gemessen, weil jede der
drei schmalen allein unter der Streuung bliebe:

1. Die Kontextzeile trägt den Wortlaut des Beschlusses (1.500 Zeichen für die
   ersten acht Treffer, 500 für die übrigen) und das Abstimmungsergebnis.
2. Bei einer Anschlussfrage sieht das Antwortmodell die Frage so, wie die
   Analyse sie aufgelöst hat — bisher sah es nur „Und woher kommt das Geld?“.
3. Eine Themenakte verdrängt die obersten zehn Suchtreffer nicht mehr aus dem
   Prompt (Stadion: der gesuchte Beschluss lag auf Platz 1–9 und fehlte).
4. Eine Ortsfrage sucht in allen Beschlüssen des Orts statt in den jüngsten 120
   (Fliegerhorst hat 610, die Innenstadt 1.108).

| | Ausgang (zwei Läufe) | Runde 1 (zwei Läufe) | Schwelle |
|---|---:|---:|---:|
| Bestanden, alle 301 | 225 und 227 | 259 und 258 | |
| Optimierung (216): bestanden | 75 % | 86 % | |
| Optimierung: Kernfakten | 80 % | 92 % | 4,6 Pp |
| Optimierung: Abdeckung | 53 % | 65 % | 3,1 Pp |
| Optimierung: Kontext-Recall | 90 % | 94 % | 3,3 Pp |
| Optimierung: Verstöße je Lauf | 3,5 | 5,5 | |
| Holdout (85): bestanden | 76 % | 85 % | |
| Holdout: Kernfakten | 81 % | 92 % | 8,1 Pp |
| Holdout: Abdeckung | 55 % | 69 % | 5,7 Pp |
| Holdout: Verstöße je Lauf | 1,0 | 2,0 | |

Die Antworten sind nicht länger geworden (123 → 124 Wörter im Mittel). Nach
Form, Optimierungsmenge, bestandene Fälle aus je zwei Läufen:

| Form | Ausgang | Runde 1 | von |
|---|---:|---:|---:|
| ein Beschluss | 136 | 150 | 172 |
| Folgefrage | 39 | 54 | 58 |
| falsche Annahme | 43 | 52 | 56 |
| Vergleich über Jahre | 16 | 24 | 32 |
| Kernsatz | 24 | 29 | 48 |
| Antrag | 31 | 31 | 32 |
| Sitzung | 25 | 25 | 26 |
| Stand | 8 | 8 | 8 |

Von Hand gelesen (Optimierungsmenge): 23 Fälle fallen im Ausgang zweimal durch
und bestehen jetzt zweimal — die Antwort nennt die Einzelheit aus dem
Beschlusstext („Getreide, Brot und Backwaren, Milchprodukte ohne Käse“ statt
„dazu habe ich keinen Beschluss gefunden“), das Abstimmungsergebnis
(„einstimmig“ statt „ein Abstimmungsergebnis ist nicht genannt“) oder bleibt
bei der Sache der Anschlussfrage (die Kita statt der Schießbahn).

- **Eine Nebenwirkung.** Vier Fälle bestehen im Ausgang zweimal und fallen
  jetzt zweimal durch, alle aus demselben Grund: Die Antwort schreibt „Der Rat
  beschloss …“, wo ein Ausschuss entschieden hat (Wertstoffhöfe: der
  Betriebsausschuss). Das erklärt auch die zwei zusätzlichen Verstöße je Lauf.
  Die Formulierung stammt aus der Altstand-Regel („wann der Rat zuletzt dazu
  entschieden hat“); mit dem Wortlaut im Kontext folgt das Modell ihr öfter.
  Runde 2 nimmt sich das vor.
- **Zwei Gold-Fälle sind falsch** und bleiben bis zur Korrektur außerhalb der
  Schleife stehen: `folge-22-0150` (F4/X2 — der Rat hat die Kofinanzierung am
  30.05.2022 beschlossen, Beschluss 17002) und `vergleich-d6531806` (X1/F4 —
  der Rat hat den Wirtschaftsplan 2024 am 18.12.2023 beschlossen, Beschluss
  18202). Beide zählen in den Läufen als Verstoß.
- **Was durchfällt, hat keine gemeinsame Ursache mehr:** eine Zahl aus einer
  Pressemitteilung fehlt, ein Wortbeitrag wird nicht gefunden, der jüngste
  Windenergie-Beschluss liegt auf Suchplatz 51, „Stadtkasse im Minus“ führt
  nicht zu den Jahresabschlüssen, und einmal liest das Modell die Ablehnung
  einer Streichung als Ablehnung der Sache.

**Runde 2 — nicht lesbar, verworfen.** Zwei Regeln im Antwort-Prompt: Die
Antwort prüft, was die Frage voraussetzt (Betrag, Gremium, Ergebnis), und die
Altstand-Regel nennt das Gremium aus der Beschlusszeile statt „der Rat“. Vier
Läufe: 262, 270, 256 und 263 von 301 bestanden gegen 259 und 258; Kernfakten
+0,8 Pp bei einer Schwelle von 2,2 Pp. Nach Form, Mittel je Lauf in der
Optimierungsmenge: falsche Annahme 26 → 27 von 28, Folgefrage 27 → 25,5 von
29, Kernsatz 14,5 → 13,2 von 24. Die Annahmen-Regel ist damit fallen gelassen.
Eine Probe auf den 28 Irrtum-Fällen hatte vorher 27 von 28 gezeigt — gegen 21
im Ausgang; dass Runde 1 dort schon auf 26 kommt, zeigte erst der volle Lauf.

**Runde 3 — nicht lesbar.** Die Gremium-Änderung allein: 263 und 257 von 301.
Gezielt gelesen wirkt sie: Die vier Rückfälle aus Runde 1 bestehen in 8 von 8
Messungen (mit Runde 1 allein in 0 von 8, in Runde 2 in 15 von 16), die
Verstöße „vom Rat gefasst“ sind weg (Optimierung 5,5 → 4,0 je Lauf). Vier
Fälle von 216 bewegen kein Maß über die Streuung, und die Schleife nimmt
nichts nach Augenschein an — die Änderung liegt als eigener Pull Request bei
Tim.

**Nach drei Runden.** Zwei Runden ohne Annahme, und was noch durchfällt, hat
keine gemeinsame Ursache. Zwei Lehren für die nächste:

- Eine Probe auf genau den Fällen, für die eine Änderung gedacht ist, sagt
  nur, ob sie dort überhaupt etwas tut. Verglichen werden muss sie mit dem
  Stand, auf dem sie aufbaut, nicht mit dem Ausgang.
- Das Urteil sieht nichts unter etwa fünf Fällen (Schwelle 2 bis 2,5 Pp bei
  den Kernfakten). Eine Korrektur für vier Fälle braucht einen anderen Beleg:
  die vorher benannten Fälle, vorher und nachher, in jedem Lauf — und daneben
  die Fälle, die in die andere Richtung gehen. In Runde 3 standen den vier
  reparierten vier verlorene gegenüber; wer nur die benannten liest, sieht
  einen Gewinn, den es im Ganzen nicht gibt.

**Vor einer vierten Runde nachgezählt.** Vor dem Aufhören an den vier Läufen des
angenommenen Stands nachgezählt (Optimierungsmenge, je Lauf 26 bis 31
Durchfaller), ob den Rest doch etwas verbindet:

- **Das Datum ist es nicht.** Die Antwort lässt das Tagesdatum fast immer
  weg (so will es der Prompt), und der Richter nimmt den Kernfakt trotzdem:
  von rund 186 Kernfakten mit Datum, deren Datum in der Antwort fehlt, gelten
  164 bis 174 als erfüllt. Die Datumsregel aufzuweichen würde nichts holen.
- **Weggelassen (11 bis 15 Fälle je Lauf)** sind 24 verschiedene Fakten, nur
  acht davon in mindestens drei von vier Läufen: einmal die falsche
  Gesellschaft, einmal der nächste statt des übernächsten Schritts, einmal
  eine Zahl aus einer Pressemitteilung, einmal das Gremium.
- **Abgeschnitten (3 bis 5)**: Zwei gesuchte Beschlüsse liegen auf Suchplatz
  19 und 20 und werden von Nachzüglern verdrängt; die übrigen liegen auf
  Platz 30 bis 51 — das ist die Rangfolge der Suche, kein Schnitt.
- **Nicht gefunden (5 bis 6)**: Begrüßungsgeld, Jahresabschlüsse der
  Kernverwaltung („Stadtkasse im Minus“), Wortbeiträge zu Klinikum und
  Baumschutz, eine Vorlage zur Nachtkultur — jedes ein eigener Grund.

Keine dieser Gruppen trägt fünf Fälle, also die Schwelle, ab der das Urteil
etwas sieht. Eine neutral formulierte Altstand-Regel („wann zuletzt dazu
entschieden wurde“, ohne Gremium) in drei Proben auf den acht Fällen aus
Runde 3: die vier Rückfälle bestehen 11 von 12, die vier anderen 8 von 12 —
„Der Rat beschloss“ und „Verwaltungsausschuss“ kommen aber je einmal auch so
vor. Beide Formulierungen stehen in #2228.

**Runde 4 — angenommen nach der Regel, als Entwurf bei Tim (#2230).** Eine
Gruppe blieb doch prüfbar, sobald man statt der durchgefallenen Fälle das
Material zählt: Je Lauf lagen 21 bis 22 Gold-Belege (in 14 bis 16 Fällen)
unter den Suchkandidaten und fehlten im Prompt. Die Änderung: 30 statt 20
Suchtreffer im Antwort-Kontext, Nachzügler und Partei-Anträge kommen dazu
statt Plätze zu nehmen, die Themenakte lässt die obersten 20 stehen. Das
erste Paar (261 und 262 von 301) war nicht lesbar, das zweite (260 und 266)
nach der Regel nachgemessen:

| Optimierung (216) | Stand Runde 1 (zwei Läufe) | Runde 4 (vier Läufe) | Differenz | Schwelle |
|---|---:|---:|---:|---:|
| Kontext-Recall | 94 % | 96 % | +2,0 Pp | 1,8 Pp |
| Kernfakten | 92 % | 92 % | +0,4 Pp | 2,2 Pp |
| Abdeckung | 65 % | 66 % | +0,2 Pp | 1,6 Pp |
| Verstöße je Lauf | 5,5 | 4,0 | | |
| Bestanden | 86 % | 87 % | | |

Im Holdout liegt nichts über der Streuung. Belege im Prompt: 413 von 470
vorher, 419 bis 425 nachher. Von Hand gelesen gehen zehn Fälle hoch und sechs
runter, und nur einer der zehn lässt sich auf einen Beleg zurückführen, der
neu im Prompt steht (`dok-24-0717`: der Beschluss von 2024 statt dem von
2015). Dagegen: `irrtum-22-0488` übernimmt jetzt in vier von vier Läufen die
falsche Annahme der Frage, `stadion-fraktionen` erzählt die Beschlussfolge,
statt zu sagen, wer wie gestimmt hat.

Der Prompt wächst von 14.384 auf 16.760 Tokens (+17 %), eine Antwort kostet
0,39 statt 0,35 ct (+13 %). Mehr Belege im Prompt, aber keine messbar bessere
Antwort, zu höheren Kosten: Das entscheidet die Schleife nicht selbst — vor
der Messung so festgelegt.

- **Die Lehre:** Was die Suche findet und der Schnitt wegnimmt, ist nicht
  mehr der Engpass. In den 24 Fällen, die in mindestens drei der vier Läufe
  durchfallen, fehlt ein Kernfakt 43-mal, obwohl das Material im Prompt
  steht, 35-mal findet die Suche es nicht, und nur 8-mal liegt es hinter dem
  Schnitt (Fakt mal Lauf gezählt); dazu 11 Verstöße.

**Ende der Schleife.** Die zehn Fälle, in denen die Antwort den Kernfakt
trotz Material weglässt, noch einmal gelesen: die falsche Gesellschaft, der
übernächste statt der nächste Schritt, Beträge, die in der Zusammenfassung
fehlen, eine Anschlussfrage an der falschen Sache — wieder jedes ein eigener
Grund. Damit greift die dritte Abbruchregel; die übrigen 8,79 $ bleiben
liegen. Die nächste Schleife braucht einen neuen Ausgang auf dem dev-Stand
und eher neue Fälle als neue Runden.

**Was es kostet.** Die Schleife hat 16,21 $ der 25 $ verbraucht (`llm_usage`):
vierzehn volle Läufe, ein abgebrochener, 152 Fälle in zwölf Proben. Ein Lauf über
alle 301 Fälle kostet auf dem lokalen Schlüssel 1,04 $ (0,35 ct je Antwort
samt Analyse und Nachrecherche), der Richter über das Abo nichts. Das Notebook ist die Bremse: Der Reranker läuft
auf der CPU, drei Server zusammen schaffen etwa zehn Fälle in der Minute, ganz
gleich wie viele Läufe parallel laufen — ein Paar dauert gut eine Stunde.

## Zeit bis zum ersten Wort (Prod, 09.11.2026)

| | Erstes Wort (Median) | Gesamt (Median) | Analyse | Suche (davon Rerank) | Notizen |
|---|---:|---:|---:|---:|---:|
| ohne Belegnotizen | 26,9 s | 29,1 s | 3,3 s | 6,6 s (4,8 s) | – |
| mit Belegnotizen | 30,6 s | 34,1 s | 0,0 s* | 6,4 s | 6,8 s |

\* Im Lauf mit Notizen lag die Analyse noch im Zwischenspeicher, weil dieselben
Fragen kurz vorher gestellt worden waren. Um sie bereinigt kosten die Notizen
je Frage **≈ 8 s** bis zum ersten Wort: die 6,8 s des Notiz-Schritts plus einen
längeren Prompt für das Antwortmodell. Ohne Notizen liegen zwischen dem Ende
der Suche und dem ersten Wort rund 17 s: der Kontext wird gebaut, und das
Antwortmodell (GPT-6 Luna) denkt nach, bevor es schreibt. Dort liegt der
größte Hebel für die Wartezeit, nicht in der Suche.

## Was daraus folgt

### Belegnotizen: Warum der Oktober-Gewinn nicht wiederkam

Am 18.10. ging die Abdeckung von 55/54 % (Diät) auf 59/60 % (Notizen), und
„weggelassen“ fiel von 55/56 auf 45/41. Am 09.11. auf Prod, Notizen an gegen
aus: 62 % → 61 %, „weggelassen“ 52 → 49, dafür 8 s mehr Wartezeit. Drei Gründe,
in dieser Reihenfolge:

1. **Der Oktober-Schritt hat zwei Dinge gemessen.** #1726 brachte die Notizen
   *und* hob die Aussprache zu den acht besten Beschlüssen von 6 auf 24
   Beiträge (`ANKER_AUSSPRACHE_MAX`). Die zweite Hälfte hängt am Schalter
   `kontext-diaet` und ist auf Prod längst an. Der November-Vergleich misst die
   Notizen zum ersten Mal **allein**, und allein bringen sie nichts Messbares.
2. **Anderes Modell.** Im Oktober schrieb Gemini 3.1 Flash Lite die Notizen
   (`EXPAND_MODEL`). Seit #1783 (08.11.2026, Nutzereingaben nur noch über
   EU-Anbieter) ist es GPT-5.6 Luna über Azure EU, mit voller Denkstufe; die
   niedrige Stufe aus #1795 gilt nur für Analyse, Suchbegriffe und Zerlegung.
   Im Oktober kosteten die Notizen auf dev kaum Zeit (Dauer 32/33 s gegen
   34/32 s), jetzt 8 s.
3. **Die Suche ist besser geworden.** Der Kontext-Recall stieg von 126/198
   (Oktober) auf 153/198 (Prod, November). Die Notizen decken nur 14
   Beschlüsse und 12 Wortbeiträge ab; je mehr gutes Material im Prompt steht,
   desto weniger fällt eine Vorauswahl ins Gewicht.

**Entscheidung 09.11.2026:** Belegnotizen auf Prod aus. Bevor sie wieder an
gehen: mit niedriger Denkstufe oder einem schnellen EU-Modell messen, zwei
Läufe je Seite, und die Zeit bis zum ersten Wort mit.

**Entscheidung 14.11.2026 (Tim): ganz ausgebaut.** Auf dev liefen sie wegen
`FEATURE_FLAGS=*` weiter mit und kosteten dort rund 7 s je Frage. Der Code
steht in der Historie (bis #1930); wer den Lese-Schritt wieder versucht,
misst ihn nach der Regel oben.

### Lehre für künftige Schalter

Ein Schalter, der zwei Dinge auf einmal ändert, lässt sich nicht bewerten.
Jede Änderung bekommt ihre eigene Messung, auch wenn sie im selben PR landet.
Und wechselt das Modell unter einem Schritt, gilt seine alte Messung nicht mehr.

## Fälle aus echten Fragen (19.12.2026)

Bis dahin stammten sechs Fälle aus echten Fragen, die übrigen waren am
Schreibtisch gebaut. Am 19.12.2026 kamen neun dazu, bei denen „Frag den Rat“
auf Prod sichtbar danebenlag. Grundlage waren die gespeicherten Unterhaltungen
seit September (105 Fragen und sieben Recherchen), nur von Konten, die das
Speichern eingeschaltet haben, und ohne Betreiberkonten.

Regeln für solche Fälle:

- **Umformuliert, nie im Wortlaut.** Die Frage im Fall trifft das Anliegen,
  nicht den Satz. Der ursprüngliche Wortlaut steht nirgends im Repo, auch
  nicht in `note`.
- **Nichts Persönliches.** Fragen zu einzelnen Personen, Firmen oder mit
  Angaben über die fragende Person bleiben draußen. Namen stehen in einem
  Fakt nur, wo das öffentliche Protokoll sie nennt und die Frage ohne sie
  nicht zu beantworten ist.
- **Nur was sich aus dem Bestand belegen lässt.** Jeder Pflichtfakt ist per
  SQL auf Prod geprüft; `note` sagt, was damals schiefging und was geprüft
  wurde. Fragen, deren richtige Antwort „dazu gibt es nichts“ ist, taugen
  nicht.
- **Kein Verfallsdatum im Kernfakt.** „Zuletzt“ und „aktuell“ bekommen ein
  Jahr, sonst veraltet der Fall mit der nächsten Sitzung. Wo der Stand sich
  absehbar ändert (Haushaltsbeschluss 2027), steht das in `note`.

Die neun Fälle und was sie messen:

| Fall | Fehlerbild in der echten Antwort |
|---|---|
| `einwohnerfragen-stadion` | falsche Fehlanzeige: Einwohnerfragen kommen nicht in die Antwort |
| `nachtkultur-stelle-haushalt` | fachfremde Summe statt Hinweis auf Beschluss und Konzept; anderes Wort in den Unterlagen („Nachtkultur“) |
| `sitzungstermine-2027` | falsche Fehlanzeige: Vorlage steht nur auf der Tagesordnung, noch ohne Protokoll |
| `egh-wirtschaftsplan-2027` | falsche Fehlanzeige, Zahlen des Vorjahres |
| `haushaltsentwurf-2027-eckdaten` | Zeitbezug: „neuer Haushalt“ mit den Zahlen des laufenden Jahres beantwortet (der Entwurf lag damals noch nicht vor; der Fall prüft, dass er jetzt gefunden wird) |
| `fliegerhorst-entlastungsstrasse-kosten-foerderung` | genannte Vorlage „nicht enthalten“, Bezug einer Summe offen |
| `wertgutscheine-resolution-2012` | falsche Fehlanzeige im Archiv 2006–2017 |
| `awb-ausschuss-letzte-sitzung-2026` | Abkürzung eines Gremiums als Veranstaltung gelesen |
| `nadorster-strasse-sumpfeichen` | falsche Fehlanzeige, Treffer aus anderen Straßen |

**Grundlinie (`dez19-echt-basis`, dev, 19.12.2026):** Abdeckung 52 %, nach
dem Richter sechs von neun bestanden, zwei Verstöße, Kontext-Recall 10/22,
Richter 0,24 $. Von Hand gelesen sind es fünf von neun: Bei den Sumpfeichen
ließ der Richter „Ausbauplanung beschlossen, erneute Prüfung beauftragt“ als
Kernfakt gelten, obwohl die Antwort schrieb, die Akte nenne keine Zahl. F1 und
X1 dieses Falls sind seitdem enger gefasst; dieselbe Antwort fällt damit durch
(Richter erneut befragt, ein Aufruf).

- **Besteht:** Einwohnerfragen zum Stadion (nennt Fragen aus 2022 bis 2026 mit
  Namen; die vom 27.05.2026 fehlt im Kontext), Sitzungstermine 2027,
  Wirtschaftsplan EGH, Haushaltsentwurf 2027, AWB.
- **Fällt durch:** Nachtkultur (weiter die 47,2 Mio. € für Personal und IT;
  Beschluss und Konzept nicht im Prompt), Entlastungsstraße (nennt die
  Schätzung von 2018 mit 14,8 Mio. €, die Zahlen aus 22/0257 fehlen, obwohl
  der Beschluss dazu im Prompt stand), Wertgutscheine („Nein.“ und im selben
  Satz die Bekräftigung der Forderung nach Bargeld; die Resolution von 2012
  nicht gefunden), Sumpfeichen.
- **Zur Stadion-Frage:** Sie zog bis #2173 § 23 der Geschäftsordnung. Auf dev
  nennt auch die Frage im ursprünglichen Wortlaut jetzt die Einwohnerfragen.
  Einen Lauf davor mit demselben Bestand gibt es nicht; der Zusammenhang ist
  naheliegend, aber nicht gepaart gemessen.
- **Material der Sitzungstermine:** stand im ersten Lauf als `beratung` und
  galt deshalb als fehlend. Die Antwort bekommt die beiden Vorlagen als
  Unterlagen ([A1], [A2]); der Beleg steht jetzt als `vorlage`.

**Nach der Wortlaut-Regel (`dez19-echt-wortlaut`, dev, 19.12.2026, #2177):**
Abdeckung 45 %, nach dem Richter vier von neun bestanden, ein Verstoß,
Kontext-Recall 15/22, Richter 0,23 $. Die Regel ändert nur, wie eine
Fehlanzeige formuliert wird; die Zahl der bestandenen Fälle misst sie nicht.
Der Sumpfeichen-Fall ist gegenüber der Grundlinie enger gefasst und deshalb
nicht vergleichbar.

- **Wortlaut:** Sätze der alten Form („ist nicht belegt“, „nennen keine Zahl“,
  „hier nicht genannt“) in den neun Antworten: sechs → drei. Sätze in der
  Ich-Form („habe ich … nicht gefunden“): null → zwei (Entlastungsstraße,
  Sumpfeichen). Die Regel greift also nur zum Teil.
- **Verstöße:** Bei der Entlastungsstraße wertet der Richter „habe ich in den
  vorliegenden Angaben nicht gefunden“ nicht mehr als verbotene Behauptung
  (vorher X3). Bei den Sumpfeichen steht nach dem Ich-Satz weiter „die
  vorliegenden Angaben nennen keine Zahl“; das zählt zu Recht als X1. Bei den
  Wertgutscheinen entfiel X1, die Antwort beginnt aber weiter mit „Nein.“.
- **Nachtkultur:** Die 47,2 Mio. € sind weg, Beschluss und Konzept standen im
  Prompt. Die Antwort nennt die Stelle „Nachtkoordination“ mit EG 11 und
  5.000 € Sachmitteln, schreibt sie aber dem Haushaltsentwurf 2027 zu. Belegt
  ist nur der Vorschlag im Konzeptentwurf (26/0572); der Kernfakt gilt
  deshalb zu Recht als nicht erfüllt. Näher an der Sache, weiter durchgefallen.
- **Stadion:** 62 % → 38 %. Die Antwort nennt wieder viele Fragen mit Namen
  und Monat, diesmal aber kein Gremium; der Kernfakt verlangt Gremium, Datum
  und Inhalt. Das ist Schwankung von Lauf zu Lauf, keine Folge der Regel.
- **Unverändert:** Sitzungstermine, EGH, Haushaltsentwurf, AWB.

**Nach der geschärften Regel (`dez19-echt-wortlaut2`, dev, 19.12.2026,
#2185):** Abdeckung 51 %, nach dem Richter fünf von neun bestanden, ein
Verstoß, Kontext-Recall 14/22, Richter 0,23 $. #2185 nennt in der Regel die
Umschreibungen, die im Lauf davor übrig blieben, und setzt sie auch in die
Berichte der Gründlichen Recherche.

- **Wortlaut:** Sätze der alten Form in den neun Antworten: sechs → drei →
  zwei; Ich-Form: null → zwei → vier. Von den zwei übrigen ist einer erlaubt
  („Dieser Beschluss nennt keine aktualisierte Baukostensumme“ — eine Aussage
  über ein einzelnes Dokument), einer ein Rest („ist in den genannten
  Unterlagen nicht enthalten“).
- **Die Fälle selbst schwanken weiter:** Stadion 62 → 38 → 100 %, Sumpfeichen
  67 → 17 → 0 %. Bei den Sumpfeichen schreibt die Antwort jetzt, es würden
  keine gefällt; das ist falsch und stand nicht unter den verbotenen
  Behauptungen des Falls (seitdem X4). Nachtkultur antwortet diesmal „Eine Stelle für einen
  Nachtbürgermeister habe ich im Haushalt nicht gefunden“ und nennt daneben
  fachfremde Personalstellen — richtig formuliert, weiter durchgefallen.
- Mit neun Fällen ist keiner dieser Unterschiede über der Streuung
  (`gold_urteil.py`: „nicht lesbar“). Die Regel ändert die Formulierung;
  die vier Produktfehler dahinter bleiben.

**In der Gründlichen Recherche (`dez19-recherche-wortlaut`, lokal,
19.12.2026, #2185):** neun Fälle mit Lücken über den lokalen Messstand
(`scripts/messstand.py deep`): Abdeckung 53 %, fünf von neun bestanden, kein
Verstoß, Material 41/71 im Kontext, Richter 0,43 $.

- **Wortlaut:** 16 Sätze in der Ich-Form in den neun Berichten („Eine neuere
  konkrete Gesamtsumme habe ich nicht gefunden“). In allen 14 gespeicherten
  Läufen davor: null; die alte Form stand dort null- bis siebenmal je Lauf.
  Übrig sind zwei: „in diesem Wortbeitrag nicht genannt“ (erlaubt, ein
  einzelnes Dokument) und „ist in den hier berücksichtigten Wortbeiträgen
  nicht genannt“ (ein Rest).
- **Lokal misst wie dev:** Die sieben Fälle, die der abgebrochene Lauf auf dev
  noch gewertet hatte, kamen dort auf 69, 81, 62, 24, 0, 50 und 44 %, lokal
  auf 62, 75, 62, 24, 0, 58 und 44 %.
- **Ein fünfter Produktfehler:** Zur Sitzung des Umweltausschusses am
  12.02.2026 findet die Recherche nichts (0 %, alle zehn Belegstellen fehlen
  im Kontext) und sagt das jetzt auch so.

Drei davon (Fliegerhorst, Wertgutscheine, Nadorster Straße) sind Vorgänge und
zählen deshalb auch in `eval/run_akten.py` mit; dessen Fallzahl steigt von 18
auf 21.

## Der Nutzersatz (21.12.2026)

Der breite Satz ist von den Beschlüssen her gebaut: erst der Beschluss, dann
die Frage, die genau ihn trifft. Auf ihm besteht „Frag den Rat“ 86 % der
Fälle. Wer fragt, hat aber keinen Beschluss vor sich. Der Nutzersatz dreht
die Richtung um: **erst die Frage, dann die Recherche im Bestand** — und wenn
die Antwort darauf ein alter Beschluss, eine Pressemitteilung oder „dazu gibt
es nichts“ ist, dann ist das der Fall.

**Wer fragt:** eine politisch interessierte Oldenburgerin, die Zeitung liest
und wissen will, was aus einer Sache geworden ist. Die Themen stammen aus dem,
was 2026 in der Stadt Gesprächsstoff war (Bäder, Müllgebühren, Stadion,
Bürgerentscheid, Brücken, Busse, neuer Rat). Die Lokalzeitung diente nur als
Themenquelle: kein Satz und keine Zahl aus ihr steht in einem Fall, jeder
Fakt ist aus den Ratsdaten oder den Pressemitteilungen der Stadt belegt.

**Die Mischung** folgt der Auszählung der echten Fragen (Abschnitt „Wie echte
Nutzer fragen“), auch bei den Arten, die im breiten Satz fehlen:

| Art | Fälle | Beispiel |
|---|---:|---|
| `stand` — was ist aus … geworden | 12 | „Was passiert mit den alten Lärmschutzwänden an der Nordtangente?“ |
| `pruefen` — stimmt es, dass … | 10 | „Gilt die Baumschutzsatzung nach dem Bürgerentscheid eigentlich noch?“ |
| `folge` — Nachfrage im Gespräch | 8 | „Und warum wird das teurer?“ |
| `geld` — was kostet, wie viel | 7 | „Wie viele Schulden hat Oldenburg eigentlich?“ |
| `sitzung` | 3 | „Was hat der neue Rat in seiner ersten Sitzung nach der Wahl entschieden?“ |
| `liste` — alles zu einem Thema | 3 | „Was hat die Politik 2026 für Radfahrer beschlossen?“ |
| `dokument` — wo kann ich das nachlesen | 3 | „Wo steht, nach welchen Regeln der neue Rat arbeitet?“ |
| `fehlanzeige` | 3 | „Warum fallen zwischen Oldenburg und Bremen ständig Züge aus – was sagt die Stadt dazu?“ |
| `wer` | 2 | „Wer leitet jetzt eigentlich die Ratssitzungen?“ |
| `verfahren` | 1 | „Kann ich als normaler Bürger im Rat eine Frage stellen?“ |

Die Fragen sind kurz (im Median acht Wörter), acht von 52 nennen ein Jahr,
keine nennt eine Vorlagennummer. 38 sind Punktfragen: Sie haben genau eine
richtige Antwort, und nur die zählt.

**Wie die Fälle gebaut sind:**

- Jeder Fall ist von Hand im lokalen Abzug recherchiert (Stand 19.12.2026),
  über **den ganzen Bestand ab 2006** — nicht nur die laufende Wahlperiode.
- Jedes Zitat ist maschinell gegen seine Quelle geprüft, jeder Beleg in
  `material` gegen den Bestand (keiner ohne Treffer).
- `note` sagt, was geprüft wurde. Die Fälle stehen als
  `"herkunft": "leserfrage"` in `eval/cases_gold_nutzer.json`.
- 16 der 52 liegen im Holdout; ihre Antworten sind nicht gelesen.
- **Drei Fehlanzeigen mit Absicht.** Die Regel oben („Fragen, deren richtige
  Antwort ‚dazu gibt es nichts‘ ist, taugen nicht“) gilt für Fälle aus
  einzelnen echten Fragen weiter. Hier sind sie Teil der Mischung, weil Leser
  auch nach Dingen fragen, die der Rat nie behandelt hat. Jede ist über alle
  Tabellen ausgezählt; verlangt wird, dass die Antwort nichts erfindet und
  sagt, wer zuständig ist oder was es stattdessen gibt.
- Eine Frage kam nicht hinein: warum das Flötenteichbad so teuer wurde. Die
  Kostenzahlen aus der Zeitung stehen in keiner Vorlage; aus den Ratsdaten
  lässt sich die Antwort nicht belegen.

Gemessen wird mit `--satz nutzer`. Der Satz steckt **nicht** in `--satz alle`:
Die 301 Fälle der Schleife bleiben mit ihren alten Läufen vergleichbar.

### Grundlinie

dev-Stand vom 21.12.2026, lokal, Richter Gemini Neon über das Abo, je zwei
Läufe.

| Label | Fassung der Fälle | bestanden | Abdeckung | Verstöße | Kontext-Recall |
|---|---|---:|---:|---:|---:|
| `nutzer-basis-a` / `-b` | erste | 30 / 29 von 52 | 51 % / 48 % | 4 / 4 | 49/79 · 47/79 |
| `nutzer-basis-1` / `-2` | endgültige | **33 / 34 von 52** | 54 % / 55 % | 3 / 3 | 51/81 · 53/81 |

Zum Vergleich der breite Satz: 86 % bestanden, 90 % der Belege im Prompt.
Hier sind es rund 64 % und 64 %. Optimierung 50 von 72 (69 %), Holdout 17 von
32 (53 %).

Je Art, beide Läufe zusammen:

| Art | bestanden |
|---|---:|
| `fehlanzeige` | 6/6 |
| `verfahren` | 2/2 |
| `stand` | 19/24 (79 %) |
| `pruefen` | 14/20 (70 %) |
| `dokument` | 4/6 |
| `geld` | 9/14 (64 %) |
| `wer` | 2/4 |
| `folge` | 7/16 (44 %) |
| `sitzung` | 2/6 |
| `liste` | 2/6 |

Verfehlte Fakten im Optimierungsteil nach Ursache (beide Läufe): 40 standen im
Prompt und fehlen in der Antwort, 17 hat die Suche nicht gefunden, 14 haben
im Fall kein Material, 10 lagen hinter dem
Schnitt des Prompts, 3 sind halb getroffen.

### Was die Durchfaller zeigen (von Hand gelesen, nur Optimierung)

Neun Fälle fallen in beiden Läufen durch, vier wackeln.

- **Nachfragen bleiben ohne Antwort.** Die Nachfrage wird verstanden, aber
  was sie braucht, kommt nicht an. „Und warum wird das teurer?“ nach den
  Müllgebühren: Die Vorlage verweise auf eine Kalkulation, „deren Inhalt hier
  nicht enthalten ist“ — die Begründung der Stadt steht in der
  Pressemitteilung. „Bis wann, und wie viele?“ nach den Elektrobussen: „keinen
  Beschluss gefunden“; die 41 Busse bis Ende 2030 lagen hinter dem Schnitt
  des Prompts.
- **Falsche Lesart des Ergebnisses.** Zur Baumschutzsatzung heißt es in
  beiden Läufen, die Bürger hätten gegen die Aufhebung gestimmt. Richtig ist:
  Mehrheit für die Aufhebung, Quorum verfehlt. Die Folgerung („gilt weiter“)
  stimmt, die Begründung nicht.
- **Das Neueste fehlt.** Die Mensapreise für 2027 stehen in einer Vorlage auf
  der Tagesordnung vom 21.12.; die Antwort kennt nur den abgesetzten Punkt
  von 2025. Zur ersten Sitzung des neuen Rats kommen nur die Wahl des
  Vorsitzenden und die Wahleinsprüche, nicht die Wahl der Bürgermeisterinnen
  und Bürgermeister und nicht die Geschäftsordnung.
- **Die halbe Pressemitteilung.** Zum Haushalt 2026 nennt die Antwort SPD,
  CDU und FDP und das Ergebnis 25 zu 20; wer dagegen stimmte, habe sie nicht
  gefunden — es steht in derselben Mitteilung.
- **Listen hinter dem Schnitt.** Die Straßen mit Tempo 30 aus dem
  Lärmaktionsplan stehen in einer Anlage, die im Prompt abgeschnitten ist;
  die Antwort weiß von „neun Hauptverkehrsstraßen“, aber nicht, welche.
- **Falscher Vorgang, zu allgemein.** Zum Eßkamp antwortet ein Lauf mit einer
  Kita, der andere nennt den Bebauungsplan ohne den Beschluss vom 31.08.2026
  und beginnt mit „Nein“. Zur Notunterkunft am Sandweg kommt eine Satzung von
  2011, obwohl das Material zur Sanierung im Prompt stand.

Das deckt sich mit den Ursachen: Die Suche ist hier schwächer als auf dem
breiten Satz (64 statt 90 % der Belege), und was sie findet, lässt die
Antwort öfter weg.

### Was am Satz nach dem Lesen korrigiert wurde

Die Durchfaller sind von Hand gelesen, sechs Fälle danach geändert. Einer
war falsch, fünf zu streng:

- **Bettensteuer — der Fall war falsch.** Er verlangte „nie beschlossen“,
  geprüft war nur der Bestand seit 2021. Die Antwort fand die Satzung von
  2011 und ihre Aufhebung am 29.04.2013 und hatte recht. Seitdem ist für
  jeden Fall der ganze Bestand ab 2006 geprüft.
- **Zu streng:** Zwei Dokument-Fälle lassen jetzt jeden richtigen Fundort
  gelten (Geschäftsordnung: beide Beschlüsse von 2026; Wärmeplan: Vorlage,
  Ratsbeschluss oder Ausschussberatung). Die erste Sitzung des neuen Rats
  verlangt nicht mehr das Datum. Der Zwischenbericht zur Flugplatzbäke ist in
  „es gibt ihn“ und „was drinsteht“ geteilt. Bei der Tagesordnung vom 21.12.
  trägt nur noch der Kernfakt Gewicht 3 — welche Punkte eine Antwort
  herausgreift, ist Ermessen. Bei der Bettensteuer gilt außerdem die
  Einführung 2011 wie 2012 (die Satzung wurde 2012 aufgehoben und neu beschlossen); der
  Richter hatte eine richtige Antwort an der Jahreszahl scheitern lassen.

Kosten des Tages: 678 Modellaufrufe für 316 Antworten, 0,70 $ (0,22 ct je
Antwort); der Richter lief über das Abo.

### Erweiterung auf 88 Fälle (21.12.2026)

36 Fälle sind dazugekommen, die ersten 52 stehen unverändert in der Datei.
Themen wieder aus dem, was in der Stadt Gesprächsstoff ist; belegt ist jeder
Fakt aus den Ratsdaten oder den Pressemitteilungen der Stadt.

| Art | vorher | jetzt |
|---|---:|---:|
| `stand` | 12 | 16 |
| `pruefen` | 10 | 16 |
| `folge` | 8 | 15 |
| `geld` | 7 | 11 |
| `liste` | 3 | 6 |
| `wer` | 2 | 5 |
| `sitzung` | 3 | 5 |
| `dokument` | 3 | 5 |
| `verfahren` | 1 | 5 |
| `fehlanzeige` | 3 | 4 |

31 der 88 liegen im Holdout (15 der neuen). Median weiter acht Wörter, 13
Fragen nennen ein Jahr, 56 sind Punktfragen.

Zwei Schwerpunkte, die vorher dünn waren:

- **Der neue Rat und das Neueste.** Wer ist Oberbürgermeister, wer vertritt
  ihn, wie sind die Sitze verteilt, was bekommen Ratsmitglieder; dazu Sachen,
  die im Dezember 2026 erst auf der Tagesordnung stehen (Parkgebühren,
  Schwimmbahnen, Haushaltsentwurf 2027, Antrag auf Baustopp am Stadion). Für
  sie gibt es noch kein Protokoll; die Antwort steht in der Vorlage, ihrer
  Anlage oder einer Pressemitteilung.
- **Alte Vorgänge und Alltag.** Bahn-Klage 2019, Katzenverordnung 2011,
  Böllerverbot, Trinkbrunnen, Sperrmüll, Bürgerbegehren, beratende Mitglieder.

**Grundlinie**, dev-Stand vom 21.12.2026, lokal, Richter Gemini Neon über das
Abo, zwei Läufe (`nutzer88-basis-1` / `-2`; vier nach dem Lesen korrigierte
Fälle aus `nutzer88-korr-1` / `-2` eingesetzt):

| Teil | Fälle | bestanden | Abdeckung | Verstöße | Kontext-Recall |
|---|---:|---:|---:|---:|---:|
| alle | 88 | **52 / 49** | 53 % / 51 % | 5 / 4 | 71/146 · 73/146 |
| die ersten 52 | 52 | 34 / 30 | 56 % / 51 % | 3 / 3 | 44/81 · 45/81 |
| die neuen 36 | 36 | 18 / 19 | 49 % / 50 % | 2 / 1 | 27/65 · 28/65 |
| Optimierung | 57 | 40 / 37 (68 %) | 61 % / 57 % | 1 / 1 | |
| Holdout | 31 | 12 / 12 (39 %) | 38 % / 38 % | 4 / 3 | |

Je Art, beide Läufe zusammen:

| Art | bestanden |
|---|---:|
| `fehlanzeige` | 8/8 |
| `verfahren` | 10/10 |
| `wer` | 8/10 |
| `pruefen` | 24/32 (75 %) |
| `stand` | 21/32 (66 %) |
| `dokument` | 5/10 |
| `folge` | 12/30 (40 %) |
| `geld` | 8/22 (36 %) |
| `sitzung` | 3/10 |
| `liste` | 2/12 |

Verfehlte Fakten im Optimierungsteil nach Ursache (beide Läufe): 53 hat die
Suche nicht gefunden, 45 standen im Prompt und fehlen in der Antwort, 11
lagen hinter dem Schnitt, 11 sind halb getroffen, 11 haben kein Material. In
den neuen Fällen überwiegt die Suche noch deutlicher (33 nicht gefunden, 11
weggelassen). Welche Belege der neuen Fälle im Prompt ankommen, je Lauf:
Beschlüsse 12 von 17, Vorlagen 13 von 23, Pressemitteilungen 3 von 18,
Tagesordnungspunkte 0 von 7.

**Was die neuen Durchfaller zeigen** (von Hand gelesen, nur Optimierung;
sieben fallen in beiden Läufen durch, einer wackelt):

- **Was erst auf der Tagesordnung steht, kommt nicht an.** Zu den
  Parkgebühren nennt die Antwort ein altes Haushaltskonzept und den Termin im
  Rat, aber weder die neuen Sätze noch den Grund; die Vorlage dazu ist nicht
  im Prompt. Zum Vereinsschwimmen: „keinen Beschluss gefunden“. Zum
  Verkehrsausschuss im Dezember kommen Rauhehorst, Sitzungstermine und
  beratende Mitglieder, nicht Parkgebühren, Sozialticket und Park+Ride. Von
  fünf Anträgen der Gruppe Zukunft Oldenburg findet die Antwort einen.
- **Die Pressemitteilung fehlt.** Die Entschädigung der Ratsmitglieder: „wie
  hoch die einzelnen Zahlungen sind, habe ich nicht gefunden“ — die Beträge
  stehen in der Mitteilung und in der Änderungssatzung, die an der Vorlage
  hängt. Klinikum im Haushalt 2027: „keine eigene Klinikum-Zahl gefunden“,
  stattdessen Kreditrahmen und Bürgschaft. Die Sitzverteilung kommt in einem
  Lauf nur aus dem Wahlergebnis, mit einem Satz zu Übersetzungskosten von
  2020, der nicht zur Frage gehört.
- **Im Prompt und doch zu vage.** Sperrmüll: Die Vorlage war im Prompt; die
  Antwort sagt, es würden „verschiedene Modellvarianten getestet“ und es sei
  offen, was folgt. Der für 2027 geplante Versuch mit mehr Fahrzeugen und
  Personal und die Zunahme um 37 % fehlen.

**Korrigiert nach dem Lesen** (vier Fälle, danach zweimal nachgemessen):

- Sitzverteilung: Der Kernfakt verlangte auch die SPD als zweitstärkste
  Kraft; gefragt ist, wer die meisten Sitze hat. Die SPD steht jetzt beim
  zweiten Fakt.
- Antrag auf Baustopp am Stadion: Der Punkt steht am 21.12. im Ausschuss für
  Allgemeine Angelegenheiten und im Rat; der Fakt nannte nur den Rat, der
  Richter ließ daran eine richtige Antwort scheitern. Das Gremium ist nicht
  mehr verlangt.
- Entschädigung: Der Ratsbeschluss nennt keinen Betrag; als Material steht
  jetzt die Vorlage mit der Änderungssatzung. Verkehrsausschuss: Material für
  den dritten Fakt ergänzt.

**Messfalle: zwei Läufe teilen sich die Frage-Analyse.** `analyse_query`
merkt sich sein Ergebnis je Serverprozess. Laufen zwei Läufe gegen denselben
Server, rechnet nur der erste die Analyse (88 Aufrufe im ersten Lauf, keiner
im zweiten). Das Paar streut deshalb nur in Nachrecherche und Antwort. Zwischen
zwei Paaren mit frischem Server streut auch die Routenwahl: Bei den ersten 52
Fällen fehlen gegenüber dem Vormittag acht Belege in beiden Läufen, zwei sind
dazugekommen — ohne Änderung am Code der Suche. Bestanden hatten sie 33 / 34,
jetzt 34 / 30.

Behoben am selben Tag: Der Messstand startet seinen Server mit
`COUNCIL_QA_CACHE=0` und startet einen Server neu, den er nicht selbst
gestartet hat. Jeder Lauf rechnet seine eigene Analyse, auch wenn zwei Läufe
gleichzeitig gegen denselben Server gehen (Probe mit vier Fällen: vier
Analyse-Aufrufe im ersten wie im zweiten Lauf, vorher vier und null). Paare
von vor dem 21.12. streuen deshalb zu wenig; mit vier Fällen Streuung auf 52
ist zu rechnen.

Kosten: 458 Modellaufrufe für 184 Antworten, 0,57 $ (0,31 ct je Antwort); der
Richter lief über das Abo.

### Holdout gegengelesen, Erweiterung auf 128 Fälle (21.12.2026)

**Der Holdout war nur vom Verfasser geprüft.** Zwei unabhängige Sitzungen
(Gemini Neon über das Abo, je eine Hälfte der 31 Fälle) haben jeden Fall am
Bestand zu widerlegen versucht, ohne eine Antwort des Systems zu sehen: 56
Befunde, davon 46 in Ordnung, fünf zu streng, vier falsch, einer
missverständlich. Jeder Einwand ist an der Quelle nachgelesen; sieben Fälle
sind berichtigt:

- zwei Kernfakten ließen nur eine von zwei richtigen Angaben gelten
  (`haushalt-2026-folge-defizit`, `bahn-klage-2019`);
- ein vorläufiges statt des amtlichen Ergebnisses
  (`buergerentscheid-folge-beteiligung`);
- eine städtische Verordnung, die ein Bundesgesetz inzwischen überholt hat
  (`lachgas-verbot`);
- ein Antrag, der überwiesen und nicht vertagt wurde (`rat-september-2026`);
- eine Aufzählung, die zu wenige Punkte der Tagesordnung zuließ
  (`sozialausschuss-juni-2026`);
- eine Punktfrage ohne Markierung (`grundsteuer-c-baugrundstuecke`).

Der Holdout der ersten 88 besteht danach 17 / 16 von 31 statt 12 / 12. Wer
ältere Holdout-Zahlen daneben legt, vergleicht zwei verschiedene Sätze.

**40 neue Fälle nach Mustern echter Fragen.** Die Muster stammen aus der
Auswertung oben („Wie echte Nutzer fragen“); kein Wortlaut einer echten Frage
steht im Satz.

| Muster | Fälle | Inhalt |
|---|---:|---|
| Widerspruch im Gespräch | 10 | Die Nachfrage widerspricht der ersten Antwort: viermal irrt der Nutzer, viermal hat er recht (die erste Antwort im Verlauf ist veraltet oder falsch), zweimal lenkt er um |
| Haushalt in der Tiefe | 9 | Personalkosten, Zuschuss an die VWG, Vergnügungssteuer, Stellenplan, Tiefgarage am Stadtmuseum, Kürzungen bei Kultur, Kredite, Zinsen bis 2030, Gewerbesteuer vor fünf Jahren |
| Grenzfälle | 9 | drei Fragen außerhalb der Ratsdaten (Polizeistreifen, Öffnungszeiten, Packstationen), drei zu Personen und Ämtern im neuen Rat, drei Kürzel (VA, AAA, HSK) |
| Schreibweise | 12 | bestehende Fälle so getippt wie echte Fragen: klein, nur Stichworte, Tippfehler, ohne Satzzeichen. Fakten und Holdout-Seite wie die Quelle |

| Art | vorher | jetzt |
|---|---:|---:|
| `folge` | 15 | 27 |
| `pruefen` | 16 | 21 |
| `stand` | 16 | 18 |
| `geld` | 11 | 18 |
| `verfahren` | 5 | 10 |
| `wer` | 5 | 9 |
| `fehlanzeige` | 4 | 8 |
| `liste` | 6 | 6 |
| `dokument` | 5 | 6 |
| `sitzung` | 5 | 5 |

43 der 128 liegen im Holdout (12 der neuen). Median weiter acht Wörter, 20
Fragen nennen ein Jahr, 75 sind Punktfragen.

**Wie die Fälle entstanden.** Je Muster hat ein Modell-Arbeiter (Gemini Neon
über das Abo, nur öffentliche Ratsdaten) die Fälle am lokalen Abzug entworfen.
Ein Prüfskript nimmt einen Entwurf nur an, wenn die Form stimmt, jedes Zitat
wörtlich in seiner Quelle steht, jede Zahl aus einer Abfrage genau einmal
herauskommt und jeder Beleg auflöst. Danach hat ein zweiter Arbeiter, der den
ersten nicht kennt, jeden Fall zu widerlegen versucht:

| Muster | in Ordnung | geändert |
|---|---:|---:|
| Widerspruch | 8 | 2 |
| Haushalt | 5 | 5 |
| Grenzfälle | 8 | 1 |

Jeder Einwand ist vor der Übernahme an der Quelle nachgelesen. Beim Haushalt
fand die Gegenprüfung am meisten: durchgeleitete Fördermittel als Zahlung der
VWG an die Stadt gelesen; eine Änderungsliste übersehen, die den Ansatz für
die Tiefgarage kürzt; „keine Kürzungen bei Kultur“ zu pauschal, einzelne
bleiben trotz Schutzschirm; ein bereinigter Ist-Wert der Gewerbesteuer
verworfen; eine Frage ohne Jahr ließ nur den Entwurf 2027 gelten. Ein
Haushaltsfall entfiel als Dublette eines Widerspruch-Falls.

Nicht im Satz: Fragen mit relativer Zeit („letzte Woche“, „nächste
Sitzung“), weil sie mit dem Abzug veralten; Fragen nach einer
Vorlagennummer; Zusammenfassen und Einfacher-Erklären, weil der Richter dafür
nicht gebaut ist.

**Grundlinie**, dev-Stand vom 21.12.2026 mit eigenem Analyse-Lauf je Lauf
(#2273), lokal, Richter Gemini Neon über das Abo, zwei Läufe
(`nutzer3-basis-1` / `-2` über 119 Fälle, `nutzer3-grenz-1` / `-2` über die
neun Grenzfälle; drei nach dem Lesen berichtigte Fälle aus `nutzer3-korr-*`
und `nutzer3-korr2-*` eingesetzt):

| Teil | Fälle | bestanden | Abdeckung | Verstöße | Kontext-Recall |
|---|---:|---:|---:|---:|---:|
| alle | 128 | **82 / 78** | 55 % / 53 % | 5 / 5 | 114/232 · 119/232 |
| die ersten 88 | 88 | 55 / 51 | 55 % / 51 % | 5 / 5 | 75/148 · 79/148 |
| Widerspruch | 10 | 9 / 10 | 66 % / 72 % | 0 / 0 | 19/24 · 19/24 |
| Haushalt | 9 | 2 / 2 | 31 % / 31 % | 0 / 0 | 10/24 · 10/24 |
| Grenzfälle | 9 | 5 / 5 | 47 % / 47 % | 0 / 0 | 2/18 · 3/18 |
| Schreibweise | 12 | 11 / 10 | 73 % / 70 % | 0 / 0 | 8/18 · 8/18 |
| Optimierung | 85 | 58 / 56 (67 %) | 58 % / 56 % | 3 / 1 | |
| Holdout | 43 | 24 / 22 (53 %) | 50 % / 47 % | 2 / 4 | |

Die ersten 88 gegen die Grundlinie vom Mittag (52 / 49): Der Holdout steigt
durch die Berichtigungen von 12 / 12 auf 17 / 16, der Optimierungsteil liegt
mit 38 / 35 von 57 nach 40 / 37 in der Streuung.

Je Art, beide Läufe zusammen:

| Art | bestanden |
|---|---:|
| `fehlanzeige` | 16/16 |
| `verfahren` | 15/20 (75 %) |
| `pruefen` | 30/42 (71 %) |
| `stand` | 24/36 (67 %) |
| `wer` | 12/18 (67 %) |
| `folge` | 34/54 (63 %) |
| `dokument` | 6/12 |
| `geld` | 15/36 (42 %) |
| `liste` | 5/12 |
| `sitzung` | 3/10 |

Verfehlte Fakten der neuen Fälle im Optimierungsteil (beide Läufe): 32 nicht
gefunden, 15 halb getroffen, 11 weggelassen, fünf hinter dem Schnitt, zwei
ohne Material. Belege der neuen Fälle im Prompt, je Lauf: Beschlüsse 15 von
24, Vorlagen 17 bis 18 von 40, Pressemitteilungen 7 von 18.

**Was die neuen Fälle zeigen** (Durchfaller von Hand gelesen, nur
Optimierung):

- **Widerspruch hält.** 19 von 20. Das System bleibt bei einer richtigen
  Antwort, wenn der Nutzer irrt, und berichtigt eine veraltete, wenn er recht
  hat. Der eine Durchfaller weist den Einwand zurück, lässt aber die
  Verlängerung des Sanierungsgebiets bis 2033 weg.
- **Schreibweise kostet nichts.** Die zwölf getippten Fassungen bestehen
  11 / 10, ihre zwölf Quellen 10 / 8. Stichworte, Kleinschreibung und
  Tippfehler ändern das Ergebnis nicht messbar.
- **Der Haushalt in der Tiefe kommt nicht an** (4 von 18). Zu den
  Personalkosten: „Eine verlässliche Gesamtsumme habe ich nicht gefunden“,
  genannt werden Stellenzahlen; die Summe steht im Vorbericht und im
  Ergebnishaushalt. Zum Zuschuss an die VWG kommt der Ansatz 2025 aus dem
  Jahresabschluss, nicht der Plan 2026 oder der Entwurf 2027. Zu den Zinsen
  bis 2030: „nicht gefunden“. Zu den Kürzungen bei Kultur antwortet ein Lauf
  „Ja“ und belegt das mit einem Protokoll aus der Haushaltsberatung des
  Vorjahres; die Pressemitteilung zum Schutzschirm ist nicht im Prompt.
- **Wer sitzt wo im neuen Rat.** Die Ausschüsse einer Ratsfrau: „nicht
  gefunden“. Die Besetzung steht in den Anlagen der Besetzungsvorlagen und
  im Protokoll der konstituierenden Sitzung; im Prompt war keiner der vier
  Belege.
- **Kürzel.** HSK wird aufgelöst. Zum VA findet die Antwort
  einzelne Beschlüsse über Zuständigkeiten, aber weder die Geschäftsordnung
  noch die Aufgabe des Ausschusses („Dazu habe ich nur wenig gefunden“).
- **Außerhalb der Ratsdaten** sagt das System in allen sechs Antworten, dass
  es nichts gefunden hat, und erfindet nichts.

**Korrigiert nach dem Lesen** (zwei Kernfakten, danach zweimal nachgemessen):

- HSK: Der Kernfakt verlangte den gesetzlichen Anlass; gefragt ist, was das
  Kürzel heißt. Es genügt, wozu das Konzept dient; der Fall ist Punktfrage.
- Katzenverordnung (Quelle und getippte Fassung): Das Jahr 2011 ist nicht
  mehr verlangt; eine Antwort mit Beschluss und Beleg, aber ohne Jahr, fiel
  daran durch.

Kosten: 788 Modellaufrufe für 264 Antworten, 0,95 $ (0,36 ct je Antwort; die
Analyse rechnet jetzt jeder Lauf selbst). Richter, Entwürfe und
Gegenprüfungen liefen über das Abo.

## Stellen in Anlagen finden (21.12.2026)

Frage dahinter: Findet „Frag den Rat“ in einem Gutachten die Stelle, an der
die Antwort steht — etwa in den Gutachten zum Stadion? Gemessen an den 165
Anlagen der Stadion-Vorlagen (130 ohne Dubletten, 8,2 Mio. Zeichen) mit 20
Fragen, deren Antwort tief in einer Anlage steht
(`eval/cases_anlagen_stellen.json`). Jeder Fall nennt die Formulierung, die
den Fakt trägt; eine gefundene Stelle zählt, wenn sie sie enthält. Wo dieselbe
Zahl auch in Bürgerbriefen oder im Plan des alten Stadions steht, zählt nur
die Stelle aus dem richtigen Dokument (`dok`).

### Was heute im Index steht

- Von jeder Anlage werden die ersten acht Abschnitte eingebettet, rund 8.700
  Zeichen. Das sind **21 % des Anlagentexts**; vom Schallgutachten zum
  Bebauungsplan 831 (651.000 Zeichen) 1,3 %: Deckblatt und Inhaltsverzeichnis.
- **Das Modell liest nur 128 Token**, etwa 500 Zeichen. Unsere Abschnitte sind
  1.100 Zeichen lang, bei Anlagen beginnen sie mit Titel und Vorlage (im
  Median 37 Token). In den Vektor gehen 41 % des Abschnitts ein, bei
  Pressemitteilungen 50 %. Gemessen: Der Vektor der ersten 500 Zeichen ist
  derselbe wie der von 3.000 Zeichen (Kosinus 1,0).
- In den Prompt kommt je gefundener Anlage ihr bester dieser acht Abschnitte
  (`search_anlagen`, `_anlagen_block`) — nie eine Stelle von weiter hinten.

Von den 20 Goldstellen stehen 4 überhaupt im heutigen Index, eine davon in
dem Teil, den das Modell liest.

### Probe-Index

`python eval/anlagen_stellen.py bau` baut für die Stadion-Anlagen einen
zweiten Index unter `data/eval_gold/` (kein Produktionscode):

- **ganzer Text**, an den Kapiteln geteilt, in Stellen von rund 900 Zeichen
  mit Kapitel und Seite (10.160 Stellen); Kopf- und Fußzeilen fallen weg, das
  Inhaltsverzeichnis wird zur Gliederung des Dokuments;
- **Vektoren auf die Lesebreite des Modells zugeschnitten**: je Stelle rund
  drei Fenster von 380 Zeichen mit kurzem Vorspann „Gutachten › Kapitel“
  (31.125 Fenster, 48 MB);
- **Volltextsuche** (FTS5) über dieselben Stellen;
- **zweistufig**: erst fünf Dokumente, dann Stellen nur in ihnen; die
  Bürgerbriefe und ihre Abwägung (ein Viertel des Texts) nur, wenn die Frage
  nach Einwendungen fragt.

### Ergebnis

`python eval/anlagen_stellen.py miss -v`, 20 Fragen, Zahl der Fragen mit der
Goldstelle unter den ersten k:

| | @1 | @3 | @5 | @10 |
|---|---:|---:|---:|---:|
| heute: richtige Anlage gefunden (bis zu sechs) | 5 | 7 | 7 | 7 |
| heute: Stelle im Prompt | 1 | 1 | 1 | 1 |
| heute: Stichwort-Fenster im ganzen Text der gefundenen Anlage | 0 | 0 | 0 | 0 |
| heutige Abschnitte, nur unter den Stadion-Anlagen gesucht | 0 | 1 | 1 | 1 |
| Probe: nur Vektor | 3 | 3 | 6 | 7 |
| Probe: nur Volltext | 2 | 3 | 4 | 5 |
| Probe: Vektor + Volltext | 2 | 3 | 4 | 10 |
| Probe: Vektor + Volltext, neu gereiht | 5 | 5 | 7 | 11 |
| Probe, Stufe 1: richtiges Dokument | 14 | 16 | 18 | 18 |
| Probe, zweistufig: neu gereiht | 6 | 7 | 8 | 14 |
| **Probe, zweistufig: Suche + Reihung** | 5 | 9 | **10** | 12 |

- **Heute** kommt die Stelle bei einer von 20 Fragen in den Prompt, von Hand
  gelesen bei zwei (ein Zwischenbericht nennt die 15.000 Zuschauer ebenfalls).
  Bei acht Fragen liefert die Anlagensuche gar keine Anlage.
- **Die vierte Zeile ist die Gegenprobe:** dieselben 130 Dokumente, aber die
  heutigen Abschnitte — eine von 20. Der Unterschied liegt am Index, nicht am
  kleineren Heuhaufen.
- **Probe:** das richtige Dokument bei 18 von 20 unter den ersten fünf, die
  Stelle bei 10 von 20, von Hand gelesen bei 13: Drei Antworten stehen an
  einer anderen Stelle als im Gold (die 15.000 Zuschauer bei den
  Emissionsdaten, die 900 Parkplätze im Schallgutachten, der Grund für das
  Marschwegstadion in der Begründung des Plans).
- **Ein Vektor je Anlage reicht nicht.** Allein über die Dokumentkarte (Titel,
  Vorlage, Gliederung) liegt das richtige Dokument nur bei 5 von 20 unter den
  ersten fünf. Gefunden wird es über seine Stellen: Karte + Volltext 16,
  mit den Stellen-Vektoren 18.
- **Der Reranker allein verliert Tabellen.** Er zieht Fließtext vor, der die
  Frage wiederholt; zusammen mit dem Rang aus der Suche ist das Ergebnis
  stabiler.

### Was noch nicht geht

- **Tabellen und Folien.** „▪Veranstaltungsanzahl: 19 Events p.a.“ und
  Zahlenreihen ohne Wörter passen zu keiner Frage; einmal kam stattdessen
  dieselbe Zeile aus einem anderen Szenario („2 Events p.a.“) — eine
  richtig aussehende, falsche Stelle.
- **Umgangssprache gegen Fachwort.** „Ausnahmsweise lauter als sonst erlaubt“
  findet „seltene Ereignisse“ nicht, „zuschießen“ nicht den „Zuschussbedarf“.
- **Fremde Vorgänge.** Zur Bodenbelastung kam die Begründung zum Plan des
  alten VfB-Stadions von 2006. Stufe 1 braucht den Vorgang als Filter.
- **20 Fragen sind wenig.** Zwischen zwei Bauständen des Index (andere
  Kapitelgrenzen) wechselten zwei bis drei Fragen die Seite.

### Was es für den ganzen Bestand heißt

Ohne Dubletten sind es 247 Mio. Zeichen. In dieser Bauform wären das rund
940.000 Fenster, 1,4 GB Vektoren und auf dem Notebook etwa 13 Stunden
Einbetten (gemessen: rund 20 Fenster je Sekunde). Stufe 1 kommt mit Karten und
Volltext aus (18 von 20 unter den ersten acht Dokumenten); die Vektoren der
Stellen müssten dann nur für die gewählten Dokumente geladen werden statt als
eine Matrix im Speicher.

## Stellen-Index für den ganzen Bestand (21.12.2026)

Gebaut nach der Probe oben: `council/attachment_passages.py` über alle
Anlagen, hinter dem Schalter `anlagen-stellen` nur in der Gründlichen
Recherche (#2270 Gold, #2275 Index, #2277 Einhängen). Lokal gebaut, auf
keinem Server.

### Bestand und Bau

- 11.830 verschiedene Texte (Dubletten über den Text-Hash einmal), 303.104
  Stellen zu rund 900 Zeichen mit Seite und Kapitel, 13.045 Kartenfenster.
  179 Dokumente mit Stellungnahmen und Abwägung (20.970 Stellen) kommen nur,
  wenn die Frage nach Einwendungen fragt.
- Text, Volltext und Karten: rund 25 Minuten, die Datenbank wächst um rund
  500 MB. Die Stellen-Vektoren (924.267 Fenster, int8) brauchten zusätzlich
  rund 6 Stunden auf dem ausgelasteten Notebook.

### Gold

51 Fragen (`eval/cases_anlagen_stellen.json`): die 20 Stadion-Fragen und 31
aus 22 weiteren Vorgängen — 14 Gutachten, 8 Berichte, 4 Satzungen,
4 Tabellen, eine Abwägung (Feld `art`). Jede Formulierung gegen den Text
geprüft; keine Frage aus Einwendungen einzelner Bürger.

### Stellen-Recall

`python eval/anlagen_stellen.py miss-alle --varianten heute,ohne,mit`, Zahl
der Fragen mit der Goldstelle unter den ersten k, ruhiger Rechner:

| | @1 | @3 | @5 | @10 | MRR | s/Frage | Zeichen |
|---|---:|---:|---:|---:|---:|---:|---:|
| heute: Stelle im Prompt (6 Anlagen) | 0 | 0 | 0 | 0 | 0,00 | 0,7 | 2.214 |
| Index: richtiges Dokument | 16 | 30 | 39 | 45 | 0,49 | | |
| **Index: Stelle (ohne Stellen-Vektoren)** | 15 | 24 | **26** | 30 | 0,38 | 3,1 | 7.279 |
| Index: Stelle (mit Stellen-Vektoren) | 14 | 23 | 25 | 30 | 0,36 | 5,2 | 7.252 |

- **Die Stellen-Vektoren bringen nichts.** Volltext (Frage und die Begriffe
  der Recherche) und Cross-Encoder finden dieselben Stellen; die Vektoren
  kosten Stunden Einbetten, rund 360 MB und rund 1,5 GB Arbeitsspeicher, und
  die Suche dauert 5 statt 3 bis 4 Sekunden. Sie sind deshalb aus
  (`use_vectors=False`); gebaut werden sie nur noch zum Messen.
- **Die Begriffe der Recherche tragen.** Ohne sie (nur die Frage im
  Volltext) Stelle @5 15 statt 21 (Zwischenstand vor dem Umbau der
  zweiten Stufe).
- **Je Art @5 (Stelle):** Berichte 6/8, Satzungen 3/4, Tabellen 2/4,
  Gutachten 6/14, Stadion 9/20, Abwägung 0/1. Gutachten sind am schwersten:
  viele Seiten, dieselben Wörter auf jeder.
- **Boden für fremde Stellen:** `MIN_RELEVANCE = −1,0`. Alle 42 Goldtreffer
  liegen darüber (niedrigster −0,58); von den Stellen zu 179 Eval-Fragen, die
  nichts mit Anlagen zu tun haben, fallen 18 % weg. −0,5 hätte 40 % entfernt,
  aber einen Goldtreffer.

### Fehlauslösung

Dieselben 179 fremden Fragen (`cases_qa`, `cases_qa_routing`,
`cases_fakten_rat`, `cases_deep_gold`): Der heutige Kanal gibt schon 156 von
ihnen Anlagen mit (rund 4.100 Zeichen je Frage), der Index 170 (rund 5.800).
Der Kanal läuft in der Gründlichen Recherche immer; mehr Kontext bei
fremden Fragen ist der Preis.

### Antworten

`python scripts/eval_anlagen_antworten.py --label alle-1`: je Frage ein Lauf
der Gründlichen Recherche (ohne Nachfassen), daraus zwei Berichte aus
demselben Material, die sich nur im Anlagenblock unterscheiden. Richter über
das Abo (agy, Opus 5.5): steht der Goldfakt im Bericht?

| 51 Fragen | vorher | nachher |
|---|---:|---:|
| Fakt im Bericht | 3 | **27** |
| teilweise | 13 | 12 |
| fehlt | 32 | 12 |
| falsch | 3 | 0 |
| Goldstelle im Prompt | 0 | 29 |
| Goldstelle mit [A] zitiert | 0 | 23 |
| Anlagen-Zeichen im Prompt | 2.147 | 7.144 |
| Bericht, Zeichen | 3.101 | 2.997 |

Von Hand gelesen:

- **Zwei Gold-Fehler.** Zur Armutsschwelle nannte der Bericht 1.145 € aus dem
  Armutsbericht 2024 statt der 1.109 € aus dem Sozialbericht 2022, zum
  Schramperweg 583 Kfz am Tag aus dem Verkehrsgutachten 2024 statt der 608
  aus dem von 2022. Beides richtig und neuer; das Gold nimmt jetzt beide.
- **Ein Rückschritt ist Richter-Rauschen:** Beim Marschwegstadion steht
  derselbe Fakt im Bericht, einmal „ja“, einmal „teilweise“.
- **Ein echter Rückschritt:** Zur CO₂-Frage aus dem Klimaschutzkonzept 2011
  hatte der alte Kanal zufällig die Stelle mit dem Rückgang je Kopf, der
  Index nicht.
- Die erste Hälfte des Laufs lief ohne den Boden; er nimmt keine Goldstelle
  weg (siehe oben).

### Nachfassen mit Anlagen-Werkzeugen

Drei Werkzeuge (in Anlagen suchen, Gliederung lesen, in einer Anlage
suchen), nur mit gebautem Index. Probe an drei Fragen, deren Fakt nachher
noch fehlte: Der erste Lauf fand einen Fehler (jedes Werkzeug scheiterte an
`_add`); danach nutzte das Modell sie bei zwei von drei Fragen und holte drei
bis fünf Stellen dazu — die Goldstelle bei keiner.

### Was es heißt

- Für die Gründliche Recherche: deutlich besser, 3 bis 4 Sekunden mehr je
  Frage, 500 MB mehr Datenbank, kein nennenswerter Arbeitsspeicher über die
  Modelle hinaus, die der Kanal heute schon lädt.
- Offen und Tims Entscheidung: Bau auf dev und Prod (dann als Schritt im
  Wochenlauf), der Schalter auf Prod, und ob die schnelle Frage den Index
  bekommt — dort zählen die 3 bis 4 Sekunden mehr.

### Nachschärfung (21.12.2026 abends)

Diagnose der 21 Fehlschläge @10: Bei 9 wählt Stufe 1 das Dokument nicht, bei
12 ist es gewählt — aber bei 9 davon kommt die Goldstelle **gar nicht in den
60er-Pool**, den der Cross-Encoder liest (BM25 findet sie nicht; nur 3 sind
im Pool und werden zu tief gereiht). Drei Gegenmittel gemessen:

| Stelle, 51 Fragen | @1 | @3 | @5 | @10 | MRR |
|---|---:|---:|---:|---:|---:|
| Stand #2280 | 15 | 24 | 26 | 30 | 0,38 |
| + Fachwörter in den Begriffen (zurückgenommen) | 17 | 24 | 28 | 33 | 0,43 |
| statt dessen Pool-Quote je Dokument | 12 | 21 | 25 | 28 | |
| Fachwörter, 2. Fassung („zusätzlich“, 5–10 Begriffe) | 16 | 24 | 27 | 31 | 0,41 |

- **Fachwörter (mit #2284 übernommen, danach zurückgenommen):** Die
  Facetten-Zerlegung (`deep_decomposition`) sollte die Fachwörter ergänzen,
  mit denen ein Gutachten Alltagssprache ausdrückt. Unter den ersten fünf
  gewinnt das 6 Fälle und verliert 4. **Der Gewinn ist nicht belegt:** Zwei
  Beispiele im Prompt („ausnahmsweise lauter“ → „seltene Ereignisse“,
  „zuschießen“ → „Zuschussbedarf“) waren aus dem Gold abgeschrieben, und genau
  diese zwei Fälle zählen unter den sechs — ohne sie steht es 4 zu 4. Dazu
  wirkte die Regel ohne Schalter auf alle Kanäle der Gründlichen Recherche;
  geprüft war dort nur die Zahl der Treffer an 12 Deep-Gold-Fragen
  (Kandidaten 315 → 312, Anlagen des heutigen Kanals 31 → 27), nicht ihr
  Inhalt. Wer es wieder versucht: Beispiele, die in keinem Gold-Satz stehen,
  und an frischen Fragen messen. Die 2. Fassung („ergänze zusätzlich, ersetze
  nicht“, mehr Begriffe) war schlechter als die erste.
- **Pool-Quote je Dokument (verworfen):** Jedes gewählte Dokument stellt
  gleich viele BM25-Kandidaten. Schlechter — die Quote verdrängt gute
  globale Kandidaten durch schwache aus kleinen Dokumenten.
- **Tabellen-Köpfe (übernommen, ohne Recall-Effekt):** Zahlenlastige Stellen
  tragen jetzt die Tabellenüberschrift ihres Kapitels („Tabelle 2:
  Armutsschwellen 2021 … — 1.145 …“, 400 Stellen im Bestand, `VERSION 3`).
  Am Gold ändert das nichts (nur 2 Fehlschläge waren Tabellen ohne Kopf),
  aber ein zitiertes Zahlenblatt sagt im Bericht jetzt, wovon es handelt.

### Gegenprobe vor der Freigabe (22.12.2026)

**Frische Anlagen-Fragen.** 28 Fragen (`eval/cases_anlagen_frisch.json`) aus
zufällig gezogenen Dokumenten, die in keinem Fall oben vorkommen; geschrieben
und festgelegt, bevor eine Suche darüber lief. Nie zum Einstellen benutzen.
`miss-alle --frisch --varianten heute,ohne`:

| Stelle gefunden | @1 | @3 | @5 | @10 | MRR |
|---|---:|---:|---:|---:|---:|
| heute (im Prompt) | 0 | 0 | 0 | 0 | 0,00 |
| Index | 6 | 9 | **10 (36 %)** | 10 | 0,28 |
| zum Vergleich: die 51 Fragen oben | 15 | 24 | 26 (51 %) | 30 | 0,38 |

Der Gewinn hält, ist aber kleiner; die 51 % oben sind zu freundlich. „Heute 0“
ist zum Teil Bauweise: Die Stellen liegen absichtlich hinter den ersten neun.

**Normale Fragen.** `python scripts/eval_anlagen_antworten.py --satz nutzer`:
Leserfragen aus `cases_gold_nutzer.json` ohne Nachfragen, je zwei Berichte aus
demselben Material, Richter Opus 5.5 über das Abo. 75 von 101 Fragen, dann war
das Wochenkontingent des Richters leer. Der Satz ist für die schnelle Frage
gebaut: nur der Unterschied zählt, nicht die Höhe.

| 75 Fragen | heute | Index |
|---|---:|---:|
| bestanden | 56 | 59 |
| Abdeckung | 70,2 % | 74,1 % |
| Verstöße | 3 | 0 |
| Anlagen-Zeichen im Prompt | 2.380 | 5.157 |

- Unterschied der Abdeckung +3,9 Punkte, 95-%-Bereich −1,5 bis +9,8; fünf neu
  bestanden, zwei neu durchgefallen. Also **kein Zeichen für eine
  Verschlechterung, aber auch kein Beleg für eine Verbesserung**. Im Holdout
  (24 Fragen) beide 19 bestanden.
- **Ein systematischer Fehler: überholte Fassungen.** „Was bekommen die
  Ratsmitglieder an Geld?“ — der heutige Kanal fand die neue Satzung (26/0743,
  400 Euro), der Index füllte alle acht Plätze mit Fassungen von 2006 bis 2019.
  Er durchsucht den ganzen Bestand und kennt kein Alter; der Cross-Encoder
  reiht gleichlautende Paragrafen beliebig. Das trifft vor allem Satzungen,
  Gebühren und Haushaltspläne. Behoben, siehe unten.
- Der zweite Rückschritt (Abschlussbericht der Wärmeplanung) ist eine
  zurückhaltendere Formulierung: Der Bericht bejaht die Frage nicht mehr klar.

### Vorrang der neuesten Fassung (22.12.2026)

Der Bestand trägt von Satzungen, Tarifen und Jahresberichten jede Fassung seit
2006, fast wortgleich. `attachment_passages` erkennt Fassungen jetzt am
Vorlagentitel ohne Jahr und Verfahrenswörter oder am Namen der Satzung: Die
drei neuesten kommen zu den gewählten Dokumenten dazu (zusätzlich zum Pool),
und wo eine ältere und eine ähnlich lautende neuere Stelle beide zur Frage
passen, steht die neuere vorn. Nennt die Frage ein Jahr oder fragt nach früher,
bleibt alles wie vorher. Dazu liest die Suche jetzt die Nachbarn der acht
besten Stellen mit.

`eval/cases_anlagen_fassungen.json`: 20 Fragen ohne Jahr (Treffer nur aus der
geltenden Fassung), 4 mit Jahr. `python eval/anlagen_stellen.py miss-alle
--fassungen`:

| richtige Stelle | ohne Vorrang @5 | @8 | mit Vorrang @5 | @8 |
|---|---:|---:|---:|---:|
| 20 Fragen mit mehreren Fassungen | 9 | 11 | **16** | **17** |
| 4 Fragen mit Jahr | 4 | 4 | 4 | 4 |
| 51 Anlagen-Fragen | 26 | 29 | 28 | 30 |
| 28 frische Fragen | 10 | 10 | 10 | 11 |

- An den 20 Fragen ist die Regel eingestellt worden (erst sollte die Hälfte
  ungesehen bleiben; zwei Fehler — „Tage vorher“ galt als Frage nach früher,
  die neuen Fassungen verdrängten gute Stellen — zeigten sich aber dort). Die
  Zahl ist also freundlich. Auch die Forderung „ähnlich lautend“ kam aus einem
  Fehler an einer frischen Frage (ein Folgepapier verdrängte die Rahmenplanung
  Osternburg); die frischen Fragen sind seither nicht mehr ganz ungesehen.
- Abstand (0,6 bis 2,0) und Wortgleichheit (0 bis 0,5) ändern höchstens einen
  Treffer.
- Die Nachbarstellen ändern die Trefferquote kaum (@8 zusammen +2), holen aber
  Beträge, die im Absatz nach dem Suchwort stehen — so die 400 Euro der neuen
  Entschädigungssatzung.
- Offen: Fassungen unter ganz anderem Titel (Stadtarchiv: Sammelvorlage 25/0726
  gegen 26/0088) erkennt die Regel nicht.

### Antworten auf frische Fragen, mit Nachfassen (22.12.2026)

`python scripts/eval_anlagen_antworten.py --satz frisch --nachfassen`: der
ganze Produktweg mit Schalter und Nachfass-Schleife gegen dasselbe Material mit
dem heutigen Anlagen-Kanal. 24 der 28 frischen Fragen (dann war die
Kostengrenze erreicht, 0,33 $). Richter Gemini Neon (High) über das Abo; an 50
Berichten des Laufs vom 21.12. urteilt er 44-mal wie Opus 5.5, die sechs
Abweichungen gehen in beide Richtungen.

| 24 frische Fragen | heute | Index |
|---|---:|---:|
| Fakt im Bericht | 4 | **14** |
| teilweise | 1 | 4 |
| falsch | 2 | 0 |
| fehlt | 17 | 6 |
| Anlagen-Zeichen im Prompt | 1.663 | 8.968 |

- Zehn Fragen neu beantwortet, keine verloren. Der Unterschied ist damit
  belegt — für Fragen, deren Antwort tief in einer Anlage steht. Für normale
  Fragen gilt weiter die Gegenprobe oben: kein Schaden, kein belegter Gewinn.
- Das Nachfassen hängt bei 22 von 24 Fragen Stellen an (90 zusammen), die
  Goldstelle selbst nur bei zwei. Den Gewinn bringt die erste Suche.

### Bau und Laufzeit auf dev (22.12.2026)

- **Bau:** knapp 8 Minuten für 13.005 Anlagen (11.839 Texte, 303.311 Stellen);
  höchstens 1,85 GB im Bauprozess; `council.sqlite` wächst von 1,5 auf 2,0 GB.
- **Suche:** 8 bis 18 s je Frage (heutiger Kanal 1 bis 2 s), fast nur
  Cross-Encoder im gemeinsamen ML-Dienst (80 bis 100 Paare); der Volltext
  braucht 0,01 s. Der Dienst rechnet auch für die schnelle Frage: Sie kann in
  dieser Zeit warten müssen.
- **Speicher:** der suchende Prozess blieb bei 196 MB.
- **Eine ganze Recherche** (Entschädigung der Ratsmitglieder, mit Nachfassen):
  68 s, davon 13 s Stellensuche. Sie stützt sich jetzt auf die Satzung von
  2026, nannte den Monatsbetrag aber nicht: Der Absatz mit den 400 Euro kam
  bei vier Zerlegungen derselben Frage zweimal unter die ersten acht, beim
  heutigen Kanal keinmal.

## Agenten-Test: nachschlagen vor der Antwort (21.12.2026)

Die Frage vor dem Bau: Würde „Frag den Rat“ besser, wenn das Modell vor der
Antwort selbst nachsuchen und Dokumente ganz lesen darf — und liegt ein
Gewinn dann an der Schleife oder am größeren Modell? Drei Arme gegen den
heutigen Weg, auf den 85 Optimierungsfällen des Nutzersatzes (der Holdout
blieb unberührt).

### Aufbau

Die Messvariante `council/qa_agent.py` (damals nur mit `COUNCIL_QA_AGENT=1`;
seit dem 22.12.2026 Produktweg, siehe nächster Abschnitt) lässt
alles bis zum Prompt, wie es ist: dieselbe Analyse, dieselbe Suche, derselbe
Antwort-Prompt. Dazu kommen ein Absatz Regeln und 13 Werkzeuge. Reicht der
Kontext, antwortet das Modell sofort; sonst schlägt es nach (höchstens fünf
Modellaufrufe, acht Werkzeugaufrufe) und schreibt die Antwort selbst.

- Aus dem Nachfassen der Recherche: Beschlüsse, Wortbeiträge und
  Pressemitteilungen nachsuchen, eine Sitzung nachschlagen, einem Vorgang
  folgen, eine Aussprache lesen.
- Neu: einen Beschluss mit Vorlage ganz lesen, eine Anlage lesen, die
  Besetzung der Gremien.
- Vom MCP-Server: Haushaltssuche, Kennzahlen über Jahre, die Bestände des
  Haushalts Zeile für Zeile.

| Arm | Modell | Weg |
|---|---|---|
| heute | GPT-6 Luna | ein Zug |
| 1 | GPT-6.2 Sol | ein Zug |
| 2 | GPT-6 Luna | mit Nachschlagen |
| 3 | GPT-6.2 Sol | mit Nachschlagen |

Beide Modelle mit wenig Denkaufwand, Richter Gemini Neon über das Abo. Die
Grundlinie sind die beiden Läufe vom Nachmittag (`nutzer3-*`); der Code der
Antwort ist seitdem unverändert. Die Regeln wurden an sechs Fällen
eingestellt, die heute zweimal durchfallen (Pilot: Luna 0 von 6, Sol 2 von 6,
nach einer Fassung mit Hinweisen je Fragetyp Sol 4 von 6), und danach nicht
mehr geändert.

### Ergebnis

| Arm | bestanden | Abdeckung | Kernfakten | Belege im Kontext | Verstöße | je Antwort |
|---|---:|---:|---:|---:|---:|---:|
| heute (zwei Läufe) | 58 / 56 von 85 | 57 % | 70 % | 77 / 80 von 150 | 3 / 1 | 0,18 ct |
| 1: Sol, ein Zug | 61 von 85 | 62 % | 74 % | 87 | 1 | 4,2 ct |
| 2: Luna mit Nachschlagen (zwei Läufe) | 65 / 60 von 85 | 65 % | 76 % | 90 / 90 | 3 / 1 | 0,27 ct |
| 3: Sol mit Nachschlagen | 68 von 84 | 71 % | 83 % | 90 | 2 | 5,1 ct |

Arm 3 wurde bei 84 von 85 Fällen vom System beendet (Arbeitsspeicher knapp);
es fehlt `ponyreiten-kramermarkt-getippt`. Ohne die sechs Pilotfälle: heute
58 / 56 von 79, Arm 1 60, Arm 2 62 / 58, Arm 3 64 von 78.

Gepaart je Fall (`eval/gold_urteil.py vergleich`, Schwelle zwei
Standardfehler):

| Vergleich | Abdeckung | Kernfakten | Belege im Kontext | Urteil |
|---|---:|---:|---:|---|
| Arm 1 gegen heute | +5 Pp. (Schwelle 4) | +4 (5) | +5 (6) | annehmen, knapp |
| Arm 2 gegen heute | +8 (7) | +7 (8) | +8 (5) | annehmen |
| Arm 3 gegen heute | +15 (8) | +14 (9) | +8 (7) | annehmen |
| Arm 3 gegen Arm 1 | +10 (8) | +10 (9) | +3 (7) | verwerfen: Verstöße 1 → 2 |
| Arm 3 gegen Arm 2 | +7 (7) | +7 (7) | −1 (5) | annehmen, knapp |
| Arm 2 gegen Arm 1 | +3 (7) | +2 (9) | +3 (7) | verwerfen: Verstöße 1 → 2 |

Gegen Arm 1 greift die harte Regel zu den Verstößen: Der eine Lauf von Arm 1
hatte einen, die Agenten-Läufe hatten zwei im Mittel, und bei einem einzelnen
Basislauf gibt es keinen Spielraum. Gegen heute (drei und einer) steigen die
Verstöße nicht.

Je Art (bestanden von Antworten; bei zwei Läufen beide zusammen):

| Art | heute | Arm 1 | Arm 2 | Arm 3 |
|---|---:|---:|---:|---:|
| sitzung | 2 / 6 | 1 / 3 | 5 / 6 | 3 / 3 |
| stand | 18 / 28 | 10 / 14 | 20 / 28 | 13 / 14 |
| liste | 4 / 8 | 2 / 4 | 5 / 8 | 3 / 4 |
| geld | 9 / 22 | 5 / 11 | 10 / 22 | 6 / 11 |
| folge | 24 / 34 | 13 / 17 | 27 / 34 | 14 / 17 |
| wer | 10 / 14 | 5 / 7 | 11 / 14 | 6 / 7 |
| dokument | 5 / 8 | 3 / 4 | 6 / 8 | 3 / 4 |
| pruefen | 20 / 26 | 11 / 13 | 19 / 26 | 11 / 13 |
| verfahren | 12 / 14 | 6 / 7 | 12 / 14 | 6 / 7 |
| fehlanzeige | 10 / 10 | 5 / 5 | 10 / 10 | 3 / 4 |

Fälle, die heute in beiden Läufen durchfallen und im Arm bestehen: Arm 1
einer, Arm 2 acht und fünf, Arm 3 elf. Fälle, die heute in beiden Läufen
bestehen und im Arm durchfallen: einer, drei und sechs, zwei.

### Was die Arme tun

- **Luna schlägt öfter nach als Sol:** in 112 von 170 Antworten gegen 37 von
  84, im Mittel 1,6 gegen 1,4 Aufrufe. Sol entscheidet häufiger, dass der
  Kontext reicht.
- **Die Werkzeuge** (Arm 2 und 3 zusammen): Beschlüsse nachsuchen 105, einen
  Beschluss ganz lesen 50, Presse suchen 47 und lesen 29, einem Vorgang
  folgen 43, Haushaltssuche 30, Wortbeiträge 23, Sitzung 17, Haushaltsbestand
  16, Aussprache 14, Anlage 8, Gremien 3.
- **Belege im Kontext:** Das Nachschlagen bringt in Arm 2 164 → 180 Belege
  (zwei Läufe), in Arm 3 80 → 90.
- **Dauer:** nicht belastbar, der Rechner war ungleich ausgelastet. Je
  Antwort kommen im Mittel 1,3 (Luna) und 0,8 (Sol) Modellaufrufe dazu.

### Von Hand gelesen

Gewonnen wird dort, wo die erste Suche das Falsche oder zu wenig bringt: die
Tagesordnung einer Sitzung ohne Protokoll, die jüngste Pressemitteilung zum
Stand, die Gremien einer Ratsfrau, der Ansatz 2027 aus dem Vorbericht.

Die 16 Durchfaller von Arm 3:

- **Fünf zu Vorlagen ohne Beschluss** (Schulessen, Parkgebühren,
  Schwimmbahnen, Baustopp-Antrag, Anträge der Gruppe Zukunft): Die Antwort
  steht in Vorlagen für Sitzungen im Dezember. Kein Werkzeug sucht dort, und
  in drei Fällen sah das Modell gar nicht nach.
- **Fünf zum Haushalt in der Tiefe** (VWG-Zuschuss, Klinikum, Zinsen bis
  2030, Kürzungen bei der Kultur, Entschädigung der Ratsmitglieder): Die
  Zahl steht im Text einer Anlage, nicht in den Haushaltstabellen. Dafür
  bräuchte es die Stellensuche in Anlagen; der Index fehlt im lokalen Abzug.
- **Ein Verlust durch das Nachschlagen:** Zu den Zugausfällen fand der Agent
  die Huntebrücke und antwortete damit, wo das Gold eine Fehlanzeige
  verlangt. Bei Arm 2 verdrängte bei der Huntebrücke die Vorgeschichte die
  Resolution des Rats.
- **Der Rest** sind einzelne Lücken (wer gegen den Haushalt 2026 stimmte,
  die Aufgaben des Verwaltungsausschusses) und Wackler.

Mehrere Verluste von Arm 2 sind Rauschen: wortgleiche Antworten, einmal
bestanden und einmal nicht.

### Was es heißt

- **Beides hilft, und es addiert sich.** Das größere Modell allein bringt
  wenig (+5 Punkte Abdeckung, an der Schwelle), die Schleife mit dem kleinen
  Modell etwas mehr (+8), beides zusammen +15.
- **Die Schleife mit dem heutigen Modell kostet fast nichts** (0,27 statt
  0,18 ct) und liegt gleichauf mit Sol im heutigen Weg, das 23-mal so viel
  kostet.
- **Die Decke liegt nicht beim Modell.** Zehn der 16 Durchfaller von Arm 3
  scheitern an zwei fehlenden Werkzeugen: Suche in Vorlagen ohne Beschluss
  und Stellensuche in Anlagen.
- **Offen:** der Holdout, ein zweiter Lauf für die Sol-Arme, die Wartezeit,
  und wie die Schritte im Fenster aussehen. Die Messvariante streamt nicht.

### Kosten

9,47 $ über den lokalen Key: Pilot 0,72 $, Arm 1 3,70 $, Arm 2 0,64 $
(zwei Läufe), Arm 3 4,41 $. Der Richter lief über das Abo.

## Nachschlagen als Produktweg (22.12.2026)

Die Schleife aus dem Agenten-Test ist gebaut (Schalter `frag-nachschlagen`,
`council/qa_agent.py`): mit dem heutigen Modell, mit Strom und sichtbaren
Schritten, und mit den zwei Werkzeugen, die damals fehlten — der Suche in
Vorlagen, zu denen das Protokoll fehlt, und der Stellensuche in Anlagen.
Gemessen auf denselben 85 Optimierungsfällen gegen dieselbe Grundlinie
(`nutzer3-*`), Richter Gemini Neon über das Abo. Der Holdout blieb unberührt.

### Ergebnis

| Weg | bestanden | Abdeckung | Kernfakten | Belege im Kontext | Verstöße | je Antwort |
|---|---:|---:|---:|---:|---:|---:|
| heute (zwei Läufe) | 58 / 56 von 85 | 57 % | 70 % | 77 / 80 von 150 | 3 / 1 | 0,18 ct |
| Messvariante vom 21.12. | 65 / 60 | 65 % | 76 % | 90 / 90 | 3 / 1 | 0,27 ct |
| Produktweg (zwei Läufe) | 63 / 64 | 66 % | 79 % | 93 / 96 | 0 / 1 | 0,29 ct |

Gepaart je Fall gegen heute: Belege im Kontext +11 Punkte (Schwelle 6),
Kernfakten +9 (8), Abdeckung +9 (7), Urteil **annehmen**. Gegen die
Messvariante liegt kein Maß über der Streuung: Die zwei Werkzeuge gewinnen
ihre Zielfälle (Schulessen, Parkgebühren, Anträge der Gruppe Zukunft,
Entschädigung der Ratsmitglieder), im Mittel über alle 85 ist das nicht
abzulesen.

| Art | heute | Produktweg |
|---|---:|---:|
| geld | 9 / 22 | 13 / 22 |
| liste | 4 / 8 | 7 / 8 |
| folge | 24 / 34 | 29 / 34 |
| dokument | 5 / 8 | 7 / 8 |
| stand | 18 / 28 | 20 / 28 |
| wer | 10 / 14 | 11 / 14 |
| fehlanzeige | 10 / 10 | 10 / 10 |
| sitzung | 2 / 6 | 2 / 6 |
| pruefen | 20 / 26 | 18 / 26 |
| verfahren | 12 / 14 | 10 / 14 |

Nachgeschlagen wurde in 105 von 170 Antworten, im Mittel über alle 1,8
Aufrufe.

### Was die Messung am Weg geändert hat

- **„Noch nicht beschlossen“ war falsch.** Das neue Werkzeug sagte zu jeder
  Vorlage ohne Protokoll, das Ergebnis sei nicht bekannt. Die Müllgebühren
  2027 hatte der Rat am 30.11. beschlossen, und die Übertragung der Sitzung
  steht mit Ergebnis in der Datenbank. Jetzt trägt jede Vorlage ihren Stand.
  Nachgemessen auf den 27 Fällen, die neue Vorlagen anfassen: heute 14 / 12,
  erste Fassung 18 / 19, mit Stand 19 / 22.
- **Keine Lücke und keine Behauptung ohne Nachsehen.** Eine kurze erste
  Antwort ohne Beleg oder mit „nicht gefunden“ geht ungesehen zurück. Anlass
  war „Wie viele Einwohner hat Bremen?“: Beide Wege nannten Zahlen aus dem
  Gedächtnis des Modells.
- **Ein kaputter Link** auf eine Pressemitteilung in 2 von 224 Antworten;
  dagegen steht seither ein Satz in der Regel. Er kam nach den Läufen dazu.

### Was offen bleibt

- **Wartezeit:** Vom Beginn der Antwort bis zum ersten Wort 1,5 s ohne und
  9,4 s mit Nachschlagen (Median; das langsamste Zehntel über 27 s).
  Der Rechner war dabei stark belastet, auf Prod ist neu zu messen.
- **Verluste:** Zwölf Fälle bestehen seltener als heute, elf davon nur in
  einem der zwei Läufe weniger. In vier der zwölf schlug das Modell gar nicht
  nach; dort schwankt die Formulierung. In beiden Läufen verloren ist nur
  `ratssitzung-zuschauen` (Übertragung genannt, das Wort Livestream nicht).
- **Der Index der Anlagen-Stellen** fehlt auf dev und Prod. Ohne ihn fällt
  `search_attachments` weg, alles andere läuft.

### Kosten

Rund 1,29 $ über den lokalen Key: zwei volle Läufe 0,76 $, der Rest Piloten,
die Teilmenge und Proben von Hand.

## Nachschlagen, schneller (22.12.2026)

Tims Frage: Lässt sich die Wartezeit noch verkürzen? Gemessen direkt auf dev,
ohne Sprachmodell: Fast die ganze Zeit der Werkzeuge ist der Reranker, rund
28 ms je Textpaar.

| Schritt auf dem Server | Zeit |
|---|---:|
| Hauptsuche (104 Paare) | 3,1 s |
| alte Lückenprüfung (`nachrecherche`): Modellaufruf 2,0 s + Nachsuche 0,6 s | 2,6 s |
| `search_speeches` (150 Paare) | 4,3 s |
| `search_decisions` (64 Paare) | 1,9 s |
| `search_press` (30 Paare) | 0,7 s |
| Lesen, neue Vorlagen, Haushalt | unter 0,2 s |
| eine Runde des Antwort-Modells | 1,3 s |

### Was geändert ist

- **Die alte Lückenprüfung entfällt**, wenn das Nachschlagen folgt. Belege vor
  dem Nachschlagen 80 / 83 von 150 statt 83 / 87, danach 101 / 101 statt
  101 / 104.
- **Die Suchen geben mit, was als Nächstes gelesen würde**, und sparen damit
  eine Runde: den nächsten Beschluss mit einer Stelle aus der Vorlage, die
  erste neue Vorlage ganz, bis zu zwei Pressemitteilungen.
- **Nach 15 statt 40 s** beginnt kein neuer Aufruf mehr.

Der Reranker bekommt weiter alle Paare: Mit 75 statt 150 Reden bleiben 73 %
der acht ausgewählten, mit einem Pool von 20 statt 30 Beschlüssen 76 %.

### Ergebnis

| Weg | bestanden | Abdeckung | Kernfakten | Verstöße | bis zum ersten Wort* |
|---|---:|---:|---:|---:|---:|
| Nachschlagen bisher | 64 / 67 von 85 | 66 / 67 % | 82 / 80 % | 0 / 1 | 5,3 s · 12,8 s |
| erste schnelle Fassung | 62 | 64 % | 76 % | 3 | – |
| schnelle Fassung (zwei Läufe) | 65 / 61 | 68 / 63 % | 82 / 76 % | 1 / 0 | 2,9 s · 8,7 s |

\* Median und langsamstes Zehntel für Lückenprüfung und Nachschlagen,
gerechnet aus den Aufrufen der Läufe und den Zeiten oben. Analyse und
Hauptsuche kommen dazu. Die Zeiten der Läufe selbst taugen nicht zum
Vergleich, das Notebook war verschieden stark belastet.

„Bisher“ enthält für die 27 Fälle mit neuen Vorlagen die Nachmessung mit
Stand. Gepaart liegt kein Maß über der Streuung (Kernfakten −1,8 Punkte bei
Schwelle 5,9; Abdeckung −1,0 bei 4,8). Gegen den Weg ohne Nachschlagen bleibt
das Urteil **annehmen**. Eine kleine Einbuße schließt die Messung nicht aus.

### Was die erste Fassung lehrte

- Sie gab den besten **neuen** Treffer mit. Zum Sperrmüll stand der Bericht von
  2026 schon mit Titel im Prompt, also bekam das Modell einen Beschluss von
  2011 im Wortlaut und folgte ihm. Jetzt zählt der beste aller Treffer.
- „Auf jede Runde wartet ein Mensch“ in der Regel hielt das Modell vom
  Nachsehen ab. Der Satz ist wieder heraus.
- Pressemitteilungen allein nach dem Reranker mitzugeben brachte einen
  Altglascontainer zum Drogenkonsumraum — und als Quelle unter die Antwort.
  Jetzt muss der Titel die Suchwörter tragen.
- „Informationen zur Verpackungssteuer“ stand hinter acht Satzungen über andere
  Steuern. Beschlüsse, deren Titel die Suche nennt, gehen jetzt vor.

### Was offen bleibt

- `bewohnerparken-haarenesch-folge-kosten` und
  `dokument-geschaeftsordnung-rat-klein` fielen in beiden Läufen durch und
  bestanden vorher in beiden.
- Kosten: 1,3 $ über den lokalen Key, davon 0,97 $ für drei volle Läufe.

## Pressemitteilungen als Beleg (22.12.2026)

Tims Frage zu einer Antwort auf dev: „Was ändert sich 2027 beim Gelben Sack?“
begann mit „keine aktuelle Änderung gefunden“ und zählte danach die Änderungen
auf. Drei Ursachen, die zusammen wirkten:

- Die Analyse schaltete die Pressesuche nicht ein. „Dünne Beleglage“ stand
  damit im Auftrag, bevor das Nachschlagen die Mitteilung fand. In einem von
  sieben Läufen fand es sie nicht, und die Antwort war falsch.
- Von einer Mitteilung sah der Prompt 280 Zeichen. Coupon, Großbehälter und
  Hotline standen dahinter.
- Lag der Anriss schon im Prompt, bot `search_press` die Mitteilung nicht mehr
  an. Das Modell hielt den Anriss für das Ganze („zur Coupon-Ausgabe nennt sie
  keine Angaben“).

### Was geändert ist

- **`qa.press_naming`:** Eine Mitteilung der letzten zwölf Monate, deren Titel
  alle Hauptwörter und mindestens zwei Wörter der Frage trägt, kommt immer mit
  bis zu 2.400 Zeichen in den Prompt und zählt als solider Beleg. Von 926
  Testfragen trifft das zehn, alle zehn passen. Mit nur einem Wort oder nur
  einem Teil der Hauptwörter war etwa die Hälfte der Treffer sachfremd.
- **`search_press`** liest auch Mitteilungen ganz, von denen der Prompt erst
  den Anfang zeigt. Ein gekürzter Anriss endet jetzt mit „…“.
- **Mehrzahl mit Umlaut:** „Gelbe Säcke“ in der Suche trifft jetzt „Gelber Sack“
  im Titel. Vorher blieb die richtige Mitteilung ungelesen.
- **Alltagsfragen** (Abfuhr, Sperrungen, Öffnungszeiten) schlägt die Schleife
  immer in der Presse nach.
- Der Satz „nur wenig gefunden“ entfällt, wenn eine andere Unterlage die Frage
  beantwortet.

### Ergebnis (85 Fälle, ein Lauf gegen zwei)

| Stand | bestanden | Abdeckung | Kernfakten | Verstöße |
|---|---:|---:|---:|---:|
| schnelle Fassung | 65 / 61 | 68 / 63 % | 82 / 76 % | 1 / 0 |
| mit Pressemitteilungen | 71 | 72 % | 87 % | 1 |

`gold_urteil.py`: **annehmen** (Kernfakten +7,6 Punkte bei Schwelle 6,6;
Abdeckung +6,7 bei 5,1). Der Abstand ist knapp und stammt aus einem Lauf; ein
Teil kommt aus Fällen, die mit der Presse nichts zu tun haben. Der Verstoß
(335 statt 400 Euro Entschädigung) kam aus einer alten Satzung in den Anlagen.

### Was offen bleibt

- Ohne Nachschlagen (Prod heute) sieht das Modell von Mitteilungen, deren
  Titel die Frage nicht trifft, weiter nur den Anfang. „Brauche ich noch einen
  Coupon?“ bleibt dort widersprüchlich.
- Kosten: rund 0,45 $, davon 0,31 $ für den vollen Lauf.

## Geld und Sitzungen (24.12.2026)

Die beiden schwächsten Arten des Nutzersatzes: Fragen zu einer Sitzung („Worum
ging es im Verkehrsausschuss im Dezember?“) und zu dem, was die Stadt für etwas
zahlt („Wie viel zahlt die Stadt für die VWG-Busse dazu?“). Gemessen an 22
Fällen der Optimierungsmenge, dazu zehn neue Fragen von Hand gelesen.

### Was fehlte

- Eine Sitzung erkannte die Anwendung nur am Tag oder an „die letzte“ und „die
  nächste“. „Im Dezember“, „diese Woche“ und „die erste Sitzung des neuen Rats“
  liefen als Themenfrage und fanden irgendetwas.
- War die Sitzung erkannt, aber ohne Protokoll, begann die Antwort mit vier
  Zeilen über das fehlende Protokoll oder mit einem ähnlichen Beschluss von
  2023. Die 80 Cent Parkgebühr standen im Kontext, in der Antwort stand
  „mögliche höhere Parkgebühren“.
- Auf der Tagesordnung steht der **Vorschlag**. Der Rat senkte die 80 am
  21.12. auf 75 Cent; die Antwort gab die 80 als beschlossen aus.
- „Zahlt … dazu“ ist kein „Zuschuss“. Die Übersicht der Zuschüsse (VWG 21,5
  Millionen Euro) kam deshalb nicht in den Prompt.

### Was geändert ist

- **`council/session_periods.py`:** Monat, Woche und erste Sitzung einer
  Ratsperiode. Über 1.750 Fragen der Messreihen sechs neue Treffer, alle
  richtig, keine falsche Auslösung.
- **`qa.session_releases`:** Die Pressemitteilungen der zwei Wochen nach einer
  Sitzung, die ihren Tag neben Rat oder Ausschuss nennen und im Titel ein
  längeres Wort der Tagesordnung tragen. An 114 Sitzungen des Jahres 2026: 27
  Verweise, alle zur Sache; je Tagesordnungspunkt 31, einer daneben. Ihre Zahl
  gilt vor der des Vorschlags, auch im Nachschlagen (`search_open_templates`).
- Ohne Protokoll bleiben von den ähnlichsten Beschlüssen nur frühere Stationen
  der Vorlagen auf der Tagesordnung.
- **Zuschüsse:** Eine städtische Gesellschaft plus „zahlt“, „kostet die Stadt“
  oder „Ausgleich“ zieht die Übersicht. Fünf neue Auslösungen von 1.750, alle
  richtig. Mit „Verlust“ und „Defizit“ wären es 42 gewesen, fast alle falsch.
- **Wer zahlt wem:** „Die Stadt zahlt der GSG eine Dividende“ stand in zwei von
  fünf Antworten. Mit einem Satz im Baustein in null von sechs.

### Zwei Goldwerte berichtigt

`parkgebuehren-2027` verlangte die 80 Cent des Vorschlags und wertete die
richtige Antwort (75) als falsch. `haushalt-2027-defizit` ließ nur die 184
Millionen der Pressemitteilung gelten, nicht die 170,1 des Vorberichts. Beide
Grundlinien sind danach neu bewertet.

### Ergebnis (Richter Gemini Neon, je zwei Läufe auf dev)

| Stand | bestanden | Abdeckung | Verstöße |
|---|---:|---:|---:|
| vorher | 14 / 13 von 22 | 59 / 56 % | 0 / 1 |
| nachher | 19 / 18 von 22 | 74 / 72 % | 0 / 1 |

Die übrigen 63 Fälle der Optimierungsmenge: 53 bestanden (ein Lauf mit der
vorletzten Fassung). Die zehn durchgefallenen gelesen: keiner hat mit Sitzungen
oder Zuschüssen zu tun.

Ein Zwischenstand kam auf 15 und 15. Läufe derselben Fassung teilen sich die
gespeicherte Frage-Analyse und irren deshalb oft gemeinsam: Zwei Läufe sind
weniger als zwei unabhängige Messungen.

### Was offen bleibt

- `radverkehr-beschluesse-2026` und `schwimmen-vereine-2027` fallen weiter
  durch: eine Liste über ein ganzes Jahr und eine Vorlage, die Preis, Zuschuss
  und Eigenanteil in einer Tabelle verschränkt.
- An den 22 Fällen ist entwickelt worden, die Verbesserung ist dort also eher zu
  hoch gemessen. Die Holdout-Fälle sind nicht gelaufen.
- Kosten: rund 0,90 $ für neun Läufe und die Einzelfragen.
