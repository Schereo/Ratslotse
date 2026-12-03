# Rezepte: welche Aufgabe fasst welche Dateien an

Die [`AGENTS.md`](AGENTS.md) sagt, **welche Regeln** gelten. Diese Datei sagt,
**wo man anfängt** — für die Aufgaben, die hier immer wieder vorkommen.

Sie ersetzt keine der Schicht-Dateien; sie führt zu ihnen. Wenn ein Rezept und
eine `AGENTS.md` sich widersprechen, gilt die `AGENTS.md`.

**Vor jedem Push:** `python scripts/pruefe.py` — und nach einer NEUEN Datei
einmal die volle Suite, nicht nur `--schnell`. Der pre-push-Hook fährt nur die
schnellen Prüfungen, und `tests` steckt bewusst nicht darin.

---

## Einen API-Endpunkt hinzufügen

1. **Antwortform** in [`web/backend/app/antworten.py`](web/backend/app/antworten.py).
   Ein Handler mit `-> dict` erzeugt im Vertrag „irgendein Objekt", und daraus
   leitet kein Generator Typen ab. Die zwei Regeln dort lesen: Ein fehlender
   Pflichtschlüssel ist ein **500**, ein nicht deklariertes Feld wird **stumm
   entfernt**.
2. **Route** in `web/backend/app/routers/…`. Rechte über
   `Depends(require_permission("…"))`, nie über einen Rollennamen.
3. **Vertrag neu schneiden**: `python scripts/openapi_schnitt.py`
4. **Frontend-Typen**: `cd web/frontend && npm run api:typen`
5. **Aufrufen** nur über `web/frontend/lib/api.ts` — `api.get/post/put/del`. Ein nacktes
   `fetch("/api/…")` zeigt in der nativen App ins Nichts, und ESLint weist es ab.

**Was dich fängt:** `test_api_vertrag.py` (Antwortform), `test_frontend_zugriffe.py`
(gerufene Pfade), `test_ios_vertrag.py` (die ausgelieferte App), `pruefe.py --nur vertrag,typen`.

---

## Eine Frontend-Seite hinzufügen

1. Seite unter `web/frontend/app/(app)/…/page.tsx` — innerhalb `(app)` erbt sie
   Navigation und Anmeldung.
2. **Vor der ersten Zeile** [`web/frontend/DESIGNSPRACHE.md`](web/frontend/DESIGNSPRACHE.md)
   lesen. Abweichungen dort nachziehen, nicht danebenlegen.
3. Antworttypen aus `web/frontend/lib/vertrag.ts`, nicht abtippen.
4. Reine Logik gehört nach `web/frontend/lib/`. Einen `*.test.ts` daneben bekommt sie nur,
   wo ein Rückfall teuer wäre (Zahlen, Fristen, Parser — s. [`tests/AGENTS.md`](tests/AGENTS.md)).
5. Soll die Seite noch nicht für alle sichtbar sein: Recht (`web/frontend/lib/rechte.ts`) für
   „wer darf", Feature-Schalter (`web/frontend/lib/features.ts`) für „schon so weit?".

**Was dich fängt:** `npx tsc --noEmit`, `npm run lint`, `14-layout.spec.ts`
(die Seite darf nicht seitwärts scrollen), `npx vitest run`.

**Und:** Vor dem Merge ein Bild an Tim (`SendUserFile`) und sein Gegenlesen
abwarten. Das ist eine stehende Regel für jeden UI-PR.

---

## Eine Tabelle oder Spalte ändern

1. `CREATE TABLE` in `SCHEMA` — `council/store_schema.py` bzw. `kern/store.py`.
2. **Und** die Migration in `_migrate()` derselben Datei. Beides, immer.
3. Bei einer Umbenennung zusätzlich die Karte: `TABELLEN_UMBENANNT` bzw. die
   Spaltenlisten (`_GELD_SPALTEN` & Co.).

**Der Fehler, der hier lauert:** Wer nur das `CREATE TABLE` ändert, bekommt eine
grüne CI (dort entsteht jede Datenbank frisch) und einen `OperationalError` auf
dev und Prod, wo sie gewachsen ist. Ein Migrationspaar `("x", "x")` wirkt gar
nicht, und kein Test schlägt an — deshalb die Wächter.

**Was dich fängt:** `test_migration_bestand.py` (gegen die Schema-Auszüge von dev
UND Prod, seit 09/2026 **mit** Datenzeilen), `test_schema_gegen_migration.py`,
`test_alte_werte.py` (liest eine Oberfläche noch den alten Wert?).

---

## Einen Cron-Job hinzufügen

1. Skript in `scripts/`, `main()` gibt ein `dict` mit Kennzahlen zurück.
2. In `run_guarded` (`kern/alerts.py`) einhängen — sonst gibt es bei einem
   Absturz keine Mail und keinen Eintrag in `job_runs`.
3. **Takt in [`kern/jobs.py`](kern/jobs.py) eintragen.** Wer die crontab ändert
   und das vergisst, bekommt eine falsch anschlagende Überfällig-Ampel.
4. Meldungen an Nutzer NUR über `notify.einreihen` — alles andere umgeht
   Aus-Schalter, Nachtruhe und Tagesgrenze zugleich.
5. **Doku:** `python scripts/docs_reference.py` schreibt die Referenzseite neu,
   und der Job bekommt eine Zeile mit seiner crontab-Zeile unter „Geplante Jobs
   (Cron)" in `docs-site/src/content/docs/betrieb.md`.

**Was dich fängt:** `tests/test_jobs.py` und für Schritt 5
`tests/test_docs_current.py`. Achtung: `Callable[..., dict]`
prüft **nichts**, und ein Trockenlauf beweist nie den scharfen Lauf.

---

## Einen Prompt ändern

Nur in [`kern/prompts.py`](kern/prompts.py) — als Code, im Diff sichtbar. Es gibt
seit 08/2026 bewusst keine Möglichkeit mehr, ihn im Admin-UI zu überschreiben.

**Aufpassen:** Der Prompt schreibt dem Modell JSON-Schlüssel vor, die der Parser
wieder einliest. Wer einen Schlüssel umbenennt, benennt ihn an beiden Stellen um.

---

## Eine Rolle oder ein Recht hinzufügen

Ein Eintrag in [`kern/roles.py`](kern/roles.py) — mehr nicht. Geprüft wird immer
gegen ein **Recht**, nie gegen einen Rollennamen: Backend
`Depends(require_permission("…"))`, Web `web/frontend/lib/rechte.ts`, App `User.can(_:)`.

Eine neue Rolle wirkt damit ohne Frontend-Release und ohne Store-Update.

Ein Recht, das keine Route sperrt, sondern etwas **anders macht** (etwa
`premium_models`: größeres Modell für die ausführliche Recherche), prüft der
Router selbst mit `rollen.permissions_for(user.get("roles"))` — das Konto-Dict
trägt `roles`, nie ein `permissions`-Feld. Läuft die Wirkung im Hintergrund
weiter (ein Job), gehört die Entscheidung beim Einreichen in die Job-Zeile,
nicht in eine zweite Abfrage des Kontos später.

Die iOS-Admin-Ansicht tippt ihre Rollen-Menüeinträge ab (`ADMIN_ROLLEN` in
`AdminView.swift`) — eine neue vergebbare Rolle dort ergänzen; das Web-Panel
baut seine Kästchen aus `GET /api/admin/roles` und braucht nichts.

Danach `python scripts/docs_reference.py`: Die Doku-Seite „Rollen und Rechte"
entsteht aus dem Register.

**Was dich fängt:** `test_rollen.py` — auch die Frage, ob jede Route mit dem
Recht wirklich das Recht verlangt.

---

## Etwas ausliefern, das noch nicht an sein soll

* **Nur auf dev sichtbar?** `process.env.NEXT_PUBLIC_RATSLOTSE_ENV === "dev"`,
  sonst `notFound()`.
* **Auf Prod ausliefern, aber einzeln schaltbar?** Ein Eintrag in
  [`kern/features.py`](kern/features.py), `FEATURE_FLAGS` in der `.env`, im
  Frontend `useFeature("…")`.

Ein Schalter sagt „schon so weit?", ein Recht sagt „wer darf?". Verwechsle sie
nicht: Ein Schalter schützt nichts, das Backend setzt ihn nicht durch.

**Jeder Schalter nennt, wo die Technik-Doku das Feature erklärt** (Feld `docs`,
Form `seite` oder `seite#anker` unter `docs-site/src/content/docs/`). Ein neues
Feature heißt also: einen Abschnitt schreiben, bevor der Schalter grün wird.
Danach `python scripts/docs_reference.py`.

**Was dich fängt:** `test_features.py` — ein Name, den die Registry nicht kennt,
ist **dauerhaft aus** und sieht aus wie „noch nicht angeschaltet". Und
`test_docs_current.py`: ein Schalter ohne Doku-Stelle, oder mit einer, die es
nicht gibt.

---

## Einen Release fahren

Der einzige Ablauf, der von Hand geht und **nicht** gesquasht wird. Er steht
vollständig in [`docs/rules/deployment-and-releases.md`](docs/rules/deployment-and-releases.md).
Die Dinge, die man dabei vergisst:

1. `python3 scripts/ios_vertrag.py --ausgeliefert` — bricht die App im Store?
2. **Die Runbooks der mitfahrenden PRs.** Jeder PR, der seit dem letzten
   Release nach `dev` kam und auf Prod etwas von Hand braucht, trägt dafür
   einen Abschnitt „Runbook" im PR-Text. Die Liste entsteht aus
   `git log origin/main..origin/dev --merges --first-parent` bzw. den
   Squash-Commits mit ihrer PR-Nummer; jeden PR einmal öffnen und das Runbook
   **nach** dem Deploy abarbeiten. Was dort steht, steht nirgendwo sonst.
3. **Schalter auf Prod.** Was mit diesem Release sichtbar werden soll, gehört
   in `FEATURE_FLAGS` der Prod-`.env` (kommagetrennt, s. `kern/features.py`)
   — und danach `sudo systemctl restart nwz-web-api`: Die Liste wird beim
   Start gelesen, nicht je Anfrage. Ohne Neustart bleibt der Schalter aus,
   obwohl er in der Datei steht. `curl -s https://ratslotse.de/api/app-config`
   zeigt, was wirklich an ist.
4. **crontab auf Prod.** Neue Jobs aus [`kern/jobs.py`](kern/jobs.py) bekommen
   ihre Zeile, ein pausierter (Feld `pausiert`) wird wieder scharf gestellt —
   bei `check_cities` sind es **zwei** Zeilen (werktags `--nur-oldenburg`,
   sonntags alles). Die Überfällig-Ampel rechnet gegen `kern/jobs.py`: Fehlt die
   crontab-Zeile, meldet `check_herzschlag` den Job am nächsten Morgen.
5. **Der Rückmerge nach `dev` läuft von selbst** (`sync-main-to-dev.yml`).
   Nur wenn er rot wird (Konflikt), von Hand nachziehen — der Befehl steht in
   [`docs/rules/deployment-and-releases.md`](docs/rules/deployment-and-releases.md).
6. **Nur bei einer Major-Version (x.0.0): die Karte „Neu bei Ratslotse"** — ein
   `Release(…)` in [`kern/releases.py`](kern/releases.py), in denselben Commit
   wie der Versionsschnitt (Tims Entscheidung 21.09.2026; bis dahin galt sie
   für jede Minor und wurde fünfmal hintereinander ausgelassen). Entwurf aus
   den Fragmenten: `scripts/changelog_schnitt.py x.0.0 --highlights`.
   Höchstens vier Highlights, jedes mit einem Ziel in der App, **nur große
   Features** — Fixes stehen im Changelog. **Der Titel ist ein Name, kein
   Halbsatz:** „Das Teilen-Update", benannt nach dem Hauptfeature (Tims Wunsch
   08.09.2026; `test_releases.py` hält 40 Zeichen). Verschickt wird später von
   Hand im Admin-Panel unter *Neuigkeiten*; Minor- und Patch-Versionen
   bekommen gar keinen Eintrag. **`schalter=(…)` nennen**, was die Karte
   ankündigt: Bis alle davon auf Prod an sind, bleibt sie dort unsichtbar.

   **Je Highlight ein Clip, in dem man das Feature bedient sieht** — der
   Zeiger fährt hin, der Klick ist markiert, das Bild zoomt auf die Stelle
   (Tims Wunsch 08.09.2026: „dass es angeklickt wird, dass man das halt sehen
   kann, wie es funktioniert"). Die Clips entstehen aus **Drehbüchern als
   Code**, damit die nächste Ausgabe dieselbe Arbeit nicht noch einmal von
   Hand macht:

   ```bash
   python scripts/release_clips.py skeleton 2.3.0   # Drehbuch-Gerüst aus der Registry
   #   → web/frontend/release-clips/2.3.0.mjs ausfüllen: goto, begin, click, look, pause
   python scripts/release_clips.py web 2.3.0        # nimmt auf, schneidet, legt MP4 + WebP ab
   python scripts/release_clips.py check 2.3.0      # Registry ↔ Drehbücher, beide Richtungen; kein Video flackert
   ```

   Voraussetzung: Frontend und Backend laufen lokal mit echten Daten. Ein
   Drehbuch ist eine kurze Szene auf der Bühne `stage`
   (`web/frontend/scripts/release-clip.mjs`): Aufbau — Seite öffnen, Zustand
   herstellen, notfalls `page.route` für eine gestellte Antwort —, dann
   `begin()` (alles davor wird weggeschnitten), dann je Beat ein `click(…)`;
   `look(…)` zoomt ohne Tipp, für alles, was schon beim Überfahren aufgeht.
   **Was gestellt ist, steht im Drehbuch dabei** (2.2.0: die KI-Antwort, und
   dass die Ratssitzung gerade läuft — Tagesordnung, Begriffe und Erklärungen
   sind echt). Immer hell, alle Browser-Clips einer Ausgabe im selben Rahmen
   (980 px breit, oben 16:9 — die Tab-Leiste unten bleibt draußen). Entweder
   **alle** Highlights einer Ausgabe haben ein Medium oder keins —
   `test_releases.py` meldet das Loch, `test_release_clips.py` ein Video ohne
   Drehbuch und ein Drehbuch ohne Video.

   **Seit 3.0.0 rahmt Remotion die Aufnahme** (`web/clips/`, einmal
   `npm ci --prefix web/clips`). Anlass war Tims Befund vom 07.10.2026: Die
   Clips fingen mittendrin an, zoomten zu stark, und man sah nicht, wie man
   überhaupt dorthin kommt. Trägt ein Drehbuch `titel`, `weg` und `app`, wird
   daraus: Intro mit dem Weg („So kommst du hin“), die Aufnahme im
   Browserfenster mit Adresszeile und Seitenleiste (1280×800, Zoom höchstens
   1,25×), ein Untertitel je `say("…")`, eine **Lupe** (`lupe(ziel)`) statt
   Heranzoomen für das, was man lesen soll, und ein Outro mit dem Weg im
   Browser **und** in der App. `ohne(async () => …)` schneidet Ladezeit
   heraus, `vorwaermen` ruft die Seiten vor der Aufnahme einmal auf (sonst
   kompiliert der Dev-Server mitten im Clip). Dazu entsteht je Clip ein
   Titelbild ohne Text (`<name>-titel.webp`) für die Kachel der Karte.
   **Erst überlegen, was man verstehen soll, dann drehen:** Das Drehbuch von
   3.0.0 schreibt je Feature Nutzen und Aha-Moment oben hin.

   **Am Telefon eine eigene Fassung** (`media_narrow`, Drehbuch
   `<name>-mobil` mit `mobil: true`): Im Spieler am Telefon stand der
   16:9-Clip vom Schreibtisch 340 px breit, die Untertitel ~11 px hoch. Die
   Telefon-Fassung wird bei 390×844 mit Touch aufgenommen, in doppelter
   Auflösung und randlos im Hochformat geschnitten (`HochClip`) — ohne Telefon-Rahmen, der
   den Inhalt noch einmal halbiert hätte. Der Spieler nimmt sie unter 640 px
   und macht seinen Fuß dann zur Knopfzeile.

   **Aufnahme und Zeiger (seit 11/2026).** Tims Befund zur 3.0.0: Die Clips
   „zucken, flackern manchmal, und die Maus bewegt sich hakelig“. Drei
   Ursachen, drei Antworten:

   - *Zucken:* Aufgenommen wurde über eine `page.screenshot`-Schleife mit
     12–17 unregelmäßigen Bildern je Sekunde. Jetzt über Chromes Screencast
     in **echter** 2×-Dichte — Playwrights Headless-Shell mit
     `--force-device-scale-factor=2` und Fenster- statt Viewport-Größe; das
     liefert rund 60 Bilder je Sekunde. Mit nur emulierter Pixeldichte
     (deviceScaleFactor) bleibt der Screencast bei CSS-Pixeln, das war die
     Messung vom 08.09.2026.
   - *Hakelige Maus:* Der Zeiger war Teil der Seite, die Aufnahme erwischte
     ihn an einzelnen Stellen. Jetzt schreibt der Recorder seine Bahn mit
     (`pointer`, `presses` im Manifest), und Remotion zeichnet ihn in jedes
     Bild (`web/clips/src/Zeiger.tsx`) — auf der Kurve, die auch die echte
     Maus fährt. Hover-Zustände entstehen deshalb weiter dort, wo er steht.
   - *Flackern:* Am Übergang von der Aufnahme zum Schlussbild lag bei krummer
     Länge ein leeres Bild; dazu kamen einzelne kaputte Bilder (weiß, halb
     schwarz, gekachelt). `release_clips.py` prüft jetzt Aufnahme und
     fertiges Video auf Bilder, die von beiden Nachbarn abweichen, während
     die sich gleichen, rendert bei Bedarf neu und gibt sonst auf;
     `release_clips.py check <version>` hält dasselbe für alle Videos der
     Karte fest.

   Playwrights `recordVideo` bleibt draußen: Es verliert bei einem
   Seitenwechsel 0,5–0,9 s (08.09.2026) — deshalb der eigene Screencast mit
   Zeitstempeln.

   **Für die App dieselben Szenen aus der App** (`media_ios`, Tims Wunsch
   07.09.2026): Wer auf dem iPhone liest, soll das iPhone sehen. Aufgenommen im
   Simulator gegen das lokale Backend, **ganzes Telefon, nichts
   beschnitten** — ein zurechtgeschnittener Bildschirm sieht nicht mehr nach
   iPhone aus:

   ```bash
   xcodebuild -project ios/Ratslotse.xcodeproj -scheme Ratslotse \
     -destination 'platform=iOS Simulator,id=<UDID>' -derivedDataPath <scratch> build
   xcrun simctl install <UDID> <scratch>/Build/Products/Debug-iphonesimulator/Ratslotse.app
   SIMCTL_CHILD_RATSLOTSE_API_BASE_URL=http://127.0.0.1:<port> \
   SIMCTL_CHILD_RATSLOTSE_DEBUG_ACCESS_TOKEN=<Token> \
     xcrun simctl launch <UDID> de.ratslotse.dev
   xcrun simctl io <UDID> screenshot bild.png
   ```

   Vier Dinge, die dabei Zeit kosten:

   * `RATSLOTSE_DEBUG_ROUTE` ist ein **Deep-Link**, kein App-Screen: `/abos`
     landet im Web-View. Native Screens werden getippt.
   * **Auf Hell stellen geht nur über Mehr → Konto → Erscheinungsbild**,
     `simctl ui appearance` wirkt auf die App nicht.
   * Ein Start aus Safari lässt „◀ Safari" in der Statusleiste stehen; vor der
     Aufnahme Safari beenden und `simctl status_bar … override` setzen.
   * Für die Live-Karte braucht es eine laufende Sitzung: `council_sessions`
     auf heute ziehen und eine Zeile in `council_live_state` legen —
     **hinterher zurückdrehen**.

   **Die App-Aufnahmen sind hochkant und ungeschnitten** (`aspect` =
   Bildschirmmaß, Tims Vorgabe 07.09.2026): Ein Telefon-Bildschirm in einem
   16:9-Kasten stünde als schmaler Streifen zwischen zwei leeren Flächen, und
   ein oben und unten beschnittener sieht nicht mehr nach iPhone aus. Die Bühne
   baut ihren Rahmen aus dem Feld, alle Medien einer Ausgabe teilen sich eines.

   **Was der Simulator NICHT kann:** Im Teilen-Blatt steht dort nur
   „Erinnerungen" — kein Messenger meldet sich als Ziel an (Messages ist
   installiert, bietet im Simulator aber keine Teilen-Erweiterung). Wer den
   Weg „an jemanden schicken" zeigen will, filmt diese Sekunden auf einem
   echten iPhone.

   Der Simulator kennt keinen Zeiger, und `xcrun simctl io <UDID> recordVideo`
   schreibt praktisch **nur bei Bildwechseln**, mit Zeitstempeln, die nicht zu
   den Bildern passen. Deshalb **je Beat eine Aufnahme**: Aufnahme starten,
   tippen, drei Sekunden laufen lassen, beenden; den Tippunkt in Rohpixeln
   notieren. Ein Tipp direkt nach einem Wisch wird verschluckt — dazwischen
   warten. Zusammensetzen, zoomen und ablegen macht dann:

   ```bash
   python scripts/release_clips.py ios 2.3.0 teilen --segment blaettern.mov \
     --segment teilen.mov:1068:1203 --segment erinnerungen.mov:204:1956 --segment haken.mov:1092:330
   # ohne X:Y = ein Stück ohne Tipp (Blättern); --focus X:Y = Schluss-Blick ohne Tipp
   ```

   Es findet in jeder Aufnahme den ersten Bildwechsel (die Reaktion auf den
   Tipp), schneidet darum herum, legt die Stücke an identischen Standbildern
   aneinander, friert den Schluss ein und schreibt `teilen-ios.mp4` samt
   Standbild. Zoom und Tipp-Markierung kommen aus `scripts/highlight_clip.py`
   (`--beat SEKUNDE:X:Y`, für Telefon-Clips Zoom 1,5, kurzer Halt — die Pointe
   liegt außerhalb des Ausschnitts und wird beim Zurückfahren sichtbar).

   **Ein Teilen-Clip braucht ein Ziel.** Im Simulator gibt es keinen
   Messenger, und auf einem echten iPhone stünden im Teilen-Blatt die eigenen
   Kontakte — beides scheidet aus. Was geht: die **Erinnerungen**-App. Ihre
   Teilen-Erweiterung ist im Simulator dabei, öffnet sichtbar eine andere App
   und zeigt den Ratslotse-Link als neue Erinnerung; ein Tipp auf den Haken
   führt zurück. Vier Beats also (Blättern, Teilen, „Erinnerungen“, Haken),
   jeden als eigene Aufnahme, dann zusammenschneiden — die Nähte liegen auf
   identischen Standbildern und fallen nicht auf.

   **Seit 3.0.0 schneidet Remotion auch die App-Clips** (randlos im
   Hochformat wie die Telefon-Fassung fürs Web, `HochClip`): `--schritt` je
   Stück gibt den Untertitel, ein leerer `--schritt ""` lässt den vorigen
   stehen, und ein Stück ohne Tipp und ohne Bewegung wird ein Standbild von
   drei Sekunden (zum Lesen einer Antwort). Fünf Dinge, die beim Drehen
   aufhalten:

   * Ein frisches Konto landet im Einrichtungs-Assistenten. Vor dem Start
     `simctl spawn <UDID> defaults write de.ratslotse.dev ratslotse.onboarding.done -bool true`.
   * `SIMCTL_CHILD_RATSLOTSE_DEBUG_ROUTE='/council/decision?id=…'` öffnet
     native Seiten direkt (Beschluss, Mehr-Ziele) — der Weg dorthin muss
     nicht jedes Mal getippt werden.
   * Text kommt per Einfügen, und iOS fragt dabei jedes Mal „Einsetzen
     erlauben?“. Den Text VOR dem Stück einfügen; das Stück beginnt mit dem
     Tipp auf „Senden“.
   * Zwei Tipps kurz hintereinander: Der zweite fällt in die Animation des
     ersten und verpufft. Jeder Tipp ein eigenes Stück.
   * Die App lädt Bilder und Clips von ratslotse.de — lokal bleiben neue
     Medien in der Karte schwarz, bis sie ausgeliefert sind.

   Auch hier alles oder nichts: Fehlt einem Highlight die App-Fassung, bekommt
   die App für die ganze Ausgabe die Web-Bilder. Und ein Feature, das es in der
   App gar nicht gibt (2.2.0: das Glossar), bekommt `only="web"` — angekündigt
   wird nur, was man auf dem eigenen Gerät auch findet.

---

## Einen Fehler nachsehen, den ein Nutzer gemeldet hat

| Schritt | Datei |
|---|---|
| Liste ansehen | Admin-Panel → *Fehler* (`GET /api/admin/errors`) |
| Woher er kommt | Spalte *Herkunft*: `server` = unbehandelte Ausnahme, `browser` = gemeldet vom Frontend |
| Was gespeichert wird | `kern/fehler.py` — und `tests/test_fehlersammler.py` für das, was nicht |
| Erledigt | Haken in der Zeile (`POST /api/admin/errors/{id}/resolve`); taucht er wieder auf, springt er zurück auf offen |

**Was dich fängt:** `tests/test_fehlersammler.py` (was gespeichert wird und
was nicht, Gruppierung, „nur die erste Meldung"),
`tests/test_endpunkt_schutz.py` (der offene Endpunkt steht mit Begründung in
`OEFFENTLICH`), `web/frontend/lib/fehler-melden.test.ts` (keine Query, kein
Cookie, Deckel je Seite).

## Die Technik-Doku nachziehen

Die Doku unter `docs-site/` hat zwei Sorten Seiten:

* **Erzeugte** unter `referenz/` — Cron-Jobs, Feature-Schalter, Rollen,
  Eval-Läufe, Workflows. Nie von Hand ändern:
  `python scripts/docs_reference.py` schreibt sie aus den Registern.
* **Geschriebene** — alles andere. Wer Verhalten ändert, ändert den Absatz
  dazu im selben Pull Request. Welche Seite ein Feature erklärt, steht am
  Schalter (`kern/features.py`, Feld `docs`).

Eine **neue Umgebungsvariable** bekommt eine Zeile in der passenden Tabelle
unter „Umgebungsvariablen" in `betrieb.md` (Variable, wofür, Vorgabe). Eine
**neue Seite** bekommt einen Eintrag in der Seitenleiste
(`docs-site/astro.config.mjs`). Links innerhalb der Doku beginnen mit `/docs/`.

**Was dich fängt:** `tests/test_docs_current.py` hält alles, was sich ohne
Urteil prüfen lässt: Pfade, Symbole, Modelle, API-Routen und
Umgebungsvariablen (samt Vorgabewert), die die Doku nennt, gegen den Code;
jede Variable, die der Code liest, gegen die Doku; Cron-Jobs, Schritte des
Wochenlaufs und MCP-Werkzeuge; Links, Anker und die Seitenleiste. Vor dem
Push läuft dazu `python scripts/pruefe.py --nur doku`. Ob ein Absatz noch
**stimmt**, sieht kein Test — das bleibt Handarbeit im Pull Request.

---

## Wenn ein Wächter anschlägt

Er nennt in der Meldung den Befehl, der das Problem behebt. Falls nicht, ist das
ein Fehler im Wächter und gehört behoben — „assert False" kostet die nächste
Person eine halbe Stunde.

**Ein roter Wächter ist fast nie zu streng.** Die Regeln hier stehen alle wegen
eines Ausfalls, den sie einmal nicht verhindert haben; die Kommentare nennen ihn.
Lies ihn, bevor du die Ausnahmeliste erweiterst.
