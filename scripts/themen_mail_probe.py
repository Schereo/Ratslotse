#!/usr/bin/env python3
"""Preview old vs. enriched N2 topic mails from real council data.

Examples::

    python scripts/themen_mail_probe.py 4715 "Ö 8.5" "Ö 14.2"
    python scripts/themen_mail_probe.py --alle --out /tmp/themen-mail-probe
    python scripts/themen_mail_probe.py --alle --out /tmp/themen-mail-probe --ohne-punkt-seite
"""
from __future__ import annotations

import argparse
import collections
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from council import themen_mail, watcher
from council.ergebnisse import sitzung_href
from council.scraper import AgendaItem, CouncilSession
from council.store import CouncilStore
from kern import digest_email

#: The 27 distinct N2 topic mails sent on prod since 11.12.2026 (public data).
PROD_MAILS: list[tuple[int, list[str]]] = [
    (4715, ["Ö 8.5"]),
    (4715, ["Ö 7.1", "Ö 7.2"]),
    (4715, ["Ö 7.2"]),
    (4715, ["Ö 14.3", "Ö 15.1"]),
    (4715, ["Ö 8.8", "Ö 15.5"]),
    (4715, ["Ö 8.6", "Ö 8.7", "Ö 11.1"]),
    (4715, ["Ö 6.1"]),
    (4715, ["Ö 15.1"]),
    (4715, ["Ö 15.5"]),
    (4715, ["Ö 15.3"]),
    (4715, ["Ö 8.5", "Ö 14.2"]),
    (4713, ["Ö 13.1"]),
    (4713, ["Ö 8"]),
    (4669, ["Ö 11"]),
    (4669, ["Ö 12"]),
    (4669, ["Ö 8", "Ö 19.1"]),
    (4669, ["Ö 15", "Ö 19.2"]),
    (4669, ["Ö 10", "Ö 11", "Ö 12", "Ö 13"]),
    (4669, ["Ö 10", "Ö 11"]),
    (4669, ["Ö 6", "Ö 14", "Ö 15"]),
    (4676, ["Ö 8.1"]),
    (4676, ["Ö 5", "Ö 7", "Ö 9"]),
    (4602, ["Ö 5", "Ö 6", "Ö 7", "DZT 1"]),
    (4602, ["Ö 6"]),
    (4655, ["Ö 16.1"]),
    (4655, ["Ö 6"]),
    (4655, ["Ö 12"]),
]


def _load_session(store: CouncilStore, ksinr: int) -> CouncilSession:
    row = store.get_session(ksinr)
    if not row:
        raise SystemExit(f"Session {ksinr} not found in database.")
    agenda = [
        AgendaItem(
            item_number=r["item_number"],
            title=r["title"],
            template_number=r.get("template_number") or "",
            kvonr=r.get("kvonr"),
            is_public=bool(r.get("is_public", 1)),
        )
        for r in store.agenda_items(ksinr)
    ]
    return CouncilSession(
        ksinr=int(row["ksinr"]),
        committee=str(row["committee"] or ""),
        session_date=str(row["session_date"] or ""),
        session_time=str(row.get("session_time") or ""),
        location=str(row.get("location") or ""),
        agenda_items=agenda,
    )


def _render_pair(
    store: CouncilStore,
    ksinr: int,
    item_numbers: list[str],
    topic_name: str,
    punkt_seite_on: bool,
) -> tuple[str, str, str, str, themen_mail.MailContext, str]:
    session = _load_session(store, ksinr)
    topics = [{"name": topic_name, "description": ""}]
    body_alt = watcher._format_alert_basis(session, {0: item_numbers}, topics)
    ctx = themen_mail.kontext_laden(session, item_numbers, store, punkt_seite_on=punkt_seite_on)
    for it in ctx.items:
        it.topics = [topic_name]
    subject = themen_mail.titel(session, ctx)
    body_neu = themen_mail.render_body(session, ctx)
    push = themen_mail.push_kurz(session, item_numbers, ctx=ctx)

    mail_alt = digest_email.render_html_email(
        subject, body_alt, greeting_name="Test", anlass="n2_thema",
    )
    mail_neu = digest_email.render_html_email(
        subject, body_neu, greeting_name="Test", anlass="n2_thema",
    )
    return subject, body_neu, mail_alt, mail_neu, ctx, push


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ksinr", nargs="?", type=int, help="Session ksinr")
    parser.add_argument("items", nargs="*", help="Agenda item numbers, e.g. 'Ö 8.5'")
    parser.add_argument("--alle", action="store_true", help="Render all 27 prod probe mails")
    parser.add_argument("--db", default=os.environ.get("COUNCIL_DB") or str(ROOT / "data" / "council.sqlite"))
    parser.add_argument("--out", default="/tmp/themen-mail-probe", help="Output directory")
    parser.add_argument("--thema", default="Dein Thema", help="Placeholder topic name")
    parser.add_argument("--ohne-punkt-seite", action="store_true", help="Render with punkt-seite flag off")
    args = parser.parse_args()

    punkt_on = not args.ohne_punkt_seite
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    store = CouncilStore(args.db)

    try:
        if args.alle:
            mails = PROD_MAILS
        elif args.ksinr and args.items:
            mails = [(args.ksinr, args.items)]
        else:
            parser.error("Pass either --alle or <ksinr> <item>...")

        per_ksinr: collections.Counter[int] = collections.Counter()
        src_counts: collections.Counter[str] = collections.Counter()
        total_items = 0
        got_summary = 0
        got_klartext = 0
        got_next = 0
        got_dispute = 0
        mails_with_glossary = 0
        bundle_posts: list[dict[str, str]] = []

        for ksinr, item_numbers in mails:
            per_ksinr[ksinr] += 1
            n = per_ksinr[ksinr]
            subject, body_neu, mail_alt, mail_neu, ctx, push = _render_pair(
                store, ksinr, item_numbers, args.thema, punkt_seite_on=punkt_on,
            )
            (out_dir / f"{ksinr}-{n}-alt.html").write_text(mail_alt, encoding="utf-8")
            (out_dir / f"{ksinr}-{n}-neu.html").write_text(mail_neu, encoding="utf-8")
            if len(bundle_posts) < 3:
                bundle_posts.append({
                    "title": subject,
                    "body_html": body_neu,
                    "url": sitzung_href(ksinr, item_numbers),
                })

            begriffe = [it.glossary[0] for it in ctx.items if it.glossary]
            if begriffe:
                mails_with_glossary += 1

            print(f"[{ksinr}-{n}] {', '.join(item_numbers)} | glossary={begriffe[0] if begriffe else '-'} | subject={subject} | push({len(push)}): {push}")
            for it in ctx.items:
                total_items += 1
                if it.summary:
                    got_summary += 1
                    src_counts[it.summary_source or "unknown"] += 1
                else:
                    src_counts["none"] += 1
                if it.klartext:
                    got_klartext += 1
                if it.has_next_station:
                    got_next += 1
                if it.dispute:
                    got_dispute += 1
                print(f"    {it.item_number} [{it.summary_source or 'none'}] href={it.href}")
                print(f"      S: {it.summary}")
                print(f"      K: {it.klartext}")
                print(f"      W: {' > '.join(' '.join(z) for z in it.stationen) or None}")
                print(f"      H: {it.heute}")
                if it.last_decision:
                    print(f"      L: {it.last_decision['date']}: {it.last_decision['text']}")
                if it.dispute:
                    print(f"      A: {it.dispute}")

        # Also render one sample bundle mail (3 N2 alerts bundled together).
        if bundle_posts:
            bundle_html = digest_email.render_html_email(
                f"{len(bundle_posts)} Neuigkeiten aus dem Rat",
                digest_email.buendel(bundle_posts),
                greeting_name="Test",
                anlass="bundel",
            )
            (out_dir / "buendel-neu.html").write_text(bundle_html, encoding="utf-8")

        print("\n=== COVERAGE SUMMARY ===")
        print(f"Flag punkt-seite: {'ON' if punkt_on else 'OFF'}")
        print(f"Mails: {len(mails)}, Mail-Item occurrences: {total_items}")
        print(f"  Summary:        {got_summary}/{total_items} (sources: {dict(src_counts)})")
        print(f"  Klartext:       {got_klartext}/{total_items}")
        print(f"  Next station:   {got_next}/{total_items}")
        print(f"  Dafür/Dagegen:  {got_dispute}/{total_items}")
        print(f"  Glossary term:  {mails_with_glossary}/{len(mails)} mails")
        print(f"Written to {out_dir}")
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
