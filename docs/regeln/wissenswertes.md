# Wissenswertes

> Die Kurzfassung steht in der [`AGENTS.md`](../../AGENTS.md) im Repo-Root.
> Hier stehen die Einzelheiten und die Begründungen — das „Warum“, das
> man braucht, wenn eine Regel im Weg zu stehen scheint.

- **Designsprache (Pflichtlektüre vor UI-Arbeit):**
  [`web/frontend/DESIGNSPRACHE.md`](../../web/frontend/DESIGNSPRACHE.md) — Farben,
  Typo, Abstände, wiederkehrende Bausteine, Interaktions-Grammatik und
  Anti-Patterns, destilliert aus den Design-Artboards. Wer einen neuen Screen
  oder eine neue Komponente baut, baut gegen diese Datei; Abweichungen dort
  nachziehen, nicht still danebenlegen.
- **Ersten Admin einrichten:** Die Registrierung vergibt **keine** Rollen (weder
  an `WEB_ADMIN_EMAIL` noch ans erste Konto einer leeren Tabelle) — sonst gehörte
  das Deployment dem, der die Adresse zuerst ins Formular tippt. Die Adresse aus
  `WEB_ADMIN_EMAIL` wird zum Admin, **sobald sie ihre E-Mail bestätigt hat**, und
  auch nur solange es noch gar keinen Admin gibt (ein bewusst degradiertes oder
  gesperrtes Konto holt sich die Rechte so nicht zurück). Ohne `RESEND_API_KEY`
  gibt es keinen Bestätigungslink — dann nach der Registrierung einmal auf dem
  Server: `.venv/bin/python scripts/grant_admin.py <adresse>` (befördert nur ein
  **vorhandenes** Konto). Beide Fälle stehen als WARNING im Log (`nwz-web-api`).
- **Wegwerf-Adressen bekommen keine Mail** (seit 09/2026, still seit
  11/2026). Erkannt an der Domain über `kern/disposable_email_domains.txt`
  (öffentliche Liste, CC0, ~10.000 Einträge; Logik in
  `kern/disposable_email.py`). Anlass: Konten mit Tastatur-Namen auf
  94an.com, airhemp.com und (23.11.2026) kranove.com, die den
  Bestätigungslink brav geklickt hatten — die Bestätigung hält
  Wegwerf-Postfächer nicht ab. **Abgewiesen wird nicht mehr** (Tims
  Entscheidung 24.11.2026): Das Konto entsteht wie jedes andere, aber
  `kern.email.send_email` lässt jede Mail an eine Wegwerf-Adresse fallen, das
  Konto bleibt also unbestätigt — und wer es angelegt hat, erfährt nicht,
  welche Prüfung griff. Die Sperre sitzt am **Versand**, nicht an der
  Registrierung, weil „Passwort vergessen“ die Adresse mitbestätigt. Das
  Admin-Panel markiert solche Konten (*Wegwerf-Adresse*, live berechnet).
  **Die Liste zieht der Herzschlag wöchentlich selbst nach** (nach
  `data/`, die neuere Fassung gilt) — sie stand von 09 bis 11/2026 still, und
  genau darüber kam kranove.com durch. Die Repo-Datei:
  `scripts/update_disposable_domains.py --schreiben`; `PROTECTED_DOMAINS`
  schützt echte Anbieter (und Apples „E-Mail verbergen") vor einem
  Fehleintrag der Liste.
- **Abgewiesene Registrierungen werden gezählt** (seit 09/2026). `page_views`
  zählt, wer kam; `signup_rejections` zählt, wer nicht durchkam — je Tag und
  Grund, ohne Adresse, Domain oder Netzadresse. Sichtbar im Admin-Panel unter
  *Statistik → Registrierungen*; `scripts/check_herzschlag.py` meldet eine
  Welle per Mail. Der Grund: Die FYI-Mail an die Admins hängt an der
  **Bestätigung** — tausend Konten, die nie einen Link klicken, lösen ohne den
  Herzschlag keine einzige Mail aus.
- **Rollen und Rechte:** Ein Konto trägt seit 09/2026 **mehrere** Rollen
  (Tabelle `web_user_roles`); welche es gibt und was sie dürfen, steht an genau
  einer Stelle — [`kern/roles.py`](../../kern/roles.py). Geprüft wird immer gegen ein
  **Recht**, nie gegen einen Rollennamen: im Backend über
  `Depends(require_permission("…"))`, im Web über `lib/rechte.ts`, in der App
  über `User.can(_:)`. Eine neue Rolle ist damit ein Eintrag in der Registry —
  ohne Frontend-Release und ohne App-Update im Store. Heute gibt es sechs
  Rechte: `budget` (der Haushalts-Bereich), `mandate` (Benachrichtigungen ab
  Werk vollständig), `premium_models` (die ausführliche Recherche schreibt
  ihren Bericht mit dem größeren Modell aus `COUNCIL_DEEP_PLUS_MODEL`,
  Vorgabe GPT-6 Sol), `mcp` (Schlüssel für den MCP-Server), `council_tools`
  (der Bereich *Werkzeuge* unter `/werkzeuge`, seit 11/2026 — trägt das
  Ratsmitglied; die Besetzung für den Mehrheitsrechner holt
  `council/committee_seats.py` im Wochenlauf) und `admin`. Dass die ersten beiden getrennt sind, ist der
  Grund, warum *Fachpublikum* (nur `budget`) und *Ratsmitglied* (beide) sich
  ohne eine einzige weitere Codezeile unterscheiden lassen. *Recherche Plus*
  (seit 09/2026) trägt nur `premium_models` und wird **zusätzlich** zu einer
  anderen Rolle vergeben; das Recht wird beim Einreichen des Jobs geprüft und
  in `deep_research_jobs.model`/`premium` festgehalten, das Tageskontingent
  bleibt dasselbe. Admins erben es wie jedes Recht.
  Vergeben werden Rollen im Admin-Panel unter *Web-Nutzer*innen*; auf der
  Kommandozeile ergänzt `scripts/grant_admin.py` die Adminrolle, ohne die
  übrigen anzutasten. `web_users.role` daneben ist nur noch ein abgeleitetes
  Schaufenster für die ausgelieferte iOS-App — **nie** die Grundlage einer
  Rechteprüfung.

- **Keine fremden E-Mail-Adressen im Repo.** Das Repo ist öffentlich; die
  Adresse einer echten Person gehört dort nicht hin — auch nicht „nur als
  Beispiel" in einem Docstring. Für Beispiele und Testfixtures: `example.org`
  (RFC 2606, kann niemandem gehören). `scripts/lint_adressen.py` prüft das und
  läuft in der CI; lokal vorab per `git config core.hooksPath .githooks`.
  **Wird es erst nach dem Push bemerkt, reicht ein Revert nicht** — die Adresse
  bleibt über den alten Commit abrufbar. Dann hilft nur ein History-Rewrite
  (`git filter-repo --replace-text`, Force-Push aller Branches und Tags) **plus**
  eine Anfrage beim GitHub-Support, die Objekte und die betroffenen PR-Ansichten
  zu purgen — ohne diesen zweiten Schritt bleibt sie öffentlich. Der Rewrite
  entfernt außerdem alle GPG-Signaturen und ändert jeden Commit-Hash. Genau das
  ist am 12.08.2026 passiert; der Aufwand ist der Grund für diesen Absatz.
- **Cron-Jobs** (auf dem Server): `backup_db.py` (täglich, mit optionalem
  Off-Site-Mirror per `BACKUP_RSYNC_TARGET`), `check_committees.py`,
  `check_council.py`, `check_protocols.py` (Protokolle → Beschluss-Klassifikation;
  lädt außerdem Vorlagen-Volltexte nach — Sachverhalt/Begründung für
  Beschluss-Seiten, KI-Frage und FTS, `council/vorlagen.py` — erzeugt
  „Lotti erklärt's einfach"-Kurzfassungen für neue Beschlüsse (max. 60/Lauf)
  und bewertet Gesprächswert + Tragweite neuer Beschlüsse (je max. 200/Lauf,
  neueste zuerst) mit anschließender Wichtig-Neuberechnung — so tragen frische
  Beschlüsse ihre Scores tagesaktuell, die weekly-Tranchen bleiben Backstop),
  `weekly_enrich.py` (wöchentliche LLM-/Embedding-Backfills: Entitäten, Geocoding,
  Embeddings, Themen↔Beschlüsse, Themenfeld-Rückblicke, „Einfach erklärt"-
  Bestand in 500er-Tranchen neueste zuerst, Interessantheits-Scores
  (`rate_interest.py`, 500er-Tranchen), Tragweite-Scores (`rate_impact.py`,
  500er-Tranchen — mischt 50/50 in den Wichtig-Wert; Golden-Set-Prüfung:
  `eval_impact.py`) und „Fundstück des Tages"-Karten
  (`generate_fundstuecke.py`, 21 Tage Vorlauf)), `check_vorlage_follows.py`
  (täglich; holt die Beratungsfolge jeder Vorlage, der jemand folgt, und meldet
  neue Stationen bzw. nachgetragene Ergebnisse — Tabelle `vorlage_follows` in
  `ratslotse.sqlite`), `check_presse.py` (täglich 5:15; Stadt-Quellen: RSS-Abgleich
  der Pressemitteilungen für den „Aktuelles von der Stadt"-Block der KI-Frage
  samt Sofort-Embedding, plus laufende Bauleitplan-Beteiligungen von
  oldenburg.planungsbeteiligung.de für Frist-Banner und KI-Kontext),
  `remind_setup.py`
  (täglich; genau eine Service-Mail an Konten, die den Einrichtungs-
  Assistenten angefangen und seit 48 h nicht beendet haben),
  `check_wahltermine.py` (täglich 6:15; vergleicht den Terminkalender des
  Votemanagers mit `kommunalwahl/wahlen/` — meldet eine Wahl, die wir nicht
  kennen, und eine Wahl-Id, die endlich da ist oder kurz vor dem Wahltag
  immer noch fehlt. Legt **nichts** an: Eine Wahl ist Handarbeit mit Blick in
  die amtliche Bekanntmachung). Alle laufen in
  `run_guarded` (`kern/alerts.py`): Ein Crash wird geloggt **und** per E-Mail an
  `ALERT_EMAIL`/`WEB_ADMIN_EMAIL` gemeldet. Außerdem protokolliert `run_guarded`
  jeden Lauf in `job_runs` (Dauer, Status, Kennzahlen aus dem Rückgabe-dict der
  `main()`); das Admin-Panel zeigt das unter *Statistik → Cron-Jobs*. Der
  erwartete Takt je Job steht in **`kern/jobs.py`** — wer die crontab ändert,
  zieht ihn dort nach, sonst schlägt die Überfällig-Ampel falsch an.
- **Ein Cron darf pausiert sein — aber mit Begründung.** Ein Eintrag in
  `kern/jobs.py` kann `pausiert: "<warum, und woran man merkt, dass er wieder
  anlaufen kann>"` tragen. Dann ist sein Schweigen der gewollte Zustand: keine
  Überfällig-Ampel im Panel, keine Mail aus `check_herzschlag.py`. Ohne dieses
  Feld hieße „Cron aus" entweder „jeden Tag eine Mail" oder „Eintrag löschen" —
  und beim Wiedereinschalten fiele niemandem auf, dass er fehlt. Erster
  Anwendungsfall war `check_cities` (pausiert 20.09. bis 10/2026, rund 70 % der
  Modellkosten bei einem noch nicht ausgelieferten Feature). **Seit 3.0.0 läuft
  er wieder — schlank:** werktags 10:15 nur Oldenburg (ohne Netz und Modell;
  daraus entsteht „Anderswo" unter neuen Beschlüssen), sonntags 5 Uhr alles,
  Urteile nur über Neues, EINE Kostengrenze für den ganzen Lauf
  (`CITIES_MAX_USD`, Vorgabe 2 $). Die beiden crontab-Zeilen stehen im Kopf von
  `scripts/check_cities.py`.
- **Lange Cron-Läufe treten dem Deploy zur Seite** (`kern/stopp.py`). Der
  Deploy legt `data/.deploy-wartet`, bevor er irgendetwas anfasst; die
  Stapelschleifen sehen an ihrer nächsten Grenze nach, behalten das
  Geschriebene und hören auf. Anlass: `check_cities.py` lief am 20.09.2026
  vierzehn Stunden und ließ sechs Deploys hintereinander abbrechen. Wer eine
  neue lange Schleife baut, reicht `stopp` durch — und schreibt **stapelweise**,
  nicht am Ende: Nur dann ist das Zur-Seite-Treten kostenlos. Seit 10/2026
  trägt `stopp` auch die **Kostengrenze**: Jede Stufe mit Modellaufruf meldet
  ihre Kosten über `stopp.ausgeben(…)`, sonst deckelt die Grenze sie nicht
  (`tests/test_cities_cron_schlank.py` hält die Liste).
- **„Ähnliche Beschlüsse"** (`scripts/embed_decisions.py`): berechnet semantische
  Nachbarn per **fastembed** (ONNX, kein torch) — bewusst **nicht** in
  `requirements.txt`, damit Deploy + Web-Service unberührt bleiben.
- **Zustellung**: Nutzer*innen wählen pro Konto `email` / `push` / `both` / `off`
  (`web_users.delivery_channel`). E-Mail über Resend (`kern/email.py`), Push über
  APNs/FCM (`kern/push.py`); ohne `RESEND_API_KEY` wird E-Mail still übersprungen.
  `off` greift in `kern.notify.gewuenscht()`, also **vor** der Warteschlange —
  wer einen neuen Meldeanlass baut, muss ihn über `notify.einreihen` schicken,
  sonst umgeht er Aus-Schalter, Nachtruhe und Tagesgrenze zugleich.
- **Prompts** liegen in `kern/prompts.py` — als Code, nicht als Datenbankinhalt.
  Wer einen ändert, ändert ihn dort: im PR sichtbar, mit Diff und Historie. Die
  Möglichkeit, sie im Admin-UI zu überschreiben, ist seit 08/2026 ausgebaut (Tims
  Entscheidung) — ein Prompt aus der Hüfte war zu leicht geändert und die Wirkung
  zu schwer abzuschätzen. Nebeneffekt: Die Prompts schreiben dem Modell
  JSON-Schlüssel vor, die der Parser wieder einliest; ein Override hätte jede
  Umbenennung still zerlegt.
- **Fehler im Web sammeln sich selbst** (seit 09/2026). Ein Cron-Absturz
  meldete sich immer schon per Mail und stand in `job_runs`; ein 500er im
  Request ging ins `journalctl` und sonst nirgendwohin. Jetzt hält
  [`kern/fehler.py`](../../kern/fehler.py) jede unbehandelte Ausnahme fest —
  **gruppiert** nach Ausnahmetyp, letzter Zeile im eigenen Code und Route, mit
  Zähler statt tausend Zeilen. Die **erste** Begegnung meldet sich per Mail an
  `ALERT_EMAIL`, weitere werden nur gezählt (sonst flutet ein Ausfall das
  Postfach). Sichtbar im Admin-Panel unter *Fehler*, samt 30-Tage-Verlauf;
  abhaken heißt „behandelt", und ein Wiederauftauchen öffnet den Haken selbst
  wieder.

  Dieselbe Liste nimmt Meldungen aus dem **Browser** auf
  ([`web/frontend/lib/fehler-melden.ts`](../../web/frontend/lib/fehler-melden.ts) →
  offener Endpunkt `POST /api/client-errors`, antwortet immer 200, gebremst).
  Sie beantworten dieselbe Frage — „was ist kaputt?" — und brauchen dieselbe
  Behandlung.

  **Was NICHT gespeichert wird**, und das ist der wichtigere Teil: keine
  Anfragekörper, keine Kopfzeilen, keine Cookies, kein roher Pfad
  (`/api/council/decision/8525` wird zu `…/{n}`), keine Variablenwerte aus dem
  Traceback, aus dem Browser zusätzlich keine Query, kein Konto und kein
  User-Agent. Adressen, Token und lange Kennungen im Fehlertext werden
  maskiert. Wer ein Feld ergänzt, beantwortet zuerst die Frage, ob es etwas
  Persönliches tragen kann — `tests/test_fehlersammler.py` und
  `web/frontend/lib/fehler-melden.test.ts` halten die Liste fest.
- **Ein Job, der gar nicht startet, stürzt auch nicht ab.** `run_guarded`
  meldet Abstürze; ein Job, der schweigt, fiel bis 09/2026 nur als Ampel im
  Admin-Panel auf — und wer nicht hinsieht, merkt monatelang nicht, dass die
  Protokolle nicht mehr geholt werden. `scripts/check_herzschlag.py` prüft
  einmal täglich alle Jobs gegen ihren Takt aus [`kern/jobs.py`](../../kern/jobs.py)
  und meldet, was fehlt. Dieselbe Regel (`jobs.zustand`) benutzt die Ampel im
  Panel — zwei Fassungen liefen unweigerlich auseinander.

  Derselbe Lauf schaut auf den **freien Speicherplatz**. Läuft die Platte voll,
  scheitern SQLite-Schreibvorgänge mit „attempt to write a readonly database" —
  das sieht wie ein Anwendungsfehler aus, und man sucht am falschen Ende.

  **Was er NICHT auffängt:** Stirbt der Cron-Dienst als GANZES, stirbt er mit.
  Er merkt, dass EIN Job schweigt, nicht dass alle schweigen. Dafür bräuchte es
  eine Prüfung von außerhalb der Maschine; die gehört nicht ins Repo, sondern
  auf einen zweiten Rechner.
- **Die Adresse des Ratsinformationssystems steht an EINER Stelle** (seit
  11/2026): [`council/ris.py`](../../council/ris.py), fürs Frontend
  `web/frontend/lib/ris.ts`. Die Stadt zog damals von
  `buergerinfo.oldenburg.de` nach `ratsinfo.oldenburg.de/bi` um (`.php` →
  `.asp`); der alte Host leitete jede Adresse auf die Startseite um, die
  Parser fanden dort nichts, und „nichts gefunden" war kein Fehler —
  `Termine im Kalender: 0`, Lauf für Lauf, ohne Alarm. Seitdem gilt dreierlei:
  Wer eine Ratsinfo-Adresse braucht, baut sie über `ris.page_url` /
  `session_url` / `template_url` / `file_url` und holt sie über `ris.get` /
  `ris.fetch` (`tests/test_ris_adresse.py` meldet jede zweite Stelle). Ein
  dauerhafter Umzug (301/308), ein fremder Host, eine Seite ohne
  SessionNet-Kennung oder ein über vier Monate leerer Kalender wirft
  `ris.RisError` — der Cron stürzt ab, und `run_guarded` mailt beim ersten
  Lauf. Und `check_herzschlag.py` fragt täglich von außen nach
  (`ris.probe`): Antwortet das Ratsinfo wie erwartet, und sind die dort
  verlinkten Sitzungen des Monats im Bestand? **Beim nächsten Umzug:** `HOST`
  / `BASE` / `EXT` in `ris.py` und `lib/ris.ts` nachziehen, den alten Host in
  `FORMER_HOSTS` aufnehmen und den Bestand mit einer neuen Marke in
  `_ratsinfo_adressen_umziehen` umschreiben — und `ris.GETFILE_ID` muss alte
  wie neue Datei-Adressen treffen, sonst sieht jede Anlage „neu" aus und jedes
  Abo bekommt eine Änderungsmeldung.
- **Sicherheit**: Der Reverse-Proxy setzt `X-Forwarded-For` selbst
  (verhindert Rate-Limit-Bypass via XFF-Spoofing).
