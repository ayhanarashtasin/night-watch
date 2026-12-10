import asyncio
import json
import sys
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import compiler  # noqa: E402
compiler._llm_translate_real = compiler._llm_translate  # unstubbed original for routing tests

NIGHT0 = ROOT / "Night_Watch_Night_0.json"

# TEST-ONLY stub: the official compiled forms published in Rule Language 1.7.
# Production code never sees these; it translates text through Groq.
R_ATO_02 = {"when": {"all": [
    {"fact": "f.mins_since_sim_swap", "op": "lte", "value": 60},
    {"fact": "counterparty.is_new", "op": "eq", "value": True},
    {"any": [{"fact": "event.amount", "op": "gte", "value": 50000},
             {"fact": "f.out_count_10m", "op": "gte", "value": 1}]}]},
    "decision": "DECLINE", "reason": "ACCOUNT_TAKEOVER", "freeze": True, "stop": True}
R_ATO_03 = {"when": {"all": [
    {"fact": "f.failed_logins_45m", "op": "gte", "value": 2},
    {"fact": "f.mins_since_sim_swap", "op": "lte", "value": 60}]},
    "decision": "HOLD", "reason": "ACCOUNT_TAKEOVER", "freeze": False, "stop": False}

STUB: dict = {}


def _night0_texts():
    data = json.loads(NIGHT0.read_text(encoding="utf-8"))
    for d in data["deliveries"]:
        e = d["event"]
        rs = e.get("config", {}).get("rules") if e["type"] == "SESSION_START" else e.get("rules")
        if rs:
            for r in rs["rules"]:
                STUB[r["text"]] = R_ATO_03 if r["id"] == "R-ATO-03" else R_ATO_02


_night0_texts()


@pytest.fixture(autouse=True)
def stub_compiler(monkeypatch):
    compiler._CACHE.clear()

    async def fake(texts, deadline):
        missing = [t for t in texts if t not in STUB]
        if missing:
            raise compiler.CompilationError(f"stub has no translation for {missing}")
        return {t: STUB[t] for t in texts}

    monkeypatch.setattr(compiler, "_llm_translate", fake)
    yield


@pytest.fixture
def client():
    from app.main import app, engine
    engine.sessions.clear()
    transport = httpx.ASGITransport(app=app)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


def run(coro):
    return asyncio.run(coro)
