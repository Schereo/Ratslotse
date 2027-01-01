#!/usr/bin/env python3
"""The person lock by hand: look, lock, delete, lift (``kern/person_lock.py``).

For former council members who object to a collected profile. Whether a request
is followed is decided by a human, case by case, before any of this runs — the
whole procedure is in ``docs/rules/objections.md``. On the server:

    P=".venv/bin/python scripts/person_lock.py"
    $P init                                  # once: an empty list (RATSLOTSE_PERSON_LOCKS)
    $P scan --name "Vorname Nachname"        # dry run, changes nothing
    $P lock "Vorname Nachname"               # provisional: hidden, still stored
    $P scan p1a2b3                           # the same dry run for an entry of the list
    $P finalize p1a2b3                       # deletes the attribution — cannot be undone
    $P lift p1a2b3                           # only from provisional
    $P status
    $P enforce                               # nightly: cleans what an import brought back

``scan`` prints names and sentences to the terminal. Do not paste them into an
issue or a pull request, and do not write them to a file in the repo.

Exit codes: 0 done, 1 nothing done (unusable input, not confirmed).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sqlite3
import sys
from collections.abc import Iterable, Iterator
from contextlib import closing
from datetime import date
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")  # RATSLOTSE_PERSON_LOCKS and the databases

from council import person_lock_apply as pla  # noqa: E402
from council.cities import default_paths  # noqa: E402
from council.cities.store import CitiesStore  # noqa: E402
from council.store import CouncilStore  # noqa: E402
from kern import person_lock  # noqa: E402
from kern.person_lock import Lock, Matcher  # noqa: E402
from kern.store import Store  # noqa: E402

COUNCIL_DB = Path(os.environ.get("COUNCIL_DB") or ROOT / "data" / "council.sqlite")
RATSLOTSE_DB = Path(os.environ.get("RATSLOTSE_DB") or ROOT / "data" / "ratslotse.sqlite")
#: Files next to the databases that may hold a name; the databases themselves
#: and everything larger are not read as text.
TEXT_FILES = (".json", ".jsonl", ".md", ".txt", ".csv", ".log")
TEXT_FILE_MAX = 200 * 1024 * 1024
KIND = {"original": "Kopie eines Dokuments der Stadt — bleibt, wird ausgeblendet",
        "derived": "Textstück/Vektor/Cache — wird neu erzeugt", "index": "Suchindex — wird bereinigt",
        "stored": "eigene Zeile — vorläufig ausgeblendet, endgültig anonymisiert"}


class NotDone(Exception):
    """The message says why nothing happened."""


# ---- the list ---------------------------------------------------------------

def _list_file() -> Path:
    path = person_lock.list_path()
    if path is None:
        raise NotDone(f"{person_lock.ENV} ist nicht gesetzt. In die .env eintragen, zum Beispiel "
                      "~/secrets/person-locks.json — außerhalb des Repos und von ~/app.")
    if ROOT in path.resolve().parents:
        raise NotDone(f"{person_lock.ENV} zeigt in das Projektverzeichnis. Die Liste gehört nach außerhalb.")
    return path


def read_list() -> list[Lock]:
    path = _list_file()
    if not path.exists():
        raise NotDone("Die Liste gibt es noch nicht — erst: person_lock.py init")
    return person_lock.parse(path.read_text("utf-8"))


def write_list(locks: Iterable[Lock]) -> None:
    """Replace the list in one step; only the service account may read it."""
    path = _list_file()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    raw = json.dumps({"version": 1, "locks": [
        {"id": x.id, "names": list(x.names), "status": x.status, "date": x.date} for x in locks]},
        ensure_ascii=False, indent=1)
    Matcher(person_lock.parse(raw))  # never write what the service cannot read
    fresh = path.with_name(path.name + ".new")
    fresh.unlink(missing_ok=True)
    fd = os.open(fresh, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(raw + "\n")
    os.replace(fresh, path)


def _find(locks: list[Lock], lock_id: str) -> Lock:
    for x in locks:
        if x.id == lock_id:
            return x
    raise NotDone(f"Keinen Eintrag {lock_id} gefunden — person_lock.py status zeigt alle.")


# ---- names ------------------------------------------------------------------

def _all_names(conn: sqlite3.Connection) -> set[str]:
    """Everybody the council data know by name."""
    out: set[str] = set()
    with pla.plain_texts(conn):
        for table, column in (("council_attendance", "name"), ("council_persons", "name"),
                              ("council_speeches", "speaker"), ("council_company_people", "name")):
            if pla._has(conn, table):  # noqa: SLF001
                out |= {r[0].strip() for r in conn.execute(f"SELECT DISTINCT {column} FROM {table}") if r[0]}
    return out


def namesakes(name: str, known: Iterable[str]) -> list[str]:
    """Other people with the same surname. With one, the bare surname must
    not trigger the lock."""
    first, last = person_lock.split_name(name)
    mine = {person_lock.fold(w) for w in re.split(r"[\s-]+", first)}
    found = set()
    for other in known:
        for part in re.split(r"\s*[;/]\s*|\s+und\s+", other):
            f, x = person_lock.split_name(part)
            if person_lock.fold(x) == person_lock.fold(last) and f and not (
                    {person_lock.fold(w).rstrip(".") for w in re.split(r"[\s-]+", f)}
                    & (mine | {m[:1] for m in mine})):
                found.add(part)
    return sorted(found)


def variants(name: str, also: Iterable[str], known: Iterable[str], *, bare: bool | None) -> list[str]:
    """What goes into the list: the full name, the variants given, and the
    bare surname where nobody else has it."""
    first, last = person_lock.split_name(name)
    if not first:
        raise NotDone("Bitte Vor- und Nachnamen angeben.")
    others = namesakes(name, known)
    if bare is None:
        bare = not others
    if bare and others:
        raise NotDone("Der Nachname allein trifft auch andere: " + ", ".join(others[:8]))
    if others:
        print("Der Nachname allein löst nicht aus, so heißen auch: " + ", ".join(others[:8]))
    return list(dict.fromkeys([f"{first} {last}", *(" ".join(a.split()) for a in also), *([last] if bare else [])]))


# ---- databases --------------------------------------------------------------

def _databases() -> Iterator[tuple[str, Path]]:
    for label, path in (("Ratsdaten", COUNCIL_DB), *_cities().items(), ("Konten", RATSLOTSE_DB)):
        if path.exists():
            yield label, path


def _cities() -> dict[str, Path]:
    """The city comparison and the working copy it is built from."""
    store, _files, raw = default_paths()
    return {"Städtevergleich": store, "Städtevergleich, Arbeitskopie": raw / "oldenburg.sqlite"}


def _read_only(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def _apply(locks: list[Lock]) -> dict[str, Any]:
    """Bring council and city data in line with the list."""
    out: dict[str, Any] = {}
    council = CouncilStore(COUNCIL_DB)
    try:
        out["Ratsdaten"] = pla.apply(council._conn, locks)  # noqa: SLF001
    finally:
        council.close()
    for label, path in _cities().items():
        if path.exists():
            cities = CitiesStore(path)
            try:
                out[label] = pla.apply(cities._conn, locks)  # noqa: SLF001
            finally:
                cities.close()
    return out


def _print_report(report: dict[str, Any]) -> None:
    for db, r in report.items():
        for part, label in (("derived", "neu zu erzeugen"), ("stored", "anonymisiert")):
            for table, n in sorted(r[part].items()):
                print(f"  {db}: {table} — {n} {label}")
        for column in r["left"]:
            print(f"  {db}: {column} — ⚠ nicht änderbar (eindeutiger Schlüssel), bitte ansehen")


def _files_with(m: Matcher) -> list[tuple[Path, int]]:
    """Text files in ``data/`` that hold the name."""
    out = []
    data = COUNCIL_DB.parent
    for p in sorted(data.rglob("*")):
        if p.suffix.lower() not in TEXT_FILES or not p.is_file() or p.stat().st_size > TEXT_FILE_MAX:
            continue
        raw = p.read_bytes()
        text = raw.decode("utf-8", "replace")
        if hits := sum(map(m.count, text.splitlines())) if p.suffix == ".jsonl" else m.count(text):
            out.append((p, hits))
    return out


def _copies(m: Matcher) -> list[tuple[Path, str]]:
    """Database copies made by hand, outside the rotation: they never expire.
    Also looks next to the app folder, where they tend to end up on the
    servers. All of them are listed, with what a look inside found."""
    live = {p.resolve() for _, p in _databases()}
    live.add((COUNCIL_DB.parent / "rerank_cache.sqlite").resolve())  # in use, holds only hashes
    rotated = re.compile(r"_\d{4}-\d{2}-\d{2}(?:_\d{4})?\.sqlite$")
    found = set()
    for folder in (COUNCIL_DB.parent, COUNCIL_DB.parent / "backups", ROOT.parent, ROOT.parent / "tmp"):
        found |= {p for p in folder.glob("*.sqlite") if p.is_file() and p.resolve() not in live}
    return [(p, _inside(p, m)) for p in sorted(found) if not rotated.search(p.name)]


def _inside(path: Path, m: Matcher) -> str:
    wal = path.with_name(path.name + "-wal")
    try:
        # "immutable" leaves no files beside the copy, but it does not read a
        # write-ahead log either; the look at the bytes below covers that.
        with closing(sqlite3.connect(f"file:{path}?immutable=1", uri=True)) as conn:
            if next(pla.scan(conn, m), None):
                return "enthält den Namen"
    except sqlite3.Error as e:
        return f"nicht prüfbar ({type(e).__name__})"
    if any(_bytes_with(p, m) for p in (path, wal) if p.is_file()):
        return "kann den Namen enthalten (gelöschte Zeilen oder -wal)"
    return "ohne den Namen"


def _bytes_with(path: Path, m: Matcher, size: int = 1 << 22) -> bool:
    """Whether the raw file holds the surname — also in deleted rows, which
    stay in the file until it is rebuilt. Both halves of it close together;
    one alone may be an ordinary word."""
    gap = 40
    patterns = []
    for person in m.people:
        pieces = person.needles()
        if pieces is None:
            return True
        patterns.append(re.compile((b".{0,%d}?" % gap).join(map(re.escape, pieces)), re.DOTALL))
    tail = b""
    with path.open("rb") as f:
        while piece := f.read(size):
            block = tail + piece.lower()
            if any(p.search(block) for p in patterns):
                return True
            tail = block[-200:]
    return False


# ---- commands ---------------------------------------------------------------

def cmd_init(_args: argparse.Namespace) -> None:
    path = _list_file()
    if path.exists():
        raise NotDone("Die Liste gibt es schon.")
    write_list([])
    print(f"Leere Liste angelegt: {path}")


def _sentences(conn: sqlite3.Connection, m: Matcher) -> tuple[set[str], set[str]]:
    """(sentences that keep the name, examples of sentences that lose it) from
    the texts people read."""
    kept: set[str] = set()
    masked: set[str] = set()
    with pla.plain_texts(conn):
        for table, column in (("council_decisions", "official_text"), ("council_decisions", "summary"),
                              ("council_decisions", "title"), ("council_agenda_items", "title"),
                              ("council_templates", "proposed_decision"), ("council_speeches", "text")):
            if not pla._has(conn, table):  # noqa: SLF001
                continue
            for (text,) in conn.execute(f"SELECT DISTINCT {column} FROM {table} WHERE {column} IS NOT NULL"):
                if not m.may_contain(text.encode("utf-8", "replace")):
                    continue
                shown = {h.start for h in m.shown(text)}
                for h in m.hits(text):
                    around = " ".join(text[max(0, h.start - 90):h.end + 90].split())
                    (masked if h.start in shown else kept).add(around)
    return kept, masked


def cmd_scan(args: argparse.Namespace) -> None:
    """The dry run: where the name stands and what would happen to it."""
    with closing(_read_only(COUNCIL_DB)) as conn:
        if args.name:
            names = variants(args.name, args.also, _all_names(conn), bare=args.surname)
            lock = Lock("neu", tuple(names), "provisional", date.today().isoformat())
        elif args.id:
            lock = _find(read_list(), args.id)
        else:
            raise NotDone("Entweder --name oder die Kennung eines Eintrags angeben.")
        if not lock.names:
            raise NotDone("Der Eintrag ist aufgehoben, er enthält keine Namen mehr.")
        m = Matcher([lock])
        print("Namensvarianten: " + " · ".join(lock.names) + "\nNur gelesen, nichts geändert.\n")
        kept, masked = _sentences(conn, m)
        speakers = {h: n for h, n in _spellings(conn, m)}
    for label, path in _databases():
        with closing(_read_only(path)) as conn:
            if label == "Konten":
                rows = pla.scan_answers(conn, m)
                print(f"{label}: " + ("keine gespeicherte Antwort" if not rows else ""))
                for r in rows:
                    print(f"  {r['table']}: {r['rows']} Zeilen von {r['accounts']} Konten, "
                          f"{r['asked_about']} fragen nach der Person — endgültig gelöscht, bis dahin ausgeblendet")
                continue
            print(f"{label}:")
            for f in pla.scan(conn, m):
                also = f", davon {f.named - f.shown} nur in Sätzen zum Mandat" if f.named > f.shown else ""
                print(f"  {f.table}.{f.column}: {f.named}{also} — {KIND[f.kind]}")
    print("\nSchreibweisen in Anwesenheit und Reden (meinen alle diese Person?):")
    for name, n in sorted(speakers.items(), key=lambda p: -p[1]):
        print(f"  {n:5} × {name}")
    print("\nSätze zum Mandat, in denen der Name stehen bleibt:")
    for s in sorted(kept)[:args.examples]:
        print(f"  … {s} …")
    print("\nBeispiele, in denen er verschwindet:")
    for s in sorted(masked)[:args.examples]:
        print(f"  … {s} …\n    → {' '.join(m.mask(s).split())}")
    files = _files_with(m)
    print("\nDateien in data/ mit dem Namen (löscht dieses Skript nicht):" if files else "\nKeine Textdatei in data/.")
    for p, n in files:
        print(f"  {p}: {n}")
    copies = _copies(m)
    print("\nHandkopien ohne Ablauf (von Hand prüfen und löschen):" if copies else "\nKeine Handkopie.")
    for p, inside in copies:
        print(f"  {p}: {p.stat().st_size / 1e6:.0f} MB, {inside}")


def _spellings(conn: sqlite3.Connection, m: Matcher) -> list[tuple[str, int]]:
    out: dict[str, int] = {}
    with pla.plain_texts(conn):
        for sql in ("SELECT name, COUNT(*) FROM council_attendance GROUP BY name",
                    "SELECT speaker, COUNT(*) FROM council_speeches GROUP BY speaker"):
            for name, n in conn.execute(sql):
                if name and m.hits(name):
                    out[name] = out.get(name, 0) + n
    return list(out.items())


def cmd_lock(args: argparse.Namespace) -> None:
    locks = read_list()
    with closing(_read_only(COUNCIL_DB)) as conn:
        names = variants(args.name, args.also, _all_names(conn), bare=args.surname)
    if any(Matcher([x]).hits(names[0]) for x in locks if x.status in person_lock.ACTIVE):
        raise NotDone("Diese Person ist schon gesperrt.")
    lock = Lock("p" + secrets.token_hex(3), tuple(names), "provisional", args.date or date.today().isoformat())
    write_list([*locks, lock])
    print(f"Vorläufig gesperrt: {lock.id} ({' · '.join(names)})")
    _print_report(_apply([*locks, lock]))
    print(AFTER)


def _confirm(lock: Lock, given: str | None, what: str) -> None:
    if given is None and sys.stdin.isatty():
        given = input(f"{what}\nZum Bestätigen die Kennung eintippen: ").strip()
    if given != lock.id:
        raise NotDone(f"Nicht bestätigt, nichts geändert. Erst ansehen: scan {lock.id} — "
                      f"dann denselben Befehl mit --confirm {lock.id}.")


def cmd_finalize(args: argparse.Namespace) -> None:
    locks = read_list()
    lock = _find(locks, args.id)
    if lock.status == "lifted":
        raise NotDone("Der Eintrag ist aufgehoben. Für eine neue Sperre: lock")
    _confirm(lock, args.confirm, "Das löscht die Zuordnung zur Person in allen Datenbanken und gespeicherte "
             "Antworten über sie.\nRückgängig geht das nur über ein Backup oder ein neues Einlesen.")
    new = [Lock(x.id, x.names, "final", args.date or date.today().isoformat()) if x.id == lock.id else x
           for x in locks]
    write_list(new)
    _print_report(_apply(new))
    accounts = Store(RATSLOTSE_DB)
    try:
        for table, n in pla.delete_answers(accounts._conn, new).items():  # noqa: SLF001
            print(f"  Konten: {table} — {n} gelöscht")
    finally:
        accounts.close()
    print(f"Endgültig: {lock.id}. Die Namensvarianten bleiben in der Liste, sonst käme die Person mit dem "
          "nächsten Import zurück.\n" + AFTER)


def cmd_lift(args: argparse.Namespace) -> None:
    locks = read_list()
    lock = _find(locks, args.id)
    if lock.status != "provisional":
        raise NotDone("Aufheben geht nur, solange die Sperre vorläufig ist.")
    _confirm(lock, args.confirm, "Danach ist die Person wieder überall sichtbar.")
    new = [Lock(x.id, (), "lifted", args.date or date.today().isoformat()) if x.id == lock.id else x for x in locks]
    write_list(new)
    council = CouncilStore(COUNCIL_DB)
    try:
        pla.apply(council._conn, new)  # noqa: SLF001
        council.rebuild_fts()
        pla.restore_indexes(council._conn, Matcher([lock]))  # noqa: SLF001
        again = pla.sessions_to_read_again(council._conn, Matcher([lock]))  # noqa: SLF001
    finally:
        council.close()
    print(f"Aufgehoben: {lock.id}. Die Namen sind aus der Liste entfernt.")
    if again:
        print("Diese Sitzungen wurden inzwischen ohne den Namen eingelesen — neu lesen mit "
              "scripts/reextract_protocols.py: " + ", ".join(map(str, again)))
    print(AFTER)


def cmd_status(_args: argparse.Namespace) -> None:
    locks = read_list()
    council = CouncilStore(COUNCIL_DB)
    try:
        known = pla.known_locks(council._conn)  # noqa: SLF001
    finally:
        council.close()
    for x in locks:
        data = known.get(x.id)
        ok = data == x.status if x.status in person_lock.ACTIVE else data is None
        print(f"{x.id}  {x.status:11}  {x.date}  {len(x.names)} Namensvarianten  "
              f"{'Daten auf Stand' if ok else '⚠ Daten nicht auf Stand — enforce laufen lassen'}")
    if not locks:
        print("Niemand gesperrt.")


def enforce() -> dict:
    """The nightly run. Imports already write without people whose lock is
    final; this catches a mirror, a restored backup, a script of its own."""
    if person_lock.list_path() is None:
        with closing(_read_only(COUNCIL_DB)) as conn:
            if known := pla.known_locks(conn):
                raise RuntimeError(f"{len(known)} Personensperre(n) in den Daten, aber {person_lock.ENV} ist nicht "
                                   "gesetzt — die Personen sind sichtbar.")
        return {"personen_gesperrt": 0}
    locks = read_list()
    active = [x for x in locks if x.status in person_lock.ACTIVE]
    if not active:
        return {"personen_gesperrt": 0}
    report = _apply(locks)
    _print_report(report)
    accounts = Store(RATSLOTSE_DB)
    try:
        answers = pla.delete_answers(accounts._conn, locks)  # noqa: SLF001
    finally:
        accounts.close()
    return {"personen_gesperrt": len(active),
            "bereinigt": sum(sum(r["derived"].values()) + sum(r["stored"].values()) for r in report.values()),
            "antworten_geloescht": sum(answers.values())}


AFTER = ("Danach: Frontend neu starten (es hält fertige Seiten bis zu einer Stunde), die Checkliste in "
         "docs/rules/objections.md durchgehen.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Personensperre: ansehen, sperren, löschen, aufheben")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def command(name: str, run: Any, text: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name, help=text)
        p.set_defaults(run=run)
        return p

    def names(p: argparse.ArgumentParser) -> None:
        p.add_argument("--also", action="append", default=[], metavar="NAME", help="weitere Schreibweise")
        p.add_argument("--surname", action=argparse.BooleanOptionalAction, default=None,
                       help="der Nachname allein löst aus (Vorgabe: nur, wenn niemand sonst so heißt)")

    command("init", cmd_init, "leere Liste anlegen")
    p = command("scan", cmd_scan, "Probelauf, ändert nichts")
    p.add_argument("id", nargs="?")
    p.add_argument("--name")
    p.add_argument("--examples", type=int, default=12)
    names(p)
    p = command("lock", cmd_lock, "vorläufig sperren")
    p.add_argument("name")
    p.add_argument("--date", type=lambda v: date.fromisoformat(v).isoformat())
    names(p)
    for name, run, text in (("finalize", cmd_finalize, "Zuordnung endgültig löschen"),
                            ("lift", cmd_lift, "vorläufige Sperre aufheben")):
        p = command(name, run, text)
        p.add_argument("id")
        p.add_argument("--confirm", metavar="KENNUNG", help="Bestätigung ohne Rückfrage")
        p.add_argument("--date", type=lambda v: date.fromisoformat(v).isoformat())
    command("status", cmd_status, "Einträge und Stand der Daten")
    command("enforce", None, "nächtlicher Lauf (Cron)")
    args = ap.parse_args(argv)
    if args.cmd == "enforce":
        from kern.alerts import run_guarded
        run_guarded("person_lock", enforce)
        return 0
    try:
        args.run(args)
    except (NotDone, person_lock.LockListError) as e:
        print(f"Nichts getan: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
