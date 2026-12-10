# Verification strategy — maximize evidence, not claims

**Source:** PS §§5–8,10–14; RL §§1–2. Tests authored here are proposed independent checks. The actual Night 0 file is missing from the supplied inputs; do not substitute a fabricated copy. See EDGE_CASES.md and REQUIREMENTS.md.

## 1. Test layers and ownership

| Test file | Owner | Coverage |
|---|---|---|
| tests/test_operators.py | A | Strict JSON type semantics, 10 operators, null, lists, NFC |
| tests/test_rule_engine.py | A | Nested AST, priority, stop, default, all enabled facts, policy adapter |
| tests/test_rule_compiler.py | A | Official P-03 text variants, generated paraphrases, full ruleset/unknown facts, quoted text |
| tests/test_features.py | A | Every 49 historical feature, 8 built-ins, field allowlist, exact windows |
| tests/test_validation.py | B | 15 event shapes, every 400 error, nullable cases |
| tests/test_ledger.py | B | Money effects, holds, verdicts, freeze, internal, capacity |
| tests/test_sequence.py | B | Pending/cache conflict, gaps, invalid retry, duplicate 422 |
| tests/test_concurrency.py | B | 30-event bursts, ordering, no overdraft, multi-session isolation |
| tests/test_api.py | B | Exact HTTP status/JSON, ACK, health, error serialization |
| tests/test_integration.py | I | Cross-module end-to-end, update history, confirmations and pipeline |
| tests/test_night_zero.py | I | Replay actual supplied Night 0 once available |
| tests/test_policy_provisional.py | A/I | Isolated ambiguity-sensitive tests, explicitly marked |

Keep independent fixture factories under each owner's folder or use an integrator-owned common fixture module. Generated synthetic tests must be clearly labeled. A failed test is a defect to investigate; no replacing assertions with implementation output. Run targeted suites first and full suite after integration.

## 2. Feature tests (18 marks)

Parametrize registry coverage, but compute expected values independently rather than invoking the same aggregation helper as the system under test. For each historical keyword, test a qualifying earlier candidate, different key, wrong event type, exact lower boundary, one second outside window, and empty history. For filtered features, qualifying and nonqualifying thresholds/success/missing cases; for six inclusive features, test current qualifies, doesn't qualify, duplicate distinct current value; for latest, test missing latest value with older nonmissing; for minutes since, 59 seconds -> 0, no match -> null. For every matching key, absent current key -> null. Test history with DECLINE/HOLD and early pipeline rejects included, duplicate/lost/invalid excluded. Test all built-ins, Dhaka midnight, confirmed payee from any customer, first_seen date, beneficiary key, monthly zero, pre-balance. Verify facts echo enabled but not evaluated rules, missing facts null, event fields not echoed, disabled facts excluded. Use random events and an independent slow oracle where time permits.

## 3. Rules and compiler (14 marks)

Test parser using source RL §1.7's exact R-1/R-2 text and expected AST. Create multiple original paraphrases per supported keyword, outcome-first and condition-first, nested grouping, quoted words and commas, English/Bangla literals, each operator and value type, empty groups/lists, unknown facts and windows. Assert both AST semantics and final responses. Verify sorted priority and tie, stop only on match, no match default, unknown not/is_missing, strict boolean/integer distinctions, Unicode normalization. Check compilation failure on enabled rules with preserved prior config/default, duplicate 422, no partial replacement, bounded deadline. Mark multi-match aggregation tests provisional unless clarified. Do not let parser examples leak hardcoded decision logic.

## 4. Ledger and sequence testing

Use deterministic opening balances and explicit expected transitions from BANKING_LEDGER.md. Test approved/declined/held external and INTERNAL transactions, quota rollover across midnight, repeated verdict, freeze and incoming credits, confirmed payees from rejected/approved transfers. Test same-payee state separate sessions. For concurrency, issue asynchronous HTTP requests simultaneously using HTTPX AsyncClient + ASGI transport for local unit integration; run production HTTP separately. Example 30 withdrawals of 1000 from 10000 with default APPROVE, all same account; expected first ten by seq approve, others insufficient, final zero. Randomize request dispatch order within 100ms wave, add duplicates, verify each expected response seq. Do not sequentially await out-of-order requests; deadlock-like waiting is not representative. Test one missing seq >1500 ms, then send its late copy >=4s after skipped slot. Test timer race with fake monotonic clock, then real-time smoke. Test one session's gap/compile does not block unrelated session. Validate invalid events don't advance cursor; corrected events accepted. Exact duplicates return original response even when current balance changed.

## 5. Official Night 0 replay (required when file obtained)

Expected source format from PS §14: top-level night/path, waves, saved_reference, saved_if_answered, night_taka, deliveries array; each delivery has wave, event, status and expected body. The actual file may have details not visible in the PDF, so inspect it directly. Implement `scripts/replay_night0.py` only after reading the real file. Requirements:

- Validate file is actual organizer-provided, do not edit expected values. Inspect wave markers and wave metadata/order; derive dispatch groups according to real format. Start alone and await ACK. Sequential deliveries await each response; out-of-order/rush groups launched concurrently, in specified delivery order, staggering at most 100ms. For missing/late cases obey timing metadata and PS timing (late copy >=4s after slot given up). Do not sort deliveries into seq order client-side, because that removes the challenge.
- Compare status, exact error body, decision, reason_codes and matched_rules array order, actions, balance_after, each expected facts key/value. Explanation required and meaningful for money events but not scored. Allow omitted/null balance on non-money; facts omitted or {} for bypass. Do not require exact explanation string, and do require exact original response for duplicate comparisons within your own service.
- Print per-delivery diff with session_id, seq, wave, expected/actual, elapsed time; avoid logs containing secrets. Summarize passed/total checks, failures, latency percentiles/max, skipped cases. Nonzero exit on failed asserted checks. A repeat run should use fresh service state or new isolated IDs if deliberately transforming fixtures; do not mutate official fixture silently.
- Execute locally and deployed HTTPS. Do not use practice scores as official score, and never hardcode fixture results. If actual Night 0 lacks a multi-match discriminator, leave D-01/02 unresolved until clarification.

## 6. Generated end-to-end scenario

Create synthetic session with source and recipient, default APPROVE, official R-ATO rule, recent SIM swap, existing payee outgoing and new payee attempt, freeze, duplicate, salary into frozen account; separate session with HOLD rule, capacity=2, internal LEGIT, external FRAUD, later payee confirmation, quota override, next-hour fresh quota. Interleave sessions and reorder events. Add malformed body, missing amount, invalid rail, unknown internal receiver, invalid then corrected seq, lost and late stale, update rule while pending, failed compilation. Expected state and response should be determined independently from official pipeline. Label generated suite synthetic, not organizer fixture.

## 7. Latency and reliability gates

| Measure | Official limit / local design target |
|---|---|
| /health first readiness | <=90s official; local warm target <1s |
| /decide max elapsed | <=8s official; internal target <=7.5s incl compile/gap |
| Gap timeout | 1500 ms from unresolved gap; not arrival timestamp |
| Out-of-order stagger | <=100 ms in wave |
| Late dropped event | >=4s after giving up slot |
| Load | ~30 concurrent requests, multiple sessions |
| Uptime | 48-hour evaluation window |

Record measured results rather than claiming target achieved. Measure network and cold-start separately. No runtime LLM if prohibited or unreliable; test deterministic path. Ensure host doesn't restart/scale across workers with isolated memory.

## 8. Release checklist and commands

```sh
python scripts/check_context_pack.py
python -m pytest -q tests/test_operators.py tests/test_features.py tests/test_rule_engine.py
python -m pytest -q tests/test_validation.py tests/test_ledger.py tests/test_sequence.py
python -m pytest -q
# after actual replay script exists and official fixture is available:
python scripts/replay_night0.py --base-url http://127.0.0.1:8000 --fixture reference/Night_Watch_Night_0.json
```

Commands are intended after agents implement files; current ZIP is not working code. Mark test suites NOT_RUN until executed. Mandatory before ship: full suite with no critical failures; official replay if available; unresolved source assumptions logged; clean production build; /health and /decide HTTPS smoke; measured max latency; no secrets; video and repository access. No score guarantee. If organizer file remains unavailable, explicitly report replay skipped and continue synthetic verification rather than invent results.
