#!/usr/bin/env python3
"""The local measuring stand: gold runs against the code of THIS worktree.

Until 12/2026 the gold cases could only be measured on a server, and only for
code that was already rolled out there: "Frag den Rat" is measured through the
running service, and both paths need the embeddings the local snapshot leaves
out. An improvement loop (``eval/SCHLEIFE.md``) has to measure a candidate
*before* it is merged, next to the baseline, on the same data. The dev
container cannot host that: it has 5 GB, the service takes about 2.5 of them,
and a measuring run that meets a deploy takes the container down (19.12.2026).

So: the full snapshot (``lokale_daten.py hol --voll`` / ``setz --voll``), the
backend of this worktree on a free port, and the same runners as on the
server::

    python scripts/messstand.py stand
    python scripts/messstand.py ask  --label basis-1 [--nur id,id] [--ohne-richter]
    python scripts/messstand.py deep --label basis-1 [--nur id,id]

**What this script takes care of**, because each of these was a silent
mis-measurement once:

- *Feature flags.* A local backend starts with no flag — the production
  configuration with everything new switched off. dev runs with all flags.
  The stand measures with ``--schalter '*'`` (as dev) unless told otherwise,
  restarts its own backend when the flags differ, and the run card records
  them.
- *Embeddings.* Without them the search silently falls back to keywords. The
  stand refuses a database copy without vectors.
- *Token.* The runner signs its own short-lived token; it needs the secret the
  local backend runs with and a made-up account (``saat_konten.py``).
- *Keys.* A worktree has no ``.env``; the one of the main checkout is used.
- *Caches.* The service remembers the question analysis per process. Two runs
  against one server then share it: only the first one draws the routing, and
  the pair looks steadier than it is (21.12.2026: 88 analysis calls in the
  first run, none in the second). The stand starts its backend with
  ``COUNCIL_QA_CACHE=0`` and restarts one it did not start itself.

Results land in ``data/eval_gold/`` of this worktree, as on a server. Costs go
to the local key — ``eval/schleife.py`` keeps the budget.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import urllib.request
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))
sys.path.insert(0, str(WURZEL / "scripts"))

import dev  # noqa: E402

#: The made-up admin account from ``scripts/saat_konten.py``.
KONTO = "chef@example.org"
RAT = WURZEL / "data" / "council.sqlite"
KONTEN = WURZEL / "data" / "ratslotse.sqlite"
#: PID of the backend the stand started itself — that one runs without caches.
MARKE = WURZEL / "data" / "eval_gold" / ".messserver"


def _env_datei() -> Path | None:
    """The ``.env`` of this worktree, else the one of the main checkout."""
    kandidaten = [WURZEL / ".env"]
    try:
        gemeinsam = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            cwd=WURZEL, capture_output=True, text=True, check=True).stdout.strip()
        if gemeinsam:
            kandidaten.append(Path(gemeinsam).parent / ".env")
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        pass
    return next((p for p in kandidaten if p.exists()), None)


def umgebung(schalter: str) -> dict[str, str]:
    """The environment of backend and runner: keys, flags, databases, secret."""
    from dotenv import dotenv_values

    datei = _env_datei()
    aus_datei = {k: v for k, v in (dotenv_values(datei) if datei else {}).items() if v is not None}
    env = {**aus_datei, **os.environ}
    env.update({
        "FEATURE_FLAGS": schalter,
        "COUNCIL_DB": str(RAT),
        "RATSLOTSE_DB": str(KONTEN),
        "WEB_JWT_SECRET": env.get("WEB_JWT_SECRET") or dev.LOKALES_GEHEIMNIS,
        # Every run draws its own question analysis (see "Caches" above).
        "COUNCIL_QA_CACHE": "0",
    })
    return env


def pruefen() -> list[str]:
    """What is missing for a measurement — empty when the stand is ready."""
    from kern.dbfehler import nur_lesen

    fehlt: list[str] = []
    vektoren = 0
    if RAT.exists():
        try:
            db = nur_lesen(RAT)
            try:
                vektoren = db.execute("SELECT COUNT(*) FROM council_embeddings").fetchone()[0]
            finally:
                db.close()
        except sqlite3.Error:
            vektoren = 0
    if not vektoren:
        fehlt.append("data/council.sqlite trägt keine Embeddings — die Suche fiele auf Stichworte "
                     "zurück:\n    python scripts/lokale_daten.py hol --voll && "
                     "python scripts/lokale_daten.py setz --voll --ueberschreiben")
    konto = False
    if KONTEN.exists():
        try:
            db = nur_lesen(KONTEN)
            try:
                konto = bool(db.execute("SELECT 1 FROM web_users WHERE email = ?", (KONTO,)).fetchone())
            finally:
                db.close()
        except sqlite3.Error:
            konto = False
    if not konto:
        fehlt.append(f"Das Messkonto {KONTO} fehlt:\n    python scripts/saat_konten.py")
    return fehlt


def _schalter_des_dienstes(basis: str) -> list[str] | None:
    try:
        with urllib.request.urlopen(f"{basis}/api/app-config", timeout=10) as antwort:
            return sorted(json.loads(antwort.read()).get("features") or [])
    except (OSError, ValueError):
        return None


def _vom_messstand(stand: dict) -> bool:
    """Whether the running backend is the one the stand started (caches off)."""
    try:
        return MARKE.read_text().strip() == str(stand["pid"])
    except OSError:
        return False


def dienst(env: dict[str, str]) -> str:
    """The address of this worktree's backend, running with the wanted flags."""
    from kern import features

    gewollt = sorted(features.aktive(env["FEATURE_FLAGS"]))
    stand = dev.lies_stand()
    if stand and _schalter_des_dienstes(stand["basis"]) != gewollt:
        print("Der eigene Server läuft mit anderen Schaltern — Neustart.", flush=True)
        subprocess.run([sys.executable, "scripts/dev.py", "stop"], cwd=WURZEL, env=env, check=False)
        stand = None
    if stand and not _vom_messstand(stand):
        print("Der eigene Server wurde nicht vom Messstand gestartet — Neustart ohne Caches.", flush=True)
        subprocess.run([sys.executable, "scripts/dev.py", "stop"], cwd=WURZEL, env=env, check=False)
        stand = None
    if not stand:
        subprocess.run([sys.executable, "scripts/dev.py", "start"], cwd=WURZEL, env=env, check=True)
        stand = dev.lies_stand()
        if stand:
            MARKE.parent.mkdir(parents=True, exist_ok=True)
            MARKE.write_text(str(stand["pid"]))
    if not stand:
        raise SystemExit("Der Server ließ sich nicht starten (scripts/dev.py start).")
    if _schalter_des_dienstes(stand["basis"]) != gewollt:
        raise SystemExit("Der Server läuft nicht mit den gewollten Schaltern.")
    return stand["basis"]


def messen(args: argparse.Namespace) -> int:
    fehlt = pruefen()
    if fehlt:
        print("\n".join(fehlt), file=sys.stderr)
        return 1
    env = umgebung(args.schalter)
    if args.weg == "ask":
        befehl = [sys.executable, "scripts/eval_ask_gold.py", "--basis", dienst(env),
                  "--konto", KONTO, "--befreien", "--label", args.label]
        if args.ohne_richter:
            befehl.append("--ohne-richter")
        befehl += ["--satz", args.satz, "--parallel", str(args.parallel)]
    else:
        befehl = [sys.executable, "scripts/eval_deep_gold.py", "--db", str(RAT), "--label", args.label]
    if args.nur:
        befehl += ["--nur", args.nur]
    if args.zweck:
        env["GOLD_ZWECK"] = args.zweck
    if args.richter != "api":
        # The judge on the subscription instead of per call (abo_richter.py).
        from scripts import abo_richter
        modell = args.richter.partition(":")[2] or abo_richter.DEFAULT_MODEL
        env["COUNCIL_GOLD_JUDGE_MODEL"] = abo_richter.PREFIX + modell
    return subprocess.run(befehl, cwd=WURZEL, env=env, check=False).returncode


def stand(_args: argparse.Namespace) -> int:
    fehlt = pruefen()
    for zeile in fehlt:
        print(zeile)
    laeuft = dev.lies_stand()
    if laeuft:
        an = _schalter_des_dienstes(laeuft["basis"])
        print(f"Eigener Server: {laeuft['basis']}, {len(an or [])} Schalter an.")
    else:
        print("Eigener Server: läuft nicht (startet beim Messen von selbst).")
    if not fehlt:
        print("Der Messstand ist bereit.")
    return 1 if fehlt else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    unter = ap.add_subparsers(dest="was", required=True)
    for weg, hilfe in (("ask", "Frag den Rat, über den eigenen Server"),
                       ("deep", "Gründliche Recherche, im Prozess")):
        p = unter.add_parser(weg, help=hilfe)
        p.add_argument("--label", required=True)
        p.add_argument("--nur", help="nur diese Fälle (ids, durch Komma)")
        p.add_argument("--schalter", default="*",
                       help="FEATURE_FLAGS der Messung; Vorgabe '*' = alle, wie dev")
        p.add_argument("--zweck", help="warum gemessen wird — steht im Lauf")
        p.add_argument("--richter", default="api", metavar="api|abo|abo:<modell>",
                       help="Faktenrichter: über die API (Vorgabe, kostet je Fall) oder "
                            "über die Antigravity-CLI auf dem Abo")
        if weg == "ask":
            p.add_argument("--satz", choices=("kern", "breit", "alle", "nutzer"), default="kern",
                           help="kern: handgebaut (Vorgabe); breit: aus Dokumenten; alle: beide; "
                                "nutzer: Leserfragen")
            p.add_argument("--ohne-richter", action="store_true",
                           help="nur die Suche messen (Kontext-Recall)")
            p.add_argument("--parallel", type=int, default=1,
                           help="so viele Fälle gleichzeitig (Vorgabe 1)")
        p.set_defaults(fn=messen, weg=weg)
    unter.add_parser("stand", help="ist der Messstand bereit?").set_defaults(fn=stand)
    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
