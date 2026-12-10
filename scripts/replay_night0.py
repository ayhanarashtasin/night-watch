"""Replay Night_Watch_Night_0.json against a running service (local or deployed).

Usage: python scripts/replay_night0.py --base-url http://127.0.0.1:8000
Uses a fresh session id per run so it never collides with earlier runs.
Real rule translation happens on the server (Groq), unlike the pytest replay.
"""
import argparse
import asyncio
import json
import sys
import time
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
GRADED = ("decision", "reason_codes", "matched_rules", "actions", "balance_after")


def compare(exp_status, exp, status, body):
    errs = []
    if status != exp_status:
        errs.append(f"status {status} != {exp_status} body={body}")
    if "error" in exp:
        if body.get("error") != exp["error"]:
            errs.append(f"error {body.get('error')} != {exp['error']}")
        return errs
    for k in GRADED:
        if k in exp and body.get(k) != exp[k]:
            errs.append(f"{k}: {body.get(k)!r} != {exp[k]!r}")
    for k, v in (exp.get("facts") or {}).items():
        got = (body.get("facts") or {}).get(k, "<absent>")
        if got != v or type(got) is not type(v):
            errs.append(f"facts[{k}]: {got!r} != {v!r}")
    return errs


async def main(base, fixture):
    data = json.loads(Path(fixture).read_text(encoding="utf-8"))
    sid = f"{data['deliveries'][0]['event']['session_id']}-{uuid.uuid4().hex[:8]}"
    dels = data["deliveries"]
    for d in dels:
        d["event"]["session_id"] = sid
    orders = [w["order"] for w in data.get("waves", []) if w.get("kind") == "ooo"]
    fails, checks, i, oi = 0, 0, 0, 0
    async with httpx.AsyncClient(base_url=base, timeout=10.0) as c:
        async def send(d, delay=0.0):
            await asyncio.sleep(delay)
            t0 = time.perf_counter()
            r = await c.post("/decide", json=d["event"])
            return d, r, time.perf_counter() - t0

        while i < len(dels):
            d = dels[i]
            if d["wave"] == "seq":
                batch = [await send(d)]
                i += 1
            else:
                block = [x for x in dels[i:] if x["wave"] == d["wave"] and x.get("block") == d.get("block")]
                by = {x["event"]["seq"]: x for x in block}
                order = orders[oi] if oi < len(orders) else list(by)
                oi += 1
                batch = await asyncio.gather(*[send(by[s], 0.02 * k) for k, s in enumerate(order)])
                i += len(block)
            for x, r, dt in batch:
                errs = compare(x["status"], x["body"], r.status_code, r.json())
                checks += 1
                fails += bool(errs)
                tag = "OK  " if not errs else "FAIL"
                print(f"{tag} seq={x['event']['seq']:<3} {x['event']['type']:<14} {dt*1000:7.0f} ms {'; '.join(errs)}")
    print(f"\n{checks - fails}/{checks} deliveries fully correct (session {sid})")
    return 1 if fails else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:8000")
    ap.add_argument("--fixture", default=str(ROOT / "Night_Watch_Night_0.json"))
    a = ap.parse_args()
    sys.exit(asyncio.run(main(a.base_url, a.fixture)))
