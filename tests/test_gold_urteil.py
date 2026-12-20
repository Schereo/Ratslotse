"""The acceptance rule of the improvement loop (eval/gold_urteil.py).

A loop that accepts noise, or lets a change through that adds forbidden
claims, optimises the wrong thing without anyone noticing — the verdict is a
number nobody re-reads. These tests hold the rule, not the wording.
"""
from eval import gold_urteil as gv

PARTS = {**{f"o{i}": gv.OPTIMISATION for i in range(12)}, **{f"h{i}": gv.HOLDOUT for i in range(6)}}


def _run(coverage, violations=(), recall=(2, 4)):
    """One run: ``coverage`` maps case id → coverage; the rest is the same everywhere."""
    return [{"id": case_id, "question": "?", "antwort": "wort " * 100,
             "kontext_recall": list(recall), "urteil": {"pflicht": {}},
             "wertung": {"abdeckung": value, "kern": 1.0 if value >= 0.5 else 0.0,
                         "verstoesse": ["X1"] if case_id in violations else [],
                         "bestanden": value >= 0.6}}
            for case_id, value in coverage.items()]


def _flat(value, wobble=0.0):
    return {case_id: value + (wobble if i % 2 else -wobble) for i, case_id in enumerate(PARTS)}


def test_same_code_twice_is_unreadable():
    result = gv.compare([_run(_flat(0.5, 0.2))], [_run(_flat(0.5, -0.2))], PARTS)
    assert result["verdict"] == gv.UNREADABLE


def test_clear_gain_is_accepted():
    result = gv.compare([_run(_flat(0.4, 0.05))], [_run(_flat(0.6, 0.06))], PARTS)
    assert result["verdict"] == gv.ACCEPT
    assert result["parts"][gv.OPTIMISATION]["measures"]["abdeckung"]["signal"] == gv.BETTER


def test_gain_with_more_forbidden_claims_is_rejected():
    result = gv.compare([_run(_flat(0.4, 0.05))], [_run(_flat(0.6, 0.06), violations={"o1"})], PARTS)
    assert result["verdict"] == gv.REJECT


def test_spread_between_baseline_runs_is_slack_for_forbidden_claims():
    base = [_run(_flat(0.4, 0.05)), _run(_flat(0.4, 0.05), violations={"o1", "o2"})]
    cand = [_run(_flat(0.6, 0.06), violations={"o3", "o4"})]
    # Baseline 0 and 2 per run (mean 1, slack 2), candidate 2: within the slack.
    assert gv.compare(base, cand, PARTS)["verdict"] == gv.ACCEPT


def test_gain_that_costs_the_holdout_is_rejected():
    base = {**_flat(0.4, 0.05)}
    cand = {case_id: (value + 0.2 if PARTS[case_id] == gv.OPTIMISATION else value - 0.3)
            for case_id, value in base.items()}
    assert gv.compare([_run(base)], [_run(cand)], PARTS)["verdict"] == gv.REJECT


def test_too_few_cases_never_give_a_signal():
    few = {"o0": 0.2, "o1": 0.2, "h0": 0.2}
    more = {"o0": 0.9, "o1": 0.8, "h0": 0.9}
    assert gv.compare([_run(few)], [_run(more)], PARTS)["verdict"] == gv.UNREADABLE


def test_failures_never_show_a_holdout_case():
    text = gv.failures([_run(_flat(0.2))], PARTS)
    assert "o0" in text and "h0" not in text and "Holdout: 6 von 6" in text


def test_ledger_refuses_what_the_budget_does_not_cover(tmp_path, monkeypatch):
    """Tim approves a budget per loop; a measurement beyond it must stop the loop."""
    import json

    from eval import schleife

    monkeypatch.setattr(schleife, "LEDGERS", tmp_path)
    schleife.start("probe", 1.0, "ask", "Probe")
    run = tmp_path / "ask-a.json"
    run.write_text(json.dumps({"kosten_usd": 0.7, "cases": [{"id": "o0", "antwort": "x"}]}), encoding="utf-8")
    ledger = schleife._read("probe")
    assert schleife.book(ledger, [run]) == 0.7035
    # The same baseline file in the next round costs nothing again.
    assert schleife.book(ledger, [run]) == 0.0
    schleife._write(ledger)
    assert schleife.allowed("probe", 0.25)
    assert not schleife.allowed("probe", 0.35)
