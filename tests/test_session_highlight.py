"""The evening report of a council session: what the code checks, and who gets it.

Three things here are expensive when they break silently:

* **The code checks** (``council/session_highlight.py``). They are the part of
  the pipeline no model is asked for: a number that is not in the material, an
  outcome the preliminary results do not carry, evidence that is not there. If
  one of them stops firing, a wrong sentence goes out by mail and nothing turns
  red.
* **The notification gate** (``session_highlight_mail.notify_subscribers``):
  once per account and session, and no marker for an account that has the
  reason switched off.
* **Foreign text in the mail**: the entries are model output written from a
  transcript; unescaped, a tag in them becomes part of the mail.
* **The window on "Heute"** (``latest_session_report``): the card shows the
  report of the latest session and none that is older than the window — a
  month-old report on top of "Heute" reads as last night's.

The models are stubbed. What they really write is read by hand and measured
with seeded errors (``docs-site/…/sitzungen.md``, "Bericht vom Abend").
"""
from __future__ import annotations

import pytest

from council import session_highlight as sh
from council import session_highlight_mail as mail
from council import session_report
from council.scraper import AgendaItem, CouncilSession
from council.store import CouncilStore
from kern import notify
from kern.store import Store

AGENDA = {"4": "Mitteilungen des Oberbürgermeisters", "8.2": "Gebührensatzung 2027 - Beschluss",
          "9.1": "Antrag Radweg - Beschluss", "10.5": "Winterquartier - Antrag"}
RESULTS = {
    "8.2": {"item_number": "8.2", "outcome": "accepted", "vote": "majority", "no_votes": 5, "abstentions": 9},
    "9.1": {"item_number": "9.1", "outcome": "rejected", "vote": None, "no_votes": None, "abstentions": None},
}
SEGMENTS = [
    (10.0, "Der Oberbürgermeister kündigt für Januar einen interfraktionellen Haushaltsworkshop an."),
    (60.0, "Insgesamt schlagen nun 75 Euro statt 50 Euro im Jahre 2025 für Bio- und Restmüll zu Buche."),
    (90.0, "Dann lasse ich abstimmen. Fünf Gegenstimmen, neun Enthaltungen, damit mehrheitlich beschlossen."),
    (120.0, "Der Antrag zum Radweg an der Hauptstraße findet heute keine Mehrheit im Rat der Stadt."),
    (150.0, "Die Verwaltung wird beauftragt, unverzüglich zu prüfen, wie zusätzliche Übernachtungsmöglichkeiten vorgehalten werden können."),
]
QUOTE = {"4": SEGMENTS[0][1], "8.2": SEGMENTS[1][1], "9.1": SEGMENTS[3][1], "10.5": SEGMENTS[4][1]}


def _data() -> dict:
    head = sh.material_head("Rat", "2026-11-30", AGENDA, RESULTS, [], [])
    return {"agenda": AGENDA, "results": RESULTS, "segments": SEGMENTS, "start": 18 * 3600, "head": head,
            "text": "\n".join([*head, "", "TRANSKRIPT", sh.marked_text(18 * 3600, SEGMENTS, [], AGENDA)])}


def _stub(monkeypatch, drafts: list[tuple[str, str, str]], *, evidence: dict[str, str] | None = None,
          choice: dict | None = None) -> None:
    """Draft = ``drafts`` as (item, label, text); the fact check passes every
    entry with one claim, proven by the item's transcript line (or by
    ``evidence[item]``); the selection answers ``choice``."""
    monkeypatch.setattr(sh, "generate", lambda text: {"punkte": [
        {"top": nr, "stichwort": label, "text": text_, "beleg": QUOTE.get(nr, "")} for nr, label, text_ in drafts]})

    def fact_check(text, points):
        return {"punkte": [{"nr": n, "urteil": "ok", "text": "", "hinweis": "", "aussagen": [{
            "aussage": p["text"], "urteil": "belegt", "quelle": "transkript",
            "beleg": (evidence or {}).get(p["item_number"], QUOTE.get(p["item_number"], ""))}]}
            for n, p in enumerate(points, 1)]}

    monkeypatch.setattr(sh, "fact_check", fact_check)
    monkeypatch.setattr(sh, "select", lambda entries: choice or {
        "auswahl": list(range(1, len(entries) + 1)), "ueberschrift": "Gebühren steigen"})


GOOD = [("4", "Haushalt", "Der Oberbürgermeister kündigte für Januar einen Haushaltsworkshop an."),
        ("8.2", "Müllgebühren", "Die Grundgebühr steigt auf 75 Euro. Der Rat beschloss das mehrheitlich "
                                "bei 5 Gegenstimmen und 9 Enthaltungen."),
        ("10.5", "Winterquartier", "Die Verwaltung soll zusätzliche Übernachtungsmöglichkeiten prüfen.")]


def test_checked_entries_become_the_long_version_and_the_choice_the_short_one(monkeypatch):
    _stub(monkeypatch, GOOD, choice={"auswahl": [2, 3, 99, 2], "ueberschrift": "Müllgebühren steigen"})
    out = sh.build(_data())
    assert [p["item_number"] for p in out["items"]] == ["4", "8.2", "10.5"]  # agenda order
    # Out of range and repeated picks do not count; the rank is the model's order.
    assert [(p["item_number"], p["rank"]) for p in out["points"]] == [("8.2", 1), ("10.5", 2)]
    assert out["headline"] == "Müllgebühren steigen" and not out["dropped"]


@pytest.mark.parametrize("item, text, reason", [
    # A number that neither the transcript nor the results carry.
    ("8.2", "Die Grundgebühr steigt auf 83 Euro.", "number not in the material"),
    # Unanimous, although votes against were counted.
    ("8.2", "Der Rat beschloss die Gebühren einstimmig.", "unanimous"),
    # Rejected, written as decided.
    ("9.1", "Der Rat beschloss den Radweg an der Hauptstraße.", "worded as decided"),
    # A result where none was recorded.
    ("10.5", "Der Rat beschloss das Winterquartier einstimmig.", "without a preliminary result"),
])
def test_an_entry_the_results_or_the_transcript_do_not_carry_is_dropped(monkeypatch, item, text, reason):
    _stub(monkeypatch, [*GOOD[:1], (item, "Stichwort", text)])
    out = sh.build(_data())
    assert [p["item_number"] for p in out["items"]] == ["4"]
    assert reason in out["dropped"][0]["reason"]


def test_an_item_off_the_public_agenda_never_reaches_the_fact_check(monkeypatch):
    _stub(monkeypatch, [*GOOD[:2], ("13.1", "Personal", "Der Rat beriet über eine Personalie.")])
    out = sh.build(_data())
    assert "13.1" not in [p["item_number"] for p in out["items"]]
    assert "not on the public agenda" in out["dropped"][0]["reason"]


def test_evidence_that_is_not_in_the_material_does_not_prove_a_claim(monkeypatch):
    """The checker says "belegt" and quotes something nobody said. The entry
    goes into the second check and, quoted the same way again, is dropped."""
    _stub(monkeypatch, GOOD, evidence={"10.5": "Der Rat richtet ein Winterquartier in der Gaußstraße ein, das steht fest."})
    out = sh.build(_data())
    assert [p["item_number"] for p in out["items"]] == ["4", "8.2"]
    assert "evidence not in the material" in out["dropped"][0]["reason"]


@pytest.mark.parametrize("headline", [
    "Grundgebühr steigt auf 83 Euro",      # a number the chosen texts do not have
    "Rat beschließt Winterquartier",       # a decision none of the first entries has
])
def test_a_headline_beyond_the_chosen_texts_falls_back_to_their_labels(monkeypatch, headline):
    _stub(monkeypatch, GOOD, choice={"auswahl": [3, 1], "ueberschrift": headline})
    out = sh.build(_data())
    assert out["headline"] == "Winterquartier und Haushalt"


# ----------------------------------------------------------------- the mail

@pytest.fixture()
def stores(tmp_path):
    council, accounts = CouncilStore(tmp_path / "council.sqlite"), Store(tmp_path / "ratslotse.sqlite")
    council.save_session(CouncilSession(4712, "Rat", "2026-11-30", "18:00", "PFL", agenda_items=[
        AgendaItem(f"Ö {nr}", title) for nr, title in AGENDA.items()]))
    yield council, accounts
    council.close()
    accounts.close()


def _report(council, ranks: tuple[int | None, ...] = (None, 1, 2)) -> None:
    council.save_session_report(4712, "Müllgebühren steigen", [
        {"item_number": nr, "label": label, "text": text, "rank": rank}
        for (nr, label, text), rank in zip(GOOD, ranks, strict=True)], sh.VERSION, sh.MODEL)


def _account(accounts, email: str) -> int:
    owner = accounts.create_web_user(email=email, password_hash="x", role="user", status="active",
                                     display_name=None)
    accounts.subscribe(owner, "Rat")
    return owner


def test_the_report_is_queued_once_per_account_and_session(stores):
    council, accounts = stores
    _report(council)
    wants, muted = _account(accounts, "a@example.org"), _account(accounts, "b@example.org")
    accounts.set_notify_prefs(muted, {notify.N9_SITZUNGSBERICHT: False})
    _account_without_subscription = accounts.create_web_user(
        email="c@example.org", password_hash="x", role="user", status="active", display_name=None)

    assert mail.notify_subscribers(council, accounts, 4712) == 1
    assert mail.notify_subscribers(council, accounts, 4712) == 0  # a second run
    post = accounts.due_notifications(wants, "2999-01-01")
    assert [p["kind"] for p in post] == ["n9_session_report"]
    assert post[0]["url"] == "/council?tab=sessions&ksinr=4712"
    assert not accounts.due_notifications(_account_without_subscription, "2999-01-01")

    # Switched off leaves no marker: switched on later, the report still comes.
    assert not accounts.due_notifications(muted, "2999-01-01")
    accounts.set_notify_prefs(muted, {notify.N9_SITZUNGSBERICHT: True})
    assert mail.notify_subscribers(council, accounts, 4712) == 1


def test_only_the_first_report_of_an_account_introduces_itself(stores):
    council, accounts = stores
    _report(council)
    old, new = _account(accounts, "a@example.org"), _account(accounts, "b@example.org")
    accounts.mark_evening_notice(notify.N9_SITZUNGSBERICHT, "4700", old)  # had a report before

    assert mail.notify_subscribers(council, accounts, 4712) == 2
    assert mail.INTRO_MARKE not in accounts.due_notifications(old, "2999-01-01")[0]["body_html"]
    assert mail.INTRO_MARKE in accounts.due_notifications(new, "2999-01-01")[0]["body_html"]


def test_a_report_without_a_short_version_is_not_sent(stores):
    council, accounts = stores
    _report(council, ranks=(None, 1, None))
    _account(accounts, "a@example.org")
    assert mail.notify_subscribers(council, accounts, 4712) == 0


def test_the_mail_escapes_what_the_model_wrote_and_carries_the_counted_votes(stores):
    council, _ = stores
    report = {"headline": "Müllgebühren steigen", "items": [
        {"item_number": "8.2", "label": "Müllgebühren", "rank": 1,
         "text": "Die SPD stimmte zu <a href='https://example.org'>hier</a>."},
        {"item_number": "9.1", "label": "Radweg", "rank": 2, "text": "Der Antrag fand keine Mehrheit."}]}
    results = [{**r, "ksinr": 4712} for r in RESULTS.values()]
    _, html, _, _ = mail.compose(council.get_session(4712) | {"ksinr": 4712}, report,
                                 council.agenda_items(4712), results, [])
    assert "<a href='https://example.org'>" not in html and "&lt;a href=" in html
    # The marker of each entry is the result of ITS item: accepted with the
    # counted votes at 8.2, rejected at 9.1.
    first, second = html.index("Müllgebühren</b>"), html.index("Radweg</b>")
    assert first < html.index("Angenommen") < html.index("5 dagegen · 9 Enthaltungen") < second
    assert second < html.index("Abgelehnt")


# ------------------------------------------------------------ the page

def test_heute_reads_the_latest_report_and_none_before_the_window(stores):
    council, _ = stores
    _report(council)
    assert council.latest_session_report("2026-12-01") is None
    found = council.latest_session_report("2026-11-30")
    assert (found["ksinr"], found["committee"], found["session_date"]) == (4712, "Rat", "2026-11-30")
    assert found["first"] is True
    assert [p["label"] for p in found["items"]] == [label for _, label, _ in GOOD]

    council.save_session(CouncilSession(4715, "Rat", "2026-12-21", "18:00", "PFL", agenda_items=[]))
    council.save_session_report(4715, "Haushalt beschlossen", [], sh.VERSION, sh.MODEL)
    later = council.latest_session_report("2026-11-30")
    assert (later["ksinr"], later["first"]) == (4715, False)


@pytest.mark.parametrize("text, parties", [
    ("Die SPD-Fraktion und die Grünen stimmten zu, Volt nicht.", ["SPD", "Grünen", "Volt"]),
    ("Das Voltmeter an der linken Spur misst für Oldenburg.", []),
])
def test_party_names_are_cut_out_and_the_parts_stay_the_text(text, parties):
    parts = session_report.party_parts(text)
    assert "".join(p["text"] for p in parts) == text
    assert [p["text"] for p in parts if p["party"]] == parties
