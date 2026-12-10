"""Live smoke test against a deployed service (no rules, so no LLM calls).

Usage: python scripts/live_smoke.py --base-url https://night-watch-hi7z.onrender.com
Checks: 30-request concurrent rush (ordering, no overdraft, latency), gap timeout +
stale late copy, duplicate replay, and isolation of two nights with the same account ids.
"""
import argparse
import asyncio
import sys
import time
import uuid

import httpx

CUST = {"id": "C-1", "segment": "SALARIED", "age_band": "26-35", "account_age_days": 100,
        "last_active_days": 1, "avg_monthly_out": 30000, "home_geo": "Dhaka"}


def ts(m, s=0):
    return f"2026-12-10T23:{m:02d}:{s:02d}+06:00"


def start(sid, balance):
    return {"session_id": sid, "seq": 1, "type": "SESSION_START", "ts": ts(0), "received_at": ts(0),
            "config": {"night_start": ts(0), "night_end": "2026-12-11T04:00:00+06:00",
                       "hold_capacity_per_hour": 2, "gap_timeout_ms": 1500,
                       "accounts": [{"account_id": "A-1", "customer_id": "C-1", "balance": balance}],
                       "rules": {"version": "smoke", "default": {"decision": "APPROVE", "reason": "NONE"},
                                 "rules": []}}}


def transfer(sid, seq, amount, m, s=0):
    return {"session_id": sid, "seq": seq, "type": "TRANSFER", "ts": ts(m, s), "received_at": ts(m, s),
            "customer": CUST, "account_id": "A-1", "amount": amount, "rail": "NPSB", "device_id": "D-1",
            "geo": "Dhaka", "counterparty": {"account_id": "X-1", "bank": "B", "name": "N", "first_seen": None}}


async def main(base):
    ok = True
    run = uuid.uuid4().hex[:6]
    async with httpx.AsyncClient(base_url=base, timeout=15.0,
                                 limits=httpx.Limits(max_connections=40)) as c:
        async def post(ev):
            t0 = time.perf_counter()
            r = await c.post("/decide", json=ev)
            return r.status_code, r.json(), time.perf_counter() - t0

        # 1) rush: 30 concurrent withdrawals of 1000 from 10000, sent in reverse order
        sid = f"SMOKE-RUSH-{run}"
        print("start:", (await post(start(sid, 10000)))[:2])
        evs = [transfer(sid, i + 2, 1000, 1, i) for i in range(30)]
        res = await asyncio.gather(*[post(e) for e in reversed(evs)])
        by_seq = {e["seq"]: r for e, r in zip(reversed(evs), res)}
        approved = sorted(s for s, (_, b, _) in by_seq.items() if b.get("decision") == "APPROVE")
        lat = sorted(dt for _, _, dt in res)
        rush_ok = approved == list(range(2, 12)) and by_seq[31][1].get("balance_after") == 0
        ok &= rush_ok
        print(f"rush: approved seqs {approved[:3]}..{approved[-1:]} ({len(approved)}), final balance "
              f"{by_seq[31][1].get('balance_after')}, latency p50 {lat[15]*1000:.0f} ms max {lat[-1]*1000:.0f} ms "
              f"-> {'OK' if rush_ok else 'FAIL'}")

        # 2) gap: seq 2 lost, seq 3 must be processed after ~1.5 s; late seq 2 -> STALE_SEQ
        sid2 = f"SMOKE-GAP-{run}"
        await post(start(sid2, 5000))
        st, body, dt = await post(transfer(sid2, 3, 100, 2))
        late = await post(transfer(sid2, 2, 100, 1))
        dup = await post(transfer(sid2, 3, 100, 2))
        gap_ok = st == 200 and 1.4 <= dt <= 4.0 and late[0] == 409 and late[1] == {"error": "STALE_SEQ"} \
            and dup[1] == body
        ok &= gap_ok
        print(f"gap: seq3 answered after {dt:.2f}s, late seq2 -> {late[0]} {late[1]}, duplicate identical: "
              f"{dup[1] == body} -> {'OK' if gap_ok else 'FAIL'}")

        # 3) isolation: same account id in another night has its own balance
        sid3 = f"SMOKE-ISO-{run}"
        await post(start(sid3, 777))
        st, b, _ = await post(transfer(sid3, 2, 7, 3))
        iso_ok = b.get("balance_after") == 770
        ok &= iso_ok
        print(f"isolation: balance_after {b.get('balance_after')} (expected 770) -> {'OK' if iso_ok else 'FAIL'}")
    print("\nLIVE SMOKE", "PASSED" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:8000")
    sys.exit(asyncio.run(main(ap.parse_args().base_url)))
