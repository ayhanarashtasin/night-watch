> **SUPERSEDED (10 Dec 2026, 19:40):** the two-agent plan was replaced by a single Claude Code build. The implementation lives in `app/`; see README.md and AGENTS.md. Night 0 JSON is in the repo root and is replayed by `tests/test_night0.py`.

# Agent A status — Claude Code

Branch: feature/rule-engine. Initial status: TODO, no application code written. Use TASKS.md T08–T13/T16. Only edit this status file from A worktree. Record verified evidence, not estimates.

| Task | Status | Tests / commit / blocker |
|---|---|---|
| T08 operators and registry helpers | TODO | Not run |
| T09 historical/built-in features | TODO | Not run |
| T10 rule evaluator and provisional policy | TODO | Not run |
| T11 deterministic parser | TODO | Not run |
| T12 whole-ruleset compilation | TODO | Not run |
| T13 optional approved fallback | TODO | Not enabled |
| T16 focused tests and handoff | TODO | Not run |

Handoff format: timestamp, changed paths, contract version/commit, tests and actual results, supported feature inventory, parser limitations, decision IDs, deadline behavior, next action. Do not change shared contracts without integrator.
