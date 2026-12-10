> **SUPERSEDED (10 Dec 2026, 19:40):** the two-agent plan was replaced by a single Claude Code build. The implementation lives in `app/`; see README.md and AGENTS.md. Night 0 JSON is in the repo root and is replayed by `tests/test_night0.py`.

# Implementation roadmap — four-hour hackathon

**Plan, not official task allocation.** Deadline 22:00 Bangladesh time on 10 Dec 2026. Rebase actual clock against remaining time; do not assume the whole window remains. Work in parallel after contract freeze. I = integrator, A = Claude Code rules/features, B = Codex backend/banking. All initial tasks TODO. Evidence goes to owner status file and PROGRESS.md. Prioritize a working deterministic vertical slice over extra features or elaborate tooling.

| ID | Owner | Task / deliverable | Dependencies | Acceptance |
|---|---|---|---|---|
| T00 | I | Confirm guidelines, Night 0 and clarify D-01/02; import source PDFs | None | Missing items documented, decisions approved |
| T01 | I | Initialize git, review architecture, implement shared contracts.py, package config | T00 can run parallel | Shared commit, imports succeed, no secrets |
| T02 | I | Create branches/worktrees, assign agents | T01 | Two separate worktrees with same contract commit |
| T03 | B | Raw HTTP endpoints, health, exact status mapping | T02 | Health 200; malformed request exact 400 |
| T04 | B | Envelope/per-type validators, nested field and account checks | T02 | All 15 types + each 400 test |
| T05 | B | Session creation, state, ACK, ledger and internal transfer | T04 | Correct opening/credit/debit and isolation |
| T06 | B | Holds, analyst verdicts, freeze, quota and pre-rule pipeline | T05 | Banking ledger transitions and tests |
| T07 | B | Sequence queue, duplicate cache/pending futures, gap timers | T05 | Out-of-order, stale and mismatch tests |
| T08 | A | Registry loader, strict type helpers, operator evaluator | T02 | All truth table tests |
| T09 | A | Historical engine, event fields, 8 built-ins, all 49 features | T08 | Catalog coverage and boundary tests |
| T10 | A | Rule evaluation order, stop, fact echo, separate match policy | T08,T09 | Default, stop and disabled tests |
| T11 | A | Deterministic English lexer/parser and outcome extraction | T08 | P-03 both phrasings, nesting, unknowns |
| T12 | A | Complete rule compiler keyword mapping/atomic ruleset/cache | T09,T11 | All descriptors tested, failure bounded |
| T13 | A | Optional fallback adapter only if approved and useful | T12 | Offline path works; no secrets/late mutation |
| T14 | B | Wire processor to shared rule interfaces; handle 422/updates | T06,T07, interface T01 | Stub tests then integrated real compiler |
| T15 | B | Test API, ledger, sequences, concurrent bursts | T03–07,T14 | Focused suites pass, no corruption |
| T16 | A | Full rule/feature tests; report parser unsupported forms | T08–12 | Actual passing tests and unresolved gaps |
| T17 | I | Merge branches on integration branch; contract/import checks | T15,T16 | Both owner suites pass, resolve conflicts deliberately |
| T18 | I | End-to-end and Night 0 replay; clarify/adjust provisional policies | T17, actual fixture if obtained | Field comparison and measured latency |
| T19 | A/B/I | Cross-review critical failures, fix only with scoped tests | T18 | Regression and full suite rerun |
| T20 | I | Deploy early, verify public HTTPS health/decide/load | T17; iterate before lock | Clean build + measured requests |
| T21 | I | Record explanation video, verify repo access, submit | T18–20 | URL/repo/video submitted before 22:00 |
| T22 | I | Lock commit/deployment, keep service up 48 hours | T21 | No post-lock edits, host availability checked |

## Suggested timeboxing

| Time | Agent A (rules) | Agent B (backend) | Integrator |
|---|---|---|---|
| 18:00–18:20 | Read and review contracts/registry | Read and review API/ledger | T00–02, clarify gaps, freeze interfaces |
| 18:20–19:05 | T08–10, feature engine foundation | T03–06, validators and ledger | Prepare independent fixtures, deployment setup |
| 19:05–19:55 | T11–12, parser + coverage | T07,T14, ordering and wiring | Check vertical slice, obtain official practice file |
| 19:55–20:35 | T16, parser variants and features | T15, concurrency and edge cases | Start integration/host build |
| 20:35–21:15 | Cross-review backend | Cross-review rules | T17–18, actual practice and smoke |
| 21:15–21:40 | Focused regression fixes | Focused regression fixes | T19–20, deployed verification |
| 21:40–22:00 | Stop new features, report status | Stop new features, report status | T21, video and submit with buffer |

If behind schedule: keep API, validation, single-worker seq/ledger and feature engine correct; prioritize compiler coverage of published conventions; disable unreliable optional model fallback. No frontend or training. Do not trade correct state management for more features. Aim to have deployable vertical slice early. No invented official rules, no fake practice result. Do not commit/redeploy after lock.

## Definition of done for each task

Implementation checked into assigned branch; tests exercise source-backed outcomes and edge cases; test command and actual result recorded; no unrelated path edits; any uncertainty documented; interfaces compatible. Status VERIFIED only with executed evidence. Blocker: state issue + affected requirement + minimal safe next action. Integrator resolves shared policy decisions before final merge.
