"""Der Produktions-Deploy darf ohne frisches, eindeutiges Backup nicht starten."""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock, call

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from council.store import CouncilStore  # noqa: E402
from council.scraper import CouncilSession  # noqa: E402
from kern.maintenance import BYPASS_ENV, MARKER_NAME  # noqa: E402
from kern.store import Store  # noqa: E402
from scripts import prepare_release_databases  # noqa: E402
from scripts.verify_predeploy_backup import PreflightError, verify  # noqa: E402
from scripts import verify_release_runtime  # noqa: E402
from scripts.verify_release_runtime import (  # noqa: E402
    PreflightError as RuntimePreflightError,
    running_repo_python_processes,
    verify_no_cron_running,
    verify_configuration,
    verify_crontab,
    verify_systemd_permissions,
)


def _database(path: Path, table: str, rows: int = 1) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.execute(f'CREATE TABLE "{table}" (id INTEGER PRIMARY KEY)')
    connection.executemany(
        f'INSERT INTO "{table}" (id) VALUES (?)', ((i + 1,) for i in range(rows))
    )
    connection.commit()
    connection.close()


def _setup(root: Path, account_name: str = "nwz.sqlite") -> Path:
    data = root / "data"
    backup = data / "backups"
    _database(data / "council.sqlite", "council_sessions", rows=3)
    _database(data / account_name, "web_users", rows=2)
    _database(backup / "council_2026-09-03.sqlite", "council_sessions", rows=3)
    _database(backup / f"{Path(account_name).stem}_2026-09-03.sqlite", "web_users", rows=2)
    marker = backup / ".predeploy-start"
    marker.touch()
    for path in backup.glob("*.sqlite"):
        os.utime(path, ns=(marker.stat().st_mtime_ns + 1, marker.stat().st_mtime_ns + 1))
    return marker


def test_preflight_accepts_fresh_council_and_old_account_backup(tmp_path):
    marker = _setup(tmp_path)

    council, account = verify(tmp_path, marker)

    assert council.path.name == "council.sqlite"
    assert council.rows == 3
    assert account.path.name == "nwz.sqlite"
    assert account.rows == 2


def test_vorab_sicherung_des_deploys_laeuft_so_wie_der_server_sie_bekommt(tmp_path):
    """Der Sicherungsschritt des Prod-Deploys, ausgeführt statt gelesen.

    Sein Python-Programm steht im Workflow, mitten in einem ssh-Befehl. Mit dem
    Rest des Befehls eingerückt, kam es mit Einzug auf dem Server an: Python
    brach mit „unexpected indent“ ab, und der Deploy von 3.8.0 (19.12.2026)
    kam nicht über diesen Schritt hinaus. Am YAML sieht man das nicht — also
    läuft der Befehl hier gegen einen Nachbau von ``~/app``.
    """
    repo = Path(__file__).resolve().parents[1]
    schritte = yaml.safe_load((repo / ".github/workflows/deploy.yml").read_text())["jobs"]["deploy"]["steps"]
    run = next(s for s in schritte
               if s.get("name") == "Create and verify pre-transfer rollback baseline")["run"]
    anfang, ende = "ssh target '", "' < scripts/verify_predeploy_backup.py"
    # Was die Shell des Runners an ssh übergibt: der Text zwischen den Hochkommas.
    befehl = run[run.index(anfang) + len(anfang):run.rindex(ende)].replace("'\\''", "'")

    app = tmp_path / "app"
    (app / "scripts").mkdir(parents=True)
    shutil.copy(repo / "scripts/backup_db.py", app / "scripts/backup_db.py")
    (app / "kern").symlink_to(repo / "kern")
    python = app / ".venv/bin/python"
    python.parent.mkdir(parents=True)
    python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    python.chmod(0o755)
    _database(app / "data/council.sqlite", "council_sessions", rows=3)
    _database(app / "data/ratslotse.sqlite", "web_users", rows=2)

    with (repo / "scripts/verify_predeploy_backup.py").open() as pruefer:
        lauf = subprocess.run(["bash", "-c", befehl], stdin=pruefer, capture_output=True, text=True,
                              env={**os.environ, "HOME": str(tmp_path)})

    assert lauf.returncode == 0, lauf.stderr[-800:]
    gesichert = sorted(p.name.split("_")[0] for p in (app / "data/backups").glob("*.sqlite"))
    assert gesichert == ["council", "ratslotse"]


def test_preflight_rejects_two_populated_account_databases(tmp_path):
    marker = _setup(tmp_path)
    _database(tmp_path / "data" / "ratslotse.sqlite", "web_users", rows=1)

    with pytest.raises(PreflightError, match="Mehrere Account-Datenbanken"):
        verify(tmp_path, marker)


def test_preflight_rejects_nonempty_target_that_would_block_move(tmp_path):
    marker = _setup(tmp_path)
    _database(tmp_path / "data" / "ratslotse.sqlite", "web_users", rows=0)

    with pytest.raises(PreflightError, match="enthält keine Zeilen|blockiert"):
        verify(tmp_path, marker)


def test_preflight_rejects_wrong_target_name_for_old_account_database(tmp_path):
    marker = _setup(tmp_path)
    (tmp_path / ".env").write_text(
        "RATSLOTSE_DB=data/accounts.sqlite\nNWZ_DB=data/nwz.sqlite\n",
        encoding="utf-8",
    )

    with pytest.raises(PreflightError, match="namens ratslotse.sqlite"):
        verify(tmp_path, marker)


def test_preflight_rejects_backup_older_than_deploy_marker(tmp_path):
    marker = _setup(tmp_path, account_name="ratslotse.sqlite")
    council_backup = tmp_path / "data" / "backups" / "council_2026-09-03.sqlite"
    old = marker.stat().st_mtime_ns - 1
    os.utime(council_backup, ns=(old, old))

    with pytest.raises(PreflightError, match="nicht in diesem Deploy-Lauf"):
        verify(tmp_path, marker)


def test_preflight_rejects_backup_with_same_timestamp_as_marker(tmp_path):
    marker = _setup(tmp_path, account_name="ratslotse.sqlite")
    council_backup = tmp_path / "data" / "backups" / "council_2026-09-03.sqlite"
    same = marker.stat().st_mtime_ns
    os.utime(council_backup, ns=(same, same))

    with pytest.raises(PreflightError, match="nicht in diesem Deploy-Lauf"):
        verify(tmp_path, marker)


def test_preflight_accepts_source_that_grew_after_the_backup(tmp_path, monkeypatch):
    """Die Quelle lebt: Schreibt der API-Dienst zwischen Backup und Prüfung
    eine Zeile, ist das Backup trotzdem in Ordnung (06.09.2026: der vierte
    Deploy-Anlauf blieb genau daran hängen)."""
    from scripts import verify_predeploy_backup as modul

    marker = _setup(tmp_path, account_name="ratslotse.sqlite")
    source = tmp_path / "data" / "council.sqlite"
    echt = modul.inspect_database
    gesehen = []

    def mit_schreibzugriff(path, required_table):
        state = echt(path, required_table)
        # Nach dem ERSTEN Blick auf die Quelle (vor dem Backup) schreibt
        # der Dienst eine Zeile — der zweite Blick sieht sie, das Backup nicht.
        if Path(path) == source and not gesehen:
            gesehen.append(path)
            with sqlite3.connect(source) as connection:
                connection.execute("INSERT INTO council_sessions (id) VALUES (99)")
        return state

    monkeypatch.setattr(modul, "inspect_database", mit_schreibzugriff)
    council, _account = verify(tmp_path, marker)
    assert council.rows == 3


def test_preflight_tolerates_rows_that_moved_since_the_backup(tmp_path, capsys):
    """Das Backup entsteht VOR dem ersten Blick des Skripts; bis dahin darf
    jede Tabelle gewachsen oder geschrumpft sein. Am 20.09.2026 blockierte
    ein Zeilenvergleich drei Deploys, weil `check_cities.py` nebenher
    `llm_usage` füllte. Die Bewegung wird genannt, nicht bestraft."""
    marker = _setup(tmp_path, account_name="ratslotse.sqlite")
    backup = tmp_path / "data" / "backups" / "council_2026-09-03.sqlite"
    with sqlite3.connect(backup) as connection:
        connection.execute("INSERT INTO council_sessions (id) VALUES (99)")

    council, _account = verify(tmp_path, marker)
    assert council.rows == 3
    assert "council_sessions (Backup 4, Quelle 3 → 3)" in capsys.readouterr().out


def test_preflight_rejects_backup_with_a_different_table_set(tmp_path):
    """Eine fremde oder fehlende Tabelle ist kein Zeilen-Drift, sondern ein
    falsches Backup. Den Fall fängt schon der Schema-Hash; der
    Tabellenmengen-Vergleich dahinter ist das zweite Netz."""
    marker = _setup(tmp_path, account_name="ratslotse.sqlite")
    backup = tmp_path / "data" / "backups" / "council_2026-09-03.sqlite"
    with sqlite3.connect(backup) as connection:
        connection.execute("CREATE TABLE nur_im_backup (id INTEGER)")

    with pytest.raises(PreflightError, match=r"nicht dasselbe Schema"):
        verify(tmp_path, marker)


def test_runtime_preflight_accepts_required_configuration_and_crons():
    build, video_model, stt_model = verify_configuration(
        {"APP_MIN_BUILD": "19", "OPENROUTER_API_KEY": "not-printed"}, 19
    )
    verify_crontab(
        "30 10 * * * cd /srv/app && .venv/bin/python "
        "scripts/check_council_videos.py\n"
        "0 13 * * * cd /srv/app && .venv/bin/python "
        "scripts/record_council_livestream.py\n"
    )

    assert build == 19
    assert video_model == "openai/gpt-5.6-luna"
    assert stt_model == "google/gemini-3.1-flash-lite"


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"APP_MIN_BUILD": "18", "OPENROUTER_API_KEY": "key"}, "mindestens 19"),
        ({"APP_MIN_BUILD": "19"}, "OPENROUTER_API_KEY"),
        (
            {
                "APP_MIN_BUILD": "19",
                "OPENROUTER_API_KEY": "key",
                "COUNCIL_STT_MODEL": "",
            },
            "COUNCIL_STT_MODEL",
        ),
    ],
)
def test_runtime_preflight_rejects_invalid_configuration(values, message):
    with pytest.raises(RuntimePreflightError, match=message):
        verify_configuration(values, 19)


def test_runtime_preflight_rejects_missing_or_wrong_cron():
    with pytest.raises(RuntimePreflightError, match="record_council_livestream.py"):
        verify_crontab(
            "30 10 * * * cd /srv/app && .venv/bin/python "
            "scripts/check_council_videos.py\n"
        )

    with pytest.raises(RuntimePreflightError, match="verwendet nicht"):
        verify_crontab(
            "30 10 * * * python scripts/check_council_videos.py\n"
            "0 13 * * * .venv/bin/python scripts/record_council_livestream.py\n"
        )


def test_runtime_preflight_rejects_livestream_cron_that_is_late_in_summer():
    """16 Uhr UTC wäre in Oldenburg im Sommer erst 18 Uhr Ortszeit."""
    with pytest.raises(RuntimePreflightError, match="record_council_livestream.py"):
        verify_crontab(
            "30 10 * * * .venv/bin/python scripts/check_council_videos.py\n"
            "0 16 * * * .venv/bin/python scripts/record_council_livestream.py\n"
        )


def test_runtime_preflight_rejects_duplicate_video_cron():
    with pytest.raises(RuntimePreflightError, match="2-mal aktiv"):
        verify_crontab(
            "30 10 * * * .venv/bin/python scripts/check_council_videos.py\n"
            "30 10 * * * cd /srv/app && .venv/bin/python "
            "scripts/check_council_videos.py\n"
            "0 13 * * * .venv/bin/python scripts/record_council_livestream.py\n"
        )


def test_runtime_preflight_checks_exact_passwordless_systemd_commands(monkeypatch):
    run = Mock(
        return_value=subprocess.CompletedProcess(
            [],
            0,
            "Sudoers entry: /etc/sudoers.d/tim-nwz\n"
            "    RunAsUsers: ALL\n"
            "    Options: !authenticate\n"
            "    Commands:\n"
            "        /bin/systemctl\n",
            "",
        )
    )
    monkeypatch.setattr(
        subprocess,
        "run",
        run,
    )

    verify_systemd_permissions()

    assert run.call_args_list == [
        call(
            ["sudo", "-n", "-ll", "/bin/systemctl", "stop", "nwz-web-api"],
            capture_output=True,
            text=True,
            timeout=10,
            env={**os.environ, "LC_ALL": "C"},
        ),
        call(
            ["sudo", "-n", "-ll", "/bin/systemctl", "start", "nwz-web-api"],
            capture_output=True,
            text=True,
            timeout=10,
            env={**os.environ, "LC_ALL": "C"},
        ),
        call(
            [
                "sudo",
                "-n",
                "-ll",
                "/bin/systemctl",
                "restart",
                "nwz-web-frontend",
            ],
            capture_output=True,
            text=True,
            timeout=10,
            env={**os.environ, "LC_ALL": "C"},
        ),
    ]


def test_runtime_preflight_rejects_missing_systemd_permission(monkeypatch):
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args[0], 1, "", "denied"),
    )

    with pytest.raises(RuntimePreflightError, match="stop nwz-web-api"):
        verify_systemd_permissions()


def test_runtime_preflight_rejects_allowed_but_passworded_systemd_rule(monkeypatch):
    """Ein erfolgreicher list-Aufruf beweist ohne !authenticate kein NOPASSWD."""
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args[0],
            0,
            "Sudoers entry: /etc/sudoers\n"
            "    RunAsUsers: ALL\n"
            "    Options: authenticate\n"
            "    Matched: /bin/systemctl stop nwz-web-api\n",
            "",
        ),
    )

    with pytest.raises(RuntimePreflightError, match="NOPASSWD.*stop nwz-web-api"):
        verify_systemd_permissions()


def test_runtime_preflight_prueft_mit_weiche_die_farben(tmp_path, monkeypatch):
    """Blau/Grün (deploy/blaugruen/README.md): Die alten Units sind maskiert,
    gebraucht werden die Freigaben der Farben und das Umschalten."""
    weiche = tmp_path / "aktiv.conf"
    weiche.symlink_to("upstream-blau.conf")
    befehle = verify_release_runtime.sudo_commands(weiche)
    assert ("/bin/systemctl", "stop", "nwz-web-api@blau") in befehle
    assert ("/bin/systemctl", "restart", "nwz-web-frontend@gruen") in befehle
    assert ("/usr/local/sbin/ratslotse-umschalten", "gruen") in befehle
    assert not [b for b in befehle if b[-1] in ("nwz-web-api", "nwz-web-frontend")]

    gefragt = []

    def run(args, **kwargs):
        gefragt.append(args)
        ok = args[-1] != "nwz-web-api@gruen"
        return subprocess.CompletedProcess(args, 0 if ok else 1, "    Options: !authenticate\n", "")

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(RuntimePreflightError, match="sudo fehlt: /bin/systemctl start nwz-web-api@gruen"):
        verify_systemd_permissions(weiche)
    assert gefragt[0] == ["sudo", "-n", "-ll", "/bin/systemctl", "start", "nwz-web-api@blau"]


def test_process_scan_finds_old_repo_python_process(tmp_path):
    root = tmp_path / "app"
    root.mkdir()
    proc_root = tmp_path / "proc"
    process = proc_root / "4711"
    process.mkdir(parents=True)
    (process / "cmdline").write_bytes(
        b"/usr/bin/python3\0scripts/check_council.py\0"
    )
    (process / "cwd").symlink_to(root, target_is_directory=True)

    assert running_repo_python_processes(
        root, proc_root=proc_root, own_pid=9999
    ) == [(4711, "check_council.py")]


def _prozess(proc_root: Path, pid: int, root: Path, *args: str) -> None:
    process = proc_root / str(pid)
    process.mkdir(parents=True)
    (process / "cmdline").write_bytes("\0".join(args).encode() + b"\0")
    (process / "cwd").symlink_to(root, target_is_directory=True)


def test_cron_guard_before_api_stop_ignores_the_api_itself(tmp_path):
    """Vor dem Stopp läuft die API noch — und soll es. Nur ein Cron-/Ops-
    Prozess des Checkouts blockiert; sonst wäre jeder Deploy blockiert.

    13.09. und 20.09.2026: check_cities.py (sonntags 5 Uhr) ließ den Deploy
    erst NACH dem API-Stopp scheitern — Barriere gesetzt, Prod 500."""
    root = tmp_path / "app"
    root.mkdir()
    proc_root = tmp_path / "proc"
    _prozess(proc_root, 100, root, str(root / ".venv/bin/uvicorn"), "app.main:app")
    # So steht sie auf Prod wirklich in der Prozessliste: Der Shebang macht
    # den Interpreter zu argv[0]. Bis 20.09.2026 galt das als Cron, und
    # `--require-no-cron` blockierte jeden Deploy („PID 1153117 (python3)").
    _prozess(proc_root, 101, root, str(root / ".venv/bin/python3"),
             str(root / ".venv/bin/uvicorn"), "app.main:app")

    verify_no_cron_running(root, proc_root=proc_root)   # nur die API: frei
    assert running_repo_python_processes(root, proc_root=proc_root, own_pid=9999) \
        == [(100, "uvicorn"), (101, "uvicorn")], "nach dem Stopp zählt die API weiterhin mit"

    _prozess(proc_root, 200, root, ".venv/bin/python", "scripts/check_cities.py")
    with pytest.raises(RuntimePreflightError, match=r"check_cities\.py.*BEVOR die API"):
        verify_no_cron_running(root, proc_root=proc_root)


def test_long_running_ml_service_blocks_no_deploy(tmp_path):
    """ratslotse-ml läuft dauerhaft aus dem Checkout und wird vom Deploy nicht
    gestoppt. Zählte er als Cron, scheiterte jeder Deploy — vor dem API-Stopp
    (21.12.2026: „PID 364170 (python)") oder, schlimmer, danach mit stehender
    Barriere. Ein Cron, der per `-m` läuft, blockiert weiter."""
    root = tmp_path / "app"
    root.mkdir()
    proc_root = tmp_path / "proc"
    _prozess(proc_root, 300, root, str(root / ".venv/bin/python"), "-m", "council.ml_server",
             "--unix", "/run/ratslotse-ml/ml.sock", "--mode", "0660", "--preload")
    _prozess(proc_root, 301, root, str(root / ".venv/bin/python"), str(root / "council/ml_server.py"))

    verify_no_cron_running(root, proc_root=proc_root)
    assert running_repo_python_processes(root, proc_root=proc_root, own_pid=9999) == []

    _prozess(proc_root, 302, root, ".venv/bin/python", "-m", "scripts.check_council")
    with pytest.raises(RuntimePreflightError, match=r"PID 302 \(scripts\.check_council\)"):
        verify_no_cron_running(root, proc_root=proc_root)


def test_deploy_brings_the_ml_service_up_to_date_before_switching():
    """Nach pip install (neue Abhängigkeiten), vor beiden Umschalt-Wegen: Die
    neue API soll gleich den neuen ML-Dienst treffen. Ein Scheitern darf den
    Deploy nicht abbrechen — die APIs rechnen dann lokal."""
    workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/deploy.yml").read_text()
    schritt = workflow.index("scripts/ml_dienst.py nachziehen")
    assert workflow.index("pip install -q -r requirements.txt") < schritt
    assert schritt < workflow.index("name: Umschalten ohne Ausfall")
    assert schritt < workflow.index("name: Cutover hinter der Wartungsbarriere")
    assert "|| echo \"::warning::ML-Dienst" in workflow[schritt:schritt + 300]


def test_workflow_checks_for_running_crons_before_the_barrier():
    """Der Wächter gehört vor Barriere und API-Stopp, sonst legt er Prod um."""
    workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/deploy.yml").read_text()
    pruefung = workflow.index("--require-no-cron")
    assert pruefung < workflow.index("name: Enter release maintenance barrier")
    assert pruefung < workflow.index('systemctl stop "$api_unit"')


def test_cron_guard_wartet_kurz_bevor_er_abbricht(tmp_path, monkeypatch):
    """Ein Lauf, der in Minuten durch ist, soll den Deploy nicht abräumen.

    `check_council.py` und `check_protocols.py` sind schnell; für sie wäre ein
    roter Lauf samt Neustart von Hand Unfug. Die langen fängt keine sinnvolle
    Wartezeit — check_cities.py lief am 20.09.2026 vierzehn Stunden —, die holt
    `ops-deploy-rueckstand.yml` später nach.
    """
    root = tmp_path / "app"
    root.mkdir()
    antworten = [[(200, "check_council.py")], [(200, "check_council.py")], []]
    monkeypatch.setattr(verify_release_runtime, "running_repo_python_processes",
                        lambda *a, **k: antworten.pop(0))
    monkeypatch.setattr(verify_release_runtime.time, "sleep", lambda _s: None)

    verify_no_cron_running(root, timeout_seconds=60)
    assert antworten == [], "es wurde bis zum Verschwinden nachgefragt"


def test_cron_guard_bricht_nach_der_wartezeit_doch_ab(tmp_path, monkeypatch):
    """Die Wartezeit ist eine Kulanz, kein Freibrief: Was weiterläuft, blockiert."""
    root = tmp_path / "app"
    root.mkdir()
    monkeypatch.setattr(verify_release_runtime, "running_repo_python_processes",
                        lambda *a, **k: [(200, "check_cities.py")])
    monkeypatch.setattr(verify_release_runtime.time, "sleep", lambda _s: None)
    with pytest.raises(RuntimePreflightError, match=r"check_cities\.py.*BEVOR die API"):
        verify_no_cron_running(root, timeout_seconds=1)


@pytest.mark.parametrize("laufend, erwartet", [([], 0), ([(200, "check_cities.py")], 3)])
def test_nur_crons_berichtet_ohne_env_sudo_und_crontab(tmp_path, monkeypatch, capsys,
                                                       laufend, erwartet):
    """Der schlanke Blick für `ops-deploy-rueckstand.yml`.

    Er entscheidet nichts und darf deshalb an nichts scheitern, was den Deploy
    selbst zu Recht aufhält: keine .env, kein sudo-Recht, keine crontab. Nur
    die Frage, ob gerade ein langer Lauf blockiert — 0 frei, 3 belegt.
    """
    monkeypatch.setattr(verify_release_runtime, "running_repo_python_processes",
                        lambda *a, **k: laufend)
    monkeypatch.setattr(sys, "argv", ["verify_release_runtime.py",
                                      "--root", str(tmp_path), "--nur-crons"])
    assert verify_release_runtime.main() == erwartet
    ausgabe = capsys.readouterr().out
    assert ("BELEGT" in ausgabe) == bool(laufend)


def test_workflow_wartet_kurz_auf_laufende_crons():
    """Sechs Deploys hintereinander rot, weil ein Sonntagslauf lief (20.09.2026).
    Die Wartezeit nimmt wenigstens den kurzen Läufen diese Wirkung."""
    workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/deploy.yml").read_text()
    assert "--wait-for-cron" in workflow


def test_workflow_markiert_den_cutover_fuer_den_alarm():
    """Ab der gesetzten Barriere ist ein Abbruch laut — davor nicht.

    Ohne diese Markierung müsste der Alarm raten, und er hat am 20.09.2026
    fünfmal falsch geraten: „die Seite ist unten", während sie lief."""
    schritte = yaml.safe_load(
        (Path(__file__).resolve().parents[1] / ".github/workflows/deploy.yml").read_text()
    )["jobs"]["deploy"]["steps"]
    barriere = next(s for s in schritte
                    if s.get("name") == "Enter release maintenance barrier")
    assert barriere.get("id") == "cutover"
    assert "begonnen=1" in barriere["run"]


def test_handle_scan_finds_database_opened_outside_repo(tmp_path):
    database = tmp_path / "app" / "data" / "council.sqlite"
    database.parent.mkdir(parents=True)
    database.touch()
    proc_root = tmp_path / "proc"
    descriptors = proc_root / "815" / "fd"
    descriptors.mkdir(parents=True)
    (descriptors / "4").symlink_to(database)

    assert prepare_release_databases.open_database_handles(
        [database], proc_root=proc_root, own_pid=9999
    ) == [(815, "council.sqlite")]


def test_release_snapshot_lock_blocks_concurrent_writer(tmp_path):
    database = tmp_path / "ratslotse.sqlite"
    _database(database, "web_users")
    source = prepare_release_databases.inspect_database(database, "web_users")

    locks = prepare_release_databases._lock_sources([source])
    try:
        writer = sqlite3.connect(database, timeout=0)
        try:
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                writer.execute("INSERT INTO web_users (id) VALUES (2)")
        finally:
            writer.close()
    finally:
        prepare_release_databases._release_locks(locks)


def test_maintenance_marker_blocks_both_stores(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / MARKER_NAME).touch()

    with pytest.raises(RuntimeError, match="Release-Wartung aktiv"):
        Store(data / "ratslotse.sqlite")
    with pytest.raises(RuntimeError, match="Release-Wartung aktiv"):
        CouncilStore(data / "council.sqlite")
    assert not (data / "ratslotse.sqlite").exists()
    assert not (data / "council.sqlite").exists()


def test_release_preparation_requires_marker_and_explicit_bypass(
    tmp_path, monkeypatch
):
    data = tmp_path / "data"
    data.mkdir()
    account_store = Store(data / "nwz.sqlite")
    account_store.create_web_user("release@example.org", "hash")
    account_store.close()
    council_store = CouncilStore(
        data / "council.sqlite", ratslotse_db_path=data / "nwz.sqlite"
    )
    council_store.save_session(
        CouncilSession(4702, "Rat", "2026-09-03", "17:00", "Rathaus")
    )
    council_store.close()

    monkeypatch.delenv(BYPASS_ENV, raising=False)
    with pytest.raises(RuntimeError, match="Wartungsmarker fehlt"):
        prepare_release_databases.prepare(tmp_path, "test")

    (data / MARKER_NAME).touch()
    with pytest.raises(RuntimeError, match="Explizite Freigabe"):
        prepare_release_databases.prepare(tmp_path, "test")

    monkeypatch.setenv(BYPASS_ENV, "1")
    monkeypatch.setattr(
        prepare_release_databases, "verify_quiescent", lambda root: None
    )
    monkeypatch.setattr(
        prepare_release_databases, "open_database_handles", lambda paths: []
    )
    account, council, manifest = prepare_release_databases.prepare(tmp_path, "test")
    assert account.is_file() and council.is_file() and manifest.is_file()
    assert not (data / "nwz.sqlite").exists()
    assert (data / "backups" / "nwz_predeploy_test.sqlite").is_file()
    assert (data / "backups" / "council_predeploy_test.sqlite").is_file()
    assert (data / MARKER_NAME).is_file(), "nur der Workflow hebt die Barriere auf"
    document = json.loads(manifest.read_text(encoding="utf-8"))
    assert {entry["source"] for entry in document["databases"]} == {
        "nwz.sqlite",
        "council.sqlite",
    }
    assert all(len(entry["sha256"]) == 64 for entry in document["databases"])


def _snapshot_satz(backup: Path, label: str, created: str) -> list[Path]:
    """Ein Release-Snapshot-Satz, wie ihn ``prepare`` hinterlässt."""
    dateien = [backup / f"nwz_predeploy_{label}.sqlite",
               backup / f"council_predeploy_{label}.sqlite"]
    for pfad in dateien:
        pfad.write_bytes(b"x")
    (backup / f"council_predeploy_{label}.sqlite-shm").write_bytes(b"")
    manifest = backup / f"predeploy_{label}.json"
    manifest.write_text(json.dumps({
        "format": 1, "created_at": created, "label": label,
        "databases": [{"snapshot": p.name} for p in dateien],
    }), encoding="utf-8")
    return dateien + [manifest]


def test_release_snapshots_keep_only_the_newest_deploys(tmp_path):
    """Gemessen am 20.09.2026: 97 Sätze zu je 740 MB, die Prod-Platte zu 99 %
    voll, der Deploy scheiterte an seiner eigenen Sicherung. Die Sätze sind
    die Rücksprung-Basis für IHREN Deploy — drei jüngere machen sie überholt."""
    backup = tmp_path / "backups"
    backup.mkdir()
    for i in range(5):
        _snapshot_satz(backup, f"deploy_{i}", f"2026-09-{10 + i:02d}T10:00:00+00:00")
    # Ein Tagesstand der Rotation und ein Manifest, das sich nicht lesen
    # lässt: Beides bleibt stehen — Aufräumen darf nicht raten.
    (backup / "council_2026-09-14.sqlite").write_bytes(b"x")
    (backup / "predeploy_kaputt.json").write_text("{", encoding="utf-8")
    (backup / "council_predeploy_kaputt.sqlite").write_bytes(b"x")

    geloescht = prepare_release_databases.prune_snapshots(backup)

    uebrig = sorted(p.name for p in backup.iterdir())
    assert "predeploy_deploy_0.json" not in uebrig and "predeploy_deploy_1.json" not in uebrig
    assert "nwz_predeploy_deploy_1.sqlite" not in uebrig
    assert "council_predeploy_deploy_1.sqlite-shm" not in uebrig
    for i in (2, 3, 4):
        assert f"predeploy_deploy_{i}.json" in uebrig
        assert f"council_predeploy_deploy_{i}.sqlite" in uebrig
    assert "council_2026-09-14.sqlite" in uebrig
    assert "predeploy_kaputt.json" in uebrig and "council_predeploy_kaputt.sqlite" in uebrig
    assert len(geloescht) == 2 * 4   # je Satz zwei Snapshots, shm, Manifest


def test_release_preparation_prunes_older_snapshots(tmp_path, monkeypatch):
    """Der Lauf selbst räumt auf — nach dem eigenen, verifizierten Satz."""
    data = tmp_path / "data"
    data.mkdir()
    account_store = Store(data / "nwz.sqlite")
    account_store.create_web_user("release@example.org", "hash")
    account_store.close()
    council_store = CouncilStore(
        data / "council.sqlite", ratslotse_db_path=data / "nwz.sqlite"
    )
    council_store.save_session(
        CouncilSession(4702, "Rat", "2026-09-03", "17:00", "Rathaus")
    )
    council_store.close()
    backup = data / "backups"
    backup.mkdir()
    for i in range(3):
        _snapshot_satz(backup, f"alt_{i}", f"2026-09-{10 + i:02d}T10:00:00+00:00")

    (data / MARKER_NAME).touch()
    monkeypatch.setenv(BYPASS_ENV, "1")
    monkeypatch.setattr(prepare_release_databases, "verify_quiescent", lambda root: None)
    monkeypatch.setattr(prepare_release_databases, "open_database_handles", lambda paths: [])
    prepare_release_databases.prepare(tmp_path, "neu")

    manifeste = sorted(p.name for p in backup.glob("predeploy_*.json"))
    assert manifeste == ["predeploy_alt_1.json", "predeploy_alt_2.json", "predeploy_neu.json"]
    assert not (backup / "council_predeploy_alt_0.sqlite").exists()
    assert (backup / "council_predeploy_neu.sqlite").is_file()


def test_workflow_guards_final_backup_and_migrations_at_cutover():
    workflow = Path(".github/workflows/deploy.yml").read_text(encoding="utf-8")

    assert workflow.index("Create and verify pre-transfer rollback baseline") < workflow.index(
        "Verify release runtime prerequisites"
    ) < workflow.index("Deploy via rsync")
    assert "< scripts/verify_predeploy_backup.py" in workflow
    assert "< scripts/verify_release_runtime.py" in workflow
    assert workflow.index("Enter release maintenance barrier") < workflow.index(
        "Deploy via rsync"
    )
    assert workflow.index("set -o noclobber") < workflow.index(
        "Deploy via rsync"
    ) < workflow.index('sudo /bin/systemctl stop "$api_unit"') < workflow.index(
        "--require-quiescent"
    )
    assert workflow.index('snapshot_label="deploy_') < workflow.index(
        "scripts/prepare_release_databases.py"
    ) < workflow.index("--snapshot-label") < workflow.index('rm -f "$wartung"')
    assert workflow.index('rm -f "$wartung"') < workflow.index(
        'sudo /bin/systemctl start "$api_unit"'
    ) < workflow.index('sudo /bin/systemctl restart "$web_unit"')
