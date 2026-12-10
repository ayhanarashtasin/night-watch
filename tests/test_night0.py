"""Replay the official Night 0 file (P-03) and compare every graded field."""
import asyncio
import json

from conftest import NIGHT0, run

GRADED = ("decision", "reason_codes", "matched_rules", "actions", "balance_after")


def compare(expected_status, expected, status, body):
    errs = []
    if status != expected_status:
        errs.append(f"status {status} != {expected_status}")
    if "error" in expected:
        if body.get("error") != expected["error"]:
            errs.append(f"error {body.get('error')} != {expected['error']}")
        return errs
    for k in GRADED:
        if k in expected and body.get(k) != expected[k]:
            errs.append(f"{k}: {body.get(k)!r} != {expected[k]!r}")
    for k, v in (expected.get("facts") or {}).items():
        got = body.get("facts", {}).get(k, "<absent>")
        if got != v or type(got) is not type(v):
            errs.append(f"facts[{k}]: {got!r} != {v!r}")
    return errs


async def replay(client):
    data = json.loads(NIGHT0.read_text(encoding="utf-8"))
    deliveries = data["deliveries"]
    ooo_orders = [w["order"] for w in data.get("waves", []) if w.get("kind") == "ooo"]
    failures, i, ooo_i = [], 0, 0
    while i < len(deliveries):
        d = deliveries[i]
        if d["wave"] == "seq":
            r = await client.post("/decide", content=json.dumps(d["event"]))
            failures += [f"seq {d['event']['seq']}: {e}" for e in
                         compare(d["status"], d["body"], r.status_code, r.json())]
            i += 1
            continue
        block = [x for x in deliveries[i:] if x["wave"] == d["wave"] and x.get("block") == d.get("block")]
        order = ooo_orders[ooo_i] if ooo_i < len(ooo_orders) else [x["event"]["seq"] for x in block]
        ooo_i += 1
        by_seq = {x["event"]["seq"]: x for x in block}

        async def send(x, delay):
            await asyncio.sleep(delay)
            return x, await client.post("/decide", content=json.dumps(x["event"]))

        results = await asyncio.gather(*[send(by_seq[s], 0.02 * k) for k, s in enumerate(order)])
        for x, r in results:
            failures += [f"seq {x['event']['seq']}: {e}" for e in
                         compare(x["status"], x["body"], r.status_code, r.json())]
        i += len(block)
    return failures


def test_night0_replay(client):
    failures = run(replay(client))
    assert failures == []


def test_night0_duplicates_replay_exactly(client):
    async def go():
        data = json.loads(NIGHT0.read_text(encoding="utf-8"))
        evs = sorted((d["event"] for d in data["deliveries"]), key=lambda e: e["seq"])
        first = {}
        for e in evs:
            r = await client.post("/decide", content=json.dumps(e))
            first[e["seq"]] = (r.status_code, r.content)
        for e in evs:
            r = await client.post("/decide", content=json.dumps(e))
            assert (r.status_code, r.content) == first[e["seq"]]
    run(go())
