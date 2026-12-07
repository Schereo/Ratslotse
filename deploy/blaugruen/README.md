# Blau/Grün: Deploy ohne Ausfall

Seit 12/2026 läuft Ratslotse auf dev in **zwei Farben**. Prod folgt, sobald
sich das auf dev bewährt hat (siehe unten, „Prod“). Bis dahin startete jeder
Deploy die Dienste neu, und die Seite war in dieser Zeit weg. Auf Prod waren
das rund 40 Sekunden je Deploy (am 06.12.2026 acht Deploys).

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
- **Der Deploy** (`scripts/blaugruen.py deploy`) baut wie bisher neben dem
  laufenden Dienst. Dann startet er die andere Farbe mit dem neuen Build und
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
  anstehender Migration weiter nur hinter der Wartungsbarriere laufen.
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

Während des Wechsels laufen beide Farben, also zwei APIs. Auf dev braucht eine
API rund 2,1 GB (Modelle und Suchmatrizen), die VM hat 3,8 GB und 4 GB Swap.
Für die rund 30 s Überlappung wird ausgelagert. Das war mit der Vorprobe
vorher genauso. Für Prod vorher messen: Zwei APIs plus Crons müssen in den
Arbeitsspeicher der VM passen.

## Dateien

| Datei | Wohin (`einrichten.sh`) |
|---|---|
| `blau.env`, `gruen.env` | `/etc/ratslotse/` – Ports, Build-Verzeichnis; daraus entstehen `upstream-*.conf` |
| `nginx-ratslotse.conf` | `/etc/nginx/sites-available/ratslotse` |
| `durchreichen.conf` | `/etc/nginx/ratslotse/` – reicht Anfragen unverändert durch (X-Forwarded-For, Ströme, keine Größengrenze) |
| `nwz-web-api@.service`, `nwz-web-frontend@.service` | `/etc/systemd/system/` (Instanz = Farbe) |
| `ratslotse-umschalten` | `/usr/local/sbin/` – das einzige, was die Weiche umstellt (root) |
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

**Die Reihenfolge zählt:** zuerst die VM einrichten, dann den Workflow
mergen, der `blaugruen.py` aufruft. Umgekehrt scheitert der Deploy mit
„nicht für Blau/Grün eingerichtet“, und die alten Dienste laufen weiter.

## Im Betrieb

```bash
python3 scripts/blaugruen.py status     # Weiche, beide Farben, Ports
python3 scripts/blaugruen.py neustart   # aktive Farbe neu starten (mit Ausfall)
sudo systemctl status nwz-web-api@blau  # Journal einer Farbe
```

`neustart` ist für den Tausch einer Datenbank gedacht (`ops-dev-mirror.yml`).
Er hat einen kurzen Ausfall, weil es für die andere Farbe keinen Build gibt.

## Rückbau

```bash
sudo bash deploy/blaugruen/einrichten.sh /home/NUTZER/app --rueckbau
```

Holt die alten Units zurück, kopiert den Build der aktiven Farbe nach `.next`,
schaltet nginx ab und entfernt sudoers und Site. Danach muss auch der Workflow
wieder den alten Weg gehen (`git revert` des Commits mit `blaugruen.py`).

## Prod

Noch nicht umgestellt. Dafür fehlt:

1. In `deploy.yml` zwei Wege: Gibt es **keine anstehende Migration**, läuft
   der Deploy über Blau/Grün ohne Ausfall. Mit Migration bleibt es bei der
   Wartungsbarriere wie heute. Dafür braucht es eine Prüfung „Migrationen
   ausstehend?“, die nichts verändert. `prepare_release_databases.py` wendet
   sie bisher nur an.
2. `rsync --delete` im Prod-Deploy muss `.next-blau/` und `.next-gruen/`
   schützen, genauso wie heute `.next/`.
3. Alles, was auf Prod die Units beim Namen nennt, braucht die Farbe:
   `ops-wartungsbarriere.yml`, `scripts/verify_release_runtime.py`
   (sudo-Prüfung), `scripts/alarm.py --zustand`, die Runbooks im docs-site.
