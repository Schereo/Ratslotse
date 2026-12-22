"""Write the evening report of a council session from its live transcript
(``council/session_highlight.py``) and print it: the short version (headline
and the chosen entries) and the long one (an entry per agenda item). Without
``--speichern`` nothing is stored — this is the tool for reading the result
before it goes anywhere.

A session costs about $0.30 and takes about 90 seconds (measured 21.12.2026 on
the session of 30.11.: three hours of transcript, 17 entries, draft, three
fact check batches, second check and selection on GPT-6 Sol in the flex tier).

    python scripts/sitzungs_highlight.py --ksinr 4712
    python scripts/sitzungs_highlight.py --ksinr 4712 --aussagen   # with every checked claim and its evidence
    python scripts/sitzungs_highlight.py --ksinr 4712 --material   # what the models get, no call
    python scripts/sitzungs_highlight.py --ksinr 4712 --json
    python scripts/sitzungs_highlight.py --ksinr 4712 --mail /tmp/bericht.html   # the mail, as a file
    python scripts/sitzungs_highlight.py --ksinr 4712 --speichern              # store the report
    python scripts/sitzungs_highlight.py --ksinr 4712 --instagram              # the STORED report in the wording for Instagram
    python scripts/sitzungs_highlight.py --ksinr 4712 --melden                 # queue the STORED report, no new run

``--melden`` writes nothing new: it queues the stored report for everybody who
subscribed to the committee (once per account and session, so a second call
does nothing) and delivers what the limits allow.

``--instagram`` rewrites nothing either: it words the chosen entries of the
stored report for the social media bot (``council/session_instagram.py``,
about $0.10) and prints them; with ``--speichern`` they are kept with the
report. Nothing is published.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from council import session_highlight  # noqa: E402
from council.store import CouncilStore  # noqa: E402
from kern import llm  # noqa: E402

COUNCIL_DB = Path(os.environ.get("COUNCIL_DB") or ROOT / "data" / "council.sqlite")
TRANSCRIPT_DIR = ROOT / "data" / "transkripte"


def _instagram(store: CouncilStore, ksinr: int, *, save: bool, as_json: bool) -> int:
    from council import session_instagram

    data = session_instagram.collect(store, ksinr)
    if not data:
        print(f"Zu Sitzung {ksinr} ist kein Bericht gespeichert.")
        return 1
    out = session_instagram.build(data)
    if save and (out["headline"] or any(out["chosen"])):
        store.save_session_report_instagram(
            ksinr, {**out, "version": session_instagram.VERSION, "model": session_instagram.MODEL})
    usd = llm.session_cost()["usd"]
    if as_json:
        print(json.dumps({"instagram": out, "usd": usd}, ensure_ascii=False, indent=2))
        return 0
    print(f"{usd:.4f} $\n\n{out['headline'] or data['headline'] + '  (aus der Mail)'}\n")
    for entry, new in zip(data["entries"], out["chosen"], strict=True):
        shown = new or entry
        print(f"• {shown['label']}{'' if new else '  (aus der Mail)'}\n  {shown['text']}\n")
    for r in out["rejected"]:
        print(f"✗ {r['label']} · {r['text']}\n    {r['reason']}\n")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Das Wichtigste einer Ratssitzung aus dem Live-Transkript")
    ap.add_argument("--ksinr", type=int, required=True)
    ap.add_argument("--db", default=str(COUNCIL_DB))
    ap.add_argument("--transkript", help="Transkript-Datei (Vorgabe: data/transkripte/rat-<datum>-<ksinr>.txt)")
    ap.add_argument("--material", action="store_true", help="nur zeigen, was das Modell bekommt")
    ap.add_argument("--json", action="store_true", help="Ergebnis als JSON")
    ap.add_argument("--aussagen", action="store_true", help="je Punkt die geprüften Einzelaussagen mit Beleg zeigen")
    ap.add_argument("--mail", metavar="DATEI", help="die Mail zum Bericht als HTML-Datei schreiben")
    ap.add_argument("--erste", action="store_true",
                    help="mit --mail: die erste Mail eines Kontos, mit dem Kasten „Neu“")
    ap.add_argument("--speichern", action="store_true", help="den Bericht speichern (ersetzt den der Sitzung)")
    ap.add_argument("--melden", action="store_true",
                    help="den GESPEICHERTEN Bericht an die Abos des Gremiums einreihen und zustellen; kein neuer Lauf")
    ap.add_argument("--instagram", action="store_true",
                    help="den GESPEICHERTEN Bericht für Instagram formulieren; mit --speichern beim Bericht ablegen")
    a = ap.parse_args()

    store = CouncilStore(a.db)
    session = store.get_session(a.ksinr)
    if not session:
        print(f"Sitzung {a.ksinr} gibt es nicht.")
        return 1
    if a.melden:
        from council import session_highlight_mail
        from kern import notify
        from kern.store import Store

        accounts = Store(os.environ.get("RATSLOTSE_DB") or str(ROOT / "data" / "ratslotse.sqlite"))
        queued = session_highlight_mail.notify_subscribers(store, accounts, a.ksinr)
        print(f"{queued} Meldung(en) eingereiht, {notify.zustellen(accounts)} zugestellt.")
        return 0
    if a.instagram:
        return _instagram(store, a.ksinr, save=a.speichern, as_json=a.json)
    path = Path(a.transkript) if a.transkript else (
        TRANSCRIPT_DIR / f"rat-{session['session_date'][:10]}-{a.ksinr}.txt")
    data = session_highlight.collect(store, a.ksinr, path)
    if not data:
        print(f"Kein Material: Transkript {path} oder öffentliche Tagesordnung fehlt.")
        return 1
    if a.material:
        print(data["text"])
        return 0

    out = session_highlight.build(data)
    cost = llm.session_cost()
    if not out:
        print("Der Entwurf kam leer zurück.")
        return 1
    if a.speichern and len(out["points"]) >= session_highlight.MIN_POINTS:
        store.save_session_report(a.ksinr, out["headline"], out["items"],
                                  session_highlight.VERSION, session_highlight.MODEL)
    if a.mail and out["points"]:
        from council import session_highlight_mail
        from kern import digest_email

        title, body, _, _ = session_highlight_mail.compose(
            {**session, "ksinr": a.ksinr}, out, store.agenda_items(a.ksinr),
            store.get_video_results(a.ksinr), store.live_agenda_changes(a.ksinr), subscribed=True,
            first=a.erste)
        Path(a.mail).write_text(
            f"<!doctype html><meta charset='utf-8'><title>{title}</title>"
            + digest_email.render_html_email(title, body, anlass="n9_session_report"), encoding="utf-8")
    if a.json:
        print(json.dumps({"highlight": out, "usd": cost["usd"]}, ensure_ascii=False, indent=2))
        return 0
    print(f"{session['committee']} · {session['session_date'][:10]} · {len(data['text']):,} Zeichen Material · "
          f"{cost['usd']:.4f} $")
    for st in out["stages"]:
        print("  " + " · ".join(f"{k} {v}" if k not in ("stage", "model") else str(v) for k, v in st.items()))
    print()
    def show(p: dict, lead: str) -> None:
        clock = session_highlight._clock(data["start"], p["at_seconds"])
        print(f"{lead} {(p['label'] + ': ') if p['label'] else ''}{p['text']}\n"
              f"    TOP {p['item_number']} · {clock} · „{p['quote']}“")
        if p["corrected"]:
            print(f"    korrigiert, Entwurf war: {p['draft']}\n    Grund: {p['note']}")
        if a.aussagen:
            for c in p["claims"]:
                where = session_highlight._clock(data["start"], c["at_seconds"]) if c["at_seconds"] is not None else c["source"]
                print(f"      ✓ {c['claim']}  [{where}: „{c['evidence'][:110]}“]")
        print()

    print("KURZFASSUNG\n")
    if len(out["points"]) < session_highlight.MIN_POINTS:
        print("Zu wenig gewählt oder bestanden — kein Highlight.\n")
    if out["headline"]:
        print(out["headline"] + "\n")
    for p in out["points"]:
        show(p, f"{p['rank']}.")
    print(f"LANGFASSUNG · {len(out['items'])} Texte\n")
    for p in out["items"]:
        show(p, "★" if p["rank"] else "•")
    for d in out["dropped"]:
        print(f"✗ verworfen: TOP {d['item_number']} · {d['text']}\n    {d['reason']}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
