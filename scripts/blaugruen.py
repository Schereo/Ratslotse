#!/usr/bin/env python3
"""Blau/Grün: neuen Stand neben dem laufenden starten, prüfen, umschalten.

**Wozu.** Bis 12/2026 startete jeder Deploy API und Frontend neu, und die
Seite war in dieser Zeit weg. Auf Prod dauerte das rund 40 Sekunden, bei bis
zu acht Deploys am Tag. Jetzt laufen beide Dienste in zwei Farben (blau, grün)
mit eigenen Ports. Eine nginx-Weiche auf der VM hält die bekannten Adressen
(:3000 für den Edge, 127.0.0.1:8000 für alles Lokale) und zeigt auf genau eine
Farbe. Ein Deploy startet die ANDERE Farbe mit dem neuen Stand, prüft sie,
stellt die Weiche um und stoppt die alte Farbe erst danach.

**Was ein Deploy NICHT abdeckt.** Den Code tauscht der Deploy schon vorher auf
der Platte aus (git reset bzw. rsync). Die alte Farbe läuft also bis zum
Umschalten auf Dateien, die nicht mehr ihre sind. Das war mit dem Neustart
vorher genauso. Migrationen laufen, sobald die neue Farbe die Datenbank
öffnet, also schon während die alte noch ausliefert. Auf dev ist das
vertretbar. Prod nimmt diesen Weg deshalb nur, wenn sich keine Schema-Datei
geändert hat (scripts/deploy_weg.py), sonst die Wartungsbarriere (deploy.yml).

Einrichtung der VM, Rückbau und Hintergrund: deploy/blaugruen/README.md.

Aufrufe auf dem Server, im App-Verzeichnis::

    python3 scripts/blaugruen.py status
    python3 scripts/blaugruen.py deploy --build web/frontend/.next-build
    python3 scripts/blaugruen.py neustart   # aktive Farbe neu starten (mit Ausfall)
    eval "$(python3 scripts/blaugruen.py einheiten)"   # $api_unit, $web_unit, $next_dir
    python3 scripts/blaugruen.py statisch --build web/frontend/.next-build --build web/frontend/.next-blau

``einheiten`` nennt die Units und das Build-Verzeichnis, die gerade
ausliefern, als Shell-Zuweisungen. Ohne Weiche (VM nicht eingerichtet oder
zurückgebaut) sind das die alten Namen. So kommen der Prod-Deploy hinter der
Wartungsbarriere und ops-wartungsbarriere.yml mit beiden Aufbauten zurecht.

Rückgabe von ``deploy``:
  0  umgeschaltet, alles grün
  2  umgeschaltet, nur Rand-Proben der Rauchprobe rot (wie rauchprobe.py)
  1  NICHT umgeschaltet oder zurückgeschaltet: Die alte Farbe liefert weiter aus.

Nur Standardbibliothek: Das Skript läuft auch mit dem System-Python.
"""
from __future__ import annotations

import argparse
import io
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "web" / "frontend"
KONFIG = Path("/etc/ratslotse")
WEICHE = Path("/etc/nginx/ratslotse/aktiv.conf")
UMSCHALTEN = "/usr/local/sbin/ratslotse-umschalten"
SYSTEMCTL = "/bin/systemctl"
FARBEN = ("blau", "gruen")
#: Die Weiche auf diesem Rechner, so wie Frontend-Rewrites und Skripte sie ansprechen.
WEICHE_API = "http://127.0.0.1:8000"
WEICHE_WEB = "http://127.0.0.1:3000"
#: So lange darf eine Farbe zum Hochfahren brauchen. Die API lädt beim Start
#: Modelle und Datenbanken (gemessen auf dev: 10 bis 40 s).
API_START_S = 180
API_READY_S = 60
WEB_START_S = 60
#: Nach dem Umschalten bekommen laufende Anfragen so lange Zeit, auf der alten
#: Farbe fertig zu werden, bevor sie stoppt. Ströme (Lotti) brechen danach ab,
#: und der Client verbindet sich neu, jetzt mit der neuen Farbe.
AUSLAUF_S = 10
#: Maximale Laufzeit für das Nachziehen der kuratierten Themenakten vor einem
#: Dev-Neustart (Normalfall ~2–3 s; schützt gegen hängenden Neustart).
THEMENAKTEN_TIMEOUT_S = 120
#: Where nginx serves /_next/static/ from (deploy/blaugruen/README.md,
#: "Kompression"). Outside the home directory on purpose: /home/<user> is 750,
#: and nginx (www-data) must not see the rest of it. einrichten.sh creates it.
STATISCH = Path(os.environ.get("RATSLOTSE_STATISCH", "/srv/ratslotse/statisch"))
#: A file that belonged to no deployed build for this long is deleted. Chunk
#: names carry their content hash, so builds share the directory, and a tab
#: opened before a deploy still finds the scripts of its own build.
STATISCH_TAGE = 14


class Abbruch(RuntimeError):
    """Der Deploy hört auf; die Meldung sagt, in welchem Zustand."""


@dataclass(frozen=True)
class Farbe:
    name: str
    api_port: int
    web_port: int
    next_dir: str

    @property
    def api(self) -> str:
        return f"http://127.0.0.1:{self.api_port}"

    @property
    def web(self) -> str:
        return f"http://127.0.0.1:{self.web_port}"

    @property
    def einheiten(self) -> tuple[str, str]:
        """API zuerst: Das Frontend fragt beim Start schon die API."""
        return (f"nwz-web-api@{self.name}", f"nwz-web-frontend@{self.name}")


def farbe(name: str) -> Farbe:
    """Ports und Build-Verzeichnis aus /etc/ratslotse/<farbe>.env (einrichten.sh)."""
    werte: dict[str, str] = {}
    for zeile in (KONFIG / f"{name}.env").read_text().splitlines():
        if "=" in zeile and not zeile.lstrip().startswith("#"):
            k, v = zeile.split("=", 1)
            werte[k.strip()] = v.strip()
    return Farbe(name, int(werte["API_PORT"]), int(werte["WEB_PORT"]),
                 werte["RATSLOTSE_NEXT_DIR"])


def aktive_farbe() -> str:
    if not WEICHE.is_symlink():
        raise Abbruch(f"{WEICHE} fehlt: Die VM ist nicht für Blau/Grün eingerichtet "
                      "(deploy/blaugruen/einrichten.sh).")
    m = re.fullmatch(r"upstream-(blau|gruen)\.conf", os.readlink(WEICHE))
    if not m:
        raise Abbruch(f"{WEICHE} zeigt auf {os.readlink(WEICHE)!r}, erwartet upstream-blau/gruen.conf.")
    return m.group(1)


def einheiten() -> dict[str, str]:
    """Was gerade ausliefert: die Units der aktiven Farbe, ohne Weiche die alten."""
    if not WEICHE.is_symlink():
        return {"farbe": "", "api_unit": "nwz-web-api", "web_unit": "nwz-web-frontend",
                "next_dir": ".next"}
    f = farbe(aktive_farbe())
    return {"farbe": f.name, "api_unit": f.einheiten[0], "web_unit": f.einheiten[1],
            "next_dir": f.next_dir}


def andere(name: str) -> str:
    return FARBEN[1 - FARBEN.index(name)]


# --- Static files for nginx --------------------------------------------------


def statisch_ablegen(builds: list[Path], ziel: Path = STATISCH,
                     tage: float = STATISCH_TAGE) -> dict[str, int]:
    """Copy ``<build>/static`` of every given build to ``ziel/_next/static``.

    nginx serves the files from there, with the ``.br``/``.gz`` variants the
    runner wrote (web/frontend/scripts/vorkomprimieren.mjs). Every copied file
    gets a fresh mtime; whatever no build touched for ``tage`` days goes. Pass
    the new build AND the one serving now: an open tab keeps loading the
    scripts of the build it came with.

    Without ``ziel`` (VM not set up for it) nothing happens; nginx then finds
    no file and asks Next, as before.
    """
    if not ziel.is_dir():
        print(f"Statische Dateien: {ziel} fehlt, nginx fragt weiter Next (einrichten.sh).")
        return {"kopiert": 0, "geloescht": 0}
    basis = ziel / "_next" / "static"
    jetzt = time.time()
    kopiert = 0
    for build in builds:
        quelle = build / "static"
        if not quelle.is_dir():
            continue
        for datei in quelle.rglob("*"):
            if not datei.is_file():
                continue
            nach = basis / datei.relative_to(quelle)
            nach.parent.mkdir(parents=True, exist_ok=True)
            # Copy under a temporary name and rename: nginx never sees half a
            # file, and the pruning below never sees it with an old mtime.
            tmp = nach.with_name(f".{nach.name}.{os.getpid()}.tmp")
            shutil.copyfile(datei, tmp)
            os.chmod(tmp, 0o644)
            os.utime(tmp, (jetzt, jetzt))
            os.replace(tmp, nach)
            kopiert += 1
    grenze = jetzt - tage * 86400
    geloescht = 0
    if basis.is_dir():
        for datei in basis.rglob("*"):
            if datei.is_file() and datei.stat().st_mtime < grenze:
                datei.unlink()
                geloescht += 1
        # Empty directories of old builds (`static/<build id>/`), deepest first.
        # The others readable for nginx whatever the deploy's umask was.
        for ordner in sorted((p for p in basis.rglob("*") if p.is_dir()),
                             key=lambda p: len(p.parts), reverse=True):
            if not any(ordner.iterdir()):
                ordner.rmdir()
            else:
                os.chmod(ordner, 0o755)
        for ordner in (basis, basis.parent):
            os.chmod(ordner, 0o755)
    print(f"Statische Dateien: {kopiert} nach {basis} kopiert, {geloescht} alte gelöscht.")
    return {"kopiert": kopiert, "geloescht": geloescht}


def statisch_sicher(builds: list[Path]) -> None:
    """``statisch_ablegen`` for the deploy: a failure costs compression, never the deploy."""
    try:
        statisch_ablegen(builds)
    except OSError as e:
        print(f"WARNUNG: Statische Dateien nicht abgelegt ({e}); nginx fragt Next.")


# --- Dienste und HTTP --------------------------------------------------------

def sudo(*befehl: str) -> None:
    """Genau die Befehle, die /etc/sudoers.d/ratslotse-blaugruen freigibt."""
    subprocess.run(["sudo", "-n", *befehl], check=True)


def dienste(aktion: str, f: Farbe) -> None:
    reihe = f.einheiten if aktion != "stop" else tuple(reversed(f.einheiten))
    for e in reihe:
        sudo(SYSTEMCTL, aktion, e)


def zustand(einheit: str) -> tuple[str, int]:
    """ActiveState und NRestarts. Das geht ohne sudo."""
    aus = subprocess.run([SYSTEMCTL, "show", "-p", "ActiveState", "-p", "NRestarts", einheit],
                         capture_output=True, text=True, check=False).stdout
    werte: dict[str, str] = {}
    for z in aus.splitlines():
        k, _, v = z.partition("=")
        werte[k] = v
    return werte.get("ActiveState", "?"), int(werte.get("NRestarts") or 0)


def abruf(url: str, zeitlimit: float = 5,
          kopf: dict[str, str] | None = None) -> tuple[int, dict[str, str], bytes]:
    """Status, Kopfzeilen, Inhalt. Status 0 heißt: keine Antwort."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=kopf or {}),
                                    timeout=zeitlimit) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        try:
            body = e.read(4096)
        except OSError:
            body = b""
        return e.code, {k.lower(): v for k, v in e.headers.items()}, body
    except (urllib.error.URLError, OSError):
        return 0, {}, b""


def warte_auf(url: str, sekunden: int, einheit: str | None = None) -> bool:
    """Bis ``url`` mit 2xx antwortet. Stürzt die Einheit ab (systemd startet
    sie neu, NRestarts > 0), wird nicht bis zum Ende gewartet."""
    ende = time.monotonic() + sekunden
    while time.monotonic() < ende:
        if 200 <= abruf(url, 3)[0] < 300:
            return True
        if einheit:
            state, neustarts = zustand(einheit)
            if state == "failed" or neustarts > 0:
                return False
        time.sleep(0.25)
    return False


def zeige_status(einheit: str) -> None:
    """Letzte Zeilen des Journals, damit der Actions-Lauf den Grund zeigt."""
    subprocess.run(["sudo", "-n", SYSTEMCTL, "status", einheit], check=False)


def rauchprobe(basis: str) -> int:
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "rauchprobe.py"),
                           "--basis", basis], check=False).returncode


#: Eine öffentliche Ratsseite, wie der Edge sie für einen Gast schickt: ohne
#: Cookie, ohne Sec-Fetch-Dest, mit ``X-Forwarded-Proto: https``. Damit geht sie
#: durch die Umschreibung auf den Zwilling (web/frontend/lib/full-page.ts).
#: Genau die lieferte vom 08. bis 10.12.2026 jedem Gast 500, während die
#: Startseite 200 sagte: Ohne die Kopfzeile ging der Aufruf hier durch.
GAST_SEITE = "/council/archiv"
EDGE_KOPF = {"X-Forwarded-Proto": "https", "User-Agent": "ratslotse-blaugruen"}


def frontend_ok(basis: str) -> bool:
    """Startseite 200, und ein darin verlinktes Skript ist auch da. Das fängt
    ein Frontend, das aus dem falschen Build-Verzeichnis ausliefert. Dazu eine
    Ratsseite als Gast, so wie Google sie abruft."""
    status, _, inhalt = abruf(basis + "/", 15)
    if status != 200:
        return False
    m = re.search(rb'/_next/static/[^"\'\s<>]+\.js', inhalt)
    if m is not None and abruf(basis + m.group(0).decode(), 10)[0] != 200:
        return False
    gast = abruf(basis + GAST_SEITE, 20, EDGE_KOPF)[0]
    if gast != 200:
        print(f"{GAST_SEITE} als Gast über https: {gast or 'keine Antwort'}")
        return False
    return True


def umschalten(name: str) -> bool:
    """ratslotse-umschalten lehnt ab, wenn die Farbe nicht antwortet."""
    try:
        sudo(UMSCHALTEN, name)
        return True
    except subprocess.CalledProcessError:
        return False


def weiche_zeigt_auf(name: str, sekunden: int = 15) -> bool:
    """Der Reload ist ein Signal; neue nginx-Worker brauchen einen Moment."""
    ende = time.monotonic() + sekunden
    while time.monotonic() < ende:
        status, kopf, _ = abruf(WEICHE_API + "/api/health", 3)
        if status == 200 and kopf.get("x-ratslotse-farbe") == name:
            return True
        time.sleep(0.2)
    return False


# --- Befehle ------------------------------------------------------------------

def deploy(build: Path | None, auslauf_s: float = AUSLAUF_S) -> int:
    alt = farbe(aktive_farbe())
    neu = farbe(andere(alt.name))
    print(f"Blau/Grün: {alt.name} liefert aus, {neu.name} bekommt den neuen Stand.")

    # Reste eines abgebrochenen Laufs: Die neue Farbe muss leer anfangen.
    dienste("stop", neu)
    ziel = FRONTEND / neu.next_dir
    if build is not None:
        if not build.is_dir():
            raise Abbruch(f"Build {build} fehlt.")
        shutil.rmtree(ziel, ignore_errors=True)
        build.rename(ziel)
    elif not ziel.is_dir():
        raise Abbruch(f"Weder --build noch {ziel}.")
    statisch_sicher([ziel, FRONTEND / alt.next_dir])

    def neu_verwerfen(grund: str) -> int:
        print(f"FEHLER: {grund}")
        for e in neu.einheiten:
            zeige_status(e)
        dienste("stop", neu)
        print(f"Nicht umgeschaltet: {alt.name} liefert weiter aus.")
        return 1

    def zurueck(grund: str) -> int:
        if not umschalten(alt.name):
            # Beide Farben in Frage: neu ist rot, alt nimmt die Weiche nicht.
            # Dann bleibt neu stehen. Eine rote Farbe ist besser als keine.
            print(f"FEHLER: {grund}\nUND die Weiche nimmt {alt.name} nicht zurück. "
                  f"{neu.name} bleibt aktiv, bitte von Hand prüfen (blaugruen.py status).")
            return 1
        return neu_verwerfen(f"{grund}; zurückgeschaltet auf {alt.name}.")

    dienste("start", neu)
    api_einheit, web_einheit = neu.einheiten
    if not warte_auf(neu.api + "/api/health", API_START_S, api_einheit):
        return neu_verwerfen(f"Die API ({neu.name}, :{neu.api_port}) kam nicht hoch.")
    print(f"API {neu.name} antwortet.")

    if not warte_auf(neu.api + "/api/ready", API_READY_S, api_einheit):
        r_status, _, r_body = abruf(neu.api + "/api/ready", 3)
        detail = r_body[:300].decode("utf-8", errors="replace")
        return neu_verwerfen(
            f"Die API ({neu.name}, :{neu.api_port}) wurde nicht bereit "
            f"(/api/ready HTTP {r_status}: {detail})."
        )
    print(f"API {neu.name} ist bereit.")

    # Erst die Probe gegen die neue Farbe: Bis hierher hat niemand sie gesehen.
    # 1 = Kern rot → nicht umschalten; 2 = nur Rand-Proben → umschalten, melden.
    rc = rauchprobe(neu.api)
    if rc not in (0, 2):
        return neu_verwerfen(f"Rauchprobe gegen {neu.name} rot (Rückgabe {rc}).")
    rand_rot = rc == 2

    if not warte_auf(neu.web + "/", WEB_START_S, web_einheit) or not frontend_ok(neu.web):
        return neu_verwerfen(f"Das Frontend ({neu.name}, :{neu.web_port}) liefert nicht richtig aus.")
    print(f"Frontend {neu.name} antwortet.")

    if not umschalten(neu.name):
        return neu_verwerfen("ratslotse-umschalten hat abgelehnt (Meldung oben).")
    if not weiche_zeigt_auf(neu.name):
        return zurueck("Die Weiche zeigt nach dem Umschalten nicht auf die neue Farbe")

    # Dieselbe Probe noch einmal, jetzt durch die Weiche, also so, wie Frontend
    # und Skripte die API erreichen. Ist der Kern hier rot, geht die Weiche
    # zurück. Die alte Farbe läuft ja noch.
    rc = rauchprobe(WEICHE_API)
    if rc not in (0, 2):
        return zurueck(f"Rauchprobe durch die Weiche rot (Rückgabe {rc})")
    rand_rot = rand_rot or rc == 2
    if not frontend_ok(WEICHE_WEB):
        return zurueck("Frontend durch die Weiche nicht in Ordnung")

    print(f"Umgeschaltet auf {neu.name}. {alt.name} läuft {auslauf_s:g} s aus.")
    time.sleep(auslauf_s)
    dienste("stop", alt)
    # Hielt ein Strom das Frontend über TimeoutStopSec offen, hat systemd hart
    # beendet und die Unit steht auf „failed". Das ist hier gewollt und soll
    # nicht als Störung in `systemctl --failed` stehen.
    for e in alt.einheiten:
        subprocess.run(["sudo", "-n", SYSTEMCTL, "reset-failed", e], check=False)
    shutil.rmtree(FRONTEND / alt.next_dir, ignore_errors=True)
    print(f"Fertig: {neu.name} liefert aus, {alt.name} gestoppt.")
    return 2 if rand_rot else 0


def _env_lesen(datei: Path) -> dict[str, str]:
    """``.env`` als Wörterbuch (reine Standardbibliothek, kein Shell-Code)."""
    werte: dict[str, str] = {}
    if not datei.is_file():
        return werte
    for zeile in datei.read_text(encoding="utf-8", errors="replace").splitlines():
        zeile = zeile.strip()
        if not zeile or zeile.startswith("#") or "=" not in zeile:
            continue
        name, wert = zeile.split("=", 1)
        werte[name.strip()] = wert.strip().strip("\"'")
    return werte


def _ist_dev_umgebung(env: dict[str, str]) -> bool:
    """True nur auf dev (fail-closed für Prod): Prod-DB nie beim Neustart anfassen."""
    basis = env.get("APP_BASE_URL", "").strip()
    host = (urllib.parse.urlparse(basis).hostname or "").lower() if basis else ""
    if host in {"ratslotse.de", "www.ratslotse.de"}:
        return False
    if host == "dev.ratslotse.de" or host.startswith("dev."):
        return True
    flags = {t.strip() for t in env.get("FEATURE_FLAGS", "").split(",") if t.strip()}
    return "*" in flags


def _council_db(env: dict[str, str]) -> Path:
    roh = env.get("COUNCIL_DB", "").strip()
    if not roh:
        return ROOT / "data" / "council.sqlite"
    pfad = Path(roh).expanduser()
    return pfad if pfad.is_absolute() else ROOT / pfad


def themenakten_nachziehen_dev() -> bool:
    """Kuratierte Themenakten auf dev vor dem Dienst-Neustart neu aufbauen.

    Greift ausschließlich auf dev (``_ist_dev_umgebung``) und nie auf Prod.
    Behebt den Zeitraum vor dem Release auf ``main``, in dem
    ``ops-dev-mirror.yml`` noch ``scripts/dev_mirror.py`` aus ``main`` nutzt.
    Fehler bleiben ausdrücklich nicht-fatal, damit der Neustart nie ausfällt.
    """
    env = _env_lesen(ROOT / ".env")
    if not _ist_dev_umgebung(env):
        return False
    db = _council_db(env)
    if not db.is_file() or db.stat().st_size == 0:
        return False
    venv_python = ROOT / ".venv" / "bin" / "python"
    skript = ROOT / "scripts" / "build_matters.py"
    if not venv_python.exists() or not skript.is_file():
        print(
            f"WARNUNG: Themenakten vor dem Neustart übersprungen "
            f"(fehlend: {venv_python} oder {skript})."
        )
        return False
    try:
        lauf = subprocess.run(
            [str(venv_python), str(skript), "--nur-themenakten", "--db", str(db)],
            capture_output=True,
            text=True,
            timeout=THEMENAKTEN_TIMEOUT_S,
            check=False,
        )
    except subprocess.TimeoutExpired:
        print(
            f"WARNUNG: Themenakten-Aufbau vor dem Neustart nach "
            f"{THEMENAKTEN_TIMEOUT_S} s abgebrochen; fahre mit Neustart fort."
        )
        return False
    except OSError as exc:
        print(f"WARNUNG: Themenakten-Aufbau vor dem Neustart fehlgeschlagen: {exc}")
        return False
    if lauf.returncode != 0:
        detail = (lauf.stderr or lauf.stdout or "").strip()
        print(
            f"WARNUNG: Themenakten vor dem Neustart nicht aktualisiert "
            f"(Rückgabe {lauf.returncode}): {detail}"
        )
        return False
    ausgabe = lauf.stdout.strip()
    print(f"Themenakten vor dem Neustart nachgezogen: {ausgabe or 'ok'}")
    return True


def neustart() -> int:
    """Die aktive Farbe neu starten, z. B. nach dem Tausch einer Datenbank
    (ops-dev-mirror.yml). Mit Ausfall wie früher. Ohne Build gibt es für die
    andere Farbe nichts zu starten.

    Auf dev zieht der Neustart vorab die kuratierten Themenakten nach
    (``scripts/build_matters.py --nur-themenakten``), auf Prod bleibt die
    Datenbank unberührt.
    """
    f = farbe(aktive_farbe())
    themenakten_nachziehen_dev()
    dienste("restart", f)
    if not warte_auf(WEICHE_API + "/api/health", API_START_S, f.einheiten[0]):
        for e in f.einheiten:
            zeige_status(e)
        print(f"FEHLER: {f.name} antwortet nach dem Neustart nicht.")
        return 1
    print(f"{f.name} neu gestartet, antwortet.")
    return 0


def status() -> int:
    aktiv = aktive_farbe()
    print(f"Weiche: {aktiv}")
    for name in FARBEN:
        f = farbe(name)
        zeile = [f"{name:6}" + (" (aktiv)" if name == aktiv else "        ")]
        for e in f.einheiten:
            zeile.append(f"{e}: {zustand(e)[0]}")
        zeile.append(f"api :{f.api_port} → {abruf(f.api + '/api/health', 3)[0] or '—'}")
        zeile.append(f"web :{f.web_port} → {abruf(f.web + '/', 10)[0] or '—'}")
        print("  ".join(zeile))
    status_api, kopf, _ = abruf(WEICHE_API + "/api/health", 3)
    print(f"Weiche :8000 → {status_api or '—'} ({kopf.get('x-ratslotse-farbe', '?')}), "
          f":3000 → {abruf(WEICHE_WEB + '/', 10)[0] or '—'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    # Zeile für Zeile ausgeben: Im Actions-Log liefen die eigenen Meldungen
    # sonst gepuffert erst am Ende ein, hinter der Ausgabe der Rauchprobe
    # (07.12.2026). Dann sieht man nicht, an welchem Schritt ein Lauf hängt.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(line_buffering=True)
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = p.add_subparsers(dest="befehl", required=True)
    d = sub.add_parser("deploy", help="neue Farbe starten, prüfen, umschalten, alte stoppen")
    d.add_argument("--build", type=Path,
                   help="fertiger Next-Build (wird zum Verzeichnis der neuen Farbe verschoben)")
    d.add_argument("--auslauf", type=float, default=AUSLAUF_S,
                   help=f"Sekunden Auslaufzeit der alten Farbe nach dem Umschalten (Vorgabe {AUSLAUF_S})")
    sub.add_parser("neustart", help="aktive Farbe neu starten")
    sub.add_parser("status", help="Weiche und beide Farben anzeigen")
    sub.add_parser("einheiten", help="aktive Units und Build-Verzeichnis als Shell-Zuweisungen")
    st = sub.add_parser("statisch", help="statische Dateien der Builds für nginx ablegen")
    st.add_argument("--build", type=Path, action="append", required=True,
                    help="Build-Verzeichnis (mehrfach: neuer und laufender Build)")
    args = p.parse_args(argv)
    try:
        if args.befehl == "deploy":
            build = args.build if args.build is None or args.build.is_absolute() else ROOT / args.build
            return deploy(build, auslauf_s=args.auslauf)
        if args.befehl == "neustart":
            return neustart()
        if args.befehl == "statisch":
            statisch_sicher([b if b.is_absolute() else ROOT / b for b in args.build])
            return 0
        if args.befehl == "einheiten":
            for k, v in einheiten().items():
                print(f"{k}={v}")
            return 0
        return status()
    except Abbruch as e:
        print(f"FEHLER: {e}")
        return 1
    except subprocess.CalledProcessError as e:
        print(f"FEHLER: {' '.join(map(str, e.cmd))} scheiterte (Rückgabe {e.returncode}).")
        return 1


if __name__ == "__main__":
    sys.exit(main())
