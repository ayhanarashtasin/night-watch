# Requirements traceability and acceptance checklist

**Source notation:** PS = `reference/Night_Watch_Problem_Statement.pdf`; RL = `reference/Night_Watch_Rule_Language.pdf`. All checks below are derived from those PDFs unless marked DESIGN/PROVISIONAL. Use the linked module document for exact details. These checkboxes are not evidence of completion; the integrator updates PROGRESS.md after executing tests.

| ID | Requirement / acceptance check | Source | Owner |
|---|---|---|---|
| R-01 | GET /health returns 200 and exactly status ok; public HTTPS accessible | PS §5 | B |
| R-02 | POST /decide accepts one JSON object and returns one synchronous JSON response | PS §§2,5 | B |
| R-03 | Validate all 15 event types with common envelope, required nested fields and enums; ignore unrelated fields | PS §7 | B |
| R-04 | Correct 400 MALFORMED_JSON, MISSING_FIELD, INVALID_FIELD, UNKNOWN_TYPE, UNKNOWN_SESSION, UNKNOWN_ACCOUNT | PS §8.4 | B |
| R-05 | Invalid 400 does not mutate ledger/history/cache/sequence, corrected same seq accepted | PS §8.4 | B |
| R-06 | SESSION_START seq 1 creates isolated config/accounts and activates rules/default; non-money ACK | PS §§6,7,8 | B/A |
| R-07 | Process valid new events in ascending seq; wait for missing slots only gap_timeout_ms; skip and reject stale 409 | PS §§3,6,8.4 | B |
| R-08 | Same seq same payload returns original exact status/body even after rule or balance changes | PS §§6,8.4 | B |
| R-09 | Same seq different payload yields 409 PAYLOAD_MISMATCH; no double effects | PS §8.4 | B |
| R-10 | Parallel nights isolated, concurrent same-session events do not overspend; no shared mutable banking data | PS §§2,3,6 | B |
| R-11 | Ruleset from config or latest successfully compiled update; complete replacement, retain history | PS §9; RL §§1,1.8 | A/B |
| R-12 | English wording maps to exact AST: leaf, all, any, not, decision, reason, freeze, stop | RL §§1.1–1.7 | A |
| R-13 | Lower priority first; same priority ascending code point ID; disabled rules skipped; matched stop ends evaluation | RL §1.2 | A |
| R-14 | Default decision/reason only when no rule matches; preserve match IDs in evaluation order | RL §1.2; PS §8.2 | A |
| R-15 | Strict comparison semantics: eq/neq type-sensitive, numeric int not bool, NFC + lowercase for contains_any, no implicit coercion | RL §1.4 | A |
| R-16 | Missing/null/type mismatch false for all operators except is_missing; not inverts false; empty all/any/list semantics | RL §§1.3–1.4 | A |
| R-17 | 36 exact event keywords, 8 built-ins, 49 expanded historical features; unknown fact is missing; no invented windows | RL §§1.5–1.6,2 | A |
| R-18 | History includes all processed valid earlier events regardless of decision, excludes duplicates/lost/invalid; same key and inclusive ts windows | RL §1.6 | A/B |
| R-19 | Exactly six features include qualifying current event; all others exclude it; latest and since calculations correct | RL §2 | A |
| R-20 | Facts echo all recognized built-ins/features read by any enabled rule, including unreachable branches; null for missing; no event.* echo | PS §8.2 | A/B |
| R-21 | Money in always credits and APPROVEs even frozen; no rule evaluation; reason NONE | PS §10.1–10.2 | B |
| R-22 | Frozen outgoing declines before insufficient funds, then insufficient funds before rules; no matches/actions | PS §10.2 | B |
| R-23 | Rule decision -> HOLD capacity -> FREEZE -> apply ledger and cache, exact pipeline | PS §10.2 | B/A |
| R-24 | Approved outgoing debits; HOLD reserves; DECLINE no debit; available balance correct | PS §10.1 | B |
| R-25 | Approved INTERNAL transfer credits receiver; held one credits only upon LEGIT; never double debit | PS §§10.1,10.4 | B |
| R-26 | Hourly capacity by Dhaka event ts, only final HOLD uses quota, no refund of quota, exhausted HOLD becomes APPROVE/system reason but retains matched_rules | PS §§10.2,10.3 | B |
| R-27 | Final DECLINE plus a matched DECLINE rule with freeze true freezes source rest of night; no unfreeze; one FREEZE action | PS §§10.2,10.5 | B/A |
| R-28 | FRAUD resolves open hold by refund; LEGIT captures reserve and credits internal receiver; other references no money effect | PS §10.4 | B |
| R-29 | FRAUD verdict on processed TRANSFER confirms payee regardless of original decision; future facts true; repeated verdict no extra effect | PS §10.4 | B/A |
| R-30 | Correct ACK for non-money events; exact response fields; explanation required only money events; balance_after for money events only | PS §8 | B |
| R-31 | Failed compile on start creates default-only night; failed update leaves previous ruleset; 422 consumes seq and caches | RL §1.8; PS §8.4 | A/B |
| R-32 | Within 8 s per request, 90 s health readiness, 48 h uptime, ~30 concurrent requests and multiple nights | PS §§5–6,12 | B/I |
| R-33 | Submit deployed base URL, GitHub repo, video; freeze after 22:00 | PS §§4,13 | I |
| R-34 | Replay Night 0 when obtained, no hardcoded answers; use official comparison by fields and exact array ordering | PS §§11,14 | I |
| R-35 | Multi-match decision/reason aggregation explicitly isolated and verified via clarification; fallback marked provisional | RL §1.2; PS §§8.2,10.2; gap | A/I |
| R-36 | One shared contract, separate worktrees, independent tests, no secrets | DESIGN | I |

## Mapping to score and release gate
Facts (18): R-15–20,29; rule engine (14): R-11–16,20,23,27,31,35; concurrency (12): R-07,09–10,24–29,32; ordering (12): R-05,07–09; consequences (12): correctness of decisions under the official policy, not independent detection; ledger (10): R-21–29; idempotency (9): R-08–09,31; validation (7): R-03–05; isolation (6): R-06,10. This is a planning mapping, not the grader's unpublished individual check assignment.

Release checklist: all testable requirements verified; all unresolved decisions and missing official resources surfaced; test report includes explicit skipped suites; no known critical state-corruption bug; production HTTPS smoke passed; no post-lock changes. Do not interpret missing evidence as passing. A documented provisional policy is a risk, not an official guarantee.
