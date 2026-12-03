# Prüfen und mergen

> Die Kurzfassung steht in der [`AGENTS.md`](../../AGENTS.md) im Repo-Root.
> Hier stehen die Einzelheiten und die Begründungen — das „Warum“, das
> man braucht, wenn eine Regel im Weg zu stehen scheint.

## Vor dem Push

**Vor jedem Push — ein Befehl:**

```bash
python scripts/pruefe.py            # alles, was auch die CI prüft
python scripts/pruefe.py --schnell  # kurze Auswahl für die Prüfung vor dem Push
```

Nicht dabei sind die **Browsertests** — sie brauchen zwei laufende Server und
einen Browser. Die ganze Suite fährt die CI (`.github/workflows/e2e.yml`, acht
Läufer, rund fünf Minuten); lokal braucht sie seriell 15–20 Minuten. **Lokal
deshalb nur die Dateien zur eigenen Änderung:**

```bash
cd web/frontend && npx playwright test tests/e2e/12-navigation
```

Läuft in einem anderen Worktree schon ein `next dev` auf 3000, bricht das mit
„is already used" ab. **Nicht den fremden Prozess abschießen** — er gehört
einer anderen Sitzung; stattdessen freie Ports nehmen:

```bash
E2E_PORT=3010 E2E_API_PORT=8012 npx playwright test
```

Was die Browsertests abdecken und warum ein Lauf gegen eine **leere**
Ratsdatenbank dazugehört, steht in
[`web/frontend/AGENTS.md`](../../web/frontend/AGENTS.md).

Er bündelt, was vorher über `CONTRIBUTING.md` und drei Workflow-Dateien
verstreut stand: Adressen-Lint, ruff, die Python-Typprüfung, den API-Vertrag,
die generierten Frontend-Typen, die Changelog-Fragmente, die erzeugten
Referenzseiten der Doku, die Testsuite, den TypeScript-Übersetzer und die
beiden Grafik-Proben. `--liste` zeigt sie einzeln, `--nur ruff,vertrag` wählt
aus.

**Die Technik-Doku wird mitgeprüft** (seit 11/2026). Gemessen am 22.11.2026
kannte sie 24 von 34 Feature-Schaltern und 83 von 153 Umgebungsvariablen
nicht, nannte 14 Dateien, die umgezogen waren, und der Wochenlauf hatte 23
Schritte, wo sie 14 beschrieb. Seitdem gilt: Die Listen, die im Code eine
Quelle haben (Cron-Jobs, Schalter, Rollen, Eval-Läufe, Workflows), entstehen
als Seiten daraus (`python scripts/docs_reference.py`), und
`tests/test_docs_current.py` hält die geschriebenen Seiten gegen den Code.
Jeder Feature-Schalter nennt im Feld `docs`, wo er erklärt wird. Was das für
die tägliche Arbeit heißt, steht in [`REZEPTE.md`](../../REZEPTE.md) unter „Die
Technik-Doku nachziehen".

**Die Python-Typprüfung (pyright) deckt noch nicht alles ab.** Sie läuft über
`kern/` und den Backend-Kern; `council/`, `scripts/` und die Router stehen
noch draußen. Der Grund und der Weg nach vorn stehen in
[`pyrightconfig.json`](../../pyrightconfig.json), festgehalten von
`tests/test_typpruefung.py`. **Eine Ausnahme in `exclude` ist eine Schuld,
kein Zustand**: Der Wächter meldet, sobald ein ausgenommenes Verzeichnis von
selbst sauber geworden ist.

**Der Rest steht unter einer Sperrklinke, nicht ungeprüft da.** Wäre er nur
außerhalb des Gates, gäbe es dort gar keine Prüfung, und ein neues
`x.split()[0]` auf einem `str | None` fiele niemandem auf. Der Wächter zählt
deshalb die Befunde je Bereich, und die Zahl **darf nur sinken** — kein
Aufräumen wird verlangt, nur kein Rückschritt geduldet. Gemessen am
04.09.2026, `council/` nachgezogen am 06.10.2026 (Schranke in `SCHULDEN`):

| Bereich | Befunde | Zustand |
|---|---:|---|
| `kern/` | **0** | harter Gate |
| `web/backend/app/` (ohne Router) | **0** | harter Gate |
| `council/` | 183 | Sperrklinke |
| `web/backend/app/routers/` | 111 | Sperrklinke |
| `scripts/` | 44 | Sperrklinke |
| `eval/` | 7 | Sperrklinke |

In `council/` waren es vor `StoreBasis` noch 1.037: Fast tausend Befunde kamen
aus **einer** Ursache — die Store-Mixins erbten keine Basis, die `self._conn`
kennt (s. [`council/AGENTS.md`](../../council/AGENTS.md)).

Wer aufräumt, trägt die neue Zahl in `SCHULDEN`
([`scripts/pruefe_typschulden.py`](../../scripts/pruefe_typschulden.py)) ein — der
Wächter verlangt das ab zehn Befunden Abstand, damit zwischen Zahl und
Wirklichkeit kein Puffer wächst, in dem neue Befunde unbemerkt Platz haben.
Fällt ein Bereich auf null, gehört er in `include`; dann hält ihn der harte
Gate.

```bash
python scripts/pruefe_typschulden.py --zeigen          # der Stand
.venv/bin/pyright --project pyrightconfig.ratsche.json council   # die Befunde
```

**Die Zahlen haben etwas Luft.** pyright löst Typen über die INSTALLIERTEN
Pakete auf, und die sind nie bitgleich: Am 04.09.2026 waren es auf dem
Entwicklungsrechner 194 Befunde in `council/`, in der CI 190. Die Schranke ist
der höhere Wert.

**Den Hook einschalten** (einmal je Checkout):

```bash
git config core.hooksPath .githooks
```

Danach läuft `--schnell` vor jedem `git push` und `lint_adressen.py` vor jedem
Commit. In einer Claude-Code-Sitzung passiert das von selbst:
`.claude/settings.json` ruft beim Sitzungsstart
[`scripts/hooks_einrichten.py`](../../scripts/hooks_einrichten.py). Wer die Hooks
bewusst nicht will, setzt `git config core.hooksPath /dev/null` — eine Abwahl
bleibt stehen. Für eine begründete Ausnahme im Einzelfall: `git push
--no-verify`.

**Der Pfad muss relativ sein, und das ist keine Kosmetik.** Git löst
`.githooks` gegen den jeweiligen Arbeitsbaum auf; ein **absoluter** Pfad zeigt
dagegen fest auf den Haupt-Checkout. Steht der auf einem Zweig, der
`.githooks/pre-push` noch nicht kennt, sucht Git die Datei dort vergeblich und
pusht **ohne eine einzige Prüfung** — lautlos, aus jedem Arbeitsverzeichnis.
Am 04.09.2026 über die zehn Worktrees dieses Repos gezählt:

| `core.hooksPath` | Worktrees | `pre-push` |
|---|---:|---|
| relativ (`.githooks`) | 4 | läuft |
| absolut auf den Haupt-Checkout | 5 | **lief nicht** |
| gar nicht gesetzt | 1 | **lief nicht** |

Es ist kein theoretischer Fall: An diesem Tag ging so ein Push mit zwei
ruff-Befunden durch, gemerkt hat es erst die CI. Die frühere Bedingung
(„ist überhaupt ein Wert gesetzt?") ließ das durch, weil ein gesetzter, aber
wirkungsloser Wert wie ein guter aussah. Das Skript fragt stattdessen, ob der
Hook **gefunden** wird, und repariert nur den Fall, der `.githooks` schon
meint und ihn verfehlt. `python3 scripts/hooks_einrichten.py --pruefen` sagt
für ein Arbeitsverzeichnis, woran man ist.

## Die Schichten

**Die Schichten zeigen nur nach unten**, und das hält seit 09/2026
`tests/test_schichten.py` fest statt einer Prosa-Zeile:

```
kern  ←  council  ←  app  ←  scripts
                  ↖  eval
```

`kern/` importiert aus keinem der anderen Pakete, `council/` nur aus `kern`,
`web/backend/app/` nicht aus `scripts`. Ein Pfeil nach oben wäre ein Ring, und
der Fehler daraus erscheint als `ImportError` beim Start eines **Dienstes** —
nicht in der Testsuite, die ohnehin alles auf einmal lädt. Der Bestand hielt
die Ordnung bereits vollständig; der Test räumt nichts auf, er hält. Er prüft
auch die Gegenrichtung: eine Erlaubnis, die niemand braucht, fliegt raus.

## Ein Auftrag, ein Branch, ein Pull Request

**Ein Auftrag, ein Branch, ein Pull Request.** Branch von `dev` (Feature) bzw.
`main` (Fix), committen, pushen, PR öffnen — Regeln dazu in
[`ausliefern.md`](ausliefern.md). Fremde, nicht zum Auftrag gehörende Änderungen
gehören nicht in den Commit.

**Selbst mergen, sobald die CI grün ist** — mit einem Befehl, nicht von Hand:

```bash
python scripts/merge_wenn_gruen.py     # wartet, prüft gegen die Kopf-SHA, merged
```

Er prüft, was eine Handschleife übersieht: dass wirklich jede Prüfung
`completed` ist (`gh pr checks` zeigt nach einem Force-Push minutenlang den
alten Stand), dass überhaupt welche gelaufen sind (ein PR mit Konflikt bekommt
gar keine — null Prüfungen sähen sonst aus wie „alles grün"), und dass der
lokale Stand der des PR ist. Squash-Merge, danach wird der Zweig gelöscht.
`--trocken` prüft nur.

Das steht hier als Befehl, weil die Regel als Text nicht gereicht hat: Am
02.09.2026 wurde #1000 gemergt, während die Testprüfung noch lief.

Der **Release** bleibt Handarbeit — er ist ein Merge-Commit, kein Squash. Bei
fehlenden Rechten, roten Checks oder Konflikten nicht mergen, sondern den
konkreten Blocker melden.

## UI-PRs: erst das Bild, dann der Merge

Ein PR, der etwas Sichtbares ändert, zeigt Tim **vor** dem Merge ein Bild
der geänderten Stelle — einen Ausschnitt, nicht die ganze Seite, hell und
bei Bedarf dunkel. Auf `dev` wird danach ohne Warten auf ein OK gemergt,
sobald die CI grün ist: Geprüft wird ohnehin auf dev.ratslotse.de, bevor ein
Release nach Prod geht, und Tim sieht so trotzdem jede Änderung. Ein UI-PR
gegen `main` (Hotfix) wartet dagegen auf Tims OK — er geht ohne Vorlauf
direkt auf Prod.

Bis 12/2026 wartete jeder UI-PR auf ein ausdrückliches OK; mehrere fertige
PRs blieben so tagelang liegen, ohne dass es etwas zu prüfen gab, was dev
nicht ohnehin gezeigt hätte (Tims Entscheidung 03.12.2026).
