---
title: Frag den Rat
description: Frageanalyse, hybride Suche, Akten, Antworten mit Quellen und ausführliche Recherche in „Frag den Rat“.
---

„Frag den Rat“ beantwortet Fragen aus dem Bestand: Beschlüsse, Vorlagen,
Wortbeiträge, Pressemitteilungen der Stadt, laufende Beteiligungen und bei
Geldfragen der Haushalt. Die Antwort entsteht nur aus dem, was die Suche
gefunden hat, und nennt ihre Belege. Findet die Suche nichts Tragfähiges,
sagt die Antwort das.

Die Seite ist `/fragen`, der Endpunkt `POST /api/council/ask`. Er antwortet
als Ereignis-Strom: Schritte (`step`), die Quellen (`sources`), der Text in
Stücken (`token`), Folgefragen (`suggestions`) und am Ende `done` mit den
zitierten Beschlüssen. Web und App lesen denselben Strom.

**Der Suchweg** (seit 11/2026): Jeder Schritt meldet, was gerade passiert und
was dabei herauskam: „Beschlüsse durchsuchen“ und darunter „40 Beschlüsse
gefunden: …“, dann Lücken, Anlagen, Presse, Wortbeiträge, Akte, Haushalt, je
nachdem, welche Kanäle die Frage braucht. Die Texte baut der Server
(`council/search_trail.py`) und schickt sie im gewohnten `step`-Rahmen:
`text` öffnet einen Eintrag, `detail` ohne `text` ist das Ergebnis des
zuletzt geöffneten. `step` bleibt eine der drei Phasen `expand`, `search`,
`answer`, eine ältere App liest also weiter nur die Phase. Web und App
zeigen die Liste beim Warten und danach zugeklappt über der Antwort
(`components/suchweg.tsx`; in der App `SearchTrailView.swift`, die Regeln der
Rahmen in `SearchTrail.swift` im API-Paket). Ein Server ohne Suchweg bekommt
in beiden je Phase einen Eintrag ohne Ergebnis. Vorbild war der Ratsinformations-Chatbot der
Stadt Potsdam (siehe [Alternativen](/docs/alternativen/#ris-bot-potsdam)).

Einzelne Aspekte haben eigene Abschnitte auf der Seite
[KI-Pipeline](/docs/ki-pipeline/): die
[Rückfrage bei Fragen ohne Gegenstand](/docs/ki-pipeline/#frag-den-rat-wenn-die-frage-keinen-gegenstand-nennt),
die [Fachwörter](/docs/ki-pipeline/#frag-den-rat-die-fachwörter), die
[Geschäftsordnung](/docs/ki-pipeline/#frag-den-rat-die-geschäftsordnung) und
die [Quellen einer Geldfrage](/docs/ki-pipeline/#frag-den-rat-welche-quelle-eine-geldfrage-zieht).

## Der Weg einer Frage

```
Frage ─► Analyse ─► Suche ─► Zusatzquellen ─► Kontext ─► Antwort ─► Belege
            │                                              ▲
            └─ kein Gegenstand genannt ─► Rückfrage        └─ nur aus dem Kontext
```

**1. Analyse.** Ein kleines Modell (`COUNCIL_QA_EXPAND_MODEL`) macht aus der
Frage, bei Anschlussfragen samt Gesprächsverlauf, eine eigenständige Fassung
und liefert Suchbegriffe, den Fragetyp, eine gegebenenfalls genannte Partei
und die Einschätzung, ob die Frage einen Gegenstand nennt
(`council/qa.py::analyse_query`). Parallel erkennt die Anwendung ohne
Modell eine Ratsperson (`finde_person`), einen Ort aus dem
[Ortskatalog](/docs/adr/0009-zentraler-ortskatalog/) (`finde_ort`), eine
bestimmte Sitzung (`finde_sitzungen`) und bekannte Themen
(`finde_entitaeten`). Diese Erkennung hat Vorrang vor dem Modell.

Eine Sitzung erkennt die Anwendung am Tag („am 14.12.2026“), an „die letzte“
oder „die nächste Sitzung“, am Monat oder an der Woche („im Verkehrsausschuss
im Dezember“) und an „die erste Sitzung des neuen Rats“
(`council/session_periods.py`). Ihre Beschlüsse kommen dann vollständig in den
Prompt. Ohne Protokoll kommt die ganze Tagesordnung, bei Ratssitzungen mit den
vorläufigen Ergebnissen aus der Übertragung, dazu die Pressemitteilungen, die in
den zwei Wochen danach über die Sitzung berichten (`qa.session_releases`): Auf
der Tagesordnung steht nur der Vorschlag, und der Rat ändert ihn manchmal. Von
den ähnlichsten Beschlüssen bleiben dann nur frühere Stationen der Vorlagen, die
auf der Tagesordnung stehen. Nennt die Frage neben Gremium und Monat ein Thema,
gilt sie als Themenfrage.

„Was hat der Rat dieses Jahr beschlossen?“ nennt nur ein Jahr und keinen
Gegenstand. Für das laufende und das vorige Jahr wählt dann `qa.council_year`
die gewichtigsten Ratsbeschlüsse des Jahres aus, ohne Ähnlichkeitssuche, und der
Prompt nennt den Stand: bis zu welcher Ratssitzung die Protokolle ausgewertet
sind, wann der Rat danach noch tagte und welche vorläufigen Ergebnisse es dazu
gibt. Hat das laufende Jahr noch keine ausgewertete Ratssitzung, sagt die Antwort
das und blickt auf das vorige Jahr zurück. Ein Wort, das ein Gegenstand sein
könnte, genügt für den üblichen Weg (`session_periods.year_in_review`).

Nennt die Frage einen Ort aus dem Katalog, beschränkt die Suche die
Treffer auf diesen Ort. Vektor- und Volltextsuche holen dann die besten
Treffer **im** Ort, nicht die besten der ganzen Stadt, die zufällig auch dort
liegen.

Nennt die Frage außer dem Ort kein Thema („Was plant die Stadt für die
Innenstadt?“, „Welche Projekte gibt es in Osternburg?“), ist sie ein
**Ortsüberblick** (`place_overview_question`). Dann ordnet kein Reranker:
Eine Frage ohne Thema ähnelt am meisten den Titeln, die den Ortsnamen tragen,
und das waren bei der Innenstadt vier Beratungen eines Programms von 2021.
`select_place_overview` fasst die Beschlüsse des Orts zu Vorgängen zusammen
(Grundakte, Vorlage, Titelkopf oder Projekt-Entität) und wählt die zwölf
gewichtigsten nach Wichtig-Wert und Frische, je Vorgang höchstens zwei
Beschlüsse. Die Akte entfällt: Sie vertieft einen Vorgang, der Überblick
braucht viele.

**2. Suche.** `council/embeddings.py::hybrid_search` vereinigt drei
Kandidatenmengen:

- Vektor-Treffer zur erweiterten Frage über die Beschlüsse,
- Treffer in den Textstücken der Vorlagen (Sachverhalt und Begründung),
  abgebildet auf deren Beschlüsse,
- Volltext-Treffer (BM25 über SQLite FTS5, siehe
  [ADR 0005](/docs/adr/0005-sqlite-fts5/)).

Ein Cross-Encoder (`COUNCIL_RERANK_MODEL`) ordnet sie gegen die
**ursprüngliche** Frage. Die Paare, die er bewertet, enthalten neben Titel und
Kurzfassung auch Beschlusstext und Vorlagen-Auszug. Vorher bewertete er
Volltexttreffer ohne den zugehörigen Vorlagentext, auch wenn nur dieser mit
der Frage übereinstimmte. Anschließend gewichtet die Anwendung bei Fragen
zum aktuellen Stand jüngere Treffer stärker (`recency_boost`) und begrenzt
Serien wortgleicher Beschlüsse desselben Gremiums (`serien_deckel`).

Embeddings und Reranker laufen lokal (fastembed, ONNX; siehe
[ADR 0003](/docs/adr/0003-fastembed-statt-torch/)). Fehlt der Reranker,
verwendet die Suche die Reihenfolge der Vektortreffer. Ist fastembed nicht
verfügbar, dient die Stichwortsuche als Fallback.
`COUNCIL_RETRIEVAL_KLASSISCH=1` stellt die Suche ohne Vorlagenabschnitte
wieder her. Die Einstellung wirkt ohne Neustart.

**3. Zusatzquellen.** Je nach Frage kommen dazu: Wortbeiträge aus den
Protokollen, Zusagen der Verwaltung, Pressemitteilungen der Stadt, Anlagen
(Gutachten, Konzepte), laufende Bauleitplan-Beteiligungen, die
Geschäftsordnung bei Verfahrensfragen, der Haushalts-Bestand bei Geldfragen
und, hinter dem Schalter `andere-staedte`, Funde aus dem
[Städte-Speicher](/docs/andere-staedte/). Welche Haushalts-Quelle eine
Geldfrage zieht, entscheidet der Wortlaut der Frage und nicht der Fragetyp
des Modells.

**4. Kontext.** Vor dem Antwort-Modell steht, was der Code über den Fund
weiß: wie tragfähig er ist (`beleglage`), wie alt der jüngste Beleg ist und ob
der Rat seitdem getagt hat (`aktenstand`), welche Station einer Vorlage von
einer neueren überholt wurde (`markiere_veraltete`) und was nach dem jüngsten
Beschluss noch auf Tagesordnungen stand (`seither_block`). Der Anlass war
eine echte Frage zu einem Baugebiet: Die Antwort erzählte einen Stand von
Oktober 2018 als Gegenwart, weil der Prompt zwar das heutige Datum kannte,
aber nicht das Alter seiner Belege.

**5. Antwort.** Das Antwortmodell (`COUNCIL_QA_MODEL`) streamt den Text
und zitiert Beschlüsse mit ihrer Kennung. `resolve_citations` löst die
Kennungen auf und verwirft jede, die nicht im Kontext stand. Grafiken zu
Zahlen entstehen aus Rohreihen des Stores (`geld_grafik`), nie aus dem Modell.
Bricht der Stream ab, erzeugt der Fallback die Antwort in einem Stück.

Manche Fragen brauchen kein Modell: „Was wurde zuletzt beschlossen?“ zu einem
Ort (`latest_place_answer`) oder eine Sitzung, zu der es noch kein Protokoll
gibt (`sitzungs_leer_text`), beantwortet der Code.

## Stufen hinter Schaltern

Änderungen an der Suche gelangen mit einem
[Feature-Schalter](/docs/referenz/feature-schalter/) in die
Produktionsumgebung. Dort prüft Ratslotse sie anhand des Gold-Sets, bevor
sie als Standard aktiviert werden. Die Bedingung steht pro Schalter im
Register.

### Themen als Suchhinweis

Schalter `suche-ausbau`. Die Analyse wählt Themen auch dann, wenn die Frage
sie nicht wörtlich nennt (`qa.themen_kandidaten`). Die Beschlüsse dieser
Themen gehen als Hinweis in die Suche. Ein wörtlich genannter Ort filtert zusätzlich auf die
Beschlüsse des gleichnamigen Themas.

### Nachrecherche

Schalter `nachrecherche`. Nach der ersten Suche sieht ein kleines Modell auf
die Titel der Treffer und fragt: Fehlt etwas, wonach die Frage fragt? Dann
sucht der Code bis zu dreimal gezielt nach (`qa.nachrecherche_anfragen`,
`embeddings.nachsuche`) und sortiert die Funde nach ihrem Wert in die erste
Liste ein. Nicht bei Sitzungsfragen: Dort ist die Sitzung aufgelöst, nicht
gesucht. Und nicht, wenn das Nachschlagen folgt (nächster Abschnitt): Dort
hält das Antwort-Modell selbst die Frage gegen die Treffer.

### A press release about the very subject

What the city tells its residents (waste collection, closures, opening hours)
often has no decision behind it. Two things went wrong with such questions: the
analysis did not always switch the press search on, and of a release the prompt
showed the first 280 characters. "Was ändert sich 2027 beim Gelben Sack?"
therefore began with "keine aktuelle Änderung gefunden", and only then listed
the changes.

Now a release of the last twelve months whose **title names the subject of the
question** always joins (`qa.press_naming`): every noun of the question and at
least two of its words, matched from the start of a word and without umlauts
("Säcke" meets "Sack"). The newest two go
into the prompt with up to 2,400 characters of text, and the evidence counts as
solid. One shared word is not enough ("Stadtmuseum schon fertig?" would meet
roadworks "Am Stadtmuseum"), and a question about a past year gets nothing.
All other releases keep their opening, marked with "…", and the prompt says
that nobody may conclude from it what the release does not say.

### Nachschlagen vor der Antwort

Flag `frag-nachschlagen`. The first search guesses once what a question needs.
Where it misses (a figure in the draft budget, the seats of one councillor, a
template the council has not decided yet), the answer used to say that nothing
was found. With the flag the answer model holds the question against the
context first and looks up what is missing before it writes
(`council/qa_agent.py`). When the context is enough, it answers at once.

| Tool | What it fetches |
|---|---|
| `search_decisions`, `search_speeches`, `search_press`, `read_press`, `read_session`, `follow_matter`, `read_debate` | the searches of the deep research (see [Nachfassen](#nachfassen)) |
| `read_decision`, `read_template`, `read_attachment` | one decision with its template, one template, one attachment in full |
| `search_open_templates` | templates of the last 120 days and of coming sessions without minutes, searched in title and text; each says what is known about its outcome (still to come, decided according to the broadcast, or open) |
| `search_attachments` | passages in the whole text of the attachments, newest version first; only with the flag `anlagen-stellen` and a built index |
| `committee_seats` | who sits in which committee |
| `budget_search`, `budget_series`, `budget_document` | the budget: search, figures over the years, whole tables |

**What it costs in time.** A round of the model takes about 1.3 seconds; the
searches take as long as the cross-encoder needs, about 28 ms per pair of
question and text on the server. Three things keep the wait short:

- The searches hand over what the model would read next: the closest decision
  with a passage of its template, the first template in full when its title
  names the search, and up to two press releases whose title does — also those
  the prompt only shows the opening of. That saves a round.
- A template whose session is over says itself whether a press release
  followed, so nobody searches for the outcome.
- The rules ask for everything needed in one round instead of one call after
  the other.

At most eight calls in five rounds, and no new call after 15 seconds. The last
round offers no tools, so the loop always ends in an answer. If a model call
fails, the router writes the answer from the first context, as without the
flag.

**No gap and no bare claim without a look.** Before anything was looked up, an
answer that opens with "nicht gefunden" and a short answer without a single
source are dropped unseen, and the next round has to use a tool. Without this
the model gave the population of Bremen from memory.

**What the reader sees.** Every call is a line of the search trail with its
result. What the loop finds becomes a source: decisions, speeches and press
releases join the lists; templates without a decision, attachments, budget
papers and committee pages become `[A<n>]`. The `sources` event therefore comes
a second time, right before the first word of the answer, and replaces the
first. Text that turned out to be a remark before another call is taken back
with an empty `replace`.

It does not run for the "simpler" button, for questions outside the archive
and where the code answers itself. The counter `ai_lookup` says how often an
answer needed it; the names of the tools stand in the timings of the answer,
their arguments nowhere.

### Debatten im Prompt: wenige und die richtigen

Schalter `kontext-diaet`. Ohne ihn bekommt das Antwort-Modell alle gefundenen
Wortbeiträge, 50 bis 98 je Frage. Mit ihm höchstens 24, und die Aussprache zu
den Beschlüssen im Prompt zuerst (`qa.debatten_diaet`). Gemessen wird am
Gold-Set, wie oft etwas „im Prompt, aber weggelassen“ war.

### Tabellen in der Antwort

Schalter `antwort-tabellen`. Ohne ihn verbietet der Antwort-Prompt Tabellen.
Mit ihm darf das Modell eine Markdown-Tabelle schreiben, wenn es mindestens
drei gleichartige Einträge mit je zwei Angaben nebeneinanderstellt, etwa
Termine oder Beträge nach Jahren (`qa.TABELLEN_REGEL`): höchstens eine,
höchstens vier Spalten, das Zitat in der Zeile, die es belegt, eine
Zahlenspalte ohne „rund“ und mit einer Einheit. Das gilt für Fragen aus dem
Web (`X-Client` fehlt) und aus App-Ständen, die `tables: true` mitschicken;
ältere App-Stände bekommen weiter Fließtext.

Der Server liest die Tabelle nach der Antwort aus dem Text und rechnet ihre
Lesehilfen wie beim Tabellen-Baustein der Recherche
(`report_table.analyse_answer`): ist die erste Spalte Zeit, Abstand und
Veränderung zwischen zwei Zeilen, dazu kleinster und größter Wert je Spalte.
Sie kommen als `table_analysis` im `done`-Ereignis, eine je Tabelle in
Lesereihenfolge, und stehen auch im gespeicherten Gespräch. Web
(`AntwortText`, `lib/antwort-tabelle.ts`) und App (`CitedAnswerText`,
`questionAnswerTable`) schneiden die Tabellen genauso wie der Server und
prüfen Zeilen- und Spaltenzahl, bevor sie eine Lesehilfe zeichnen. Das
Vorlesen im Web macht aus jeder Zeile einen Satz. Der Zähler
`ai_answer_table` sagt, wie oft eine Antwort eine Tabelle hatte.

## Die Akte

Eine Frage betrifft fast immer einen Vorgang über Jahre: Antrag, Vorberatung,
Ratsbeschluss, Bericht, Protokollnotiz. Die Suche nach ähnlichem Text findet
davon nur, was der Frage ähnlich **klingt**. Die Aussage der Verwaltung zum
Spielplatz am Schlossplatz stand unter dem Tagesordnungspunkt
„Spielleitplanung“ und lag auf Vektor-Rang 310.

**Grundakten** (`council/matters.py`) halten fest, was zusammengehört,
unabhängig davon, wie es klingt. Sie entstehen ohne Sprachmodell, nur über
harte Schlüssel:

1. **Vorlagennummer.** `26/0396`, `26/0396/1` und `26/0396/12` sind eine Akte,
   samt den Beschlüssen aller Gremien, der Beratungsfolge, den
   Tagesordnungspunkten und dem Vorlagen-Text.
2. **Titelkern.** Anträge ohne Vorlagennummer und ihr späterer Bericht tragen
   denselben Kern und landen zusammen.
3. **Teilabstimmungen** gehören zum Beschluss ihres Tagesordnungspunkts.
4. **Wortbeiträge und Protokollnotizen** hängen über Sitzung und Punkt an
   ihrem Beschluss.
5. **Verweise** einer Vorlage auf eine andere werden als Kante gespeichert,
   nicht zusammengelegt. „vgl. 22/1006“ kann Fortsetzung oder Seitenblick sein.

Formalien und Sammelpunkte bekommen keine Akte.

### Akten-Suche

Schalter `akten-suche`. Die besten Treffer der Suche bestimmen die Akte, und
aus ihr kommt zusätzlich, was die Antwort braucht (`council/akte_suche.py`).
Ausgewählt, nicht alles: Eine Akte hat im Schnitt 28 Beschlüsse und 260
Wortbeiträge.

- **Beschlüsse:** die neuesten der Akte. Bei einer Frage nach dem Stand ist
  die letzte Station die Antwort, und genau die verlor gegen ähnlicher
  klingende ältere Treffer.
- **Wortbeiträge:** die der Frage nächsten und dazu immer die jüngsten
  Aussagen der Verwaltung. Zusagen und Protokollnotizen sind kurz und
  nüchtern und verlieren jedes Ranking.
- **Pressemitteilungen:** die neuesten der Akte.

Die Akte ergänzt die bisherigen Kanäle, sie ersetzt sie nicht. Sie bleibt
aus, wenn die Frage eine Sitzung, eine Ratsperson oder das Verfahren meint:
Dort ist nicht nach einem Vorgang gefragt.

### Zeitleiste

Schalter `akten-zeitleiste`, wirkt nur zusammen mit `akten-suche`. Das
Antwort-Modell bekommt den Vorgang als datierte Zeitleiste samt angekündigter
Stationen, erzählt ihn in zeitlicher Folge und nennt den aktuellen Stand.
Lässt die Antwort den Stand aus, hängt der Server ihn an. Unter der Antwort
stehen der Verlauf und die Eckdaten: Abstimmung, Betrag, Stand, nächster
Termin.

`council/datenpruefung.py` prüft die Akten täglich auf Konsistenz.
Verstöße meldet der tägliche Überwachungsjob
([Herzschlag](/docs/betrieb/#der-herzschlag)).

### Kuratierte Themenakten

Schalter `themenakten` (auf Prod standardmäßig aus; wirkt zusammen mit
`akten-suche`, für Zeitleiste, „Zuletzt“ und Eckdaten zusätzlich mit
`akten-zeitleiste`). Für große, über mehrere Jahre und Projektbezeichnungen
laufende Vorgänge — als erster Pilot der Stadionneubau an der Maastrichter
Straße — ergänzt `council/themenakten.py` die automatische Verknüpfung um eine
dauerhaft gepflegte, überprüfbare Konfiguration im Code.

- **Quellenumfang und Aktualisierung:** Regeln über Projekt-Entitäten und
  Titelmuster werden bei jedem Neuaufbau der Grundakten
  (`council/matters.py::build`) automatisch neu berechnet und in
  `council_curated_dossier_matters` sowie `council_curated_dossier_items`
  gespeichert. Dauerhafte manuelle Ein- und Ausschlüsse über stabile
  Grundakten-Schlüssel und Presse-IDs überleben jeden Neuaufbau. Im
  Web-Request-Pfad wird bei fehlender Materialisierung nicht blockierend neu
  berechnet, sondern sauber auf die normale Akte zurückgefallen.
- **Teilthemen und harte Abgrenzung:** Jede Quelle wird einem Teilthema
  zugeordnet (etwa Bauleitplanung/Verkehr, Finanzierung/EU-Beihilfe,
  Bürgerbegehren, Gesellschaften, Sachstandsberichte). Namensvettern und
  Nachbarvorhaben (wie LzO, Straßenumbenennungen oder das Marschwegstadion)
  werden sowohl im Bestand als auch auf Frageebene und im Standard-Rückfall
  hart ausgeschlossen; enge Aktivierungsregeln verhindern Fehlgriffe bei
  anderen Themen (z. B. Bürgerbegehren Baumschutzsatzung, allgemeines
  EU-Beihilferecht).
- **Gezielte Auswahl bei großen Akten:** Statt den Kontext mit monatlichen
  Sachstandsberichten oder Jahresabschlüssen zu füllen, wählt
  `council/akte_suche.py` bei aktiver Themenakte gezielt nach gefragtem
  Teilthema, zentralen Meilensteinen, jüngsten nicht-routinemäßigen Stationen,
  Beiträgen nach dem letzten Ratsbeschluss (z. B. Einwohnerfragen) und
  fragebezogenen Auszügen langer offener Vorlagen und Pressemitteilungen aus.
  Alle übrigen Fragen nutzen unverändert die normale Akten-Suche.

### Topic pages without a dossier

`/council/thema?slug=<entity slug>` exists for every recognised place, project
and organisation. `GET /api/council/entity/{slug}` returns what the page shows
ready to render; `council/topic_page.py` computes it from the stored decisions,
without a model call:

- `matters`: one entry per matter instead of one per deliberation. Decisions
  belong together by template (`store_akten.py::matter_by_decision`); repeated
  motions without a template are merged by their title stem.
- `highlights`: at most three decisions with a summary and an importance score
  of at least 55, only for topics with eight or more matters. The window is the
  last six years; with fewer than two hits it is the whole time
  (`since: null`). Routine business (annual accounts, budgets, business
  plans, formal discharge) is left out.
- `intro`: the first sentences of the description and the rest separately.

A question asked from such a page via `POST /api/council/ask` carries the topic
name in the screen context, so "hier" means this topic. The search
(`GET /api/council/decisions`) names matching topics in `topics` — only with
search words, on the first page and without filters.

### Curated topic pages

Flag `themenseiten` (off by default on prod; requires a materialized dossier
built by `council/matters.py::build`). Each curated dossier in
`council/themenakten.py` defines a canonical `page_slug` (for the pilot,
`stadion-maastrichter-strasse`) so the public topic page lives on the existing
entity route `/council/thema?slug=<page_slug>` without introducing a new URL.

- **Public endpoint (`GET /api/council/themenakte/{key}`):** Accessible to
  guests and crawlers just like `GET /api/council/entity/{slug}`. Returns 404
  when `themenseiten` is off, the key is unknown, or the dossier has not been
  materialized (`council/themenakten.py::load_dossier` with
  `allow_compute=False`). Delivers ready-to-render metadata (`key`,
  `page_slug`, `title`, `description`, `stand`, counts), the years of the topic
  (`zeitstrahl`: what happened outside the council and in it — the council's
  side from `stations` ⊂ `key_matter_keys`, with the authoritative decision
  per matter via `_primary_decision` and its outcome), what every party
  answered to the curated questions (`fraktionen`), the chapters with their
  sources, uncapped subtopic lists of public decisions, open templates and
  press releases, and curated `beispielfragen`. The outline on the map is
  drawn by hand (`site`) or taken from the city's development plans
  (`site_plan`, table `council_bplan_outlines`).
  Non-public agenda items and non-public deliberations (`is_public = 0`) are
  excluded. No LLM calls are performed.
- **Linking metadata:** `GET /api/council/entity/{slug}` and
  `GET /api/council/decision/{decision_id}` expose an optional `themenakte`
  object (`key`, `title`, `page_slug`) looked up directly from the materialized
  dossier tables (`council_curated_dossier_matters`,
  `council_curated_dossier_items`), or `null` when the flag is off or the
  record does not belong to a materialized dossier. Related entities in
  `entity_slugs` keep their own pages and link to `page_slug`.
- **Pinned Lotti context:** When an authenticated user asks a question via
  `POST /api/council/ask` from `/council/thema` with a dossier's `page_slug`
  (and `themenseiten`, `themenakten` and `akten-suche` are active),
  `council/akte_suche.py::material` and `council/akte_suche.py::kern` receive
  `dossier_key` pinned directly, so neutral questions and follow-ups without
  the project name still use the full dossier. Questions matching
  `is_excluded_query` (e.g. Marschwegstadion or LzO) remain unaffected. Both
  `council/page_context.py::entity_lines` and `council/qa.py::screen_block`
  include the dossier's title, description and milestones in the page context.
- **The page's own question block (`screen.surface == "page"`):** Here the
  documents are fixed, so the general analysis (search variants, research
  plan) is replaced by a two-step topic-page analysis in
  `council/qa.py::analyse_topic_question`. First, OpenRouter's Decisions API
  (`council/qa.py::TOPIC_DECISION_MODEL`, feature `qa_topic_decision`, under
  the named US/ZDR exception in
  [ADR 0002](/docs/adr/0002-dsgvo-provider-routing/#addendum-21122026-named-us-exception-for-topic-page-question-judgement))
  judges `zum_thema`, `typ`, `eng`, and `unklar` in one fast call. Measured
  21.12.2026 with `eval/run_themenseite_zuordnung.py` on 100 hand-labelled
  cases: 0.2 s instead of 1.0 s (median), the same judgement as the LLM
  analysis in all 100 (both miss four borderline sub-subjects and one
  namesake), and 79 of 100 questions decided without the LLM call. First word
  after 1.9 s instead of 3.1–3.8 s (median of twelve questions, two runs each
  on the same local backend). When
  that call is undecided, marks the input as unclear, classifies it as a
  `party` question (which needs the party name extracted), or fails, the short
  LLM analysis takes over (prompt `qa_analysis_topic_page`, reasoning off):
  standalone question, terms, kind, `eng`, and whether the question means the
  topic at all (measured 21.12.2026 on nine questions across the four pages:
  first word after 2.3 s instead of 4.6 s median; 2.0–4.9 s against 3.1–7.6 s).
  `eng` (answer in two or three sentences) is meant for a question after one
  date, one number, one name or a yes/no. Until 22.12.2026 its wording let
  almost every “Was wurde gefunden?” through; against the general analysis on
  95 questions, 13 answers were cut short that the question page gives in
  full, with the present wording 2. The “Zuletzt” sentence is only appended
  there when the question asks for the state or the course (`typ` =
  `history`): the page shows both right above the field.
  Both steps produce a valid decisions-only plan; press releases and speeches
  come from the dossier. If both steps fail, the general analysis takes over. A
  question about another subject — judged by the model, or matching
  `is_excluded_query` — is not answered there: the stream ends with one
  sentence and `done.other_topic: true`, nothing is stored, and the page offers
  the question page with the question carried over (activity
  `themenakte_question_other`). Lotti's window on the same page is unchanged
  and answers anything.

## Ausführliche Recherche

Für Fragen, die mehrere Seiten brauchen, gibt es den Bericht
(`web/backend/app/deepresearch.py`, Endpunkte unter
`/api/council/deep-research`). Der Unterschied zur normalen Frage: Die
Recherche läuft in einem Hintergrund-Thread **weiter**, wenn die Verbindung
abbricht, etwa beim Tabwechsel oder beim Zuklappen des Laptops. Beim erneuten
Verbinden erhält der Client alle bisherigen Stream-Ereignisse erneut.
`deep_research_jobs` speichert den fertigen Bericht über einen Neustart des
Servers hinweg.

Ein Job zerlegt die Frage in drei bis fünf Teilfragen (`qa.deep_zerlege`).
Für jede Teilfrage sucht und liest er zuerst die Zusatzquellen je Kanal und
dann die vollständigen Vorlagenauszüge. Er streamt den Bericht. Jedes Ereignis
enthält die Laufzeit, Fortschrittsereignisse zusätzlich eine geschätzte
Restzeit. „Abbrechen“ wirkt vor dem nächsten Such- oder Modellschritt.
Ergebnisse fertiger Teilfragen bleiben für einen Teilbericht verfügbar.

Das Tageslimit beträgt fünf Recherchen pro Konto. Ratslotse rechnet eine
Recherche an, sobald es den ersten Berichtstext sendet. Ein davor
gescheiterter Versuch zählt nicht. Für den Bericht gilt
`COUNCIL_DEEP_MODEL`. Bleibt die Einstellung leer, verwendet Ratslotse
das Modell für die normale Antwort. Für Konten mit dem Recht
`premium_models` nutzt Ratslotse `COUNCIL_DEEP_PLUS_MODEL`. Das Tageslimit
gilt für beide Modelle
(siehe [Rollen und Rechte](/docs/referenz/rollen-rechte/)). Ohne Einwilligung
ins Speichern löscht `scripts/speicherfristen.py` eine Recherche sieben Tage
nach ihrem letzten Stand.

### Nachfassen

Schalter `recherche-agentisch`. Nach der ersten Suche hält ein Modell das
Gefundene gegen die Frage und die Teilfragen und benennt, was fehlt: eine
Station des Vorgangs, der Stand nach dem jüngsten Beleg, eine Zahl, die
Begründung aus der Debatte, eine Zusage der Verwaltung. Es schließt die Lücken
mit Werkzeugen (`council/research_agent.py`):

| Werkzeug | Was es holt |
|---|---|
| `search_decisions` | Beschlüsse und Vorlagen zu einer gezielten Suchfrage |
| `search_speeches` | Wortbeiträge samt der Beschlüsse, zu denen sie gehören; mit `speaker` die Beiträge einer Person |
| `search_press`, `read_press` | Pressemitteilungen erst als Liste (Datum, Titel), dann die ausgewählten |
| `read_session` | alle Beschlüsse einer Sitzung (Gremium und Datum); ohne Protokoll die ganze Tagesordnung, mit vorläufigen Ergebnissen aus der Ratsübertragung |
| `follow_matter` | die übrigen Stationen eines Vorgangs aus der Akte |
| `read_debate` | die Aussprache zu einem Beschluss |
| `read_template` | die Stelle einer Vorlage, an der die Stichwörter stehen |

Höchstens zehn Aufrufe in sechs Runden; was dazukommt, ist gedeckelt, und
derselbe Aufruf läuft nicht zweimal. Jeder Aufruf trägt einen Satz, warum
gesucht wird. Er geht als `step` in den Strom des Jobs (`text` öffnet einen
Eintrag, `detail` ist sein Ergebnis), die Recherche sagt also im Fenster, was
sie gerade tut.

Den Bericht schreibt weiter `qa.deep_bericht_stream` aus dem erweiterten
Material. Von den Notizen der Schleife geht nur in den Prompt, was trotz Suche
offen blieb. Ihre Befunde bleiben draußen: Sie sind eine Auswahl aus einer
Kurzliste, und mit ihnen im Prompt richtete sich der Bericht an ihnen aus und
ließ Wichtigeres weg (gemessen am 29.11.2026). Das Modell stellt
`COUNCIL_RESEARCH_AGENT_MODEL`.

With the flag `anlagen-stellen` three tools for attachments join (next
section): `search_attachments` searches passages in the whole text of all
attachments, `attachment_outline` shows the chapters of one attachment,
`read_attachment` searches inside one attachment. What they find goes into the
report as a source of its own, `[A<n>]`, at most six passages.

Gemessen wird mit `scripts/eval_deep_gold.py --agent`: `--nur-material` zählt
nur die Belege im Material (ohne Bericht und Richter), `--gepaart` schreibt
aus demselben Lauf zusätzlich den Bericht ohne das Nachgefasste. Zwei getrennte
Läufe eignen sich dafür nicht, weil schon die Zerlegung die Suche um mehrere
Belege schwanken lässt.

### Stellen in Anlagen

Flag `anlagen-stellen`. The old attachment channel (`embeddings.search_anlagen`)
embeds the first eight chunks of each attachment, about 8,700 characters: a
fifth of the attachment text, and of a 650,000-character report its cover and
table of contents. What stands on page 40 it cannot find.

The passage index (`council/attachment_passages.py`) holds the **whole text**:

- every attachment split along its chapters into passages of about 900
  characters with page and chapter; running heads and footers go, the table
  of contents becomes the outline, a sheet of numbers carries its table
  caption; the same text attached to several
  templates is in it once (`council_attachment_docs`,
  `council_attachment_doc_ids`, `council_attachment_passages`);
- a full-text index over the passages (`council_attachment_passages_fts`);
- a **card** per attachment (title, template, outline) as a vector;
- optionally vectors per passage as int8, cut to the 128 tokens the
  embedding model reads (windows of 380 characters). Off: measured on the
  gold they find no more than full text and cross-encoder, and cost hours of
  embedding, 360 MB on disk and 1.5 GB of memory.

The search runs in two stages. First the attachments: cards, full text (the
question and the research's expanded terms), merged by rank; the cross-encoder reads the best passage of each of the top
30 and ranks along. Then the passages inside the eight chosen attachments: two
full-text queries (the question alone, the question with the terms), taken
in turns and ordered by the cross-encoder; the passages next to the eight best
are read as well; a floor drops passages it scores
below −1. Citizens' letters
and weighing tables only come in when the question asks for objections. The
report gets eight passages, each a source of its own with page, chapter and
year.

Of a statute, a tariff or a yearly report the holdings carry every version
since 2006, worded alike. Templates whose titles are the same apart from year
and procedure, or that name the same statute, count as versions of one paper:
the newest versions join the chosen attachments, and where a newer and an
older passage both answer the question, the newer one goes first. A question
that names a year or asks how things used to be is left alone.

Built by `scripts/attachment_passages.py` (resumable, in batches, steps aside
for a deploy): text, full text and cards in about 25 minutes for the whole
holdings (about 500 MB in the database); the passage vectors only for
measuring, with `--vektoren`, in hours. Both run by hand;
where the index is built, `weekly_enrich` then adds what is new or changed. The
nightly mirror keeps it on dev and rebuilds its full text. Measured with `eval/anlagen_stellen.py
miss-alle` (passage recall on the gold) and `scripts/eval_anlagen_antworten.py` (two
reports from the same material, only the attachment block differs).

### Bericht aus Bausteinen

Schalter `recherche-bausteine`, nur für Konten mit `premium_models` (Rolle
„Recherche Plus“; auf Prod tragen sie seit 03.12.2026 alle Ratsmitglieder
zusätzlich). Statt eines Berichts in fester Form (Überblick, dann
Beschlusslage · Kosten · Debatte · Wie es weitergeht) wählt ein Modell die
Form nach der Frage und füllt sie in **einem** Aufruf
(`council/report_plan.py::write_oneshot`, `_feature="deep_oneshot"`):

| Baustein | wofür |
|---|---|
| `answer` / `verdict` | Kernantwort oder Ja/Nein-Urteil vorneweg |
| `figures` | ein bis vier Kennzahlen mit Stand und Beleg |
| `timeline` | ein Verlauf mit Datum |
| `agenda` | eine Sitzung, Punkt für Punkt mit Ergebnis |
| `positions` | wer wo steht, mit Haltung (nur wenn ausdrücklich belegt) |
| `table` | Werte zum Vergleichen |
| `section`, `next_steps`, `gap` | Fließtext, was ansteht, was die Unterlagen nicht hergeben |
| `procedure` | Verfahrensstand einer Vorlage oder eines Bebauungsplans, aus der Datenbank |
| `vote` | wie über einen Beschluss abgestimmt wurde, aus der Datenbank |

Bei `procedure` und `vote` nennt das Modell nur einen Beschluss
(`{"beleg": "[21913]"}`), den Rest füllt `council/report_facts.py` aus der
Datenbank. So kann das Modell keine Termine, Ergebnisse oder Stimmen erfinden
oder vertauschen. Der Verfahrensstand einer Vorlage besteht aus den
Beratungen in `council_deliberations` mit dem Ergebnis aus den Beschlüssen und
den noch geplanten Terminen aus der Beratungsfolge im Vorlagentext. Das
Ratsinfo führt nur Stationen mit Sitzung, den nicht öffentlichen
Verwaltungsausschuss nie. Bei einem Bebauungsplan sind es die fünf
Verfahrensschritte (Aufstellung, frühzeitige Beteiligung, Veröffentlichung
des Entwurfs, Satzungsbeschluss, Inkrafttreten) aus den Beschlusstiteln,
`council_bplan_outlines` und `council_beteiligungen`. Damit der Text dem
Baustein nicht widerspricht, steht der Verfahrensstand der ersten passenden
Beschlüsse schon in den Unterlagen des Modells. Ohne diese Zeilen schrieb es
am 04.12.2026 „Veröffentlichung nicht dokumentiert“ direkt unter einen
Baustein, der die laufende Beteiligung zeigte. Die Tagesordnung bekommt zu
jedem Punkt mit genau einem Beleg das Ergebnis und die Abstimmung aus der
Datenbank.

Eine Tabelle bekommt ihre Lesehilfen ebenfalls im Backend
(`council/report_table.py`, Feld `daten.auswertung`): Ist die erste Spalte
Zeit (Jahre oder volle Daten in einer Richtung), steht je Zeile der Abstand
zur Zeile davor („+4 Jahre“) und je Zahlenspalte die Veränderung vom älteren
zum neueren Wert („+70 Pkt.“), dazu die Zeilen mit dem kleinsten und größten
Wert einer Spalte. Gerechnet wird mit genau den Zahlen, die in den Zellen
stehen, ohne zu runden; die Differenz zweier Prozentwerte heißt Punkte.

Wörtliche Zitate und eine Liste zum Nachlesen gab es kurz als eigene
Bausteine. Das Modell wählte sie aber nur, wenn die Frage ausdrücklich danach
fragte. Zitate sind außerdem Wiedergaben aus dem Protokoll, kein Wortlaut, und
die Liste zum Nachlesen doppelte die Quellen.

Jeder Baustein ist Daten mit einer Markdown-Fassung. Die Web-App zeichnet die
Bausteine als eigene Komponenten (`components/bericht-bausteine.tsx`): das
Urteil als Schlagzeile mit Zeichen, Kennzahlen als Kacheln, die auf ihren
Wert hochzählen, den Verlauf als Zeitstrahl mit Datumsspalte, den
Verfahrensstand mit einem Kästchen je Schritt, die Tagesordnung mit
Ergebnis-Badges, die Positionen als Karten mit Parteipunkt und Haltung und
die nächsten Schritte mit Kalenderblatt. Die Bewegung eines Bausteins
beginnt erst, wenn er im Bild ist (`lib/use-im-bild.ts`). Sie bekommt die Daten als Stromrahmen `blocks` und, für einen wieder
geöffneten Bericht, unter `sources.bausteine`. Belegnummern und Sprungmarken
stammen weiter aus der Markdown-Fassung, die auch die Mail zeigt; die
Teilen-Seite zeichnet die Bausteine wie das Gespräch. Die iOS-App zeichnet die Bausteine genauso
(`ios/Packages/RatslotseFeatures/Sources/RatslotseFeatures/ReportBlocksView.swift`,
Lesen der Daten in
`ios/Packages/RatslotseAPI/Sources/RatslotseAPI/ReportBlocks.swift`); die Regeln zum Lesen sind dort ein zweites
Mal geschrieben und müssen mit `lib/bausteine.ts` gleich bleiben. Was der
Server gerechnet hat (Verfahrensstand, Abstimmung, Lesehilfen der Tabelle),
rechnet keine der beiden Oberflächen nach. Ein neuer Baustein ist
ein Eintrag in `COMPONENTS`, und das Modell kann ihn sofort wählen. Die
gewählte Form steht als Schritt in der Karte („Form des Berichts wählen“ →
„Stand mit Vorgeschichte“). Kommt kein Bericht zustande, schreibt der alte
Weg mit demselben Modell. Alle anderen Konten behalten den Bericht in einem
Zug mit GPT-6 Luna.

Neben dem Einzelaufruf gibt es den Weg „Planer plus Bausteine“: Ein Planer
wählt die Bausteine, danach wird jeder Baustein für sich geschrieben
(`deep_plan`, `deep_block`). Er ist nur Messvariante.

#### Die Messungen

Alle Läufe stehen im Benchmark-Bereich unter `deep-gold`, die Rohdaten in
`eval/results/deep_gold/<label>.json`. Gemessen wird gepaart, also beide
Fassungen aus demselben Material, mit dem Opus-Richter. „Wichtiges“ zählt nur
die Pflichtfakten mit Gewicht 2 und 3, „Kern“ nur die mit Gewicht 3.

| Lauf (03.12.2026) | Frage | Ergebnis |
|---|---|---|
| `planer-1`, `planer-2` | Planer plus Bausteine, 7 Fragen | erste Fassung 56 → 52 %, zweite 59 → 60 % — gleich gut, aber 502 → 771 Wörter |
| `planer-3` | kurze Sätze, Einzelaufruf mit Luna oder Haiku | Planer 57 → 55 %, Wichtiges 66 → 65 %, Kern 79 → 86 %, 505 → 314 Wörter; Einzelaufruf mit Luna oder Haiku zu knapp (Wichtiges 54–61 %) |
| `modelle-kombi` | größere Modelle, 7 Fragen | **6.2 Sol im Einzelaufruf: 47 → 58 %, Wichtiges 54 → 65 %, Kern 71 → 86 %, 491 → 248 Wörter, 32 → 21 s, 9,2 ct je Bericht**; 6.2 Sol plant + Luna schreibt: 63 %, 507 Wörter, 35 s, ~11 ct; Terra im Einzelaufruf: 50 %, 17 s, 4,5 ct |
| `modelle-scan`, `modelle-scan-sonnet` | alle Modelle mit EU-Anbieter und ZDR, 2 Fragen | 6.2 Sol, 6.1 Sol und Sonnet 5.5 je 83 % (Wichtiges 100 %); Terra 77 %; Mistral Large 2512 67 %; Luna 64 %; Haiku 5.5 63 %; Mistral Medium 3.5 48 % |

**Messbasis an allen 23 Fällen (06.12.2026, Lauf `plus-basis`, auf dev).** Je
Fall vier Fassungen aus demselben Material, das Nachfassen eingeschaltet:

| Fassung | Abdeckung | Wichtiges | Kern | bestanden | Wörter | Schreibzeit |
|---|---:|---:|---:|---:|---:|---:|
| GPT-6 Luna, Bericht in einem Zug, mit Nachfassen | 70 % | 78 % | 90 % | 14 | 521 | 21 s |
| GPT-6.2 Sol, Bausteine, mit Nachfassen | 66 % | 76 % | 88 % | 13 | 277 | 6 s |
| GPT-6.2 Sol, Bausteine, ohne Nachfassen | 61 % | 66 % | 72 % | 11 | 250 | 6 s |
| GPT-6.2 Sol, Bericht in einem Zug, ohne Nachfassen (7 Fälle) | 62 % | 72 % | 86 % | 4 von 7 | 597 | 10 s |

Der Vorsprung der Bausteine vom 03.12. (7 Fragen, 47 → 58 %) hält an 23
Fällen nicht: gepaart −3,4 ± 3,2 Punkte gegen den Luna-Bericht. Dafür ist der
Bericht halb so lang und in einem Drittel der Zeit geschrieben; er kostet
9,5 ct. Das Nachfassen hilft auch Sol (Abdeckung +5,6 ± 4,4 Punkte, Kern
+15 ± 7, vier Fälle besser und keiner schlechter). Die Frage nach einer
Ausschusssitzung steht ohne Nachfassen bei 0 %: Die erste Suche findet die
Sitzung nicht, erst das Werkzeug `read_session`.

Zwei Dinge maß die Variante `einzug` bis dahin falsch. Sie schrieb ohne
Datenbank, `procedure` und `vote` blieben also leer. Und ihre Zeit enthielt
den Aufruf des Richters; die „21 s“ vom 03.12. sind deshalb zu hoch.

Alle 23 Berichtspaare (Luna gegen Sol aus Bausteinen) wurden zusätzlich von
Hand gelesen, nicht blind. Sol aus Bausteinen war in 12 Fällen die bessere
Antwort, Luna in 7, 4 gleich. Der Richter zählt Fakten und belohnt damit
Länge. Was er nicht sieht:

- **Luna** sichert sich mehrfach ab („belegt aber auch nicht, dass …“,
  „Seit dem … hat der Rat getagt, aber nichts entschieden“) und berichtet
  über Pressemitteilungen, die nichts zur Frage sagen.
- **Sol aus Bausteinen** setzt `procedure` zu oft: in 8 von 23 Berichten
  mehrere Blöcke hintereinander oder einen Block mit einer einzigen Station.
  `vote` wählte es einmal, obwohl in vier weiteren Berichten das
  Abstimmungsergebnis fehlt. Die übrigen Datenbausteine sind selten
  (`figures` 3, `positions` 2, `next_steps` 2, `table` 1 in 23 Berichten);
  meist besteht ein Bericht aus Antwort, Verlauf und Fließtext. Bei Zahlen-
  und Verlaufsfragen ist er teils zu knapp.
- **Beide** nennen Zusagen der Verwaltung ohne Gewicht („beantwortet die
  Einwohnerfrage schriftlich“).

Aus dem Lauf folgen drei Befunde, die nicht am Modell liegen:

- Von einer Pressemitteilung sieht der Prompt die ersten 280 Zeichen
  (`qa._presse_block`). Der Zeitplan der Cäcilienbrücke steht ab Zeichen 564,
  der Spatenstich am Stadion ab Zeichen 281. 16 der 38 Fakten, die als
  „weggelassen“ zählen, hängen nur an Pressemitteilungen.
- Von zehn gezählten Verstößen sind zwei echt. Sechs gingen auf Gold-Regeln
  zurück, die seit Oktober überholt oder zu weit gefasst waren; sie sind
  korrigiert. Zwei sind offen (Brokhausen: Das Bebauungsplan-Register nennt
  einen Aufstellungsbeschluss vom 31.08.2026, das Gold keinen).
- Lokal fehlen die Embeddings. Ein Lauf vom Notebook misst die Suche über
  Stichworte und ohne Anlagen; die Läufe vom 29.11. bis 03.12. sind deshalb
  nur untereinander vergleichbar.

Für den Modellvergleich infrage kommen nur Modelle mit EU-Anbieter und ZDR
(`kern/llm.py::EU_ZUERST`, Probe 03.12.2026). Das sind GPT-6.x Luna, Terra und
Sol über Azure EU, Claude Haiku und Sonnet über Bedrock EU sowie Mistral
Medium und Large über Mistral EU. Gemini 3.5 bis 3.8 und 3.1 Pro haben keinen
solchen Anbieter. GPT-6.2 Sol und Sonnet 5.5 lehnen „ohne Denken“ ab.

Messen lassen sich weitere Fassungen mit `scripts/eval_deep_gold.py
--varianten einzug:<modell>:<denkaufwand>`,
`planer:<modell>:<denkaufwand>:<bausteinmodell>` oder `bericht:<modell>` (der
Bericht in einem Zug mit einem anderen Modell). Mit `--agent` schreibt ein
angehängtes `@vorher` die Fassung aus dem Material vor dem Nachfassen, etwa
`einzug:openai/gpt-6.2-sol@vorher`. Je Fassung hält der Lauf Schreibzeit und
Kosten ohne den Richter fest.

## Auf der Seite eines Beschlusses oder Punkts

Schalter `beschluss-chat` (Beschluss-Seite) und `punkt-seite`
([Punkt-Seite](/docs/sitzungen/#die-punkt-seite)). Die Antwort entsteht an
Ort und Stelle. Der Client schickt mit, was die Person vor sich hat; daraus
wird ein Block im Prompt (`qa.screen_block`) und eine Zeile für die Analyse
(`qa.seiten_gegenstand`). Der Beschluss hinter der Kennung wird
nachgeschlagen und nie aus dem mitgeschickten Text übernommen
(`qa.screen_decision`). Er steht im Kontext vorn, dazu und nicht statt der
Suche (`qa.mit_gegenstand_zuerst`). In der App zeichnet `AskPanel.swift` dieselbe
Fläche und schickt denselben Gegenstand mit (`AskScreen`).

**Die Unterlagen des Punkts** (`council/item_documents.py`) stehen seit
12/2026 ganz oben im Prompt, vor allem, was die Suche findet. Bis dahin
bekam die Antwort nur den Titel und, wo es ein Dossier gibt, dessen geprüfte
Sätze. Auf die Frage „Was genau will die Fraktion wissen?“ kam „keine
passende Vorlage gefunden“, während der Antrag auf derselben Seite lag. In 64
Testfragen zu 16 Punkten (`eval/cases_item_questions.json`) zitierte keine
Antwort eine Unterlage des Punkts.

Jetzt gehen Vorlage und Anlagen zusammen mit höchstens 32.000 Zeichen hinein,
im Wortlaut, wo sie passen. Ist es mehr, bleibt die Vorlage bis 12.000 Zeichen
ganz, von langen Anlagen kommen der Anfang und die Stellen, die zur Frage
passen; bleibt Platz, folgen die nächsten Seiten der Reihe nach. Gesucht wird
abwechselnd nach Wörtern und nach Bedeutung. Allein nach Wörtern blieben beim
Haushaltsentwurf mit seinen 24 Unterlagen die Stellen zu allen vier
Testfragen draußen. Kontaktdaten sind maskiert, der Text läuft durch den
Anweisungsfilter. Jede Unterlage hat
einen festen Marker (`[A1]` …), den die Suche davor und das Nachschlagen
weiterzählen, sodass auch eine Rückfrage auf dieselbe Quelle zeigt. Die Regel
dazu steht direkt über der Frage: zuerst dort suchen, ältere Beschlüsse nur
bei Fragen nach der Vorgeschichte. Solange kein Protokoll vorliegt, erfährt
die Antwort auch das vorläufige Ergebnis aus der Aufzeichnung
(`store.preliminary_result`) und nennt es als vorläufig.

Drei Regeln der offenen Fragen-Seite gelten hier nicht: die Langfassung mit
„Kurz gesagt“ und Zwischentiteln, der Absatz zur Debatte in jeder Antwort
(nur bei Fragen nach Verlauf oder Haltung) und bei Geldfragen die Summen „aus
den Beschlüssen“ (`qa.MONEY_RULE_ITEM`). Auch der angehängte Satz „Zuletzt:“
kommt nur bei Fragen nach dem Verlauf.

**Was nicht dasteht, sagt die Antwort zuerst.** Eine Zahl, die mehr umfasst
als gefragt, kommt erst danach und als das, was sie ist: Auf die Frage nach
der neuen Gebühr im Kfz-Mängelverfahren sind 57.500 Euro die erwartete
Mehreinnahme, nicht die Gebühr. Aus demselben Grund treten Haushaltsdaten der
Stadt hier hinter die Unterlagen des Punkts zurück (`qa.geld_regeln` mit
`own`, `qa_agent.RULE_OWN`). Neben dem Jahresabschluss mit 40,8 Millionen Euro
Investitionskrediten nannte die Antwort sonst 337 Millionen aus dem
Statistischen Jahrbuch, die Schulden samt Eigenbetrieben.

**Tabellen** verlieren im Text einer PDF ihre Spalten. `council/year_columns.py`
schreibt deshalb vor jeden Wert das Jahr aus der Kopfzeile, aber nur, wenn die
Zeile genau so viele Zahlen hat wie die Kopfzeile Jahre. Sonst bleibt sie, wie
sie ist.

**Geänderte Beschlüsse:** Hat das Gremium Änderungsanträge angenommen oder
sagt der Beschlusstext, dass die Fassung geändert ist, erfährt die Antwort das
(`qa.amended_state`). Beträge und Fristen der Vorlage gelten dann als
ursprünglicher Vorschlag.

Gemessen wird mit `eval/run_item_questions.py` gegen einen lokalen Dienst:
112 Fragen, darunter Nachfragen, Beschluss-Seiten und Fragen, auf die die
Unterlagen keine Antwort geben.

**Vorschlagsfragen** (Schalter `vorschlagsfragen`): Bis 11/2026 standen unter
dem Eingabefeld feste Fragen wie „Was kostet das?“, bei einer
Geschäftsordnung wenig sinnvoll. Jetzt schlägt ein Modell drei Fragen vor,
die zu genau diesem Gegenstand passen und sich aus seinen Unterlagen
beantworten lassen (`council/vorschlagsfragen.py`,
`GET /api/council/page-questions`). Erzeugt wird beim ersten Aufruf der Seite
und dann gespeichert (`page_questions`), neu nur bei geänderten Unterlagen.
Ein Aufruf kostet rund 0,0005 $. Die feste erste Frage „Worum geht es dabei in
einfachen Worten?“ bleibt.

**Fragen zu den eigenen Themen:** Die leere Fragen-Seite beginnt mit
höchstens zwei Fragen zu Themen des Kontos, danach folgen die Beispiele für
alle (`council/example_questions.py`). Ein Thema kommt nur vor, wenn es etwas
Frisches gibt: einen Punkt auf einer kommenden Tagesordnung oder einen
Beschluss der letzten 120 Tage (`council/topic_questions.py`,
`GET /api/topics/questions`). Die Frage trägt ihren Gegenstand mit, den
Tagesordnungspunkt oder den Beschluss. Ohne ihn widersprach die Antwort
mitunter der angetippten Zeile. Der Browser merkt sich die Fragen je Konto und
zeigt sie beim nächsten Besuch sofort. Die App zeigt bisher nur die Beispiele.

## Was unter der Antwort steht

Offen stehen die Eckdaten und ein Baustein, der zur Frage passt. Die übrigen
liegen darunter in einer Liste, je Baustein eine Zeile, und klappen dort auf.
Vorher hingen alle offen untereinander: unter „Wie ist der Stand beim
Stadionneubau?“ am Handy rund 5.400 Pixel, jetzt rund 2.500.

Den offenen Baustein wählt `council/answer_blocks.py` nach festen Regeln, ohne
Modellaufruf: Wer fragt, wer dafür oder dagegen war, bekommt die Positionen
der Parteien, eine Kostenfrage die Beträge, eine Frage nach einem Vorgang mit
mindestens drei Stationen den Verlauf. Parteien und Karte öffnen nur, wenn die
Frage danach fragt, denn fast jedes Thema wurde einmal debattiert und liegt
irgendwo. Eine Wo-Frage öffnet die Karte und nie den Verlauf. Passt kein
Baustein, bleibt nur die Liste. Das
Ergebnis steht als `lead_block` im Ereignis `done` des Antwort-Stroms, im
gespeicherten Gespräch und in der geteilten Antwort. Gerechnet wird es beim
Ausliefern, deshalb gilt es auch für ältere Gespräche. Fehlt das Feld, nimmt
jede Oberfläche dieselbe feste Reihenfolge.

Web (`components/answer-blocks.tsx`) und App (`AnswerBlocksView.swift`) lesen
dasselbe Feld, ebenso die Eckdaten (`components/key-facts.tsx`,
`AnswerKeyFactsView.swift`). Zwei Unterschiede in der App: Die zitierten
Beschlüsse und „Worum es geht“ sind dort Zeilen der Liste, weil sie am Handy
sonst die Antwort aus dem Bild drücken. Und was die Eckdaten sagen, steht dort
nicht ein zweites Mal: Zeigt der offene Verlauf den letzten Stand oder den
nächsten Termin schon, lässt die Karte ihn weg, und die Beträge entfallen, wenn
die Karte alle nennt.

Zwei Bausteine sind enger an die Frage gebunden, als es die Suche ist:

- **Parteien:** Die Wortbeiträge stammen aus der Debatte zu den zitierten
  Beschlüssen, ab Beginn der Ratsperiode, in der sie begann
  (`qa.debate_since`: zwei Jahre vor dem ältesten zitierten Beschluss, zurück
  bis zum vorigen 1. November eines Wahljahres). Das Archiv reicht bis 2006,
  und die Ähnlichkeitssuche kennt keine Zeit: Zum Stadionneubau zählten sonst
  Reden von 2014 über das alte Stadion mit.
- **Grafik und Zahlen eines Haushaltskontos:** Es zählt nur ein Konto, das die
  Frage selbst nennt („Parkgebühren“, „Strom“). Begriffe, die das Suchmodell
  ergänzt, wählen keines aus.

## Geteilte Antworten

Geteilt wird die ganze Antwort, nicht nur ihr Text (Tim, 08.12.2026). Nach dem
Streamen hält `_antwort_festhalten` die Server-Kopie fest: die zitierten
Beschlüsse in derselben Form wie im Gespräch (`_qa_source`, mit Betrag,
Fraktionen und Ort), die übrigen Treffer (`more_sources`), Debatten, Presse,
Anlagen, Grafik, Geschäftsordnung und alles aus `ANTWORT_BEILAGEN`: Fragetyp,
Beleglage, Ausblick, Tagesordnung, Alter der Belege, Verlauf, Eckdaten und
Steckbriefe. Die Parteien kommen nach, sobald der Parteien-Baustein lädt. Ein
geteilter Recherche-Bericht nimmt seine Bausteine mit. Die Lesehilfen der
Tabellen rechnet `GET /qa-share/{token}` beim Lesen aus dem Text, deshalb
zeigen auch früher geteilte Antworten sie.

Die Seite `/g` (`components/geteilte-antwort.tsx`) zeichnet das mit denselben
Bausteinen wie das Gespräch, ebenfalls einer offen und der Rest in der
Liste; was beide brauchen, liegt in `components/antwort-beilagen.tsx` und
`components/answer-blocks.tsx`. In der App zeichnet
`SharedAnswerView` die geteilte Antwort mit denselben Bausteinen wie eine
gestellte. Was es nur im Gespräch gibt, bleibt dort: Suchweg, das Angebot
einer Gründlichen Recherche, Anschlussfragen. Ältere geteilte Antworten haben
weniger Felder; die Seite zeigt dann, was da ist.

## Modelle und Datenschutz

| Aufgabe | Variable | Vorgabe |
|---|---|---|
| Frage-Analyse, Suchbegriffe, Zerlegen | `COUNCIL_QA_EXPAND_MODEL` | `openai/gpt-5.6-luna` |
| Antwort | `COUNCIL_QA_MODEL` | `openai/gpt-6-luna` |
| Bericht der ausführlichen Recherche | `COUNCIL_DEEP_MODEL` | wie die Antwort |
| derselbe Bericht mit `premium_models` (mit Schalter `recherche-bausteine` aus Bausteinen) | `COUNCIL_DEEP_PLUS_MODEL` | `openai/gpt-6.2-sol` |
| Embeddings (lokal) | `COUNCIL_EMBED_MODEL` | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` |
| Reranker (lokal) | `COUNCIL_RERANK_MODEL` | `jinaai/jina-reranker-v2-base-multilingual` |

Eine Frage ist eine Nutzereingabe. Für sie gilt in `kern/llm.py`: kein
Anbieter, der mit den Daten trainiert, kein Anbieter aus China, nie
Stapel- oder Flex-Verarbeitung, und der erste Versuch geht an einen Endpunkt
in der EU. Die Einzelheiten und ihre Geschichte stehen in
[ADR 0002](/docs/adr/0002-dsgvo-provider-routing/).

Text aus dem Bestand ist Fremdtext: Vorlagen und Anträge haben Dritte
geschrieben. `kern/foreign_text.py` entfernt Anweisungen an ein KI-System,
bevor ein Modell den Text sieht.

## Rückmeldungen und Messung

Unter jeder Antwort stehen Daumen und Gründe
(`POST /api/council/qa-feedback`, `council/store_rueckmeldungen.py`).

Gemessen wird gegen ein Gold-Set aus echten Fragen mit geprüften
Soll-Angaben (`scripts/eval_ask_gold.py`, Verlauf in `docs/gold-messbuch.md`),
dazu das Routing der Fragetypen (`eval/run_qa_routing.py`) und die Akten
(`eval/run_akten.py`). Was die Eval-Läufe sonst abdecken, steht unter
[Eval-Harness](/docs/eval/).
