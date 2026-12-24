"""Which network an address belongs to — looked up locally, nothing leaves the host.

**Why this exists.** On 20./21.12.2026 about 2,800 visits without a referrer
came in within a day, day and night, one page each. It was plainly a program,
and there was no way to say whose: the servers keep no address and no user
agent. The counter ``visit_networks`` (``kern/store.py``) answers the one
useful question — which network did they come from — without keeping an address.

**How.** ``iptoasn.com`` publishes which address range is announced by which
network operator (public domain, PDDL). The heartbeat fetches the list once a
month (``refresh``) into ``data/ip_networks.db``; ``lookup`` reads only that
file. The address is used for this one lookup and not stored. No service is
ever asked about a visitor.

**What it can and cannot say.** The operator is a fact. "Data centre" is a
reading of its name against a list of known hosting companies: a hosting
company missing from the list appears under its own name as an ordinary
network, and a program behind a home connection looks like one.

The file does not end in ``.sqlite`` on purpose: ``scripts/backup_db.py``
takes every ``data/*.sqlite``, and this list can be fetched again at any time.
"""
from __future__ import annotations

import gzip
import io
import ipaddress
import os
import re
import sqlite3
import urllib.request
from collections.abc import Callable, Iterable, Iterator
from datetime import datetime
from pathlib import Path

SOURCE_URL = "https://iptoasn.com/data/ip2asn-combined.tsv.gz"
FILE_NAME = "ip_networks.db"

#: Fetch again after this many days.
MAX_AGE_DAYS = 30

#: Fewer ranges than this is a broken download (12/2026: about 719,000 lines).
MIN_RANGES = 200_000

#: kind → German label for the admin panel.
KINDS: dict[str, str] = {
    "datacenter": "Rechenzentrum",
    "other": "Anschluss oder Firma",
    "unknown": "unbekannt",
}

#: Operators whose addresses belong to servers, matched against the name in
#: the list. Google Fiber and the consumer arms of IONOS (Versatel) are access
#: networks and must not match.
_DATACENTER = re.compile(
    r"hetzner|amazon\.com|amazon technologies|google(?!.fiber)|microsoft|\bovh\b|digitalocean|linode"
    r"|akamai|cloudflare|fastly|oracle corporation|alibaba|tencent|huawei.?cloud|hwclouds|contabo|\bionos\b"
    r"|strato (ag|gmbh)|netcup|leaseweb|datacamp|cdn77|\bm247\b|vultr|constant company|choopa|scaleway|online s\.?a\.?s"
    r"|facebook|bytedance|apple-|ibm cloud|softlayer|rackspace|godaddy|namecheap|quadranet"
    r"|colocrossing|psychz|zenlayer|servers\.com|selectel|timeweb|aruba s\.p\.a|upcloud|kamatera|gcore"
    r"|g-core|packethub|host|data.?cent(er|re)|\bvps\b|\bcolo(cation)?\b|dedicated|server|cloud", re.I)


def path() -> Path:
    """Next to the accounts database, like the disposable-domain copy."""
    db = os.environ.get("RATSLOTSE_DB") or str(Path(__file__).resolve().parents[1] / "data" / "ratslotse.sqlite")
    return Path(db).parent / FILE_NAME


def _key(address: str) -> bytes | None:
    """16 bytes that sort like the address; IPv4 in its mapped form."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return None
    if isinstance(ip, ipaddress.IPv4Address):
        return b"\0" * 10 + b"\xff\xff" + ip.packed
    return ip.packed


def kind_of(name: str) -> str:
    return "datacenter" if _DATACENTER.search(name) else "other"


def display(name: str) -> str:
    """The company without the short name in front — ``DTAG Deutsche Telekom
    AG (DE)`` → ``Deutsche Telekom AG (DE)``. A cloud keeps it: rented
    machines at Google are not Google itself."""
    short, _, rest = name.partition(" ")
    company = rest.removeprefix("- ").strip()
    return company if company and not company.startswith("(") and "cloud" not in short.lower() else name


def lookup(address: str | None) -> tuple[str, str]:
    """``(kind, operator)`` — ``("unknown", "")`` without a list, for a private
    address or a range nobody announces. Never raises."""
    key = _key(address or "")
    source = path()
    if key is None or not source.exists():
        return "unknown", ""
    try:
        con = sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True, timeout=1)
        try:
            row = con.execute(
                "SELECT r.last, n.name FROM ranges r JOIN networks n ON n.id = r.network "
                "WHERE r.first <= ? ORDER BY r.first DESC LIMIT 1", (key,)).fetchone()
        finally:
            con.close()
    except sqlite3.Error:
        return "unknown", ""
    if row is None or row[0] < key:
        return "unknown", ""
    return kind_of(row[1]), row[1]


def parse(lines: Iterable[str]) -> Iterator[tuple[bytes, bytes, str]]:
    """``first, last, operator`` per announced range. The list writes
    ``SHORT-NAME - Company`` or ``SHORT-NAME Company``; it is kept as it is."""
    for line in lines:
        parts = line.rstrip("\n").split("\t")
        if len(parts) != 5 or parts[2] == "0":
            continue
        first, last = _key(parts[0]), _key(parts[1])
        if first and last:
            country = f" ({parts[3]})" if re.fullmatch(r"[A-Z]{2}", parts[3]) else ""
            yield first, last, parts[4].strip()[:80] + country


def fetch() -> bytes:
    request = urllib.request.Request(SOURCE_URL, headers={"User-Agent": "Mozilla/5.0 (compatible; list-fetch)"})
    with urllib.request.urlopen(request, timeout=60) as answer:  # noqa: S310 — fixed https URL
        return answer.read()


def age_days(now: datetime) -> int | None:
    """Age of the local list, ``None`` without one."""
    try:
        return max(0, (now - datetime.fromtimestamp(path().stat().st_mtime)).days)
    except OSError:
        return None


def refresh(download: Callable[[], bytes] | None = None, min_ranges: int = MIN_RANGES) -> int:
    """Fetch the list and swap it in; returns the number of ranges.

    Raises ``OSError`` when the download fails and ``ValueError`` when the
    result is too small — the old file then stays."""
    target = path()
    target.parent.mkdir(parents=True, exist_ok=True)
    raw = (download or fetch)()
    draft = target.with_suffix(".tmp")
    draft.unlink(missing_ok=True)
    con = sqlite3.connect(draft)
    try:
        con.executescript(
            "PRAGMA journal_mode = OFF; PRAGMA synchronous = OFF;"
            "CREATE TABLE networks (id INTEGER PRIMARY KEY, name TEXT NOT NULL);"
            "CREATE TABLE ranges (first BLOB PRIMARY KEY, last BLOB NOT NULL, network INTEGER NOT NULL) WITHOUT ROWID;")
        ids: dict[str, int] = {}

        def rows() -> Iterator[tuple[bytes, bytes, int]]:
            with gzip.open(io.BytesIO(raw), "rt", encoding="utf-8", errors="replace") as text:
                for first, last, name in parse(text):
                    yield first, last, ids.setdefault(name, len(ids) + 1)

        with con:
            con.executemany("INSERT OR REPLACE INTO ranges VALUES (?, ?, ?)", rows())
            con.executemany("INSERT INTO networks VALUES (?, ?)", ((i, n) for n, i in ids.items()))
        count = int(con.execute("SELECT COUNT(*) FROM ranges").fetchone()[0])
    finally:
        con.close()
    if count < min_ranges:
        draft.unlink(missing_ok=True)
        raise ValueError(f"only {count} address ranges in the list")
    draft.replace(target)  # atomic: a reader never sees half a file
    return count
