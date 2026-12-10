> **SUPERSEDED (10 Dec 2026, 19:40):** the two-agent plan was replaced by a single Claude Code build. The implementation lives in `app/`; see README.md and AGENTS.md. Night 0 JSON is in the repo root and is replayed by `tests/test_night0.py`.

# Parallel ownership and integration agreement

**Proposed split:** Claude Code = A (Rules & Features), Codex = B (Backend & Banking), human/integration lead = I. This is a recommendation, not contest requirement. Swap roles only before branch setup or through explicit integrator agreement. Two coding agents must not edit one working tree concurrently.

## Agent A — Claude Code

Branch `feature/rule-engine`, worktree `../night-watch-rules`. Own `app/keyword_registry.py`, `app/feature_engine.py`, `app/rule_compiler.py`, `app/rule_engine.py`, `app/rule_policy.py`, private `app/rules/`, tests/test_operators.py, test_features.py, test_rule_engine.py, test_rule_compiler.py, test_policy_provisional.py, and `docs/STATUS_RULES.md`. Read exact JSON registry and Rule Language PDF. Build strict operator engine, generic features, semantic parser, metadata-preserving compiled ruleset, optional approved fallback. Return RuleResult; never mutate bank state. Do not edit contracts, ledger, sequence, API, shared dependency files or other owner tests without coordination. Handoff includes import names, test evidence, all supported features, parser limitations and provisional policy behaviour.

## Agent B — Codex

Branch `feature/banking-backend`, worktree `../night-watch-backend`. Own `app/main.py`, `app/validator.py`, `app/session_manager.py`, `app/sequence_manager.py`, `app/event_processor.py`, `app/ledger.py`, `app/response_builder.py`, private `app/backend/`, tests/test_validation.py, test_ledger.py, test_sequence.py, test_concurrency.py, test_api.py, and `docs/STATUS_BACKEND.md`. Implement raw validation, exact errors, session state, one runner/session, duplicate/pending/late handling, finance and orchestration. Stub shared compiler/engine interfaces for focused tests until integrated; don't create alternate production implementations that conflict with A. Handoff includes ledger invariants, timeout behavior, measured load test, known races, and interface compatibility.

## Integrator / human

Own `app/contracts.py`, shared fixture helpers and dependencies, specs, root instructions, central PROGRESS/DECISIONS, integration/replay test files, scripts, Docker/deployment and submission. Confirm initial interface before branches. Collect official guidelines and practice JSON. Clarify ambiguity; require agents to record assumptions. Merge, verify actual execution and reconcile interfaces; decide whether optional runtime model allowed; control secrets, repository access and deployment. Only integrator edits central docs while agents edit their separate status docs.

## Worktree workflow

```sh
# from main repository root after context/contracts committed
git worktree add ../night-watch-rules -b feature/rule-engine
git worktree add ../night-watch-backend -b feature/banking-backend
# each agent checks independently
git status --short
git branch --show-current
# commit scoped changes in respective worktree after tests
# integrator from clean main worktree, after both commits:
git switch -c integration/night-watch
git merge --no-ff feature/rule-engine
git merge --no-ff feature/banking-backend
python -m pytest -q
```

Never execute merge commands from an agent worktree, never overwrite unrelated modifications, and don't force reset to resolve conflicts. If shared contract must change, integrator creates a small reviewed commit, then both owners merge/rebase deliberately and rerun imports/tests. Do not silently rename signatures. Use a common schema fixture, not independently designed state objects. Confirm exact Git branches before issuing commands.

## Cross-review checklist

A reviews backend: actual event order vs seq, pre-state facts, inclusion flags, history retention, rules update compile failure, early bypass, confirmed payee state, duplicate cached body and freeze application. B reviews rules: strict type comparisons, unknown fact semantics, enabled/stop order, pre-balance, compiler deadline and no state mutation, all referenced facts, no hidden fraud heuristics. Reviewers report issue, severity, file/line, reproducible test and suggested fix; owner fixes their own paths or integrator patches after merge. Integration gate: tests executed, all important failures documented, no shared state conflicts, no hidden score claims.
