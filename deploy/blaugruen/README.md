# Blau/Grün: Deploy ohne Ausfall

Seit 12/2026 läuft Ratslotse in **zwei Farben**, erst auf dev (07.12.), dann
auf Prod (siehe unten, „Prod“). Bis dahin startete jeder Deploy die Dienste
neu, und die Seite war in dieser Zeit weg. Auf Prod waren das rund zwei
Minuten je Deploy hinter der Wartungsbarriere (am 06.12.2026 acht Deploys).

```
Edge-Caddy ──▶ :3000 ┐                  ┌─▶ nwz-web-frontend@blau  127.0.0.1:3001 ─▶ API blau  :8001
                     ├─ nginx-Weiche ───┤
Skripte    ──▶ :8000 ┘   (aktiv.conf)   └─▶ nwz-web-frontend@gruen 127.0.0.1:3002 ─▶ API gruen :8002
```

- **Die Weiche** ist ein nginx auf der VM. Sie hält die beiden Adressen, die
  alles andere schon kennt: `:3000` (dorthin leitet der Edge) und
  `127.0.0.1:8000` (Rauchprobe, Skripte, die Rewrites des Frontends). Wohin sie
  zeigt, bestimmt ein Symlink: `/etc/nginx/ratslotse/aktiv.conf` →
  `upstream-blau.conf` oder `upstream-gruen.conf`.
- **Eine Farbe** ist ein Paar aus API und Frontend mit eigenen Ports und
  eigenem Build (`web/frontend/.next-blau`, `.next-gruen`). Ihr Frontend fragt
  die API derselben Farbe. So lässt sich das neue Paar prüfen, bevor es
  jemand sieht.
- **Der Deploy** (`scripts/blaugruen.py deploy`) bekommt den Build in
  `web/frontend/.next-build`: seit 12/2026 im Runner gebaut und auf der VM
  neben dem laufenden Dienst ausgepackt. Dann startet er die andere Farbe mit dem neuen Build und
  prüft sie (Rauchprobe gegen ihre API, Startseite samt verlinktem Skript).
  Danach stellt er die Weiche um und prüft noch einmal durch die Weiche. Erst
  dann stoppt er die alte Farbe, nach 10 s Auslauf.
- **Umschalten** ist ein nginx-Reload. Laufende Anfragen enden auf der alten
  Farbe, neue gehen an die neue. Ist die Probe durch die Weiche rot, schaltet
  der Deploy zurück. Die alte Farbe läuft bis dahin noch.

## Was es nicht löst

- **Migrationen.** Die neue Farbe öffnet die Datenbanken und migriert sie,
  während die alte noch ausliefert. Die alte läuft dann kurz mit altem Code
  auf neuem Schema. Auf dev ist das in Ordnung. Auf Prod darf ein Deploy mit
  anstehender Migration weiter nur hinter der Wartungsbarriere laufen
  (siehe „Prod“).
- **Code auf der Platte.** Der Deploy tauscht Python-Code und `node_modules`
  vor dem Start der neuen Farbe aus. Die alte läuft also bis zum Umschalten auf
  Dateien, die nicht mehr ihre sind. Das war mit dem Neustart vorher genauso,
  nur kürzer.
- **Laufende Recherchen** („Gründliche Recherche“) überleben einen Deploy wie
  bisher nicht. Ihr Thread lebt im Prozess der alten Farbe. Neu ist, dass die
  neue Farbe sie beim Start nicht mehr als verwaist abräumt, solange die alte
  noch antwortet (`RATSLOTSE_ANDERE_API`). Die alte markiert ihre eigenen beim
  Stoppen als Fehler. Der Client bietet dann „Fortsetzen“ an.

## Speicher

Während des Wechsels laufen beide Farben, also zwei APIs. Eine API braucht
nach dem Start rund 2 GB (Modelle und Suchmatrizen) und wächst im Betrieb auf
rund 4 GB. Ein Deploy hält also kurz die gewachsene alte und die frische neue:
auf dev in der Spitze rund 6,5 GB, auf Prod rund 7,5 GB. Seit 12/2026 läuft dev
als Container auf der Prod-VM (16 GB): dev höchstens 7 GB und 2 GB Swap, damit
Prod auch während eines Deploys von dev genug bleibt. Mit 5 GB und
ungedecktem Swap füllte dev im Dezember 2026 den Swap der VM und hing in der
Rauchprobe; gemessen wurde vorher nur direkt nach einem Start. Den
Frontend-Build, früher die größte Spitze, macht seit 12/2026 der Runner.

## Dateien

| Datei | Wohin (`einrichten.sh`) |
|---|---|
| `blau.env`, `gruen.env` | `/etc/ratslotse/` – Ports, Build-Verzeichnis; daraus entstehen `upstream-*.conf` |
| `nginx-ratslotse.conf` | `/etc/nginx/sites-available/ratslotse` |
| `durchreichen.conf` | `/etc/nginx/ratslotse/` – reicht Anfragen unverändert durch (X-Forwarded-For, Ströme; `client_max_body_size` steht in `nginx-ratslotse.conf`) |
| `nwz-web-api@.service`, `nwz-web-frontend@.service` | `/etc/systemd/system/` (Instanz = Farbe) |
| `ratslotse-umschalten` | `/usr/local/sbin/` – das einzige, was die Weiche umstellt (root) |
| `kompression.conf` | `/etc/nginx/ratslotse/` – Brotli/gzip for `:3000` (see "Kompression") |
| – | `/srv/ratslotse/statisch/` – the builds' static files for nginx, owned by the deploy user |
| – | packages `libnginx-mod-http-brotli-filter`, `libnginx-mod-http-brotli-static` |
| – | `/etc/sudoers.d/ratslotse-blaugruen` – start/stop/restart/status/reset-failed je Farbe und `ratslotse-umschalten blau/gruen`, sonst nichts |

## Einrichten

Als root, einmal je VM. Das Skript liest nur die Dateien neben sich. Es läuft
also auch aus einer Kopie, solange `~/app` noch den alten Stand hat:

```bash
sudo bash deploy/blaugruen/einrichten.sh /home/NUTZER/app
```

Beim ersten Lauf zieht es die laufenden Dienste um. Die aktive Farbe (anfangs
blau) startet neben den alten Units. Antwortet sie, übernimmt nginx die Ports.
Dazwischen liegt rund eine Sekunde ohne Dienst. Die alten Units
`nwz-web-api`/`nwz-web-frontend` werden maskiert, ihre Dateien liegen danach
in `/etc/ratslotse/alt/`. Ein Befehl von früher (`systemctl restart
nwz-web-api`) scheitert damit laut, statt der Weiche die Ports wegzunehmen.
Ein zweiter Lauf frischt nur die Konfiguration auf.

**Die Reihenfolge zählt auf dev:** zuerst die VM einrichten, dann den
Workflow mergen, der `blaugruen.py` aufruft. Umgekehrt scheitert der Deploy
mit „nicht für Blau/Grün eingerichtet“, und die alten Dienste laufen weiter.
`deploy.yml` (Prod) kommt mit beidem zurecht: Ohne Weiche nimmt es den alten
Weg. Dort also erst mergen, dann einrichten.

## Kompression

Since 12/2026 nginx compresses, not Next. Next only knows gzip; nginx sends
Brotli to every browser that accepts it (97 % of them, caniuse) and gzip to
the rest. Measured on the scripts and stylesheets of `/haushalt`: gzip 612 KB,
Brotli at quality 5 on the fly 555 KB (−9 %), Brotli at quality 11 503 KB
(−18 %). Quality 11 takes about 5 s per MB, so it happens once per build:

1. **Runner:** `web/frontend/scripts/vorkomprimieren.mjs` writes a `.br`
   (quality 11) and a `.gz` (level 9) next to every script and stylesheet in
   `.next-build/static` (deploy-dev.yml, deploy.yml).
2. **VM:** `scripts/blaugruen.py` copies `static/` of the new build and of the
   one serving now to `/srv/ratslotse/statisch/_next/static/` before the new
   colour starts. The names carry a content hash, so builds share the folder;
   a file no build touched for 14 days is deleted. A tab opened before a
   deploy thus still finds its scripts. Outside `/home` on purpose: the home
   directory is 750, and nginx must not see the rest of it.
3. **nginx:** `location ^~ /_next/static/` serves from there with
   `brotli_static`/`gzip_static` and the headers Next would send
   (`Cache-Control … immutable`, `nosniff`, HSTS). A missing file goes to Next.
   Everything else Next renders, `kompression.conf` packs on the fly
   (quality 5). `127.0.0.1:8000` stays uncompressed.
4. **Next** sends plain on the servers: `RATSLOTSE_KOMPRESSION=nginx` in
   `blau.env`/`gruen.env` switches `compress` off in `next.config.mjs`.
   Locally and in CI Next keeps gzipping.

**Streams stay uncompressed.** A compressing filter holds small pieces back
until a block is full; Lotti's answer would arrive in lumps (FS-11). No
`text/event-stream` in `kompression.conf`; `tests/test_nginx_kompression.py`
holds that.

**Order is harmless.** Until `einrichten.sh` has run, `/srv/ratslotse/statisch`
and the variable are missing, and everything works as before (Next gzips,
nginx passes it on). Code from before this change ignores the variable.

## Im Betrieb

```bash
python3 scripts/blaugruen.py status     # Weiche, beide Farben, Ports
python3 scripts/blaugruen.py neustart   # aktive Farbe neu starten (mit Ausfall)
sudo systemctl status nwz-web-api@blau  # Journal einer Farbe
```

`neustart` ist für den Tausch einer Datenbank gedacht (`ops-dev-mirror.yml`).
Er hat einen kurzen Ausfall, weil es für die andere Farbe keinen Build gibt.
Auf **dev** (`APP_BASE_URL` auf `dev.ratslotse.de` oder `FEATURE_FLAGS=*` in
`.env`) zieht `neustart` vor dem Dienst-Neustart die kuratierten Themenakten
über `scripts/build_matters.py --nur-themenakten` (~2–3 s, ohne LLM, mit
Datei-Sperre) nach — so greift die Materialisierung auch vor einem Release,
wenn der zeitgesteuerte Spiegel noch `scripts/dev_mirror.py` aus `main` nutzt.
Auf **Prod** fasst `neustart` die Datenbank ausdrücklich nicht an.

## Rückbau

```bash
sudo bash deploy/blaugruen/einrichten.sh /home/NUTZER/app --rueckbau
```

Holt die alten Units zurück, kopiert den Build der aktiven Farbe nach `.next`,
schaltet nginx ab und entfernt sudoers und Site. Danach muss auch der Workflow
wieder den alten Weg gehen (`git revert` des Commits mit `blaugruen.py`).

## Prod

`deploy.yml` wählt vor Barriere und rsync einen von drei Wegen (Schritt
„Deploy-Weg wählen“):

| Weg | Wann | Ablauf |
|---|---|---|
| `blaugruen` | Weiche da, keine Schema-Datei geändert | wie dev: andere Farbe starten, prüfen, umschalten. Kein Ausfall. |
| `wartung` | Weiche da, Schema geändert oder unklar | Wartungsbarriere, API der aktiven Farbe aus, Snapshot, Migration, Vorprobe, Neustart derselben Farbe. Rund zwei Minuten Wartungsseite. |
| `alt` | keine Weiche (vor dem Einrichten, nach dem Rückbau) | derselbe Barriere-Weg mit `nwz-web-api`/`nwz-web-frontend` |

**Ob sich das Schema ändert**, entscheidet `scripts/deploy_weg.py`. Die
Migrationen sind keine nummerierte Liste, sondern Schritte, die bei jedem
Öffnen der Datenbank nachsehen. Deshalb vergleicht das Skript den
ausgelieferten Commit (`data/.ausgeliefert`, schreibt der Deploy am Ende) mit
dem neuen: Ändert sich eine Datei, die vorher oder nachher DDL oder
Migrationsschritte enthält, geht es hinter die Barriere (ohne `tests/` und
`scripts/`). Das ist grob: Vom 20.11. bis 08.12.2026 hätte es 16 von 60
Deploys hinter die Barriere geschickt, 44 wären ohne Ausfall gelaufen. Fehlt
`data/.ausgeliefert` oder kennt GitHub den Commit nicht, gilt die Barriere.
Von Hand erzwingen: „Run workflow“ mit dem Haken „Mit Wartungsbarriere“.

Was die Units beim Namen nennt, fragt `python3 scripts/blaugruen.py
einheiten` (die aktive Farbe, ohne Weiche die alten Namen): der Cutover in
`deploy.yml`, `ops-wartungsbarriere.yml`. `scripts/alarm.py` und die
sudo-Prüfung in `scripts/verify_release_runtime.py` lesen die Weiche selbst,
weil sie über stdin laufen.

**Speicher auf Prod** (gemessen 08.12.2026): 7,8 GB, die API belegt rund
2,8 GB. Zwei APIs passen für die Überlappung nebeneinander.

**Einen Schalter in der `.env` ändern** (Feature-Flags, `APP_MIN_BUILD`):
Die `.env` wird beim Start gelesen. `python3 scripts/blaugruen.py neustart`
startet die aktive Farbe neu, mit kurzem Ausfall.
