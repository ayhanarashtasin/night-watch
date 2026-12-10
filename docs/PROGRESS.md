# Verified implementation progress

Single-agent build (Claude Code). Evidence recorded with the commands actually run.
Times are Bangladesh time, 10 Dec 2026.

| Workstream | Status | Evidence |
|---|---|---|
| Validation and HTTP endpoints | VERIFIED | `tests/test_core.py::test_validation_errors`; live `/health` 200, `[]` → 400 MALFORMED_JSON, unknown session → 400 |
| Session / sequence / concurrency | VERIFIED | `test_gap_timeout_and_stale`, `test_insufficient_funds_and_concurrent_rush`; `scripts/live_smoke.py` on the live URL: 30-request rush ordered, max 376 ms; gap given up after 1.57 s; late copy 409 STALE_SEQ |
| Idempotency | VERIFIED | `test_night0_duplicates_replay_exactly` (byte-identical replays); live duplicate identical |
| Banking ledger, holds, capacity, freeze, verdicts, INTERNAL | VERIFIED | `test_ledger_hold_capacity_freeze_verdicts` |
| Features (36 event fields, 8 built-ins, 49 features) | VERIFIED (sampled) | `tests/test_features.py`: hand-computed values for every feature family, current-inclusive features, missing keys, window boundaries |
| Rule evaluator (operators, all/any/not, priority, stop, facts echo) | VERIFIED | `test_operator_truth_table`, Night 0 facts |
| Rule compiler (Groq `openai/gpt-oss-120b`) | VERIFIED | `scripts/compile_check.py`: 14/14 exact; holdout 8/8 exact; 1.9–4.2 s per call of ≤4 rules; fallbacks: `qwen/qwen3.8-27b` holdout 8/8, `openai/gpt-oss-20b` holdout 7/8 (exercised live during rate limiting; translated Night 0 R-2 correctly); `llama-3.3-70b-versatile` no longer exists on Groq |
| Official Night 0 replay | VERIFIED | pytest replay (stubbed translator) all fields; live replay with real translation 7/7 deliveries exactly correct |
| Production deploy | VERIFIED | Render free instance, Docker, Singapore: https://night-watch-hi7z.onrender.com; keep-alive ping every 300 s confirmed in logs |

## Known risks
- **Groq free-tier rate limits**: one translation uses roughly 5–7K tokens; free tiers allow only a few
  per minute per model. Mitigations: exact-text cache, per-model cooldowns, fallback model, waiting
  inside the 7 s budget. Upgrading the Groq key to the Developer tier removes most of this risk.
- **Multi-match policy** (D-01/D-02): resolved by the organizer clarification of 10 Dec 2026 and implemented; covered by `test_multi_match_strictest_decision_and_winning_reasons`.
- **Render free instance**: kept awake by self-ping; a platform restart would lose in-memory state.

## Commands
```sh
.venv/Scripts/python -m pytest -q
.venv/Scripts/python scripts/replay_night0.py --base-url https://night-watch-hi7z.onrender.com
.venv/Scripts/python scripts/live_smoke.py --base-url https://night-watch-hi7z.onrender.com
CHECK_PAUSE_S=45 .venv/Scripts/python scripts/compile_check.py          # main set
CHECK_SET=holdout CHECK_PAUSE_S=45 .venv/Scripts/python scripts/compile_check.py
```
