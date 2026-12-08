#!/usr/bin/env python3
"""Prod-Deploy: ohne Ausfall (Blau/Grün) oder hinter der Wartungsbarriere?

**Wozu.** Seit 12/2026 kann Prod einen neuen Stand neben dem laufenden starten
und dann umschalten (deploy/blaugruen/README.md). Das geht nur, solange sich
das Datenbankschema nicht ändert. Die neue Farbe öffnet die Datenbanken beim
Start und migriert sie dabei. Die alte liefe dann mit altem Code auf neuem
Schema weiter, bis umgeschaltet ist, und es gäbe keinen Snapshot direkt vor
der Migration. Für einen solchen Stand bleibt es bei der Wartungsbarriere:
API aus, Snapshot, Migration, Vorprobe, Wartungsseite für rund zwei Minuten.

**Wie entschieden wird.** Die Migrationen in ``kern/store.py`` und
``council/store*.py`` sind keine nummerierte Liste, sondern Schritte, die bei
jedem Öffnen nachsehen, ob es etwas zu tun gibt. „Steht eine Migration an?“
lässt sich deshalb nicht am Server ablesen. Entschieden wird am Unterschied
zwischen dem ausgelieferten und dem neuen Commit: Ändert er eine Datei, die
Schema oder Migrationen enthält (vorher oder nachher), geht der Deploy hinter
die Barriere. Das ist bewusst grob. Eine neue Abfrage in ``kern/store.py``
kostet so eine Wartungsseite, die nicht nötig gewesen wäre. Gemessen an den
60 Deploys vom 20.11. bis 08.12.2026 traf das 16, die übrigen 44 wären ohne
Ausfall gelaufen.

Ausgenommen sind ``tests/`` und ``scripts/``. Ein Skript legt seine Tabellen
an, wenn es läuft, nicht beim Start der API. Das tut es außerhalb eines
Deploys genauso.

Den ausgelieferten Commit schreibt der Deploy nach ``data/.ausgeliefert``,
wenn er durch ist. Fehlt die Datei oder kennt GitHub den Commit nicht, gilt
die Barriere. Im Zweifel also immer der Weg mit Wartungsseite.

Aufruf auf dem Runner, im Checkout des neuen Stands::

    python3 scripts/deploy_weg.py --basis <ausgeliefert> --ziel <neu>

Rückgabe: 0 = ohne Ausfall möglich, 3 = Wartungsbarriere nötig. Jeder andere
Wert ist ein Fehler, und der Workflow nimmt dann ebenfalls die Barriere.

Nur Standardbibliothek.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys

#: Was eine Datei zum Teil des Schemas macht: DDL, die Schemaversion der
#: SQLite-Datei, die Migrationsschritte der Stores, ein ganzes SQL-Skript.
SCHEMA = re.compile(
    r"CREATE\s+(?:UNIQUE\s+)?(?:TABLE|INDEX|TRIGGER|VIEW|VIRTUAL\s+TABLE)"
    r"|ALTER\s+TABLE|DROP\s+(?:TABLE|INDEX|TRIGGER|VIEW)"
    r"|user_version|_migrate|executescript",
    re.I,
)
#: Code, der nicht beim Start der API läuft.
AUSGENOMMEN = ("tests/", "scripts/")
SHA = re.compile(r"^[0-9a-f]{7,40}$")

FREI = 0
BARRIERE = 3


def git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=False)


def commit_da(sha: str) -> bool:
    """Der Checkout des Deploys ist flach (eine Tiefe). Der ausgelieferte
    Commit wird bei Bedarf einzeln nachgeholt; für den Vergleich zweier Bäume
    braucht es keine Historie dazwischen."""
    if git("cat-file", "-e", f"{sha}^{{commit}}").returncode == 0:
        return True
    git("fetch", "--quiet", "--no-tags", "--depth=1", "origin", sha)
    return git("cat-file", "-e", f"{sha}^{{commit}}").returncode == 0


def inhalt(sha: str, pfad: str) -> str:
    """Leer, wenn es die Datei in diesem Commit nicht gibt."""
    r = git("show", f"{sha}:{pfad}")
    return r.stdout if r.returncode == 0 else ""


def relevant(pfad: str) -> bool:
    return (pfad.endswith((".py", ".sql"))
            and not pfad.startswith(AUSGENOMMEN))


def schema_dateien(basis: str, ziel: str) -> list[str]:
    """Die geänderten Dateien, die vorher oder nachher Schema enthalten."""
    r = git("diff", "--name-only", "--no-renames", basis, ziel)
    if r.returncode != 0:
        raise RuntimeError(f"git diff scheiterte: {r.stderr.strip()}")
    treffer = []
    for pfad in r.stdout.splitlines():
        if not relevant(pfad):
            continue
        if SCHEMA.search(inhalt(basis, pfad)) or SCHEMA.search(inhalt(ziel, pfad)):
            treffer.append(pfad)
    return treffer


def entscheide(basis: str, ziel: str) -> tuple[int, str]:
    basis, ziel = basis.strip(), ziel.strip()
    if not SHA.match(basis):
        return BARRIERE, "Der ausgelieferte Stand ist unbekannt (data/.ausgeliefert fehlt)."
    if not SHA.match(ziel):
        return BARRIERE, f"Kein gültiger Ziel-Commit: {ziel!r}."
    if not commit_da(basis):
        return BARRIERE, f"Den ausgelieferten Commit {basis[:9]} kennt das Repo nicht."
    if not commit_da(ziel):
        return BARRIERE, f"Den neuen Commit {ziel[:9]} kennt das Repo nicht."
    dateien = schema_dateien(basis, ziel)
    if dateien:
        return BARRIERE, ("Schema-Dateien geändert, also mit Wartungsbarriere: "
                          + ", ".join(dateien))
    return FREI, f"Keine Schema-Datei geändert seit {basis[:9]}: ohne Ausfall (Blau/Grün)."


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument("--basis", required=True, help="ausgelieferter Commit (data/.ausgeliefert)")
    p.add_argument("--ziel", required=True, help="neuer Commit")
    a = p.parse_args(argv)
    try:
        rc, grund = entscheide(a.basis, a.ziel)
    except RuntimeError as e:
        rc, grund = BARRIERE, f"Keine Entscheidung möglich ({e}), also mit Wartungsbarriere."
    print(grund)
    return rc


if __name__ == "__main__":
    sys.exit(main())
