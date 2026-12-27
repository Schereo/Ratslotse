---
title: "Feature: Ratsdokumente & Beschlüsse"
description: Auswertung von Sitzungsprotokollen, Vorlagen und Anlagen sowie Datenmodell für Ratsbeschlüsse.
---

Auswertung der öffentlichen Dokumente des Oldenburger Ratsinformationssystems:
**Sitzungsprotokolle** (→ Beschlüsse, Abstimmungen, Anwesenheit), **Vorlagen**
(→ Sachverhalt & Begründung) und **Anlagen** (→ Original-Anträge der Fraktionen
mit Antragsteller-Erkennung) — durchsuchbar im Web, verknüpft mit den Themen
der Nutzer*innen.

![Diagramm: Welche Dokumente Ratslotse auswertet — Sitzungskalender, Protokolle, Vorlagen und Anlagen — und welche Features daraus entstehen](../../assets/dokumente-pipeline.svg)

## Faktenlage (an echten Dokumenten verifiziert)

- Vergangene Sitzungen tragen ein **„Protokoll (öffentlich)"-PDF** (`getfile.php?id=…`),
  erkennbar am Label. Veröffentlicht mit Verzögerung (Tage–Wochen).
- Inhalt pro Protokoll: Metadaten (Protokoll-Nr., Datum, Beginn/Ende), **Teilnehmer*innen
  mit Fraktion**, und pro TOP **Beschlusstext + Abstimmungsergebnis** (einstimmig /
  mehrheitlich bei N Gegenstimmen, welche Fraktion, angenommen/abgelehnt/vertagt).
- **Bestand:** **seit 2006** (~100 Sitzungen/Jahr, rund 2.200 Protokolle, über
  22.500 Beschlüsse). 2006–2017 kamen am 03./04.12.2026 in einem Nachlauf dazu
  (`docs/plan-archive-backfill.md`); 2006 ist dünn, weil das Ratsinfo nur für
  28 von 70 Sitzungen ein Protokoll führt. Kalendereinträge ohne veröffentlichtes Protokoll (Absagen)
  sind normal und werden bei jedem Lauf erneut geprüft.
- **Vorlagen** (~5.000) tragen ihren Inhalt **nur im PDF** — die `vo0050`-Seite
  liefert bloß Metadaten (Betreff, Nr., Art). Es gibt **keine Vorlagen-Art
  „Antrag"**: Die Original-Anträge der Fraktionen hängen als **Anlagen-PDFs**
  an den Vorlagen.
- **Kosten:** LLM braucht nur die Protokoll-Extraktion ≈ **$0,007/Protokoll**
  (1 Call/Protokoll) und die Klassifikation. Vorlagen und Anlagen werden **ohne
  LLM** ausgewertet (PDF-Text + Wortlisten) — ihr Backfill kostet $0.

## Datenmodell (`council.sqlite`)

Die Protokollauswertung speichert ihre Ergebnisse in drei Tabellen. Weitere
Features können diese Tabellen als Grundlage nutzen (siehe „Forward-looking").

```
council_protocols          -- eine Zeile je verarbeitetem Protokoll
  ksinr PK, document_id, document_url, protocol_nr,
  session_start, session_end, raw_text, n_pages,
  model, extracted_at, status            -- ok | failed

council_decisions          -- eine Zeile je TOP/Beschluss
  id PK, ksinr, position, item_number, title,
  kind, parent_item,                     -- decision | subvote (Änderungsantrag zu parent_item)
  beschluss, outcome,                    -- angenommen|abgelehnt|vertagt|zur_kenntnis|kein_beschluss
  vote,                                  -- einstimmig|mehrheitlich|null
  gegenstimmen, enthaltungen,            -- nullable INTEGER
  factions,                              -- JSON-Array (z.B. ["SPD","CDU","FDP"])
  vorlage_nr, kvonr,                     -- Link zur Vorlage
  raw_result,                            -- Roh-String der Abstimmung
  policy_field, policy_tags, summary,    -- Themenfeld-Klassifikation (council/topics.py)
  amount_eur,                            -- erkannter €-Betrag (council/money.py)
  simple_summary,                        -- „Lotti erklärt's einfach" (council/simple_summary.py)
  importance,                            -- angezeigter Wichtigkeits-Wert 0–100 (Heuristik + Tragweite, 50/50)
  impact, impact_reason,                 -- Tragweite 0–100 + 1-Satz-Begründung (council/impact.py)
  interest, interest_reason              -- Gesprächswert 0–100 + Begründung (council/interest.py)

council_attendance         -- eine Zeile je Person je Sitzung
  id PK, ksinr, name, party, role, note  -- role: vorsitz|mitglied|verwaltung|protokoll|gast
```

`raw_text` wird gespeichert, damit wir Protokolle **ohne erneuten Download** mit
besseren Prompts neu auswerten können. Beschlüsse tragen `vorlage_nr`/`kvonr`, damit
sie später mit Vorlagen verknüpfbar sind.

### Vorlagen & Anlagen (`council/vorlagen.py`)

Seither dazugekommen — beide Dokumentklassen werden **ohne LLM** ausgewertet:

```
council_templates           -- eine Zeile je Vorlage (kvonr = SessionNet-Dokument-ID)
  kvonr PK, vorlage_nr, title, art,      -- art: Beschlussvorlage | Berichtsvorlage | …
  document_id, document_url,
  raw_text, n_pages,                     -- PDF-Volltext (Sachverhalt & Begründung)
  fetched_at, status,                    -- ok | empty | no_pdf | failed
  anlagen_scanned

council_attachments            -- eine Zeile je Anlage einer Vorlage
  document_id PK, kvonr, label, url,
  is_antrag,                             -- Label-Muster: Antrag/Änderungsantrag/Anfrage
  antragsteller,                         -- JSON, erkannte Fraktionen (Wortlisten, parties_in_text)
  raw_text, n_pages,                     -- Volltext NUR für Anträge
  fetched_at, status                     -- listed | ok | empty | failed
```

- **Beschluss ↔ Vorlage** läuft über `vorlage_nr` (mit Basis-Fallback:
  `22/0348/1` → `22/0348`) — Protokolle liefern nie ein `kvonr`.
- **Antragsteller-Erkennung:** Label zuerst („Antrag der SPD-Fraktion …"), sonst
  erste PDF-Seite; Mehrparteien-Labels („Antrag SPD CDU Grüne FDP") zählen für
  alle. Wortgrenzen verhindern Fehltreffer („Begrünung" ≠ Grüne).
- **Täglicher Rescan** der letzten 45 Tage: Änderungsanträge landen oft erst
  kurz vor der Sitzung auf der Vorlagen-Seite; bereits eingelesene Dokumente
  werden nicht erneut geladen.
- Daraus entstehen: „Aus der Vorlage" + Anlagen-Dossier auf der Beschluss-Seite,
  die **Erfolgsquoten je Fraktion** in der Analyse, Vorlagen-/Antragstext im
  FTS-Index und im Kontext der KI-Frage.

### Beratungsfolge & Personen-Stammdaten (`council/stammdaten.py`)

Drei weitere Seitentypen des Ratsinfos, ebenfalls ohne LLM ausgewertet:

```
council_deliberations         -- eine Zeile je Beratungsstation einer Vorlage
  kvonr, datum, gremium, top, is_public,
  ergebnis,                              -- NULL = geplant/ohne Ergebnis
  ksinr                                  -- Link zur Sitzung

council_persons            -- Mandatsträger (kpenr = SessionNet-Personen-ID)
  kpenr PK, name, fraktion_aktuell       -- Fraktion NUR als aktueller Stand!

council_memberships        -- Gremien-Mitgliedschaften je Person
  kpenr, kgrnr, gremium, rolle, von, bis -- zurück bis 2001
```

- Die **Beratungsfolge** zeigt den offiziellen Weg jeder Vorlage durch die
  Gremien — mit Ergebnis je Station und erst **geplanten künftigen**
  Beratungen. Sichtbar als „Weg der Vorlage" auf den Beschluss-Seiten.
- **Wichtig:** Das Ratsinfo überschreibt Fraktionszugehörigkeiten
  **rückwirkend** mit dem aktuellen Stand (an einem Fraktionswechsler
  verifiziert). Der **Fraktions-Verlauf** einer Person wird deshalb aus
  unseren Anwesenheitsdaten je Sitzung abgeleitet — die Ratsinfo-Fraktion
  dient nur als aktueller Stand.
- Kontaktdaten der Personenseiten (Adresse, Telefon, Beruf) werden bewusst
  **nicht** übernommen. Wer erreichbar sein will, schickt die Angaben selbst
  (siehe [Eigene Angaben auf der Personen-Seite](/docs/app-und-konten/#eigene-angaben-auf-der-personen-seite)).
- **Wer ausscheidet, verschwindet aus der Liste** des Ratsinfos und wird nie
  wieder abgerufen: In unserer Kopie blieben die Ämter offen.
  `person_stammdaten_for_names` beendet sie deshalb zum 31. Oktober der
  Ratswahl, sobald ein späterer Abruf die Person nicht mehr enthält.

### Eine Person, zwei Namensformen (`council/namensformen.py`)

Manche Menschen stehen in den Anwesenheitslisten unter zwei Namensformen —
„Tim Harms" und „Tim Ebbeke Harms". Ohne Zuordnung zerfällt so eine Person in
zwei Profile mit je einem Teil ihrer Sitzungen, und die Personen-Badges der
KI-Antworten fallen aus (bei zwei gleich benannten Kandidaten gibt der Matcher
absichtlich auf).

- **Welche Formen zusammengehören, ist gepflegt** (`GRUPPEN`, heute drei
  Einträge). Automatisch erkennbar wäre es — die Bedingung findet am Bestand
  aber auch zwei verschiedene Menschen, und eine falsche Gruppe behauptete,
  zwei reale Personen seien eine. `scripts/check_namensformen.py` liefert
  deshalb nur den **Bericht** der Verdachtspaare; entschieden wird von Hand.
- **Welche Form angezeigt wird, ist es nicht:** Es gewinnt die Form mit der
  **jüngsten Fundstelle** in den Anwesenheitslisten — nie die längere, nie die
  häufigere. Wechselt eine Quelle die Form, zieht die Anzeige beim nächsten
  Protokoll von selbst mit.
- Gruppiert wird über `CouncilStore.person_slug` (statt `_person_slug`); der
  kanonische Slug ist die Adresse der Personen-Seite, die übrigen Formen
  liefern dasselbe Profil, damit geteilte Links nicht brechen.

### Anbindung an Nutzer-Themen

Beschlüsse werden gegen die Themen der Nutzer*innen klassifiziert (mit strengem
Verify-Pass) und speisen „Beschlüsse zu deinen Themen" samt Benachrichtigung.
Die Treffer liegen in **`council_topic_matches`** — und zwar in der **Konten-DB**
(`ratslotse.sqlite`), nicht in `council.sqlite`: Sie hängen an einem Konto, die
Ratsdaten selbst bleiben nutzerunabhängig. Welche Treffer schon gesehen wurden,
steht in `topic_hits_seen` (Grundlage des „Neu"-Zählers).

## Pipeline

Das Modul **`council/protocols.py`** erledigt drei Schritte:

- das öffentliche **Protokoll-PDF erkennen** (Dokument-Link mit dem Label
  „Protokoll … öffentlich" auf der Sitzungsseite),
- den **Text extrahieren** (PyMuPDF — die PDFs tragen seit 2018 eine
  Textebene, kein OCR nötig; s. „Welcher Extraktor“ unten),
- **ein LLM-Aufruf je Protokoll** → Metadaten, Anwesenheit und alle Beschlüsse
  als strukturiertes JSON (robust gegen leere Modell-Antworten).

### Welcher Extraktor

Seit 10/2026 liest **PyMuPDF** den Text von Protokollen, Vorlagen und Anlagen
(`council/anlagentext.py::pdf_seiten`). Zuvor fügte pypdf beim Auslesen
Leerzeichen in Wörter ein („de r“, „Arbei tsverträge“, „R atsherr“).
Viele PDF-Werkzeuge teilen Zeilen in zwei Textblöcke und positionieren den
zweiten Block neu, häufig mitten im Wort. Dazu gehört Ghostscript/PDF24,
mit dem die Fraktionsanträge erzeugt werden. pypdf deutet die neue Position
als Wortabstand, weil seine Breitenschätzung die Abstände im Blocksatz
nicht berücksichtigt.

Gemessen an 120 Dokumenten der Prod-Daten, je pypdf → PyMuPDF:

| Art | Wortrisse | nachgelagert |
|---|---|---|
| Protokolle (25) | 519 → 0 | TOP-Schnitt 201/211 → 201/211, Redner-Anker 756 → 781 |
| Vorlagen (40) | 46 → 0 | Ernte (Finanzen, Klima, Amt, Vorschlag) identisch |
| Anlagen (40) | 147 → 0 | Zahlen 987 von 1.012 an derselben Stelle |
| Haushalt (15) | 209 → 0 | — bleibt bei pypdf, s. u. |

Die drei Haushalts-Parser auf dem **Vorlagentext** liefern mit beiden dieselben
Zahlen: Nachbewilligungen 15/15, Spenden 15/15 samt Jahressummen, Kredite
12/12 (einziger Unterschied: „hinzug efügt“ → „hinzugefügt“ in einer
Zusammenfassung).

**Haushalts-Anlagen bleiben bei pypdf.** Rund zwanzig Schichten lesen den
gespeicherten Anlagentext mit Regexen, die auf pypdfs Zeilenbild abgestimmt
sind. `extraktor_fuer` erkennt sie wie `finanzquellen.finanz_anlagen_where` —
am Label oder am Titel der Vorlage. PyMuPDF ist optional (AGPL, steht nur in
`constraints.txt`); fehlt es, liest pypdf weiter und das Log sagt es einmal.

**Ligaturen.** Word legt beim PDF-Export aus Calibri eigene Glyphen für
„ti“, „ft“, „tt“ und „tf“ an und ordnet ihnen Buchstaben aus Latin Extended-B
zu: „städƟschen“, „WirtschaŌsplan“, „MiƩel“. Andere Schriften nehmen Ziffern
oder Satzzeichen („durchschni0liche“, „Wirtscha)splan“, „vermi<elt“). Betroffen
waren auf dev 20 von 6.779 Anlagen, darunter alle Quartalsberichte der
Beteiligungen. `anlagentext.ligaturen_reparieren` löst sie in `pdf_seiten` auf:
die vier Buchstaben immer, sobald ein Kleinbuchstabe danebensteht; Ziffern und
Satzzeichen nur, wenn genau eine Ligatur ein Wortstück ergibt, das im selben
Dokument richtig geschrieben steht, und nie in einer Adresse. Ein Trockenlauf
über den dev-Bestand fand 48 solche Stellen, alle richtig. Glyphen ohne
Zeichen („bestägt“) bleiben; die Belegprüfung fängt sie ab (s. Sitzungen,
Dossier). Den gespeicherten Bestand repariert `scripts/ligaturen_reparieren.py`
ohne Download und rückt die Seitenanfänge mit (Vorgabe: Trockenlauf,
`--schreiben` schreibt). Protokolle fasst es nicht an: An ihren Zeichen hängen
die Fundstellen der Wortbeiträge.

**Den Bestand neu lesen** übernimmt `scripts/pdf_neu_lesen.py`, als
Vorgabe im Trockenlauf: Es lädt, liest, vergleicht mit dem gespeicherten Text
und berichtet, ohne zu schreiben. Erst `--ausfuehren` schreibt, je Dokument
sofort und mit Fortschrittsdatei zum Fortsetzen. Nie überschrieben werden
Protokolle mit geänderter Seitenzahl oder schwächerem TOP-Schnitt, Dokumente,
die leer würden, solche mit denselben Wörtern in anderem Umbruch, OCR-Anlagen
und Haushalts-Anlagen.

Ein idempotenter Backfill hat den Bestand seit 2018 abschnittsweise
eingelesen. Der tägliche Lauf erfasst **neu veröffentlichte** Protokolle
und lädt die Volltexte der Vorlagen und Anlagen. Er prüft dabei auch die
letzten Wochen erneut.

## Im Web

**`/council` (Ratsinformationssystem)** hat zwei Tabs:

- **„Sitzungen & Tagesordnungen"** — die TOP-Suche über kommende und vergangene
  Sitzungen.
- **„Beschlüsse"** — Volltextsuche mit Filtern (Ausschuss / Datum / Ergebnis /
  Fraktion / Themenfeld), sortierbar auch nach **Wichtigkeit** („Wichtigste
  zuerst"). Bedeutende Beschlüsse tragen ein „Wichtig"-Zeichen.

### Suche nach Vorgängen

Hinter dem Schalter `suche-vorgaenge` zeigt die Suche eine Karte je Vorlage,
mit und ohne Konto (`/council`, `/suche`). Ausschuss und Rat stehen darin als
Stationen mit Tag und Ergebnis; jede führt zu ihrem Beschluss, die Karte zu dem,
der den Stand sagt. Ohne den Schalter bleibt es bei einer Karte je Beschluss.

**Was zusammengehört**, steht in `council/decision_groups.py`. Grundlage ist die
[Vorgeschichte über Nummern hinweg](/docs/sitzungen/#was-vor-und-nach-der-sitzung-liegt)
aus `council/matters.py`: die Vorlagennummer mit allen Fassungen, bei Anträgen
ohne Nummer Titel, Absender und Datum. Enger ist die Suche an drei Stellen:

- Reihen, die sich eine Nummer im Jahr teilen (Monatsberichte), gehören nur je
  Fassung zusammen.
- Nummern, die mehrere Punkte bündeln (der Haushalt mit den Wirtschaftsplänen der
  Betriebe), trennt der Titel.
- Titel ohne Nummer und ohne Datum bleiben einzeln; jeder ist ein neuer Bericht.
  Zu einer Vorlage mit demselben Titel gehören sie nur, wenn deren Beratung
  höchstens 16 Wochen entfernt liegt.

**Zählen und Blättern** rechnet das Backend über den ganzen Bestand:
`GET /api/council/decisions?group=matter` und
`GET /api/council/public-search?group=matter` liefern je Vorgang eine Zeile mit
`stations`, dazu `matters_total` (danach wird geblättert) und wie bisher `total`
(die Beschlüsse). Ohne `group` antworten beide wie zuvor, die App liest sie weiter.
Trifft ein Filter nur eine Station, führt die Karte zu dieser; die übrigen tragen
`matched: false` und stehen als „nicht im Filter“ da.

**Die Themenseite zuerst.** Passen die Suchwörter zu einer der gestalteten
Themenseiten, liefert die Antwort sie als `topic_page` (Bild, Titel, ein Satz).
`themenakten.page_for_search` vergleicht mit Titel, `aliases` und `search_terms`
der Seite. Ein Begriff passt am Wortanfang: „Stadion“ findet auch
„Stadionneubau“, „Marschwegstadion“ nicht.

Die Beschluss-Detailseite zeigt Abstimmung, Anwesenheit, „Aus der Vorlage",
das Anlagen-Dossier und Links zu den Original-PDFs; die Analyse rechnet daraus
u. a. Erfolgsquoten je Fraktion.

Der angezeigte **Wichtigkeits-Wert** (0–100) entsteht aus **zwei Hälften**: einer
regelbasierten Heuristik (`council/importance.py` — Geldbetrag, Umstrittenheit,
Verbindlichkeit & Gremien-Ebene, Länge des Beratungswegs) und der per LLM
bewerteten **Tragweite** (`council/impact.py`). Beide werden 50/50 gemischt,
sobald die Tragweite vorliegt. Fehlt eines der Heuristik-Signale, etwa ein
Eurobetrag oder eine Abstimmung, verteilt die Heuristik dessen Gewicht auf
die übrigen Signale. Das fehlende Signal geht nicht mit 0 ein. Die Beschluss-Seite schlüsselt beides
auf: den Punkte-Beitrag je Signal, die Tragweite mit ihrer Ein-Satz-Begründung
(„Warum wichtig: …") und den Mittelwert daraus.

Details, Gewichte und Rechenbeispiele: [Bewertungs-Scores](/docs/bewertungen/).

## Ausbau-Stand

Daten, Web-UI, Themen-Anbindung (Beschlüsse ↔ Nutzer-Themen mit Verify-Pass
und Benachrichtigung), Vorlagen & Anlagen sowie Beratungsfolge und
Personen-/Gremien-Stammdaten sind produktiv. Aus dem Abstimmungssatz der
Protokolle werden außerdem **Teilvoten je Fraktion** geparst
(`council_decision_votes`): wo die Niederschrift Gegenstimmen oder
Enthaltungen ausdrücklich einer Fraktion/Gruppe zuschreibt („bei Gegenstimmen
der Fraktion X"), steht das strukturiert in der Datenbank — konservativ, ohne
Zustimmung abzuleiten, Gruppen bleiben Gruppen. **Offen:** Redebeiträge
(stehen nicht im Ratsinfo), namentliche Abstimmungen je Person (existieren
dort nicht — mehr als der Abstimmungssatz gibt die Quelle nicht her).
