# Decisions, assumptions and unresolved specification questions

This file is the integrator-owned decision log. **Do not mistake a proposed implementation choice for an organizer rule.** Sources reviewed: supplied Problem Statement and Rule Language. Night 0 JSON is in the repo root and is replayed by tests/test_night0.py. The Participant Guidelines PDF was not supplied. Obtain official materials/clarifications when possible; do not fabricate an answer. If official clarification contradicts a provisional choice, update policy and regression tests in a single reviewed commit.

## 1. Open contract questions (prioritize D-01 and D-02)

| ID | Question / source gap | Provisional design until evidence | Impact / test |
|---|---|---|---|
| D-01 | Multiple matching non-stop rules have different outcomes. PS §10.2 and RL §1.2 specify stop/default/freeze, but no explicit precedence. | Isolated `combine_matches`: DECLINE > HOLD > APPROVE among matched rules; default only if none. | High: decision, money, consequence score. Compare official examples/discriminating tests. |
| D-02 | PS §8.2 says ordered reason_codes from matched rules; deduplication and NONE coexistence not explicitly specified. | First-seen unique codes in evaluation order; drop NONE if another fraud reason exists, otherwise [NONE]. Keep matches complete. | High: exact response checks. Verify against organizer; no hidden-score claim. |
| D-03 | PS §§7.2,8.4: ignore extra fields, but duplicate identity is same payload. Exact equivalence including extras or received_at not spelled out. Some registry candidates name paths absent from normal event shape (LOGIN.amount, MFS_CASHOUT.device_id). | **IMPLEMENTED (changed 10 Dec 19:30):** fingerprint = canonical JSON of the fields the PS lists for the event type, **excluding `received_at`** (network metadata no rule uses), so a redelivered duplicate with a fresh receipt time still replays the cached answer. Unlisted fields are ignored for identity and for business logic (events are projected to listed fields). | Medium: payload mismatch and edge feature tests. Ignore object key order; distinguish bool vs int. |
| D-04 | PS §6.2 gap timeout 1500 ms, but several consecutive missing slots and reset semantics not explicit. | Start one monotonic timer per continuous missing gap when higher event buffered; on expiry recheck then skip to lowest buffered seq. Do not extend timer on more higher arrivals. | High: ordering/latency. Test multi-slot gap, confirm actual practice waves. |
| D-05 | PS §10.4 repeated verdict no more effect; contradictory new FRAUD verdict on already LEGIT-resolved transfer not explicitly discussed. | No repeat money effect; any later FRAUD on a processed transfer confirms payee (monotonic set). Never unconfirm on LEGIT. | Medium: test repeated and contradictory verdicts separately; ask organizer if relevant. |
| D-06 | PS §8.4 lists impossible value validation, but not every cross-field inconsistency or float lexical representation. Valid nights guarantee increasing ts, account ownership, fixed profile. | Strict int (`type(x) is int`), reject 5000.0 as noninteger representation; enforce timestamp format/calendar, received_at >= ts, positive seq; known account/customer mismatch as INVALID_FIELD. Do not add arbitrary ID/string/date-range checks or error codes. Reference future/skipped seq accepted as no-effect verdict. | Medium: invalid field tests, avoid over-validation. Clarify if fixtures reveal different expectations. |
| D-07 | PS §5.1 grader timeout has no money effect; no detailed server-side recovery protocol for late or cancelled response. | Avoid timeout through deadline margin, staged commit, bounded compiler, no late mutations. Keep shared futures shielded. If unexpected overrun occurs, document and contain; do not fabricate success/error contract. | High: ledger reliability. Timeouts should be absent in tested load. |
| D-08 | Valid sequence ends at SESSION_END; behaviour for new seq beyond end and second different start not described. | Retain ended state/cache and allow exact duplicates. Do not invent a new business rule; invalid post-end scenarios out of guaranteed valid input. Prevent resetting existing session on duplicate start. | Low unless organizer clarifies. |
| D-09 | Number/type of allowed external runtime models, submission video length and conduct details are in missing Participant Guidelines. | Deterministic local compiler default. No third-party transmission of official inputs or runtime model use without checking guidelines. Video length/form fields verified before submit. | Release blocker for conduct; runtime fallback optional. |

Questions to send organizer (if clarification channel permits):

1. When enabled matching rules with stop=false produce APPROVE, HOLD and DECLINE, what final decision and reason_codes are expected? If reasons repeat or NONE is present, preserve duplicates or deduplicate; keep NONE alongside other reasons?
2. With multiple missing seq numbers, does the gap timeout apply once to the entire gap or separately per missing sequence? Does an arriving higher sequence reset it?
3. Do payload comparisons include received_at and unknown extra fields, and can extra fields specifically named in historical feature definitions count when normally absent from event type?
4. Is external runtime LLM/API use allowed by participant rules? Where are full practice JSON and guidelines available?

Do not block the entire implementation waiting for clarification: build source-backed components and keep policy-dependent tests explicitly separate.

## 2. Engineering decisions (proposed, not mandated)

| ID | Decision | Rationale / tradeoff |
|---|---|---|
| A-01 | Python + FastAPI + asyncio + Uvicorn | Fast implementation, strict int and async support; no specific language required. |
| A-02 | One process/replica, in-memory session state | Avoid distributed locking complexity in 4h. Loses state on restart; reliable host mandatory. |
| A-03 | Serialized per-session runner, parallel across sessions | Seq ordering and shared-account/payee/rules state atomic. |
| A-04 | Generic registry-driven history engine | 49 exact features, avoid copy-paste drift; simple scans initially, profile before index. |
| A-05 | Compile only at start/update, deterministic primary | Avoid latency/nondeterminism and API availability risks; optional bounded validated fallback only if approved. |
| A-06 | Recursive AST instead of generated executable source | Safe, testable semantics and no eval/exec. |
| A-07 | Exact immutable cache, keep state after end for duplicates | Idempotency; memory growth monitor, no premature TTL. |
| A-08 | Separate worktrees, shared contracts frozen by I | Prevent concurrent agent overwrite/incompatible interfaces. |
| A-09 | English context files and source references | Consistent technical names for coding agents; user-facing explanation can be Bangla. |
| A-10 | Facts omitted on bypass, unknown facts omitted | Both allowed by source; canonical consistent response. Non-money ACK minimal. |
| A-11 | Raw JSON parse + explicit custom validation | Exact HTTP codes, no FastAPI automatic 422/coercion. |
| A-12 | Deadline design margin <=7.5s target | Official hard limit 8s; test measured latency. |

## 3. Decision update template

```text
ID:
Date/time (Bangladesh):
Status: OPEN / PROVISIONAL / CONFIRMED / SUPERSEDED
Official source / organizer exact clarification:
Chosen behavior:
Reason / alternatives:
Affected modules, tests and requirements:
Reviewed by:
```

Current state: D-01–D-09 not officially resolved in this pack. A-01–A-12 are recommendations for integrator approval. No official evaluation results or claims of full compliance. Update this log before final submission with actual evidence and any residual risk.

## 4. Implementation decisions taken during the build (10 Dec 2026)

| ID | Decision | Evidence / reason |
|---|---|---|
| B-01 | Rule translation by Groq `openai/gpt-oss-120b` (medium reasoning) at SESSION_START / RULES_UPDATE only; ≤4 rules per call, parallel calls; output validated against the keyword table; cache by exact text. PS §2 explicitly allows "an AI API". | 14/14 check set, 8/8 holdout, 1.9–4.2 s per call |
| B-02 | Fallbacks on rate limit / outage: `qwen/qwen3.8-27b`, then `openai/gpt-oss-20b`, with per-model cooldowns. | holdout 8/8 and 7/8; Groq free tier = 8K tokens/min per model |
| B-03 | After a 422, recompile in the background and install the ruleset for later events if no newer RULES_UPDATE was processed (RL §1.8: later answers are graded against the correct rules). The 422 response itself is never changed. | `test_background_recovery_after_transient_422`, `test_recovery_never_overrides_newer_ruleset` |
| B-04 | Duplicate fingerprint excludes `received_at` and unlisted fields (D-03). | `test_validation_errors` (later receipt time replays the cached answer) |
| B-05 | Unknown facts are named `unknown.*` by the translator and always evaluate as missing; they are not echoed in `facts`. | RL §1.6 item 5 |

## 5. Organizer clarifications — CONFIRMED (received 10 Dec 2026, during the build window)

Source: message from the organizing team, relayed by the team lead.

| ID | Official answer | Implementation |
|---|---|---|
| D-01 | "The rule engine chooses the strictest decision among the matched rules: DECLINE > HOLD > APPROVE." | `app/rules.py::combine` (unchanged; already matched) |
| D-02 | "reason_codes contains reasons only from matched rules whose decision is the winning rule-engine decision, not from every matched rule." | `combine` now returns `[r.reason for r in matched if r.decision == winning]` in evaluation order. The clarification does not mention de-duplication or dropping `NONE`, so neither is done (literal reading). Test: `test_multi_match_strictest_decision_and_winning_reasons`. |
| D-03 | "A duplicate has the same session_id, seq, and payload, except that received_at may differ." | `fingerprint` excludes `received_at` (already implemented; tested in `test_validation_errors`). |

## 6. Senior audit (10 Dec 2026, ~20:40) — fixes applied

| Audit item | Status |
|---|---|
| #2 typed mismatch on gt/gte/lt/lte rejected and coerced by retry | FIXED: any value kept; evaluator returns false for non-numbers |
| #3 trailing newline / non-ASCII digits in timestamps → 500 | FIXED: ASCII `[0-9]` + fullmatch + same parser as ts_epoch → 400 INVALID_FIELD |
| #5 httpx per-phase timeout | FIXED: each Groq call wrapped in asyncio.wait_for; budget 6.5 s |
| #6 look-alike keywords | MITIGATED: explicit disambiguation lines in the prompt |
| #7 gap waits stacking (slow compile / several gaps in one wave) | FIXED: gap timer anchored to the earliest waiting event's arrival |
| #8 background recovery after SESSION_END / on permanent errors | FIXED: stops when the night ended; no retry on auth / bad default |
| #9 recovery holding shared in-flight futures | FIXED: background compiles never register in _INFLIGHT |
| #10 identical retries on bad output | FIXED: model cooled down 1 s (rotates) and seed varies per attempt |
| #11 global parameter dropping, `<think>` parsing | FIXED: per-model, only on explicit "unsupported"; `<think>` blocks stripped |
| #12 truncation | FIXED: finish_reason=length treated as bad output (retry/rotate) |
| #13 freeze outside nested then, missing value, multi-key nodes, IndexError | FIXED |
| #14 unknown-fact retries | FIXED: at most one re-ask, only with > 3.5 s left |
| #15 invalid default enum | FIXED: 400 INVALID_FIELD, no session created |
| #19 partial chunk successes discarded | FIXED: cached before raising |
| #20 Dockerfile signal forwarding | FIXED: `exec uvicorn` |
| #21 quoted text as instructions | MITIGATED: explicit prompt line |
| #1 Groq free-tier TPM | NOT FIXABLE IN CODE IN TIME: requires Groq Developer tier; mitigations: cache, 3 models, cooldowns, background recovery |
| #4 late mutation after an 8 s timeout | NOT CHANGED: causes (#5, #7) removed instead; skipping processing would create new divergence |
| #16, #17, #18 | NOT CHANGED: inputs the grader guarantees valid / trade-offs documented |
| #22 multi-match | RESOLVED by organizer clarification (section 5) |

## 7. Translator switched to Gemini (10 Dec 2026, 21:27)

Measured on the 22-rule check (14 main + 8 holdout) with the production prompt:
`gemini-2.5-flash` 14/14 + 8/8 at 1.0–2.6 s per call; `gemini-3.8-flash` 14/14 + 8/8 but 2.9–7.8 s
(too slow for the 8 s limit); `gpt-oss-120b` 14/14 + 8/8 at 1.9–4.6 s but Groq free tier allows about
one call per minute per model. Production: primary `gemini-2.5-flash` (paid key, no practical rate
limit), fallbacks `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b` (set as Render env vars).
