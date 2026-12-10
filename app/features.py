"""Fact resolution: event fields, built-in facts and history features (RL 1.5-1.6, 2).

All values are computed from the pre-event state. History holds every valid,
non-duplicate event already processed in this night, in seq order, whatever
decision it got. Events are stored projected to their listed fields only.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from .keywords import BUILTINS, EVENT_FIELDS, FEATURES, MONEY_OUT, Feature
from .rules import MISSING, strict_equal


def get_path(obj: Any, path: str) -> Any:
    cur = obj
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return MISSING
        cur = cur[part]
    return MISSING if cur is None else cur


def _passes(ev: dict, filt) -> bool:
    if filt is None:
        return True
    path, op, value = filt
    v = get_path(ev, path)
    if op == "is_missing":
        return v is MISSING
    if v is MISSING:
        return False
    if op == "eq":
        return strict_equal(v, value)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return False
    return v >= value if op == "gte" else v <= value


def _dkey(v: Any):
    """Hashable, type-tagged key so values of different JSON types differ."""
    if isinstance(v, bool):
        return ("bool", v)
    if isinstance(v, (int, float)):
        return ("number", v)
    if isinstance(v, str):
        return ("string", v)
    return ("other", repr(v))


def compute_feature(f: Feature, ev: dict, t: int, history: list) -> Any:
    """history: list of (seq, type, ts_epoch, projected_event) in seq order."""
    key = get_path(ev, f.key)
    if key is MISSING:
        return None
    lo = t - f.window * 60 if f.window else None
    cands = []
    for _seq, typ, hts, h in history:
        if typ not in f.types:
            continue
        if lo is not None and not (lo <= hts <= t):
            continue
        hk = get_path(h, f.key)
        if hk is MISSING or not strict_equal(hk, key):
            continue
        if not _passes(h, f.filt):
            continue
        cands.append((hts, h))
    if f.inc and ev.get("type") in f.types and _passes(ev, f.filt):
        cands.append((t, ev))
    if f.agg == "count":
        return len(cands)
    if f.agg == "sum":
        total = 0
        for _, h in cands:
            a = get_path(h, "amount")
            if a is not MISSING and not isinstance(a, bool) and isinstance(a, (int, float)):
                total += a
        return total
    if f.agg == "max":
        vals = [get_path(h, "amount") for _, h in cands]
        vals = [a for a in vals if a is not MISSING and not isinstance(a, bool)
                and isinstance(a, (int, float))]
        return max(vals) if vals else None
    if f.agg == "distinct":
        seen = set()
        for _, h in cands:
            v = get_path(h, f.field)
            if v is not MISSING:
                seen.add(_dkey(v))
        return len(seen)
    if not cands:
        return None
    hts, h = cands[-1]  # latest earlier qualifying event (history is in seq order)
    if f.agg == "latest":
        v = get_path(h, f.field)
        return None if v is MISSING else v
    return (t - hts) // 60  # since: whole minutes, rounded down


class FactReader:
    """Lazily computes and memoizes facts for one money-out event."""

    def __init__(self, ev: dict, t: int, session) -> None:
        self.ev, self.t, self.s = ev, t, session
        self.cache: dict = {}

    def get(self, name: str) -> Any:
        if name not in self.cache:
            self.cache[name] = self._compute(name)
        return self.cache[name]

    def value(self, name: str) -> Any:
        v = self.get(name)
        return None if v is MISSING else v

    def _compute(self, name: str) -> Any:
        ev, s = self.ev, self.s
        if name in EVENT_FIELDS:
            return get_path(ev, name[len("event."):])
        if name in FEATURES:
            v = compute_feature(FEATURES[name], ev, self.t, s.history)
            return MISSING if v is None else v
        if name not in BUILTINS:
            return MISSING  # anything the keyword table does not define
        typ = ev.get("type")
        is_out = typ in MONEY_OUT
        is_tr = typ == "TRANSFER"
        if name == "account.balance":
            return s.balances.get(ev.get("account_id"), MISSING) if is_out else MISSING
        if name == "txn.hour":
            return int(ev["ts"][11:13]) if is_out else MISSING
        if name == "txn.geo_is_home":
            geo = get_path(ev, "geo")
            home = get_path(ev, "customer.home_geo")
            if not is_out or geo is MISSING or home is MISSING:
                return MISSING  # e.g. CARD_TXN / BILL_PAY carry no geo
            return geo == home
        if name == "txn.amount_pct_of_monthly_avg":
            amt = get_path(ev, "amount")
            avg = get_path(ev, "customer.avg_monthly_out")
            if not is_out or amt is MISSING or avg is MISSING:
                return MISSING
            return (amt * 100) // max(1, avg)
        if not is_tr:
            return MISSING  # counterparty.* facts are transfers only
        if name == "counterparty.is_new":
            return ev["counterparty"].get("first_seen") is None
        if name == "counterparty.first_seen_days":
            fs = ev["counterparty"].get("first_seen")
            if fs is None:
                return MISSING
            return (date.fromisoformat(ev["ts"][:10]) - date.fromisoformat(fs)).days
        if name == "counterparty.confirmed_fraud":
            return get_path(ev, "counterparty.account_id") in s.confirmed_fraud
        if name == "counterparty.mins_since_beneficiary_add":
            cust = get_path(ev, "customer.id")
            payee = get_path(ev, "counterparty.account_id")
            last = None
            for _seq, typ2, hts, h in s.history:
                if (typ2 == "BENEFICIARY_ADD" and get_path(h, "customer.id") == cust
                        and get_path(h, "beneficiary.account_id") == payee):
                    last = hts
            return MISSING if last is None else (self.t - last) // 60
        return MISSING
