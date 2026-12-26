# Grafik-Baukasten (`components/grafik/`)

Eine Komponente je redaktioneller Form (Boards GB-00–GB-15). Seiten
**komponieren** Grafiken aus diesem Ordner — sie zeichnen nicht selbst.
Diese Datei ist die Kurzfassung des Vertrags; die Artboards zeigen die
Anwendung, `DESIGNSPRACHE.md` bleibt Pflichtlektüre.

## d3: Rechner ja, Renderer nein

Installiert sind genau vier kopflose Pakete (~15–25 KB gz zusammen):

| Paket | Wofür |
|---|---|
| `d3-scale` | Skalen + `ticks()` für Achsen (Band, Linear, Time) |
| `d3-shape` | Linien/Flächen/Kurven — `defined()` bricht Linien an Lücken |
| `d3-array` | `cumsum` (Wasserfall), `bisectCenter` (Ableseleiste) |
| `d3-hierarchy` | `treemapSquarify` (Kachelfläche, s. `kachelflaeche.ts`) |

Gratis dabei (Abhängigkeiten, offiziell nutzbar): `d3-interpolate`
(Zahlen-Tweens mit rAF, ≤300 ms) und `d3-time` (Monats-/Jahres-Ticks).

**Verboten — nicht installieren, nicht importieren:**

- **`d3` (Gesamtpaket)** — wir nehmen vier Rechner, nicht den Kosmos.
- **`d3-selection` / `d3-transition` / `d3-axis`** — imperatives DOM neben
  React = zwei Wahrheiten über den Baum. React rendert, CSS animiert,
  Achsen bauen wir aus `scale.ticks()`.
- **`d3-zoom` / `d3-brush` / `d3-drag`** — unsere Charts zeigen immer
  ALLES (31 Jahre, 22 Säulen); der einzige Regler ist ein natives
  `input[range]`.
- **`d3-sankey` / `d3-chord`** — Quer-Bänder behaupten Zuordnungen, die
  der Haushalt nicht hergibt (keine Einnahme „gehört" zu einer Ausgabe,
  GB-07). Das Flussbild endet in EINEM Topf.
- **`d3-force`** — wackelig und nicht-deterministisch; 15 Knoten mit
  Formen-Chips sind lesbarer.
- **`d3-format` / `d3-time-format`** — deutsche Zahlen macht `Intl`
  besser: `components/grafik/format.ts` benutzen, sonst nichts.
- **`d3-scale-chromatic`** — fremde Farbrampen; unsere zwei Rampen +
  Signal-Orange sind Gesetz. (Analyse → Trends färbt nach Themenfeld mit den
  Tokens `--field-*`, Designsprache § 2; im Haushalt gilt das nicht.)

Merksatz: **Rechner (Skalen, Formen, Hierarchien, Suche, Interpolation)
nehmen, Renderer und Regisseure (selection, transition, zoom, force)
liegen lassen** — genau an der Naht, an der React übernimmt.

## Daten-Vertrag (`daten.ts`)

Reihen sind `{jahr, wert}`, Listen `{label, wert}`. **Lücken sind Daten**:
`{jahr: 2019, fehlt: "Grund"}` steht IN der Reihe. Jede Komponente rendert
sie beschriftet (`<LueckenFeld>`), keine interpoliert — `vorhanden()` ist
das `defined`-Prädikat für d3-shape, damit Linien an Lücken abreißen.

**Eine Lücke ist nicht dasselbe wie ein Stillstand.** Wo zwischen zwei
Punkten nichts fehlt, sondern nichts passiert ist — ein Hebesatz gilt, bis
der Rat ihn ändert —, gehört keine Lücke in die Reihe, sondern
`<Zeitreihe treppe>`: Der Wert hält bis zum nächsten Punkt und springt dort.
Beides sind Formen desselben Vorsatzes, nichts zu erfinden; die gerade
Verbindung dazwischen wäre in beiden Fällen die einzige Lüge.

## Die gemeinsamen Teile (GB-00)

| Baustein | Datei | Rolle |
|---|---|---|
| `<BelegChip>` | `beleg-chip.tsx` | Pflicht-Slot jeder Grafik: jede Zahl trägt ihren Beleg. Re-Export des Quellen-Systems (`components/haushalt/quelle.tsx`) — Grafiken nehmen ihn als Slot (`beleg?: ReactNode`), die SEITE wählt die Quelle (sie kennt ihren `Quellenkontext`). |
| `<LueckenFeld>` | `luecken-feld.tsx` | Eine Lücke mit Grund und Datum. Rendert die GRAFIK, nie die Seite. **Nie einklappbar.** |
| `<Ableseleiste>` / `<Ablesekarte>` | `ablesen.tsx` | Ersetzt Tooltips überall: Desktop Hover, mobil sticky Tap-Wertzeile, immer Pfeiltasten (`useAblesen` + `AbleseFlaeche` + `Ableseleiste`). Zeigt IMMER eine Stelle, nie leer. Seit 02.09. rendert die Leiste die **Ablesekarte**: Farbmarke, Name, Zusatz, Hauptzahl in Bricolage mit Einheit darunter, Nebenwerte klein, optional Anteilsbalken und Anmerkungszeile — EINE Karte für alle Grafiken (Kachelfläche nimmt sie direkt). Die Führung der `AbleseFlaeche` gleitet zur Stelle (`.gb-fuehrung`) und legt ein blasses Band hinter das gewählte Jahr. |
| `<Einordnung>` | `einordnung.tsx` | Der Satz unter der Zahl: `satz`, `gemessen` („7 von 8 Jahren"), `nichtAussagen` („Was diese Zahl nicht sagt"). **Nie einklappbar, nie abgeschnitten.** |

**Pflicht-Props:** Wo der Karten-Vertrag `einordnung` (Hantel,
Beteiligungen), `nichtAussagen` (Kassenzettel/Pro-Kopf) oder `gemessen`
(Zeitstrahl) führt, sind das Pflicht-Props der Grafik — eine Hantel ohne
Erklärsatz kompiliert nicht. Gerendert werden sie über `<Einordnung>`.

## Bisher gebaute Grafiken

Für Tages- und Wochenverläufe im Admin-Bereich gibt es zusätzlich
`AdminVerlauf` (`admin-verlauf.tsx`): Balken oder kumulierte Linie mit
Datumsachse, Nullbasis, gemeinsamer Ableseleiste und vollständiger Tabelle.
`days` und `values` kommen aus derselben Serverreihe; `weekly` bezeichnet
Siebentageszeiträume mit dem gelieferten Enddatum. `extras` ergänzt die
Ableseleiste und Tabelle um weitere Zahlen desselben Tages, etwa den heutigen
Bestätigungsstand von damals angelegten Konten. Null bleibt ein Balken ohne
Höhe; eine leere Reihe wird ausdrücklich als fehlender Verlauf beschriftet.

| Grafik | Datei | Vertrag (Kurzform) |
|---|---|---|
| `<Zeitreihe>` (GB-01) | `zeitreihe.tsx` | Linien-Zeitreihe: `reihe: JahrPunkt[]` · `einheit` · `titel?` (Kopfzeile mit gemessener Menge) · `zweitreihe?` (dünn, gestrichelt, breit am Endpunkt beschriftet) · `annotationen?` (ⓘ im Bild, `kurz?` daneben, Text IMMER darunter) · `spruenge?` (größter Anstieg/Rückgang, GERECHNET, Signal-Orange als Differenz-Marke — nie über eine Lücke hinweg) · `vorjahresdifferenz?` (Zeile in der Ableseleiste) · `tabelle?` (alle Werte zum Abschreiben) · `umschalter?` (kontrolliert, mobil full-width). `treppe?` (der Wert gilt bis zum nächsten Punkt und springt dort, `curveStepAfter`) · `d3-shape` mit `defined(vorhanden)` bricht die Linie an Lücken — Interpolation ist im Code unmöglich. Direktbeschriftung sparsam (Endwerte, größte Differenz), Rest über die Ableseleiste; Achse `d3-scale` nice ticks, mobil nur Dekaden. Einsatz: Schulden, Hebesatz-Treppe (Steuer-Steckbrief). |
| `<ZeitreiheMini>` (GB-01 mini) | `zeitreihe.tsx` | Karten-Sparkline: gleiche `defined()`-Lückenbrüche, Endpunkt-Beschriftung bleibt auf jedem Gerät (H4-11), Nulllinie bei Vorzeichenwechsel, `role="img"` mit ganzem Satz. Ohne Achsen und Ableseleiste — die große Kennzahl daneben ist die Auskunft. |
| `<NahtSaeulen>` (GB-02) | `naht-saeulen.tsx` | `jahre {jahr, teile[] \| fehlt}[] · naht? {zwischen, text} · gruppierungMobil · einheit`. Zwei Farbwelten links/rechts der Naht (aus-/ein-Rampe), erzwungen — keine Farb-Props. Stapel bündeln nach Größe (Desktop 3, mobil 2 Gruppen), die Ableseleiste trennt ALLE Arten. Trägt eine Reihe nur EINE Art je Jahr, fällt die Zeile „insgesamt" weg (sie stünde sonst zweimal dieselbe Zahl) und die Legende nennt statt der Arten die beiden Abgrenzungen. Lücken: volle Säule + `<LueckenFeld>`, von der Komponente gerendert. Keine Rechnung über die Naht. Die Jahresachse beschriftet immer das letzte Jahr und lässt ein Rasterjahr direkt davor weg (bei 54 Säulen stand dort sonst „2425"). Einsatz: Gebaut, Übersicht (lange Ausgabenreihe). **Seit 02.09.:** Säulen wachsen beim Aufbau von unten, links nach rechts versetzt (`gb-saeule-auf`); ist eine Stelle gewählt, treten die übrigen Säulen zurück (`gb-segment`); der Endwert trägt breit seine Einheit. |
| `<RanglisteSchiene>` (GB-03) | `rangliste-schiene.tsx` | `zeilen {label, wert, hervorgehoben?, zusatz?}[] · schiene ("null-bis-max" \| [min, max]) · einheit · mittelmarke?`. Schiene immer sichtbar (Null-Basis); `hervorgehoben` findet, bewertet nie — eine Grün/Rot-Prop existiert nicht. Mobil wandert das Label über den Balken (eingebaut, kein Prop). Einsatz: Investitionen (mobil, via Treemap). **Seit 02.09.:** Balken wachsen beim Aufbau von links (`gb-balken-auf`), Zeile unter dem Zeiger als Spotlight (`gb-zeile`), Werte in Inter-Tabellenziffern, die hervorgehobene Zeile in Bricolage mit „hier"-Marke. `components/haushalt/staedtevergleich.tsx` ist ihr Zwilling und fährt dieselben Regeln. |
| `<Gegenbalken>` (GB-04) | `gegenbalken.tsx` | Ein oder zwei 100-%-Leisten auf **einer** `basis` — asymmetrische 100 % sind nicht konstruierbar. `restLabel` benennt die Lücke zur Basis (Schraffur + Signal), `marke` den Differenz-Strich. Segmente < 10 % nie im Balken beschriftet; verbindlich ist die Legende darunter. `SegmentText` (gemessene Beschriftung) exportiert auch für den Tafel-Gegenbalken (`components/haushalt/gegenbalken.tsx`). Einsatz: Pflicht, Bereichs-Steckbrief (Kopf-Tafel). **Seit 02.09.:** Segmente wachsen beim Aufbau von links nacheinander (`gb-balken-auf`), Segment und Legendeneintrag heben sich gemeinsam (`gb-segment` / `gb-zeile`, beide Richtungen, Legende als fokussierbare Knöpfe ohne Klick-Folge), `SegmentText` setzt ab 180 px gemessener Breite 12,5 px. |
| `<Hantel>` (GB-05) | `hantel.tsx` | `zeilen {label, plan, ist, einordnung}[] · massstab ("prozent" \| "betrag") · sortierung ("abweichung" Default \| "alpha") · schwelle?`. `einordnung` ist Pflicht-FELD — eine Hantel ohne Erklärsatz kompiliert nicht (`null` = „Quelle erläutert nicht", ausgeschrieben). Verbindung immer Orange, Punkte nie farbcodiert; Achse trägt ihre Einheit selbst. Verallgemeinert aus der früheren `components/haushalt/hantel.tsx` — deren Kopfkommentar (Abweichungs-Achse, keine Log-Skala, **keine Bewertungsfarben**) ist mitgewandert und bleibt die Referenz des Bereichs. Einsatz: Plan-Ist, Bereichs-Steckbrief. **Seit 02.09.:** Strecken wachsen beim Aufbau aus der Null (Ursprung je Richtung), Punkte gleiten beim Maßstab-Wechsel (`gb-lage`), Zeile unter dem Zeiger als Spotlight (`gb-zeile`), Abweichung in Bricolage 15 px, Namen zweizeilig statt abgeschnitten, `href` je Zeile macht den Namen zum Link. |
| `<Waffel>` (GB-06) | `waffel.tsx` | `gesamt · proQuadrat · markiert {anzahl, grund, stichtag} · einheit · grundLabel`. Markierung immer Signal-**Umriss**, nie Fläche; Stichtag und Rundungszeile rendert die Komponente. 14 Quadrate je Reihe, mobil 10 à 13 px (CSS `.gb-waffel`). Nicht interaktiv, `role="img"`. Einsatz: Personal. |
| `<Flussbild>` (GB-07) | `flussbild.tsx` | Quellen → **ein** Topf (→ Empfänger). Bewusst KEIN Sankey — kein Band überquert die Mitte, `d3-sankey` bleibt draußen. Mobil kippt es senkrecht (Listen-Fassung, eingebaut); kleine Posten bündeln sich in einen aufklappbaren Sammelposten, Differenz-Bänder nie. Daten und Skala liefert die Seite (Haushalts-Adapter: `components/haushalt/flussbild.tsx`). Einsatz: Übersicht, Einnahmen (geplant). |
| `<RankingLinks>` (GB-03, verlinkt) | `ranking-links.tsx` | `rows {key, label, value, amount, color, href?, note?}[] · max · visible? (5) · allLabel · restLabel? · active?`. Die Rangliste, deren Zeilen irgendwohin führen: Name links, Betrag rechts, Balken darunter; ab 576 px Containerbreite alles in einer Zeile (CSS, nichts gemessen — die Haushaltsseiten werden fertig ausgeliefert). Die Seite gibt den fertigen Betrag und den Ton mit, `value` ist der genaue Wert. Ab der sechsten Zeile hinter einem Knopf, der die Summe des Rests nennt; die Zeilen bleiben als `hidden` im Dokument. Einsatz: Anzeigetafel der Haushalts-Übersicht am Handy. |
| `<Treemap>` (GB-08) | `treemap.tsx` | `knoten {key, name, value, gruppe, zusatz?}[] · farbe(gruppe) · textFarbe?(gruppe) · buendelnAb · treffer? · aufRest? · nomen? · flaecheLabel? · verworfenSatz? · anteil?`. Fläche ∝ Gesamtsumme (Geometrie in `kachelflaeche.ts`, zur Laufzeit), Rest-Kachel ist Pflicht, **wo gebündelt wird** (neutral schraffiert — gebündelt ist keine Lücke); zerlegt die Fläche eine geschlossene Liste, rechnet die Seite den Schnitt mit `buendelGrenze()` und gibt `restZusatz` (die Aufzählung der gebündelten Posten — steht in Ablesekarte, Legende und Mobil-Zeile) sowie `anteil` mit, dann nennen Kacheln und Ablesekarte den Prozentwert. **Die Schrift folgt der Fläche** (`textstufe`, seit 02.09.): groß = Bricolage 28 px mit Einheit und Anteil, mittel 18 px, klein die 11-px-Zeile; die Einheit steht auf jeder Kachel mit Platz (`traegtEinheit`). **Die Rest-Kachel klappt auf** (ohne `aufRest`, bis 40 Posten): Sie wächst zur Mappe über die ganze Fläche, die gebündelten Posten liegen als Kacheln darin, das Kopfband trägt Rückweg und Summe, jeder Anteil misst weiter am Ganzen; Escape schließt. Mit `aufRest` (Investitionen: Tausende) führt sie stattdessen in die Suche. **Bewegung:** einmalige Staffel beim Aufbau, Lage/Maß als Übergang beim Jahrgangswechsel, Spotlight unter dem Zeiger (`.kf-*` in `globals.css`, reduced-motion still). Die **Ablesekarte** unter dem Bild (Farbmarke, Name, Zusatz, Summe, Anteilsbalken) zeigt die aktive Kachel und ohne eine die Gesamtsumme — nie eine Leerstelle. `textFarbe` ist Pflicht auf einer Karte: `--hh-seg-text` trägt nur das laute Ende der Rampe, den Rest sagt `rampenText()`. Die Wörter (`nomen`, `flaecheLabel`, `verworfenSatz`) kommen von der Seite — die Vorgaben sind der Investitionen-Fall. Nur positive Werte; Verworfenes steht als Satz. Unter 520 px Containerbreite rendert sie selbst eine `<RanglisteSchiene>` — gleiche Daten, gleiche Sortierung (H4-A). Einsatz: Investitionen-Explorer, Herkunftsseite des Flussbilds. |

| `<PunkteBilanz>` (GB-09) | `punkte-bilanz.tsx` | `zeilen {fraktion, farbe?, gremien {fa {ein, durch}, rat {ein, durch}}}[] · beleg?`. Verhandlungsbilanz: jeder Punkt eine Abstimmung über eine Änderungsliste, gefüllt = fand Mehrheit. **Fairness als API**: keine Prozent-Prop, Sortierung alphabetisch FEST in der Komponente, Punktgröße 11 px erzwungen, Fraktionsfarbe nur als 8-px-Identitätspunkt. Mobil je Fraktion eine Karte mit FA/RAT-Zeilen. Einsatz: Streit. |
| `<KettenMatrix>` (GB-10) | `ketten-matrix.tsx` | Feststellung × Jahr: `ketten` · `jahre` · `lueckenJahre` (rendern in JEDER Zeile + als `<LueckenFeld>` ÜBER der Matrix) · `marken` = Legende **aus der Quelle**, nie geraten. B/WB Signal-Orange (Abweichungs-Kategorie), H Rampen-Blau, K neutral. Mobil Karten-Liste mit Chip-Zeile, nie horizontal scrollen; Tastatur ↑/↓ je Kette, Enter klappt den Wortlaut (`detail`) auf. |
| `<Zeitstrahl>` (GB-11) | `zeitstrahl.tsx` | `stationen {label, von, bis?, gemessen, offen?, ungefaehr?, href?}[] · heute · termin? {label, datum, quelle: "kalender"}`. Liegender Verfahrens-Strahl (`scaleTime`, d3-time-Ticks) mit „Sie sind hier"-Pin. `gemessen` ist Pflicht je Station — der Strahl behauptet nichts Ungezähltes; `ungefaehr` = Lage aus früheren Jahrgängen gemessen („≈"), `termin` nur aus dem Ratskalender. Unter 744 px kippt er senkrecht, Pin und Termin sortieren sich als eigene Einträge ein (H4-A). Einsatz: Jahr. |
| `<SlopePaar>` (GB-12) | `slope-paar.tsx` | `paare {label, vorher, nachher, hervorgehoben?}[] · bruchLabel (Pflicht) · vonLabel · bisLabel · einheit`. Ein Slope über einen Systembruch ohne Label ist nicht baubar; „unverändert" wird ausgeschrieben, nie als flache Linie versteckt. Mobil automatisch Delta-Liste, der Bruch bleibt Trennzeile. Einsatz: Vergleich (Grundsteuer-Sprung). |
| `<Kassenzettel>` (GB-13) | `kassenzettel.tsx` | `posten` · `teiler` (Bezugsgröße + Stichtag + Quelle, sichtbar **unter** dem Zettel) · `bezahltMit` · `nichtAussagen` (**Pflicht** — der Bon reist nie ohne seinen Kasten). Rundungszeile automatisch. Einsatz: Übersicht (Pro-Kopf-Bon). |
| `<Wasserfall>` (GB-14) | `wasserfall.tsx` | `schritte {label, wert, art: start·abzug·ergebnis}` — Abzüge hängen per `cumsum` (d3-array) an der Laufsumme, kein „schwebender Balken" von Hand. Eingebaute Summenprobe meldet Rechenfehler der Seite; das Ergebnis ist nie rot (Zuschussbedarf ist Daseinsvorsorge). Einsatz: derzeit keiner — der Bereichs-Steckbrief zeigt seine Rechnung seit 24.08.2026 als GB-04 auf der Kopf-Tafel („dass ein Abzug an der Laufsumme hängt, muss man wissen", Tims Befund; die Form bleibt für Rechnungen mit MEHREREN Abzügen, wo GB-04 nicht trägt). |
| `<VorzeichenSaeulen>` (GB-16) | `vorzeichen-saeulen.tsx` | `categories · kinds? (actual·forecast·plan·financial_plan·null) · series {name, values}[] · stacked? · highlight? · unit · label`. Säulen über und unter einer betonten Nulllinie; jede Säule trägt ihre **Art** sichtbar — Ist voll, Prognose schraffiert, Plan hell mit Rand, Finanzplanung am hellsten —, damit ein Planwert nicht wie ein Ergebnis aussieht. Die Art setzt der Server. Plus in der Hafenblau-, Minus in der Schiefer-Rampe, **keine Bewertungsfarbe**; Signal-Orange nur als Marke unter den Kategorien, von denen der Satz spricht. `ArtLegende` zeigt nur die vorkommenden Arten. Einsatz: Was der Haushaltsentwurf zeigt (Punkt-Seite). |
| `<Bruecke>` (GB-17) | `bruecke.tsx` | `start · steps {label, value}[] · end · unit · label`. Wie man von einem Wert zum anderen kommt, Schritte mit Vorzeichen, Summen auch unter null — was der Wasserfall (nur Abzüge) nicht trägt. Schritte hängen per `cumsum` an der Laufsumme; geht die Brücke nicht auf, sagt die Grafik das. Einsatz: Was der Haushaltsentwurf zeigt. |

## Bewegungs-Grammatik (`.gb-*` in `app/globals.css`)

Drei Regeln, die jede Grafik gleich fährt (seit 02.09., aus der Kachelfläche
verallgemeinert). Der globale `prefers-reduced-motion`-Block legt alles still.

1. **Einmalige Staffel beim Aufbau** (H5-07: keine Schleife). `gb-auf`
   (einblenden + leicht wachsen), `gb-einblenden`, `gb-zeichnen` (Linie von
   links nach rechts, braucht `pathLength={1}` am Pfad), `gb-saeule-auf`
   (von unten), `gb-balken-auf` (von links), `gb-schub` (schiebt sich hinter
   einer Kante hervor, runde Enden bleiben rund), `gb-vorhang` (öffnet sich
   gleichmäßig entlang einer Zeitachse; statt `gb-zeichnen`, wo eine Linie
   `non-scaling-stroke` trägt), `gb-tupfen` (Kleinteile bis 40 px). Zahlen, die
   zusammen wandern, führt `lib/use-glide.ts`. Versatz je Element über
   `animationDelay`. Immer `backwards`, nie `both` — `both` hielte
   `transform: none` fest und schlüge jeden Hover-Übergang tot.
2. **Spotlight unter dem Zeiger.** `gb-spot` + `data-schwebt` hebt ein
   Element und gibt ihm einen Schimmer, `data-gedimmt` lässt die übrigen
   zurücktreten — solange der Zeiger auf der Fläche ist. Der Zustand kommt
   aus React, nicht aus `:hover`, sonst gilt er für die Tastatur nicht.
3. **Übergänge statt Sprünge.** `gb-kachel` (Lage und Maß), `gb-fuehrung`
   (Führungslinie zur gewählten Stelle).

Zeitreihe (GB-01) nutzt 1 und 3; sie kann außerdem mit der Seite verbunden
werden (`aktivesJahr` / `onAktivesJahr`, zwei getrennte Werte, damit nichts
kreist — Hebesatz-Treppe ↔ Änderungsliste).

## Kachelfläche (`kachelflaeche.ts`)

Dieselbe Bauart wie `skala.ts`: Was sich nachrechnen lässt, wohnt in einem
kopflosen Modul, damit `scripts/pruefe-kachelflaeche.mjs` es in der CI prüfen
kann. Drei Regeln, die typkorrekt falsch sein können und nur auf einem
Bildschirm auffallen:

- **`QUADRATISCH`** — `treemapSquarify.ratio(1)` statt des goldenen Schnitts.
  Auf φ bekam der kleinste Ertragsposten (1,8 von 788,6 Mio. €) bei 854 px
  Containerbreite eine Kachel von 100 × 5 px; ein 5-px-Streifen liest sich als
  Zeichenfehler, nicht als kleiner Anteil. Gemessen über 520–1200 px, beide
  Datensätze: Splitter unter 10 px 0,20 → 0,00 je Breite, unbeschriftete
  Kacheln 1,56 → 1,47 (Erträge) und 0,54 → 0,16 (Investitionen).
- **`namenszeilen(breite, hoehe)`** — wie viele Zeilen der Name bekommt.
  Ohne sie schnitt `overflow-hidden` mitten im Wort ab („Transferer-" mit
  angeschnittenem „träge" darunter). Jetzt klammert `-webkit-line-clamp` mit
  Auslassungszeichen; vollständig steht der Name in der Ablesezeile und in
  der Legende.
- **`textstufe(breite, hoehe)` / `namenszeilenStufe` / `traegtEinheit` /
  `TEXTMASSE`** — die drei Beschriftungsstufen und ihre Zeilenmaße. Die
  Komponente setzt die Zeilenhöhen aus `TEXTMASSE` als feste Pixel: Ein
  `button` erbt 16 px / 24 px, und ein Zahlenblock, der diese Strebe mitnimmt,
  ist 24 statt 16 px hoch — der Name darüber wurde gestaucht und
  „Abrissmaßnahmen" in der dritten Zeile durchgeschnitten (gemessen 02.09.).
  Die Probe prüft die Treppe (größere Kachel nie kleiner gesetzt), die
  Gleichheit mit `namenszeilen()` auf der kleinen Stufe und dass der größte
  Ertragsposten bei jeder Breite groß steht.
- **`buendelGrenze(werte)`** — ab welchem Rang der Sammelposten übernimmt:
  das größte `ab`, bei dem über die ganze Breitenspanne JEDE Kachel (die
  Rest-Kachel eingeschlossen) ihre Beschriftung trägt. Beide Richtungen können
  schiefgehen: ohne Bündeln stand „Eigenleistungen" (0,23 %) überall
  unbeschriftet da, ein zu später Schnitt macht die Rest-Kachel selbst zum
  Splitter (Rang 8 → 1,4 % → an 75 von 171 Breiten unlesbar). Die Probe prüft
  den Vertrag (beschriftet + maximal), nicht die konkrete Zahl.
- **`rampenText(rampe, stufe)`** — `--hh-seg-text` ist für die Anzeigetafel
  gemacht (Rampe endet bei 69 %). Auf einer KARTE läuft die Rampe bis 90 bzw.
  93 % weiter, und weißer Text landet dort auf fast Weiß: „Krippenausbau 2022"
  stand auf `--hh-aus-8` mit **1,25 : 1**. Die Grenze liegt bei Stufe 1 (ein)
  bzw. 2 (aus), danach `--foreground`; schlechteste Stelle 4,41 : 1 (ein,
  Stufe 1, hell) und 4,30 : 1 (aus, Stufe 3, dunkel) — beides die Mitte der
  Rampe, wo KEINE der beiden Farben 4,5 : 1 erreicht. Die Probe rechnet die
  Tabelle gegen `app/globals.css` nach und verlangt die bessere der beiden.

## Zahlen (`format.ts`)

`Intl.NumberFormat("de-DE")`, gecacht. `deZahl` (feste Nachkommastellen),
`mitVorzeichen` (Differenzen: „+12,4", Null ohne Plus), dazu `deMio` und
`betrag` aus `lib/haushalt`. Kein `toLocaleString` in Komponenten.

## Skala (`skala.ts`)

Zwei Regeln, die `<Zeitreihe>` aus dem Modul holt statt sie selbst zu rechnen —
damit `scripts/pruefe-skala.mjs` sie in der CI nachrechnen kann (Node liest die
`.ts` direkt; die Probe prüft das echte Modul, keine Kopie).

- **`ySpanne(werte, nullbasis)`** — `nullbasis` heißt „die Null gehört ins
  Bild", **nicht** „die Null ist unten". Vorher stand dort `[0, max]`; eine
  Reihe ganz im Minus bekam damit die umgedrehte Spanne `[0, −2,65]` und ihr
  eigenes Minimum lag außerhalb — die Kurve lief oben aus dem Bild. Gemischte
  Reihen brach dieselbe Zeile.
- **`achsenStellen(gitter)`** — Nachkommastellen aus dem **Raster**, nicht aus
  dem `nachkomma` der Reihe. Sonst stünde an der Schuldenkurve „300,0" statt
  „300", und unter einer Million dreimal „0" übereinander.

Beide Fehler waren typkorrekt und nur auf einem Bildschirm zu sehen. Wer hier
etwas ändert, lässt die Probe laufen: `node --experimental-strip-types
scripts/pruefe-skala.mjs`.

## Farben & Motion

- Nur die Rampen-Tokens `--hh-ein-*` / `--hh-aus-*` (app/globals.css) —
  hell/dunkel kommt gratis. Auf der Anzeigetafel (`.hh-tafel`) binden die
  Rampen an die FLÄCHE; Komponenten schreiben keine Sonderfarben.
- **Signal-Orange nur für Abweichungen/Differenzen** (und die
  Lücken-Konvention: Schraffur `hh-schraffur` + gestrichelte Signal-Kante).
  **Keine Bewertungsfarben** — kein Grün/Rot, keine „gut/schlecht"-Props;
  ein Zuschuss ist Daseinsvorsorge, keine Schwäche.
- Animation: nur CSS-Transitions auf SVG-Attribute, ≤300 ms,
  `prefers-reduced-motion` respektiert. Keine Library-Animationen.

## Breakpoints (H4-A): eingebaut, kein Prop

Jede Grafik-Form hat genau EIN Tablet- und EIN Mobil-Verhalten — es steckt
IN der Komponente. Die Schwellen: `desk:` = pointer fine **und** ≥1024 px
(ein iPad quer ist KEIN Desktop), Tablet 744–1023 px bzw. coarse, Mobil
< 744 px (Entwurf 390, Minimum 375, Hit-Targets ≥ 44 px). Die wichtigsten
Regeln:

- Zeilen-Tabellen: mobil Karten + Sortier-Select; ab 8 Zeilen Top 5 +
  „alle N zeigen". Weglassen heißt „hinter einen Auslöser", nie ersatzlos —
  Lücken-Hinweise und „Bewusst nicht"-Chips bleiben IMMER sichtbar.
- Gegenbalken: mobil Legende unterm Balken; Maßstab (beide = 100 %) gilt
  überall. Auf der Anzeigetafel mit dreizehn Bereichen: ERSETZT durch
  `<RankingLinks>` (unter 896 px Tafelbreite). Zeitreihe: mobil 180 px, nur Endwerte + Dekaden, Leiste sticky.
- Rangliste: Label wandert ÜBER den Balken. Hantel: nie zweispaltig.
- Treemap: mobil ERSETZT durch Rangliste (gleiche Daten und Sortierung).
- Matrix: mobil Karten-Liste, nie horizontal scrollen. Zeitstrahl: mobil
  senkrecht. Jahr-Pills: mobil Scrollband mit Fade, NIE ein Dropdown.
- Punkte-Bilanz: gleiche Punktgröße, alphabetisch — Fairness gilt auf
  jedem Gerät.

Der 744-px-Schwellwert steht in den Komponenten als arbiträre Variante
`[@media(min-width:744px)]:` — Tailwinds `min-[…]`-Kurzform ist in diesem
Projekt AUS, weil die `screens`-Konfiguration raw-Werte enthält (`breit`/
`desk`/`tab`) und Tailwind die Varianten dann nicht sortieren kann.

## Sonst noch Vertrag

- Direktbeschriftung sparsam (Endwerte, größte Differenz); alles andere
  über die Ableseleiste. Kein Tooltip — was nur beim Hovern existiert,
  fehlt im Ausdruck, im Screenshot und in der Vorlesehilfe. Ausnahme ist die
  Trends-Seite (`components/trends/reading.tsx`): Dort hängt eine kleine Karte
  an der gelesenen Stelle, auch für Finger und Pfeiltasten, und der Wert wird
  vorgelesen (`aria-valuetext`).
- SVG: viewBox = gemessene Containerbreite (`lib/use-breite.ts`), Faktor
  1,0. `role="group"` (nicht `img`) + `AbleseBeschreibung` als sr-only.
- Gendern mit Sternchen („Einwohner*in"). Ehrliche Mengen: nie „viele",
  immer Zahl + Zeitraum.
- Der Bereich liegt hinterm Umgebungs-Gate (`lib/haushalt-frei.ts`) — die
  Seiten prüfen es, die Komponenten nicht.
