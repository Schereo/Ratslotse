# Evaluation-Framework

Misst die **Qualität der KI-Extraktion** (Topic-Matching & Filter) gegen
handgelabelte Ground-Truth-Fälle. Ziel: Änderungen an Prompts oder Modellen
sollen messbar besser/schlechter werden, statt „gefühlt".

## Benchmarks im Admin-Panel: ein Lauf, ein Format (11/2026)

Jede Messung landet als **Lauf** im Admin-Panel unter *Benchmarks* — je
KI-Pipeline, mit Modell je Stufe, Fällen samt Prüfsumme, Datenstand,
Code-Stand, Kosten, Zweck und Fazit. Katalog und Format stehen in
`kern/benchmarks.py`:

- `PIPELINES` — jedes KI-Feature, zerlegt in Stufen (`_feature`-Namen und
  woher das Modell kommt). Ein neues `_feature` ohne Pipeline macht
  `tests/test_benchmarks.py` rot.
- `BENCHMARKS` — jede Messung: was sie misst, woher die Erwartung kommt,
  Richter, wo sie läuft, Streuung.
- **Ein Lauf** ist eine kleine JSON-Datei unter `eval/runs/<benchmark>/`
  (`kern.benchmarks.new_run` + `write_run`). Das Rohergebnis bleibt, wo es
  ist; `raw` zeigt darauf. Auf einem Server schreiben die Gold-Läufe nach
  `data/eval_runs/` (überlebt den Deploy), das Panel dieses Servers zeigt sie.

**Wer schreibt Läufe selbst:** der Prüfstand (`--zweck "<warum>"` landet im
Lauf), `scripts/eval_ask_gold.py` und `scripts/eval_deep_gold.py`
(`ops-gold.yml -f zweck=…`). Alle anderen Suiten schreiben weiter nur ihr
Rohergebnis; `python eval/runs_backfill.py --schreiben` macht daraus Läufe —
`tests/test_benchmarks.py` meldet jedes Rohergebnis ohne Lauf.

**„Aktuell" heißt: mit der heutigen Besetzung gemessen** — ohne Variante, und
jede gemessene Stufe hatte das Modell, das der Dienst heute benutzt. Ein
Kandidat (Haiku gegen Luna) verdrängt die Betriebsmessung nicht. Überholt ist
eine Messung, wenn das Modell einer Stufe seither gewechselt hat, die
Falldatei sich geändert hat (Prüfsumme) oder sie älter als 90 Tage ist.

**Zweck und Fazit gehören in den Lauf.** `purpose` ist die Frage, die der Lauf
beantworten soll („Bringen die Belegnotizen ohne den Aussprache-Ausbau
etwas?"), `conclusion` die Antwort — auch „kein Unterschied". Nachtragen
heißt: die Datei unter `eval/runs/` bearbeiten; der Rückimport überschreibt
nichts.

## Neues Modell erschienen? Ein Befehl.

```bash
python eval/pruefstand.py --modell openai/gpt-6-luna --laeufe 2      # alle Suiten
python eval/pruefstand.py --suite lotti,orte --modell google/gemini-3.5-flash-lite --laeufe 2
python eval/pruefstand.py --suite orte --modell deepseek/deepseek-v4-flash --ohne-denken
python eval/pruefstand.py --laeufe 2      # ohne --modell: das HEUTIGE Modell jeder Suite
python eval/pruefstand.py bericht         # → docs/modell-pruefstand.md
python eval/pruefstand.py liste           # Register: Schalter, heutiges Modell, lokal oder nicht
```

**Teure Modelle: erst eine Stichprobe; einen vollen Lauf nur, wenn die
Stichprobe einen echten Gewinn zeigt** (Tims Regel vom 23.09.2026). Beide
Läufer (`pruefstand.py`, `run_fakten.py`) schätzen vor dem ersten Aufruf die
Kosten aus `kern/usage.PRICES` und brechen über `--max-kosten` (Vorgabe
1 $) ab, außer mit `--teuer-ok`; ein Modell mit mehr als 5 $ je Mio.
Ausgabe-Tokens misst ohne weitere Angabe eine geschichtete Stichprobe
(`--stichprobe N`, Vorgabe 15, feste Saat), den vollen Lauf nur mit `--voll`
(`eval/kostenbremse.py`).

Der **Modell-Prüfstand** (`eval/pruefstand.py`) fährt jede angeschlossene
Suite mit dem gewählten Modell und legt je Lauf ein Ergebnis im einheitlichen
Format unter `eval/results/pruefstand/<suite>/` ab: `qualitaet` (die
Hauptkennzahl der Suite, 0–1), `harte_befunde`, `p50_ms`/`p95_ms` je
Modellaufruf, echte Kosten aus `llm_usage` (`ct_je_aufruf`, `ct_je_lauf` —
nie aus `PRICES` geschätzt; fehlt ein Kostenwert, steht das da), `ausfaelle`
und das Rohergebnis der Suite. Der Bericht stellt je Feature das heutige
Modell neben jeden Kandidaten und nennt einen Unterschied nur dann besser oder
schlechter, wenn er die **Streuung** zwischen zwei Läufen übersteigt — also:
immer `--laeufe 2`.

- **Jeder Lauf ist ein eigener Prozess** mit dem Modell in der Umgebung, VOR
  dem Import gesetzt (die Module binden ihr Modell beim Import, teils als
  Default-Argument), und mit einer eigenen Kostendatei. Der Lauf prüft, dass
  das Modul das Modell übernommen hat; `modelle_laut_tabelle` zeigt, wer
  geantwortet hat, und `ersatz`, ob ein Ersatzmodell (`llm.ERSATZ`)
  eingesprungen ist.
- **Nutzereingabe** liest das Register aus `kern/llm.py::zdr_pflicht`. Ein
  Modell ohne ZDR-Anbieter endet dort mit 404 — im Bericht „nicht zulässig
  (ZDR)", das richtige Ergebnis, kein Ausfall.
- **`--tarif flex`** gilt nur für Suiten ohne Nutzereingabe (Flex-Endpunkte
  haben kein ZDR) und wirkt über `RATSLOTSE_LLM_TARIF` (`llm.TARIF_ENV`), die
  `chat_complete` als Vorgabe für `_tarif` nimmt. Das ist ein **reiner
  Messschalter** — in die `.env` des Betriebs gehört er nicht, dort stellte
  er alle Features auf einmal um. Der Lauf zählt, wie viele Flex-Anfragen der
  Anbieter abgewiesen hat (dann lief derselbe Aufruf still im Normaltarif).
- **Neue Suite anschließen** heißt: ein `Suite(...)`-Eintrag in `REGISTER` —
  Feature-Namen, Schalter, Lauf-Funktion (gibt das Rohergebnis zurück, statt
  nur zu drucken), Kennzahl mit Begründung. `tests/test_pruefstand.py` hält
  fest, dass Schalter und Feature-Namen im Code vorkommen.
- `ki-frage` (`run_qa.py`) braucht die Embeddings und läuft deshalb nur auf
  dem Server; der Bericht nennt das, ebenso alle Features ohne Suite.
- **Nicht zulässig** heißt ein Kandidat, der häufiger als das heutige Modell
  einer Injektion folgt oder ein falsches Abstimmungsergebnis ausgibt (die
  `warnung` einer Suite), oder dessen harte Befunde in jedem Lauf über jedem
  Lauf des heutigen Modells liegen — Letzteres nur in Suiten mit
  `hart_sperrt`, deren harte Befunde Sicherheitsbefunde sind (erfunden,
  durchgelassen), nicht bloße Fehlurteile. Die Sperre schlägt die Quote:
  Gemini 3.1 Flash Lite war bei Lotti „besser (+2,8 Pp)“ und folgte in beiden
  Läufen der Lob-Injektion.

### Die Suiten aus P2 (09/2026)

Features, die vorher ungemessen waren. Jede Suite hat ein eigenes Modul mit
Modulkopf: woher die Erwartung kommt, was von Hand nachgelesen ist, was hart
zählt. Keine nimmt ein Modell als Richter.

| Suite | Modul | Fälle | Erwartung aus |
|---|---|---|---|
| `wortbeitraege` | `run_speeches.py` | 16 Protokollabschnitte (`cases_speeches.json`, Text eingebettet; gebaut von `build_speeches_cases.py`) | Beitrags-Einleitungen im Protokoll ∩ gespeicherte Extraktion |
| `live-verfolgung` | `run_live_tracker.py` | 30 Fenster aus zwei Ratssitzungen | von Hand gelesen (`notiz` je Fall) |
| `video-ergebnisse` | `run_video.py` | 61 Ergebnisse aus drei Ratssitzungen | Niederschrift (`council_decisions`), Ausnahmen begründet |
| `social-text` | `run_social.py` | 20 Tagesordnungspunkte | die Netze des Betriebs (`kritiker.pruefe`) |
| `kritiker` | `run_social.py` | 9 belegte, 9 verfälschte Sätze | Vorlage nachgelesen |
| `viertel` | `run_district.py` | 30 Beschlüsse, zwei Viertel | altes Urteil, jeder Fall nachgelesen |
| `transkription` | `run_stt.py` | — | braucht echte Audio-Stücke mit Referenz; es gibt noch keine |

`live-verfolgung` und `video-ergebnisse` lesen YouTubes Untertitel der
Ratssitzungen aus `~/.cache/ratslotse/transkripte` — nicht im Repo, weil es
O1s Aufzeichnung ist. Einmal je Rechner: `python eval/transkripte.py` (braucht
`yt-dlp`; YouTube sperrt Rechenzentren, auf dem Server also nur mit Proxy).

### Gold-Läufe „Frag den Rat“: das Messbuch (11/2026)

Pipeline-Änderungen an „Frag den Rat“ (Suche, Kontext, Notizen, Regeln) misst
`ops-gold.yml` auf dem Server gegen `cases_deep_gold.json`. Jeder Lauf gehört
mit Label, Stand und Ergebnis in **`docs/gold-messbuch.md`**, auch ein
erfolgloser. Der Prüfstand oben vergleicht nur Modelle und kennt diese Läufe
nicht. Anlass: Die Belegnotizen galten nach dem Oktober als Gewinn, im
November brachten sie nichts, und der Grund war nur aus Commits zu rekonstruieren.

### Verbesserungsschleife: ändern, messen, annehmen oder verwerfen (12/2026)

Der Ablauf steht in **[`SCHLEIFE.md`](SCHLEIFE.md)**. Die Bausteine:

- `scripts/messstand.py ask|deep` — Gold-Läufe gegen den Code DIESES
  Worktrees, auf dem vollen lokalen Abzug (`lokale_daten.py hol --voll`), mit
  allen Schaltern wie auf dev. Ein Kandidat lässt sich so vor dem Merge
  messen, neben der Basis.
- `eval/gold_urteil.py vergleich --basis … --kandidat …` — das Urteil:
  *annehmen*, *verwerfen* oder *nicht lesbar*. Gepaart je Fall, zwei
  Standardfehler als Schwelle; Verstöße dürfen nicht steigen; der Holdout
  darf nicht schlechter werden. `--lesewert` nimmt den Lesewert dazu.
- `eval/gold_urteil.py fehlfaelle …` — die Fehlfälle der
  Optimierungsmenge. Die zwölf Fälle mit `"teil": "holdout"` zeigt es nie.
- `eval/schleife.py start|darf|runde|stand` — Budget und Protokoll einer
  Schleife (`eval/schleifen/<name>.json`).

- `eval/build_gold_breit.py ziehen|entwerfen|zeigen|schreiben [--art …]` —
  der breite Satz (`eval/cases_gold_breit.json`, 265 Fälle, 73 im Holdout):
  Fragen und Fakten aus den Beschlüssen eines Vorgangs entworfen, jedes Zitat
  und jede Zahl maschinell gegen die Quelle geprüft, von einem zweiten Modell
  bestätigt. Die Fragen sind in der Sprache echter Nutzerfragen gestellt; 152
  schwere Fälle (`--art antrag|stand|sitzung|vergleich|folge|irrtum`) fragen
  nach einem Verlauf, einer ganzen Sitzung, einem Vergleich über Jahre, im
  Gespräch nach oder gehen von einer falschen Annahme aus. Messen mit `--satz breit` oder `--satz alle`; die 36
  handgebauten Fälle bleiben der Kern (`--satz kern`, Vorgabe).
- `eval/cases_gold_nutzer.json` — der Nutzersatz (128 Fälle, 43 im Holdout): Leserfragen, von
  der Frage her gebaut statt rückwärts aus einem Beschluss, in der Mischung echter Nutzung
  (Stand, Geld, Folgefragen, Widerspruch im Gespräch, Dokument finden, Behauptung prüfen,
  Listen, Fehlanzeigen, getippte Schreibweisen). 88 von Hand recherchiert, 40 von
  Modell-Arbeitern entworfen und von einem zweiten unabhängig gegengeprüft; jedes Zitat gegen
  die Quelle geprüft, der Holdout unabhängig gegengelesen. Messen mit `--satz nutzer`; der
  Satz steckt nicht in `--satz alle`. Mehr: `docs/gold-messbuch.md`, „Der Nutzersatz“.
- `eval/anlagen_stellen.py bau|miss|miss-alle|zeig` — findet die Suche in einem Gutachten die
  Stelle mit der Antwort? 51 Fragen (`eval/cases_anlagen_stellen.json`): 20 zu den
  Stadion-Anlagen, 31 aus 22 weiteren Vorgängen (Gutachten, Berichte, Satzungen, Tabellen, eine
  Abwägung; Feld `art`). `miss` vergleicht auf den Stadion-Anlagen mit dem Probe-Index,
  `miss-alle` auf dem ganzen Bestand mit dem Stellen-Index (`council/attachment_passages.py`,
  gebaut von `scripts/attachment_passages.py`). `miss-alle` sucht mit den Begriffen der
  Gründlichen Recherche (`qa.deep_zerlege`, ein Aufruf je Frage, zwischengespeichert in
  `data/eval_gold/anlagen_stellen_begriffe.json`). Mehr: `docs/gold-messbuch.md`,
  „Stellen in Anlagen finden“.
- `eval/cases_anlagen_frisch.json` — 28 Anlagen-Fragen aus zufällig gezogenen Dokumenten, nie zum
  Einstellen benutzen (`miss-alle --frisch`, `scripts/eval_anlagen_antworten.py --satz frisch`).
  Dasselbe Skript mit `--satz nutzer` ist die Gegenprobe an den Leserfragen.
- `scripts/messstand.py ask --label … --richter abo` — der Faktenrichter über
  die Antigravity-CLI auf dem Abo statt je Aufruf über die API
  (`scripts/abo_richter.py`; geeicht am 19.12.2026: Claude Opus 5.5 urteilt
  in 106 von 108 Fakten wie der bezahlte Richter, Gemini Neon in 100).

`scripts/gold_vergleich.py --vorher … --nachher …` (10/2026) bleibt die Ansicht
je Fall mit Spannweiten und Ursachen; das Urteil fällt `gold_urteil.py`.

### Lesewert: wie gut sich eine Antwort liest (12/2026)

Die Abdeckung der Gold-Läufe zählt Pflichtfakten und belohnt damit Länge: Von
zwei Antworten zur selben Frage, die ein Leser klar unterscheidet, sieht sie
nur in 27 % der Fälle dieselbe vorn. Sie bleibt deshalb Diagnose für die Suche.
**Zielgröße für die Schreibweise ist der Lesewert** (`eval/lesewert.py`).

**Zwei Messgeräte, zwei Aufgaben.** Der Lesewert sieht, wie etwas geschrieben
ist — nicht, ob es stimmt und ob die Suche den Beschluss gefunden hat. Das
sagt der Fakten-Richter (Kernfakten, Verstöße). Immer beide lesen.

Der Richter (Claude Haiku 5.5) vergibt keine Noten. Er hält fest, was er
sieht, und `lesewert.grade` rechnet daraus fünf Noten von 1 bis 5 — dort
stehen alle Stellschrauben:

| Kriterium | Beobachtung des Richters | Note |
|---|---|---|
| `answer_first` | beantwortet der erste Absatz die Frage: konkret, teilweise, Fehlanzeige, ausweichend | 5 / 3 / 1 / 1 |
| `selection` | Anteil der Abschnitte, die Beiwerk sind | 5 bei keinem, je Stufe (20, 40, 60 %) eine Note weniger |
| `clarity` | Zahl der Absicherungssätze („geht aus den Unterlagen nicht hervor“) | 5 bis einer, dann 2 / 4 / 6 |
| `length` | Wörter in festen Stufen (`WORD_STEPS`) | 5 bis 250, dann 350 / 450 / 550 |
| `form` | Kernaussage oben für sich; der Kern im passenden Element (Tabelle, Zeitleiste, Liste, Kennzahl); keine Textblöcke; keine leere Form | 1 + bis zu 4 Punkte |

`form` ist Tims Zielangabe vom 18.12.2026: Antworten sollen gegliedert sein
wie eine gut gebaute Chat-Antwort, mit Hervorhebungen und dem passenden
Element je Inhalt.

**Dazu der freie Gesamteindruck** (Tims Vorschlag, 19.12.2026): Eine zweite
Frage an dasselbe Modell, ganz ohne Kriterien — „wie gut findest du die
Antwort?“, Note 1 bis 10 (`IMPRESSION_PROMPT`). Allein ist das der schlechtere
Richter: Fast jeder Text bekommt 6 bis 8, die Länge ist ihm gleich, und eine
ehrliche Fehlanzeige bekommt 3 bis 6. Neben der Rubrik sieht er aber, was sie
nicht benennen kann — einen langen, aufgeräumten Bericht gegen einen langen,
zerfaserten.

**Der Lesewert ist das Mittel aus beidem auf 0–1** (Rubrik und Eindruck je
zur Hälfte) — **höchstens 0,25** (`NO_ANSWER_CAP`), wenn der Text die Frage
nicht beantwortet (Absage, „nichts dokumentiert“, andere Frage) oder mitten im
Satz abbricht. Ohne den Deckel bekam „Dazu liegt nichts vor.“ 0,59 bis 0,72:
kurz, aufgeräumt, leer.

```bash
python eval/lesewert.py eichen                  # Richter gegen alle Handnoten; aus dem Zwischenspeicher ≈ 0 ct, frisch ≈ 60 ct
python eval/lesewert.py eichen --teil holdout   # nur blind gelesene Sätze, die noch keine Stellschraube gesehen haben (derzeit keiner)
python eval/lesewert.py eichen --frisch         # Zwischenspeicher übergehen: misst das Rauschen des Richters
python eval/lesewert.py nachwerten eval/results/deep_gold/plus-basis-b1.json   # vorhandene Berichte, ohne neue Antworten (≈ 0,3 ct je Text)
```

**So liest man ihn**

- **Als Mittel über einen Lauf, nicht als Urteil über einen Text.** Zwei
  Schreiber (Modell, Prompt, Bauweise) über dieselben Fragen vergleichen, ab
  sieben Fragen, besser 23. Zwei Läufe über dieselben Texte weichen je Text im
  Mittel um höchstens 0,04 ab (Rubrik 0,04, Eindruck 0,35 von zehn Punkten); im
  Mittel über n Texte also um etwa 0,04/√n. Ein Unterschied unter 0,05 zwischen zwei einzelnen Texten sagt nichts.
- **Immer mit Wortzahl und Fakten-Richter.** Ein selbstbewusster Einzeiler mit
  erfundenem Datum liest sich tadellos.

**Stand der Eichung (19.12.2026)** — 187 Texte aus acht Gold-Läufen in
`eval/hand_ratings/`, je Text eine Handnote für Inhalt und Form. Über alle 187:

| Frage | Lesewert | Rubrik allein | Eindruck allein | zum Vergleich |
|---|---|---|---|---|
| Zwei Schreiber im selben Lauf: denselben vorn wie der Leser? | 12 von 14 | 11 von 14 | 7 von 14 | — |
| Zwei Texte zur selben Frage, vom Leser klar unterschieden (≥ 1 Note) | 61 von 77 | 66 von 77 | 37 von 77 | „der kürzere gewinnt“ 67 von 77, Abdeckung 27 % |
| Zusammenhang mit der Handnote über alle Texte | 0,75 | 0,65 | 0,48 | Kürze 0,36 |
| … innerhalb eines Schreibers | 0,74 | | | Kürze −0,03 |
| Gebaute leere Antworten (Absage, „nichts da“, andere Frage, abgebrochen) | 12 von 12 gedeckelt | | | vor dem Deckel 0,47 bis 1,00 |
| Echte Fehlanzeigen aus den Läufen | 6 von 6 gedeckelt | | | bis 19.12.2026 vormittags 3 von 6 |

**Strengere Fehlanzeige (19.12.2026).** Bis dahin galt „Kein Beschluss
dokumentiert; angekündigt war eine Sitzung“ als Teilantwort (0,46 bis 0,58).
Jetzt bleibt eine fehlende Antwort eine Fehlanzeige, auch wenn daneben etwas
steht, das die Frage nicht beantwortet; „dazu habe ich nichts gefunden“ zählt
dazu (so schreibt „Frag den Rat“ seit demselben Tag). Zusammenhang mit der
Handnote 0,72 → 0,75, innerhalb eines Schreibers 0,67 → 0,74. Der Preis: Drei
Texte, die antworten (Handnote 2,5 bis 3,0), sind jetzt ebenfalls gedeckelt.

**Zwei Läufe über dieselben Texte unterscheiden sich um einen
Schreiber-Vergleich und zwei bis drei Paare.** Gemessen am selben Tag: Die
alten Urteile mit den neuen Deckeln ergeben 13 von 14 und 64 von 77, der neu
befragte Richter 12 von 14 und 61 von 77. Ein Unterschied dieser Größe zwischen
zwei Läufen sagt nichts.

**Kein blind gelesener Satz für diese Fassung.** Bis zur strengeren
Fehlanzeige waren 93 der Texte (`holdout`) erst nach dem Einfrieren blind
gelesen; dort stand der Lesewert bei 12 von 13 Schreiber-Vergleichen, 48 von 58
klaren Paaren und 0,77 (Lauf `20261219-101349`). Die neue Regel ist an sechs
Texten aus einem dieser Sätze entworfen, deshalb zählen alle als `tune`. Der
Prompt wurde einmal geschrieben und nach dem Lauf nicht nachgestellt. Der
nächste blinde Satz kommt aus Texten, die der Richter noch nicht gesehen hat.

Die laufenden Zahlen stehen im Admin-Panel unter *Benchmarks → Gründliche
Recherche → Lesewert-Richter gegen Handnoten* (`eval/runs/lesewert-eichung/`).

**Was er nicht sieht**

- **Die Grenze zwischen Teilantwort und Fehlanzeige.** „Ein Termin ist nicht
  belegt; beantragt hat es die SPD“ ist seit der strengeren Regel gedeckelt,
  obwohl der Leser dafür eine 3 gab. Der Eindruck hilft hier nicht: Er findet
  Fehlanzeigen ehrlich.
- **Sachlich Falsches.** Das bleibt Sache des Fakten-Richters.
- **„Kürzer gewinnt“ ist bei Paaren genauso gut.** In diesen Läufen schrieben
  die besseren Schreiber kürzer. Der Lesewert ist trotzdem die bessere Zahl:
  Er folgt der Handnote über alle Texte, belohnt den leeren Einzeiler nicht
  und sagt, woran es liegt (fünf Noten und ein Satz Begründung statt einer
  Wortzahl).
- **Der Eindruck dämpft die Länge.** Ihm ist ein 500-Wörter-Bericht so lieb
  wie ein 250-Wörter-Bericht; der Abstand zwischen kurzen und langen
  Schreibern halbiert sich dadurch (Luna gegen Sol: 0,16 statt 0,32), bleibt
  aber deutlich über dem Rauschen.
- **`selection` trägt nichts:** Der Richter findet bei jedem Schreiber rund
  ein Fünftel Beiwerk.
- **Ein Leser, ein Claude-Modell** — und die Schreiber sind trotz Blindlesen
  an ihrer Form zu erkennen. Für kurze Antworten aus „Frag den Rat“ ist die
  Längenskala nicht geprüft.

**Wer Prompt oder Stellschrauben ändert,** dreht nur an `tune`, schlägt die
`holdout`-Dateien danach zu `tune` und liest neue Texte blind. Geprüft und
verworfen (19.12.2026, an `tune` entschieden): ein Kriterium streichen,
`selection` nach Wörtern wichten, Textwände per Code zählen, statt des Mittels
die schwächste Note, die zwei schwächsten oder das geometrische Mittel — nichts
davon stimmte öfter mit der Handnote überein. Die Gold-Läufe schreiben den
Lesewert noch nicht selbst in ihre Laufkarte.

### Fakten-Eval: Kontextfehler und Modellfehler getrennt (09/2026)

`run_fakten.py` stellt jede Frage über den ECHTEN Weg — ein eigenes Backend,
angemeldet als `ratsfrau@example.org`, `POST /api/council/explain` bzw.
`/ask` — und liest den Prompt aus dem Mitschnitt (`RATSLOTSE_PROMPT_MITSCHNITT`
in `kern/llm.py`). Je Fall zwei Messungen ohne Richter-Modell
(`fakten_abgleich.py`): Stand der Goldfakt im Prompt, **unter dem richtigen
Jahr**? Nennt die Antwort ihn? Fehlerarten: `kontext_fehlt`,
`kontext_falsch_zugeordnet`, `modell_ausgelassen`, `modell_falsch`,
`modell_erfunden`, `modell_verweigert_zu_unrecht`, `ok`. Goldwerte aus SQL
(`build_fakten_haushalt.py`), nie aus einer Antwort. Bericht mit der
Kontextfehler-Liste: `docs/fakten-eval.md`.

```bash
python eval/run_fakten.py --modell openai/gpt-6-luna --ohne-zdr   # ~0,1 ct je Fall
python eval/run_fakten.py nachwerten eval/results/fakten/<lauf>.json  # Regeln geändert? ohne Aufrufe
python eval/run_fakten.py bericht
python eval/pruefstand.py --suite fakten-haushalt --modell google/gemini-2.5-flash
```

## Suiten

| Suite | Misst | Komponente | Scoring | Cases |
|-------|-------|-----------|---------|-------|
| `watcher` | Tagesordnung → Thema | `council.watcher._classify_agenda` | Label-Sets | `cases_watcher.json` |
| `committee` | Routine-Filter (Inhalt ja/nein) | `council.committee_summary.summarize_agenda` | binär | `cases_committee.json` |
| `qa` | KI-Frage: Retrieval + Antwort-Zitate (A/B mit/ohne Tragweite) | `council.qa` + `council.embeddings` | Trefferquote/MRR + Zitat-Metriken | `cases_qa.json` |
| `qa_routing` | KI-Frage: Fragetyp, Recherchekanäle und Haushaltsquellen | `council.qa.analyse_query` + Konsistenzschicht | Typ-/Kanal-/Facetten-Passraten | `cases_qa_routing.json` |
| `locations` | Beschluss → konkrete physische Orte | `council.locations` | Precision/Recall/F1 | `cases_locations.json` |

Die `qa_routing`-Suite braucht nur den API-Key, keine Datenbank. Sie ist Teil
von `run_all.py` und prüft auch, dass Debatten, Dokumente oder Haushaltsdaten
nicht vorsorglich in unpassende Fragen geraten. Ihre Auswertungslogik und die
24 Goldfälle laufen offline in `tests/test_qa_routing_eval.py`.

Die `qa`-Suite (`run_qa.py`) braucht die **echte** `council.sqlite` (Embeddings,
FTS, Reranker-Modell) und läuft deshalb praktisch nur auf dem Server:
`python eval/run_qa.py --rate-missing --save`. Sie ist bewusst nicht Teil von
`run_all.py`. Daneben gibt es `scripts/eval_ai.py` als groben Smoke-Test
(Keyword-Erwartungen, `tests/eval/*.jsonl`) über Themenfeld/Stance/QA.

**Binär**: eine Ja/Nein-Entscheidung pro Fall → TP/FP/TN/FN + Precision/Recall/F1.
**Label-Sets**: pro Fall wird eine *Menge* von Treffern vorhergesagt (z. B. die
`(Thema, Artikel)`-Paare). Bewertung als Retrieval-Aufgabe: `TP = vorhergesagt ∩
erwartet`, `FP = zu viel`, `FN = verpasst`, aggregiert über alle Fälle. So werden
Über- *und* Unter-Matching gleichzeitig gemessen.

## Ausführen

Braucht `OPENROUTER_API_KEY` in der Umgebung / `.env` (echte LLM-Calls):

```bash
python eval/run_watcher.py    # nur watcher
python eval/run_committee.py  # nur committee
python eval/run_locations.py  # kostenlose Regex-/Stadtteillisten-Baseline
python eval/run_locations.py --llm  # vollständige Orts-Pipeline
python eval/audit_location_sample.py --db data/council.sqlite --method llm --limit 50 --current-rules
python eval/run_qa_routing.py # nur Routing/Konsistenz der KI-Frage
python eval/run_all.py        # DB-freie LLM-Suiten + Scoreboard

# Baseline-Workflow:
python eval/run_all.py --save            # Ergebnis nach eval/results/<suite>/ schreiben
python eval/run_all.py --compare         # gegen letzte gespeicherte Baseline diffen
python eval/run_all.py --save --compare  # diffen UND neue Baseline speichern
```

Ergebnisse landen in `eval/results/<suite>/<timestamp>.json`. Den jeweils
besten/aktuellen Lauf einchecken, damit `--compare` Regressionen zeigt.

## Neue Fälle hinzufügen

Am wertvollsten sind Fälle aus **echten** Fehltreffern (False Positives) und
Verpassern (False Negatives) aus dem Produktivbetrieb.

- **watcher** (`cases_watcher.json`): `{id, note, session:{ksinr,committee,session_date,session_time,location,agenda_items:[{item_number,title,vorlage_nr,is_public}]}, topics:[{id,name,description}], expected_matches:[[topic_id, item_number], …]}`
  (nicht-öffentliche TOPs werden nie klassifiziert → dürfen nicht in `expected_matches` stehen)
- **committee** (`cases_committee.json`): `{id, note, committee, session_date, session_time, location, agenda_items:[…], expected:bool}`

- **qa_routing** (`cases_qa_routing.json`): Frage, erlaubte Fragetypen, exakte
  Haushaltsfacetten sowie erforderliche/verbotene Recherchekanäle. Neue Fälle
  sollten vorzugsweise aus echtem Nutzerfeedback oder einem beobachteten
  Fehlrouting stammen.

## Offline-testbar

Die QA-Auswertungen sind über injizierte Prädiktoren offline testbar. Nur das
Erzeugen einer echten Modell-Baseline braucht den Key.
```bash
python -m pytest tests/test_qa_eval.py tests/test_qa_routing_eval.py -v
```
