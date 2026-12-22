#!/usr/bin/env python3
"""Put a person's own text and contacts on their page (``/council/person``).

They send both by mail; this script is the only way in — no form, no API. Run
it where the database lives (on the server), after a look at whether the mail
really comes from that person:

    .venv/bin/python scripts/person_statement.py set erika-beispiel \\
        --text text.md --email erika@example.org --phone "0441 123456" \\
        --web https://example.org/erika
    .venv/bin/python scripts/person_statement.py show [slug]
    .venv/bin/python scripts/person_statement.py remove erika-beispiel

``set`` replaces only what is given: ``--text`` alone leaves the contacts as
they are, ``--no-contacts`` takes them off. ``--text -`` reads from stdin.

The text is a little Markdown: paragraphs, ``## `` headings, ``- `` and
``1. `` lists, ``**bold**``, ``*italic*``, ``[link](https://…)``. HTML is shown
as it is written.

**Not into the repo.** It is public: whatever stands there, bots read without
ever opening the page. The page itself gives e-mail and phone only on a click
(``POST /api/council/person/{slug}/contact``). For the same reason an address
or a number inside the text is refused here.

Exit codes: 0 done, 1 nothing done (unknown person, unusable input).
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from pydantic import validate_email

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")  # RATSLOTSE_DB, COUNCIL_DB

from council.store import CouncilStore  # noqa: E402
from kern.store import Store  # noqa: E402

TEXT_MAX = 2000
_LINK = re.compile(r"\[[^\]]*\]\(([^)]*)\)")
_EMAIL = re.compile(r"[\w.+-]+\s*(?:@|\(at\)|\[at\])\s*[\w-]+\.\w+", re.I)
_PHONE = re.compile(r"(?<![\d.])(?:\+|0)\d[\d ()/\-]{5,}\d")


class Unusable(ValueError):
    """The input cannot go on the page; the message says why."""


def check_web(value: str) -> str:
    """An http(s) address. It becomes a link on a public page: never
    ``javascript:``, never an address that hides its host behind a name."""
    value = value.strip()
    if "://" not in value:
        value = "https://" + value
    parts = urlsplit(value)
    if (parts.scheme not in ("http", "https") or "." not in (parts.hostname or "")
            or parts.username is not None or re.search(r"[\s<>\"()]", value)):
        raise Unusable(f"Keine brauchbare Webadresse: {value}")
    return value


def check_contact(kind: str, value: str) -> dict[str, str]:
    if kind == "web":
        return {"kind": kind, "value": check_web(value)}
    value = value.strip()
    if kind == "email":
        try:
            return {"kind": kind, "value": validate_email(value)[1]}
        except ValueError as e:
            raise Unusable(f"Keine E-Mail-Adresse: {value}") from e
    if not re.fullmatch(r"\+?[0-9][0-9 ()/.\-]{4,24}", value):
        raise Unusable(f"Keine Telefonnummer: {value}")
    return {"kind": kind, "value": value}


def check_text(text: str) -> str:
    text = text.replace("\r\n", "\n").strip()
    if len(text) > TEXT_MAX:
        raise Unusable(f"Der Text hat {len(text)} Zeichen, höchstens {TEXT_MAX} passen auf die Seite.")
    for url in _LINK.findall(text):
        if check_web(url) != url:
            raise Unusable(f"Links im Text brauchen die volle Adresse mit https://: {url}")
    plain = _LINK.sub("", text)
    if hit := _EMAIL.search(plain) or _PHONE.search(plain):
        raise Unusable(f"„{hit.group(0)}“ stünde für jeden Bot lesbar im Text. Dafür gibt es --email und --phone.")
    return text


def find_person(council: CouncilStore, slug: str) -> tuple[str, str]:
    """(canonical slug, name) of somebody who has a page."""
    slug = council.personen_kanon().get(slug, slug)
    name = council.member_name(slug)
    if not name and (office := council.verwaltung_detail(slug)):
        name = office["name"]
    if not name:
        raise Unusable(f"Keine Personenseite mit dem Namen „{slug}“.")
    return slug, name


def show(store: Store, only: str | None) -> None:
    rows = {k: v for k, v in store.person_statements().items() if only in (None, k)}
    if not rows:
        print("Keine eigenen Angaben gespeichert.")
    for slug, s in rows.items():
        print(f"{slug} (Stand {s['updated_at']})")
        for c in s["contacts"]:
            print(f"  {c['kind']}: {c['value']}")
        print("\n".join(f"  | {line}" for line in s["text"].splitlines()))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Eigenen Text und Kontakt einer Person auf ihre Seite setzen.")
    sub = p.add_subparsers(dest="action", required=True)
    setzen = sub.add_parser("set", help="Text und Kontakt eintragen oder ändern")
    setzen.add_argument("slug", help="aus der Adresse der Seite: /council/person?slug=…")
    setzen.add_argument("--text", help="Markdown-Datei, „-“ für die Standardeingabe")
    setzen.add_argument("--email", action="append", default=[])
    setzen.add_argument("--phone", action="append", default=[])
    setzen.add_argument("--web", action="append", default=[])
    setzen.add_argument("--no-contacts", action="store_true", help="alle Kontaktwege von der Seite nehmen")
    sub.add_parser("show", help="Gespeichertes zeigen").add_argument("slug", nargs="?")
    sub.add_parser("remove", help="alles von der Seite nehmen").add_argument("slug")
    a = p.parse_args(argv)

    store = Store(os.environ.get("RATSLOTSE_DB") or str(ROOT / "data" / "ratslotse.sqlite"))
    council = CouncilStore(os.environ.get("COUNCIL_DB") or str(ROOT / "data" / "council.sqlite"))
    try:
        if a.action == "show":
            show(store, a.slug)
            return 0
        slug, name = find_person(council, a.slug)
        # The canonical spelling of a name can change; the entry may still
        # stand under the previous one.
        rows, canonical = store.person_statements(), council.personen_kanon()
        keys = [k for k in rows if canonical.get(k, k) == slug]
        if a.action == "remove":
            for k in keys:
                store.delete_person_statement(k)
            print(f"{name}: {'entfernt' if keys else 'da stand nichts'}.")
            return 0 if keys else 1
        old = rows[keys[0]] if keys else {"text": "", "contacts": []}
        text = old["text"] if a.text is None else check_text(
            sys.stdin.read() if a.text == "-" else Path(a.text).read_text(encoding="utf-8"))
        given = [check_contact(kind, v) for kind in ("email", "phone", "web") for v in getattr(a, kind)]
        contacts = [] if a.no_contacts else given or old["contacts"]
        if not text and not contacts:
            raise Unusable("Weder Text noch Kontakt angegeben.")
        store.save_person_statement(slug, name, text, contacts)
        for k in keys:
            if k != slug:
                store.delete_person_statement(k)
        print(f"{name}: gespeichert, sichtbar unter /council/person?slug={slug}.")
        show(store, slug)
        return 0
    except (Unusable, OSError) as e:
        print(f"Nichts gespeichert. {e}", file=sys.stderr)
        return 1
    finally:
        store.close()
        council.close()


if __name__ == "__main__":
    raise SystemExit(main())
