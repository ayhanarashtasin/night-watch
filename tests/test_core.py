"""Synthetic tests (NOT official fixtures) for operators, features, pipeline, ordering."""
import asyncio
import json

from conftest import STUB, run

from app.features import compute_feature
from app.keywords import FEATURES
from app.rules import MISSING, leaf

CUST = {"id": "C-1", "segment": "SALARIED", "age_band": "26-35", "account_age_days": 100,
        "last_active_days": 1, "avg_monthly_out": 30000, "home_geo": "Dhaka"}
CUST2 = dict(CUST, id="C-2")


def ts(h, m, s=0):
    return f"2026-12-10T{h:02d}:{m:02d}:{s:02d}+06:00"


def start(sid, rules=None, cap=2, balances=(("A-1", "C-1", 10000), ("A-2", "C-2", 5000))):
    return {"session_id": sid, "seq": 1, "type": "SESSION_START", "ts": ts(22, 0),
            "received_at": ts(22, 0),
            "config": {"night_start": ts(22, 0), "night_end": "2026-12-11T04:00:00+06:00",
                       "hold_capacity_per_hour": cap, "gap_timeout_ms": 1500,
                       "accounts": [{"account_id": a, "customer_id": c, "balance": b}
                                    for a, c, b in balances],
                       "rules": {"version": "T", "default": {"decision": "APPROVE", "reason": "NONE"},
                                 "rules": rules or []}}}


def transfer(sid, seq, t, amount, cp="X-9", rail="NPSB", first_seen=None, acct="A-1", cust=CUST):
    return {"session_id": sid, "seq": seq, "type": "TRANSFER", "ts": t, "received_at": t,
            "customer": cust, "account_id": acct, "amount": amount, "rail": rail,
            "device_id": "D-1", "geo": "Dhaka",
            "counterparty": {"account_id": cp, "bank": "B", "name": "N", "first_seen": first_seen}}


def rule(rid, text, prio=10, enabled=True):
    return {"id": rid, "priority": prio, "enabled": enabled, "text": text}


async def post(client, ev):
    r = await client.post("/decide", content=json.dumps(ev))
    return r.status_code, r.json()


# ------------------------------------------------------------------ operators
def test_operator_truth_table():
    assert leaf(None, "neq", "BD") is False
    assert leaf(MISSING, "not_in", ["BD"]) is False
    assert leaf(None, "is_missing", None) is True
    assert leaf(True, "eq", 1) is False and leaf(True, "neq", 1) is False
    assert leaf(True, "gt", 0) is False
    assert leaf("7000", "eq", 7000) is False
    assert leaf("DHAKA", "eq", "Dhaka") is False
    assert leaf("DHAKA", "contains_any", ["dhaka"]) is True
    assert leaf("", "is_missing", None) is False and leaf("", "contains_any", [""]) is True
    assert leaf(7, "in", ["7", 7]) is True and leaf(7, "not_in", ["7"]) is True
    assert leaf(7, "in", []) is False and leaf(7, "not_in", []) is True
    assert leaf(50000, "gte", 50000) is True and leaf(50000, "gt", 50000) is False
    assert leaf(2 ** 40, "gt", 2 ** 33) is True
    assert leaf("Café", "contains_any", ["CAFÉ"]) is True  # NFC + lower


# ------------------------------------------------------------------ features
def _h(seq, typ, t, **kw):
    ev = {"type": typ, "ts": t, "account_id": "A-1", "customer": {"id": "C-1"}}
    ev.update(kw)
    from app.validator import ts_epoch
    return (seq, typ, ts_epoch(t), ev)


def test_feature_windows_and_inclusion():
    from app.validator import ts_epoch
    hist = [_h(1, "TRANSFER", ts(23, 40), amount=5000), _h(2, "BILL_PAY", ts(23, 45), amount=2000),
            _h(3, "CARD_TXN", ts(23, 50), amount=3000, card_id="K"),
            _h(4, "MFS_CASHOUT", ts(23, 55), amount=1000)]
    cur = {"type": "TRANSFER", "ts": "2026-12-11T00:00:00+06:00", "account_id": "A-1",
           "customer": {"id": "C-1"}, "amount": 10000}
    t = ts_epoch(cur["ts"])
    g = lambda n: compute_feature(FEATURES[n], cur, t, hist)  # noqa: E731
    assert g("f.out_count_10m") == 2 and g("f.out_count_20m") == 4
    assert g("f.out_sum_15m") == 6000 and g("f.out_sum_30m") == 11000
    assert g("f.out_sum_30m_inc") == 21000 and g("f.mins_since_out") == 5
    assert g("f.card_30m") is None            # current event has no card_id -> missing
    assert g("f.tr_max_60m") == 5000 and g("f.cash_max_45m") == 1000


def test_geo_is_home_missing_without_geo(client):
    from app.features import FactReader

    class S:
        balances, confirmed_fraud, history = {"A-1": 1}, set(), []
    card = {"type": "CARD_TXN", "ts": ts(23, 0), "account_id": "A-1", "amount": 5,
            "customer": CUST, "card_id": "K"}
    assert FactReader(card, 0, S()).value("txn.geo_is_home") is None
    tr = transfer("x", 2, ts(23, 0), 5)
    tr["geo"] = "Rajshahi"
    assert FactReader(tr, 0, S()).value("txn.geo_is_home") is False


# ------------------------------------------------------------------ pipeline
HOLD_ALL = "If the amount is 1 Taka or more, hold it for the analysts as mule activity, and keep checking the rest."
DECL_BIG = "If the amount is 4000 Taka or more, decline it as an account takeover, freeze the account, and don't check any further rules."
STUB[HOLD_ALL] = {"when": {"fact": "event.amount", "op": "gte", "value": 1}, "decision": "HOLD",
                  "reason": "MULE_ACTIVITY", "freeze": False, "stop": False}
STUB[DECL_BIG] = {"when": {"fact": "event.amount", "op": "gte", "value": 4000}, "decision": "DECLINE",
                  "reason": "ACCOUNT_TAKEOVER", "freeze": True, "stop": True}


DECL_ATO_GO = "If the amount is 4000 Taka or more, decline it as an account takeover and keep checking the rest."
DECL_SES_GO = "If the amount is 4500 Taka or more, decline it as a social engineering scam and keep checking the rest."
STUB[DECL_ATO_GO] = {"when": {"fact": "event.amount", "op": "gte", "value": 4000}, "decision": "DECLINE",
                     "reason": "ACCOUNT_TAKEOVER", "freeze": False, "stop": False}
STUB[DECL_SES_GO] = {"when": {"fact": "event.amount", "op": "gte", "value": 4500}, "decision": "DECLINE",
                     "reason": "SOCIAL_ENGINEERING_SCAM", "freeze": False, "stop": False}


def test_multi_match_strictest_decision_and_winning_reasons(client):
    """Organizer clarification (10 Dec): strictest decision wins; reason_codes only from
    matched rules whose decision is the winning decision."""
    async def go():
        sid = "S-MM"
        rules = [rule("R-H", HOLD_ALL, 10), rule("R-A", DECL_ATO_GO, 20), rule("R-S", DECL_SES_GO, 30)]
        await post(client, start(sid, rules))
        s, b = await post(client, transfer(sid, 2, ts(23, 0), 5000))   # all three match
        assert (b["decision"], b["reason_codes"], b["matched_rules"]) == \
            ("DECLINE", ["ACCOUNT_TAKEOVER", "SOCIAL_ENGINEERING_SCAM"], ["R-H", "R-A", "R-S"])
        assert b["actions"] == [] and b["balance_after"] == 10000
        s, b = await post(client, transfer(sid, 3, ts(23, 1), 4200))   # HOLD + one DECLINE
        assert (b["decision"], b["reason_codes"], b["matched_rules"]) == \
            ("DECLINE", ["ACCOUNT_TAKEOVER"], ["R-H", "R-A"])
        s, b = await post(client, transfer(sid, 4, ts(23, 2), 100))    # only HOLD matches
        assert (b["decision"], b["reason_codes"]) == ("HOLD", ["MULE_ACTIVITY"])
    run(go())


def test_ledger_hold_capacity_freeze_verdicts(client):
    async def go():
        sid = "S-L"
        assert (await post(client, start(sid, [rule("R-H", HOLD_ALL, 20), rule("R-D", DECL_BIG, 10)], cap=2)))[0] == 200
        s, b = await post(client, transfer(sid, 2, ts(23, 0), 1000, cp="A-2", rail="INTERNAL"))
        assert (b["decision"], b["balance_after"], b["matched_rules"]) == ("HOLD", 9000, ["R-H"])
        s, b = await post(client, transfer(sid, 3, ts(23, 1), 500))
        assert b["decision"] == "HOLD" and b["balance_after"] == 8500
        s, b = await post(client, transfer(sid, 4, ts(23, 2), 500))   # capacity 2 used up
        assert (b["decision"], b["reason_codes"], b["matched_rules"]) == ("APPROVE", ["HOLD_CAPACITY_EXCEEDED"], ["R-H"])
        assert b["balance_after"] == 8000
        verdict = {"session_id": sid, "seq": 5, "type": "ANALYST_VERDICT", "ts": ts(23, 3),
                   "received_at": ts(23, 3), "ref_seq": 2, "verdict": "LEGIT"}
        assert (await post(client, verdict))[1]["decision"] == "ACK"
        fraud = dict(verdict, seq=6, ts=ts(23, 4), received_at=ts(23, 4), ref_seq=3, verdict="FRAUD")
        await post(client, fraud)
        s, b = await post(client, transfer(sid, 7, "2026-12-11T00:05:00+06:00", 4000))
        assert b["decision"] == "DECLINE" and b["actions"] == [{"type": "FREEZE", "account_id": "A-1"}]
        assert b["balance_after"] == 8500                       # 8000 + 500 released
        assert b["matched_rules"] == ["R-D"]
        s, b = await post(client, transfer(sid, 8, "2026-12-11T00:06:00+06:00", 10))
        assert b["reason_codes"] == ["ACCOUNT_FROZEN"] and b["matched_rules"] == []
        sal = {"session_id": sid, "seq": 9, "type": "SALARY_CREDIT", "ts": "2026-12-11T00:07:00+06:00",
               "received_at": "2026-12-11T00:07:00+06:00", "customer": CUST, "account_id": "A-1",
               "amount": 100, "source": "ACME"}
        s, b = await post(client, sal)
        assert (b["decision"], b["balance_after"]) == ("APPROVE", 8600)
        # receiver A-2 got the captured INTERNAL hold: 5000 + 1000
        s2 = __import__("app.main", fromlist=["engine"]).engine.sessions[sid]
        assert s2.balances["A-2"] == 6000 and "X-9" in s2.confirmed_fraud
    run(go())


def test_insufficient_funds_and_concurrent_rush(client):
    async def go():
        sid = "S-R"
        await post(client, start(sid))
        evs = [transfer(sid, i + 2, ts(23, 0, i), 1000) for i in range(30)]
        res = await asyncio.gather(*[post(client, e) for e in reversed(evs)])
        by_seq = {e["seq"]: b for e, (_, b) in zip(reversed(evs), res)}
        approved = [s for s, b in by_seq.items() if b["decision"] == "APPROVE"]
        assert sorted(approved) == list(range(2, 12))
        assert all(by_seq[s]["reason_codes"] == ["INSUFFICIENT_FUNDS"] for s in range(12, 32))
        assert by_seq[31]["balance_after"] == 0
    run(go())


def test_validation_errors(client):
    async def go():
        sid = "S-V"
        r = await client.post("/decide", content=b"{not json")
        assert (r.status_code, r.json()) == (400, {"error": "MALFORMED_JSON"})
        r = await client.post("/decide", content=b"[]")
        assert r.json() == {"error": "MALFORMED_JSON"}
        assert await post(client, transfer("nope", 2, ts(23, 0), 5)) == (400, {"error": "UNKNOWN_SESSION"})
        await post(client, start(sid))
        bad = transfer(sid, 2, ts(23, 0), 5); del bad["amount"]
        assert await post(client, bad) == (400, {"error": "MISSING_FIELD"})
        bad = transfer(sid, 2, ts(23, 0), 5); bad["amount"] = True
        assert await post(client, bad) == (400, {"error": "INVALID_FIELD"})
        bad = transfer(sid, 2, ts(23, 0), 5); bad["rail"] = "npsb"
        assert await post(client, bad) == (400, {"error": "INVALID_FIELD"})
        bad = transfer(sid, 2, ts(23, 0), 5); bad["type"] = "WIRE"
        assert await post(client, bad) == (400, {"error": "UNKNOWN_TYPE"})
        bad = transfer(sid, 2, ts(23, 0), 5, cp="A-404", rail="INTERNAL")
        assert await post(client, bad) == (400, {"error": "UNKNOWN_ACCOUNT"})
        bad = transfer(sid, 2, ts(23, 0), 5); del bad["counterparty"]["first_seen"]
        assert await post(client, bad) == (400, {"error": "MISSING_FIELD"})
        ok = transfer(sid, 2, ts(23, 0), 5)                     # invalid events took no turn
        s, b = await post(client, ok)
        assert s == 200 and b["decision"] == "APPROVE"
        assert await post(client, dict(ok, amount=6)) == (409, {"error": "PAYLOAD_MISMATCH"})
        dup = dict(ok, received_at=ts(23, 0, 9))                # same event, later receipt
        assert (await post(client, dup))[1] == b
    run(go())


def test_gap_timeout_and_stale(client):
    async def go():
        sid = "S-G"
        await post(client, start(sid))
        loop = asyncio.get_running_loop()
        t0 = loop.time()
        s, b = await post(client, transfer(sid, 3, ts(23, 1), 10))   # seq 2 is lost
        waited = loop.time() - t0
        assert s == 200 and 1.4 <= waited <= 2.5, waited
        assert await post(client, transfer(sid, 2, ts(23, 0), 10)) == (409, {"error": "STALE_SEQ"})
    run(go())


def test_background_recovery_after_transient_422(client, monkeypatch):
    from app import compiler, engine
    calls = {"n": 0}

    async def flaky(texts, deadline):
        calls["n"] += 1
        if calls["n"] == 1:
            raise compiler.CompilationError("rate limited (simulated)")
        return {t: STUB[t] for t in texts}

    monkeypatch.setattr(compiler, "_llm_translate", flaky)
    monkeypatch.setattr(engine, "RECOVER_DELAYS", (0.05, 0.05))

    async def go():
        sid = "S-REC"
        s, b = await post(client, start(sid, [rule("R-D", DECL_BIG, 10)]))
        assert (s, b) == (422, {"error": "COMPILATION_FAILED"})
        await asyncio.sleep(0.3)                          # background recompile succeeds
        s, b = await post(client, transfer(sid, 2, ts(23, 0), 5000))
        assert (b["decision"], b["matched_rules"]) == ("DECLINE", ["R-D"])
        assert (await post(client, start(sid, [rule("R-D", DECL_BIG, 10)])))[0] == 422  # replay unchanged
    run(go())


def test_recovery_never_overrides_newer_ruleset(client, monkeypatch):
    from app import compiler, engine
    calls = {"n": 0}

    async def flaky(texts, deadline):
        calls["n"] += 1
        if calls["n"] == 1:
            raise compiler.CompilationError("rate limited (simulated)")
        return {t: STUB[t] for t in texts}

    monkeypatch.setattr(compiler, "_llm_translate", flaky)
    monkeypatch.setattr(engine, "RECOVER_DELAYS", (0.2,))

    async def go():
        sid = "S-REC2"
        assert (await post(client, start(sid, [rule("R-D", DECL_BIG, 10)])))[0] == 422
        upd = {"session_id": sid, "seq": 2, "type": "RULES_UPDATE", "ts": ts(23, 1),
               "received_at": ts(23, 1), "rules": {"version": "2", "default": {"decision": "APPROVE", "reason": "NONE"},
                                                   "rules": [rule("R-H", HOLD_ALL, 10)]}}
        assert (await post(client, upd))[0] == 200            # newer ruleset compiled fine
        await asyncio.sleep(0.4)                              # stale recovery must be discarded
        s, b = await post(client, transfer(sid, 3, ts(23, 2), 5000))
        assert b["matched_rules"] == ["R-H"]
    run(go())


def test_failed_compile_gives_422_and_default(client):
    async def go():
        sid = "S-C"
        s, b = await post(client, start(sid, [rule("R-X", "text the stub cannot translate")]))
        assert (s, b) == (422, {"error": "COMPILATION_FAILED"})
        s, b = await post(client, transfer(sid, 2, ts(23, 0), 10))
        assert (b["decision"], b["reason_codes"], b["matched_rules"], b["facts"]) == ("APPROVE", ["NONE"], [], {})
        upd = {"session_id": sid, "seq": 3, "type": "RULES_UPDATE", "ts": ts(23, 1),
               "received_at": ts(23, 1), "rules": {"version": "2", "default": {"decision": "HOLD", "reason": "NONE"},
                                                   "rules": [rule("R-Y", "also unknown")]}}
        assert (await post(client, upd))[0] == 422
        s, b = await post(client, transfer(sid, 4, ts(23, 2), 10))
        assert b["decision"] == "APPROVE"                          # previous (default-only) ruleset kept
        assert (await post(client, upd))[0] == 422                 # duplicate of a 422 replays 422
    run(go())


# ------------------------------------------------------------------ audit regressions
def test_audit_trailing_newline_timestamp_is_400_not_500(client):
    async def go():
        sid = "S-NL"
        await post(client, start(sid))
        bad = transfer(sid, 2, ts(23, 0), 5)
        bad["ts"] = ts(23, 0) + "\n"
        assert await post(client, bad) == (400, {"error": "INVALID_FIELD"})
        bad = transfer(sid, 2, ts(23, 0), 5)
        bad["received_at"] = ts(23, 0) + "\n"
        assert await post(client, bad) == (400, {"error": "INVALID_FIELD"})
        assert (await post(client, transfer(sid, 2, ts(23, 0), 5)))[0] == 200
    run(go())


def test_audit_bad_default_is_400_and_creates_no_session(client):
    async def go():
        ev = start("S-BD")
        ev["config"]["rules"]["default"]["decision"] = "BLOCK"
        assert await post(client, ev) == (400, {"error": "INVALID_FIELD"})
        assert await post(client, transfer("S-BD", 2, ts(23, 0), 5)) == (400, {"error": "UNKNOWN_SESSION"})
    run(go())


def test_audit_two_gaps_in_one_wave_do_not_stack(client):
    async def go():
        sid = "S-2G"
        await post(client, start(sid))
        loop = asyncio.get_running_loop()
        t0 = loop.time()
        (s3, b3), (s5, b5) = await asyncio.gather(post(client, transfer(sid, 3, ts(23, 1), 10)),
                                                  post(client, transfer(sid, 5, ts(23, 3), 10)))
        waited = loop.time() - t0
        assert s3 == 200 and s5 == 200 and waited < 2.5, waited   # not 2 x 1.5 s
    run(go())


def test_audit_typed_mismatch_on_numeric_operator_is_kept_and_false():
    from app.compiler import _norm_cond
    from app.rules import leaf
    c = _norm_cond({"fact": "event.amount", "op": "gt", "value": "7000"}, 0, [])
    assert c["value"] == "7000"                  # not coerced to 7000
    assert leaf(15000, c["op"], c["value"]) is False


def test_gemini_models_route_to_gemini_endpoint_and_bad_key_falls_back(monkeypatch):
    """Provider routing: gemini-* -> Gemini OpenAI-compatible URL + GEMINI key; a rejected
    Gemini key marks that model unavailable so Groq models are still tried."""
    import json as _json
    from app import compiler
    calls = []
    ok_reply = {"choices": [{"finish_reason": "stop", "message": {"content": _json.dumps(
        {"rules": [{"id": "r1", "when": {"fact": "event.amount", "op": "gte", "value": 1},
                    "decision": "HOLD", "reason": "NONE", "freeze": False, "stop": False}]})}}]}

    class Resp:
        def __init__(self, status, data, text=""):
            self.status_code, self._data, self.text, self.headers = status, data, text, {}

        def json(self):
            return self._data

    class FakeClient:
        async def post(self, url, json=None, timeout=None, headers=None):
            calls.append((url, json["model"], headers["Authorization"]))
            if "generativelanguage" in url:
                return Resp(400, {}, "API key not valid. Please pass a valid API key.")
            return Resp(200, ok_reply)

    monkeypatch.setattr(compiler, "_get_client", lambda: FakeClient())
    monkeypatch.setenv("GEMINI_API_KEY", "gem-test")
    monkeypatch.setenv("GROQ_API_KEY", "groq-test")
    monkeypatch.setattr(compiler, "MODEL", "gemini-2.5-flash")
    monkeypatch.setattr(compiler, "FALLBACK_MODELS", ["openai/gpt-oss-120b"])
    compiler._COOLDOWN.clear()
    out = run(compiler._llm_translate.__wrapped__("t", 0) if hasattr(compiler._llm_translate, "__wrapped__")
              else _translate_once(compiler))
    assert calls[0][0].startswith("https://generativelanguage.googleapis.com/") and calls[0][2] == "Bearer gem-test"
    assert calls[1][0].startswith("https://api.groq.com/") and calls[1][2] == "Bearer groq-test"
    assert out["RULE TEXT"]["decision"] == "HOLD"
    compiler._COOLDOWN.clear()


async def _translate_once(compiler):
    loop = asyncio.get_running_loop()
    return await compiler.__dict__["_llm_translate_real"](["RULE TEXT"], loop.time() + 5)
