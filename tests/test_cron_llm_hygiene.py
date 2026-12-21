"""Two-way AST guard for non-interactive cron LLM calls in ``council/``.

Enforces:
1. Every public (non-user-input) ``chat_complete`` call site outside
   ``LIVE_OR_INTERACTIVE_PUBLIC`` uses ``_tarif="flex"`` and sends a static
   ``system`` message first (prompt-cache-friendly layout).
2. Every entry in ``LIVE_OR_INTERACTIVE_PUBLIC`` still exists as a non-flex
   public call site (so obsolete exemptions fail loudly).
3. No user-input call site (``llm.nutzereingabe(feature)``) ever passes
   ``_tarif="flex"``.
"""
from __future__ import annotations

import ast
from pathlib import Path

from kern import llm

REPO = Path(__file__).resolve().parent.parent
COUNCIL_DIR = REPO / "council"

#: Public features that MUST stay on the normal tier (live latency or
#: synchronous on-demand web requests). ``template_dossier_abruf`` shares a
#: conditional ``**extra`` dict with ``template_dossier`` (``batch=False`` on
#: the web path), so it is checked via its call path rather than listed here.
LIVE_OR_INTERACTIVE_PUBLIC: frozenset[str] = frozenset({
    "livestream_transcript",
    "live_top_tracker",
    "live_agenda_changes",
    "live_claim_detect",
    "live_claim_check",
    "live_claim_confirm",
    "page_questions",
})


def _dict_has_flex_tarif(node: ast.AST) -> bool:
    for sub in ast.walk(node):
        if isinstance(sub, ast.Dict):
            for k, v in zip(sub.keys, sub.values, strict=False):
                if (isinstance(k, ast.Constant) and k.value == "_tarif"
                        and isinstance(v, ast.Constant) and v.value == "flex"):
                    return True
    return False


def _node_has_system_role(node: ast.AST) -> bool:
    for sub in ast.walk(node):
        if isinstance(sub, ast.Dict):
            for k, v in zip(sub.keys, sub.values, strict=False):
                if (isinstance(k, ast.Constant) and k.value == "role"
                        and isinstance(v, ast.Constant) and v.value == "system"):
                    return True
    return False


def _call_name(call: ast.Call) -> str:
    if isinstance(call.func, ast.Name):
        return call.func.id
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    return ""


def _resolve_feature(rel_path: str, call: ast.Call) -> tuple[str, bool] | None:
    for kw in call.keywords:
        if kw.arg != "_feature":
            continue
        if isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
            feat = kw.value.value
            return feat, llm.nutzereingabe(feat)
        if rel_path.startswith("council/cities/") and ast.unparse(kw.value) == "ann.feature":
            return "cities_*", False
        if rel_path == "council/plan_judge.py" and ast.unparse(kw.value) == "feature":
            return "plan_key_points", False
    return None


def _has_flex_tarif(call: ast.Call, enclosing_fn: ast.AST | None) -> bool:
    for kw in call.keywords:
        if kw.arg == "_tarif" and isinstance(kw.value, ast.Constant) and kw.value.value == "flex":
            return True
        if kw.arg is None and enclosing_fn is not None and _dict_has_flex_tarif(enclosing_fn):
            return True
    return False


def _has_system_message(call: ast.Call, enclosing_fn: ast.AST | None) -> bool:
    for kw in call.keywords:
        if kw.arg != "messages":
            continue
        if _node_has_system_role(kw.value):
            return True
        if isinstance(kw.value, ast.Name) and enclosing_fn is not None:
            return _node_has_system_role(enclosing_fn)
    return False


def _scan_calls() -> list[dict]:
    found: list[dict] = []
    for path in sorted(COUNCIL_DIR.rglob("*.py")):
        rel = path.relative_to(REPO).as_posix()
        src = path.read_text(encoding="utf-8")
        if "chat_complete" not in src:
            continue
        tree = ast.parse(src, filename=rel)
        parents: dict[ast.AST, ast.AST] = {}
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                parents[child] = parent
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and _call_name(node) == "chat_complete"):
                continue
            cur: ast.AST | None = parents.get(node)
            enclosing_fn: ast.AST | None = None
            while cur is not None:
                if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    enclosing_fn = cur
                    break
                cur = parents.get(cur)
            resolved = _resolve_feature(rel, node)
            if resolved is None:
                continue
            feat, is_user = resolved
            found.append({
                "where": f"{rel}:{node.lineno}",
                "feature": feat,
                "is_user": is_user,
                "flex": _has_flex_tarif(node, enclosing_fn),
                "system": _has_system_message(node, enclosing_fn),
            })
    return found


def test_cron_llm_calls_use_flex_and_system_prompt():
    calls = _scan_calls()
    assert len(calls) >= 35, f"Unexpectedly few chat_complete sites found: {len(calls)}"

    user_with_flex = [c for c in calls if c["is_user"] and c["flex"]]
    assert not user_with_flex, (
        "User-input features must NEVER pass _tarif='flex' (no ZDR on flex): "
        + ", ".join(f"{c['where']} ({c['feature']})" for c in user_with_flex)
    )

    missing_flex = [
        c for c in calls
        if not c["is_user"] and c["feature"] not in LIVE_OR_INTERACTIVE_PUBLIC and not c["flex"]
    ]
    assert not missing_flex, (
        "Public cron LLM calls must pass _tarif='flex' (or be listed in "
        "LIVE_OR_INTERACTIVE_PUBLIC with a reason): "
        + ", ".join(f"{c['where']} ({c['feature']})" for c in missing_flex)
    )

    missing_system = [
        c for c in calls
        if not c["is_user"] and c["feature"] not in LIVE_OR_INTERACTIVE_PUBLIC and not c["system"]
    ]
    assert not missing_system, (
        "Public cron LLM calls must send a static 'system' message first for "
        "prompt caching (or be listed in LIVE_OR_INTERACTIVE_PUBLIC): "
        + ", ".join(f"{c['where']} ({c['feature']})" for c in missing_system)
    )


def test_live_or_interactive_public_exemptions_are_still_needed():
    calls = _scan_calls()
    observed_non_flex_public = {
        c["feature"] for c in calls if not c["is_user"] and not c["flex"]
    }
    stale = sorted(LIVE_OR_INTERACTIVE_PUBLIC - observed_non_flex_public)
    assert not stale, (
        "LIVE_OR_INTERACTIVE_PUBLIC lists features that are no longer non-flex "
        f"public chat_complete calls — remove them: {stale}"
    )
