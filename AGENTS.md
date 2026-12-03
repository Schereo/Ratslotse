# Ratslotse

Ratslotse erschließt öffentliche Ratsinformationen aus Oldenburg: als
[Webanwendung](https://ratslotse.de) und native iOS-App, mit Recherche,
Quellenverweisen und Benachrichtigungen per E-Mail oder App-Push.

> Diese Datei ist die **Karte** der Projektregeln für Mitwirkende und
> Coding-Agents: je Regel ein, zwei Sätze und der Verweis auf die Einzelheiten.
> `CLAUDE.md` ist ein Symlink hierauf, ebenso in jedem Unterverzeichnis —
> Claude Code, Codex und andere Agents lesen dieselbe Datei. Wer eine Regel
> ändert, ändert sie hier oder in der verlinkten Detaildatei.
> Einstieg für Menschen: [CONTRIBUTING.md](CONTRIBUTING.md). Technik-Doku:
> [ratslotse.de/docs](https://ratslotse.de/docs) (Quelle in `docs-site/`).

## Repo-Struktur

| Pfad | Inhalt |
|------|--------|
| `council/` | Stadtrat-Scraper (SessionNet, Adresse in `council/ris.py`), Protokoll-Parsing, LLM-Klassifikation, Watcher |
| `kern/` | Geteilte Infrastruktur: LLM-Client (`llm.py`), SQLite-Store (`store.py`), E-Mail, Push, Prompts |
| `scripts/` | Cron-Jobs & Ops-Tools (`check_*.py`, `weekly_enrich.py`, `backup_db.py`, …) |
| `web/backend/` | FastAPI-Backend (uvicorn) |
| `web/frontend/` | Next.js-Frontend; **Designsprache: `web/frontend/DESIGNSPRACHE.md`** |
| `ios/` | Native SwiftUI-App für iPhone und iPad |
| `docs-site/` | Astro-Starlight-Technik-Doku |
| `docs/rules/` | Die Einzelheiten zu dieser Karte, auf Englisch (s. u. „Wo steht was“) |
| `changelog.d/` | Changelog-Fragmente: je PR eine Datei, beim Versionsschnitt eingesammelt |
| `eval/` | Eval-Harness für die LLM-Qualität |
| `kommunalwahl/` | Wahlprogramm-Vergleich, Kandidatenregister und Referenzdaten für den Wahlabend; Einstieg: `kommunalwahl/README.md` |
| `docs/archiv/` | Historische Planungen; keine aktuellen Arbeitsanweisungen |

## Wo steht was

| Datei | Worum es geht |
|---|---|
| [`web/frontend/DESIGNSPRACHE.md`](web/frontend/DESIGNSPRACHE.md) | **Designsprache** — Farben, Typo, Abstände, Bausteine, Interaktion, Anti-Patterns; Pflicht vor jeder UI-Arbeit |
| [`docs/rules/local-development.md`](docs/rules/local-development.md) | Lokal starten, echte Daten, der nächtliche dev-Spiegel, `launch.json`, woher „nwz“ stammt |
| [`docs/rules/checks-and-merging.md`](docs/rules/checks-and-merging.md) | `pruefe.py`, Browsertests, Doku-Prüfung, Typ-Sperrklinke, Hooks, Schichten, Mergen, Bild bei UI-PRs |
| [`docs/rules/deployment-and-releases.md`](docs/rules/deployment-and-releases.md) | Branch-Modell, Release, App-Vertrag, Deploy, Rauchprobe, Schalter, dev-Umgebung, Secrets, Changelog |
| [`docs/rules/configuration.md`](docs/rules/configuration.md) | Die `.env`-Variablen |
| [`docs/rules/accounts-and-permissions.md`](docs/rules/accounts-and-permissions.md) | Erster Admin, Rollen und Rechte, Wegwerf-Adressen, abgewiesene Registrierungen |
| [`docs/rules/jobs-and-monitoring.md`](docs/rules/jobs-and-monitoring.md) | Die Crons, pausierte Jobs, Deploy-Stopp, Fehlersammler, Herzschlag |
| [`docs/rules/code-conventions.md`](docs/rules/code-conventions.md) | Designsprache, keine echten Adressen im Repo, Prompts als Code, `notify.einreihen`, Ratsinfo-Adresse, fastembed |
| [`REZEPTE.md`](REZEPTE.md) | Aufgaben Schritt für Schritt: Endpunkt, Seite, Spalte, Cron, Rolle, Schalter, Release — und welcher Wächter welchen Fehler fängt |

**Regeln je Schicht.** In jedem größeren Verzeichnis liegt eine eigene
`AGENTS.md` (mit `CLAUDE.md` als Symlink) mit den Regeln, die genau dort
gelten; sie wird mitgelesen, sobald dort gearbeitet wird:

| Datei | Worum es geht |
|---|---|
| [`council/AGENTS.md`](council/AGENTS.md) | Scraper, Parser, Stores: Schema **und** Migration, Register mitpflegen |
| [`council/cities/AGENTS.md`](council/cities/AGENTS.md) | Städte-Speicher: ein Adapter je Ratsinformationssystem, Plausibilitätsprüfung nach jeder Ernte |
| [`kern/AGENTS.md`](kern/AGENTS.md) | Benachrichtigungen nur über `notify.einreihen`, LLM-Aufrufe, Cron-Takte |
| [`web/backend/AGENTS.md`](web/backend/AGENTS.md) | Neue Endpunkte: Antwortform in `antworten.py`, Vertrag neu schneiden |
| [`web/frontend/AGENTS.md`](web/frontend/AGENTS.md) | Nur über `lib/api.ts` ans Backend, Typen aus `lib/vertrag.ts`, Designsprache, Browsertests |
| [`ios/AGENTS.md`](ios/AGENTS.md) | XcodeGen-Nachzug, handgeschriebene Modelle, Decode-Fallen |
| [`scripts/AGENTS.md`](scripts/AGENTS.md) | Cron-Jobs: `run_guarded`, Takt in `kern/jobs.py`, Kennzahlen |
| [`tests/AGENTS.md`](tests/AGENTS.md) | Wann überhaupt ein Test (selten), Wächter-Tests, wie man einen baut |

## Arbeitsablauf

1. **Ein Auftrag, ein Branch, ein Pull Request.** Feature: Branch von `dev`,
   PR mit `--base dev`. Fix: Branch von `main`, PR mit `--base main`. Fremde,
   nicht zum Auftrag gehörende Änderungen gehören nicht in den Commit.
2. **Vor dem Push:** `python scripts/pruefe.py` (kurz: `--schnell`) — prüft
   dasselbe wie die CI. Browsertests lokal nur die Dateien zur eigenen
   Änderung. Läuft schon ein fremder Server, **nie** den Prozess beenden,
   sondern freie Ports nehmen (`E2E_PORT=3010 E2E_API_PORT=8012`).
3. **Hooks:** `git config core.hooksPath .githooks` — der Pfad muss
   **relativ** sein, sonst läuft `pre-push` in Worktrees lautlos nicht. In
   Claude Code erledigt das `scripts/hooks_einrichten.py` beim Start.
4. **UI-PRs:** Tim bekommt vor dem Merge ein Bild der geänderten Stelle. Auf
   `dev` wird danach gemergt, ohne auf ein OK zu warten; ein UI-PR gegen
   `main` wartet auf Tims OK.
5. **Mergen** mit `python scripts/merge_wenn_gruen.py --pr <nr>`, sobald die CI
   grün ist — nie von Hand. Bei roten Checks, Konflikten oder fehlenden Rechten
   nicht mergen, sondern den Blocker melden.
6. **Der Release** `dev` → `main` ist Handarbeit: Merge-Commit, **nicht**
   squashen; vorher `python3 scripts/ios_vertrag.py --ausgeliefert`. Ablauf in
   [`REZEPTE.md`](REZEPTE.md) unter „Einen Release fahren“. Den Rückmerge
   `main` → `dev` macht ein Workflow selbst.

Einzelheiten und Begründungen:
[`docs/rules/checks-and-merging.md`](docs/rules/checks-and-merging.md),
[`docs/rules/deployment-and-releases.md`](docs/rules/deployment-and-releases.md).

## Feste Regeln

- **Changelog:** Jeder nutzerrelevante PR legt `changelog.d/<slug>.md` an —
  Frontmatter `kategorie: hinzugefuegt | geaendert | behoben`, dann ein fett
  beginnender Kernsatz, **keine Überschrift, keine PR-Nummer**. Hinter einem
  Schalter zusätzlich `schalter: <key>`.
  → [deployment-and-releases](docs/rules/deployment-and-releases.md#changelog)
- **Keine echten E-Mail-Adressen im Repo**, auch nicht als Beispiel — dafür
  `example.org`. Das Repo ist öffentlich; nach dem Push hilft nur ein
  History-Rewrite. `scripts/lint_adressen.py` prüft vor jedem Commit.
  → [code-conventions](docs/rules/code-conventions.md)
- **Die Schichten zeigen nur nach unten:** `kern ← council ← app ← scripts`,
  daneben `eval`; die erlaubten Pfeile hält `tests/test_schichten.py`.
- **Typprüfung:** `kern/` und der Backend-Kern sind harter Gate; `council/`,
  die Router, `scripts/` und `eval/` stehen unter einer Sperrklinke — die Zahl
  der Befunde darf nur sinken. → [checks-and-merging](docs/rules/checks-and-merging.md)
- **Was auf Prod noch nicht an sein soll,** kommt hinter einen Schalter aus
  `kern/features.py` (Frontend: `useFeature`); auf dev sind alle an. Ein
  Schalter ist keine Rechteprüfung und trägt `fertig_wenn` und `docs`.
  → [deployment-and-releases](docs/rules/deployment-and-releases.md)
- **Gegen Rechte prüfen, nie gegen Rollennamen:** `require_permission("…")`,
  `lib/rechte.ts`, `User.can(_:)`. Rollen stehen nur in `kern/roles.py`.
  → [accounts-and-permissions](docs/rules/accounts-and-permissions.md)
- **Benachrichtigungen nur über `notify.einreihen`** — sonst umgehen sie
  Aus-Schalter, Nachtruhe und Tagesgrenze.
- **Crons** laufen in `run_guarded`; wer die crontab ändert, zieht den Takt in
  `kern/jobs.py` nach. Lange Schleifen reichen `stopp` durch und schreiben
  stapelweise. → [jobs-and-monitoring](docs/rules/jobs-and-monitoring.md),
  [`scripts/AGENTS.md`](scripts/AGENTS.md)
- **Prompts** stehen als Code in `kern/prompts.py`, nicht in der Datenbank.
- **Ratsinfo-Adressen** nur über `council/ris.py` (`ris.page_url`, `ris.get`, …)
  bzw. `web/frontend/lib/ris.ts`; **Kartenkacheln** nur über
  `web/frontend/lib/basemap.ts`.
- **Vor UI-Arbeit** die Designsprache lesen:
  [`web/frontend/DESIGNSPRACHE.md`](web/frontend/DESIGNSPRACHE.md).
- **Die Technik-Doku wird mitgeprüft:** Listen mit einer Quelle im Code
  entstehen per `python scripts/docs_reference.py`;
  `tests/test_docs_current.py` hält die geschriebenen Seiten gegen den Code.
- **Was nur dev anreichert** (eine Tabelle, die Prod nicht hat), gehört in
  `DEV_ONLY_TABLES` — sonst löscht sie der nächtliche Spiegel.
  → [local-development](docs/rules/local-development.md)
- **Tests sind die Ausnahme.** Eine Änderung wird durch Ausführen belegt —
  laufender Dienst, Bild, Skript gegen echte Daten. Einen Test gibt es nur, wo
  ein stiller Rückfall teuer ist (Parser, Migrationen, Rechte und Datenschutz,
  Zahlen, Benachrichtigungs-Riegel, Verträge), und als Wächter für
  Projektregeln. Keine Tests auf Texte, Konstanten, Mock-Aufrufe oder
  UI-Verhalten; wer einen schwachen Test anfasst, löscht ihn.
  → [`tests/AGENTS.md`](tests/AGENTS.md)
- **Die Datenbank heißt `data/ratslotse.sqlite`** (`RATSLOTSE_DB`); „nwz“ in
  Variablen und Unit-Namen ist ein Altname.

## Lokal starten

```bash
python scripts/dev.py start          # Backend auf freiem Port; nennt die Zeile fürs Frontend
python scripts/lokale_daten.py hol && python scripts/lokale_daten.py setz   # echte Ratsdaten
python scripts/saat_konten.py        # erfundene Konten
.venv/bin/python -m pytest tests/ -q
```

Einrichtung, Frontend und Doku-Server:
[`docs/rules/local-development.md`](docs/rules/local-development.md).
