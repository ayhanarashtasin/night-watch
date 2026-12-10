"""Rule evaluation (Rule Language 1.1-1.4). Pure functions, no state mutation."""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Any, Callable

MISSING = object()  # sentinel for "fact missing"; None (JSON null) is treated the same
SEVERITY = {"APPROVE": 0, "HOLD": 1, "DECLINE": 2}


@dataclass(frozen=True)
class Rule:
    id: str
    priority: int
    when: dict
    decision: str
    reason: str
    freeze: bool
    stop: bool


@dataclass(frozen=True)
class Ruleset:
    version: str
    default_decision: str
    default_reason: str
    rules: tuple            # enabled rules only, sorted by (priority, id)
    echo: tuple             # built-in/feature keywords read by enabled rules


def _jtype(v: Any) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, (int, float)):
        return "number"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        return "array"
    if isinstance(v, dict):
        return "object"
    return "other"


def strict_equal(a: Any, b: Any) -> bool:
    """JSON equality where types must match exactly (booleans are not numbers)."""
    ta = _jtype(a)
    if ta != _jtype(b):
        return False
    if ta == "array":
        return len(a) == len(b) and all(strict_equal(x, y) for x, y in zip(a, b))
    if ta == "object":
        return a.keys() == b.keys() and all(strict_equal(a[k], b[k]) for k in a)
    return a == b


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _nfc_lower(s: str) -> str:
    return unicodedata.normalize("NFC", s).lower()


def leaf(fv: Any, op: str, value: Any) -> bool:
    missing = fv is MISSING or fv is None
    if op == "is_missing":
        return missing
    if missing:
        return False  # every other operator, including neq and not_in
    if op == "eq":
        return strict_equal(fv, value)
    if op == "neq":
        return _jtype(fv) == _jtype(value) and not strict_equal(fv, value)
    if op in ("gt", "gte", "lt", "lte"):
        if not (_is_num(fv) and _is_num(value)):
            return False
        if op == "gt":
            return fv > value
        if op == "gte":
            return fv >= value
        if op == "lt":
            return fv < value
        return fv <= value
    if op in ("in", "not_in"):
        if not isinstance(value, list):
            return False
        found = any(strict_equal(fv, x) for x in value)
        return found if op == "in" else not found
    if op == "contains_any":
        if not isinstance(fv, str) or not isinstance(value, list):
            return False
        hay = _nfc_lower(fv)
        return any(isinstance(x, str) and _nfc_lower(x) in hay for x in value)
    return False


def eval_cond(cond: dict, get: Callable[[str], Any]) -> bool:
    if "all" in cond:
        return all(eval_cond(c, get) for c in cond["all"])
    if "any" in cond:
        return any(eval_cond(c, get) for c in cond["any"])
    if "not" in cond:
        return not eval_cond(cond["not"], get)
    return leaf(get(cond["fact"]), cond["op"], cond.get("value"))


def collect_facts(cond: dict, out: list) -> None:
    if "all" in cond or "any" in cond:
        for c in cond.get("all", cond.get("any", [])):
            collect_facts(c, out)
    elif "not" in cond:
        collect_facts(cond["not"], out)
    elif cond.get("fact") not in out:
        out.append(cond.get("fact"))


def combine(matched: list, ruleset: Ruleset) -> tuple[str, list]:
    """Decision and reason codes from matched rules.

    OFFICIAL (organizer clarification, 10 Dec 2026; docs/DECISIONS.md D-01/D-02):
    the strictest matched decision wins (DECLINE > HOLD > APPROVE), and reason_codes
    contains reasons only of the matched rules whose decision is that winning
    decision, in evaluation order (deduplicated, with NONE dropped if another reason
    exists, or ["NONE"] when nothing to report per PS 8.2).
    """
    if not matched:
        return ruleset.default_decision, [ruleset.default_reason]
    decision = max((r.decision for r in matched), key=SEVERITY.__getitem__)
    reasons: list = []
    for r in matched:
        if r.decision == decision and r.reason not in reasons:
            reasons.append(r.reason)
    if len(reasons) > 1 and "NONE" in reasons:
        reasons.remove("NONE")
    return decision, reasons


def evaluate(ruleset: Ruleset, get: Callable[[str], Any]) -> tuple[str, list, list]:
    matched = []
    for rule in ruleset.rules:
        if eval_cond(rule.when, get):
            matched.append(rule)
            if rule.stop:
                break
    decision, reasons = combine(matched, ruleset)
    return decision, reasons, matched
