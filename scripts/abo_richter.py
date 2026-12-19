"""The gold judge on a subscription instead of per call.

The fact judge of the gold runs (``eval_deep_gold._judge``) costs about 2.5 ct
per case through the API. A loop that measures a wider set several times per
round pays that hundreds of times. The Antigravity CLI (``agy``) answers a
single prompt without a terminal (``agy -p``) on the account that is signed in
on this machine — a flat subscription with a weekly quota, no bill per call.

    COUNCIL_GOLD_JUDGE_MODEL=agy:claude-opus-5-5-medium python scripts/eval_ask_gold.py …
    python scripts/messstand.py ask --label … --richter abo

    python scripts/abo_richter.py modelle
    python scripts/abo_richter.py eichen --modell claude-opus-5-5-medium <ergebnisdatei> …

``eichen`` judges stored answers again and compares fact by fact with the
verdicts in the file. A judge that is not the one the old numbers came from is
a different instrument: calibrate first, and never compare a run of one judge
with a run of the other.

What the CLI is not: an API. It is an agent with tools and a long system
prompt of its own, there is no temperature, and it runs only where someone has
signed in — on a notebook, never on the server. So it runs in an empty
directory inside its sandbox, and every conversation it saves is deleted again
right after the answer.

Only public council data and our own gold facts go through here. Never route a
prompt with user input this way: a consumer subscription is not covered by the
provider rules in ``kern/llm.py``.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PREFIX = "agy:"
DEFAULT_MODEL = "claude-opus-5-5-medium"
# The agent gets a directory with nothing in it: no repo to read, no file to
# change. A judge that goes looking for evidence outside the report would
# judge something else than the reader sees.
EMPTY_DIR = Path.home() / ".cache" / "ratslotse" / "agy-leer"


class AboFehler(RuntimeError):
    """The CLI is missing, not signed in, out of quota or gave no answer."""


def binary() -> str:
    found = shutil.which("agy")
    if not found:
        raise AboFehler("`agy` (Antigravity CLI) ist nicht installiert oder nicht im PATH.")
    return found


def _run(args: list[str], timeout: float) -> subprocess.CompletedProcess:
    EMPTY_DIR.mkdir(parents=True, exist_ok=True)
    try:
        return subprocess.run([binary(), *args], cwd=EMPTY_DIR, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise AboFehler(f"agy hat nach {timeout:.0f} s nicht geantwortet.") from exc


def forget(conversation_id: str) -> None:
    """Delete one saved conversation — ours, by its id. Failing is harmless."""
    try:
        _run(["conversations", "clean", "-y", conversation_id], timeout=60)
    except AboFehler:
        pass


def ask(prompt: str, model: str = DEFAULT_MODEL, timeout: float = 300.0) -> str:
    """One prompt, one answer as text.

    Raises ``AboFehler`` on anything but a clean answer — including a turn in
    which the agent used tools instead of answering: the judge reads the
    report it was given and nothing else."""
    proc = _run(["-p", prompt, "--model", model, "--output-format", "json", "--sandbox",
                 "--disable-slash-commands", "--print-timeout", f"{int(timeout)}s"],
                timeout=timeout + 30)
    try:
        data = json.loads(proc.stdout)
    except ValueError as exc:
        hint = (proc.stderr or proc.stdout or "").strip()[-300:]
        raise AboFehler(f"agy gab kein JSON zurück (Exit {proc.returncode}): {hint}") from exc
    if data.get("conversation_id"):
        forget(data["conversation_id"])
    if data.get("status") != "SUCCESS" or not (data.get("response") or "").strip():
        raise AboFehler(f"agy: {data.get('status')} — {str(data.get('error') or data)[:300]}")
    if int(data.get("num_turns") or 1) > 1:
        raise AboFehler("agy hat Werkzeuge benutzt statt nur zu urteilen.")
    return data["response"]


def quota() -> str:
    return _run(["usage"], timeout=60).stdout.strip()


# ── Calibration ─────────────────────────────────────────────────────────────

def _stored(paths: list[Path]) -> list[dict]:
    """Every stored answer that carries a verdict: id, text, old verdict."""
    out = []
    for path in paths:
        data = json.loads(path.read_text(encoding="utf-8"))
        for e in data.get("cases") or []:
            text = e.get("antwort") or e.get("bericht") or ""
            if text and (e.get("urteil") or {}).get("pflicht"):
                out.append({"file": path.name, "id": e["id"], "text": text,
                            "urteil": e["urteil"], "judge": data.get("judge")})
    return out


def compare(case: dict, old: dict, new: dict) -> dict:
    """Fact by fact: where do two verdicts on the same text agree?"""
    facts = [p["id"] for p in case["pflicht"]
             if p["id"] in (old.get("pflicht") or {}) and p["id"] in (new.get("pflicht") or {})]
    claims = [v["id"] for v in case["verboten"]
              if v["id"] in (old.get("verboten") or {}) and v["id"] in (new.get("verboten") or {})]
    stricter = [f for f in facts if old["pflicht"][f].get("ok") and not new["pflicht"][f].get("ok")]
    milder = [f for f in facts if not old["pflicht"][f].get("ok") and new["pflicht"][f].get("ok")]
    claims_differ = [c for c in claims if bool(old["verboten"][c].get("verstoss"))
                     != bool(new["verboten"][c].get("verstoss"))]
    return {"facts": len(facts), "stricter": stricter, "milder": milder,
            "claims": len(claims), "claims_differ": claims_differ}


def calibrate(paths: list[Path], model: str, parallel: int = 3) -> dict:
    from scripts import eval_deep_gold as gold

    cases = {c["id"]: c for c in json.loads(
        (ROOT / "eval" / "cases_deep_gold.json").read_text(encoding="utf-8"))}
    stored = [s for s in _stored(paths) if s["id"] in cases]
    gold.JUDGE_MODEL = PREFIX + model

    def one(s: dict) -> dict:
        case = cases[s["id"]]
        start = time.time()
        try:
            new = gold._judge(case, s["text"])
        except (AboFehler, ValueError) as exc:
            return {**s, "fehler": str(exc)[:200]}
        old_score, new_score = gold._bewerten(case, s["urteil"]), gold._bewerten(case, new)
        return {"file": s["file"], "id": s["id"], "sekunden": round(time.time() - start, 1),
                "neu": new, "vergleich": compare(case, s["urteil"], new),
                "abdeckung_alt": old_score["abdeckung"], "abdeckung_neu": new_score["abdeckung"],
                "bestanden_alt": old_score["bestanden"], "bestanden_neu": new_score["bestanden"]}

    with ThreadPoolExecutor(max_workers=parallel) as pool:
        rows = list(pool.map(one, stored))
    good = [r for r in rows if "vergleich" in r]
    facts = sum(r["vergleich"]["facts"] for r in good)
    stricter = sum(len(r["vergleich"]["stricter"]) for r in good)
    milder = sum(len(r["vergleich"]["milder"]) for r in good)
    return {
        "modell": model, "texte": len(good), "fehler": len(rows) - len(good),
        "fakten": facts, "strenger": stricter, "milder": milder,
        "gleich": round((facts - stricter - milder) / facts, 3) if facts else None,
        "verbote": sum(r["vergleich"]["claims"] for r in good),
        "verbote_anders": sum(len(r["vergleich"]["claims_differ"]) for r in good),
        "abdeckung_alt": round(sum(r["abdeckung_alt"] for r in good) / len(good), 3) if good else None,
        "abdeckung_neu": round(sum(r["abdeckung_neu"] for r in good) / len(good), 3) if good else None,
        "bestanden_anders": sum(1 for r in good if r["bestanden_alt"] != r["bestanden_neu"]),
        "sekunden_je_text": round(sum(r["sekunden"] for r in good) / len(good), 1) if good else None,
        "zeilen": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    sub = parser.add_subparsers(dest="befehl", required=True)
    sub.add_parser("modelle", help="Modelle und Kontingent des angemeldeten Kontos")
    eichen = sub.add_parser("eichen", help="gespeicherte Antworten neu urteilen und vergleichen")
    eichen.add_argument("dateien", nargs="+", type=Path)
    eichen.add_argument("--modell", default=DEFAULT_MODEL)
    eichen.add_argument("--parallel", type=int, default=3)
    eichen.add_argument("--aus", type=Path, help="alle Zeilen als JSON hierhin")
    args = parser.parse_args()

    try:
        if args.befehl == "modelle":
            print(_run(["models"], timeout=60).stdout.strip())
            print(quota())
            return
        before = quota()
        result = calibrate(args.dateien, args.modell, args.parallel)
    except AboFehler as exc:
        raise SystemExit(str(exc)) from exc
    if args.aus:
        args.aus.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Richter {args.modell}: {result['texte']} Texte, {result['fehler']} Fehler, "
          f"{result['sekunden_je_text']} s je Text")
    print(f"  Pflichtfakten: {result['fakten']}, gleich geurteilt {result['gleich']:.1%} "
          f"(strenger {result['strenger']}, milder {result['milder']})")
    print(f"  Verbote: {result['verbote']}, anders {result['verbote_anders']}")
    print(f"  Abdeckung im Mittel: {result['abdeckung_alt']:.1%} → {result['abdeckung_neu']:.1%}; "
          f"bestanden/durchgefallen kippt bei {result['bestanden_anders']} Texten")
    for row in result["zeilen"]:
        if "fehler" in row:
            print(f"  FEHLER {row['id']}: {row['fehler']}")
    print("Kontingent vorher:\n" + before + "\nnachher:\n" + quota())


if __name__ == "__main__":
    main()
