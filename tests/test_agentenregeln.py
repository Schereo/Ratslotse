"""Die Regeln, die Agents lesen, müssen zum Repo passen.

**Warum das ein Test ist.** An diesem Repo arbeiten mehrere Coding-Agents
parallel, und sie lesen unterschiedliche Dateien: Codex und die meisten
anderen lesen ``AGENTS.md``, Claude Code liest ``CLAUDE.md`` (``AGENTS.md``
nur als Rückfall, wenn keine ``CLAUDE.md`` da ist — und das nicht in jeder
Version und Umgebung). Bis 09/2026 trug ``AGENTS.md`` vier Zeilen
Arbeitsablauf und sonst nichts — ein Agent, der nur sie las, kannte weder das
Branch-Modell noch die Changelog-Pflicht noch die Designsprache.

Zwei Dateien mit denselben Regeln laufen auseinander; das ist keine Vermutung,
sondern die Erfahrung dieses Repos mit jeder doppelt geführten Wahrheit.
Seit 12/2026 ist ``AGENTS.md`` die echte Datei, in der Wurzel wie in jeder
Schicht, und ``CLAUDE.md`` daneben ein Symlink darauf. Dieser Test hält das
fest.

**Die Wurzel ist eine Karte.** Bis 12/2026 hatte sie 862 Zeilen, rund 6.600
Wörter, die jede Sitzung vorab las — die wichtigen Regeln gingen zwischen den
Begründungen unter. Seitdem steht dort je Regel ein Satz und der Verweis; die
Begründungen liegen auf Englisch unter ``docs/rules/``. Die Obergrenze unten hält das.

Dazu zwei Drift-Prüfungen: Die Tabelle der verzeichnis-lokalen Regeln muss
vollständig sein, und ``scripts/pruefe.py`` muss jeden Prüfschritt kennen, den
die CI fährt — sonst heißt „lokal grün" wieder etwas anderes als „CI grün".
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]


#: Länger darf die Karte nicht werden; was mehr Platz braucht, gehört in
#: eine Datei unter ``docs/rules/`` und dort verlinkt.
KARTE_HOECHSTENS_ZEILEN = 160

_AUSGENOMMEN = {"node_modules", ".git", ".venv", ".claude", "DerivedData", ".build"}


def _regeldateien() -> set[Path]:
    """Alle ``AGENTS.md`` im Repo, relativ zur Wurzel (samt der Wurzeldatei)."""
    gefunden = set()
    for pfad in WURZEL.rglob("AGENTS.md"):
        rel = pfad.relative_to(WURZEL)
        if set(rel.parts) & _AUSGENOMMEN:
            continue
        gefunden.add(rel)
    return gefunden


def test_claude_md_ist_ueberall_ein_symlink_auf_agents_md():
    """Eine Quelle für alle Agents — nicht zwei Dateien, die driften."""
    regeln = _regeldateien()
    assert Path("AGENTS.md") in regeln
    for rel in sorted(regeln):
        claude = WURZEL / rel.parent / "CLAUDE.md"
        assert claude.is_symlink(), (
            f"{claude.relative_to(WURZEL)} ist kein Symlink. Claude Code liest "
            "diese Datei; als eigene Kopie veraltet sie lautlos.\n"
            f"  cd {rel.parent} && git rm CLAUDE.md && ln -s AGENTS.md CLAUDE.md"
        )
        assert claude.readlink() == Path("AGENTS.md"), (
            f"{claude.relative_to(WURZEL)} zeigt auf {claude.readlink()}, "
            "erwartet wird AGENTS.md daneben."
        )
    # Und umgekehrt: keine CLAUDE.md ohne AGENTS.md — die läse Codex nicht.
    for pfad in WURZEL.rglob("CLAUDE.md"):
        rel = pfad.relative_to(WURZEL)
        if set(rel.parts) & _AUSGENOMMEN:
            continue
        assert rel.parent / "AGENTS.md" in regeln, (
            f"{rel} steht ohne AGENTS.md daneben — Codex sieht diese Regeln nicht.\n"
            f"  cd {rel.parent} && git mv CLAUDE.md AGENTS.md && ln -s AGENTS.md CLAUDE.md"
        )


def test_die_wurzel_kennt_jede_verzeichnis_regel():
    """Eine Regeldatei, die in der Übersicht fehlt, findet niemand.

    Und umgekehrt: ein Eintrag ohne Datei ist ein toter Link im Repo, das
    öffentlich ist.
    """
    text = (WURZEL / "AGENTS.md").read_text()
    genannt = {Path(m) for m in re.findall(r"\(([\w./-]*AGENTS\.md)\)", text)}
    genannt = {p for p in genannt if p != Path("AGENTS.md")}
    vorhanden = _regeldateien() - {Path("AGENTS.md")}

    fehlen = sorted(str(p) for p in vorhanden - genannt)
    assert not fehlen, (
        "Diese Regeldateien stehen in keiner Übersicht in AGENTS.md:\n  "
        + "\n  ".join(fehlen)
    )
    tot = sorted(str(p) for p in genannt - vorhanden)
    assert not tot, (
        "AGENTS.md verweist auf Regeldateien, die es nicht gibt:\n  "
        + "\n  ".join(tot)
    )


def test_die_wurzel_bleibt_eine_karte():
    """Kurz, und jede Detaildatei ist von dort erreichbar."""
    text = (WURZEL / "AGENTS.md").read_text()
    zeilen = text.count("\n")
    assert zeilen <= KARTE_HOECHSTENS_ZEILEN, (
        f"AGENTS.md hat {zeilen} Zeilen (Grenze {KARTE_HOECHSTENS_ZEILEN}). "
        "Die Wurzel ist die Karte: je Regel ein Satz und der Verweis. "
        "Begründungen und Einzelheiten gehören nach docs/rules/."
    )
    details = sorted(p.relative_to(WURZEL).as_posix()
                     for p in (WURZEL / "docs" / "rules").glob("*.md"))
    assert details, "docs/rules/ ist leer — wohin zeigt die Karte?"
    fehlen = [d for d in details if f"]({d}" not in text]
    assert not fehlen, (
        "Diese Detaildateien verlinkt die Karte nicht — dann findet sie keiner:\n  "
        + "\n  ".join(fehlen)
    )


def test_die_verweise_der_regeln_fuehren_irgendwohin():
    """Ein relativer Link in einer Regeldatei zeigt auf eine Datei, die es gibt.

    Beim Umzug in die Karte sind die Pfade der Detaildateien eine Ebene tiefer
    gerutscht; ein vergessenes ``../../`` fiele sonst niemandem auf.
    """
    dateien = sorted(_regeldateien()) + sorted(
        p.relative_to(WURZEL) for p in (WURZEL / "docs" / "rules").glob("*.md"))
    tot = []
    for rel in dateien:
        for ziel in re.findall(r"\]\(([^)\s]+)\)", (WURZEL / rel).read_text()):
            if re.match(r"(https?:|mailto:|#)", ziel):
                continue
            pfad = ziel.split("#", 1)[0]
            if not (WURZEL / rel.parent / pfad).exists():
                tot.append(f"{rel}: {ziel}")
    assert not tot, "Tote Verweise in den Regeldateien:\n  " + "\n  ".join(tot)


def _ci_schritte(datei: Path) -> set[str]:
    """Die Werkzeuge, die ein Workflow in seinen ``run:``-Blöcken aufruft."""
    marken: set[str] = set()
    for zeile in datei.read_text().splitlines():
        nackt = zeile.strip()
        if nackt.startswith("#"):
            continue
        marken |= set(re.findall(r"scripts/[\w-]+\.(?:py|mjs)", nackt))
        for wort, muster in (("ruff", r"\bruff check\b"),
                             ("pytest", r"\bpytest\b"),
                             ("tsc", r"\btsc --noEmit\b"),
                             # Bis Next 15 `npx next lint`; den Befehl gibt
                             # es seit Next 16 nicht mehr.
                             ("npm run lint", r"\bnpm run lint\b")):
            if re.search(muster, nackt):
                marken.add(wort)
    return marken


def test_pruefe_kennt_jeden_schritt_der_ci():
    """``scripts/pruefe.py`` ist der eine Befehl vor dem Push.

    Wenn die CI einen Schritt bekommt, den er nicht kennt, ist er wieder eine
    unvollständige Kopie — und genau das war der Zustand, den er ablösen
    sollte (vier Befehle in CONTRIBUTING.md, drei in test.yml, drei in
    frontend.yml).
    """
    quelle = (WURZEL / "scripts" / "pruefe.py").read_text()
    verlangt: set[str] = set()
    for name in ("test.yml", "frontend.yml"):
        verlangt |= _ci_schritte(WURZEL / ".github" / "workflows" / name)

    # Die Marken sind Dateinamen bzw. Werkzeugnamen; sie müssen im Skript
    # vorkommen. Pfade werden dort relativ zum jeweiligen Arbeitsverzeichnis
    # geschrieben, deshalb reicht der Dateiname — und ein mehrteiliger
    # Werkzeugname („npm run lint") steht dort als Liste einzelner Wörter.
    def kennt(marke: str) -> bool:
        return (marke in quelle or Path(marke).name in quelle
                or all(w in quelle for w in marke.split()))

    fehlen = sorted(m for m in verlangt if not kennt(m))
    assert not fehlen, (
        "Diese Prüfschritte fährt die CI, scripts/pruefe.py kennt sie nicht:\n  "
        + "\n  ".join(fehlen)
        + "\nTrag sie in PRUEFUNGEN ein, sonst heißt „lokal grün“ wieder "
          "etwas anderes als „CI grün“."
    )
    assert verlangt, "Aus den Workflows wurde kein einziger Schritt gelesen — Parser kaputt?"


def test_pruefe_laeuft_und_zaehlt_seine_pruefungen_auf():
    """``--liste`` ist die Selbstauskunft; sie darf nicht kaputtgehen."""
    r = subprocess.run([sys.executable, "scripts/pruefe.py", "--liste"],
                       cwd=WURZEL, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "schnell" in r.stdout
    assert len(r.stdout.strip().splitlines()) >= 5


def test_die_hooks_sind_ausfuehrbar():
    """Ein Hook ohne Ausführungsrecht wird von git wortlos übersprungen."""
    import os

    for name in ("pre-commit", "pre-push"):
        hook = WURZEL / ".githooks" / name
        assert hook.exists(), f".githooks/{name} fehlt."
        assert os.access(hook, os.X_OK), (
            f".githooks/{name} ist nicht ausführbar — git überspringt ihn "
            f"dann kommentarlos.\n  chmod +x .githooks/{name}"
        )
