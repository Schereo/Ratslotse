# Ausliefern: Branches, Release, Deploy

> Die Kurzfassung steht in der [`AGENTS.md`](../../AGENTS.md) im Repo-Root.
> Hier stehen die Einzelheiten und die Begründungen — das „Warum“, das
> man braucht, wenn eine Regel im Weg zu stehen scheint.

## Deployment & Branch-Modell

Gehostet auf einem eigenen VPS (privat). Seit 08/2026 gilt: **`main` ist der
Prod-Stand, `dev` der Integrations-Branch.**

| Was | Wohin | Wie |
|-----|-------|-----|
| **Neues Feature** | PR mit `--base dev` | Squash-Merge; jeder Push auf `dev` deployt auf dev.ratslotse.de |
| **Fix/Hotfix** | PR mit `--base main` | Squash-Merge; deployt sofort auf Prod. Danach `main` nach `dev` zurückmergen (s. u.) |
| **Release** | PR `dev` → `main` | **Merge-Commit, NICHT squashen** — sonst divergieren die Branches dauerhaft. Versionsschnitt (Changelog + Tag) gehört in diesen PR |

**Vor dem Release: Was bricht die App im Store?** Sie wurde gegen `main`
gebaut; nach dem Merge antwortet der Server nach dem neuen Vertrag. Ein
umbenanntes Feld erreicht sie auf keinem Weg — bei einem nicht-optionalen
bricht das Decodieren ab und die Ansicht bleibt leer.

```bash
python3 scripts/ios_vertrag.py --ausgeliefert
```

Zeigt nach Ansicht gruppiert, was abbricht und was still leer bleibt. Steht
dort etwas, gehört ein neuer App-Build in den Store **und** `APP_MIN_BUILD`
auf dessen Nummer gesetzt (die App fragt `/api/app-config` vor allem anderen
und zeigt dann den Aktualisierungs-Schirm statt der kaputten Ansicht).

**Nur ein gemergter Pull Request nach `main`** löst den Prod-Deploy aus
(`.github/workflows/deploy.yml`, Trigger `pull_request: types:[closed]` +
`merged == true`) — ein direkter Push auf `main` deployt **nicht**. Die Action
baut die Doku, rsync't den Code auf den Server (via SSH-ProxyJump, Ziel-Hosts
als GitHub-Secrets) und startet die systemd-Services neu. Nicht überschrieben
werden `.env`, `data/`, `.venv/`.

**Nach dem Neustart läuft eine Rauchprobe.** `scripts/rauchprobe.py` ruft die
Endpunkte ohne Konto auf dem frisch gestarteten Dienst auf und hält jede
Antwort gegen `api/openapi.json` — Pflichtfeld da, Typ passend. Der Grund:
`/api/health` fasst die Datenbank nicht an, eine Abfrage auf eine Spalte, die
eine Migration gerade entfernt hat, wirft aber erst beim ersten echten Aufruf.
Seit dem Ausbau gehört auch die **angemeldete** Fläche dazu: Die Probe baut
sich auf dem Server selbst ein Token, gültig fünf Minuten, aus
`WEB_JWT_SECRET` und der Konto-Zeile von `RAUCHPROBE_KONTO` (Vorgabe:
`WEB_ADMIN_EMAIL`). Nichts gespeichert, nichts zusätzlich einzurichten. Sie
ruft damit die Ratsinhalte, die Auswertungen und alle 20 Haushalts-Schichten
ab — nichts Persönliches, nichts Schreibendes, nichts, was ein Sprachmodell
kostet; `tests/test_rauchprobe.py` hält das fest. Ohne `.env` entfällt der
Teil, statt zu scheitern.

Scheitert eine Probe, ist der Deploy rot (die Dienste laufen dann trotzdem
schon mit dem neuen Stand — die Meldung ist der Alarm, keine Rücknahme). Lokal
gegen einen eigenen Server: `python3 scripts/rauchprobe.py --basis
http://127.0.0.1:8000`.

**Der Rückmerge nach `dev` läuft von selbst.** Jeder Push auf `main` stößt
`.github/workflows/sync-main-to-dev.yml` an, der den Produktionsstand als
normalen Merge nach `dev` zurückführt — gemessen am 21.09.2026: 15 Sekunden
nach dem Merge war der Abstand 0. Bei einem Konflikt überschreibt er nichts,
sondern wird **rot** und macht die Auflösung von Hand sichtbar; nur dann ist
etwas zu tun:

```bash
git fetch origin && git checkout dev && git merge origin/main && git push origin dev
```

Bis 09/2026 stand hier dieser Befehl als Pflicht nach jedem Fix. Er schadet
nicht, sagt aber inzwischen nur noch „Already up to date" — und eine Regel,
die nie etwas bewirkt, liest man irgendwann über die eine Gelegenheit hinweg,
bei der sie zählt.

**Umgebungs-Gate:** Features, die (noch) nicht auf Prod sichtbar sein sollen,
prüfen `process.env.NEXT_PUBLIC_RATSLOTSE_ENV === "dev"` und liefern sonst
`notFound()`. Nur der Dev-Build (`deploy-dev.yml`) setzt die Variable — der
Code darf also gefahrlos mit einem Release nach `main` fahren, die Seite
bleibt dort ein 404.

**Feature-Schalter (seit 09/2026), wenn das Gate zu grob ist.** Das
Umgebungs-Gate kennt nur „auf dev sichtbar, auf Prod nicht". Wer etwas auf
Prod ausliefern und dort **einzeln** an- und ausschalten will, nimmt einen
Schalter aus [`kern/features.py`](../../kern/features.py):

```bash
FEATURE_FLAGS=neue-suche      # in der .env, dann Dienst neu starten
FEATURE_FLAGS=*               # alle — so steht es auf dev
```

**Auf dev sind alle Schalter an** (`FEATURE_FLAGS=*`, Tims Entscheidung
07.09.2026): Was gemergt ist, ist dort sichtbar, ohne dass jeder PR einen
Eintrag in der `.env` der VM nachzieht. Der Schalter regelt damit nur noch,
was auf **Prod** schon zu sehen ist — dort bleibt die Liste explizit.

Im Frontend `useFeature("neue-suche")` aus `lib/features.ts`. Die Liste kommt
über `/api/app-config` — **bewusst nicht** über `NEXT_PUBLIC_…`: Das wird zur
BAUZEIT einkompiliert, ein Umlegen bräuchte also einen Neubau und einen
Deploy, und genau das soll der Schalter ersparen (dieselbe Falle wie beim
CARTO-Schlüssel, s. o.).

**Ein Schalter ist keine Rechteprüfung.** Er sagt, ob etwas *schon so weit*
ist, nicht *wer* es sehen darf — dafür gibt es Rechte, und die setzt das
Backend durch. **Und er ist eine Schuld:** Jeder Eintrag nennt unter
`fertig_wenn`, woran man erkennt, dass er weg kann; `tests/test_features.py`
meldet einen Schalter, den niemand mehr liest, und eine Verwendung, die in der
Registry fehlt (ein Tippfehler dort ist dauerhaft AUS und sieht aus wie „noch
nicht angeschaltet").

**GitHub-Secrets:** `SSH_PRIVATE_KEY` (Deploy-Key), `VPS_HOST`, `VPS_DEV_HOST`,
`VPS_PROXY_HOST`, `VPS_PROXY_USER`, `VPS_USER`, `VPS_SSH_PORT`, `VPS_KNOWN_HOSTS`
(Host-Schlüssel der drei Rechner; ohne bricht jeder SSH-Schritt ab, Anleitung in
`docs-site/…/betrieb.md`), `ANTHROPIC_API_KEY` (für `docs-review.yml`),
`CLAUDE_CODE_OAUTH_TOKEN` (für `claude.yml`, s. u.), `CARTO_API_KEY`
(Kartenkacheln, s. u.). Der Deploy-Key geht nur an
`.github/actions/ssh` und `.github/actions/ssh-config`.

**Code-Review auf Zuruf:** `@claude` in einem PR-Kommentar, einem Review oder
an einer Zeile startet [`claude.yml`](../../.github/workflows/claude.yml) — ohne
Erwähnung läuft nichts. Bezahlt wird aus Tims Claude-Abo statt über die API;
das Token erzeugt `claude setup-token` und hält ein Jahr. Claude darf nur
lesen und kommentieren, und auslösen dürfen nur Konten mit Schreibrecht: Das
Repo ist öffentlich, sonst könnte jede*r das Abo aufbrauchen.

**Kartenkacheln brauchen einen Key.** Seit 08/2026 brennt CARTO ein
„API KEY REQUIRED"-Wasserzeichen in jede Kachel, die ohne Key abgerufen wird —
die Karte funktioniert weiter, sieht aber kaputt aus. Beide Deploy-Workflows
reichen `CARTO_API_KEY` als `NEXT_PUBLIC_CARTO_API_KEY` in den `npm run
build`; gebaut wird die URL zentral in
[`web/frontend/lib/basemap.ts`](../../web/frontend/lib/basemap.ts), **keine
Kachel-URL direkt in eine Komponente schreiben**. Zwei Fallen: Der Parameter
heißt `key`, nicht `api_key` — ein falscher Name liefert Status 200 samt
Wasserzeichen, der Fehler sieht also aus wie „Key wirkt nicht". Und weil
`NEXT_PUBLIC_` zur **Build-Zeit** einkompiliert wird, wirkt ein neuer Key erst
nach einem Neubau, nicht nach einem bloßen Service-Neustart. Lokal gehört der
Key in `web/frontend/.env.local` (gitignored) — ins Repo nie, das ist
öffentlich.

### Dev-Umgebung (dev.ratslotse.de)

Eigene VM neben Prod, mit eigenen Datenbanken/Secrets (kein Mail-Versand,
keine Crons). **Seit 17.10.2026 ohne Basic-Auth** — sie stand dem MCP-Zugang
im Weg (Basic-Auth und Bearer-Token wollen beide den `Authorization`-Header),
und angemeldet wird ohnehin per Konto. Zwei Dinge halten dev seitdem zu:
`SIGNUP_REQUIRES_APPROVAL=1` in der `.env` (neue Konten beginnen als
`disabled` und werden im Admin-Panel unter *Web-Nutzer*innen* freigeschaltet —
ohne Mailversand wären sie sonst sofort aktiv, auf dem Dev-LLM-Schlüssel) und
**keine Indexierung**: `robots.ts` sperrt im Dev-Build alles, Caddy schickt
zusätzlich `X-Robots-Tag: noindex`. **Jeder Push auf den Branch `dev`** deployt
dorthin (`.github/workflows/deploy-dev.yml`, ohne Test-Gate — die Tests laufen
auf jedem PR). Die Dev-VM zieht per `git fetch` + `reset --hard`, baut
Frontend + Backend-Deps und startet ihre Services neu. Prod bleibt davon
komplett unberührt. **Kein Force-Push auf `dev`** — der Branch trägt seit dem
Umbau gemeinsame Historie.

**Eine zweite Instanz gibt es nicht mehr.** Von 09 bis 11/2026 lief auf
derselben VM feature.ratslotse.de (Branch `feature`, eigene Datenbanken) und
daneben ein Datenbank-Betrachter unter db.dev.ratslotse.de. Beide wurden seit
Wochen nicht mehr benutzt und am 15.11.2026 abgebaut. Was auf Prod noch nicht
zu sehen sein soll, liegt hinter einem Feature-Schalter (s. u.); auf dev ist
ohnehin alles an.

## Changelog-Pflicht

Jeder nutzerrelevante PR legt **eine Datei** an:
`changelog.d/<slug>.md` — Frontmatter `kategorie: hinzugefuegt | geaendert |
behoben`, darunter der Eintrag im gewohnten Stil (deutsch, fett beginnender
Kernsatz), **ohne PR-Nummer**:

```markdown
---
kategorie: hinzugefuegt
---

**Kernsatz fett.** Dann der Fließtext.
```

**Ein Feature hinter einem Schalter** trägt `schalter: <key>[, …]` im
Frontmatter. Der Schnitt lässt das Fragment liegen, bis die Version den
Schalter freigibt (`changelog_schnitt.py x.y.z --freigeben <key>,…`), und die
Changelog-Seite zeigt es außerhalb von dev nicht. Sonst beschreibt der
öffentliche Changelog etwas, das auf Prod aus ist.

**Keine Überschrift im Fragment.** Der Text wird zu *einem* Listenpunkt
zusammengezogen; ein `### …` darin landet mitten im Satz. `--pruefen` weist
das seit 09/2026 ab — davor stand #816 als „- ### Kurzfassungen: … Die
Tragweite-Gründe …" im Changelog. Mehrere Absätze sind dagegen in Ordnung,
sie werden zu einem Fließtext verbunden.
Ein Fragment je PR heißt: zwei parallele Zweige fassen nie dieselbe Datei an,
der Merge kollidiert also nicht mehr im Changelog — und die Nummer muss
niemand raten (sie existiert beim Schreiben ja noch gar nicht).
Direkt in `## [Unreleased]` eingetragene Einträge bleiben gültig; beide Wege
koexistieren, der Schnitt kommt mit beiden zurecht.
**Versionsschnitt** (gehört in den Release-PR):
`.venv/bin/python scripts/changelog_schnitt.py x.y.z [--trocken]` — hängt an
jedes Fragment die PR-Nummer aus dem Squash-Commit, der es angelegt hat,
sortiert es unter `## [x.y.z] – Datum` in seinen Abschnitt, löscht die
Fragmente, zieht die Compare-Links am Dateiende nach und setzt die
**App-Version** (`MARKETING_VERSION` in `ios/`) auf dieselbe Zahl. Danach — **nach dem
Merge des Release-PRs** — annotierten Git-Tag `vx.y.z` setzen, pushen und
daraus das GitHub-Release machen:

```bash
git tag -a vx.y.z -m "Ratslotse x.y.z" && git push origin vx.y.z
.venv/bin/python scripts/changelog_schnitt.py x.y.z --release --titel "vx.y.z — …"
```

**Eine Major-Version bekommt zusätzlich eine Karte.** „Neu bei Ratslotse"
zeigt Nutzer*innen beim nächsten Öffnen, was dazugekommen ist, und geht auf
Knopfdruck als Mail und Push raus. Der Text steht kuratiert als Code in
[`kern/releases.py`](../../kern/releases.py) und gehört in denselben Commit wie der
Schnitt; `changelog_schnitt.py x.y.0 --highlights` schlägt einen Entwurf aus
den Fragmenten vor. **Nur die großen Sachen** — höchstens vier, jede mit
einem Ziel in der App; Minor- und Patch-Versionen bekommen gar keine
(`tests/test_releases.py` hält das). **Bis 09/2026 galt die Karte für jede
Minor** — gehalten hat sich das nicht: 2.3.0 bis 2.7.0 gingen alle ohne
raus, weil die Kuratierung Handarbeit ist und die Clips eine eigene Runde
brauchen. Tims Entscheidung 21.09.2026: lieber vier Karten im Jahr, die
jemand gemacht hat, als eine Regel, die zwanzig Mal gebrochen wird.
`2.2.0` bleibt als Bestand stehen (`KARTE_BESTAND` in `kern/releases.py`) —
die Karte stand auf Prod, und die Liste ist eine Geschichte. Der Titel ist ein **Name nach dem Hauptfeature** („Das
Teilen-Update"), kein Halbsatz. Jedes Highlight bringt einen **kurzen Clip**
mit, in dem man das Feature bedient sieht — aus einem Drehbuch in
`web/frontend/release-clips/<version>.mjs`, aufgenommen und geschnitten von
`scripts/release_clips.py` und seit 3.0.0 gerahmt mit Remotion (`web/clips/`:
Intro mit dem Weg zum Feature, Untertitel je Schritt, Lupe statt Zoom;
Ablage `web/frontend/public/neuigkeiten/<version>/`,
immer hell; im Browser 16:9, in der App das ganze Telefon) — die
Karte ist eine Bühne zum Blättern, keine Stichpunktliste. Verschickt wird von
Hand im Admin-Panel unter *Neuigkeiten*, ein paar Tage nach dem Deploy:
Ausliefern und Ankündigen sind zwei Entscheidungen.

**Die Karte hängt an ihren Schaltern** (`Release.schalter`, seit 10/2026).
Sie erscheint erst und lässt sich erst verschicken, wenn alle Features an
sind, die sie ankündigt. Anlass: Die 3.0.0-Karte lag fertig auf dev, als
2.11.0 nur Code nach Prod bringen sollte, und `pending_for` hätte sie jedem
Konto gezeigt, obwohl Lotti, Mein Viertel und die Ideen dort aus waren.

Der zweite Befehl war bis 09/2026 Handarbeit und fiel deshalb dreimal aus:
v1.14.0, v1.15.0 und v2.0.0 lagen als Tags bei GitHub, ohne dass ein Release
daraus wurde — die Release-Seite zeigte wochenlang v1.13.2 als „Latest". Ein
Tag allein erscheint dort nur unter „Tags". `--release` nimmt den fertigen
Abschnitt aus `CHANGELOG.md`, prüft Tag und Doppelanlage und kürzt einen zu
langen Jahrgang (GitHub: 125.000 Zeichen) auf die Kernsätze samt Verweis,
statt zu scheitern. Die Seite ratslotse.de/changelog rendert zur
Build-Zeit `CHANGELOG.md` **plus** die offenen Fragmente (sie stehen dort
unter „Unreleased") — für Leser*innen ändert sich dadurch nichts.
