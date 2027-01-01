# Ratslotse — Designsprache

Stand: 11.09.2026 · destilliert aus allen Design-Artboards dieses Projekts
(Ist-Screens, Kommunalwahl, Ratsgespräch 1a–8d). Referenz für Claude Code:
Bei jedem neuen Screen gegen diese Datei bauen; die Artboards zeigen die Anwendung.

## 1. Markenkern

- **Charakter:** ruhig, bürgernah, quellen-ehrlich. Amtliches wird lesbar, nie reißerisch.
- **Du-Form**, konkrete Verben, kurze Sätze. Kein KI-Vokabular: „Frag den Rat",
  „Gründliche Recherche" — nie „Prompt", „Agent", „Deep Research", „LLM".
- **Ehrlichkeit ist Designprinzip:** Disclaimer haben feste Orte (nicht wegklickbar,
  nicht aufdringlich); Paraphrasen kursiv ohne Anführungszeichen; keine erfundenen
  Grafiken (kein Stimmverhalten — das RIS kennt keins); Externes klar markiert.
- **Lotti (Maskottchen):** Beobachterin und **Erklärerin**, nie Autorin einer
  Ratsauskunft. Sie erklärt, was auf dem Bildschirm steht — ein Fachwort, eine
  Zahl, einen Baustein, eine Seite — und reicht Ratsfragen an „Frag den Rat"
  weiter; deren Antworten kommen weiterhin „aus den Beschlüssen", nicht „von
  Lotti". Erlaubt bleiben Empty States, Ladezustände, „nichts gefunden",
  Consent-Momente und die Tour. **Ihr Fenster öffnet sich nie von selbst.**
  Posen via mascot.tsx: wave / search / confused / point — feiner über `regung`
  aus dem Sprite-Katalog (/lotti/katalog.html). **Jede Regung ist an einen
  Zustand gebunden:** Was etwas bedeutet (jongliert = Recherche läuft, erklärt =
  Erklär-Kasten, schreibt = Lotti antwortet gerade, klatscht = geschafft), darf
  nie zufällig passieren — von selbst blinzelt und nickt die Figur nur.
  **Leerzustände zeigen eine Szene statt der Figur allein** (`EmptyState` über
  `components/lotti-moment.tsx`): Fernglas = nichts gefunden (`search`),
  Briefkasten = noch nichts da (`sleep`), Karte = verlaufen oder gerade nicht
  erreichbar (`confused`). 144 px hoch, auf der 404 176 px, freigestellt.

## 2. Farben

### Hell (Default)
| Rolle | Wert |
|---|---|
| Seite | hsl(204 45% 97.5%) |
| Tonfläche/Bühne (Container im Container) | hsl(205 42% 96.5%) |
| Karte | #fff |
| Rahmen | hsl(208 32% 89%) |
| Trennlinie (in Karten) | hsl(206 40% 94%) |
| Text | hsl(212 55% 11%) |
| Fließtext lange Antworten | hsl(212 55% 20%) |
| Sekundär / Muted / Labels | hsl(207 18% 38.5%) · iOS #506474 |
| **Primär „Hafenblau"** | hsl(205 92% 34%) |
| **Signal-Orange** (nur Akzent: KI-Funken, Marker und Deltas ohne Wertung) | hsl(19 92% 42%) · #ce4709 |

### Dunkel
Seite hsl(213 50% 7%) · Karte hsl(212 42% 11%) · Rahmen hsl(211 36% 17%)
(interaktiv 21%) · Text hsl(204 40% 96%) · Muted hsl(206 23% 72.5%)
(iOS #A9BBC9) ·
Primär hsl(202 90% 60%) (Text darauf dunkel!) · Signal hsl(19 95% 60%) ·
Fehler/Löschen hsl(0 70% 62%) (Text darauf dunkel, wie beim Primär).

**Kontrast der Paare (seit 10/2026).** Jede Farbe, auf der Schrift steht,
trägt ihre `-foreground` mit mindestens 4,5 : 1 — auch kleine Zähler und
Knöpfe. Das Signal-Orange stand bis dahin bei 50 % Helligkeit (#f5540a): Weiß
darauf 3,41 : 1, gemessen per axe an „Frag den Rat" und am Zähler der
Seitenleiste. Mit 42 % sind es 4,65 : 1; dasselbe Orange ist auch als
Textakzent auf Weiß lesbarer geworden. Im Dunkeln lag das Rot für „Konto
löschen" bei 4,03 : 1 auf der Karte und Weiß darauf bei 4,29 : 1 — jetzt
heller mit dunkler Schrift (4,83 / 4,98 : 1). Wer ein Token ändert, misst das
Paar, nicht nur die Fläche.

**Schrift ohne Transparenz (seit 11/2026).** Ein axe-Lauf über 30 Seiten fand
80 Kontrastfehler, fast alle aus einer Ursache: `text-muted-foreground/70`,
`text-primary/60`, `opacity-80` auf Text. Das Grau trägt 5,5 : 1, mit 70 %
Deckkraft nur noch 3,2. Abstufung entsteht über Größe, Gewicht oder die Fläche
— nie über die Deckkraft der Schrift. Für Icons und Trennzeichen bleibt sie
erlaubt (`/40`, `/50`).

**Signalfarbe als Schrift: `text-signal-ink`.** Das Orange der Flächen
(`bg-signal`) hält Weiß darauf 4,65 : 1, als Schrift auf getönten Gründen
(Haushaltstafel, `bg-signal/10`) aber nur 3,6. `--signal-ink` ist dieselbe
Farbe dunkler (35 % statt 42 %), im Dunkeln gleich dem Signal. `text-signal`
ist damit aus dem Bestand verschwunden; Flächen und Ringe bleiben `signal`.

**Link im Satz: `textlink`.** Hafenblau neben grauem Fließtext unterscheidet
sich nur im Farbton, nicht in der Helligkeit (1,0 : 1) — wer Farben schlecht
sieht, sieht den Link nicht (WCAG 1.4.1). Ein Link mitten im Satz trägt deshalb
`className="textlink"` (dezent unterstrichen, beim Zeigen voll). Ein Link, der
allein steht („Alle anzeigen →", Kartenfuß), bleibt `text-primary hover:underline`.

**Tippflächen ≥ 24 px (WCAG 2.5.8).** Kleine Chips und Anlagen-Links tragen
`min-h-6`. Ausnahme sind Grafiken, deren Breite den Wert abbildet (Haushalts-
Leisten, Schritt-Punkte) — sie stehen als bekannte Einschränkung in der
Erklärung zur Barrierefreiheit.

### Semantik (Tints, nie Vollfarben-Flächen)
- Erfolg/Angenommen: #dcfce7 / #15803d
- Fehler/Abgelehnt: #fef2f2 + Rahmen #fecaca / #b91c1c
- Warnung/Vertagt/Limits: #fffbeb + #fde68a / #92400e
- Neutral/Zur Kenntnis: hsl(206 40% 94%) / hsl(209 18% 42%)
- Primär-Tints: bg primary/4–10, Rahmen primary/16–30 (Nutzer-Bubble: bg /7, Rahmen /18)
- **Admin-Vergleiche:** günstige Entwicklung grün, ungünstige rot, ohne eindeutige
  Wertung gelb; „unverändert“ neutral. Pfeil und Vorzeichen bleiben zusätzlich
  sichtbar. Bei „Antworten ohne Quelle“ und „Rückfragen statt Antwort“ ist
  weniger günstig. Die Farben gelten für Änderungs-Chips, nicht für Balken.

### Themenfelder (`--field-*`, nur Analyse → Trends)
Je Themenfeld eine Farbe, hell und dunkel (`app/globals.css`), gesetzt über
`fieldColour(field)` in `components/trends/field-icon.tsx`; die Komponente
schreibt nur `hsl(var(--field))`. Die Farbe folgt dem Themenfeld, nie dem Rang
oder der Richtung. Stehen viele Felder untereinander (Uneins, Debatten),
bleibt alles Hafenblau (`<FieldIcon plain>`): Sieben Farben in einer Liste
wirkten billig (Tim, 22.12.2026). Sie steht immer neben Zeichen oder Name: Bei
Farbfehlsichtigkeit liegen einzelne Paare nah beieinander. Schrift trägt sie
nicht, außer dem gewählten neuen Wort; auf der vollen Fläche steht
`text-card`. Haushalt und übrige Seiten bleiben bei Hafenblau.

### Parteifarben (nur 8-px-Dots & 9-px-Tags, nie Flächen)
SPD #e3000f · CDU #1a1a1a · Grüne #3d8f29 · FDP #ffe000 (heller Dot: Inset-Ring
rgba(0,0,0,.15)) · AfD #009ee0 · Linke #e6007e · BSW #7d254f · Gruppen: neutraler
Dot hsl(209 18% 65%), kombiniertes Label.
Vor einem Namen steht er als `PartyMark` (`decision-ui.tsx`), etwa in der
Quellenzeile der Argumente; ein Verband („ADFC") bekommt keinen.

**Die eine Ausnahme: die Karte der Stichwahl** (`stichwahl-karte.tsx`, Tims
Entscheidung 15.09.2026). Zwei Namen auf einem Stimmzettel, eine Frage je
Bezirk — „wer liegt hier vorn" — und die beantwortet eine Fläche in der Farbe
der Person: Prange in SPD-Rot, Rohr in Orange (#e8590c / #ff8a3d), nicht in
Grün, weil er parteilos antritt und Rot neben Grün die Ampel wäre. Die
Deckkraft trägt den Vorsprung (50 % = kaum Farbe), offene Bezirke halb so
kräftig und gestrichelt. Bei Listenwahlen mit sieben Farben bleibt es bei
der Primärtönung.

**Die zweite Ausnahme: die Wahl-Ebene der Stadtkarte** (`wahl-bezirke-zeichner.ts`,
Tims Wunsch 23.09.2026). „Wie hat meine Gegend gewählt?" beantwortet eine
Fläche je Urnenbezirk in der Farbe dessen, der dort vorn lag — auch bei der
Listenwahl mit sieben Farben, weil die Frage je Fläche wieder nur eine ist.
Dieselbe Grammatik wie bei der Stichwahl: **Die Deckkraft trägt den Vorsprung
auf Platz 2** (knapp = fast leer, ab 20 Punkten satt), ein Gleichstand oder
ein offener Bezirk ist gestrichelt, im Dunkeln gilt die `color_dark` der
Liste (CDU-Schwarz wäre dort eine Wand). Die Ortsbereiche liegen als dunkle
Linien darüber. **Nur die Fläche** — in Legende, Liste und Bezirkstabelle
bleibt die Parteifarbe ein Punkt. Die Briefwahl hat keine Fläche und wird in
der Tafel genannt, nie in eine Farbe gerechnet.

**Und ihr Aufleuchten** (`stichwahl-momente.tsx`, Tims Wunsch 23.09.2026):
Meldet ein Schwung Bezirke, glüht der Bildschirm einmal kurz (2,4 s, nur
`opacity`) in der Farbe dessen, der diese Bezirke gewonnen hat — zum Rand hin
kräftiger, in der Mitte kaum. Keine stehende Fläche, und bei
`prefers-reduced-motion` gar nicht. Dieselbe Frage wie auf der Karte, nur
zeitlich statt räumlich: „wer hat die neuen Bezirke geholt?"

**Die dritte Ausnahme: die Neuigkeiten-Kacheln** (`release-news-card.tsx`,
Tims Abnahme des Entwurfs 07.10.2026). „Neu bei Ratslotse" zeigt je Neuerung
eine Video-Kachel, deren untere Hälfte in der **Farbe der Neuerung** steht —
eine Fläche, auch in Signal-Orange (sonst Anti-Pattern, § 8). Der Grund: Die
Kachel ist ein **Titelbild**, kein Bedienelement auf der Seite, und die Farbe
ordnet Kachel, Fortschritt und den Knopf „… ausprobieren" im Spieler einander
zu. Drei feste Werte, **keine Theme-Token** — auf der Kachel steht Weiß, und
im Dunkelmodus würden Primär und Signal hell (Weiß darauf 2,5 : 1). Wie die
Clips selbst wechselt ein Titelbild mit dem Theme nicht die Farbe.

| Name (`kern/releases.py`) | Wert | Weiß darauf | wofür |
|---|---|---|---|
| `signal` | #ce4709 = hsl(19 92% 42%) | 4,65 : 1 | was Lotti tut — die Farbe der KI |
| `primary` | #0764a6 = hsl(205 92% 34%) | 6,20 : 1 | der Rat, Vorgänge, andere Räte |
| `green` | #15803d (Erfolg, s. o.; die Bebauungspläne der Stadtkarte) | 5,02 : 1 | was auf der Karte liegt |

Ein vierter Wert kommt zuerst hierher: `tests/test_releases.py` hält Registry,
Web (`lib/neuigkeiten.ts`) und App (`ReleaseNewsCard.swift`) gegen diese
Tabelle. Der Text steht immer auf der vollen Kachelfarbe, darüber läuft sie ins
Titelbild aus — so hängt der Kontrast nicht am Bild darunter. Knopf und Text
teilen sich die Höhe der Kachel; bei vier Kacheln nebeneinander bleibt sie
hochkant, sonst deckt der Knopf den Titel zu.

**Eine Ausgabe darf ein Logo haben** (`logo` / `logo_png`, Tim 27.12.2026: „wenn
das ein Logo hätte, irgendwie ein bisschen Feuerwerk drin"). Es ist rund, zeigt
Lotti in einer Szene, die zum Namen passt, und steht links neben ihm: auf der
Karte (64/88 px, App 72 pt), in der Zeile ab dem zweiten Besuch (48 px) und in
der Mail (104 px). Darin sind kräftige Farben erlaubt, auch ein dunkler Himmel im
hellen Modus: Es ist ein Bild, keine Fläche der Seite. Bewegen darf es sich
einmal beim Erscheinen, nie in einer Schleife, und bei „Bewegung reduzieren" gar
nicht. Es muss bei 48 px noch zu erkennen sein. Ohne Logo steht dort wie bisher
Lotti mit der Idee.

## 3. Typografie

- **Inter** 400/500/600/700 — UI und Fließtext. Die Leserollen unten gelten
  für Beschlussdetails, Antworten, Quellen und Verarbeitungshinweise.
- **Bricolage Grotesque** 600/700 — nur Titel, Abschnittsüberschriften (15–16),
  große Beträge (22–30, tabular-nums). Nie im Fließtext.
- **IBM Plex Mono** 400/500 — Kicker, Datum · GREMIUM-Zeilen, Attributionen,
  Scores. Inhaltliche Metadaten 13; Kicker mit zurückhaltender Laufweite
  (etwa 0.06–0.08em), lange Angaben dürfen umbrechen.
- Fußnote [n]: 16×16 Chip, Radius 4, bg primary/10, Text primary 10/700;
  zitiert-aktiv: gefüllt primary, Text weiß.

### Leserollen (Web und iOS)

| Zweck | Web-Utility | iOS `RatsFont` | Grundgröße / Zeilenhöhe Web |
|---|---|---|---|
| Kurzfassung, amtlicher Wortlaut, Antwort, Begründung | `text-lese` | `reading()` | 17 / 1.6 |
| Quellentitel, Dokumentnamen | `text-quelle` | `sourceTitle()` | 16 / 1.5 |
| Datum, Gremium, Vorlagennummer | `text-meta` | `metadata()` | 13 / 1.5 |
| KI-, Verarbeitungs- und Quellenhinweis | `text-hinweis` | `notice()` | 14 / 1.6 |

Die Webgrößen stehen in `tailwind.config.ts` in **rem**; iOS verwendet
skalierende Custom Fonts mit Dynamic Type. Kein Schrumpfen per
`minimumScaleFactor`, um Inhalt in eine zu kleine Zeile zu pressen.

**Weniger wichtig heißt nicht schlechter lesbar.** Relevanter Text trägt
deckende Farbe; kein zusätzliches `/60`, `/70` oder `opacity` auf Hinweis,
Metadaten oder ganzer Quellenzeile. Der gedämpfte Text hält auf Karte,
Seite und Tonfläche in beiden Themes mindestens 4,5:1; #506474 auf Weiß
liegt bei etwa 6,15:1. Orange Beschriftung braucht die dunklere Textfarbe
(Web `orange-800` / dunkel `orange-300`, iOS `signalInk`).
Ein Bruch hinter dem Token (`text-muted-foreground/60`) nimmt genau das
wieder weg — 2,59 : 1 auf Weiß; `tests/test_gedaempfter_text.py` hält die Zahl
solcher Stellen als Sperrklinke. Ein noch nicht verdientes Abzeichen dimmt
sein Zeichen und rahmt gestrichelt, nicht die ganze Kachel samt Namen.
Ausgenommen sind nur abgeschaltete Bedienelemente (ein Unterschalter, dessen
Oberschalter aus ist) — WCAG 1.4.3 nimmt inaktive Elemente aus.

**Mehr Schrift braucht Höhe.** Quellentitel und ihre Metadaten werden
vollständig umbrochen, auch in schmalen Belegespalten. Textauszüge dürfen
eine Vorschau bleiben, wenn die Quelle erreichbar ist; ein langer
Begründungstext behält „Mehr anzeigen“. Hinweise werden nie abgeschnitten.
Auswahlknöpfe umbrechen oder stapeln sich, Text-Dialoge scrollen bei Bedarf.
Abnahme: echte lange Titel, Hell/Dunkel, doppelte Web-Schriftgröße und große
iOS-Schrift.

## 4. Flächen & Abstände

- Karten: Radius 12 (Bausteine) / 14–18 (Panels), Padding 12–18,
  Schatten 0 1px 2px rgba(0,0,0,0.04) — mehr Schatten nur für Overlays
  (Popover: 0 12–14px 32–36px -8…-10px rgba(2,32,71,0.25–0.3)).
- Pills/Chips: Radius 9999, Padding 4–7 × 10–12, Rahmen 1 px.
- Gestrichelt = „nicht von uns / noch nicht fertig": 1px dashed für Externes
  (Presse, oldenburg.de), 2px dashed für Lade-/Arbeitsbereiche.
- Abstände: Turn-Gap 24 (mobil) / 28 (Desktop) · Stack in Antwort 12–14 ·
  Chip-Gap 5–6 · Karten-Innenraster 7–12.
- Layout Desktop: Inhalt max 1420 zentriert; Chat-Bühne (Tonfläche, Radius 18,
  Höhe = Viewport − Kopf, Composer an Unterkante) + Belege-Spalte 320–330.
  Sidebar 230 mit Pflicht-Links im Fuß. Mobil: Geräterahmen ist der Container,
  Composer sticky über Tab-Bar (Safe-Area), Chips laufen in 40–56-px-Fade aus.
- **Die Scrollleiste hat immer ihren Platz** (`scrollbar-gutter` in
  `globals.css`, Tim 28.12.2026): Sonst rückt die ganze Seite nach links, sobald
  ein Reiter oder eine Antwort sie länger als das Fenster macht. Bei offenem
  Dialog wird der Platz mit abgedunkelt (Flächen mit `.scrim` oder Radix-Dialog
  tun das von selbst). Was das Fenster füllt und nie als Seite scrollt (Karte),
  bekommt `.to-the-edge`.
- Icons: Lucide, stroke-width 2, 11–22 px, currentColor.
- **Anzeigetafel (`.hh-tafel`) — die abgesetzte Fläche.** Neben der *Bühne*
  (Tonfläche, s. o.) gibt es eine zweite Sonderfläche: der Blickfang, auf dem
  die eine Zahl steht, um die es auf einer Seite geht (Haushalts-Einstieg;
  seit 24.08. auch der Kopf des Bereichs-Steckbriefs — Titel, drei Summen in
  der Tafel-Type, darunter das Kern-Visual).
  Sie war bis 16.08. in **beiden** Themes dunkel — im Hellmodus ein
  schwarzblaues Feld über die halbe Seite, „sieht sehr dunkel aus" (Tim).
  Jetzt folgt sie dem Theme. Drei Regeln, sonst wird sie falsch:
  - **Nie die Farbe der Seite, immer plus Rand.** Hell hsl(205 52% 92%) auf
    einer Seite von 97,5 % (Rand hsl(206 38% 82%)), dunkel hsl(212 44% 12%)
    auf 7 % (Rand hsl(211 36% 19%)). Gleich wie die Seite hieße: Die Kernzahl
    steht im Nichts. Der Unterschied zur Bühne ist der Zweck — die Bühne
    trägt einen Container, die Tafel eine Aussage.
  - **Datengrafiken binden ihre Farbrampe an die FLÄCHE, nicht ans Theme.**
    Die Rampen `--hh-ein-*`/`--hh-aus-*` gelten für Grafiken auf einer
    **Karte**. Die Tafel ist keine Karte: Im Hellmodus endet die Karten-Rampe
    bei 90–93 % Helligkeit und läge ein bis zwei Punkte neben ihrem Grund,
    im Dunkelmodus lagen die Enden 3–6 Punkte über der Fläche. `.hh-tafel`
    setzt deshalb nicht nur den Hintergrund, sondern auch `--card`,
    `--border`, `--muted-foreground`, `--primary`, `--signal` und beide
    Rampen neu — je Theme einmal. Wer eine Grafik auf eine solche Fläche
    stellt, schreibt keine Sonderfarben in die Komponente, sondern verlässt
    sich auf die Token — und prüft die Fläche in beiden Themes.
  - **Wo der Balken nicht reicht, steht eine Rangliste** (seit 12/2026,
    `board-chart.tsx`). Unter 896 px Tafelbreite tragen die Segmente des
    Gegenbalkens keine Namen mehr; statt einer Legende aus Farbpunkten steht
    dort je Bereich eine Zeile (`<RankingLinks>`): Name links, Betrag rechts,
    darunter ein 6-px-Balken auf seiner Schiene in den Tönen der Tafel-Rampe,
    die ganze Zeile führt zum Steckbrief. Fünf Zeilen, dann „Alle 13
    Bereiche“ mit der Summe des Rests. Beide Formen stehen im Dokument, CSS
    zeigt eine davon — gemessen wird nichts, sonst spränge die ausgelieferte
    Seite. Ergeben die Zeilen die Gesamtsumme nicht, sagt eine letzte Zeile,
    wie viel keinem Bereich zugeordnet ist.
  - **Zwei Maße, beide messen, keines schätzen.** Das ferne Rampenende hält
    mindestens **14 Helligkeitspunkte** Abstand zum Grund *und* mindestens
    **1,65 : 1** WCAG-Kontrast. Die zweite Zahl braucht es, weil dieselbe
    Punktzahl am hellen Ende viel weniger Kontrast bedeutet als am dunklen:
    Ist heute dunkel 14 Punkte / 1,65 : 1, hell 23 Punkte / 1,81 : 1. Und
    Segmente, die eine Beschriftung tragen können, halten gegen
    `--hh-seg-text` 4,5 : 1 — das sind hell die sechs dunkelsten Stufen der
    Ausgaben-Rampe (unter 48 % Helligkeit, weißer Text), dunkel die vier
    hellsten (über 55 %, dunkler Text).
  Die Fuge zwischen Feldern einer Grafik ist `--hh-raster` (die Farbe der
  Fläche), nicht `--card`: Auf der Tafel sind das zwei verschiedene Farben.
  **Seit 11/2026 trägt die Tafel auch den Kopf einer einzelnen Sitzung** mit
  dem „Kurs der Sitzung“ (`components/session/course.tsx`, Schalter
  `sitzung-kurs`). Dort steht keine Zahl, sondern der Ablauf: eine Linie vom
  Anker bis zum Schloss, je Punkt eine Boje, je Etappe ein Band aus `--card`
  mit Deckkraft (offen 60 %, nichtöffentlich 30 %), keine eigene Farbe. Die
  Bojen tragen `--card` mit Rand `primary/35` — `--border` liegt auf der
  dunklen Tafel einen Punkt neben `--card`, die Boje verschwand im Band.
  Gedimmt (55 %) werden nur die Zeichen der schon behandelten Bojen beim
  Mitlesen, nie die Nummern darunter.
- **Ebenen & Abdunkler:** Fünf benannte Stufen, definiert in `app/globals.css`
  (`--ebene-huelle` 40 · `--ebene-schwebend` 60 · `--ebene-flaeche` 100 ·
  `--ebene-dialog` 110 · `--ebene-meldung` 120) — eine neue Ebene wird dort
  eingetragen, nicht als freie Zahl in die Komponente geschrieben. Der
  Abdunkler unter jedem Dialog ist die Klasse `.scrim` (schwarz 50 % / dunkel
  62 %), nie eine handgemischte Farbe: `rgba(9,17,27,0.42)` im Blatt „Thema
  anpassen" war exakt die dunkle Seitenfarbe und dunkelte im Dunkelmodus
  nichts ab (4,7 von 255 Stufen statt 98) — Kopfzeile und Tab-Leiste
  behielten ihren Glas-Look und standen scheinbar VOR dem Dialog. Ein
  mittiger Dialog lässt die App-Hülle frei (Kopfzeile und Tab-Leiste sind je
  ~61 px + Sicherheitszone hoch); ein Blatt an der Unterkante deckt die
  Tab-Leiste bewusst ab.
- **Zwei getrennte Fragen: „Wie viel Platz?" und „Womit bedient?".** Dafür gibt
  es drei Breakpoints, und sie dürfen nicht vermischt werden:
  - `breit` (`min-width: 1024px`) — **Platz.** Alles, was nur Breite braucht:
    Spaltenraster, Belege-Spalte neben der Antwort, mehrspaltige Formulare.
  - `desk` (`(pointer: fine) and (min-width: 1024px)`) — **Maus.** Alles, was
    zur Seitenleiste gehört: Kopfzeile mobil, Tab-Leiste, statischer Composer,
    viewport-gebundene Chat-Bühne, Pflicht-Links im Fuß.
  - `tab` (`(pointer: coarse) and (min-width: 1024px)`) — **breites Touch-
    Gerät.** Für das, was nur dort zu klären ist: Ausrichtung des fixierten
    Composers auf die Lesespalte, Abstand zur Tab-Leiste.
  - `maus` (`(pointer: fine)`) — **nur Eingabegerät, ohne Breiten-Gate.** Für
    Bedienhilfen, die einen Präzisions-Zeiger voraussetzen und die Touch nie
    braucht: die Blätter-Pfeile an Chip-Zeile und Steckbrief-Karussell. Ein
    Desktop-Fenster in halber Breite behält sie, ein iPad bekommt sie nie.
  - `weit` (`min-width: 1680px`) und `ultra` (`min-width: 2200px`) — **noch
    mehr Platz**, 21:9 und 1440p. Die Hülle deckelt bei 1280, ab `weit` bei
    1600 px. Über 2200 px geht sie nur für Seiten, die sich in
    `lib/vollbreit.ts` anmelden — und zwar in einer von zwei Listen:
    `VOLLBREIT` (randlos, kein Polster: Bühnen wie die Stadtkarte) oder
    `ULTRA_BREIT` (Deckel 2200 px). Anmelden darf sich nur, wer den Platz in
    **zusätzliche Spalten** steckt; eine Seite mit einer Spalte würde nur
    längere Zeilen bekommen (Tims Befund 24.09.2026, Messung und Bauformen
    in `docs/plan-breite-schirme.md`).

  Ein iPad ist quer 1180–1366 px breit und bekäme die Seitenleiste sonst allein
  wegen seiner Breite — dort gehört die Navigation aber an den Daumen (Tims
  Befund 14.08.). Umgekehrt bekam es lange gar nichts von der Breite ab: Der
  Gespräche-Knopf hing mobil an `md:hidden`, sein Ersatz an `desk:` — zwischen
  768 px und Maus zeigte **keiner** von beiden, und die Quellen standen im
  Textfluss statt daneben (Tims iPad-Befunde 15.08.). Deshalb die Dreiteilung:
  Wer eine Regel schreibt, fragt zuerst, ob sie am Platz oder am Eingabegerät
  hängt. `desk` und `tab` schließen einander aus, damit keine Regel von
  Tailwinds Ausgabereihenfolge abhängt.
- **Karten-Raster: Container-Query statt Fenster-Stufe — und Spalten statt
  Zeilen.** Am Desktop liegt ein Raster neben der 240-px-Seitenleiste, auf dem
  iPad nicht: Dieselbe Fensterbreite meint zwei verschiedene Platzangebote.
  Spaltenzahlen hängen deshalb an `@container` (Schwelle 768 px = zwei
  Spalten), nicht an `lg:`. Und ein `grid` füllt ZEILEN — jede Zeile wird so
  hoch wie ihre höchste Karte, unter der kurzen Nachbarin bleibt also Leere
  stehen. Wo Karten sehr verschieden hoch sind, sind die Rasterkinder darum
  **Spalten** (`flex flex-col gap-6`), die je für sich stapeln; welche Karte
  in welche Spalte gehört, entscheidet der Inhalt, nicht die Höhe (Konto-Seite,
  Tims iPad-Befund 16.08.: 459 × 494 px Leerfläche neben einer Karte, die
  weiter unten noch lange nicht zu Ende war). Die
  Breite deckelt die Hülle (`max-w-7xl`, ab `weit` 1600 px, für angemeldete
  Seiten ab `ultra` 2200 px — s. `lib/vollbreit.ts`) — ein eigenes
  `max-w-*` auf einem Raster verschenkt genau den Platz, den das Gerät hat.
- **Lesebreite: den KASTEN deckeln, nicht den Text darin.** Ein `max-w-[76ch]`
  an einem Absatz in einer 1.496 px breiten Karte lässt rechts 870 px leer, und
  eine halb gefüllte Kiste sieht nicht nach Absicht aus, sondern nach Fehler
  (Tim, 21.08.: „hier ist der ganze rechte Bereich frei, das sieht absolut
  scheiße aus"). Der Deckel ist trotzdem richtig — ohne ihn läuft Fließtext auf
  einem breiten Schirm über 145 Zeichen je Zeile (gemessen bei 976 px Karte,
  13 px Text; auf 21:9 sind es 220), und dort verliert das Auge beim Rücksprung
  die Zeile. Er gehört nur an eine andere Stelle. Fünf Fälle, fünf Antworten:
  - **Ein Einschub** (`aside`, „Lotti erklärt's einfach") deckelt sich SELBST.
    Der Leerraum liegt dann außerhalb des Kastens — er ist Seitenrand statt
    Loch, und dass ein Einschub schmaler steht als der Fluss, sagt genau das
    Richtige über ihn aus.
  - **Eine Aufzählung** in einer breiten Karte („Was diese Zahlen nicht
    hergeben") läuft in ZWEI Spalten (`@3xl:grid-cols-2` am `<ul>`,
    `@container` an der Sektion). Fläche gefüllt, Zeile lesbar. Das gilt auch
    für eine Folge kurzer **beschrifteter Absätze** (`dl` aus `dt`/`dd`) —
    untereinander sind vier davon vier halbe Zeilen, nebeneinander eine
    gefüllte Karte (Zuwendungs-Block auf `/haushalt/einnahmen`, Tim 24.08.:
    „der Text ist auch hier nur halbseitig"). Ein Stück, das eine Liste
    mitbringt, spannt sich dabei über beide Spalten (`col-span-2`).
  - **Ein langer Fließtext, der SELBST der Inhalt der Karte ist**, läuft
    ebenfalls in Spalten — dann aber als Textfluss, nicht als Raster:

    ```
    <section className="@container rounded-2xl … p-4">
      <p className="max-w-[76ch] @3xl:max-w-none @3xl:columns-2
                    @3xl:gap-x-8 @6xl:columns-3">
    ```

    Der Deckel bleibt für die schmale Karte stehen, oberhalb der Schwelle
    übernehmen die Spalten. Gemessen über alle Kartenbreiten hält das die
    Zeile zwischen **rund 56 und 95 Zeichen** und lässt nie ein Loch (am
    schmalsten direkt an einer Schwelle, wo die neue Spalte gerade erst
    hineinpasst):

    | Karteninhalt | Spalten | Zeichen (13 px) | Zeichen (11,5 px) |
    |---|---|---|---|
    | 566 px | 1 | 89 | 95 |
    | 736 px | 1 | 95 | 95 |
    | 942 px | 2 | 70 | 79 |
    | 1.118 px | 2 | 82 | 95 |
    | 1.366 px | 3 | 64 | 76 |

    Die Schwelle misst den **Innen**raum der Karte, nicht ihre Außenkante:
    Eine Karte mit `p-4` und 1 px Rahmen braucht 802 px Außenmaß, damit innen
    die 768 px von `@3xl` zusammenkommen — wer die Schwelle am Fenster
    nachrechnet, liegt um Polster und Rahmen daneben (nachgemessen: bei
    800 px Karte greift sie noch nicht).
    Zwei Bedingungen, sonst wird es schlechter statt besser: Der Text braucht
    **mindestens sechs Zeilen** (sonst stehen zwei Stummel nebeneinander), und
    die Karte muss wirklich breit werden können — in einer Rasterspalte
    (`breit:grid-cols-2`) ist sie es nie, dort greift die Regel von allein nicht.
  - **Ein einzelner Absatz** neben Grafik, Tabelle oder Liste in derselben
    Karte bleibt gedeckelt. Die Karte ist dann nicht leer, und ein Absatz, der
    kürzer ist als die Tabelle darunter, ist normaler Satz.
  - **Eine Grafik füllt den Rest der Zeile nicht, nur weil er da ist.** Eine
    Sparkline neben einer Kennzahl bekam die volle Restbreite und lief über
    700 px bei 46 px Höhe — acht Jahrgänge als flacher Draht. Sie gehört unter
    ihre Zahl; die frei gewordene Spalte trägt Text, der etwas erklärt. Ein
    leeres Feld ist ein Fehler, ein gedehntes Bild aber auch.

- **`ch` ist keine Zeichenzahl. Zwei Umrechnungen, beide gemessen (24.08.2026).**
  Die Zahl in `max-w-[76ch]` sagt nicht, wie viele Zeichen in einer Zeile
  stehen — sie sagt es um rund ein Viertel zu niedrig. Wer eine Lesebreite
  festlegen will, rechnet zweimal um:

  **① `ch` = Breite der Ziffer 0 in der Schrift DIESES Elements.** Nicht der
  Schrift des Textes darin, und nicht 1 em. Gemessen (`measureText`) an unseren
  beiden Schriften, unabhängig von der Größe:

  | Schrift | Gewicht | 1 ch | 1 ch bei 11,5 / 12,5 / 13 / 15 px |
  |---|---|---|---|
  | Inter (`font-sans`, Fließtext) | 400 | 0,631 em | 7,26 · 7,89 · 8,20 · 9,46 px |
  | Inter | 500 | 0,645 em | 7,42 · 8,07 · 8,39 · 9,68 px |
  | Inter | 700 | 0,674 em | 7,75 · 8,43 · 8,76 · 10,11 px |
  | Bricolage (`font-display`, h1–h3) | 700 | 0,665 em | 7,65 · 8,32 · 8,65 · 9,98 px |

  Also: `76ch` an einem `<p class="text-[13px]">` sind 623 px. Dieselben `76ch`
  an einem Kasten **ohne** Größenangabe messen die geerbten 16 px des Body und
  sind 767 px — 23 % mehr, obwohl in der Klasse dieselbe Zahl steht.

  **② Ein `ch` ist 1,26 gerenderte Zeichen.** Die Ziffer 0 ist breiter als ein
  durchschnittliches Prosa-Zeichen: In Inter 400 ist sie 0,631 em breit, das
  mittlere Zeichen unserer deutschen Seitentexte 0,484 em (gemessen über 36.000
  Zeichen echten Haushalts-Textes). Rechnerisch sind das 1,30 Zeichen je `ch`;
  im echten Umbruch bleibt am Zeilenende ein Wort liegen, gemessen über 500
  volle Zeilen im Browser sind es **1,257** — und zwar bei jeder Schriftgröße
  gleich, der Faktor ist reine Geometrie:

  | Klasse | gerenderte Zeichen | Klasse | gerenderte Zeichen |
  |---|---|---|---|
  | `46ch` | 57 | `70ch` | 88 |
  | `52ch` | 65 | `72ch` | 91 |
  | `56ch` | 70 | `74ch` | 93 |
  | `58ch` | 72 | `76ch` | **95** |
  | `62ch` | 78 | `80ch` | 101 |
  | `66ch` | 83 | `86ch` | 108 |
  | `68ch` | 85 | `88ch` | 111 |

  Rückwärts: **gewünschte Zeichen × 0,80 = die Zahl in der Klasse.**

  **Der Haushalts-Bereich steht bei `76ch` ≙ rund 95 Zeichen je Zeile** — das
  ist der gelebte Wert, an dem sich neue Bausteine ausrichten. Die Zahlen 74/76
  tragen die 115 Fließtext-Stellen des Bereichs; wer eine neue schreibt, nimmt
  `76ch` und nicht eine frei gewählte Zahl.

  **Wo der Deckel am Kasten sitzt, trägt der Kasten die Schriftgröße seines
  Textes** — auch wenn sich nichts vererbt, weil jedes Kind seine Größe selbst
  setzt: `<ul class="max-w-[74ch] text-[13px]">`. Ohne die Angabe misst er die
  geerbten 16 px des Body, und dieselbe Zahl bedeutet ein Viertel mehr Breite.
  (Am Text-Element selbst — dem üblichen Fall, 241 der 270 Deckel im Frontend
  — stimmt ① von allein.) Genau daran hingen am 24.08.2026 vier Stellen: Der
  Stations-Fließtext lief auf 122 Zeichen, die Leistungsliste auf 114, der
  Lotti-Kasten auf 101, während der Bereich um sie herum bei 95 stand.

  Und: **nachmessen, nicht nachrechnen.** Rezept im Browser — `Range` über den
  Textknoten legen, `getClientRects().length` sind die Zeilen, per Binärsuche
  den Startoffset der letzten Zeile suchen; `Offset / (Zeilen − 1)` ist die
  Zeichenzahl der vollen Zeilen. Die Zahlen oben stammen genau daher.

## 5. Wiederkehrende Bausteine (Spez im Artboard „Ratsgespräch")

- **Mono-Kicker** über jedem Block: QUELLEN · AKTUELLES VON DER STADT · EXTERN ·
  AUS DEN RATSDEBATTEN · WIE ES WEITERGEHT · ZUM BEISPIEL — plus rechts eine
  ehrliche Zähl-/Zeitraum-Angabe („12 zitiert · 40 gefunden", „2019–2026").
- **Quellen-Zeile** (RG-02): n-Badge + vollständiger Titel in Leserolle
  `quelle`, darunter Gremium · Datum in `meta`; in allen Breiten mehrzeilig.
  Nicht zitierte Treffer bleiben hinter „Alle N Quellen“ / „Weitere“.
  Die kleinen Zitat-Chips im Antworttext bleiben Verweise auf diese Zeilen.
- **Stichwörter am Beschluss:** Themenfeld, Schlagwörter und verknüpfte Themen
  stehen auf dem Handy zunächst hinter einer neutralen Zeile „6 Stichwörter“
  (Web unter 640 px, iOS bei kompakter Breite). Ein Tippen zeigt alle Einträge;
  Themenlinks bleiben bedienbar. Auf großen Displays bleiben die kleinen Tags
  sichtbar. Die Zeile hat mindestens 44 px/pt Bedienfläche, Schriftrolle `meta`.
- **Ergebnis-Badges** (RG-03): Angenommen / Abgelehnt / Vertagt / Zur Kenntnis
  in Semantik-Tints, Radius 9999, 10,5/600. **Badge oder Punkt hängt an der
  Länge der Liste, nicht am Seitentyp** (Tim, 28.08.2026): Die lange, zum
  Überfliegen gedachte Trefferliste der Suche bleibt bei Punkt + Wort
  (`OutcomeDot`) — dort wären zwanzig gefüllte Flächen untereinander Lärm. Wo
  eine Liste kurz und gedeckelt ist und das Ergebnis zur Aussage gehört,
  steht das gefüllte Badge (`OutcomeBadge`): so auf der Themen-Karte, die
  höchstens fünf Beschlüsse zeigt. Beide kommen aus `components/decision-ui.tsx`
  und teilen sich `OUTCOME_META` — die Farben gehen nie auseinander.
- **Parteien** (Analyse, `components/parties/`, seit 12/2026): Halbkreis der
  Sitze neben **einem** Satz, darunter je Fraktion eine Zeile (Sitze, Anträge,
  neuester Antrag), die zu ihren Anträgen aufklappt. Zeigen auf eine Zeile hebt
  ihre Punkte im Halbkreis. Streitfragen der Wahlprogramme stehen in drei
  Spalten **dafür · teils · dagegen**, ohne Farbe dafür; aufgeklappt steht je
  Partei das wörtliche Zitat mit Link auf die Seite im Programm. Lehnt ein
  Programm nur die beschlossene Fassung ab, fragt die Frage nach dem Beschluss,
  und aufgeklappt steht zuerst, was beschlossen ist (Stadion). Balken zählen
  Änderungsanträge, nie Stimmen — wie eine Fraktion abstimmt, steht nur selten
  im Protokoll und deshalb nirgends auf der Seite. Wer keiner Fraktion
  angehört, hat unter „Ohne Fraktion“ eine eigene Zeile: Name, darunter Partei
  oder Amt; ohne Antrag führt sie zur Person statt aufzuklappen.
  Unter 2021–2026 zeigt ein Balken je Partei, was aus ihren Anträgen wurde
  (beschlossen, zur Kenntnis, vertagt oder ohne Beschluss, abgelehnt); die Zahl
  rechts folgt der Legende. Umbesetzungen der eigenen Ausschusssitze zählen
  dort nicht: Der Rat nimmt sie immer an.
- **Trends** (Analyse, `components/trends/`, seit 12/2026): gezählt aus
  Tagesordnungen und Protokollen, nur die Kurztexte im letzten Block
  („Zuletzt entschieden“, mit KI-Stern) stammen aus einem Sprachmodell. Jede
  Frage hat ihre
  eigene Form und ihre eigene Bewegung, sonst wird die Seite eine Wand gleicher
  Balken. Wo die Farbe wechselt, heißt sie das Themenfeld (§ 2); sonst ist
  alles Hafenblau. Pfeile zeigen die Richtung, sie werten nicht.
  - **Unter dem Zeiger antwortet jede Grafik** (Tims Wunsch 22.12.2026,
    `reading.tsx`): Sie bewegt sich, und sie sagt mehr als im Ruhezustand,
    nämlich worum es ging. Kurve und Bänder zeigen eine kleine Karte an der
    Stelle (`<ReadCard>`), Jahresspalten schreiben das Jahr in die Kopfzeile
    der Grafik oder stellen die Uhr. Zeilen treten hervor, die übrigen zurück
    (`gb-zeile`). Dasselbe geht mit Tippen und Pfeiltasten. Nichts verrutscht
    dabei: Text, der wechselt, hat seinen Platz schon im Ruhezustand.
  - **Was eine Karte nennt, lässt sich öffnen** (Tims Wunsch 23.12.2026): Der
    Titel darin ist ein Link zum Beschluss oder Punkt. An einer Zeile fährt man
    mit der Maus in die Karte hinein; sie hängt dort, wo der Zeiger ist, auf
    der Seite, von der er kam, und fängt ihn erst nach einer Viertelsekunde.
    Wer durch die Zeilen fährt, bleibt also nicht hängen. An Kurve und Bändern
    wandert die Karte mit; dort hält ein Klick (oder Enter) sie fest, mit
    Stecknadel. Ein Finger hält sie sofort, Escape schließt sie überall.
  - **Vom ersten Moment an die Form der Seite** (Tims Befund 23.12.2026, „das
    Skeleton sieht nicht mehr aus wie die Seite“): `skeleton.tsx` zeigt jeden
    Block mit seiner Überschrift, alles Gezählte als graue Fläche in seiner
    Größe. Überschriften und Raster stehen einmal in `frame.tsx`; wer dort
    etwas ändert, ändert beides. Kommen die Daten, bleiben Überschriften und
    weiße Flächen stehen, nur ihr Inhalt blendet ein.
  - **Bühne** (`.hh-tafel` + `.trend-stage`) im Ton des gewählten Themas: je
    Thema eine Kachel mit Zahl, Pfeil und kleiner Kurve (auf dem Handy eine
    Scroll-Zeile), darunter das Thema groß mit Kurve je Halbjahr und den
    neuesten Punkten. Zahlen stehen an drei Stellen: heute, Vorjahr,
    Höchststand. Beim Wechsel biegt sich die Kurve in die neue.
  - **Beschluss-Stapel** (`piles.tsx`, letzter Block): je Themenfeld ein
    Stapel aus bis zu vier Blättern, sechs Stapel offen, auf dem Handy eine
    Scroll-Zeile. Obenauf liegt der wichtigste Beschluss: ein Satz in klaren
    Worten, darunter der amtliche Titel, das Ergebnis als Stempel mit den
    Gegenstimmen. Hängt der Beschluss noch an etwas („gilt erst, wenn die EU
    zustimmt“), steht dieser Satz statt des Titels da. Das nächste Blatt
    schaut mit seinem Titel hervor und kommt mit einem Klick nach oben, das
    alte wandert nach unten. Das Blatt führt zum Beschluss, der Kopf zu allen
    Beschlüssen des Felds, ein Ort im Titel zu seiner Themenseite. Der Stempel
    gehört nur hierher.
  - **Jahresspalten** (`year-columns.tsx`): Jede Spalte ist über die ganze Höhe
    anfassbar, eine ist gewählt, Pfeiltasten wechseln das Jahr. Die Maus liest
    im Vorbeifahren, ein Klick hält das Jahr fest. Ein neues Wort lässt die
    Säulen stehen und schiebt sie auf die neue Höhe.
  - **Neue Wörter** abwechselnd über und unter einer Linie, die einmal
    durchläuft; schmal in zwei Spalten.
  - **Uneins:** je Themenfeld ein Balken vom Schnitt aller Beschlüsse zum
    eigenen Anteil, in Hafenblau, unter dem Schnitt blass. Gezeigt wird der
    **Anteil** nicht einstimmiger Beschlüsse, nie, wer wie gestimmt hat. Die
    Karte führt zum letzten davon, ein Klick auf die Zeile (Pfeil am Ende)
    klappt die letzten drei auf.
  - **Debatten** als Sprechblasen, so breit wie die Zahl der Beiträge; die
    längste voll in Hafenblau, die übrigen im Tint. Vorher tippen drei Punkte.
    **Das Thema steht als Überschrift über seiner Blase**, eine Linie trennt
    die Debatten: Klein darunter war nicht zu erkennen, was wozu gehört. Unter
    dem Zeiger zerfällt die Blase in einen Abschnitt je Person, ohne Namen.
    Keine Lautstärke-Welle: Protokolle kürzen Beiträge, ihre Länge sagt nichts.
  - **Sitzungsdauer:** Uhr für das gewählte Jahr, daneben Säulen in
    Hafenblau, je später, desto dunkler; der Strich ist die längste Sitzung.
  - **Ausschuss und Rat:** ein breites Band für das, was beide angenommen
    haben, je eine graue Linie für das, was beide abgelehnt haben, und in
    Hafenblau die wenigen Vorlagen, bei denen der Rat anders entschied. Voller
    Punkt heißt angenommen, Ring abgelehnt; das gilt auch für **Erst abgelehnt,
    später angenommen**, wo die Linie dazwischen so lang ist wie die Zeit.
  - **Wörter lösen sich ab:** je Paar eine kleine Grafik, das alte Wort grau,
    das neue in Hafenblau mit Fläche; der Punkt steht im Jahr, seit dem das
    neue häufiger ist. Gezählt werden Protokolle, nicht Nennungen. Wer ein Jahr
    liest, liest es in allen Paaren; die Zeile unter den Wörtern nennt es.
  - **Was immer wiederkommt:** je Ort ein Band über die Jahre, geschichtet nach
    Themenfeld, höchstens drei plus „Übriges“. Jede Zeile hat ihre eigene
    Skala, deshalb steht die Zahl am Ende. Wer ein Jahr liest, sieht es in
    allen Zeilen; die Legende hebt ein Themenfeld hervor. Die Zahl am Ende
    zählt immer das, was gerade zu sehen ist.
- **Zeitstrahl** (RG-03): 16-px-Rail, Punkte 10 ⌀, letzte Station = gefüllter
  Punkt mit Halo + primary/6-Box „AKTUELLER STAND".
- **Zeitband** (Pläne der Stadt, `components/plans/time-band.tsx`): ein Plan
  als Strecke auf einer Zeitachse — vom Beschluss bis zum Laufzeitende, darauf
  jede Station im Rat. **Kein Fortschrittsbalken:** durchgehend ein Ton, die
  Gegenwart ist ein 1,5-px-Strich in Signal-Orange (ein Marker, keine Fläche)
  quer durch alle Bänder; nichts ist „bis heute gefüllt“. Was das Band sagt,
  sagt es über die Form: gefüllt im Primär-Tint (bg /25, dunkel /35, ohne
  Rahmen) = beschlossen · gefüllt neutral (Muted /20, dunkel /30) = zur Kenntnis
  genommen · 1,5 px gestrichelt = in Arbeit (gestrichelt heißt „noch nicht“,
  § 4) · läuft per Maske blass aus = ohne Enddatum, kommt blass herein =
  begann vor der Achse. Marken: Punkt 9 ⌀ gefüllt = Bericht mit Vorlage, Ring
  = mündlich, ohne Text · Strich 3 × 22 = Beschluss über den Plan · Raute
  9 px = vorgesehene Überprüfung · 2-px-Spur davor = Laufzeit des Vorgängers,
  gepunktet bis zum Band verbunden. Höhe 14 px (Übersicht) / 16 px (Kopfbühne,
  Marken 11 ⌀). Lagen kommen als Anteile der Achse aus dem Backend
  (`council/plan_pages.py`); gezeichnet wird mit Prozent-Lagen, kein SVG.
  **Übersicht:** alle Pläne auf EINER Achse (Bestand ab 2018 bis zehn Jahre
  voraus), drei Spalten Text · Band · Berichtslage; die Kopfzeile der Gruppe
  mit den Jahren bleibt beim Scrollen stehen, die Jahreslinien laufen von
  Zeile zu Zeile durch. Unter 672 px Kartenbreite steht das Band unter dem
  Titel — dieselbe Achse, der Strich für heute liegt in jeder Karte an
  derselben Stelle. Das Band ist rein bildlich (`aria-hidden`): Was es zeigt,
  steht als Text daneben — die Berichtslage in jeder Zeile in genau zwei kurzen
  Zeilen („12 Berichte“ / „zuletzt 08.10.2026“), alles Weitere aufgeklappt.
  Unter der Maus nennt eine Karte Datum, Art und Titel der nächsten Marke, ein
  Klick darauf öffnet den Beschluss (`components/plans/plan-lane.tsx`).
  **Kopf der Übersicht:** dieselbe Idee einmal groß, ein Strahl um „heute“:
  links durchgezogen die zwei letzten Berichte, rechts gestrichelt die zwei
  nächsten Termine laut Plan; schmal läuft er senkrecht. Die Legende nennt drei
  Zeichen, die übrigen stehen hinter „Alle Zeichen“. **Kopfbühne der Planseite:** eigene Achse je Plan,
  jede Marke ein Knopf zum Eintrag im Zeitstrahl; vor 2018 liegt eine neutrale
  Fläche „vor 2018“ — dort fehlen die Daten, nicht die Berichte. Einmal beim
  Aufbau fährt das Band von seinem Beginn her auf und die Marken gehen
  chronologisch auf (Richtung der Zeit, kein Füllstand).
- **Lücke im Zeitstrahl** (`components/plans/report-log.tsx`): Der Zeitstrahl
  eines Plans steht nach Jahren, das jüngste zuerst; jedes Jahr ist eine
  Mono-Zwischenzeile mit Haarlinie. Jahre, in denen kein Bericht zu finden
  war, stehen als EIN Eintrag mit gestrichelter Linie und kursivem Satz
  („2025–2026 · kein Bericht im Rat gefunden“, im laufenden Jahr „bisher …“) —
  neutral, ohne Warnfarbe. Steht über der jüngsten Station eine Lücke, heißt
  ihr Kasten „Zuletzt im Rat“ statt „Aktueller Stand“. Der Satz dazu steht
  einmal in einem gestrichelten Kasten über dem Strahl, mit der Einordnung:
  eine Aussage über die Berichte, nicht über die Arbeit. In einer breiten
  Karte (ab 672 px) steht das Datum als eigene Spalte vor dem Titel.
- **Maßnahmen als Kästchen** (`components/plans/measures.tsx`): Jedes
  Handlungsfeld trägt in seiner Kopfzeile ein 12-px-Kästchen je Maßnahme
  (Radius 3, bg primary/15, Rahmen /40), Pakete 7 px abgesetzt. Alle gleich
  getönt, solange es keinen Stand je Maßnahme gibt; die Liste ist ihr eigenes
  Bild, keine zweite Grafik darüber.
- **Geld** (RG-04): Bricolage-Großbetrag + Vergleichszeilen (Label · Balken h 6 ·
  Betrag), Delta in Signal-Orange, jeder Betrag mit [n].
- **Eckdaten** (Plan „Akte“, `components/key-facts.tsx`): Kicker ECKDATEN, darunter
  der Beschluss als Kopf (Datum · Gremium in Mono, Ergebnis-Badge, Titel mit
  [n]) — **ohne Etikett-Spalte**, die nahm ein Drittel der Breite für fünf
  Wörter (Tim, 02.10.2026). Dann Kacheln (Radius 10, `bg-muted/60`, Mono-Etikett
  oben): Abstimmung als **Text** (keine Grafik, s. § 8) — „Mehrheitlich“ groß,
  die Zählungen darunter —, Betrag als Bricolage-Großbetrag 22 mit der Grenze
  („größter Betrag im Beschlusstext“). Unter 480 px untereinander. Zuletzt
  und Als Nächstes mit Punkt wie im Verlauf (RG-03). Steht **unter** der
  Antwort, nicht darüber: Die Karte kommt erst mit dem Ende der Antwort, und
  darüber eingeschoben spränge der Text, den man gerade liest.
- **Unter der Antwort: ein Baustein offen, der Rest in „Mehr dazu“**
  (`components/answer-blocks.tsx`, seit 12/2026, auch auf der geteilten
  Antwort). Offen stehen die Eckdaten und **ein** Baustein, der zur Frage
  passt; welcher, sagt das Backend (`council/answer_blocks.py`), nie der
  Client. Alles andere ist **eine Karte mit einer Zeile je Baustein**: Zeichen
  16 px, Name 13,5 px, rechts gedämpft der Umfang („64 Stationen“), Pfeil;
  44 px hoch, mit Maus 40, dazwischen Haarlinien, kein Kicker darüber. Jede
  Zeile klappt bei sich auf, unabhängig von den anderen. Darin verliert der
  Baustein Rahmen und Kopf (`data-block-head`), denn die Zeile ist sein Kopf.
  **Keine Pillen:** Sie brachen am Handy ungleich über drei Zeilen um (Tim,
  22.12.2026). Ein neuer Baustein kommt als Zeile dazu, nicht als weiterer
  offener Block. Der Verlauf zeigt offen vier Stationen, aufgeklappt acht.
  Zugeklapptes bleibt eingehängt und wird mitgedruckt. Das Angebot der
  Gründlichen Recherche ist die letzte Zeile, keine eigene Karte.
- **Vorschlagszeilen der leeren Fragen-Seite** (`components/council-qa.tsx`,
  „Zum Beispiel“): Jede Zeile ist genau zwei Textzeilen hoch (`min-h-[3em]`),
  egal was drinsteht. Fragen zu eigenen Themen stehen vorn, höchstens zwei,
  nur bei frischem Anlass: Frage auf einer Zeile, darunter 11,5 px gedämpft
  der Anlass („Dein Thema · Heute · Rat“). Kein eigener Kicker, keine andere
  Farbe. Der Text tauscht nie unter dem Blick: Es steht der Stand vom letzten
  Besuch, Neues kommt beim nächsten.
- **Themenseite einer kuratierten Themenakte** (`components/themenakte.tsx`,
  Teile in `components/themenakte/`, Schalter `themenseiten`, seit 12/2026;
  neu gebaut am 21.12.2026 nach Tims Freigabe des Entwurfs). **Ein Auftakt und
  fünf Abschnitte statt zwölf:** Worum es geht, Verlauf, Wer wofür stand, Zum
  Weiterlesen, Unterlagen — vom Kurzen zum Tiefen. Höchstens 1280 px. Was
  nebeneinander steht, entscheidet jeder Abschnitt über die Breite der Seite
  selbst (`@container/thema`), nicht über das Fenster — mit und ohne
  Seitenleiste dasselbe Bild. Zwischen den Abschnitten 56 px, ab `@4xl` 88 px.
  **Der Abschnittskopf ist nur ein Titel** (Bricolage 28 / 34), rechts in
  `text-meta` die ehrliche Angabe („51 Debatten, 2009–2026“) — kein Zeichen,
  keine Haarlinie, kein Mono-Kicker: Bei zwölf Abschnitten mit gleich lautem
  Kopf fand man keinen mehr. Eine Pillenleiste unter dem Auftakt springt zu
  den Abschnitten; sie behauptet nicht zu wissen, wo man gerade liest.
  - **Auftakt:** eine Fläche (`.hh-seitenbuehne`, Radius 20 / 24). Ab `@4xl`
    links Titel (bis 56 px), ein Satz und der Stand, rechts das Bild in voller
    Höhe; schmaler steht das Bild oben. Text steht **nie auf dem Bild**. Der
    Stand ist aus den Phasen gerechnet: ein Strich je Schritt, die erreichten
    gefüllt, darunter der erreichte Schritt in Primär und was mit Termin noch
    kommt. „Steht an · heute ↓“ ist der einzige gefüllte Knopf. Die anderen
    Bilder stehen als kleine Ansichten **mit Beschriftung** („1939“,
    „Entwurf“, `DossierImage.caption`) auf dem Bild; ein Tipp tauscht es an
    Ort und Stelle. **Die Bilder laufen von selbst durch** (Tim, 22.12.2026):
    sieben Sekunden je Bild, weich überblendet, die Regeln dazu in § 7. Der
    Nachweis steht oben rechts in Weiß auf Nachtblau und
    führt zur Quelle. Zeichnungen und Karten (`light`) stehen ganz im Bild.
    **Jede Themenseite hat ein Titelbild** (Tim, 21.12.2026); tragen die
    Unterlagen keines, liegt ein frei lizenziertes Foto in
    `council/themenbilder/` (`QUELLEN.md` dort). Ein weißer Scan-Rand oder ein
    angeschnittenes Logo wird abgeschnitten (`clip`), der Nachweis bleibt.
  - **„Verfolgen“ steht in der Kopfzeile neben „Teilen“**, in derselben
    stillen Form. Für Gäste klappt dort das Feld für die E-Mail-Adresse auf:
    auf dem Handy im Fluss, ab `sm` als kleine Fläche über dem Bild, sonst
    schöbe es den ganzen Auftakt nach unten. Mit dem Schalter `bescheid` steht
    dort die Pille „Bescheid“ (§ 6).
  - **Frag den Rat ist der Fuß des Auftakts** (`FragDenRatChat gross rollen`),
    für Gäste wie für Angemeldete: das Feld in voller Breite, darunter drei
    Fragen als Pillen — kurz beschriftet (`beispielfragen_kurz`), gestellt
    wird die ganze Frage. Auf dem Handy rollen die Pillen in einer Zeile.
    Rückfragen aus der Antwort sind ganze Sätze und brechen um. Das Gespräch
    rollt über dem Feld (höchstens 32 rem oder 65 % der Fensterhöhe). Es
    antwortet nur aus dieser Akte; „Anderes Thema fragen“ führt zur
    Fragen-Seite, eine Frage zu etwas anderem bekommt einen Satz und den Knopf
    „Im ganzen Ratsarchiv fragen“ — kein selbsttätiges Weiterleiten. Eine
    Antwort sieht aus **wie auf der Fragen-Seite**: gleiche Länge, gleiche
    Schrift, Nummern für Beschlüsse und Buchstaben für Anlagen im Text, dazu
    die Liste Beschlüsse, Wortbeiträge, Anlagen, Pressemitteilungen
    (`AnswerBlocks`), zugeklappt unter dem Text. Mit Platz stehen die Quellen
    **neben** dem Text (`BelegeSpalte`): was die Antwort zitiert, offen und
    ohne Kasten, je Eintrag Nummer oder Buchstabe, Titel, eine Zeile Angaben;
    darunter je Art eine Zeile für das Übrige („Weitere Beschlüsse 45“). Ein
    Eintrag erscheint zusammen mit seiner Nummer im Text; zeigt oder tippt man
    auf die Nummer, leuchtet er auf. **Es rollt nur das Gespräch**, mit einer
    schmalen Leiste — nie ein zweiter Bereich darin (Tim, 22.12.2026). Text
    und Quellen bleiben dabei nebeneinander stehen (`useBleibtStehen`). Geht
    das Gespräch unter der Kante weiter, blendet der Text dort aus. Eine
    Haarlinie trennt die Fragen. Der KI-Stern steht am Ende der Antwort, auf
    der Zeile des letzten Wortes. „Auf der Fragen-Seite weiterlesen“ und
    „Anderes Thema fragen“ stehen unter den Rückfragen in einer Zeile links.
  - **Steht an** folgt gleich nach dem Auftakt: eine Karte **je Tag** (Rahmen
    primary/25), Datumskachel und Datum im Kopf, jeder Punkt **einmal** mit
    Antragsteller und „Bericht“ oder „Beschluss“. Sein Weg durch den Tag ist
    eine kurze Schiene, je Sitzung eine verlinkte Zeile.
  - **Worum es geht:** ein Einstiegssatz (19 / 22 px, medium), vier Blöcke mit
    „Mehr →“ ins Kapitel. Rechts eine Karte: oben **der Ort**, darunter der
    Steckbrief, jede Zeile mit Quelle. Den Ort zeichnet die Akte von Hand
    (`site`) oder nimmt den Umriss ihres Bebauungsplans aus den Geodaten der
    Stadt (`site_plan`, dann mit der Zeile „Umrandet: Bebauungsplan 831“) —
    der Treffer des Geocoders ist bei einer Brücke das nächste Haus mit ihrem
    Namen. Blöcke und Steckbrief nennen **keine Beträge**: Geld steht einmal,
    in den Kennzahlen.
  - **Kennzahlen** schließen unter einer Haarlinie an, ohne eigenen Kopf: Zahl
    in Bricolage 40 / 46, das Maß klein daneben („5,29 € je m²“), ein kurzer
    Satz, dazu ein Balken je Teil oder ein gestapelter. Bei zwei Kennzahlen
    steht die Grafik neben der Zahl, bei drei darunter. Jeder Wert trägt seine
    Einheit, Annahmen stehen darunter. Steckbrief und Kennzahlen teilen eine
    Quellenliste, zugeklappt.
  - **Quellen stehen an der Aussage** wie in Frag den Rat (`ZITAT_CHIP` am
    letzten Wort) und führen zur Seite des Dokuments (`#page=`). Listen sind
    zugeklappt („7 Quellen“).
  - **Verlauf, oben: was sich verschoben hat** — auf der Tafel `.hh-tafel`,
    eine Reihe zur Zeit, umgeschaltet mit `Segmented` (einmal, außerhalb der
    Reihen, sonst verschwindet der gedrückte Knopf samt Fokus). Die jüngste
    Angabe ist die Überschrift („frühestens Anfang 2030“). Je Ankündigung eine
    Zeile: vorn, was wann gesagt wurde (der Link zur Quelle), dann ein Balken
    **von der Ankündigung bis zum genannten Termin** mit dem Wert darin. Die
    Jahre stehen über und unter den Balken, „heute“ ist eine gestrichelte
    Linie in Signal. Bei Dauern beginnt der Balken bei null.
  - **Verlauf, unten: die Jahre.** Oben, was außerhalb des Rats geschah
    („Bau“, „Projekt“, `track_label`), unten der Rat; Geplantes gestrichelt.
    Waagerecht nur, wo es passt: drei bis acht Jahre und unter drei Einträgen
    je Seite, ab `@5xl`. Sonst laufen die Jahre in Spalten, jedes an seiner
    Schiene. Abstimmungen **als Text**.
  - **Wer wofür stand:** je Partei eine Zeile, je Frage eine Spalte
    (`Themenakte.party_questions`); im Kopf Jahr, Frage und Ausgang. Eine
    Antwort hat zwei bis vier Wörter. **Keine Farben für dafür oder dagegen:**
    Dafür ist getönt (primary/16), teils oder offen hat nur eine Kontur,
    kritisch ist grau — die Legende steht darunter, eine leere Zelle heißt
    „nichts gefunden“. Unter `@4xl` steht eine Frage zur Zeit, gewählt über
    das Jahr. Eine Zeile klappt auf zur Haltung über die Jahre (`stances`, von
    Hand, mit Protokollseiten) und zu allen Debatten der Partei. Seiten ohne
    solche Fragen heißen „Stimmen aus dem Rat“ und zeigen je Partei die
    jüngste Zeile. Darunter, zugeklappt, **die Debatte im Einzelnen:** jeder
    Beitrag der einen kuratierten Debatte, nach Fraktionen, er klappt zum
    Absatz des Protokolls auf. Die Sätze je Debatte sind erzeugt, deshalb der
    KI-Stern im Kopf.
  - **Zum Weiterlesen:** je Kapitel eine Kachel mit seinem Bild oder, ohne
    Bild, seiner sprechendsten Zahl (`Chapter.fact`) auf der Bühnenfarbe,
    darunter Titel und Frage. Vier je Zeile, drei bei drei Kapiteln, zwei auf
    dem Handy. **Jede Zeile ist voll:** Geht die Zahl nicht auf, nehmen einzelne
    Kacheln zwei Spalten, zuerst solche mit Bild (`breiteKacheln`). Ein Tipp öffnet den Text in voller Breite **unter der Zeile
    seiner Kachel**, ab `@4xl` in zwei Spalten, eines zur Zeit. Bricht ein
    Absatz um, stehen auf beiden Seiten mindestens drei Zeilen, sonst bleibt er
    ganz (`useGanzeAbsaetze`; `widows` allein reicht nicht, Firefox kennt es
    nicht);
    `#kapitel-<key>` öffnet sein Kapitel. Geschlossene Kapitel bleiben im
    Dokument. **Nur echte Bilder:** eine Seite aus einer Anlage oder ein frei
    lizenziertes Foto, nichts Generiertes — ein erzeugtes Bild eines
    wirklichen Bauwerks sieht wie ein Beleg aus. Kein lesbares Kennzeichen,
    kein Gesicht im Vordergrund. Ab fünf Kapiteln hat jedes höchstens drei
    Teile; kein Absatz ohne Quelle (`tests/test_themenseiten.py`).
  - **Unterlagen:** eine Karte mit Reitern (`ReiterLeiste`): Beschlüsse, Noch
    ohne Protokoll, Debatten, Anlagen, Pressemitteilungen, jeder mit seiner
    Zahl. Über zwölf Zeilen filtern Pillen nach Teilthema. Sechs Zeilen, dann
    „Alle 23 Beschlüsse“. Debatten und Anlagen lädt erst ihr Reiter; dort
    steht in einer Zeile, was gelesen wurde und was als Scan ohne Text
    **nicht** zählt (`council/themenakten_grundlage.py`). Verwandte Themen
    stehen darunter in einer Zeile.

  Inhalt, Zahlen, Bilder und Beiträge kommen vom Server, kuratiert in
  `council/themenakten*.py`. Die Seite rechnet keine Summen und erzeugt keine
  Zusammenfassungen.
- **Themenseite ohne kuratierte Akte** (`components/topic-page.tsx`, seit
  12/2026): die Seite von rund 2.250 Orten, Projekten und Organisationen,
  ganz aus dem Bestand gebaut. Ab `@4xl/thema` zwei Spalten, rechts Karte, „Vorgänge
  je Jahr“ und „Oft zusammen beraten“; die rechte Spalte bleibt beim Rollen
  im Blick.
  - **Auftakt:** Art, Name, ein bis zwei Sätze, der Rest hinter „Mehr“ (er
    steht immer im Dokument). Darunter **eine** Reihe mit dem, was man hier
    tun kann: mit Konto das Fragefeld und „Verfolgen“, für Gäste nur
    „Kostenlos verfolgen“. Kein Fragefeld für Gäste — es führte nur zur
    Anmeldung (Tim, 21.12.2026). Mit dem Schalter `bescheid` ist „Verfolgen“
    die Pille „Bescheid“ in der Kopfzeile; der große Knopf der Gäste heißt
    „Kostenlos Bescheid bekommen“ und klappt dieselbe Auswahl auf.
  - **Wichtige Beschlüsse** erst ab acht Vorgängen, höchstens drei, der erste
    in Bricolage groß. Der Text ist die Kurzfassung, der amtliche Titel
    darunter der Link. Findet sich nichts, das trägt, fehlt der Abschnitt.
  - **Eine Zeile je Vorgang, nicht je Beratung:** Datum in Mono, Titel,
    Ergebnis als Punkt und Wort, die Stationen mit Pfeil. Was entschieden
    wurde, steht halbfett; was nur zur Kenntnis kam, normal. Zwanzig Zeilen,
    dann „weitere“. Ein Klick auf ein Jahr springt dorthin.
  - Auf dem Handy werden aus den Jahresbalken Säulen mit beschrifteten Enden
    und dem größten Wert.
- **Thema als erster Treffer der Suche** (`TopicHitCard`, seit 12/2026):
  Nennt die Suche ein Thema beim Namen, steht seine Karte über den
  Beschlüssen („Ort · 147 Beschlüsse und Berichte“), höchstens zwei, nur auf
  der ersten Seite ohne Filter.
- **Kopf der Suche** (`components/council-search/`, Schalter
  `suche-vorgaenge`): Das Suchfeld ist das eine Element, das man bedient; alles
  andere ordnet sich unter („mir passiert im Header so viel“, Tim 28.12.2026).
  Mit leerem Feld stehen dort nur Feld, Große Themen und die Liste.
  - **Filter: ein Knopf im Feld**, am Rechner mit Wort, am Handy als Zeichen. Er
    öffnet die Filter an Ort und Stelle, kein Blatt von unten, keine Reihe
    einzelner Pillen. Was gefiltert ist, steht als Chip mit × unter dem Feld.
    Der Knopf „20 Vorgänge anzeigen“ schließt die Filter und führt an den
    Listenanfang.
  - **Mit Suchwort** höchstens **eine** gestaltete Themenseite mit Bild, Name und
    einem Satz (`ThemenseiteKarte`), daneben am Rechner bzw. darunter am Handy
    die Zeile „Frag den Rat: …“ (`FragZeile`) mit der Frage, die sie stellt. Es
    gibt nur diesen einen Weg zu Frag den Rat, und nur, wenn es etwas zu fragen
    gibt; ohne Suchwort genügt das Menü. Eine ganze Frage im Feld geht wörtlich
    mit, dann steht die Zeile getönt zuoberst. Weitere Themen mit dem Wort im
    Namen teilen sich die Zeile „Auch:“.
  - **Zahl und Reihenfolge stehen direkt über der Liste:** links „136 Vorgänge ·
    189 Beratungen“ (über dem ganzen Bestand nur die erste Zahl), rechts ein
    leises Menü mit allen Reihenfolgen und ab `md` „Seite 1 von 7“ mit zwei
    Pfeilen; die einzelnen Seitenzahlen stehen nur unter der Liste. Der KI-Stern
    hängt einmal an der Zahl, er steht für alle Kurztexte darunter.
- **Vorgangskarte** (`MatterCard`, seit 4.0.0): ein Treffer je Vorgang, nicht je
  Beratung. Titel, Kurzfassung (amtlicher Text nur ohne sie), eine Zeile mit
  Vorlage, Betrag und Abstimmung, dazu die **Stationen**: Punkt in der
  Ergebnisfarbe, Ausschuss, TOP, Datum und Ergebnis als Wort. Vorn die Station, die
  entschieden hat; dorthin führt die Karte, jede andere Station zu ihrem eigenen
  Beschluss. Ab 42 rem Kartenbreite stehen sie als rechte Spalte hinter einer
  Haarlinie, darunter als Zeilen (Handy 44 px hoch). Mehr als vier weitere
  klappen auf.
  - Trifft ein Filter nur eine Station, spricht die Karte für diese; die anderen
    bleiben mit hohlem Punkt und „nicht im Filter“ stehen.
  - Die Vorschau daneben (ab 1360 px) zeigt die angeklickte Station; Karte und
    Station sind dann markiert. Enter öffnet gleich die ganze Seite: Für die
    Tastatur steht die Vorschau erst hinter allen Karten. Wer von der Seite
    zurückkommt, findet Listenstelle und Vorschau wieder vor.
- **Bericht aus Bausteinen** (Recherche Plus, `components/bericht-bausteine.tsx`,
  seit 12/2026): Das Modell wählt die Form, die Komponenten folgen den Mustern
  hier. **Kopf jedes Abschnitts:** Zeichen in einer 28-px-Kachel (Radius 8,
  bg primary/10), Titel in Bricolage, eine Haarlinie bis zum Rand und rechts
  die ehrliche Angabe in Mono („2023–2026“, „6 Punkte“) — man sieht die Form
  des Berichts beim Überfliegen. **Datenbausteine stehen auf einer Karte**
  (`bg-card`, Rahmen, Radius 12, Schatten § 4), Fließtext bleibt auf der
  Seite.
  - **Urteil** ist die Schlagzeile: Karte mit 40-px-Scheibe samt Zeichen
    (Haken, Kreuz, halber Kreis, Sanduhr) und dem Wort in Bricolage 24; der
    Ton (Semantik-Tints) steht nur in Scheibe und Wort, daneben hinter einer
    Haarlinie der Satz — auf dem Handy darunter.
  - **Kennzahlen:** die Zahl groß (allein 30, sonst 24, zu dritt 22), „rund“
    davor und die Einheit dahinter kleiner und gedämpft, darüber ein
    3-px-Strich in Primär. Eine Zahl steht allein über die volle Breite, drei
    stehen in einer Reihe; auf dem Handy zwei Spalten, mit einem langen
    Betrag („57.339.000 € netto“) eine.
  - **Verlauf:** ab `sm` eine Datumsspalte links der Schiene (Tag.Monat,
    darunter das Jahr — kräftig, wo es wechselt). **Mehr Zeit zwischen zwei
    Stationen, mehr Schiene** (vier Stufen: unter 2, unter 8, unter 20 Monate,
    mehr), aber nur, wenn jede Station ein volles Datum trägt. Die letzte
    Station steht in der primary/6-Box mit „ZULETZT · vor 6 Monaten“.
  - **Verfahrensstand** (Daten aus der Datenbank): Mono-Kicker mit Kennung,
    rechts je Schritt ein 10-px-Kästchen (gefüllt = erledigt, Ring = aktuell,
    gestrichelt = steht aus; die Kästchen der Maßnahmen) und „Schritt 3 von
    5“ bzw. „nächste Beratung in 2 Wochen“. Darunter der Zeitstrahl: erledigt
    = gefüllter Punkt auf durchgezogener Schiene, Sitzung ohne verzeichnetes
    Ergebnis = hohler Punkt, der aktuelle Schritt in der primary/6-Box
    („LÄUFT GERADE“ / „ALS NÄCHSTES“), was aussteht gestrichelt. Eine laufende
    Beteiligung trägt ein Band in der Grammatik des Zeitbands: ein Ton von
    Beginn bis Ende, heute ein 1,5-px-Strich in Signal-Orange, kein Füllstand
    — **mit seiner Achse:** „Beginn 23.11.2026“ und „Ende 28.12.2026“ unter
    den Enden, „heute“ über dem Strich. Ein Balken mit einem Strich darin sagt
    für sich nichts (Tim, 04.12.2026).
  - **Abstimmung** als Text, nie als Grafik: Ergebnis-Badge, „Mehrheitlich“
    in Bricolage 24, die Zählungen als Chips (Gegenstimmen im Fehler-Tint),
    darunter „IM SELBEN TAGESORDNUNGSPUNKT“ die Anträge mit dem Ergebnis in
    einer Spalte am rechten Rand.
  - **Tagesordnung:** Titel links, Ergebnis-Badge rechts in einer Spalte —
    wer sie hinunterliest, kennt die Sitzung.
  - **Positionen** als Karten in zwei Spalten: Parteipunkt, Name 700, rechts
    der Haltungs-Chip mit Zeichen; die Haltung ist außerdem die 3 px breite
    linke Kante der Karte (eine Linie, keine Fläche). Eine Quelle in Worten
    steht als Mono-Fuß der Karte, eine [id] bleibt Chip im Satz.
  - **Nächste Schritte:** der Termin als Kalenderblatt (44 × 52, Monat auf
    primary/10, Tag in Bricolage), ohne Termin ein gestricheltes Blatt mit
    Sanduhr; daneben der Abstand („in 4 Wochen“, im Browser gerechnet).
  - **Tabelle:** Kopf in Mono-Versalien, erste Spalte 600 und linksbündig,
    Zahlenspalten rechtsbündig, Zeile unter dem Zeiger hinterlegt. **Ist die
    erste Spalte Zeit, steht zwischen zwei Zeilen ein Streifen** (Mono 11,
    `bg-muted/40`): links der Abstand („+4 Jahre“), in jeder Zahlenspalte die
    Veränderung („+70 Pkt.“, „±0“) in den Richtungsfarben der Zahlentabelle
    (Plus Smaragd, Minus Signal, kein Urteil). Ungleiche Schritte — 1980,
    1984, … 2015, 2025 — lassen einen Sprung sonst größer oder kleiner wirken,
    als er ist. **Größter und kleinster Wert je Spalte sind markiert:** der
    größte auf primary/10 mit Pfeil nach oben, der kleinste umrandet mit Pfeil
    nach unten, bei Gleichstand alle. Nicht die größte Veränderung — mit
    fehlenden Jahren ließe sie sich nicht ehrlich je Jahr angeben. Gerechnet
    wird im Backend (`council/report_table.py`), unter der Tabelle steht in
    einer Zeile, was die Zeichen bedeuten. **Dieselbe Tabelle steht in der
    schnellen Antwort** (Schalter `antwort-tabellen`), dort so breit wie ihr
    Inhalt — die Legende bricht in der Breite der Tabelle um, statt sie über
    die Spalte zu ziehen; auf dem iPad höchstens 170 pt je Spalte.
  - **Keine Grafik ohne ihre Beschriftung.** Jedes Band, jede Markierung
    nennt, was sie zeigt und was an ihren Enden steht — an der Grafik selbst,
    nicht nur im Satz daneben.
  - **iOS** (`ReportBlocksView.swift`) zeichnet dieselben Bausteine mit den
    Bausteinen der App (`OutcomeBadge`, `RatsCountingNumber`, `RatsMotion`).
    Was sich mit der Breite ändert, hängt dort an der Größenklasse: Auf dem
    iPhone steht das Datum über dem Text, die Positionen untereinander und
    das Urteil über seinem Satz; auf dem iPad gibt es die Datumsspalte, zwei
    Spalten Positionen und drei Kennzahlen in einer Reihe. Die Anträge einer
    Abstimmung stehen auf beiden mit Badge und Zählung unter dem Titel, weil
    nebeneinander beides umbrach. Eine Zeile mit Beschluss ist als Ganzes
    das Ziel (44 pt) und trägt den Pfeil immer — einen Zeiger gibt es nicht.
  - Was die Unterlagen nicht hergeben, steht gestrichelt und kursiv (§ 4) mit
    gestricheltem Kreis. Ein Beleg als [id] steht im Satz, nie in einer
    eigenen Zeile. Zeilen mit Beschluss öffnen ihn: Fläche und Pfeil unter
    dem Zeiger.
  - **Bewegung** (§ 7) spielt erst, wenn der Baustein im Bild ist
    (`lib/use-im-bild.ts`) — unter dem Falz spielte sie für niemanden. Die
    Bausteine laufen gestaffelt ein, Verlauf und Verfahrensstand gehen
    chronologisch auf (`.zeitleiste-auf`), Kennzahlen zählen hoch
    (`useCountUp`), Scheibe, Badge, Kästchen und Kalenderblatt springen kurz
    auf (`animate-pop-in`, alles unter 44 px). Am aktuellen Schritt läuft ein
    Ring nach außen und ruht 60 % des Takts (`.verfahren-jetzt`).
- **Parteien** (RG-09): Dot + Label 700 + Position 1–2 Sätze + Paraphrase kursiv
  „— Sprecher, Datum"; Badge „uneinheitlich" (Amber); Fußzeile „Paraphrasen,
  keine wörtlichen Zitate". Die Kopfzeile (Name · Haltung · Beiträge · „Dazu
  fragen") **bricht um**, jedes Stück bleibt für sich ganz; „Dazu fragen"
  steht am rechten Rand seiner Zeile. Mit Maus sitzt es oben rechts in
  freigehaltenem Raum, damit der Hover-Knopf keine leere Zeile belegt.
  **Ladezustand und Live-Stream (seit 12/2026):** Statt blinder Skelett-Balken
  zeigt die Karte beim Laden den echten Suchweg (`SuchwegListe` /
  `SearchTrailList`: Protokolle durchsuchen, Aussprache zu den belegten
  Beschlüssen laden, Positionen je Fraktion zusammenfassen). Jede fertige
  Fraktion läuft direkt nach dem Ende ihres Objekts über der gestrichelten
  Suchweg-Zeile ein (Reihenfolge nach Beitragszahl, damit am Schluss nichts
  springt). Sobald alle da sind, klappt der Suchweg an derselben Stelle im
  Kartenfuß zur leisen Zeile „Suchweg · N Schritte ⌄“ zusammen (`inKarte` /
  `inCard`: aufgeklappt auf `bg-muted/40` bzw. `RatsColor.stage`, damit Karte
  nicht in Karte verschwimmt). Geteilte Snapshots tragen keinen Suchweg.
- **Presse-Block** (RG-06): max 3 Zeilen, gestrichelt, External-Link-Icon,
  nie Fußnoten-Ziel.
- **Seite hinter dem Profil-Link** (`/insta`, `components/insta/`, seit
  12/2026; Tim: „so ein bisschen sehr langweilig“ zur ersten Fassung, einer
  Linkliste). Sie sieht aus wie unsere Reels: oben der Hafen mit Lotti auf der
  Barkasse, randlos, die Überschrift weiß im Himmel, unten läuft das Wasser als
  Welle in die Seite. Ab `lg` steht das Bild links fest, die Karten rollen
  rechts. Der Film im Kopf ist stumm, läuft einmal (Lotti winkt zur
  Begrüßung) und ersetzt das Bild erst, wenn er wirklich läuft; bei
  reduzierter Bewegung oder Datensparen bleibt das Bild.
  Darunter je Reel **eine** Karte: Bild aus dem Film (4:3), Frage, eine Zeile,
  runder Pfeil; Text steht nie auf dem Bild. Das Wort zählt gleich auf der
  Karte: Die Säulen fahren auf ihre neue Höhe, Lotti radelt darüber zum Jahr
  mit den meisten Sitzungen (`lib/word-ride.ts` rechnet die Straße). Immer von
  links nach rechts, sonst stünde die Schrift am Rad spiegelverkehrt.
- **Neuigkeiten-Karte** (`components/release-news-card.tsx`, seit 3.0.0; Tims
  Befund 07.10.2026: „fühlt sich langweilig an … mehr Bilder, mehr Anreiz").
  Kopf: Lotti `hat-idee` 56/72 px · Mono-Kicker „NEU BEI RATSLOTSE · 3.0" ·
  Titel Bricolage 26/30 extrabold (nie größer als das „Moin" der Seite) ·
  Teaser in `hinweis` · rechts der **Fortschritt** (je Kachel ein 36×6-Balken,
  angesehen = Signal als Marker, darunter „1 von 3 angesehen" in `meta`), nur
  wo die Kacheln nebeneinander stehen. Ein kleines × (40 px) in der Ecke blendet
  aus. Darunter je Neuerung eine **Video-Kachel**: Titelbild randlos
  (`object-top`), Radius 18, Verlauf in der Kachelfarbe (§ 2), oben links
  Nummer bzw. Haken in einem weißen 32-px-Kreis, oben rechts die Länge
  („▶ 0:24", gemessen, nie geschätzt), mittig ein weißer 64-px-Abspielknopf,
  unten Titel Bricolage 22 extrabold weiß und eine Zeile in 14 px. Die ganze
  Kachel ist EIN Knopf („Video ansehen: Mein Viertel, 18 Sekunden"). Ab 768 px
  KARTEN-Breite (`@3xl`) nebeneinander im Raster, darunter ein Karussell mit
  Einrasten bis an den Kartenrand (78 %, max. 300 px; die nächste schaut
  herein), Punkte darunter, mit Maus die Blätter-Pfeile daneben (§ 6).
  Kleinere Neuerungen (`aside`) sind keine Kachel, sondern eine Zeile
  „**Außerdem:** … Ansehen →" auf primary/6. Die Karte bewegt sich nicht von
  selbst: Standbilder; was läuft, läuft im Spieler.
- **Story-Spieler** (`components/neuigkeiten-spieler.tsx`; App
  `ReleaseStoryPlayer.swift`): Vollbild, **immer dunkel** — die Kinofläche ist
  die dunkle Seitenfarbe hsl(213 50% 7%), deckend. Das ist keine dunkle Karte
  auf heller Seite (die lehnt Tim ab), sondern ein Videoplayer, der die Seite
  ersetzt; halb durchsichtig schimmerte die Startseite als graue Schrift neben
  dem Clip durch. Oben je Clip ein 4-px-Balken, der **mit der Videozeit**
  läuft (nur `transform`), darunter „2 von 3 · Mein Viertel", Ton-Knopf und ×. Der Clip
  so groß, wie Kopf und Fuß es lassen (Radius 16), Wiedergabe-Knopf unten
  links, steht er, ein großer Abspielknopf in der Mitte. Fuß: Titel Bricolage
  19/22, der ganze `text` in Weiß 86 %, dann „‹ Zurück" · **„<Feature>
  ausprobieren →" in der Kachelfarbe** · „Weiter ›" (auf dem letzten
  „Fertig"); schmal steht der Feature-Knopf allein in der ersten Zeile.
  **Zwischen zwei Clips steht eine Tafel** über dem abgedunkelten letzten
  Bild (Nachtblau 86 %, Unschärfe): „DAS WAR" + Titel (Bricolage 19/22),
  darunter „<Feature> ausprobieren →" in der Kachelfarbe, „ALS NÄCHSTES ·
  <Titel> ›" mit einem hellen Balken, der in acht Sekunden durchläuft, und
  leise „↻ Nochmal ansehen". Der Fokus steht auf „Als Nächstes"; Zeiger oder
  Fokus auf den anderen beiden Knöpfen halten den Balken an. **In der App
  fehlt die Tafel noch** — `ReleaseStoryPlayer.reachedEnd()` schaltet
  direkt weiter; nachziehen, wenn die App das nächste Mal angefasst wird.
  **Ton** (seit 4.0.0, `scripts/clip_sound.py`): leise Musik, deutlich darüber
  Geräusche genau auf Klick, Tastendruck, Seitenwechsel und Lupe. Er läuft
  sofort, weil ein Klick den Clip gestartet hat; der Knopf neben × (Taste `m`)
  stellt ihn ab, das Gerät merkt sich das. Lässt der Browser keinen Ton zu,
  läuft der Clip stumm und der Knopf zeigt es. In der App gilt der
  Stummschalter, und wer gerade Musik hört, bekommt den Clip stumm. Nichts
  Wichtiges steckt nur im Ton: Was passiert, sagen die Untertitel.
  Bedienung: ein echter Dialog (Fokusfalle, `Esc`, Fokus zurück auf die
  Kachel), `←`/`→`, Leertaste, `m`; am Telefon Tipp links/rechts (je 30 %) blättert,
  Mitte hält an, seitwärts wischen blättert, **nach unten wischen schließt**.
  Ein Kachel-Clip gilt als angesehen, sobald er aufgeschlagen ist (Haken je
  Gerät); sind alle angesehen, setzt die Karte die Marke am Konto, bleibt aber
  bis zum nächsten Laden stehen.
- **Composer**: h 48–52, Radius 16, Funken-Icon (Signal-Orange) links, Senden
  36–38 ⌀ primary (disabled: primary/35); ein Verarbeitungshinweis verwendet
  die Leserolle `hinweis`.
- **Composer als Andock-Panel (`tab`)**: Auf breiten Touch-Geräten ist der
  fixierte Balken kein durchgehender Riegel mehr. Er wird durchsichtig und
  klick-durchlässig; sichtbar ist nur ein Panel genau auf der Lesespalte —
  oben gerundet (Radius 16), Rahmen, `bg-card/[0.96]` mit Unschärfe, weicher
  Schatten nach oben, unten bündig auf der Tab-Leiste. Zwei Regeln dahinter:
  Was hinter dem Eingabefeld durchscrollt, muss **gedeckt** sein (rein
  durchsichtig scheitert daran, `/90` ließ im Hellmodus die Karten-Attribution
  durchschimmern), und die Belege-Spalte daneben darf der Balken nicht
  anschneiden (Tims iPad-Befund 16.08.: „der ganze Bereich wird von dieser
  Fläche verdeckt"). Die Andockkante ist `TABLEISTE_HOEHE` aus
  `components/nav.tsx` — nie eine eigene Zahl.
- **Lotti-Knopf und Lotti-Fenster**: Der Knopf schwebt unten rechts auf jeder
  angemeldeten Seite — **in der iOS-App nicht in „Frag den Rat“** (Tim,
  04.12.2026): Dort stand er zwischen Eingabefeld und Tab-Leiste über dem
  Gespräch und störte auf der einen Seite, die selbst schon das Fragen ist
  (`LottiPlacement.showsButton`; ohne Knopf klopft Lotti dort auch nicht an).
  56 px rund, darin der **Kopf der 3D-Lotti**
  (`public/lotti/kopf.png`, aus der Ruhe-Pose geschnitten) auf Hafenblau,
  `shadow-lifted`, `z-[45]`. Das Bild ist größer als der Kreis und wird von ihm
  beschnitten wie ein Porträt; die runde Fläche kommt aus dem CSS und nicht
  aus dem Bild, damit sie im Dunkelmodus den dortigen Primärton nimmt. Er liegt
  über Tab-Leiste und Andock-Composer, deren Höhen als Variablen
  (`--rl-unten`, `--rl-composer`) in seiner Position stehen, nie als eigene
  Zahl. Offen wird er zum Schließen-Kreuz. **Design 9a③ steht dem nicht
  entgegen:** Es hat den *Navigations*-FAB aus der Tab-Leiste genommen; ein
  Chat-Knopf ist keine Navigation, sondern die Bauform, die man von
  Hilfe-Seiten kennt (Tim, 21.09.2026). Das Küken hält die rechte Ecke frei.
  **Beim Lesen macht Lotti Platz** (Tim, 26.12.2026; nur mit Tab-Leiste, am
  Rechner steht sie still): Beim Runterscrollen rückt sie als 38-px-Kreis zu
  drei Vierteln um den rechten Rand, 44 px bleiben zu treffen; beim
  Hochscrollen und am Seitenanfang ist sie wieder 56 px groß (`duration-weg`,
  nur `transform`). Sie verschwindet nie. Groß bleibt sie mit offenem Fenster,
  unter dem Anstupser und mit Tastatur-Fokus. **Auf den letzten 120 px einer
  Seite bleibt sie auch beim Hochscrollen klein** und der Pfeil weg: Dort zieht
  die letzte Zeile (Blätterleiste, Quellen) unter beiden durch, und wer ein
  Stück zurückzieht, liest nur den letzten Eintrag nach. `BackToTop` (40 px, 44 zu
  treffen) steht am Handy links neben ihr statt darüber und kommt erst beim
  Hochscrollen oder am Seitenende; am Rechner steht er über ihr und rückt nur
  am Seitenende daneben. Beide lesen dieselbe Scrollrichtung
  (`lib/scroll-phase.ts`), der Abstand steht in `--rl-lotti-x`/`-y`.
  **Jede Seite endet mit Platz für beide** (`lib/page-end.ts`, in der
  App-Hülle): Zwischen dem letzten Element und der Tab-Leiste bleiben 76 px, am
  Rechner 88 px bis zum Fensterrand. Eine Seite legt dafür nichts Eigenes an.
  Eine eigene Leiste am unteren Rand meldet ihre Höhe mit `useDockedBar`
  (`lib/docked-bar.ts`), dann steht Lotti darüber statt auf ihren Knöpfen. Eine
  **klebende** Leiste (`sticky`) steht neben Lotti: Sie klebt 12 px über der
  Tab-Leiste (`--rl-unten`, nie eine eigene Zahl) und ist so breit gedeckelt,
  dass sie vor Lottis Ecke endet (Quiz-Start: 656 px).
  **Unter dem Zeiger schaut Lotti auf**: Der Knopf hebt sich 2 px, der
  Schatten öffnet sich (`shadow-knopf-hover`), und der Kopf darin richtet sich
  auf — aus seinen +3 px auf 0, 6° geneigt, 5 % größer; `duration-fluss`,
  `ease-out-strong`. Nur unter `maus:` (Touch lässt den Hover kleben) und die
  Bewegung nur unter `motion-safe:` — Farbe und Schatten bleiben auch bei
  reduzierter Bewegung, sonst wäre der Knopf dort gar nicht mehr als
  anklickbar erkennbar. Der Fokus-Ring bleibt der lauteste Zustand; er sitzt
  in `--tw-ring-shadow` und wird vom Hover-Schatten nicht verdrängt.
  Das Fenster sitzt über dem Knopf (Schreibtisch 384 px × max 40 rem, **nicht
  modal**, kein Scrim — die Seite bleibt lesbar und bedienbar; Handy: die
  Fläche zwischen Kopfleiste und Knopf). Anatomie von oben: Kopfzeile (Lotti
  32 px mit Regung nach Zustand · „Lotti" Bricolage 16/700 · Neu anfangen) →
  **Kontext-Pille** in Leserolle `meta` („Du bist auf: … · markiert: …") →
  Verlauf (Frage als Bubble rechts, bg primary/7 + Rahmen /18; Antwort links
  in 13,5 px mit Lotti 24 px daneben; **Tipp-Anzeige** = drei 8-px-Punkte in
  Signal-Orange, die sich mit 160 ms Versatz um 3,5 px heben und senken
  (`lotti-tippt`, 1,1 s, `ease-in-out`), **daneben der Schritt** in
  `text-hinweis`/Muted — „Lotti liest die Seite …", dann „Lotti schreibt …";
  auf dem Ratsweg die drei Schritte der KI-Frage. Die Texte stehen in
  `lib/qa-schritte.ts`, die Schritte selbst meldet der Server als SSE-Rahmen
  `step`. Bis 22.09.2026 waren es 6-px-Punkte mit `animate-pulse` und kein
  Text — „man sieht fast nicht, dass da was lädt" (Tim). Bei reduzierter
  Bewegung blinkt nur die Deckkraft. `role="status"`) → **höchstens ein
  Chip** unter der letzten Antwort → Turn-Fußzeile (Daumen, Textlink) →
  Composer (s. u.).
  **Was unter einer Antwort steht — und was nicht.** Seit 22.09.2026 ist das
  eine Entscheidung über die SUMME, nicht je Element: **ein** Chip mit dem
  nächsten Schritt (Wegweiser › Baustein, `anschlussfragen`), darunter die
  zwei Daumen und — nur unter einer Antwort, die nicht schon aus dem Archiv
  kam — der stille Textlink „Im Ratsarchiv nachsehen". Alles gehört der
  **letzten** Runde auf dieser Seite; ältere tragen nichts.
  **Einen Fachwort-Chip gibt es nicht.** „Was heißt Aufwendung?" stand unter
  einer Antwort, in der „Aufwendungen" zwei Zeilen höher schon unterstrichen
  war und sich dort aufklappen ließ — zwei Wege zu derselben geprüften
  Erklärung. Der Weg AM WORT gewinnt: Er beantwortet die Frage da, wo sie
  entsteht.
  **Unter einer Antwort aus dem Archiv steht gar kein Chip** — sie kommt aus
  9.000 Beschlüssen, ein Kasten DIESER Seite daneben wäre ein Themenwechsel —
  und **ihre Belege sind nur die zitierten** (mindestens einer); der Rest
  bleibt hinter „Alle N Quellen". Drei Zeilen, von denen zwei zur Frage fremd
  wirken, sind dieselbe Sorte Rauschen wie drei Chips.
  **Ein Chip entsteht nur aus einem Namen, der als Handlung trägt**
  (`chipTauglich`): kein Apostroph, kein Doppelpunkt, höchstens vier Wörter.
  „Lotti erklärt's einfach erklären" ist der Fall, gegen den die Regel
  gebaut ist — lieber kein Chip als ein alberner.
  Chip-Namen sind Handlungen („Anzeigetafel erklären", „Weiter zu: Woher
  kommt das Geld?"), keine Etiketten. Die **Grund-Chips** stehen nur im
  leeren Fenster; danach trägt der Composer-Platzhalter die Aufforderung.
  Den Erklär-Modus („Etwas auf der Seite zeigen", Icon am Composer) und den
  Chip „Markiertes erklären" gibt es seit 23.09.2026 nicht mehr — beides tut
  der **Markier-Knopf** an der Auswahl selbst (s. u.). **Seit 22.09.2026
  (PR 25) stehen an oberster Stelle zwei kuratierte Startfragen der Seite**
  (`kern/knowledge.py::PageKnowledge.starters`, z. B. auf der Schulden-Seite
  „Wie viel Schulden hat Oldenburg pro Kopf?") — wer nicht weiß, was er
  fragen kann, fragt nichts, und zwei gute Fragen sagen das vor. „Was sehe
  ich hier?" bleibt darunter als dritter, kleinerer Chip im Sekundärstil
  (Rahmen `border-border`, blasser Text, kein gefüllter Primary-Ton): immer
  noch die richtige Antwort, nur nicht mehr die lauteste.
  **Und was es NICHT mehr gibt: den Knopf „Den Rat fragen".** Er stand
  gefüllt unter jeder Runde, die ins Archiv weiterreichte. Tims Bild vom
  Bereichs-Steckbrief zeigte ihn zusammen mit zwei weiteren Chips, zwei
  Daumen und zwei Grund-Chips — sieben Bedienelemente für eine Antwort, jedes
  einzeln begründet („Es ist für den User sehr überfordernd"). Und er
  verlangte eine Entscheidung, die niemand treffen kann: „Ich dachte, ich
  frage gerade die Informationen aus dem Rat." Gehört eine Frage ins Archiv,
  geht Lotti seither **von selbst** dorthin — sichtbar (Schritt-Text „Das
  steht nicht auf der Seite — ich sehe im Ratsarchiv nach"), als eine Runde,
  mit Belegen.
  **Darunter nichts mehr.** Bis 22.09.2026 stand dort eine feste Fußzeile
  („Erklärt aus Glossar, Seite und Haushaltsdaten. Keine Rechtsberatung, keine
  Bewertung."); sie ist ersatzlos weg — zwei Zeilen plus Trennlinie kosteten
  dauerhaft gut 30 px Verlaufshöhe für einen Satz, den man einmal liest (Tim,
  22.09.2026). Der **rechtliche** Hinweis hing nie daran: Dass Frage und
  Auszüge extern verarbeitet werden, sagt die Einwilligungs-Karte (einmal,
  vor der ersten Frage, auch in diesem Fenster), dauerhaft nachlesbar die
  Konto-Karte „Gespräche" und die Datenschutzseite. Dass Lotti nicht bewertet
  und nicht berät, setzt der Prompt durch, nicht das Kleingedruckte.
  **Zäsur im Verlauf**: Weil der Verlauf den Seitenwechsel überlebt, steht vor
  der ersten Runde einer neuen Seite eine stille Zwischenzeile „Jetzt auf:
  Schulden" — mono 10 px, Versalien, `tracking-[0.1em]`, Muted, zentriert
  unter einer `border`-dünnen Linie; dieselbe Bauform wie die Kontextzeile an
  einer Frage. Die Linie steht OBEN, nicht links und rechts daneben: Ein
  Beschlusstitel füllt die 384 px allein. Sie ordnet ein, sie ruft nicht:
  keine Farbe, kein Abzeichen, kein Datum; der Name wird bei 60 Zeichen
  gekappt.
  **Fachwörter klappen hier auf, statt zu überlagern.** Ein erklärter Begriff
  (`glossary-text.tsx`) zeigt seine Erklärung sonst als Popover am Wort,
  `absolute left-0 top-full`, bis zu 17 rem breit. Das ist die Form für breite
  Flächen — Haushalts-Seiten, Ratsgespräch. **In Lottis Fenster nicht**: 384 px
  mit `overflow-hidden` schneiden jede Ebene ab, die rechts übersteht, und ein
  Begriff am rechten Rand ist dort halb zu lesen (Tim, 22.09.2026,
  „Wirtschaftsplan"). Ein nach links ausgerichteter Popover löst das nicht —
  beschnitten wird am Fenster, nicht am Wort. Deshalb: `GlossarAufklappBereich`
  um die Antwort, und ein Tipp/Klick (am Zeigergerät auch der Hover nach
  220 ms) klappt **unter dem Absatz** einen stillen Block auf — Radius 8,
  `bg-muted/40`, Rahmen `border`, Begriff fett in Foreground, Erklärung in
  12 px Muted; dieselbe Typo wie im Popover. Höchstens **einer je Antwort**:
  ein zweites Wort ersetzt das erste. Esc schließt ihn (und nur ihn, nicht
  gleich das Fenster), `aria-expanded` sagt, woran man ist. Faustregel: unter
  ~28 rem Textbreite klappt es auf, darüber überlagert es.
  **Auf Leseseiten (Punkt-, Beschluss- und Sitzungsseite) steht dieselbe Aufklapp-Form** — je Absatz
  ein Bereich, damit die Erklärung direkt unter dem Satz erscheint, in 14 px
  statt 12 (neben 17-px-Lesetext wäre 12 eine Fußnote). Welche Wörter, sagt
  der Server (`council/seitenbegriffe.py`): je Begriff nur die **erste
  Nennung der Seite**, keine Alltagswörter („Ausschuss" stünde auf drei von
  vier Seiten), keine mehrdeutigen, kein Kompositum. Die Seite erkennt selbst
  nichts.
  **In einer Liste von Karten (Sitzungsseite) klappt nur der Klick auf**
  (`nurKlick`), nicht das Überfahren: Die Karte wüchse unter dem Zeiger und
  schöbe alle folgenden weiter, während man die Liste nur überfliegt. Dort
  höchstens zwei Wörter je Karte und zwölf je Seite. Wort und Erklärung liegen
  über der gestreckten Link-Fläche der Karte (`relative z-[1]`) — ein Tipp auf
  die Erklärung navigiert nicht weg.
  Stammt die Erklärung nicht aus dem geprüften Glossar, sondern aus der
  Vorlage (ein Modell schlägt vor, ein zweites prüft), trägt der Begriff im
  aufgeklappten Block den **KI-Stern** — am Wort im Text nicht: Dort sieht
  jedes erklärte Wort gleich aus.
  **„Aus der Vorlage“ auf der Beschluss-Seite**
  (`components/session/aus-der-vorlage.tsx`): zwei Karten in den Stufen von
  „Aus den Unterlagen“ — Kartentitel, Mono-Kicker je Abschnitt, Inhalt in der
  Leserolle. Vorher standen beide als Fließtext unter 14-px-Zeilen; der Inhalt
  war größer gesetzt als seine Überschriften (Tim, 14.11.2026).
  *Vorschlag und Beschluss* nur, wo der Rat abgewichen ist: ein Umschalter
  (`Segmented`) zwischen **Änderungen** (Wortdiff, Vorgabe), **Vorschlag** und
  **Beschluss**; die Legende zeigt die beiden Auszeichnungen an sich selbst,
  statt sie zu beschreiben. Der Diff kommt geglättet vom Server: Ein
  umformulierter Satz steht durchgestrichen neben dem neuen, nicht als
  Wort-Konfetti.
  *So stand es in der Vorlage* ist eine **aufklappbare Gliederung**: die ersten
  zwei Abschnitte offen, die übrigen als Zeile mit ihrer Zahl („5 Angaben“).
  Zugeklapptes bleibt im Druck (`hidden print:block`).
  **Zweite Stufe im Dossier** (auch auf der Punkt-Seite): Die Art einer Aussage
  steht EINMAL als Zwischenzeile in Meta, halbfett — „Nicht Teil des
  Beschlusses“, „Deckung“, „Termine“, „Noch offen“ —, nicht vor jedem Satz.
  Termine sind eine zweispaltige Reihe (Datum in Tabellenziffern · was), alles
  andere eine Liste mit stillen Punkten.
  **„Frag den Rat“ am Punkt und am Beschluss** (`FragTafel`, 23.12.2026): eine
  getönte Fläche (`.hh-seitenbuehne`, Radius 16 wie die Karten daneben) statt
  einer weißen Karte unter vielen, Titel in Bricolage 18, darunter in Meta,
  wonach man fragt. Die Tönung hebt sie hervor, nicht die Schriftgröße. Das
  weiße Feld kommt zuerst (52 px, Rahmen primary/40, der Knopf darin immer in
  voller Farbe), die Vorschläge danach: am Handy eine Reihe, die zur Seite
  rollt, in der Spalte Zeilen in primary ohne Linien, der Pfeil nur unter dem
  Zeiger. Am
  Handy steht die Fläche direkt unter dem Titel, der übrige Inhalt der Spalte
  bleibt unten. Neben dem Inhalt läuft die Spalte beim Lesen mit. Das Gespräch
  steht weiß zwischen Titel und Feld und rollt in sich, so bleibt das Feld im
  Bild.
  Auf Beschluss und Punkt ist sie am Handy eine Zeile von 44 px
  („Frag den Rat dazu …“), die beim Antippen aufgeht; Vorschläge erst dann.
  **Beschluss und Punkt: ein Kopf, dann Reiter** (12/2026,
  `components/council-detail/`): Beide Seiten haben denselben Kopf und
  dieselben Reiter. Ziel am Handy: Die Reiter beginnen rund 200 px unter der
  Kopfleiste, bei langem Titel 250.
  *Zeile 1* (44 px): Pfeil, Gremium über „Tag · Ö Nummer“ (beide führen zur
  Sitzung), rechts „Bescheid“ als Pille, Merken und Teilen als Zeichen. Kein
  Knopf zum Drucken.
  *Titel:* 24 px bis 60 Zeichen, 20 bis 120, darüber 18 und auf drei Zeilen
  gekürzt („mehr“); neben der Seitenspalte 32, bei sehr langen 24 und 22.
  *Antragsteller* als Zeile mit Farbpunkt, *Ergebnis* auf einer Zeile: Punkt,
  Wort, Zahlen („Angenommen · 18 Gegenstimmen · 2 Enthaltungen“). Immer Text,
  nie ein Balken. „Mehrheitlich“ steht nur ohne Zahlen; Vorläufiges heißt
  vorläufig. Berät ein Ausschuss nur vor, endet die Zeile mit „Empfehlung an
  den Rat“: Ohne das liest sich „Angenommen“ wie entschieden.
  *Reiter:* Überblick · Vorlage · (Argumente · Fraktionen am Punkt) · Verlauf ·
  Unterlagen · Meine Notiz. Einer ohne Inhalt fehlt. Ab zwei Spalten steht vor
  jedem ein Zeichen (15 px, `TAB_ICONS`), am Handy nicht: Dort schöbe es einen
  Reiter aus dem Bild. Die Leiste klebt unter der
  Kopfleiste. Alle Inhalte bleiben im Dokument (`ReiterTafel` mit `bleibt`), und
  jedes `#ziel` öffnet den Reiter, in dem es liegt.
  *Daneben* „Auf einen Blick“ (`facts.tsx`): Kosten, Vorlage, Klima, Weg durch
  die Gremien. Eine Angabe steht einmal, im Kopf oder hier; was fehlt, fehlt
  („kein Betrag genannt“ ist keine Zeile). Der Schalter für den Vorgang steht
  nur hinter „Bescheid“ im Kopf. Eine Spalte unter 56 rem (gemessen an der
  Seite, nicht am Fenster), darüber zwei: rechts die Frage, darunter die
  Eckdaten. Kopf und Reiter gehen über beide; die rechte Spalte beginnt auf der
  Höhe der ersten Karte („Das Wichtigste in Kürze“), nie neben dem Titel: Dort
  wirkte sie wie ein Teil des Kopfs (Tim, 28.12.2026). Nie drei („überladen“, Tim 28.12.2026); auf breiten Schirmen bleibt
  die Seite bei 1360 px und steht in der Mitte.
  *Überblick am Beschluss:* eine Karte, oben „Das Wichtigste in Kürze“, unter
  der Haarlinie „Amtlicher Wortlaut“, beide mit derselben Überschrift und
  `text-lese`. Kartentitel sind auf der ganzen Seite Bricolage 16. „Wichtig ·
  86/100“ ist eine Pille, eine geringe Wichtigkeit nur eine graue Zeile.
  *Weiter und Zurück* sind zwei gleiche weiße Karten; gefüllt ist auf der Seite
  nur der Knopf im Fragefeld.
  **„Im Haushalt“ auf der Punkt-Seite** (`components/session/im-haushalt.tsx`):
  eine Karte in den Stufen von „Aus den Unterlagen“ — Kartentitel, je Reihe
  ein Mono-Kicker, darunter in Meta, WAS die Reihe ist (Plan des jeweiligen
  Jahres · tatsächlich eingenommen · gilt ab dem genannten Jahr). Plan, Ist
  und Sätze stehen nie in einer Tabelle. Die Zahlen in der `ZahlenTabelle`
  des Ressorts mit `schlicht` (ein Stand trägt keine Vorzeichen-Farbe),
  höchstens drei Jahre und drei Reihen. Ein Weg in den Haushalts-Bereich je
  Karte, und nur für Konten mit dem Recht dazu.
  **Anschlussfragen**: In derselben Chip-Reihe stehen unter der LETZTEN
  Antwort höchstens **zwei** weiterführende Angebote — „Erklär mir: <der
  nächste Baustein der Seite, der noch nicht erklärt wurde>" und „Was heißt
  <Fachwort aus der Antwort>?", in diesem Vorrang und nie zweimal dasselbe.
  Reicht die Antwort ins Archiv weiter, ist das gefüllte „Den Rat fragen"
  selbst der erste der beiden, und es bleibt genau ein Chip daneben. Der
  Baustein-Name wird bei 38 Zeichen und am ersten `·` gekappt — ein
  zweizeiliger Chip ist keiner. Die Vorschläge entstehen im Browser aus
  Ankern und Glossar, **nicht aus einem zweiten Modellaufruf**; unter einer
  Fehler-Runde und unter der „Zeig mir"-Runde steht keiner.
  Kein Emoji, kein KI-Vokabular — in der Oberfläche heißt sie nur „Lotti".
  **Kein Zähler und kein Abzeichen am geschlossenen Knopf.**
- **Markier-Knopf „Lotti fragen"** (`components/assistentin/markier-knopf.tsx`,
  seit 23.09.2026): Wer auf der Seite Text markiert, bekommt direkt unter dem
  Ende der Auswahl eine Pille — `bg-card`, Rahmen primary/30, Text primary
  13/500, `shadow-lifted`, links der Lotti-Kopf 28 px auf Hafenblau; Höhe
  36 px an der Maus, 44 px am Touchgerät. Waagrecht mittig unter dem
  Auswahl-Ende, im Fenster gehalten, **nie über dem Text**: Passt sie unten
  nicht, steht sie über dem Anfang. Am Touchgerät 34 px Abstand, denn direkt
  unter dem Ende sitzt der Anfasser des Systems, und ÜBER der Auswahl sein
  Menü. Erscheint nach 250 ms Ruhe (`duration-fluss`, `ease-out-strong`,
  ohne Bewegung bei reduzierter Bewegung), verschwindet sofort mit der
  Auswahl, mit `Esc` (nur sie, nicht auch das Fenster), mit einem Klick
  daneben und wenn die Auswahl aus dem Bild gescrollt ist. Die erste
  Tabulatortaste nach dem Markieren führt zu ihr. Ein Klick öffnet das
  Fenster und fragt sofort „Was bedeutet das?"; im Verlauf steht die Frage
  mit Zitat („„391,5 Mio. €“ — Was bedeutet das?"); mitgeschickt wird die
  ganze ZEILE mit dem markierten Teil zwischen »…« — nur sie sagt, welche
  von zwei gleichen Zahlen gemeint ist. Nicht in Lottis Fenster,
  nicht in Eingabefeldern, nicht unter zwei Zeichen, nicht bei
  ausgeblendetem Lotti-Knopf. **Warum statt der „?"-Abzeichen des
  Erklär-Modus** (Tim, 23.09.2026: „keiner versteht, wie das funktioniert,
  selbst bei mir hat es gedauert"): Ein Modus muss man erst kennen, Markieren
  kann jede*r — der Knopf antwortet auf eine Handlung, statt eine zu
  verlangen. Die `data-erklaer`-Anker bleiben: Liegt die Markierung in einem
  Baustein, geht dessen Text als Kontext mit — ohne Anker nur die
  Markierung, kein geratener Ausschnitt.
- **Anstupser**: eine Sprechblase über dem Lotti-Knopf, max 16 rem, `bg-card`,
  Rahmen, Radius 16, `shadow-lifted`; Lotti 32 px mit `hebt-hand`, der Satz in
  `text-hinweis` („Hast du eine Frage zu dem, was du siehst?"), darunter
  **Ja, frag Lotti** (primary, gefüllt) und oben rechts ein **×**.
  `role="status"` — sie meldet sich, ohne den Fokus zu nehmen. Sie verschwindet
  nach 15 s oder nach 300 px Scrollen von selbst, und **das zählt nicht als
  Ablehnung**: Wer nicht hinsieht, hat nicht Nein gesagt. Kein Ton, keine
  Vibration, kein Zähler am Knopf. **Ihre Grenzen stehen im Code, nicht im
  Ermessen** (`lib/anstupser.ts`): nur auf Leseseiten, nach 45 s sichtbarer
  Lesezeit, nicht in den ersten zwei Seitenaufrufen einer Sitzung, höchstens
  einmal am Tag und dreimal in 30 Tagen, nach zwei × 60 Tage Pause, nach einem
  Ja 14 Tage.
- **Turn-Fußzeile**: KI-Hinweis 14 px + stille Icon-Aktionen 15 px
  (Teilen, Drucken, Vorlesen, 👍/👎) — keine gerahmten Buttons.
- **Schritt-Zeichen (Haushalt)**: Jeder Schritt des Haushalts-Wegs trägt ein
  festes Lucide-Zeichen, definiert EINMAL am Schritt selbst
  (`components/haushalt/wegweiser.tsx`, Feld `zeichen`) und an zwei Stellen
  gezeigt: klein (14 px, muted) in der Wegweiser-Zeile und 15 px im
  „Weiter"-Link am Fuß. Die 64-px-Zeichen-Kachel im Seitenkopf gab es nur vom
  24. bis 26.08.2026 — sie wiederholte das Zeichen groß und sagte sonst
  nichts („hässlich", Tim); an ihrer Stelle steht der Schritt-Pfad (s. u.).
  Kein erfundenes Zeichen: Seiten ohne Schritt (Steckbriefe) bekommen keins.
- **Schritt-Pfad (Haushalt, H5-09)**: oben rechts im Kopf jeder Schritt-Seite
  (`schritt-pfad.tsx`). Zwölf Punkte in den vier Etappen-Gruppen des
  Wegweisers (Gruppen-Lücke 7 px, Punkt-Lücke 3 px): besuchte Seiten gefüllt
  (Lesestand aus `lib/haushalt-fortschritt.ts`, gefüllt = aufgerufen), die
  aktuelle als 8-px-Ring mit Halo (primary/14), offene als Border-Punkt.
  Darunter mono 9 px „SCHRITT N VON 12 · ETAPPE". Der Pfad ist ein Link zum
  Wegweiser (`/haushalt#wegweiser`), verschwindet unter 640 px ersatzlos und
  rendert auf Steckbriefen nichts.
  **Mit `haushalt-kompakt` ist er ein Bedienelement** (`step-nav.tsx`):
  „Schritt 3 von 12“ öffnet alle Schritte, die blaue Fläche rechts führt zum
  nächsten; am letzten Schritt fehlt sie. Am Handy eine eigene Zeile ÜBER der
  Überschrift, die Liste klappt im Fluss auf und schiebt die Seite; ab 640 px
  neben der Überschrift, die Liste liegt nicht-modal darunter (zwei Spalten,
  schließt mit Escape, Klick daneben oder Verlassen per Tab). Die Punkte
  bleiben ab 1024 px und sind dort nur noch Anzeige.
- **Kapitel-Kacheln (Haushalt, `overview-ways.tsx`)**: sechs Ziele direkt
  unter der Tafel. Am Handy 3 × 2, das Zeichen über dem Wort, ohne Unterzeile;
  ab 896 px eine Reihe aus sechs mit Unterzeile. Es sind Fragen, keine
  Schritte: Die vollständige Reihenfolge steht hinter „Alle 12 Schritte“
  darunter. Höchstens sechs — eine siebte Kachel macht aus dem Einstieg ein
  Menü.
- **Suche vor Erklärung (`task-search.tsx`)**: Eine Seite, auf der man etwas
  Bestimmtes sucht, beginnt mit dem Suchfeld in der Tafel-Fläche, dann Filter,
  Zahl der Treffer, Liste. Was erklärt, steht am Handy darunter, ab 1024 px
  Inhaltsbreite als ruhiger Text ohne Karte daneben (320 px) — neben einer
  kurzen Trefferliste bliebe sonst ein leerer Rahmen. Die Liste zeigt zehn
  Zeilen, der Rest klappt auf und steht schon im HTML. Passt ein Treffer nicht
  sichtbar zum Wort, trägt seine Zeile die Fundstelle mit dem Wort in halbfett;
  heißt die Sache im Plan anders, steht das als ein Satz über der Liste. Die
  Balken vergleichen, was in der Liste steht; bei einem einzigen Treffer gibt
  es keinen.
- **Seitenbühne (Haushalt, H5-02/H5-09)**: der Kopf-Blickfang jeder
  Schritt-Seite (`components/haushalt/seitenbuehne.tsx`, Fläche
  `.hh-seitenbuehne` in `app/globals.css`) — die dritte benannte Fläche neben
  Tonfläche und Anzeigetafel, eine Stufe leiser als die Tafel, die exklusiv
  der Übersicht bleibt (Hierarchie Bereich → Seite). Anatomie: Mono-Kicker →
  EINE gemessene Zahl (27/32 px Bricolage, tabular) im bestehenden
  gerechneten Satz der Seite → eine Zeile Einordnung; rechts (224 px, unter
  ~512 px Container gestapelt) das **Minibild**: die verkleinerte Hauptform
  der Seite (Waffel, Treppe, Städte-Leiter …, Töne `--sb-voll/-mittel/-blass`,
  Lücken gestrichelt `--sb-strich`), als Link zum Original-Abschnitt. Die
  Zahl zählt beim ersten Sichtkontakt (600 ms, ease-out³, einmal je
  Seitenaufruf; Sequenzen nur, wo die Reihenfolge die Aussage trägt —
  Schulden-Staffel); bei `prefers-reduced-motion` steht sofort der Endwert.
  Keine Bewertung, keine erfundene Zahl: Ohne Datengrundlage entfällt die
  Bühne. Ausnahmen: das Labor (Werkzeug, keine Lektüre) und der
  Bereichs-Steckbrief (trägt seit 24.08. die Anzeigetafel).

- **Personen-Übersicht** (`/council?tab=analysis&sub=personen`,
  `components/roster/`, seit 12/2026). Der Rat als Namensschilder, wie sie im
  Ratssaal auf den Tischen stehen: Karte mit Fuß, Punkt in Parteifarbe,
  Nachname.
  - **Es sind immer dieselben 52 Schilder.** Jede Frage (seit wann, wo gewählt,
    welcher Ausschuss, wer redet worüber) ist eine neue Ordnung; die Schilder
    gleiten an ihren Platz (`useFlip`, Bühnentakt). Nie jemanden ausblenden:
    Wer nicht dazugehört, steht unter „Übrige“ flach mit gestrichelter Kontur
    oder, bei den Ausschüssen, als Punkt an den anderen Tischen.
  - **Keine Rangfolge von Menschen**: keine Zahl der Wortbeiträge, keine
    Anwesenheit.
  - **Karte am Schild**: Die Maus sieht sie beim Zeigen und geht mit dem Klick
    zur Seite, der Finger öffnet sie zuerst und findet den Weg darin. Sie
    wächst aus ihrem Schild (`gb-heraus`, `transform-origin` am Schild) und
    fliegt nie über die Seite, auch nicht vom Nachbarn herüber.
  - **Thema: je Partei ein Feld**, alle gleich groß und in der Reihenfolge von
    „Fraktion“. Darin stehen alle, die gesprochen haben; das Zitat darunter
    gehört dem gehobenen Schild und wechselt beim Zeigen oder Tippen an Ort und
    Stelle. Nie eine Auswahl mit „mehr anzeigen“: Wer dahinter steht, zählt
    weniger.
  - **Ausschuss und Wahlbereich: ein Bild zum Zeigen statt einer Auswahlreihe**
    (`tables.tsx`, `area-map.tsx`). Alle Ausschüsse stehen als runde Tische
    nebeneinander: das Gremienbild in der Mitte, ein Punkt je Ratsmitglied
    außen herum, nach Partei geordnet, Vorsitz mit Ring, beratend hohl. Die
    Karte zeigt die Gewählten als Punkte in ihrem Wahlbereich, in Reihen, denn
    wo jemand wohnt, sagt sie nicht. Parteifarben bleiben Punkte, die Flächen
    der Karte sind neutral oder in `primary` getönt.
  - **Schild und Punkt sind dieselbe Person** (`dots.tsx`): Wer auf eines von
    beiden zeigt, sieht alle Plätze dieser Person, der Rest tritt zurück.
    Dasselbe tut ein Zeigen auf eine Partei in der Legende. Am Punkt steht nur
    der Name; eine große Karte würde die übrigen Punkte verdecken.
  - **Der Tisch bleibt unter dem Finger.** Ab `@4xl` stehen die Schilder rechts
    neben dem Bild, darunter klappen sie unter der angetippten Reihe auf.
    Schließt sich dabei weiter oben eine, rückt der Rollstand nach.
  - **Zitate** aus Protokollen sind kursiv und ohne Anführungszeichen, sie sind
    Zusammenfassungen. Wer damals für jemand anderen saß, trägt „damals CDU“.
- **Personen-Seite** (`/council/person`, `components/person/`, seit 12/2026).
  Oft der erste Eindruck von Ratslotse: Wer einen Namen sucht, landet hier.
  - **Bühne** auf `.hh-tafel`: Name, Liste, ein bis zwei Sätze. Rechts der Sitz
    im Halbkreis: die eigene Liste in Parteifarbe, der eigene Platz mit Ring,
    alle anderen grau. Ohne Sitz stehen dort zwei Zahlen (Ratssitzungen,
    Wortbeiträge). Keine Initialen-Kreise, keine Fotos.
  - **Zeitleiste statt drei Listen**: je Gremium eine Zeile, eine gemeinsame
    Achse, Schnitt bei jeder Wahlperiode. Laufendes voll, Beendetes gemischt
    (`color-mix` mit der Kartenfarbe, nicht durchscheinend), Vorsitz in Signal.
    Wer ganz ausgeschieden ist, bekommt volle Balken; es gibt nichts zu
    unterscheiden. Im ersten Jahr im Rat stehen Kacheln mit Gremienbild, elf
    gleich kurze Balken sagen nichts.
  - **Eigene Worte** der Person stehen im gestrichelten Rahmen (nicht aus den
    Ratsunterlagen), mit Absender und Stand darunter. E-Mail und Telefon
    erscheinen erst auf Klick, damit Bots sie nicht aus der Seite lesen.
  - **Der Hinweis am Ende** („Geht es auf dieser Seite um dich?“) nennt den
    Namen nicht: Manche früheren Ratsmitglieder leben nicht mehr.
- **Ausschuss-Seite** (`/council/archiv?gremium=…`, `components/committee/`,
  seit 12/2026). Schwester der Personen-Seite, gleiche Bühne.
  - **Halbkreis um das Gremienbild**: ein Punkt je Stimme, alle in ihrer
    Parteifarbe, der Vorsitz mit Ring, darunter die Legende mit Zahlen. Wer
    ohne Ratsmandat abstimmt, ist grau. Der Halbkreis zeigt Mengen, keine
    Sitzordnung.
  - **Mitglieder nach Fraktion**: bis fünf je Fraktion nebeneinander, darüber
    (nur der Rat) je Fraktion eine Zeile mit den Namen quer, sonst entstehen
    Löcher. Vorsitz mit Hammer in Signal, wie auf der Personen-Seite.
  - Es steht nur da, was belegt ist: kein Satz „Vorsitz unbekannt“.
- **Große Themen** (`components/grosse-themen.tsx`, seit 4.0.0): die
  gestalteten Themenseiten als waagerechte Bilderreihe in der leeren Suche,
  über der Themenliste und (Schalter `bescheid`) unter den eigenen Themen. Je Kachel Titelbild und Name, sonst nichts; der
  Bildnachweis steht auf der Seite dahinter. Mit Suchwort oder Filter weg.
  - **Als Kacheln** (`GrosseThemenKacheln`, Startseite und „Heute“): Die Themen
    kommen als Eigenschaft. Schmal die Reihe zum Wischen, ab dem breiten
    Kasten (Container `themen`, nicht das Fenster) ein Raster ohne Lücke; bei
    ungerader Zahl nimmt das erste Thema zwei mal zwei Felder ein. Hier stehen
    die Bildnachweise zum Aufklappen darunter, weil die Lizenzen der Fotos Name
    und Verweis verlangen.
- **Startseite mit Suchfeld** (`components/landing/`, Schalter
  `startseite-suche`): suchen, dann Echtes aus dem Rat, dann was Ratslotse
  sonst kann.
  - **Das Suchfeld** (`search-field.tsx`) ist 56 px hoch (Rechner 60), sein
    Knopf primary; Signal bleibt bei „Kostenlos registrieren“. Zu einem
    Stichwort hängt die Vorschau am Feld: Thema, drei Beschlüsse, „Alle
    Treffer“. Am Rechner liegt sie über der Seite und rückt in niedrigen
    Fenstern ins Bild, am Handy schiebt sie die Seite nach unten und das Feld
    rückt an den oberen Rand. Kein Dialog.
  - **Auswahl nur mit den Pfeiltasten** (`accent` mit Ring); die Maus bekommt
    einen Hover (`muted`), wählt aber nichts aus: Unter einem ruhenden Zeiger
    öffnete Enter sonst einen fremden Beschluss. Markiert ist das Ziel, nicht
    der Platz in der Liste.
  - **Lädt ein weitergeschriebenes Wort,** bleibt die Vorschau gedämpft stehen;
    ein anderes Wort zeigt das Skelett. Alte Treffer stehen nie unter einem
    neuen Wort.
  - **Eine ganze Frage** bekommt statt der Vorschau den nächsten Schritt:
    „Deine Frage ist notiert.“ Registrierung, Anmeldung und das Warten auf die
    Bestätigung zeigen sie als Zeile „Deine Frage: …“ (`carried-question.tsx`).
    Solange sie im Feld steht, nehmen sie auch „Anmelden“ in der Kopfzeile und
    die übrigen Konto-Knöpfe der Seite mit (`lib/noted-question.ts`).
  - **Zuletzt im Rat** (`latest-points.tsx`): am Handy eine Karte mit drei
    Zeilen, ab 768 px drei Karten mit einem Satz. Der Stand steht als Text mit
    Punkt, nie als Grafik.
  - **Die Beispielantwort** ist echt und von Hand gesetzt; der Beleg jeder Zahl
    steht im Code darüber.

## 6. Interaktions-Grammatik

### Kopf einer einzelnen Sitzung

Seit 11/2026 (Schalter `sitzung-kurs`, `components/session/session-page.tsx`;
Plan `docs/plan-sitzungsseite-kurs.md`) steht der Kopf auf der
**Anzeigetafel** (§ 4) und erzählt die Sitzung, statt nur Termin und Ort zu
nennen. Von oben: Mono-Kicker mit „Heute“/„Morgen“ oder dem Wochentag, Datum
und Uhrzeit, in einer Zeile auch auf dem Handy · der Kurzname als einzige
Hauptüberschrift (Bricolage 28/32), der amtliche Name darunter bei Abweichung
in `meta`, dann der Ort · rechts daneben die Aktionen (auf dem Handy darunter,
zwei je Zeile und gleich breit) · darunter der **gerechnete Satz zur Sitzung** in einer **Sprechblase neben
Lotti** (`components/session/lotti-satz.tsx`: Lotti 44/48 px mit `erklaert`,
Blase `bg-card`, Rand, Radius 16, Zipfel zur Figur, Text in `lese`), ohne
Herkunftszeile darunter (Tims Wunsch 12.11.2026). **Tims
Entscheidung 10.11.2026 (Plan 8.1):** Hier darf Lotti die Sitzung erzählen,
denn der Satz ist gezählt, nicht verfasst; dieselbe Blase trägt beim Mitlesen
den Satz zum Stand. Es ist die einzige Ausnahme von § 1 und § 8 · der
**Kurs der Sitzung** mit Legende bzw. der Zählung der Ergebnisse als Text mit
Punkt (keine Abstimmungsgrafik, § 8) · „Wichtig in dieser Sitzung“ mit
höchstens drei Karten, auf dem Handy zum Wischen.

**Nur eine Karte mit Ziel ist eine Karte zum Antippen** (Tims Wunsch
11.11.2026). Die Karten der Tagesordnung führen zum Beschluss oder, wo das
Backend eine verspricht (`own_page`), zur Seite des Punkts — dann sind sie
weiß mit Schatten, tragen rechts oben einen Pfeil, und unter dem Zeiger wird
der Rahmen primary und der Pfeil rückt vor. Formalien, Fragestunde, Anfragen
und Mitteilungen haben kein Ziel: flach (Rahmen gestrichelt, Fläche halb
durchsichtig, kein Schatten), Titel in 500 statt 600 — sie dürfen nicht nach
einem Link aussehen, der nirgendwohin führt.

**Eine Karte nennt nichts zweimal** (12/2026). „Wichtig“ trägt den Kurztitel
des Punkts und einen Satz, was er bedeutet — nicht den ersten Satz der
Kurzfassung als Überschrift („Ab 1.“). In der Tagesordnung steht der Titel, die
Kurzfassung und **eine** leise Fußzeile mit Vorlage, früherer Beratung,
Unterlagen und „Deine Notiz“; Plaketten nur für das, was die Sitzung
unterscheidet (Ergebnis, vertagt, geändert, Kosten). Zuletzt Geändertes zeigt
drei Einträge und klappt den Rest auf.

**Ab vier Etappen gibt es eine Sprungleiste** (`components/session/stage-nav.tsx`):
in der Seitenspalte als Liste, die mitrollt, sonst als Leiste über den Karten,
die oben stehen bleibt. Die laufende Etappe ist markiert, Etappen mit einem
wichtigen Punkt tragen einen Stern.

**Karten oder Liste** (Schalter `tagesordnung-liste`, 12/2026): Neben
„Tagesordnung“ steht der Umschalter, dazu ab zehn Punkten ein Suchfeld (schmal
darunter, breit in derselben Reihe). Unter 744 px ist die Liste die Vorgabe,
darüber sind es die Karten. Eine Zeile trägt Nummer (Mono 13), Titel (15 px,
500) und darunter leise, was den Punkt unterscheidet: Ergebnis, Antragsteller,
Kosten, Änderungsanträge, vertagt. Wichtige Punkte zeigen ihr rundes Zeichen aus
dem Kurs und den Titel in 600. Ab 672 px Breite der Liste bekommt sie Spalten:
Zeichen links, ein Satz unter dem Titel, die Angaben rechtsbündig. Punkte ohne
eigene Seite klappen an Ort und Stelle auf. Die Etappen sind dort eine kleine
Überschrift über einer Karte, kein Band.

Gefüllt ist genau eine Aktion: vor der Sitzung „Kalender“, am Tag selbst
„Mitlesen“, danach „Teilen“. Merken, Teilen, Protokoll und Ratsinfo stehen
daneben, Externes gestrichelt; mit dem Schalter `bescheid` auch „Bescheid“ in
derselben Form. Alle mindestens 44 px hoch, sie brechen um. Die Rücknavigation liegt oberhalb
der Tafel. Ohne Schalter gilt die bisherige Karte: leiser Kicker „Sitzung“,
Kurzname, eine Informationszeile mit Termin und Ort, darunter die
Aktionsleiste.

### Sitzungsvorbereitung: Sitzungen als aufklappbare Karten

Eine Karte je Sitzung: Tageskachel, Gremium, Amt, Zeit und Ort, die Zahl der
Punkte. Die nächste ist offen. Eine geschlossene nennt mit Stern bis zu drei
wichtige Punkte, sonst nichts. Offen folgen die Zeilen der Tagesordnungsliste
ohne Etappen-Überschriften, darunter eine Fußzeile mit dem, was fehlt, und
„Ganze Tagesordnung“. Termine ohne Tagesordnung stehen als schmale Liste
rechts, auf dem Handy darunter.

**Inhalte einer Sitzung stehen an einem Ort.** Ein Werkzeug sammelt Wege
dorthin und wiederholt nichts; es gibt auch keine Druck- oder PDF-Fassung
(Tim, 27.12.2026).

### Allgemeine Aktionen

- **Auswahlfelder** (`<select>`) tragen überall denselben Winkel, Lucide
  `chevron-down` in `muted-foreground`; `globals.css` setzt ihn für jedes Feld.
  Kein eigenes Icon danebenlegen.
- Primäraktion = gefüllter primary-Button (Radius 10–11, h 32–38); Sekundär =
  weißer Ghost mit Rahmen; destruktiv = #b91c1c gefüllt nur im Bestätigungsdialog.
- Vorschlags-Chips (antippbare Fragen): primary-Rahmen /30 + bg /4 (auf Tonfläche
  weiß) + Pfeil/Icon; nur am jüngsten Turn.
- Hover legt Zeilen-Aktionen frei („Dazu fragen") — Fläche primary/5, Radius 9.
  Verstecken nur mit Maus (`desk:`), nie nach bloßer Breite (`lg:`): Ein iPad
  quer ist breit, hat aber keinen Hover — dort war die Aktion unerreichbar.
- Horizontales Blättern: Touch wischt, `maus:` bekommt stille runde
  Blätter-Pfeile (24 px, Rahmen + bg-card + Schatten). An Scroll-Zeilen
  schweben sie über den Enden, der Inhalt fadet dort per CSS-**Maske** aus
  (40–56 px) — nie per Farb-Verlauf, der stimmt nicht auf jedem Untergrund.
  An Snap-Karussells stehen sie neben den Indikator-Punkten und werden am
  Anschlag gedimmt, nicht versteckt (sonst springt der Indikator).
- Fortschritt: Häkchen grün ✓ → Spinner (12 px, primary) → gepunkteter Kreis
  (ausstehend); Playful-Zwischenwort erlaubt („Protokolle querlesen …").
- **Suchweg der KI-Frage** (seit 11/2026, `components/suchweg.tsx`): In der
  Ladekarte neben der denkenden Lotti eine Liste, je Schritt eine Zeile
  (Infinitiv: „Beschlüsse durchsuchen") mit Häkchen bzw. Spinner und darunter,
  eingerückt und muted, das Ergebnis („40 Beschlüsse gefunden: …", höchstens
  drei Zeilen). Kommende Schritte zeigt sie nicht — welche Kanäle eine Frage
  braucht, weiß erst der Server unterwegs. In der Ladekarte stehen nur die
  letzten vier Schritte, die früheren als eine Zeile „N Schritte erledigt":
  Der laufende Schritt bleibt so auf dem Handy über dem Eingabefeld. Sobald die Antwort schreibt, steht
  über ihr nur noch die stille Zeile „Suchweg · N Schritte ⌄"; aufgeklappt
  dieselbe Liste in einer Karte (Rahmen 1 px, bg-card/60). Zahl vor Titeln,
  damit beim Kürzen die Menge bleibt.
- Fehler/Limits: immer mit Ausweg (Retry, „Als schnelle Frage", Countdown) und
  ohne Datenverlust („Frage steht wieder im Eingabefeld").
- Ehrliche Mengen: nie „viele", immer Zahl + Zeitraum.

### Lupe und ⌘K: Springen oder suchen (seit 12/2026)

Die Palette (`components/command-palette.tsx`) ist Suche und Befehlsliste in
einem. Oben steht immer das, was Enter tut:

- **Name einer Seite oder eines Befehls** (ganz oder Wortanfang, auch der
  geläufige Zweitname: „Karte“, „Notizen“, „Einstellungen“) → diese Zeile
  zuerst. Der ganze Name schlägt den Wortanfang, und ein Name, der in der Zeile
  steht, schlägt einen, der nicht dort steht: „fra“ ist „Frag den Rat“, nicht
  „Parteien“ über „Fraktionen“. Ein Fund mitten im Wort zählt nicht, er steht
  unten.
- **Eine ganze Frage** → „Frag den Rat“ zuerst.
- **Alles andere** → „Alle Ergebnisse für „…““ zuerst, danach Themenseiten,
  Personen, Beschlüsse, Frag den Rat und zuletzt entfernte Treffer unter
  Navigation und Aktionen.

Die erste Zeile hängt nur an der Eingabe, nie an einer Antwort des Servers:
Wer tippt und sofort Enter drückt, landet dort, wo er mit Warten landet. Eine
mit den Pfeilen gewählte Zeile bleibt gewählt, wenn darüber Treffer eintreffen.
Zeilen sind 44 px hoch, Titel haben bis zu zwei Zeilen, die Unterzeile eine.
Solange die Antwort zur aktuellen Eingabe fehlt, dreht sich das Zeichen der
Ergebnis-Zeile, und die Beschlüsse der vorigen Eingabe bleiben blass stehen —
kein eigener Lade-Satz und keine Lücke, die die Liste verschieben.

### Bescheid: ein Knopf für jede Meldung (seit 12/2026, Schalter `bescheid`)

„Sag mir, wie das weitergeht“ heißt überall **Bescheid** und sieht überall
gleich aus (`components/bescheid/`). Kein Knopf heißt mehr Verfolgen,
Abonnieren oder Benachrichtigen. **Merken bleibt daneben:** Das Lesezeichen ist
zum Wiederfinden, die Glocke für die Meldung.

- **Die Pille:** Glocke und „Bescheid“, 36 px hoch, Tippfläche 44 px. Ist etwas
  an, steht „Bescheid an“ in Primär auf getönter Fläche, die Glocke klingelt.
  **„Bescheid an“ ist ein Versprechen:** Sind Meldungen dieser Art im Konto aus
  oder Mail und Push abgestellt, bleibt es bei „Bescheid“.
  In engen Köpfen bleibt die Glocke allein (`compact`); in einer Reihe gleicher
  Knöpfe nimmt sie deren Form (`look="action"`).
- **Der erste Tipp schaltet das Naheliegende ein** und zeigt darunter, worüber
  es Bescheid gibt: je Zeile Titel, kurzer Zusatz, Schalter. War die Art der
  Meldung im Konto aus, geht sie mit an; meldet dadurch noch anderes, sagt das
  ein Toast mit „Rückgängig“. Danach klappt die
  Pille nur noch auf und zu; aus geht es am Schalter.
- **Reihenfolge der Zeilen:** Ergebnis des Punkts · Vorgang · Thema · Gremium,
  das Engste zuerst. Eine Zeile gibt es nur, wenn es die Sache gibt: ein Thema
  nur mit eigenem Namen (Themenakte, Ort, Projekt), nie aus einem Allerweltswort
  und nie der Absender eines Antrags. Ohne Themenakte nennt ihn das Backend
  (`title_topic`); steht keiner im Titel, fehlt die Zeile. Der Vorgang heißt
  überall „Dieser Vorgang“.
- **Wo es aufklappt:** auf dem Handy im Fluss in voller Breite, ab `sm` als
  Feld am Knopf (360 px, nicht modal; Esc und ein Klick daneben schließen).
- **Die letzte Zeile sagt, wie es ankommt** („Per Mail und Push · Ändern“), und
  wenn nichts ankommt, sagt sie das und schaltet es mit einem Tipp ein.
- **Gäste sehen dieselbe Pille.** Sie klappt auf, was ohne Konto geht (Feld für
  die E-Mail-Adresse), sonst den Weg zum kostenlosen Konto. Danach steht die
  Auswahl offen; eingeschaltet wird nichts von selbst.
- **Ein Zustand für alle Orte** (`useSwitchState`): Die Glocke, „Bescheid zu
  diesem Vorgang“ am Weg der Vorlage und die Schalter in „Was du verfolgst“
  zeigen immer dasselbe.

### Was du verfolgst: eine Seite, vier Reiter (seit 12/2026, Schalter `bescheid`)

**Themen · Gremien · Vorgänge · Gemerkt**, je mit Zahl (`components/following/`,
Liste in `lib/following.ts`). Die Adressen sind die alten (`/topics`, `/abos`,
`/bookmarks`, dazu `/topics/vorgaenge`).

- **Der Rahmen bleibt stehen.** Überschrift, die Zeile zum Zustellweg, „Neues
  Thema“ und die Reiterleiste gehören dem Layout der Gruppe; beim Wechsel
  tauscht nur der Inhalt darunter. Deshalb ist der Kopf auf allen vier Reitern
  gleich, auch der Knopf. Die Daten der Nachbarn sind schon da.
- **Am Schreibtisch** steht statt der Reiterleiste das Untermenü der
  Seitenleiste, dort mit den Zahlen; über dem Inhalt der Name des Reiters.
- **Je Eintrag ein Schalter**, kein Knopf mit wechselnder Aufschrift. Was man
  ausschaltet, bleibt bis zum Verlassen der Seite an seinem Platz: Derselbe
  Schalter ist der Weg zurück, und nichts springt unter dem Finger weg.
- **Themen:** eigene zuerst, Vorschläge und Große Themen darunter. Ein Vorgang
  ist eine Zeile, auch wenn Ausschuss und Rat ihn hatten („24.02.2025 · Rat und
  Jugendhilfe“); der Titel hat zwei Zeilen, das Ergebnis steht breit rechts,
  schmal neben Datum und Gremium.
- **Vorgänge:** Tabelle mit „Zuletzt“ und „Als Nächstes“, auf dem Handy
  untereinander. Der Titel führt zur letzten Station in Ratslotse.
- **Gemerkt:** bis acht Einträge liegen offen, mit dem Schalter „Bescheid beim
  Ergebnis“ an der Karte; darüber hinaus nach Sitzung gebündelt. Die Liste heißt
  auch in Meldungen und Beschriftungen „Gemerkt“, nicht mehr „Merkliste“.
- **⌘K** nennt die vier wie das Menü („Was ich verfolge · Gremien“) und findet
  sie weiter unter ihren alten Namen.
- **Solange der Schalterstand lädt,** steht da, was dieser Browser zuletzt
  kannte (`useKnownFeature`): Menü und Rahmen tauschen sich nicht aus.

### „Mein Konto“: vier Reiter (seit 12/2026)

**Profil · Benachrichtigungen · Anmeldung · Daten** (`lib/account-sections.ts`). Vorher
standen zehn Karten in zwei Spalten, am Telefon sechs Bildschirme lang.

- **Ein Reiter, eine Frage:** wie Ratslotse mich anspricht und auf diesem Gerät
  aussieht · was es mir meldet · womit ich hineinkomme · was es über mich
  speichert. Eine neue Einstellung kommt in einen der vier, kein fünfter: Vier
  passen bei 390 px nebeneinander.
- **Der Reiter steht in der Adresse** (`?bereich=daten`), `?zeig=…` aus den
  Mails öffnet immer „Benachrichtigungen“. Links von außen über `accountHref`.
- **Eine Zeile je Einstellung** (`SettingRow`): links Name und höchstens ein
  Satz, rechts Schalter oder Knopf. An heißt immer: Es ist da. Kein „… ausblenden“
  als Schalter.
- **Benachrichtigungen zeigen, nicht erklären.** Die Zeile sagt nur, wann etwas
  kommt; wie es aussieht, zeigt eine echte Nachricht (`NOTIFY_SAMPLE` in
  `kern/notify.py`): breit neben der Liste, schmal aufgeklappt unter der Zeile.
  Die erste steht von Anfang an da.
- **Formulare klappen auf** („Ändern“), offen stehen sie nicht. Nur das Feld vor
  „Konto löschen“ bleibt sichtbar, es ist die Hürde.
- **Kein Schalter, der sich nie bewegen lässt.** Push steht im Web nur da, wenn es
  an ist und man es abschalten kann.
- **Karten-Überschriften ohne Zeichen davor.**

### Seitenleiste: Untermenü eines Bereichs (seit 11/2026)

Ein Bereich mit Unterseiten zeigt sie **in der Seitenleiste**, eingerückt unter
seinem Punkt — die Analyse ihre Auswertungen, der Haushalt seine vier Etappen
(`NavSection` in `components/nav.tsx`).

- **Offen genau so lange, wie man im Bereich ist.** Kein Pfeil, kein gemerkter
  Zustand: Im Ruhezustand ist die Leiste so kurz wie ohne Untermenüs.
- **Die Fläche liegt auf der Unterzeile**, der Hauptpunkt behält nur die
  Primärfarbe (und keine Hover-Fläche — zwei gefüllte Zeilen untereinander
  läsen sich als zwei Standorte). Gehört die Seite zu keiner Unterzeile
  (Haushalts-Übersicht, ein Steckbrief), trägt der Hauptpunkt die Fläche.
  Es gibt **immer genau einen** Standort.
- **Unterzeile:** 12,5 px, kleines Zeichen (14 px) davor, an einer neutralen
  Führungslinie unter der Mitte des Hauptzeichens. Die Fläche ist mit der
  Zeile eingerückt und beginnt kurz vor dem Zeichen — nie über die volle
  Breite der Leiste (das ließ links leeres Blau vor der Schrift stehen).
  Aktiv wechselt nur die Farbe, nicht das Schriftgewicht: Fettere Schrift ist
  breiter, und ein Name, der gerade so passt, bräche beim Anklicken um. Die
  Maße sind auf die längsten Namen gerechnet; was trotzdem nicht passt, bricht
  in zwei Zeilen um, statt abgeschnitten zu werden.
- **Die Zeichen kommen aus dem Bestand:** die der Analyse aus derselben
  Zuordnung wie die Reiterleiste (`components/analyse-icons.ts`), die der
  Haushalts-Etappen vom ersten Schritt der Etappe — dem Ziel der Zeile.
- **Kein Auffahren.** Die Zeilen stehen sofort da, die gleitende Markierung
  fährt den Weg. Ein animiertes Aufklappen ließ sie springen und hängen
  (gemessen 22.11.2026, Begründung an `NavSection`).
- **Zahlen nur, wo sie sonst fehlten:** Trägt die Reiterleiste eines Bereichs
  Zahlen, stehen sie rechts an den Unterzeilen (`SubItem.count`, 12 px, nicht
  fett) — am Schreibtisch gibt es die Leiste ja nicht.
- **Höchstens eine Handvoll Zeilen.** Der Haushalt zeigt deshalb die vier
  Etappen und nicht die zwölf Schritte — die stehen im Schritt-Pfad der Seite.
  Ein Untermenü mit EINER Zeile gibt es nicht (Werkzeuge: erst ab dem zweiten).
- **Nicht doppelt navigieren.** Wo die Seitenleiste die Unterseiten zeigt
  (`desk`), steht auf der Seite keine Reiterleiste mit denselben Zielen;
  darunter (Telefon, iPad) ist die Reiterleiste der einzige Weg und bleibt.
  Beide lesen dieselbe Liste (`lib/analysis-nav.ts`).
- **Gruppen:** Hauptziele · *Ratsarbeit* (Haushalt, Werkzeuge — nur für Konten
  mit Mandat; sonst steht der Haushalt ohne Überschrift am Ende der
  Hauptziele) · *Persönlich*. Dieselben Gruppen im „Mehr"-Blatt.

## 7. Bewegung

Bis 09/2026 stand hier nichts, und entsprechend sah es aus: ein paar sehr
sorgfältige Einzelstücke (Onboarding-Auftakt, Abzeichen-Feier, Lotti) und
dazwischen eine Oberfläche, in der Zustände einfach umsprangen. Die Regeln
unten sind der gemeinsame Nenner; die Bausteine dazu stehen in
`app/globals.css` unter „Bewegung: die gemeinsamen Bausteine".

- **Bewegung erklärt einen Zusammenhang oder sie fällt weg.** Sie zeigt, wo
  etwas herkommt (die Markierung fährt vom alten Ziel zum neuen), dass etwas
  eine Schublade ist (das Blatt fährt von unten ein) oder in welcher
  Reihenfolge etwas gemeint ist (Listen laufen gestaffelt ein). Bewegung, die
  nur hübsch ist, kostet Aufmerksamkeit ohne Gegenwert — und Aufmerksamkeit
  gehört hier den Inhalten.
- **Vier Dauern, keine fünfte.** `--takt-tipp` (120 ms, Zustand unter dem
  Finger) · `--takt-fluss` (180 ms, der Normalfall) · `--takt-weg` (260 ms,
  eine sichtbare Strecke) · `--takt-buehne` (340 ms, etwas betritt die Seite).
  Als Utilities `duration-tipp/-fluss/-weg/-buehne`. Der Abgang ist mit
  `--takt-abgang` (200 ms) kürzer als der Auftritt: Wer schließt, hat sich
  entschieden und wartet nur noch.
- **Vier Kurven, dieselbe Logik.** `ease-out-strong` für Eintritte und
  Feedback, `ease-in-out-strong` für Bewegung auf dem Schirm, `ease-drawer`
  für Blätter, `ease-back-out` (Überschwinger) nur für Kleinteile bis etwa
  40 px — größer wirkt Überschwingen wie Wackelpudding.
- **Nur `transform` und `opacity`.** Alles andere löst Layout oder Paint aus
  und ruckelt auf dem Telefon. Eine Fläche, die breiter wird, skaliert; eine
  Liste, die einläuft, verschiebt sich — keine animierten `width`, `height`,
  `top`, `margin`. **Die eine Ausnahme ist das Aufklappen**
  (`components/aufklapp.tsx`): Was Platz schafft, muss den Fluss darunter
  mitnehmen, das geht per Definition nicht ohne Layout. Es läuft über
  `grid-template-rows: 0fr ↔ 1fr` — Rasterspuren sind animierbar, `height:
  auto` ist es nicht, und eine geschätzte `max-height` läuft entweder zu früh
  aus oder lange leer nach.
- **Was nachlädt, fährt erst auf, wenn es da ist.** Sonst klappt der Bereich
  auf Spinner-Höhe auf und springt beim Eintreffen des Inhalts ein zweites Mal
  (gemessen an der Sitzungs-Tagesordnung: 118 → 1.262 px in einem Bild). Der
  Fortschritt gehört dorthin, wo getippt wurde — an der Sitzungskarte ersetzt
  ein Spinner den Aufklapp-Pfeil, bis die Punkte da sind.
- **Was schon dasteht, bleibt beim Nachladen stehen.** Eine Liste durch ein
  Skelett zu ersetzen, ändert die Seitenhöhe zweimal statt einmal, und ein
  gleichzeitig laufender Scroll arbeitet dagegen („ein hässlicher reload …
  wodurch alles zuckt", Tim 03.09.2026). Beim Blättern und Filtern wird die
  alte Liste nur leiser gestellt (`.liste-laedt`); ein Skelett gibt es nur,
  wenn es nichts gibt, was stehen bleiben könnte.
- **Ein Skelett, nicht mehrere nacheinander.** Beim Öffnen einer Seite lösen
  sich bis zu vier Ladezustände ab: Anmeldung prüfen (`shell-skeleton.tsx`),
  Route (`loading.tsx`), Code der Ansicht (`dynamic`), Daten (`useFetch`). Hat
  jeder sein eigenes Bild, zuckt die Seite dreimal, bevor sie da ist. Auf den
  Seiten der Analyse (Trends, Parteien, Personen, Pläne, Ideen aus anderen
  Städten, Wahlen) zeigen alle vier dasselbe: Welche Seite welches Bild hat,
  steht in `SHAPES` (`shell-skeleton.tsx`) und `VIEWS` (`analysis-page.tsx`).
- **Das Skelett hat die Form der Seite.** Jede dieser Seiten hat ein
  `frame.tsx` (Überschriften, Raster, Karten) und ein `skeleton.tsx`, das es
  mit grauen Flächen füllt; die Teile dafür kommen aus `skeleton-form.tsx`.
  Was schon feststeht, steht als Text da, was gezählt wird, ist grau, in der
  Länge, die es gewöhnlich hat. Prüfen: Skelett und Seite nebeneinander bei
  390 und 1360 px, die Überschriften liegen auf gleicher Höhe.
- **Kein Satz, der erst später stimmt.** „Gerade nichts zu wählen“ stand auf
  `/wahlen` eine Drittelsekunde lang da, bis der Schalter geantwortet hatte.
  Solange eine Antwort fehlt, steht dort Grau und keine Aussage.
- **Die Daten warten nicht auf den Code.** Beginnt ein Besuch auf einer dieser
  Seiten, fragt schon ein Skript im `<head>` danach (`lib/early-data.ts`; die
  Adressen stehen in `lib/analysis-urls.ts`).
- **Der erste Auftritt bewegt sich nicht.** Eine Markierung, die beim
  Seitenaufruf aus der Ecke hereinfliegt, behauptet einen Weg, den niemand
  gegangen ist. Gefahren wird erst, wenn es einen Vorgängerstand gibt
  (`components/gleit-marker.tsx`).
- **Ein gehaltenes `transform` ist ein Containing Block.** Jede Animation mit
  `fill-mode: both` hält ihren Endframe fest; ein Element mit `transform` —
  auch der Identität — wird dadurch zum Bezugsrahmen für jedes
  `position: fixed` darin. Deshalb endet `fade-up` auf `transform: none` und
  der Seiten-Einstieg (`page-in`) blendet nur ein, statt anzuheben: Der
  Chat-Composer hing sonst die ersten 0,34 s jeder Navigation 164 px zu hoch
  (Tims Befund 15.08.). Wer eine neue Ein-Animation schreibt, prüft beides.
- **Was sortiert oder gefiltert wird, gleitet an seinen Platz**
  (`lib/flip.ts`, seit 11/2026). Eine Liste, die in neuer Reihenfolge einfach
  dasteht, zeigt zwei Zustände und keinen Weg — man sucht die Zeile, die man
  eben noch im Blick hatte. `useFlip` misst vor und nach der Änderung und
  fährt jedes Element per `transform` vom alten Platz zum neuen; was neu
  dazukommt, blendet ein. Gemessen wird gegen die Wurzel der Liste (nicht das
  Fenster), bewegt wird nur, was vorher oder nachher im Bild liegt, und ein
  Weg länger als das Fenster wird gekappt. Erste Anwendungen: die Zeilen der
  Pläne-Übersicht beim Wechsel der Ansicht, die Kästchen im „Stand laut
  Stadt“ beim Wechsel des Jahres. **Wo die Bewegung mehr behauptet, als die
  Daten hergeben, steht das dabei:** Die Stadt meldet je Stand nur Summen —
  welches Kästchen die Stufe wechselt, ist gerechnet, und der Satz darunter
  sagt es.
- **Ein Übergang zwischen zwei Seiten ist Zugabe.** Das Band einer Zeile der
  Pläne-Übersicht wird zum Band im Kopf der Planseite
  (`components/plans/band-transition.ts`, View Transitions API): Es ist
  dasselbe Band, einmal auf der gemeinsamen Achse, einmal auf seiner eigenen.
  Benannt wird NUR die Form des Bandes, nicht die ganze Zeile — zwei
  verschieden beschriftete Achsen ineinander zu blenden ergibt ein Geisterbild.
  Ohne die API, bei reduzierter Bewegung, mit Strg/Cmd-Klick und wenn die
  Zielseite nicht binnen 0,9 s steht, ist es ein gewöhnlicher Link.
- **Ein Beleg wird markiert, nicht hervorgezaubert** (`.zitat-marker`). Klappt
  ein Zitat auf, fährt einmal ein Textmarker darüber: Unter dem Text liegt die
  Markierung, eine Decke in Kartenfarbe fährt per `transform` zur Seite weg.
  Kein animiertes `background-size`.
- **Bewegung spielt im Bild, nicht beim Laden** (`lib/use-im-bild.ts`, seit
  12/2026). Ein Baustein unter dem Falz, der beim Erscheinen der Seite schon
  hochzählt und aufgeht, bewegt sich für niemanden — wer hinscrollt, findet
  ihn fertig vor. Was beim Aufbau außerhalb des Fensters liegt, wartet
  unsichtbar und läuft ein, sobald es ins Bild kommt; was schon im Bild
  steht, spielt sofort. Nichts wartet auf ein Ereignis allein: Beobachter
  **und** Scroll-Lauscher, weil gedrosselte WebViews Beobachter-Rückrufe
  auslassen und der Inhalt sonst unsichtbar bliebe. Einmal erschienen,
  bleibt es stehen — kein zweites Einlaufen beim Zurückscrollen.
- **Gestreamter Text fließt, er springt nicht** (`lib/glatter-text.ts`, seit
  12/2026). Das Modell liefert in Schüben von bis zu 260 Zeichen; wer sie so
  anhängt, wie sie kommen, lässt die Antwort „hereinstolpern“ (Tim). Der Text
  deckt sich deshalb mit dem mittleren Tempo des Stroms Wort für Wort auf,
  eine Auszeichnung erst, wenn sie vollständig ist, und was unter der Antwort
  steht, kommt erst, wenn der Text steht — und blendet dann ein
  (`.antwort-live`, nur an der gerade gestellten Frage). Die Schreibmarke
  steht am Ende der letzten Zeile. „Frag den Rat“ und Lottis Fenster nehmen
  dafür dieselbe Komponente (`components/strom-text.tsx`) — wer einen
  weiteren Strom zeigt, auch. Die App rechnet mit denselben Zahlen
  (`AnswerPacing.swift`, `StreamingAnswer.swift`); wer im Web an Tempo oder
  Schnitt dreht, dreht dort mit.
- **Gestaffelt heißt gedeckelt.** Der Versatz endet bei der sechsten Zeile
  (`components/staffel.tsx`); ohne Deckel käme die 40. Zeile einer
  Trefferliste 1,8 s nach der ersten und die Seite wirkte lahm statt lebendig.
- **Endlos laufende Bewegung braucht eine Pause.** Der Glanz über dem
  KI-Frage-Segment ruht ~70 % seines Loops, das Maskottchen atmet und blinzelt
  in Abständen von Sekunden. Ein Dauer-Flackern im Blickfeld macht den Text
  daneben unlesbar.
- **Von selbst weiter schalten nur der Story-Spieler und die Bilder im
  Auftakt der Themenseite.** Der Spieler darf es am Ende eines Clips. Auf der
  Karte gilt weiter: kein Selbstlauf, gewechselt wird auf
  Klick, Pfeil oder Wisch (eine Karte, die weiterschaltet, zieht den Text
  unter der lesenden Person weg). Im Spieler ist das Weiterschalten die
  erwartete Grammatik einer Story und erklärt die Reihenfolge: Ein Mensch hat
  ihn geöffnet, um die Clips zu sehen; die Balken oben kündigen den Wechsel an;
  gewechselt wird erst, wenn der laufende Clip **zu Ende** ist — nichts wird
  mitten im Lesen weggezogen, und Anhalten hält auch das an. **Und nie
  übergangslos:** Bis 10/2026 begann der nächste Clip im selben Augenblick,
  und man merkte nicht, dass jetzt ein anderes Feature lief (Tims Befund).
  Seitdem steht dazwischen die Tafel mit dem sichtbaren Balken — der Wechsel
  ist angekündigt, und wer das Gesehene ausprobieren will, hat dafür einen
  Moment. Mit
  `prefers-reduced-motion` startet kein Clip von selbst (Standbild +
  Abspielknopf), und am Ende schaltet nichts weiter (`nachDemEnde` in
  `lib/neuigkeiten.ts`, in der App `ReleaseStoryPlayer`).
- **Bilder, die von selbst wechseln, ziehen keinen Text weg** (Auftakt der
  Themenseite, `useDurchlauf` in `components/themenakte/auftakt.tsx`, Tim
  22.12.2026). Erlaubt ist das nur, weil auf dem Bild nichts zu lesen steht.
  Ein feiner Balken in der aktiven kleinen Ansicht kündigt den Wechsel an und
  ist zugleich die Uhr: Sein Ende löst den Wechsel aus, wer ihn anhält, hält
  den Durchlauf an. Gewechselt wird erst, wenn das nächste Bild geladen ist.
  Pause, solange die Maus auf dem Bild liegt, die Tastatur darin steht, unten
  jemand eine Frage tippt oder das Bild aus dem Fenster gescrollt ist. Wer ein
  Bild wählt, beendet den Durchlauf; der runde Knopf hält an und startet neu.
  Bei reduzierter Bewegung und im Datensparmodus gibt es keinen Durchlauf und
  keinen Knopf.
- **Die Weihnachtszeit ist die eine Ausnahme vom „erklärt oder fällt weg“**
  (`components/weihnachten.tsx`, seit 12/2026, 1.–26. Dezember — dieselbe
  Regel, nach der Lotti ihre Weihnachtsmütze trägt). Schnee fällt dann
  HINTER dem Inhalt, klein, langsam und blass, und ist nur in den Lücken zu
  sehen; nie über einer Karte. Eiszapfen hängen an wenigen Kanten (Kopfleiste,
  Kacheln auf „Heute“), still. Kugeln hängen an der Navigation selbst — zwei in
  der gleitenden Markierung, die nur nachschwingen, wenn sie fährt, und eine
  feine Goldlinie neben „Persönlich“ —, gezeichnet im Strich der Menü-Icons:
  Kontur, ein Hauch Fläche, kein Glanz. Eine frei stehende Szene mit
  Girlande und Leuchter in der leeren Fläche der Seitenleiste war Tims Urteil
  nach „echt hässlich … kitschig“ (12/2026): **Schmuck hängt am
  Bedienelement, nicht daneben.** Chanukka steht als Angabe zum Tag unter der
  Begrüßung auf „Heute“, mit einem Leuchter-Icon, das die Kerzen des Tages
  zeigt (`lib/chanukka.ts`) — Festtage anderer Religionen gehören mit
  derselben Sorgfalt dazu: richtig gezählt, richtig herum, nicht als
  Christbaumschmuck. Bei reduzierter Bewegung schneit es nicht, und
  unter Konto → Erscheinungsbild (oder ⌘K) lässt sich beides je Gerät
  abschalten (`lib/weihnachten.ts`) — Deko ohne Ausschalter wäre ein Möbelstück.
  Wer eine weitere Saison-Dekoration baut, hält sich an dieselben drei Dinge:
  hinter dem Inhalt, ein Datum aus `lib/mascot-theme.ts`, still bei
  reduzierter Bewegung.
- **`prefers-reduced-motion` ist keine Kür.** Der globale Block in
  `app/globals.css` legt Dauern still; wer eine Bewegung baut, deren
  Endzustand nicht von allein steht (Sichtbarkeit per JS, gestaffelte
  Verzögerungen), sorgt selbst dafür, dass dort sofort der Endwert steht — so
  wie `Reveal` und `.staffel-auf` es tun.

## Admin: vom Überblick zur Untersuchung

Fünf Hauptbereiche (seit 12/2026): Überblick, Nutzung, Qualität, Inhalte und
Betrieb. Jeder Bereich außer dem Überblick beginnt mit einer **Übersicht**, die
seine Frage beantwortet — wer nutzt was, halten die Antworten, was wartet auf
Prüfung, läuft der Betrieb —, danach folgen die Detailreiter. Unterpunkte
erscheinen nur im gewählten Bereich. Hash-Links halten die Auswahl bei
Neuladen und Zurücknavigation. Zeitraum und Grundgesamtheit stehen jeweils
direkt an der Zahl; Nutzung und Qualität schalten zwischen 7, 30 und 90 Tagen.
Eine Karte ohne Inhalt entfällt und landet in der kleinen Zeile darunter
(„Ohne Einträge: …“, „Unauffällig: …“); damit kein Loch stehen bleibt, fließen
die Karten in zwei Spalten statt in einem festen Raster. Die Zahlen der
Übersichten kommen je Seite aus einem Endpunkt (`web/backend/app/bereiche.py`).

**Der Überblick ordnet, statt aufzuzählen** (seit 12/2026, Tims Befund: viele
gleich große Zahlen, nicht erkennbar, ob etwas nicht stimmt). Oben
*Auffälligkeiten* — nur was eine Regel mit Schwelle gemeldet hat — und *Offene
Punkte*, die abzuarbeiten sind; jede Zeile führt in die Ansicht, die sie
erklärt. Darunter der *Wochenvergleich*: je Kennzahl diese Woche, Vorwoche,
die Veränderung als absolute Differenz mit Vorzeichen (aus 2 werden 4 neue
Konten: „+2“, nicht „+100 %“), das Mittel der vier Vorwochen und acht Balken.
**Was kein Problem hat, wird nicht groß gezeigt:** Jede Prüfung ohne Befund
steht in einer einzigen kleinen Zeile „Unauffällig: …“, eine leere Liste
entfällt ganz. Regeln und Schwellen stehen im Backend
(`web/backend/app/ueberblick.py`).

Neue Konten werden nach Registrierungswoche untersucht. Einrichtung, frühe
Abos und erste Fragen sind unabhängige Merkmale, keine aufeinanderfolgenden
Trichterstufen. Rückkehr hat einen eigenen Umschalter (2/7/30 Tage) und zeigt
erreicht, nicht erreicht und noch nicht auswertbar getrennt. Fehlende
Grundlage ist „–“, niemals 0 %. Tabellen halten sämtliche Einzelwerte bereit.
Betreiber-/Testkonten werden nur dort als ausgeschlossen beschriftet, wo die
zugrunde liegende Abfrage sie tatsächlich ausschließt.

Verläufe verwenden den gemeinsamen Ablese-Baustein für Maus, Touch und
Tastatur. Nullwerte bekommen keine dekorative Mindesthöhe. Betriebsprobleme
tragen einen ausgeschriebenen Status; ein fehlender Lauf gilt als unbekannt.

### Admin: Benchmarks

Je KI-Pipeline eine Karte mit dem Status ihrer wichtigsten Messung
(*Aktuell*, *Überholt*, *Ungemessen*) und deren Zahl; Pipelines ohne Messung
stehen gesammelt darunter. Die Pipeline-Seite zeigt zuerst die Stufen (Modell
heute, Nutzung 30 Tage, gemessen oder nicht), dann je Benchmark die jüngste
Zahl **mit der heutigen Besetzung** samt Veränderung, den Verlauf über die
Läufe (gefüllt = heutige Besetzung, hohl = Kandidat oder Variante) und den
Grund, warum eine Messung überholt ist. Bedingungen und Läufe klappen an der
Karte auf, ein Lauf in seiner Tabellenzeile — kein Dialog.

### Admin: E-Mails und Kontodetails

Unter Nutzung → E-Mails stehen Versand, fehlgeschlagene Versuche und anonyme
Mail-Link-Aufrufe nebeneinander. Aufrufe sind weder Personen noch eine Öffnungs-
oder Klickquote. Anlass-Zeilen bleiben auch bei ausschließlich fehlgeschlagenem
Versand oder Aufrufen älterer Mails erhalten. Der Tagesverlauf füllt Kalendertage
ohne erfassten Versand mit Null und kennzeichnet die angeschnittenen Randtage.

Die Empfängerliste führt direkt zur Mailhistorie des Kontos. Aktivität, E-Mails
und Verwaltung haben eigene, per URL erreichbare Detailansichten. Auf schmalen
Bildschirmen ersetzt das ausgewählte Detail die Kontenliste; ein Zurück-Link
führt wieder zur Auswahl. Betreffzeilen werden vollständig umgebrochen, ältere
Mails nachgeladen. Der heutige Benachrichtigungskanal löscht keine Historie.
Aktivität am Versandtag ist als zeitliches Zusammentreffen beschriftet, ohne
eine Wirkung der einzelnen Mail zu behaupten.

### Admin: Listen zum Abarbeiten

Was geprüft oder durchgesehen wird (Ortskandidaten, zusammengeführte Themen),
steht als **Liste mit einer Zeile je Eintrag**, nicht als Karte je Eintrag. Die
Zeile trägt, was die Entscheidung bestimmt; **genau eine Zeile ist geöffnet**
und zeigt Belege und Entscheidungswege. Stehen mehrere Wege zur Wahl, schaltet
ein Umschalter zwischen ihnen um — sichtbar ist nur das Formular des gewählten
Wegs. Nach dem Speichern öffnet sich die nächste Zeile. Eine Rückfrage steht
an der Zeile selbst, nie in einem Dialog. Zähler stehen klein in der Kopfzeile
über der Überschrift, nicht als Kacheln. Lange Listen zeigen die ersten Einträge
und „Alle N anzeigen“; ein Suchfeld filtert nach Namen.

Die **Cron-Jobs** folgen derselben Bauform: je Job eine Zeile mit
ausgeschriebenem Zustand, letztem Lauf, Dauer und den letzten Läufen als
Streifen (ein Strich je Lauf, rot = fehlgeschlagen). Auffällige Jobs stehen
oben. Was der Job tut, seine Kennzahlen und seine Schritte stehen in der
geöffneten Zeile; Schritte mit Befund sind dort bereits aufgeklappt. Der
Stand des Ratsinfo-Imports ist eine Zeile darüber, keine Karte mit Kennzahlen.

Die **Messungen** stehen ebenso als Liste: je Messung eine Zeile mit ihrer
Leitzahl (das erste Ergebnis, sonst der letzte Schritt des ersten Trichters;
die Reihenfolge kommt aus `kern/wirkung.py`), der Veränderung zum Zeitraum
davor, dem Prüfdatum und dem Zählbeginn. Fällige Messungen stehen oben. Ziel,
Trichter und alle Kennzahlen stehen in der geöffneten Zeile.

### Admin: Faktencheck

`/admin/faktencheck` liegt während der Sitzung neben der Übertragung und wird im
Vorbeigehen gelesen. **Groß steht nur, was eine Reaktion braucht:** offene
Widersprüche als Karten mit „Gesagt“ und „In den Unterlagen“, die entscheidende
Zahl in Überschriftengröße, rot für das Gesagte und grün für die Unterlagen, in
Zitat und Fundstelle noch einmal markiert. Alles andere (Hinweise, Bestätigtes,
Bewertetes) ist eine Zeile je Aussage unter ihrem Punkt und klappt an der Stelle
auf. Die vier Zähler der Tafel sind zugleich der Filter. Aussagen ohne Fund
erscheinen nur, wenn man ihren Zähler wählt. Kommt ein Widerspruch dazu, während
weiter unten gelesen wird, springt nichts: Eine Marke am unteren Rand führt
nach oben.

Wer spricht, steht während der Sitzung immer in der Tafel, auch als „Kein Name
erkannt“. „Ändern“ klappt die Auswahl darunter auf: zuerst wer angekündigt ist
und wer zuletzt sprach, dann Sitzungsleitung und Gast, dann alle mit Suche. Ein
Tipp setzt den Namen und schließt; einen Speichern-Knopf gibt es nicht.

## 8. Anti-Patterns

Keine Lotti-Sprechblase außerhalb der Anstupser-Grenzen (§ 5) und des
Sitzungskopfs samt Mitlesen (`lotti-satz.tsx`, gerechnete Sätze, Plan 8.1) · kein Zähler
oder Abzeichen am geschlossenen Lotti-Knopf ·
keine Anführungszeichen um Paraphrasen · keine Stimm-/Abstimmungsgrafiken ·
kein Signal-Orange als Flächenfarbe (Ausnahme: Neuigkeiten-Kacheln, § 2) · keine Parteifarben-Flächen (Ausnahmen:
Stichwahl-Karte und ihr Aufleuchten, Wahl-Ebene der Stadtkarte, s. § 2) · kein Emoji
im UI-Text · keine gerahmten Button-Reihen unter Antworten (stille Icons) ·
Bricolage nie im Fließtext · Externes nie wie Beschlüsse stylen · Footer nie
auf der Chat-Seite (Links im Sidebar-Fuß).

**Und keine Selbstvergewisserung.** Dass unsere Zahlen stimmen, ist kein
Seiteninhalt. Eine Tabelle, in der acht Jahre lang zweimal dieselbe Zahl und
daneben „unter 1 Tsd. € Unterschied" steht, beruhigt uns und erklärt
niemandem etwas („du musst nicht beweisen anhand von einer Tabelle, dass
deine Zahlen richtig sind", Tim 16.08.). Die Prüfung gehört in Tests und in
die Technik-Doku und bleibt dort auch bestehen; auf die Seite gehören die
**Quelle** (welches Dokument, welcher Abschnitt, Link aufs Original), der
Hinweis, wenn eine Zahl **unsere Rechnung** ist, und die **Grenzen** dessen,
was sie hergibt. Das ist der Unterschied zwischen quellen-ehrlich (§ 1) und
selbstbezogen.

### Widgets auf „Heute“

Die Seite setzt eigenständige Bausteine zusammen: Web `HeuteWidget`, iOS
`RatsWidget` geben Kopf, Inhalt und optionalen Abschluss vor. Die Überschrift
darf umbrechen. Daten, Lade- und Fehlerzustände sowie Aktionen gehören in den
jeweiligen Baustein; die Seite bestimmt Platz und Reihenfolge. Stabile Kennungen
(etwa `seit-besuch`) bereiten eine spätere persönliche Auswahl vor. Eine
Auswahl oder Sortierung der Widgets gibt es derzeit noch nicht.

Alle sieben Web-Widgets verwenden `HeuteWidget`: Rückblick, Zahl, Bericht,
Woche, Viertel, Verlauf und Fundstück. Der Kopf hat links ein Lucide-Icon (20 px),
daneben Bricolage 16/700, darunter eine durchgezogene Trennlinie. Kopf und
Inhalt haben 16 px seitlichen und 12 px vertikalen Abstand; der optionale
Abschluss hat 16 × 8 px. Zwischen Karten liegen 16 px. Keine eigenen
Kartenfarben, Kopf-Polsterungen oder rechts stehenden Ersatz-Icons; Farbe
hebt einzelne Informationen hervor, etwa die Kennzahl. Inhalt folgt den
Leserollen: Titel 16, Hinweis 14, Metadaten 13 — als rem.

`HeuteWidgetGrid` bietet ab ausreichender Rasterbreite zwei Spalten.
`size="normal"` belegt eine, `size="wide"` beide. Die Größen sind zunächst
Vorgaben im Seitenlayout; es gibt noch keine persönliche Größenauswahl.
Die Karte misst ihre **eigene Inhaltsbreite**, relativ zur Schriftgröße:
unter 28 rem `compact`, ab 28 rem `standard`, ab 56,25 rem `expanded`.
`useWidgetDetail()` bzw. die Render-Funktion des Inhalts liefert diese Stufe.
Eine breite Vorgabe auf dem Telefon bleibt kompakt. Kein fester Höhenrahmen,
der große Schrift abschneidet.

Größe verändert den Inhalt: Die Woche zeigt ein/zwei/drei Punkte je Sitzung
und breit zusätzliche Erläuterungen; weitere Punkte bleiben aufklappbar.
Wochentag und Datum stehen als kompakter Zweizeiler untereinander. Die
Datumsspalte ist 3,5 rem breit, mit 0,75 rem Abstand zu den Sitzungsinhalten.
Mobil bilden Datum und Gremium eine Kopfzeile, die Punkte nutzen darunter
die volle Breite. Nur horizontale Sitzungstrenner, keine seitliche Linie
oder dekorativen Aufzählungspunkte.
„Mein Viertel“ zeigt pro gewähltem Viertel die jüngste belegte Entwicklung:
Vorhaben, kurze Erklärung, Stand und ausdrücklich, **was** zuletzt im Rat
war — Datum, Gremium und der Kernsatz des jüngsten Beschlusses (vom Server
als `latest_update`; am selben Tag geht ein Beschluss einer Kenntnisnahme
vor), verlinkt auf die Beschlussseite. Ein Datum allein ließ offen, was das
Update war (Tims Befund 08.11.2026). Der Stand steht als Weg aus fünf
Segmenten (Idee, Planung, Beschluss, Bau, Fertig) in der Farbe der
Kartenpunkte; beschriftet erst ab 24 rem eigener Breite, schmaler nennt
eine Zeile darunter nur die erreichte Stufe. „Abgelehnt“ liegt neben dem
Weg und bleibt ein Abzeichen. Hat ein Viertel mehrere Vorhaben, blättern
stille Pfeile im Kopf („‹ 1 von 2 ›“ — das Wort „Vorhaben“ nur für den
Screenreader, sichtbar machte es den Kopf schwer), die jüngste Beratung zuerst.
Eine Beratung in den nächsten 14 Tagen bekommt Vorrang: Sie steht als
getönte Zeile über dem Vorhaben und führt direkt zum Tagesordnungspunkt.
Das Indexdatum ist kein Neuigkeitsdatum. Zahlen heißen immer „Vorhaben“. Kompakt zunächst zwei Viertel, sonst drei,
weitere auf Knopfdruck; die jüngsten Ratsstände zuerst. Breit stehen die
Viertel nebeneinander, schmal untereinander. Ortsnamen als leiser Kicker,
Vorhabentitel als Hauptinformation, Stand als kleines beschriftetes Abzeichen.
Details erst für sichtbare Viertel laden; sie teilen den Cache der Stadtkarte.
Der Verlauf zeigt kompakt drei Einträge mit Nachladen, breit bis zu fünf
mit längeren Titeln. Das Fundstück ergänzt breit die vollständige Erzählung
und Quellenangaben. Nicht jede Kennzahl braucht künstlich mehr Information,
nur weil Platz da ist. Die beiden kompakten Überblickskarten stehen vor der
breiten Woche; weitere Widgets folgen im selben Raster.

„Aus dem Rat“ ist der Bericht vom Abend einer Ratssitzung
(`sitzungsbericht-widget.tsx`, seit 12/2026). Die Karte steht nur in den fünf
Tagen nach der Sitzung, breit, hinter den beiden kompakten Karten und vor der Woche:
erst was war, dann was kommt. Sonst entfällt sie ohne Skelett — an den meisten
Tagen gäbe es nichts, dem es Platz hielte. Oben die Überschrift mit dem
KI-Stern, darunter die gewählten Punkte: Stichwort als Link zum Punkt in der
Sitzung, die Nummer leise daneben, das vorläufige Ergebnis als gestrichelter
Chip der Sitzungsseite, dann der Text. Parteinamen im Text tragen ihren Punkt.
Ab `expanded` stehen die Punkte zweispaltig. „Weitere Punkte (n)“ klappt die
übrigen Punkte in der Reihenfolge der Tagesordnung auf, am Ende „Nicht
behandelt“. „vorläufig“ steht im Kopf neben dem Datum; eine Hinweiszeile gibt
es nicht. Nur der allererste Bericht stellt sich vor: ein Kasten über der
Überschrift in der Farbe, die „Neu“ in der App schon hat (Signal-Tint und
-Rahmen wie das neu errungene Abzeichen), darin die Marke „NEU“ (Bricolage
15/800, Signal-Fläche), eine Überschrift und ein Satz. Er geht mit der Karte.

**Anordnung mit Schalter `heute-neu`** (12/2026): Im Kopf steht statt des
Signal-Knopfs ein Eingabefeld (48 px hoch, Funken vorn, Senden in Signal), am
Telefon über die volle Breite, sonst neben der Begrüßung. Der Rückblick ist
breit, seine Listen haben dort zwei Spalten; dann Bericht und Woche, „Große
Themen“ als Bildkacheln ohne Kasten, danach „Zahl der Woche“ und Fundstück als
gleich hohes Paar. Neben einer Karte, die aufklappt, steht keine kurze: Dort
entstünde ein Loch. Ab `ultra` stehen zwei Spalten: links das Eigene (Rückblick,
Bericht, Viertel, zuletzt angesehen), rechts die Stadt, auch ohne Woche. „Neu bei Ratslotse“ ist ab dem zweiten Besuch eine Zeile
(Vorschaubild 64 × 48, Titel, „Ansehen“, ×), beim ersten immer groß.

**Der Rückblick mit Schalter `heute-neu`** (`components/today/review.tsx`,
27.12.2026): Vorher standen drei getönte Kästen mit großer Zahl, Pfeil und einem
Haken je Zeile da („man weiß nicht, wo man hingucken soll“, Tim). Jetzt gilt:

- Links „Zu deinen Themen“, rechts „Neu aus den Sitzungen“ (1,2 : 1, Lücke
  36 px), ab 42 rem eigener Breite nebeneinander, darunter untereinander. Keine
  Kästen, keine Zahlen in den Köpfen, keine Pfeile. Der Zeitraum steht im Kopf
  der Karte, am Telefon unter dem Titel (`metaBelow`).
- Jede Zeile beginnt mit einer Fläche von 58 px: beim Beschluss das Bild seines
  Themas, sonst das seines Themenfelds (`public/gremien`), bei der Sitzung die
  blaue Datumskachel (`DateTile tinted`). Daneben Titel 16/600 in höchstens zwei
  Zeilen, darunter eine Zeile 13. Bei sehr großer Schrift steht beides untereinander.
- Dieselbe Sache aus Ausschuss und Rat ist **eine** Zeile. Der Titel ist die
  Kurzfassung (`seo_title`), wo es eine gibt.
- Der Ergebnisstreifen hat einen Strich je Beschluss: grün, orange, rot. Der
  Satz darunter nennt jede dieser Farben; alles andere ist grau.
- Drei Zeilen je Seite, der Rest hinter „n weitere …“. Steht nur eine Seite da,
  nimmt sie beide Spalten und zeigt vier. Eine Zeile mehr steht gleich da.
  Aufklappen hängt nur an: Die Zeilen darüber bleiben stehen, nur die neuen
  blenden ein (Tim, 27.12.2026).
- Weg kommt alles auf einmal, mit „Alles gesehen“; „Wieder einblenden“ holt es
  zurück. Haken an einzelnen Zeilen gibt es nicht mehr.

Die folgenden Absätze zu Kästen, Arten und Gremien gelten nur noch ohne den Schalter.

„Seit deinem letzten Besuch“ ersetzt die frühere Themen-Karte auf Heute.
Der Rückblick zeigt allgemeine Ergänzungen, unabhängig von Abos: neue und
geänderte Tagesordnungen sowie erstmals ergänzte Protokolle mit Ergebnissen.
Beim ersten Besuch heißt er „Dein erster Rückblick“ und nennt ausdrücklich
sieben Tage — nicht „Neu bei Ratslotse“, so heißt die Release-Karte im
Hinweis-Slot darüber (bis 10/2026 standen beide Überschriften untereinander). Der Zeitraum bleibt während eines Besuchs stabil, auch beim Nachladen;
ein neuer Besuch beginnt nach 30 Minuten ohne sichtbare Nutzung.

Hierarchie: Zeitraum → höchstens drei aufklappbare Arten → Gremien → Sitzungen.
Tagesordnungen erscheinen nur für Sitzungen ab heute; ältere Protokolle bleiben
relevant. Neue Tagesordnungen und Änderungen derselben Sitzung zählen nicht
doppelt. Protokolle zeigen die jüngste Sitzung zuerst, Tagesordnungen den
nächsten Termin. Auch bei monatelanger Abwesenheit bleibt die Übersicht
eingeklappt. Je Art erscheinen zunächst vier Gremien, je Gremium drei
Sitzungen; weitere werden auf Wunsch geöffnet bzw. nachgeladen. Bei nur einer
Sitzung führt das Gremium direkt zum Inhalt. Die Datenspanne hält nachträglich
importierte Archiv-Protokolle von vermeintlich aktuellen Sitzungen unterscheidbar.
Der Fokus folgt beim Nachladen der ersten neuen Sitzung. Keine Tags und keine
konkurrierende zweite Themen-Karte.

Animationen erklären Zustandswechsel: neue Zeilen blenden über 220 ms mit
vier Pixeln Bewegung ein, Hover hebt die Zeile leicht hervor und bewegt nur
den Richtungspfeil. Reduzierte Bewegung schaltet diese Effekte aus. Große
Schrift darf mehr Höhe beanspruchen; Metadaten und Aktionen bleiben lesbar.
Ein Ladefehler erhält vorhandene Inhalte und bietet Wiederholen; er wird
niemals als „keine Neuigkeiten“ dargestellt.

Solange ein Widget lädt, steht es schon mit Kopf und einem **formgleichen
Skelett** da — Rückblick, Zahl und Woche ahmen ihre Zeilen nach, die Woche
mobil als Kopfzeilen, breit als Leiste. Der Inhalt blendet danach nur ein
(`.inhalt-auf`, ohne Anheben). Vorher erschien die Woche erst mit ihren Daten
und schob alles darunter weg; die Zahl wuchs von einem 40-px-Balken auf das
Vierfache (Tims Befund 01.10.2026: „ploppt auf“). Ein Widget, das ohne Daten
ganz entfällt (Woche ohne Sitzungen, Fundstück), zeigt das Skelett nur,
solange die Antwort aussteht.

### KI-Stern statt Hinweiszeile (seit 11/2026)

Ein automatisch erstellter Text trägt **am Text selbst** einen kleinen
Funken in Signal-Orange (`components/ki-stern.tsx`). Beim Überfahren, auf dem
Telefon beim Antippen, sagt er, woher der Text kommt und was verbindlich ist.
**Keine Hinweiszeile darüber oder darunter** („Kurzfassungen sind
automatisch …“): Sie wiederholt sich auf jeder Seite und wird überlesen (Tims
Entscheidung 12.11.2026). Die Hover-Karte bleibt kurz, ein bis zwei Sätze.
Der Stern hängt am letzten Wort und rutscht nie allein in eine neue Zeile; die
Fläche zum Antippen ist 24 px, das Zeichen darin bleibt klein (12/2026).

**Viele gleichartige Sätze in einer Liste: ein Stern an der Überschrift.** Die
Inhaltssätze der Unterlagen (je Dokument ein automatischer Satz) tragen ihn
nicht in jeder Zeile — beim Haushaltsentwurf wären es 30 Funken in einer Liste.
Der Stern steht einmal an der Listenüberschrift, seine Karte sagt, welche Sätze
gemeint sind (11/2026).

