# Lokal entwickeln

> Die Kurzfassung steht in der [`AGENTS.md`](../../AGENTS.md) im Repo-Root.
> Hier stehen die Einzelheiten und die Begründungen — das „Warum“, das
> man braucht, wenn eine Regel im Weg zu stehen scheint.

## Lokale Entwicklung

```bash
# Backend (FastAPI) — einmal einrichten
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt \
  -r web/backend/requirements.txt -c constraints.txt

# und dann starten. Der Starter sucht sich einen freien Port, verdrahtet die
# Datenbanken aus data/ und weigert sich, einen FREMDEN Prozess mitzubenutzen.
# Genau daran ist am 02.09.2026 eine halbe Stunde draufgegangen: Auf dem
# geratenen Port lag ein zwei Wochen alter Server einer anderen Sitzung, der
# eigene startete gar nicht — und `/api/health` antwortete trotzdem.
python scripts/dev.py start     # nennt Port, PID und die Zeile fürs Frontend
python scripts/dev.py status
python scripts/dev.py stop      # hält den EIGENEN an, nie einen fremden

# Frontend (Next.js)
cd web/frontend && npm ci
# Beispiel für Backend-Port 8600; den Port aus scripts/dev.py start verwenden:
BACKEND_URL=http://127.0.0.1:8600 NEXT_PUBLIC_API_BASE=http://127.0.0.1:8600 npm run dev

# Technik-Doku (separates Terminal im Repo-Root, Node ≥ 22.23.4)
npm --prefix docs-site ci && npm --prefix docs-site run dev

# Tests (Repo-Root)
.venv/bin/pip install -r requirements-dev.txt -c constraints.txt
.venv/bin/python -m pytest tests/ -q
```

Zwei SQLite-DBs unter `data/` (gitignored): `ratslotse.sqlite` (Konten, Themen, Gespräche)
und `council.sqlite` (Sitzungen, Beschlüsse). Beide werden lokal beim ersten Lauf
angelegt.

**Mit echten Daten arbeiten.** Leer angelegt taugen die beiden wenig: Eine
Liste, die nie mehr als drei Einträge sieht, bekommt keine Paginierung; ein
Titel, der nie lang wird, bricht erst auf dem Server um. Deshalb:

```bash
python scripts/lokale_daten.py hol    # Ratsdaten von dev (~220 MB, ~25 s)
python scripts/lokale_daten.py setz   # in data/ DIESES Worktrees legen
python scripts/saat_konten.py         # erfundene Konten dazu
```

Der Abzug liegt in `~/.cache/ratslotse` und wird von allen Worktrees geteilt;
`setz` legt je Worktree eine eigene Kopie an (auf APFS ein Copy-on-write-Klon,
der erst beim Schreiben Platz kostet). `stand` sagt, wie alt er ist, und warnt
ab zwei Wochen — gegen alte Daten zu prüfen fühlt sich an wie gegen echte.

**Weil der Zwischenspeicher geteilt ist, kann deine Kopie hinterherhinken.**
Holt eine andere Sitzung neu, fehlen dir ihre frischen Tabellen, ohne dass
etwas darauf hindeutet. `stand` vergleicht deshalb Kopie und Abzug und nennt,
was dir fehlt. Am 02.09.2026 stand `council_liquidity` deshalb lokal auf 0
Zeilen, während der Abzug 137 hatte — der naheliegende Schluss („der Ingest
ist ausgefallen") wäre falsch gewesen.

**Auf dev laufen keine Cron-Jobs — die Ratsdaten kommen nachts von Prod**
(seit 11/2026, `ops-dev-mirror.yml`, Logik in `scripts/dev_mirror.py`). Vorher
lief dev Prod davon: Am 23.11.2026 fehlten dort 18 % der Wortbeiträge, alle
Pressemitteilungen seit dem 26.08. und zwei Jahrgänge eines Ausschusses, und
der Gold-Lauf fand auf dev 142 statt 158 von 200 Belegen — jede Messung auf
dev war verzerrt. Der Spiegel leert die nutzerbezogenen Tabellen schon auf
Prod und lässt die Konten-Datenbank in Ruhe. **Wer auf dev etwas anreichert,
das Prod nicht hat** (ein Nachlauf hinter einem Schalter), trägt die Tabelle in
`DEV_ONLY_TABLES` ein; sonst ist sie am nächsten Morgen weg. Der Bericht des
Laufs nennt jede Tabelle, die dev voller hatte und die verloren ging. Seitdem
sind die Beschluss-ids auf dev und Prod dieselben. `ops-council-inventory.yml`
stellt die Bestände beider Server nebeneinander.

**Die Konten werden gebaut, nicht geholt.** Die echte Konten-Datenbank trägt
Adressen, Tokens und gespeicherte Gespräche; sie gehört auf kein Notebook. Aus
dem Abzug fallen deshalb auch die nutzerbezogenen Tabellen der Rats-Datenbank
heraus (die Liste dafür ist dieselbe, die das Konto-Löschen benutzt), dazu
Embeddings und Anlagen-Volltexte — zusammen gut 60 % der Datei, und für die
Arbeit an einer Oberfläche ohne Belang.

**Dev-Server-Konfig für Coding-Agents:** `.claude/launch.json` ist **nicht**
eingecheckt — Agent-Werkzeuge schreiben dort ihre eigenen Ports und Backends
hinein, das ist Arbeitsstand. Im neuen Checkout einmal
`cp .claude/launch.example.json .claude/launch.json`; die Vorlage trägt die
gemeinsamen Einträge (`frontend`, `docs`). Bis 08/2026 war die Datei getrackt,
weshalb sich session-eigene Konfigs in fremde PRs geschmuggelt haben.

## Woher „nwz" noch stammt

Das Paket hieß bis 08/2026 `nwz/` — ein Rest aus der Zeit, als hier ein
Zeitungs-Scraper lief. Der Inhalt hat damit nichts zu tun, deshalb heißt es
jetzt `kern/`.

Die Datenbank hieß bis 08/2026 ebenfalls so: `data/nwz.sqlite` mit der Variable
`NWZ_DB`. Sie heißt jetzt **`data/ratslotse.sqlite`** (`RATSLOTSE_DB`, für das
Kosten-Tracking `RATSLOTSE_SQLITE`). Vor dem Umstellen stand hier die Warnung,
ein Fehler dabei hieße „App startet mit leerer Datenbank" — deshalb zieht die
Datei sich beim Start **selbst** um (`kern/store.py::_umzug_von_nwz`): Ist die
neue nicht da und die alte schon, wird der WAL eingecheckt und umbenannt. Der
Schritt ist idempotent und darf stehen bleiben, bis alle Umgebungen einmal
gestartet sind.

Eine Stelle trägt den alten Namen weiter: **die systemd-Units**
`nwz-web-api` / `nwz-web-frontend` — Umbenennen braucht Root auf dem Server und
einen Nachzug in `deploy.yml`. (Der Link zur NWZonline-Suche auf Beschluss-
und Punkt-Seiten ist seit 11/2026 weg; er führte meistens ins Leere.)
