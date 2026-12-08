"""scripts/deploy_weg.py: Blau/Grün nur ohne Schema-Änderung, im Zweifel Barriere."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from scripts import deploy_weg

WURZEL = Path(__file__).resolve().parents[1]


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """Ein Repo mit einem Store (Schema) und einer Seite (kein Schema)."""
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.email", "test@example.org")
    _git(r, "config", "user.name", "Test")
    (r / "kern").mkdir()
    (r / "kern" / "store.py").write_text(
        'def _migrate(conn):\n    conn.execute("CREATE TABLE IF NOT EXISTS a (x)")\n')
    (r / "kern" / "seite.py").write_text("def titel():\n    return 'Ratslotse'\n")
    _git(r, "add", ".")
    _git(r, "commit", "-q", "-m", "basis")
    monkeypatch.chdir(r)
    return r


def _commit(repo: Path, pfad: str, text: str) -> str:
    datei = repo / pfad
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text(text)
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", pfad)
    return _git(repo, "rev-parse", "HEAD")


def test_ohne_schema_aenderung_blau_gruen(repo):
    basis = _git(repo, "rev-parse", "HEAD")
    ziel = _commit(repo, "kern/seite.py", "def titel():\n    return 'Ratslotse!'\n")
    rc, grund = deploy_weg.entscheide(basis, ziel)
    assert rc == deploy_weg.FREI, grund


def test_aenderung_in_einer_schema_datei_braucht_die_barriere(repo):
    """Auch eine Zeile ohne DDL: Die Migrationsschritte rufen Helfer auf,
    deren Zeilen selbst kein CREATE/ALTER tragen."""
    basis = _git(repo, "rev-parse", "HEAD")
    ziel = _commit(repo, "kern/store.py",
                   'def _migrate(conn):\n    conn.execute("CREATE TABLE IF NOT EXISTS a (x)")\n'
                   '    umbenennen(conn, "a", "x", "y")\n')
    rc, grund = deploy_weg.entscheide(basis, ziel)
    assert rc == deploy_weg.BARRIERE and "kern/store.py" in grund


def test_neue_datei_mit_tabelle_braucht_die_barriere(repo):
    basis = _git(repo, "rev-parse", "HEAD")
    ziel = _commit(repo, "council/neu.py", 'SQL = "create table if not exists b (y)"\n')
    assert deploy_weg.entscheide(basis, ziel)[0] == deploy_weg.BARRIERE


def test_entferntes_schema_zaehlt_auch(repo):
    """Der alte Inhalt zählt mit: Wer die DDL aus einer Datei nimmt, ändert
    ebenfalls das Schema."""
    basis = _git(repo, "rev-parse", "HEAD")
    (repo / "kern" / "store.py").unlink()
    _git(repo, "commit", "-q", "-am", "weg")
    ziel = _git(repo, "rev-parse", "HEAD")
    assert deploy_weg.entscheide(basis, ziel)[0] == deploy_weg.BARRIERE


def test_skripte_und_tests_zaehlen_nicht(repo):
    basis = _commit(repo, "README.md", "x\n")
    _commit(repo, "scripts/job.py", 'SQL = "CREATE TABLE IF NOT EXISTS c (z)"\n')
    ziel = _commit(repo, "tests/test_x.py", 'SQL = "ALTER TABLE a ADD COLUMN q"\n')
    assert deploy_weg.entscheide(basis, ziel)[0] == deploy_weg.FREI


@pytest.mark.parametrize("basis", ["", "unbekannt", "   "])
def test_ohne_ausgelieferten_stand_die_barriere(repo, basis):
    ziel = _git(repo, "rev-parse", "HEAD")
    assert deploy_weg.entscheide(basis, ziel)[0] == deploy_weg.BARRIERE


def test_unbekannter_commit_die_barriere(repo):
    ziel = _git(repo, "rev-parse", "HEAD")
    # Kein origin im Test-Repo: Auch das Nachholen scheitert, also Barriere.
    rc, grund = deploy_weg.entscheide("0123456789abcdef0123456789abcdef01234567", ziel)
    assert rc == deploy_weg.BARRIERE and "kennt das Repo nicht" in grund


def test_derselbe_commit_noch_einmal(repo):
    sha = _git(repo, "rev-parse", "HEAD")
    assert deploy_weg.entscheide(sha, sha)[0] == deploy_weg.FREI


def test_main_gibt_die_rueckgabe_weiter(repo, capsys):
    sha = _git(repo, "rev-parse", "HEAD")
    assert deploy_weg.main(["--basis", "", "--ziel", sha]) == deploy_weg.BARRIERE
    assert "unbekannt" in capsys.readouterr().out


def test_die_echten_stores_gelten_als_schema():
    """Die Dateien, in denen die Migrationen heute stehen, muss das Muster
    erkennen. Sonst ginge eine Migration ohne Barriere durch."""
    for pfad in ("kern/store.py", "council/store_schema.py", "council/cities/schema.py",
                 "kern/usage.py"):
        assert deploy_weg.relevant(pfad)
        text = (WURZEL / pfad).read_text(encoding="utf-8")
        assert deploy_weg.SCHEMA.search(text), pfad


def test_der_deploy_fragt_vor_der_barriere():
    """Die Entscheidung fällt vor Barriere und rsync. Danach liefe ein neu
    gestarteter Cron schon mit dem neuen Code."""
    text = (WURZEL / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
    weg = text.index("scripts/deploy_weg.py")
    assert weg < text.index("name: Enter release maintenance barrier") < text.index("name: Deploy via rsync")
    assert "if: steps.weg.outputs.weg != 'blaugruen'" in text
    # Durch heißt: Den ausgelieferten Stand merken, auf beiden Wegen.
    assert text.count('> data/.ausgeliefert') == 2
