#!/usr/bin/env python3
"""Tägliche Sicherung — sieben Tages- und vier Wochenstände je Datenbank
(der Städte-Speicher nur zwei Tagesstände, s. ``ROTATION_JE_STAMM``),
geprüft abgelegt, optional clientseitig verschlüsselt per ``restic`` (oder per
``rsync``) off-site gespiegelt.

Gesichert wird ALLES, was der Server nicht aus dem Repo wiederherstellen kann:

* **jede** Datenbank unter ``data/`` — nicht mehr eine feste Liste. Die zählte
  ``ratslotse.sqlite`` und ``council.sqlite`` auf; eine dritte Datenbank wäre still
  übersprungen worden, ohne dass jemand es gemerkt hätte.
* die **gerenderten Planzeichnungen** (``data/plaene/``). Sie ließen sich aus
  den PDFs neu erzeugen, aber das ist ein Stapellauf über 600 Anlagen.
* die **.env** mit den Geheimnissen (abschaltbar über ``BACKUP_ENV=0``). Ohne
  sie ist nach einem Serververlust jede Sitzung ungültig und jeder Schlüssel
  neu zu beschaffen. Die Kopie bekommt 0600 und liegt unter ``data/backups/``;
  mit ``restic`` landet sie clientseitig verschlüsselt im Off-Site-Repository.
* die **Sperrliste** (``RATSLOTSE_PERSON_LOCKS``, liegt außerhalb der App):
  Ohne sie wären nach einem Serververlust gesperrte Personen wieder sichtbar.
* die **crontab** — sie steht nur auf dem Server, nicht im Repo.
* **einzelne Dateien und Ordner**, die keine Datenbank sind und sich nicht
  oder nur mühsam neu erzeugen lassen: die Verläufe der Wahlabende, die
  Sitzungs-Transkripte, der Straßen-Snapshot, die Gold-Läufe
  (``EINZELDATEIEN``, ``GESPIEGELTE_ORDNER``).

**Was bewusst NICHT mitkommt** (Bestandsaufnahme 23.11.2026): Handkopien wie
``council.vor-pymupdf-2026-10-18.sqlite`` — eine Datenbank mit Punkt im
Stamm ist eine Sicherheitskopie von Hand, keine, die die App benutzt. Bis
dahin lief sie als eigene Datenbank durch die Rotation: elf Stände zu 800 MB,
8,8 GB lokal und noch einmal auf der Storage Box. Außerdem die Rohernte der
fremden Städte (``cities-raw``, ``cities-files``): öffentliche Dokumente, die
sich aus deren RIS neu holen lassen.

Cron (als Nutzer tim auf dem App-Server):
  0 3 * * * /home/<user>/app/.venv/bin/python /home/<user>/app/scripts/backup_db.py

Off-Site-Backup mit restic (empfohlen, .env):
  BACKUP_RESTIC_REPO=sftp:storagebox:restic
  BACKUP_RESTIC_PASSWORD_FILE=~/.config/ratslotse/restic-password

Off-Site-Mirror per rsync (älterer Weg, .env):
  BACKUP_RSYNC_TARGET=user@host:pfad/   # z. B. die Edge-VM — bei Serververlust
  BACKUP_RSYNC_SSH_PORT=22              # bleibt der ganze Bestand erhalten
"""
from __future__ import annotations

import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")  # BACKUP_RSYNC_*, RESEND_API_KEY/ALERT_EMAIL (Alerts)

from kern import person_lock  # noqa: E402
from kern.maintenance import BYPASS_ENV, MARKER_NAME  # noqa: E402

DATA = ROOT / "data"
BACKUP_DIR = DATA / "backups"

#: Tagesstände: die jüngsten sieben Sicherungen bleiben in jedem Fall.
TAEGLICH = 7
#: Wochenstände: aus jeder der vier Kalenderwochen VOR dem Tagesfenster bleibt
#: zusätzlich die jüngste Sicherung. Sieben Tage feinkörnig für „gestern war es
#: noch gut", vier Wochenmarken für alles, was erst später auffällt; vorher
#: endete der Bestand nach sieben Tagen, und ein Schaden, den niemand in einer
#: Woche bemerkte, war endgültig.
#:
#: **Warum vier und nicht drei.** „7 Tage + 3 Wochen = 1 Monat" stimmt nur,
#: wenn das Tagesfenster genau auf einer Kalenderwoche liegt. Tut es das nicht,
#: reicht es in die Vorwoche hinein, und deren Marke fällt weg — der Bestand
#: endete dann schon nach 22 Tagen. Mit vier Marken sind es verlässlich 29 bis
#: 35 Tage, also wirklich ein Monat. Kosten: eine Kopie je Datenbank mehr.
WOECHENTLICH = 4

#: Eigene, kürzere Rotation je Datenbank: Stamm → (Tagesstände, Wochenstände).
#:
#: **``cities``: zwei Tagesstände, keine Wochenmarken (10/2026).** Der
#: Städte-Speicher ist 2,4 GB groß; mit 7 + 4 Ständen lagen rund 27 GB in
#: ``data/backups/`` — auf einer Platte, die am 05.10.2026 voll lief. Sein
#: Inhalt sind öffentliche Ratsdokumente fremder Städte, die sich aus deren
#: RIS neu holen lassen, dazu Urteile, die Geld kosten (Größenordnung zehn
#: Dollar, s. ``check_cities.py``), aber kein einziger Datensatz, den es nur
#: hier gibt. Zwei Stände reichen deshalb für den Fall, gegen den ein Backup
#: dieser Datei schützt: Ein Lauf hat sie gestern zerschrieben, also zurück
#: auf vorgestern. Wochenmarken schützten vor einem Schaden, der wochenlang
#: unbemerkt bleibt — der zeigt sich bei diesem Speicher im Wochenlauf
#: (``pruefung.pruefe``, Kennzahl ``implausibel``) und nicht erst nach einem Monat.
ROTATION_JE_STAMM: dict[str, tuple[int, int]] = {
    "cities": (2, 0),
}

#: Ein Sicherungsname ist ``<stamm>_JJJJ-MM-TT.sqlite`` (oder ``.sqlite.zst``) — sonst nichts.
_DATIERT = re.compile(r"^(?P<datum>\d{4}-\d{2}-\d{2})$")
_BACKUP_SUFFIXES = (".sqlite.zst", ".sqlite")
#: Ältere lokale Stände ab dieser Größe werden mit ``zstd`` gepackt.
COMPRESS_MIN_BYTES = 1_000_000


def sicherungsdatum(pfad: Path, stamm: str) -> date | None:
    """Das Datum aus dem Dateinamen, oder ``None`` für alles andere.

    Das ``None`` ist die eigentliche Aussage: Handkopien wie
    ``council_pre_location_backfill_2026-08-26.sqlite`` tragen hinter dem Stamm
    kein reines Datum und fallen damit **aus der Rotation heraus** — sie bleiben
    liegen, bis jemand sie löscht.

    Vorher gab es diese Unterscheidung nicht: Gelöscht wurde ``sorted(...)[:-7]``,
    und weil ``council_pre_...`` alphabetisch **hinter** ``council_2026-...``
    steht, warfen zwei Handkopien vom August die beiden ältesten Tagesstände
    hinaus. Auf Prod lagen deshalb am 03.09.2026 nur fünf Tagesstände von
    ``council``, aber sieben von ``nwz``.
    """
    praefix = f"{stamm}_"
    if not pfad.name.startswith(praefix):
        return None
    suffix = next((s for s in _BACKUP_SUFFIXES if pfad.name.endswith(s)), None)
    if suffix is None:
        return None
    treffer = _DATIERT.match(pfad.name[len(praefix):-len(suffix)])
    if not treffer:
        return None
    try:
        return date.fromisoformat(treffer.group("datum"))
    except ValueError:                      # 2026-13-45 o. Ä. — kein Datum
        return None


def _datierte_pfade(stamm: str) -> list[Path]:
    """Alle lokalen Backup-Kandidaten (``.sqlite`` und ``.sqlite.zst``) eines Stamms."""
    return [
        *BACKUP_DIR.glob(f"{stamm}_*.sqlite"),
        *BACKUP_DIR.glob(f"{stamm}_*.sqlite.zst"),
    ]


def rotation(pfade, stamm: str, taeglich: int = TAEGLICH,
             woechentlich: int = WOECHENTLICH) -> tuple[list[Path], list[Path]]:
    """Teilt die datierten Sicherungen in (behalten, löschen).

    Zwei Stufen, die zweite greift erst hinter der ersten:

    1. die jüngsten ``taeglich`` Sicherungen — unabhängig davon, welche
       Kalendertage sie tragen. Fällt der Cron zwei Tage aus, deckt die Stufe
       eben neun Tage ab statt sieben; ein Ausfall soll den Bestand nicht
       zusätzlich verkürzen.
    2. aus jeder Kalenderwoche (ISO) **vor** dem Tagesfenster die jüngste
       Sicherung, davon die jüngsten ``woechentlich``.

    Der Zusatz „vor dem Tagesfenster" ist der Punkt, an dem die naive Fassung
    scheitert: Reicht das Fenster in die Vorwoche hinein, läge deren jüngste
    Sicherung einen Tag neben einem Tagesstand — eine Wochenmarke, die keinen
    Abstand gewinnt. Gezählt werden deshalb nur Wochen, die das Fenster gar
    nicht mehr berührt.

    Liegen für dasselbe Datum sowohl ``.sqlite`` als auch ``.sqlite.zst`` vor,
    gewinnt ``.sqlite`` und die doppelte ``.sqlite.zst`` landet in ``löschen``.
    Alles ohne Datum im Namen taucht in keiner der beiden Listen auf.
    """
    datiert = [(d, p) for p in pfade if (d := sicherungsdatum(p, stamm))]
    by_date: dict[date, Path] = {}
    for d, p in sorted(
        datiert,
        key=lambda paar: (paar[0], paar[1].name.endswith(".sqlite"), paar[1].name),
        reverse=True,
    ):
        by_date.setdefault(d, p)
    eindeutig = sorted(by_date.items(), key=lambda paar: (paar[0], paar[1].name), reverse=True)

    tagesstaende = eindeutig[:taeglich]
    behalten = [p for _, p in tagesstaende]
    grenze = min(d for d, _ in tagesstaende).isocalendar()[:2] if tagesstaende else None

    je_woche: dict[tuple[int, int], Path] = {}
    for d, p in eindeutig[taeglich:]:       # absteigend, also gewinnt die jüngste
        woche = d.isocalendar()[:2]
        if grenze is not None and woche >= grenze:
            continue                        # dieselbe Woche wie ein Tagesstand
        je_woche.setdefault(woche, p)
    behalten += list(je_woche.values())[:woechentlich]

    bleibt = set(behalten)
    return behalten, [p for _, p in datiert if p not in bleibt]


def _komprimieren(pfad: Path) -> Path:
    """Älteren lokalen Stand atomar mit ``zstd`` packen und prüfen.

    Auf Fehler, fehlendes ``zstd``, ``BACKUP_COMPRESS=0`` oder kleine Dateien
    bleibt das Original unangetastet.
    """
    if os.environ.get("BACKUP_COMPRESS", "1") == "0":
        return pfad
    if pfad.name.endswith(".zst") or not pfad.is_file():
        return pfad
    if pfad.stat().st_size < COMPRESS_MIN_BYTES:
        return pfad
    zstd = shutil.which("zstd")
    if not zstd:
        return pfad
    dst = pfad.with_name(pfad.name + ".zst")
    tmp = pfad.with_name(f".{dst.name}.tmp")
    tmp.unlink(missing_ok=True)
    try:
        subprocess.run(
            [zstd, "-T2", "-3", "-q", "-f", "-o", str(tmp), str(pfad)],
            check=True,
            timeout=600,
        )
        subprocess.run([zstd, "-t", "-q", str(tmp)], check=True, timeout=300)
        os.replace(tmp, dst)
        pfad.unlink()
        for suffix in ("-wal", "-shm", "-journal"):
            pfad.with_name(pfad.name + suffix).unlink(missing_ok=True)
        return dst
    except (OSError, subprocess.SubprocessError) as exc:
        tmp.unlink(missing_ok=True)
        print(f"!  Kompression übersprungen ({pfad.name}): {exc}", file=sys.stderr)
        return pfad


class SicherungKaputt(RuntimeError):
    """Die frische Kopie besteht ``PRAGMA integrity_check`` nicht."""


#: Ab dieser Größe prüft ``quick_check`` statt ``integrity_check``. Der
#: Unterschied: ``quick_check`` gleicht Indizes nicht gegen ihre Tabellen ab
#: und ist dadurch um ein Vielfaches schneller — Seitenstruktur, Freiliste und
#: eine abgeschnittene Datei (der Fall „Platte voll") findet er genauso. Das
#: zählt, weil der Deploy dieses Skript VOR jedem Prod-Deploy laufen lässt
#: (``verify_predeploy_backup.py``) und auf den 2,4 GB des Städte-Speichers
#: wartet.
VOLLPRUEFUNG_BIS_BYTES = 500_000_000


def _pruefen(pfad: Path) -> None:
    """Die Kopie öffnen und prüfen — wirft, wenn sie nicht taugt."""
    pragma = ("integrity_check" if pfad.stat().st_size <= VOLLPRUEFUNG_BIS_BYTES
              else "quick_check")
    conn = sqlite3.connect(pfad)
    try:
        befund = [r[0] for r in conn.execute(f"PRAGMA {pragma}")]
    finally:
        conn.close()
    if befund != ["ok"]:
        raise SicherungKaputt(f"{pfad.name}: {pragma} → {'; '.join(befund[:5])}")


def backup_db(src: Path) -> int:
    """Eine Datenbank sichern: erst in eine Zwischendatei, dann prüfen, dann
    unter dem datierten Namen ablegen.

    **Warum nicht direkt in die Zieldatei.** Bis 10/2026 schrieb die
    Backup-API gleich in ``<stamm>_<datum>.sqlite``. Lief dabei die Platte voll
    (am 05.10.2026 passiert), blieb eine halbe Datei unter einem gültigen
    Sicherungsnamen liegen — und die Rotation zählte sie als Stand und warf
    dafür einen guten hinaus. Jetzt trägt nur eine geprüfte Kopie den Namen:
    Die Zwischendatei beginnt mit einem Punkt (die Rotation sieht sie nicht),
    ``integrity_check`` (bei großen Dateien ``quick_check``) muss „ok" sagen,
    und erst ``os.replace`` macht sie zum Stand. Scheitert ein Schritt, verschwindet die Zwischendatei, und der Lauf
    wirft (→ Alarm), statt einen Stand vorzutäuschen.
    """
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    date_str = datetime.now().strftime("%Y-%m-%d")
    dst = BACKUP_DIR / f"{src.stem}_{date_str}.sqlite"
    tmp = BACKUP_DIR / f".{dst.name}.tmp"
    tmp.unlink(missing_ok=True)             # Rest eines abgebrochenen Laufs

    try:
        src_conn = sqlite3.connect(src)
        dst_conn = sqlite3.connect(tmp)
        try:
            with dst_conn:
                src_conn.backup(dst_conn)
            # Die Kopie übernimmt den WAL-Modus der Quelle. Jedes spätere Öffnen
            # (Prüfung, Deploy-Vergleich) legte dann -wal/-shm daneben, die die
            # Rotation nie mitlöschte — am 23.11.2026 lagen 218 davon herum.
            dst_conn.execute("PRAGMA journal_mode = DELETE")
        finally:
            src_conn.close()
            dst_conn.close()
        _pruefen(tmp)
        os.replace(tmp, dst)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise

    taeglich, woechentlich = ROTATION_JE_STAMM.get(src.stem, (TAEGLICH, WOECHENTLICH))
    behalten, veraltet = rotation(_datierte_pfade(src.stem), src.stem,
                                  taeglich=taeglich, woechentlich=woechentlich)
    for alt in veraltet:
        alt.unlink()
        for suffix in ("-wal", "-shm", "-journal"):
            alt.with_name(alt.name + suffix).unlink(missing_ok=True)
    # Den jüngsten Stand (behalten[0]) unkomprimiert lassen, damit aktuell/
    # per Hardlink auf ihm liegt und restic Blöcke dedupliziert.
    for aelter in behalten[1:]:
        _komprimieren(aelter)

    print(f"✓  {src.name} → {dst.name} ({len(behalten)} Stände im Bestand)")
    return len(behalten)


RESTIC_TAG = "ratslotse"
RESTIC_AUFBEWAHRUNG = ("--keep-daily", "7", "--keep-weekly", "4", "--keep-monthly", "12")
RESTIC_PRUEF_ANTEIL = "5%"


def _restic_bin() -> str:
    """Pfad zur restic-Binary (``~/.local/bin/restic`` fehlt dem Cron-PATH)."""
    konfiguriert = os.environ.get("BACKUP_RESTIC_BIN")
    if konfiguriert:
        return konfiguriert
    im_pfad = shutil.which("restic")
    if im_pfad:
        return im_pfad
    lokal = Path.home() / ".local" / "bin" / "restic"
    if lokal.is_file():
        return str(lokal)
    return "restic"


def _aktuelle_datenbanken_verlinken() -> Path | None:
    """Jüngsten geprüften Stand je Datenbank als ``aktuell/<stamm>.sqlite`` verlinken.

    Für ``restic`` zählt ein fester Dateiname pro Datenbank, damit das Backup
    Blöcke über Tage hinweg dedupliziert und beim Wiederherstellen immer
    derselbe Pfad bereitsteht — während die lokale Rotation datierte Dateien
    behält.
    """
    stand = BACKUP_DIR / "aktuell"
    stand.mkdir(parents=True, exist_ok=True)
    staemme = {
        p.stem
        for p in DATA.glob("*.sqlite")
        if "." not in p.stem
    }
    for alt in stand.glob("*.sqlite"):
        if alt.stem not in staemme:
            alt.unlink()
    verlinkt = 0
    for stamm in sorted(staemme):
        datiert = [
            (d, p.name, p)
            for p in BACKUP_DIR.glob(f"{stamm}_*.sqlite")
            if (d := sicherungsdatum(p, stamm))
        ]
        ziel = stand / f"{stamm}.sqlite"
        if not datiert:
            ziel.unlink(missing_ok=True)
            continue
        datiert.sort(key=lambda eintrag: (eintrag[0], eintrag[1]))
        quelle = datiert[-1][2]
        ziel.unlink(missing_ok=True)
        try:
            os.link(quelle, ziel)
        except OSError:
            shutil.copy2(quelle, ziel)
        verlinkt += 1
    return stand if verlinkt else None


def _restic_quellen() -> list[Path]:
    """Bestehende Backup-Quellen in fester Reihenfolge einsammeln."""
    quellen: list[Path] = []
    stand = _aktuelle_datenbanken_verlinken()
    if stand is not None:
        quellen.append(stand)
    if os.environ.get("BACKUP_ENV", "1") != "0":
        env_kopie = BACKUP_DIR / "env.backup"
        if env_kopie.is_file():
            quellen.append(env_kopie)
    for name in ("crontab.backup", PERSON_LOCKS_COPY):
        if (BACKUP_DIR / name).is_file():
            quellen.append(BACKUP_DIR / name)
    einzeln = BACKUP_DIR / "einzeldateien"
    if einzeln.is_dir():
        quellen.append(einzeln)
    for ordner in GESPIEGELTE_ORDNER:
        pfad = BACKUP_DIR / ordner
        if pfad.is_dir():
            quellen.append(pfad)
    if not quellen:
        raise RuntimeError("keine Backup-Quellen für restic gefunden")
    return quellen


def restic_sync(*, prueftag: bool | None = None) -> str | None:
    """Verschlüsseltes Off-Site-Backup per ``restic`` nach ``BACKUP_RESTIC_REPO``."""
    repo = os.environ.get("BACKUP_RESTIC_REPO")
    if not repo:
        return None
    pw_file = os.environ.get("BACKUP_RESTIC_PASSWORD_FILE")
    if not pw_file:
        raise RuntimeError("BACKUP_RESTIC_PASSWORD_FILE fehlt für restic")
    pw_path = Path(pw_file).expanduser()
    if not pw_path.is_file():
        raise RuntimeError(f"BACKUP_RESTIC_PASSWORD_FILE nicht gefunden: {pw_path}")

    host = os.environ.get("BACKUP_RESTIC_HOST") or socket.gethostname()
    quellen = _restic_quellen()

    env = os.environ.copy()
    env["RESTIC_REPOSITORY"] = repo
    env["RESTIC_PASSWORD_FILE"] = str(pw_path)
    env.setdefault("RESTIC_CACHE_DIR", str(Path.home() / ".cache" / "restic"))

    basis = [_restic_bin()]
    if repo.startswith("sftp:"):
        basis.extend([
            "-o", "sftp.args=-o BatchMode=yes -o ConnectTimeout=15",
            "-o", "sftp.connections=4",
        ])

    subprocess.run(
        [
            *basis, "backup", "--quiet",
            "--host", host, "--tag", RESTIC_TAG,
            "--group-by", "host,tags", "--exclude-caches",
            *(str(p) for p in quellen),
        ],
        env=env,
        check=True,
        timeout=60 * 60,
    )
    subprocess.run(
        [
            *basis, "forget", "--quiet",
            "--host", host, "--tag", RESTIC_TAG,
            "--group-by", "host,tags",
            *RESTIC_AUFBEWAHRUNG, "--prune",
        ],
        env=env,
        check=True,
        timeout=30 * 60,
    )
    ist_sonntag = (date.today().isoweekday() == 7) if prueftag is None else prueftag
    if ist_sonntag:
        subprocess.run(
            [*basis, "check", "--quiet", f"--read-data-subset={RESTIC_PRUEF_ANTEIL}"],
            env=env,
            check=True,
            timeout=30 * 60,
        )
    print(f"✓  Off-Site-Backup (restic) → {repo}")
    return repo


def offsite_sync() -> None:
    """Off-Site-Sicherung anstoßen: bevorzugt per ``restic``, optional rsync.

    Ist ``BACKUP_RESTIC_REPO`` gesetzt, überträgt ``restic_sync()`` den
    aktuellen Bestand clientseitig verschlüsselt ins restic-Repository (mit
    eigener Aufbewahrung 7 täglich / 4 wöchentlich / 12 monatlich statt einem
    bloßen Spiegel).

    Ist ``BACKUP_RSYNC_TARGET`` gesetzt, spiegelt ``rsync -az --fuzzy
    --delete-after`` das Backup-Verzeichnis zusätzlich oder als älterer Weg.
    BatchMode verhindert Passwort-Prompts im Cron; ein Fehler wirft und landet
    damit im ``run_guarded``-Alarm.
    """
    if os.environ.get("BACKUP_RESTIC_REPO"):
        restic_sync()
    target = os.environ.get("BACKUP_RSYNC_TARGET")
    if not target:
        return
    port = os.environ.get("BACKUP_RSYNC_SSH_PORT", "22")
    subprocess.run(
        [
            "rsync", "-az", "--fuzzy", "--delete-after", "--exclude", ".*.tmp",
            "-e", f"ssh -p {port} -o BatchMode=yes -o ConnectTimeout=15",
            f"{BACKUP_DIR}/", target,
        ],
        check=True,
        timeout=30 * 60,
    )
    print(f"✓  Off-Site-Mirror → {target}")


def backup_env() -> bool:
    """Die .env mitsichern (Standard an, ``BACKUP_ENV=0`` schaltet ab).

    Sie steht in keinem Repo und lässt sich nach einem Serververlust nicht
    rekonstruieren: WEB_JWT_SECRET neu zu setzen macht jede Sitzung ungültig,
    die API-Schlüssel wären einzeln neu zu beschaffen. Kopie mit 0600.
    """
    if os.environ.get("BACKUP_ENV", "1") == "0":
        return False
    source = ROOT / ".env"
    if not source.is_file():
        return False
    ziel = BACKUP_DIR / "env.backup"
    ziel.write_bytes(source.read_bytes())
    ziel.chmod(0o600)
    print(f"✓  .env → {ziel.name}")
    return True


PERSON_LOCKS_COPY = "person-locks.backup"


def backup_person_locks() -> bool:
    """Copy the list of locked people (``kern/person_lock.py``), 0600. An
    unreadable list raises: the services would not start with it either."""
    source = person_lock.list_path()
    if source is None:
        return False
    target = BACKUP_DIR / PERSON_LOCKS_COPY
    target.touch(mode=0o600, exist_ok=True)
    target.chmod(0o600)
    target.write_bytes(source.read_bytes())
    print(f"✓  Sperrliste → {target.name}")
    return True


#: Ordner unter ``data/``, die nicht in einer Datenbank stehen und trotzdem in
#: den Off-Site-Spiegel gehören — Name → wofür.
#:
#: ``archiv`` ist der wichtigere der beiden: Die gerenderten Planzeichnungen
#: ließen sich aus den PDFs neu erzeugen, das Statistik-Archiv nicht. Es
#: enthält Ausgaben, die es nirgends mehr gibt (die Stadt führt kein
#: Jahrbuch-Archiv, das Internet Archive hat keine Schnappschüsse); ein Archiv,
#: das nur auf einer Festplatte liegt, ist eine Kopie und kein Archiv.
GESPIEGELTE_ORDNER: dict[str, str] = {
    "plaene": "Planzeichnungen",
    "archiv": "Statistik-Archiv",
    # Transkripte der Sitzungs-Mitschnitte: Der Livestream ist danach weg.
    "transkripte": "Sitzungs-Transkripte",
    # Ergebnisse der Gold-Läufe — die Vergleichsbasis jeder Messung.
    "eval_gold": "Gold-Läufe",
}

#: Einzelne Dateien direkt unter ``data/`` (Muster), die keine Datenbank sind
#: und trotzdem nicht verloren gehen dürfen. Eine Liste und kein „alle .json“:
#: Dort liegen auch Fortschrittsmarken und Abzüge, die nichts in einem Backup
#: zu suchen haben.
EINZELDATEIEN = (
    # Der Verlauf eines Wahlabends (Stand je Abruf) — nachträglich lässt er
    # sich nirgends mehr abrufen.
    "wahlabend-verlauf-*.json",
    # Straßenbestand aus dem GIS der Stadt, das nur über den Heim-Proxy
    # antwortet (kern/proxy.py).
    "strassen-snapshot.json",
    # Was der Wahltermin-Abgleich schon gesehen und gemeldet hat.
    "wahltermine-*.json",
)

#: So holt das Backup die crontab. Ein Feld statt eines festen Aufrufs, damit
#: die Tests nicht die crontab des Rechners lesen, auf dem sie laufen.
CRONTAB_BEFEHL = ["crontab", "-l"]


def dateien_spiegeln() -> dict[str, int]:
    """Erzeugte Dateien, die nicht in der Datenbank stehen, in den
    Off-Site-Spiegel legen: die gerenderten Planzeichnungen und das
    Statistik-Archiv.

    Bewusst NICHT täglich neu kopiert, sondern gespiegelt: Es sind hunderte
    unveränderlicher Dateien, und rsync überträgt nur, was neu ist. Der Preis
    ist eine zweite lokale Kopie (Stand 08/2026 rund 70 MB fürs Archiv) — die
    Alternative wäre ein zweites rsync-Ziel und damit eine zweite Stelle, an
    der sich eine Fehlkonfiguration verstecken kann.
    """
    aus: dict[str, int] = {}
    for ordner, label in GESPIEGELTE_ORDNER.items():
        source = DATA / ordner
        if not source.is_dir():
            aus[label] = 0
            continue
        ziel = BACKUP_DIR / ordner
        ziel.mkdir(parents=True, exist_ok=True)
        subprocess.run(["rsync", "-a", "--delete", f"{source}/", f"{ziel}/"],
                       check=True, timeout=30 * 60)
        n = sum(1 for p in ziel.rglob("*") if p.is_file())
        aus[label] = n
        print(f"✓  {label} gespiegelt ({n} Dateien)")
    return aus


def einzeldateien_sichern() -> int:
    """Die Dateien aus ``EINZELDATEIEN`` nach ``backups/einzeldateien``
    spiegeln (der Off-Site-Lauf nimmt sie von dort mit). Was es unter
    ``data/`` nicht mehr gibt, verschwindet auch dort."""
    ziel = BACKUP_DIR / "einzeldateien"
    ziel.mkdir(parents=True, exist_ok=True)
    gefunden = {p.name: p for muster in EINZELDATEIEN for p in DATA.glob(muster) if p.is_file()}
    for name, quelle in gefunden.items():
        shutil.copy2(quelle, ziel / name)
    for alt in ziel.iterdir():
        if alt.is_file() and alt.name not in gefunden:
            alt.unlink()
    if gefunden:
        print(f"✓  Einzeldateien gesichert ({len(gefunden)})")
    return len(gefunden)


def crontab_sichern() -> bool:
    """Die crontab des Nutzers nach ``backups/crontab.backup`` (0600). Sie
    steht nur auf dem Server; nach einem Serververlust wäre sonst jeder
    Zeitplan aus Skript-Köpfen und ``kern/jobs.py`` zusammenzusuchen."""
    try:
        lauf = subprocess.run(CRONTAB_BEFEHL, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return False
    if lauf.returncode != 0 or not lauf.stdout.strip():
        return False
    ziel = BACKUP_DIR / "crontab.backup"
    ziel.write_text(lauf.stdout)
    ziel.chmod(0o600)
    print("✓  crontab → crontab.backup")
    return True


def verwaiste_begleitdateien_entfernen() -> int:
    """``-wal``/``-shm``/``-journal`` neben Sicherungen, die es nicht mehr gibt."""
    weg = 0
    for begleit in BACKUP_DIR.glob("*.sqlite-*"):
        basis = begleit.with_name(begleit.name.rsplit("-", 1)[0])
        if begleit.name.rsplit("-", 1)[1] in ("wal", "shm", "journal") and not basis.exists():
            begleit.unlink()
            weg += 1
    return weg


def backup_databases() -> dict[str, int | float]:
    """Back up every top-level SQLite database and return its core metrics.

    Keeping this unit separate lets callers back up the databases without file
    mirrors, off-site transfer or ``run_guarded``. Release snapshots use the
    stricter quiesced cutover helper in ``prepare_release_databases.py``.
    """
    marker = DATA / MARKER_NAME
    if marker.exists() and os.environ.get(BYPASS_ENV) != "1":
        raise RuntimeError(
            f"Release-Wartung aktiv ({marker}); reguläres Backup ausgesetzt"
        )

    gesichert, bytes_total, staende = 0, 0, 0
    handkopien: list[str] = []
    # ALLE Datenbanken statt einer festen Liste: Eine neu hinzugekommene wäre
    # sonst still durchgerutscht. `data/backups/` bleibt außen vor (dort liegen
    # die Kopien selbst), `-wal`/`-shm` sind keine .sqlite-Dateien.
    for db_path in sorted(DATA.glob("*.sqlite")):
        if "." in db_path.stem:
            # Handkopie („council.vor-pymupdf-2026-10-18.sqlite“): keine
            # Datenbank der App, sondern selbst schon eine Sicherung.
            handkopien.append(db_path.name)
            continue
        staende += backup_db(db_path)
        gesichert += 1
        bytes_total += db_path.stat().st_size
    if not gesichert:
        raise RuntimeError("keine Datenbank gefunden — es wurde nichts gesichert")
    if handkopien:
        print(f"·  Handkopien nicht gesichert: {', '.join(handkopien)}")
    verwaiste_begleitdateien_entfernen()
    return {
        "Datenbanken gesichert": gesichert,
        "Größe (MB)": round(bytes_total / 1_000_000, 1),
        "Stände im Bestand": staende,
        "Handkopien übersprungen": len(handkopien),
    }


def main() -> dict:
    """Gibt die Kennzahlen des Laufs für die Cron-Übersicht zurück."""
    stats = backup_databases()
    env_dabei = backup_env()
    crontab_dabei = crontab_sichern()
    locks_saved = backup_person_locks()
    einzeln = einzeldateien_sichern()
    gespiegelt = dateien_spiegeln()
    offsite_sync()
    restic_an = bool(os.environ.get("BACKUP_RESTIC_REPO"))
    rsync_an = bool(os.environ.get("BACKUP_RSYNC_TARGET"))
    if restic_an and rsync_an:
        offsite_status = "restic + rsync"
    elif restic_an:
        offsite_status = "restic"
    elif rsync_an:
        offsite_status = "ja"
    else:
        offsite_status = "nein"
    return {
        **stats,
        "Planzeichnungen": gespiegelt.get("Planzeichnungen", 0),
        "Statistik-Archiv": gespiegelt.get("Statistik-Archiv", 0),
        "Sitzungs-Transkripte": gespiegelt.get("Sitzungs-Transkripte", 0),
        "Gold-Läufe": gespiegelt.get("Gold-Läufe", 0),
        "Einzeldateien": einzeln,
        ".env gesichert": "ja" if env_dabei else "nein",
        "crontab gesichert": "ja" if crontab_dabei else "nein",
        "Sperrliste gesichert": "ja" if locks_saved else "nein",
        "Off-Site-Mirror": offsite_status,
    }


if __name__ == "__main__":
    from kern.alerts import run_guarded

    run_guarded("backup_db", main)
