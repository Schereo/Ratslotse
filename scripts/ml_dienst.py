"""Bring the shared ML daemon onto the code the deploy just brought.

``ratslotse-ml`` (``deploy/ml/``) runs for days from ``~/app`` and keeps the
code it was started with. Its ``/health`` names the repo files it loaded and
one hash over them as loaded; this script hashes the same files on disk. Only
if the two differ — or the daemon is older than this check, or does not
answer — it restarts the service (``sudo`` is allowed by
``/etc/sudoers.d/ratslotse-ml``, written by ``deploy/ml/einrichten.sh``) and
waits until the new process answers with the code on disk.

A restart costs the running APIs a few seconds in which they compute locally,
so it only happens when the daemon's own code changed — not on every deploy.

Never fails a deploy: exit 0 = up to date (or no daemon set up), 2 = warning.

    python scripts/ml_dienst.py nachziehen [--warte 120]
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))

from council import ml_client  # noqa: E402

UNIT = "ratslotse-ml"
SOCKET_URL = "unix:///run/ratslotse-ml/ml.sock"


def eingerichtet() -> bool:
    """Is the service set up on this machine? Without systemd: no."""
    try:
        r = subprocess.run(
            ["systemctl", "is-enabled", UNIT], capture_output=True, text=True, timeout=10
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0


def dienst_url(root: Path) -> str:
    """``ML_SERVICE_URL`` from the host ``.env`` (SSH does not load it)."""
    try:
        for line in (root / ".env").read_text(encoding="utf-8").splitlines():
            if line.startswith("ML_SERVICE_URL="):
                wert = line.split("=", 1)[1].strip()
                if wert:
                    return wert
    except OSError:
        pass
    return SOCKET_URL


def neustart_grund(health: dict[str, Any] | None, root: Path) -> str | None:
    """Why the daemon must be restarted, or ``None`` if it runs the code on disk."""
    if health is None:
        return "antwortet nicht"
    code = health.get("code")
    if not isinstance(code, dict) or not code.get("files") or not code.get("hash"):
        return "meldet keinen Code-Stand (Dienst älter als diese Prüfung)"
    if ml_client.code_fingerprint(code["files"], root) != code["hash"]:
        return "Code geändert"
    return None


def nachziehen(root: Path, warte: float) -> int:
    if not eingerichtet():
        print(f"{UNIT} ist hier nicht eingerichtet — nichts zu tun.")
        return 0
    url = dienst_url(root)
    grund = neustart_grund(ml_client.remote_health(url=url, timeout=5), root)
    if grund is None:
        print(f"{UNIT} läuft schon mit diesem Code — kein Neustart.")
        return 0

    print(f"{UNIT} wird neu gestartet: {grund}.", flush=True)
    try:
        r = subprocess.run(
            ["sudo", "-n", "/bin/systemctl", "restart", UNIT],
            capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"WARNUNG: Neustart nicht möglich ({exc}). Die APIs rechnen lokal.")
        return 2
    if r.returncode != 0:
        print(f"WARNUNG: systemctl restart {UNIT} scheiterte: {r.stderr.strip()[:300]}")
        return 2

    frist = time.monotonic() + warte
    health = None
    while time.monotonic() < frist:
        health = ml_client.remote_health(url=url, timeout=3)
        if health is not None and neustart_grund(health, root) is None:
            break
        time.sleep(1)
    else:
        print(f"WARNUNG: {UNIT} meldet sich nach {warte:.0f} s nicht mit dem neuen Code.")
        return 2

    auth = health.get("auth")
    if auth != "token":
        print(f"WARNUNG: {UNIT} läuft, aber auth={auth!r} — ohne Token bedient er nichts.")
        return 2
    print(f"{UNIT} läuft mit dem neuen Code ({len(health['code']['files'])} Dateien, auth=token).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Den ML-Dienst auf den Code des Deploys bringen.")
    sub = parser.add_subparsers(dest="befehl", required=True)
    p = sub.add_parser("nachziehen", help="Neu starten, wenn sich der Code des Dienstes geändert hat")
    p.add_argument("--root", default=str(WURZEL))
    p.add_argument("--warte", type=float, default=120.0, help="Sekunden bis zum Abbruch (Vorladen der Modelle)")
    args = parser.parse_args(argv)
    try:
        return nachziehen(Path(args.root).resolve(), args.warte)
    except Exception as exc:  # noqa: BLE001 — a deploy helper must not break the deploy
        print(f"WARNUNG: ml_dienst.py ist gescheitert: {exc!r}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
