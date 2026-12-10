"""Burst test (usage: python scripts/burst_test.py <base-url> [nights]): N nights start together, then every night fires 30 transfers at once.
No rules (default APPROVE) so no LLM calls. Checks per night: exactly 10 approvals from a
10000 balance, final balance 0, and every response under 8 s."""
import asyncio
import sys
import time
import uuid

import httpx

BASE = sys.argv[1]
NIGHTS = int(sys.argv[2]) if len(sys.argv) > 2 else 10
PER_NIGHT = 30
CUST = {"id": "C-1", "segment": "SALARIED", "age_band": "26-35", "account_age_days": 100,
        "last_active_days": 1, "avg_monthly_out": 30000, "home_geo": "Dhaka"}


def ts(m, s=0):
    return f"2026-12-10T23:{m:02d}:{s:02d}+06:00"


def start(sid):
    return {"session_id": sid, "seq": 1, "type": "SESSION_START", "ts": ts(0), "received_at": ts(0),
            "config": {"night_start": ts(0), "night_end": "2026-12-11T04:00:00+06:00",
                       "hold_capacity_per_hour": 2, "gap_timeout_ms": 1500,
                       "accounts": [{"account_id": "A-1", "customer_id": "C-1", "balance": 10000}],
                       "rules": {"version": "b", "default": {"decision": "APPROVE", "reason": "NONE"},
                                 "rules": []}}}


def transfer(sid, seq):
    i = seq - 2
    return {"session_id": sid, "seq": seq, "type": "TRANSFER", "ts": ts(1 + i // 60, i % 60),
            "received_at": ts(1 + i // 60, i % 60), "customer": CUST, "account_id": "A-1",
            "amount": 1000, "rail": "NPSB", "device_id": "D-1", "geo": "Dhaka",
            "counterparty": {"account_id": "X-1", "bank": "B", "name": "N", "first_seen": None}}


async def main():
    run = uuid.uuid4().hex[:6]
    sids = [f"BURST-{run}-{n}" for n in range(NIGHTS)]
    async with httpx.AsyncClient(base_url=BASE, timeout=20.0,
                                 limits=httpx.Limits(max_connections=400)) as c:
        async def post(ev):
            t0 = time.perf_counter()
            r = await c.post("/decide", json=ev)
            return ev, r.status_code, r.json(), time.perf_counter() - t0

        t0 = time.perf_counter()
        starts = await asyncio.gather(*[post(start(s)) for s in sids])
        print(f"{NIGHTS} SESSION_STARTs at once: all 200={all(s == 200 for _, s, _, _ in starts)}, "
              f"max {max(dt for *_, dt in starts):.2f}s")
        evs = [transfer(s, q) for s in sids for q in range(PER_NIGHT + 1, 1, -1)]  # reverse order
        t1 = time.perf_counter()
        res = await asyncio.gather(*[post(e) for e in evs])
        wall = time.perf_counter() - t1
    lat = sorted(dt for *_, dt in res)
    ok_nights = 0
    for s in sids:
        mine = {e["seq"]: b for e, st, b, _ in res if e["session_id"] == s}
        approved = sorted(q for q, b in mine.items() if b.get("decision") == "APPROVE")
        if approved == list(range(2, 12)) and mine[PER_NIGHT + 1].get("balance_after") == 0:
            ok_nights += 1
    errors = sum(1 for _, st, _, _ in res if st != 200)
    from collections import Counter
    print("status codes:", dict(Counter((st, b.get("error", "ok")) for _, st, b, _ in res)))
    print(f"{len(evs)} transfers fired at once ({NIGHTS} nights x {PER_NIGHT}, reverse order): "
          f"wall {wall:.2f}s, p50 {lat[len(lat)//2]:.2f}s, p95 {lat[int(len(lat)*0.95)]:.2f}s, "
          f"max {lat[-1]:.2f}s, non-200: {errors}")
    print(f"nights fully correct (10 approved, final balance 0): {ok_nights}/{NIGHTS}; "
          f"all under 8 s: {lat[-1] < 8.0}")


asyncio.run(main())
