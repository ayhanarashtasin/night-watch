"""Sessions, sequencing, idempotency and the bank decision pipeline (PS 6, 8, 10).

Concurrency model: one asyncio event loop (single worker). Each session has one
drain task that processes accepted events strictly in seq order; request handlers
only register deliveries and await a shared future. All bank-state mutation for a
session happens inside its drain task, so there are no data races.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from dataclasses import dataclass
from typing import Any, Optional

from . import compiler
from .features import FactReader
from .keywords import MONEY_IN, MONEY_OUT
from .rules import evaluate
from .validator import (ApiError, fingerprint, parse_json, project, ts_epoch,
                        validate_envelope, validate_event)

log = logging.getLogger("nightwatch.engine")

ACK = {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}
COMPILE_BUDGET_S = float(os.getenv("COMPILE_BUDGET_S", "6.5"))
# After a 422 the grader still grades later events against the CORRECT rules (RL 1.8), so a
# failed translation (e.g. rate limit) is retried in the background; a success is installed
# for later events unless a newer RULES_UPDATE has been processed meanwhile.
RECOVER_DELAYS = tuple(float(x) for x in os.getenv("RECOVER_DELAYS_S", "4,20,40").split(",") if x)
RECOVER_BUDGET_S = float(os.getenv("RECOVER_BUDGET_S", "15"))


@dataclass
class Delivery:
    payload: dict
    fp: str
    future: asyncio.Future
    arrival: float


@dataclass
class Hold:
    account: str
    amount: int
    receiver: Optional[str]
    status: str = "OPEN"


def _fmt(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False)


class Session:
    def __init__(self, sid: str, start: dict) -> None:
        cfg = start["config"]
        self.sid = sid
        self.balances: dict = {a["account_id"]: a["balance"] for a in cfg["accounts"]}
        self.owner: dict = {a["account_id"]: a["customer_id"] for a in cfg["accounts"]}
        self.capacity: int = cfg["hold_capacity_per_hour"]
        self.gap_timeout: float = cfg["gap_timeout_ms"] / 1000.0
        self.frozen: set = set()
        self.holds: dict = {}
        self.hold_used: dict = {}
        self.confirmed_fraud: set = set()
        self.history: list = []          # (seq, type, ts_epoch, projected event)
        self.records: dict = {}          # seq -> projected event, processed only
        self.ruleset = compiler.default_only(cfg["rules"])
        self.started = False
        self.ended = False
        # sequencing
        self.next_seq: int = start["seq"]
        self.pending: dict = {}
        self.inflight: dict = {}
        self.cache: dict = {}            # seq -> (fingerprint, (status, body))
        self.drain_task: Optional[asyncio.Task] = None
        self.wake = asyncio.Event()
        self.gap_since: Optional[float] = None
        self.rules_gen = 0               # bumps on every SESSION_START / RULES_UPDATE compile
        self.bg_tasks: set = set()

    # ------------------------------------------------------------ sequencing
    def lookup(self, seq: int):
        if seq in self.cache:
            return self.cache[seq]
        d = self.inflight.get(seq) or self.pending.get(seq)
        return (d.fp, d.future) if d else None

    async def submit(self, seq: int, payload: dict, fp: str, arrival: float):
        fut = asyncio.get_running_loop().create_future()
        self.pending[seq] = Delivery(payload, fp, fut, arrival)
        if self.drain_task is None or self.drain_task.done():
            self.drain_task = asyncio.get_running_loop().create_task(self._drain())
        else:
            self.wake.set()
        return await asyncio.shield(fut)

    async def _drain(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            d = self.pending.pop(self.next_seq, None)
            if d is not None:
                seq = self.next_seq
                self.inflight[seq] = d
                try:
                    result = await self._process(d)
                except Exception:
                    log.exception("processing failed for %s seq %s", self.sid, seq)
                    result = (500, {"error": "INTERNAL_ERROR"})
                self.cache[seq] = (d.fp, result)
                self.inflight.pop(seq, None)
                self.next_seq = seq + 1
                self.gap_since = None
                if not d.future.done():
                    d.future.set_result(result)
                continue
            if not self.pending:
                return
            # next_seq is missing while later events wait: wait at most gap_timeout, counted
            # from when the earliest waiting event arrived (not from when we noticed the gap),
            # so a slow compile or several missing slots in one wave never stack up past 8 s.
            now = loop.time()
            if self.gap_since is None:
                self.gap_since = min(now, min(p.arrival for p in self.pending.values()))
            remaining = self.gap_since + self.gap_timeout - now
            if remaining <= 0:
                lowest = min(self.pending)
                log.info("%s: giving up seq %d..%d", self.sid, self.next_seq, lowest - 1)
                self.next_seq = lowest
                self.gap_since = None
                continue
            self.wake.clear()
            try:
                await asyncio.wait_for(self.wake.wait(), remaining)
            except asyncio.TimeoutError:
                pass

    # ------------------------------------------------------------ processing
    async def _process(self, d: Delivery):
        p = d.payload
        t, seq = p["type"], p["seq"]
        ev = project(p)
        te = ts_epoch(p["ts"])
        status, body = 200, ACK
        if t == "SESSION_START":
            if not self.started:
                self.started = True
                status, body = await self._compile(p["config"]["rules"], d.arrival)
        elif t == "RULES_UPDATE":
            status, body = await self._compile(p["rules"], d.arrival)
        elif t in MONEY_IN:
            body = self._money_in(ev)
        elif t in MONEY_OUT:
            body = self._money_out(ev, te, seq)
        elif t == "ANALYST_VERDICT":
            self._verdict(ev)
        elif t == "SESSION_END":
            self.ended = True
        self.history.append((seq, t, te, ev))
        self.records[seq] = ev
        return status, body

    async def _compile(self, raw: dict, arrival: float):
        self.rules_gen += 1
        gen = self.rules_gen
        try:
            self.ruleset = await compiler.compile_ruleset(raw, arrival + COMPILE_BUDGET_S)
            return 200, ACK
        except Exception as e:  # keep previous ruleset (or default-only after a start)
            log.warning("%s: COMPILATION_FAILED: %s", self.sid, e)
            if RECOVER_DELAYS and getattr(e, "transient", True):
                task = asyncio.get_running_loop().create_task(self._recover(raw, gen))
                self.bg_tasks.add(task)
                task.add_done_callback(self.bg_tasks.discard)
            return 422, {"error": "COMPILATION_FAILED"}

    async def _recover(self, raw: dict, gen: int) -> None:
        loop = asyncio.get_running_loop()
        for delay in RECOVER_DELAYS:
            await asyncio.sleep(delay)
            if self.rules_gen != gen or self.ended:
                return  # a newer ruleset arrived, or the night is over: don't spend quota
            try:
                rs = await compiler.compile_ruleset(raw, loop.time() + RECOVER_BUDGET_S,
                                                    background=True)
            except Exception as e:
                log.warning("%s: background recompile failed: %s", self.sid, e)
                if not getattr(e, "transient", True):
                    return
                continue
            if self.rules_gen == gen and not self.ended:
                self.ruleset = rs  # applies to every event processed from now on
                log.info("%s: ruleset %s recovered in background", self.sid, raw.get("version"))
            return

    def _money_in(self, ev: dict) -> dict:
        acct, amt = ev["account_id"], ev["amount"]
        self.balances[acct] += amt
        return {"decision": "APPROVE", "reason_codes": ["NONE"], "matched_rules": [],
                "actions": [], "balance_after": self.balances[acct],
                "explanation": f"APPROVE: incoming {amt} Taka credited to {acct}."}

    def _early(self, acct: str, code: str, why: str) -> dict:
        return {"decision": "DECLINE", "reason_codes": [code], "matched_rules": [],
                "actions": [], "balance_after": self.balances[acct], "explanation": why}

    def _money_out(self, ev: dict, te: int, seq: int) -> dict:
        acct, amt = ev["account_id"], ev["amount"]
        bal = self.balances[acct]
        if acct in self.frozen:
            return self._early(acct, "ACCOUNT_FROZEN", f"DECLINE: account {acct} is frozen.")
        if bal < amt:
            return self._early(acct, "INSUFFICIENT_FUNDS",
                               f"DECLINE: available balance {bal} is lower than amount {amt}.")
        reader = FactReader(ev, te, self)
        rs = self.ruleset
        facts = {name: reader.value(name) for name in rs.echo}   # every enabled rule's facts
        decision, reasons, matched = evaluate(rs, reader.get)
        ids = [r.id for r in matched]
        fact_txt = ", ".join(f"{k}={_fmt(v)}" for k, v in facts.items())
        if matched:
            why = f"{decision} by {', '.join(ids)} ({', '.join(reasons)})"
        else:
            why = f"{decision} by default ({reasons[0]}); no rule matched"
        if decision == "HOLD":
            hour = ev["ts"][:13]  # Dhaka clock hour of the event
            used = self.hold_used.get(hour, 0)
            if used >= self.capacity:
                decision, reasons = "APPROVE", ["HOLD_CAPACITY_EXCEEDED"]
                why = f"APPROVE: rules said HOLD ({', '.join(ids) or 'default'}) but this hour's hold capacity is used up"
            else:
                self.hold_used[hour] = used + 1
        actions = []
        if decision == "DECLINE" and any(r.decision == "DECLINE" and r.freeze for r in matched):
            self.frozen.add(acct)
            actions = [{"type": "FREEZE", "account_id": acct}]
            why += "; account frozen"
        receiver = None
        if ev["type"] == "TRANSFER" and ev.get("rail") == "INTERNAL":
            receiver = ev["counterparty"]["account_id"]
        if decision == "APPROVE":
            self.balances[acct] -= amt
            if receiver is not None:
                self.balances[receiver] += amt
        elif decision == "HOLD":
            self.balances[acct] -= amt
            self.holds[seq] = Hold(acct, amt, receiver)
        if fact_txt:
            why += f"; facts: {fact_txt}"
        return {"decision": decision, "reason_codes": reasons, "matched_rules": ids,
                "actions": actions, "balance_after": self.balances[acct], "facts": facts,
                "explanation": why + "."}

    def _verdict(self, ev: dict) -> None:
        ref, verdict = ev["ref_seq"], ev["verdict"]
        rec = self.records.get(ref)
        if rec is None:          # future, given up, or never processed: no effect
            return
        if rec["type"] == "TRANSFER" and verdict == "FRAUD":
            self.confirmed_fraud.add(rec["counterparty"]["account_id"])
        h = self.holds.get(ref)
        if h is None or h.status != "OPEN":
            return
        if verdict == "FRAUD":
            self.balances[h.account] += h.amount
            h.status = "RELEASED"
        else:
            if h.receiver is not None:
                self.balances[h.receiver] += h.amount
            h.status = "CAPTURED"


class Engine:
    def __init__(self) -> None:
        self.sessions: dict = {}

    async def handle(self, raw: bytes, arrival: float):
        try:
            p = parse_json(raw)
            validate_envelope(p)
            sid, seq, t = p["session_id"], p["seq"], p["type"]
            s = self.sessions.get(sid)
            if s is None:
                if t != "SESSION_START":
                    raise ApiError(400, "UNKNOWN_SESSION")
                validate_event(p, None)
                s = Session(sid, p)
                self.sessions[sid] = s
                return await s.submit(seq, p, fingerprint(p), arrival)
            fp = fingerprint(p)
            known = s.lookup(seq)
            if known is not None:
                kfp, res = known
                if kfp != fp:
                    raise ApiError(409, "PAYLOAD_MISMATCH")
                if isinstance(res, asyncio.Future):
                    return await asyncio.shield(res)
                return res
            if seq < s.next_seq:
                raise ApiError(409, "STALE_SEQ")
            validate_event(p, s)
            return await s.submit(seq, p, fp, arrival)
        except ApiError as e:
            return e.status, {"error": e.code}
