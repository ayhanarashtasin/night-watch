"""Strict request validation with the exact error codes of PS 8.4.

Each invalid grader event has exactly one problem. Absent or null required field
-> MISSING_FIELD; wrong type / impossible value -> INVALID_FIELD.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime
from typing import Any, Optional

from .keywords import (AGE_BANDS, DECISIONS, ENTRY_MODES, ENVELOPE, EVENT_TYPES, MONEY_IN, MONEY_OUT,
                       NESTED_FIELDS, RAILS, REASONS, SEGMENTS, TYPE_FIELDS, VERDICTS)

# ASCII digits only, used with fullmatch (so a trailing "\n" or non-ASCII digits never pass)
TS_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\+06:00")
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class ApiError(Exception):
    def __init__(self, status: int, code: str) -> None:
        super().__init__(code)
        self.status, self.code = status, code


def _bad(code: str = "INVALID_FIELD", status: int = 400):
    raise ApiError(status, code)


def parse_json(raw: bytes) -> dict:
    def _no_const(_c):
        raise ValueError("non-standard JSON constant")
    try:
        obj = json.loads(raw, parse_constant=_no_const)
    except Exception:
        _bad("MALFORMED_JSON")
    if not isinstance(obj, dict):
        _bad("MALFORMED_JSON")
    return obj


def is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def valid_ts(v: Any) -> bool:
    if not isinstance(v, str) or not TS_RE.fullmatch(v):
        return False
    try:
        datetime.strptime(v[:19], "%Y-%m-%dT%H:%M:%S")
        datetime.fromisoformat(v)   # the exact parser used later by ts_epoch
        return True
    except ValueError:
        return False


def valid_date(v: Any) -> bool:
    if not isinstance(v, str) or not DATE_RE.fullmatch(v):
        return False
    try:
        date.fromisoformat(v)
        return True
    except ValueError:
        return False


def ts_epoch(ts: str) -> int:
    """Seconds since epoch for a +06:00 timestamp (all event times share that offset)."""
    return int(datetime.fromisoformat(ts).timestamp())


def _req(obj: dict, key: str) -> Any:
    if key not in obj or obj[key] is None:
        _bad("MISSING_FIELD")
    return obj[key]


def _str(obj: dict, key: str) -> str:
    v = _req(obj, key)
    if not isinstance(v, str):
        _bad()
    return v


def _int(obj: dict, key: str, minimum: Optional[int] = None) -> int:
    v = _req(obj, key)
    if not is_int(v) or (minimum is not None and v < minimum):
        _bad()
    return v


def _enum(obj: dict, key: str, allowed) -> str:
    v = _req(obj, key)
    if not isinstance(v, str) or v not in allowed:
        _bad()
    return v


def _obj(obj: dict, key: str) -> dict:
    v = _req(obj, key)
    if not isinstance(v, dict):
        _bad()
    return v


def validate_envelope(p: dict) -> None:
    for k in ENVELOPE:
        _req(p, k)
    if not isinstance(p["session_id"], str):
        _bad()
    if not is_int(p["seq"]) or p["seq"] < 1:
        _bad()
    if not isinstance(p["type"], str):
        _bad()
    if p["type"] not in EVENT_TYPES:
        _bad("UNKNOWN_TYPE")
    if not valid_ts(p["ts"]) or not valid_ts(p["received_at"]):
        _bad()
    if ts_epoch(p["received_at"]) < ts_epoch(p["ts"]):
        _bad()  # received_at is never earlier than ts


def _customer(p: dict) -> dict:
    c = _obj(p, "customer")
    _str(c, "id")
    _enum(c, "segment", SEGMENTS)
    _enum(c, "age_band", AGE_BANDS)
    _int(c, "account_age_days", 0)
    _int(c, "last_active_days", 0)
    _int(c, "avg_monthly_out", 0)
    _str(c, "home_geo")
    return c


def _ruleset(rs: Any) -> None:
    if not isinstance(rs, dict):
        _bad()
    _str(rs, "version")
    d = _obj(rs, "default")
    _enum(d, "decision", DECISIONS)
    _enum(d, "reason", REASONS)
    rules = _req(rs, "rules")
    if not isinstance(rules, list):
        _bad()
    for r in rules:
        if not isinstance(r, dict):
            _bad()
        _str(r, "id")
        _int(r, "priority")
        if not isinstance(_req(r, "enabled"), bool):
            _bad()
        _str(r, "text")


def _memo(p: dict) -> None:
    if p.get("memo") is not None and not isinstance(p["memo"], str):
        _bad()


def validate_event(p: dict, session) -> None:
    """Full per-type validation. `session` is None only for a new SESSION_START."""
    t = p["type"]
    if t == "SESSION_START":
        cfg = _obj(p, "config")
        for k in ("night_start", "night_end"):
            if not valid_ts(_req(cfg, k)):
                _bad()
        _int(cfg, "hold_capacity_per_hour", 0)
        _int(cfg, "gap_timeout_ms", 0)
        accts = _req(cfg, "accounts")
        if not isinstance(accts, list):
            _bad()
        for a in accts:
            if not isinstance(a, dict):
                _bad()
            _str(a, "account_id")
            _str(a, "customer_id")
            _int(a, "balance")
        _ruleset(_req(cfg, "rules"))
        return
    if t == "RULES_UPDATE":
        _ruleset(_req(p, "rules"))
        return
    if t == "SESSION_END":
        return
    if t == "ANALYST_VERDICT":
        _int(p, "ref_seq", 1)
        _enum(p, "verdict", VERDICTS)
        return

    cust = _customer(p)
    if t == "LOGIN":
        _str(p, "device_id"); _str(p, "geo")
        if not isinstance(_req(p, "success"), bool):
            _bad()
    elif t == "DEVICE_CHANGE":
        _str(p, "old_device_id"); _str(p, "new_device_id")
    elif t == "PASSWORD_RESET":
        _str(p, "device_id"); _str(p, "method")
    elif t == "BENEFICIARY_ADD":
        b = _obj(p, "beneficiary")
        _str(b, "account_id"); _str(b, "bank"); _str(b, "name")
    elif t == "SIM_SWAP":
        pass
    elif t in MONEY_IN or t in MONEY_OUT:
        acct = _str(p, "account_id")
        _int(p, "amount", 1)
        if t == "SALARY_CREDIT":
            _str(p, "source")
        elif t == "REMITTANCE_IN":
            _str(p, "source_country")
        elif t == "BILL_PAY":
            _str(p, "biller_category")
        elif t == "CARD_TXN":
            _str(p, "card_id")
            m = _obj(p, "merchant")
            _str(m, "id"); _str(m, "category"); _str(m, "country")
            _enum(p, "entry_mode", ENTRY_MODES)
        elif t == "MFS_CASHOUT":
            _str(p, "agent_id"); _str(p, "geo"); _memo(p)
        elif t == "TRANSFER":
            rail = _enum(p, "rail", RAILS)
            _str(p, "device_id"); _str(p, "geo")
            cp = _obj(p, "counterparty")
            _str(cp, "account_id"); _str(cp, "bank"); _str(cp, "name")
            if "first_seen" not in cp:
                _bad("MISSING_FIELD")
            if cp["first_seen"] is not None and not valid_date(cp["first_seen"]):
                _bad()
            _memo(p)
        # Account checks against the night's config.
        owner = session.owner.get(acct)
        if owner is None:
            _bad("UNKNOWN_ACCOUNT")
        if t == "TRANSFER" and rail == "INTERNAL":
            if p["counterparty"]["account_id"] not in session.owner:
                _bad("UNKNOWN_ACCOUNT")
        if owner != cust["id"]:
            _bad()  # the account is always the event customer's own account


def project(p: dict) -> dict:
    """Keep only the fields the PS lists for this event type (others are ignored)."""
    t = p["type"]
    out = {k: p[k] for k in ENVELOPE if k in p}
    for k in TYPE_FIELDS.get(t, ()):
        if k not in p:
            continue
        v = p[k]
        sub = NESTED_FIELDS.get(k)
        if sub and isinstance(v, dict):
            v = {sk: v[sk] for sk in sub if sk in v}
        out[k] = v
    return out


def fingerprint(p: dict) -> str:
    """Identity of a delivery for duplicate detection: listed fields only, without
    received_at (network metadata, never used by rules; see DECISIONS D-03)."""
    proj = project(p)
    proj.pop("received_at", None)
    return json.dumps(proj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
