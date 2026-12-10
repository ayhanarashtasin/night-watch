"""Measure the Groq translator on varied rule texts with hand-written expected ASTs.

Usage: python scripts/compile_check.py   (needs GROQ_API_KEY in env or .env)
The texts below are synthetic (written to follow Rule Language 1.7 conventions),
except the first three, which are the official Night 0 texts.
"""
import asyncio
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import compiler  # noqa: E402

L = lambda f, o, v: {"fact": f, "op": o, "value": v}  # noqa: E731
CASES = [
    ("If the customer's SIM was swapped 60 minutes ago or less, and it's a transfer to a payee they have never paid before, and on top of both of those either the amount is 50000 Taka or more or the account has already sent 1 or more outgoing payments (transfers, MFS cash-outs, card payments or bill payments) in the 10 minutes before this one, then decline it as an account takeover, freeze the account, and don't check any further rules.",
     {"all": [L("f.mins_since_sim_swap", "lte", 60), L("counterparty.is_new", "eq", True), {"any": [L("event.amount", "gte", 50000), L("f.out_count_10m", "gte", 1)]}]}, "DECLINE", "ACCOUNT_TAKEOVER", True, True),
    ("Decline it as an account takeover and freeze the account when three things come together: the customer's latest SIM swap was 60 minutes ago or less, it's a transfer to a payee this customer has never paid before, and either the amount is at least 50000 Taka or this account already made at least 1 outgoing payment (a transfer, MFS cash-out, card payment or bill payment) in the 10 minutes before this one. Once that matches, don't check any further rules.",
     {"all": [L("f.mins_since_sim_swap", "lte", 60), L("counterparty.is_new", "eq", True), {"any": [L("event.amount", "gte", 50000), L("f.out_count_10m", "gte", 1)]}]}, "DECLINE", "ACCOUNT_TAKEOVER", True, True),
    ("If the customer has failed to log in 2 or more times in the 45 minutes before this event, and their SIM was swapped 60 minutes ago or less, hold it for the analysts as an account takeover, and keep checking the rest.",
     {"all": [L("f.failed_logins_45m", "gte", 2), L("f.mins_since_sim_swap", "lte", 60)]}, "HOLD", "ACCOUNT_TAKEOVER", False, False),
    ("If this card has already been used for 3 or more card payments in the 10 minutes before this one and the amount is more than 5000 Taka, decline it as card testing and don't check any further rules.",
     {"all": [L("f.card_count_10m", "gte", 3), L("event.amount", "gt", 5000)]}, "DECLINE", "CARD_TESTING", False, True),
    ("Hold it for the analysts as mule activity and keep checking the rest when the payee account has received transfers from 3 or more different sending accounts in the 60 minutes before this one, counting this transfer too.",
     L("f.senders_to_cp_60m", "gte", 3), "HOLD", "MULE_ACTIVITY", False, False),
    ("If the memo contains any of these, ignoring case: \"invest\", \"bonus\", \"লটারি\", and the customer is elderly, decline it as a social engineering scam and keep checking the rest.",
     {"all": [L("event.memo", "contains_any", ["invest", "bonus", "লটারি"]), L("event.customer.segment", "eq", "ELDERLY")]}, "DECLINE", "SOCIAL_ENGINEERING_SCAM", False, False),
    ("If the customer had been inactive for 180 days or more before tonight and the amount is at least 200 percent of their average monthly outgoing amount, hold it for the analysts as a dormant reactivation and keep checking the rest.",
     {"all": [L("event.customer.last_active_days", "gte", 180), L("txn.amount_pct_of_monthly_avg", "gte", 200)]}, "HOLD", "DORMANT_REACTIVATION", False, False),
    ("Approve it with no fraud reason and keep checking the rest when both of these hold: it is not the case that the transfer was sent by RTGS, and the payee's bank is none of these: \"Eastern Bank\".",
     {"all": [{"not": L("event.rail", "eq", "RTGS")}, L("event.counterparty.bank", "not_in", ["Eastern Bank"])]}, "APPROVE", "NONE", False, False),
    ("If the customer's risk score is more than 80, decline it as an account takeover and don't check any further rules.",
     L("unknown.*", "gt", 80), "DECLINE", "ACCOUNT_TAKEOVER", False, True),
    ("If the customer has failed to log in 3 or more times in the 50 minutes before this event, hold it for the analysts as an account takeover and keep checking the rest.",
     L("unknown.*", "gte", 3), "HOLD", "ACCOUNT_TAKEOVER", False, False),
    ("If whether the payee is new equals the number 1, decline it as mule activity and don't check any further rules.",
     L("counterparty.is_new", "eq", 1), "DECLINE", "MULE_ACTIVITY", False, True),
    ("If the memo is missing or null and the amount is 10000 Taka or more, hold it for the analysts with no fraud reason and keep checking the rest.",
     {"all": [L("event.memo", "is_missing", None), L("event.amount", "gte", 10000)]}, "HOLD", "NONE", False, False),
    ("If this customer added the payee as a beneficiary 30 minutes ago or less and the amount is at least 20000 Taka, hold it for the analysts as a social engineering scam and keep checking the rest.",
     {"all": [L("counterparty.mins_since_beneficiary_add", "lte", 30), L("event.amount", "gte", 20000)]}, "HOLD", "SOCIAL_ENGINEERING_SCAM", False, False),
    ("Decline it as an account takeover, freeze the account and don't check any further rules if the same device was used by 2 or more different customers for logins or transfers in the 60 minutes before this one.",
     L("f.dev_people_60m", "gte", 2), "DECLINE", "ACCOUNT_TAKEOVER", True, True),
]


def canon(c):
    if "all" in c or "any" in c:
        k = "all" if "all" in c else "any"
        return {k: sorted((canon(x) for x in c[k]), key=lambda x: json.dumps(x, sort_keys=True))}
    if "not" in c:
        return {"not": canon(c["not"])}
    f = "unknown.*" if c["fact"].startswith("unknown.") else c["fact"]
    return {"fact": f, "op": c["op"], "value": c["value"]}


async def main():
    raw = {"version": "check", "default": {"decision": "APPROVE", "reason": "NONE"},
           "rules": [{"id": f"T{i:02d}", "priority": i, "enabled": True, "text": t}
                     for i, (t, *_rest) in enumerate(CASES)]}
    loop = asyncio.get_running_loop()
    t0 = time.perf_counter()
    rs = await compiler.compile_ruleset(raw, loop.time() + 30)
    dt = time.perf_counter() - t0
    by_id = {r.id: r for r in rs.rules}
    ok = 0
    for i, (text, when, dec, reason, freeze, stop) in enumerate(CASES):
        r = by_id[f"T{i:02d}"]
        got = (canon(r.when), r.decision, r.reason, r.freeze, r.stop)
        exp = (canon(when), dec, reason, freeze, stop)
        good = json.dumps(got, sort_keys=True, ensure_ascii=False) == json.dumps(exp, sort_keys=True, ensure_ascii=False)
        ok += good
        print(("OK   " if good else "DIFF ") + f"T{i:02d} " + text[:70])
        if not good:
            print("     got:", json.dumps(got, ensure_ascii=False))
            print("     exp:", json.dumps(exp, ensure_ascii=False))
    print(f"\n{ok}/{len(CASES)} rules exact; one batch of {len(CASES)} rules took {dt:.2f}s")
    await compiler.aclose()


if __name__ == "__main__":
    asyncio.run(main())
