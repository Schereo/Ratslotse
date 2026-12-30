# scripts/

Übersicht aller Skripte und wie sie ausgeführt werden. **Nicht verschieben** —
mehrere Skripte importieren sich gegenseitig per `from scripts.<name> import …`
und die Cron-/systemd-Pfade auf dem Server verweisen auf diese Speicherorte.

## Geplant (Cron)

Zeitpläne stehen in den jeweiligen Docstrings; maßgeblich ist die laufende
`crontab -l` auf dem Server (Einrichtung: [../CLAUDE.md](../CLAUDE.md)).

| Skript | Schedule | Zweck |
|--------|----------|-------|
| `backup_db.py` | `0 3 * * *` | SQLite-Backup (7 Tages- + 4 Wochenstände je DB) |
| `check_committees.py` | `0 7 * * *` | Ausschuss-Tagesordnungen prüfen, benachrichtigen |
| `check_council.py` | `0 8,14 * * *` | Stadtratssitzungen auf Themen-Matches prüfen |
| `check_protocols.py` | `0 9 * * *` | Protokolle parsen → ruft die Sub-Steps (s.u.) |
| `check_council_videos.py` | `30 10 * * *` | Vorläufige Abstimmungsergebnisse aus O1-Aufzeichnungen lesen |
| `remind_setup.py` | `0 11 * * *` | Eine Erinnerungsmail je Konto mit offener Einrichtung (≥ 48 h) |
| `record_council_livestream.py` | `0 13 * * *` (UTC) | O1-Livestream aufnehmen, transkribieren und vorläufig auswerten |
| `abendmeldungen.py` | `0 18 * * *` | Vorabend-Erinnerung (täglich) + Wochenüberblick (sonntags), Design 30a |
| `weekly_enrich.py` | `0 3 * * 0` | LLM-/Embedding-Backfills → ruft die Sub-Steps (s.u.) |
| `check_finanzdaten.py` | 14-tägig `30 4 * * 0` | Neue Haushalts-Jahrgänge aus dem Anlagenbestand nachziehen; meldet ausbleibende Jahrgänge |

### Produktionsvoraussetzungen für Video und Livestream

Der Produktions-Deploy prüft diese Voraussetzungen vor der Codeübertragung,
ändert sie aber nicht: Beide Cron-Einträge müssen aktiv sein und mit
`.venv/bin/python` laufen, `yt-dlp` muss entweder in `.venv/bin` oder im `PATH`
liegen und das auf der VM erprobte FFmpeg-Build unter `~/bin/ffmpeg`. Außerdem
muss `.env` einen nichtleeren `OPENROUTER_API_KEY` sowie für Release 2.0
`APP_MIN_BUILD=19` oder höher enthalten. Die Modellvariablen dürfen fehlen;
dann gelten die im Code dokumentierten Defaults.

Der Server läuft auf UTC. Der Mitschnitt startet deshalb um 13 Uhr UTC, also
je nach Sommerzeit um 14 oder 15 Uhr in Oldenburg; der Job wartet intern bis
fünf Minuten vor dem lokalen Sitzungsbeginn. Ein Cron um 16 Uhr UTC käme im
Sommer erst um 18 Uhr Ortszeit und könnte den Sitzungsanfang verpassen.

Der Preflight ist absichtlich read-only und überschreibt keine Crontab. Ob der
OpenRouter-Key Zugriff auf die gewählten Modelle hat und ob der externe
HLS-Stream aktuell demuxt werden kann, bleibt ein separater produktiver Canary;
ein Offline-Check könnte beides nicht belastbar nachweisen.

Vor den vorwärtsgerichteten Release-Migrationen legt der Deploy zusätzlich
`data/.release-maintenance` an und stoppt den API-Dienst. Bereits laufende
Python-Prozesse aus dem Checkout sowie fremde offene SQLite-Handles müssen
verschwunden sein. Danach sperrt `prepare_release_databases.py` beide
autoritativen Datenbanken gegen Writes, erzeugt je einen eindeutigen
`*_predeploy_*.sqlite`-Snapshot und ein JSON-Manifest mit SHA-256,
Schema-Hash und Zeilenzahlen aller Tabellen. Die Tages-Rotation von
`backup_db.py` lässt diese Snapshots liegen; stattdessen räumt
`prepare_release_databases.py` selbst auf und behält die jüngsten drei
Deploys (`SNAPSHOT_RETENTION`) — bis 20.09.2026 blieb jeder liegen, 97
Deploys füllten so 71 GB und die Prod-Platte war voll. Erst nach explizitem Lauf
beider Migrationsstapel und erneutem `quick_check` entfernt der Workflow die
Barriere. Scheitert ein Schritt, bleiben Marker und API-Stopp bestehen; ein
Restore erfolgt nie automatisch, weil inzwischen entstandene Writes sonst
verloren gehen könnten.

## Sub-Steps (von einem Cron-Skript aufgerufen, nicht selbst geplant)

`check_protocols.py` importiert und ruft der Reihe nach:
`backfill_protocols.py` · `classify_decisions.py` · `extract_amounts.py` · `track_goals.py` ·
`extract_decision_locations.py` · `geocode_decision_locations.py`

`weekly_enrich.py` startet per Subprocess:
`extract_entities.py` → `describe_entities.py` → `geocode_entities.py` →
`embed_decisions.py` → `match_topics_decisions.py` → `generate_field_recaps.py`

> `embed_decisions.py` braucht **fastembed** (ONNX), das bewusst **nicht** in
> `requirements.txt` steht. Details: [../CLAUDE.md](../CLAUDE.md) → „Ähnliche Beschlüsse".

## Manuelle Ops-/Backfill-Tools (bei Bedarf von Hand)

| Skript | Wann |
|--------|------|
| `grant_admin.py` | Adminrechte an ein **bestehendes** Konto geben (Erst-Einrichtung ohne Mail-Versand, ausgesperrter Admin) |
| `update_disposable_domains.py [--schreiben]` | Wegwerf-Domain-Liste (`kern/disposable_email_domains.txt`) aus dem Upstream nachziehen; Vorgabe ist der Bericht |
| `refresh_sessions.py [--limit N] [--ksinr …]` | Viele vergangene Sitzungen auf einmal neu aus dem Ratsinfo lesen (täglich macht das `check_protocols.py` für 40) — nach einer Änderung am Scraper; tritt für einen Deploy zur Seite und macht beim nächsten Aufruf weiter |
| `reextract_protocols.py` | Beschlüsse neu extrahieren nach Prompt-Änderung |
| `fix_decision_redirects.py [--write]` | Einmalig: Weiterleitungen für die im Dezember 2026 verlorenen Beschluss-IDs eintragen und Verweise auf verschwundene Beschlüsse löschen (Bericht-Default) |
| `build_decisions_fts.py` | Volltext-Index der Beschlüsse neu bauen |
| `fix_outcome_summaries.py [--probe --limit 20] [--schreiben]` | Kurzfassungen abgelehnter/vertagter Punkte neu schreiben, die das Ergebnis verschweigen, dazu `vote` bei „einstimmig bei N Enthaltungen“ (Bericht-Default; `--probe` misst die Kosten, ohne zu schreiben) |
| `fix_speech_summaries.py [--schreiben]` | Einzelne automatische Zusammenfassungen von Wortbeiträgen nach dem Protokoll richtigstellen, von Hand geschrieben (Bericht-Default) |
| `extract_decision_locations.py --full` | Einmaliger Orts-Backfill; danach inkrementell über `check_protocols.py` |
| `geocode_decision_locations.py` | Neue Beschluss-Orte geokodieren sowie stabile Katalog- und Ortsbereichs-IDs ableiten |
| `revalidate_decision_locations.py [--apply]` | Gespeicherte Ortslinks mit aktuellen Präzisionsregeln prüfen/reparieren (Dry-Run-Default) |
| `purge_nwz_data.py` | Gescrapte NWZ-Artikeldaten aus den DBs entfernen (Dry-Run-Default) |
| `ingest_finanzberichte.py`, `ingest_pruefberichte.py` | **Alle** Haushalts-Jahrgänge neu einlesen — der Weg, einen verbesserten Parser über den Bestand zu ziehen. Neue Jahrgänge holt `check_finanzdaten.py` von allein; diese Skripte fassen auch Vorhandenes an |
| `ingest_haushalt.py` | Haushaltsplan eines Jahres von oldenburg.de laden (der Cron lädt bewusst nichts herunter) |
| `check_namensformen.py` | Bericht: Welche Namensformen könnten zu **einer** Person gehören? Schreibt nichts — geprüfte Paare trägt ein Mensch in `council/namensformen.py` ein |

> **Ersten Admin einrichten:** Die Registrierung vergibt keine Rollen. Die Adresse
> aus `WEB_ADMIN_EMAIL` wird zum Admin, sobald sie ihre E-Mail bestätigt hat (und
> nur, solange es noch keinen Admin gibt). Ohne `RESEND_API_KEY` gibt es keinen
> Bestätigungslink — dann nach der Registrierung:
> `.venv/bin/python scripts/grant_admin.py <adresse>`. Das Skript legt nie ein
> Konto an; Exit-Code 1 heißt „Adresse nicht registriert".

## Entwicklung / QA

| Skript | Zweck |
|--------|-------|
| `eval_ai.py` | Regressions-Guard gegen das Gold-Set (siehe [../eval/README.md](../eval/README.md)) |
| `changelog_schnitt.py` | Versionsschnitt: die Fragmente aus `../changelog.d/` in `../CHANGELOG.md` gießen (`<x.y.z>`, `--trocken`, `--pruefen`). Läuft im Release-PR, nicht per Cron |
