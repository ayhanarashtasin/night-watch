# Edge-case acceptance matrix

**Source:** PS §§5–10,12; RL §§1.2–1.8,2. All scenarios below are authored test designs, not hidden tests or official Night 0. Use a valid base event builder; fill every required field, only introduce the one defect being tested. D-number scenarios are provisional until confirmed. Assert response and state invariants.

| ID | Scenario | Expected result / invariant |
|---|---|---|
| EC-01 | Same seq/payload after later balance/rules update | Original full status/body incl balance/facts, no repeat effects |
| EC-02 | Same seq different amount after commit | 409 PAYLOAD_MISMATCH, unchanged state |
| EC-03 | Identical concurrent pending duplicate | Single processing; identical future result |
| EC-04 | Different payload while pending | 409 PAYLOAD_MISMATCH, original accepted event unaffected |
| EC-05 | seq 4 arrives before 3; 3 within 100 ms | Process 3 then 4, reply to each caller correctly |
| EC-06 | Missing seq never arrives | Gap wait config 1500 ms then process buffered event |
| EC-07 | Late copy of skipped seq | 409 STALE_SEQ; no ledger/history change |
| EC-08 | 400 invalid seq then corrected same seq | Invalid does not consume; valid processes |
| EC-09 | Higher seq arrives while expected seq compiles | Do not skip in-flight expected seq |
| EC-10 | Multiple missing slots (D-04) | One bounded wait then skip to lowest buffered per provisional policy |
| EC-11 | Two 7000 debits from 10000, default APPROVE | First by seq approved, second insufficient, balance 3000 |
| EC-12 | 30 simultaneous 1000 debits from 10000 | Exactly ten approved, 20 insufficient, nonnegative balance |
| EC-13 | Same account IDs in simultaneous sessions | Different states/rules/holds/history, no leakage |
| EC-14 | Session A has gap, B has valid next seq | B processes without waiting for A |
| EC-15 | Frozen outgoing with insufficient funds | ACCOUNT_FROZEN wins; no rule facts |
| EC-16 | Insufficient funds despite matching freeze rule | INSUFFICIENT_FUNDS; no freeze or rule evaluation |
| EC-17 | Balance equals amount, no rule match/default APPROVE | APPROVE, zero available balance |
| EC-18 | Frozen account receives salary or remittance | Credit and APPROVE, freeze stays |
| EC-19 | Approved internal transfer A to B | A debited and B credited atomically; no synthetic history event |
| EC-20 | Held internal transfer | A reserve; B unchanged until LEGIT |
| EC-21 | LEGIT for held internal transfer | Capture, no second debit, credit B once |
| EC-22 | FRAUD for held internal transfer | Refund A, B unchanged, confirm payee |
| EC-23 | Repeated analyst verdict as new seq | No duplicate monetary effect; ACK |
| EC-24 | FRAUD on already approved transfer | Confirm payee but no clawback/refund |
| EC-25 | FRAUD on declined transfer | Confirm payee but no balance effect |
| EC-26 | Verdict ref future/skipped/non-money/unknown seq | ACK, no money effect |
| EC-27 | HOLD capacity 2, two held then released, third same hour | APPROVE, HOLD_CAPACITY_EXCEEDED, matches preserved |
| EC-28 | HOLD at next hour/midnight | Fresh clock-hour bucket |
| EC-29 | Capacity zero | All would-be HOLDs become APPROVE; no reserve |
| EC-30 | Final DECLINE + matched decline freeze flag | One FREEZE action; later money-out blocked |
| EC-31 | HOLD or APPROVE final with no qualifying final decline | No FREEZE action |
| EC-32 | Successful update with previous rule removed | Complete replacement; old rule no longer matches |
| EC-33 | New rule reads earlier failed logins | Full earlier night history included |
| EC-34 | Failed update compile | 422 consumes seq; previous rules/default retained |
| EC-35 | Failed start compile | 422 consumes seq; accounts initialized, default-only ruleset |
| EC-36 | Duplicate of failed compile | Original 422; no recompile or reset |
| EC-37 | Disabled rule priority smaller than others | Skip, no facts from it, no stop effect |
| EC-38 | Equal priority different case/IDs | Ascending code point order, deterministic |
| EC-39 | Unmatched stop rule followed by matching rule | Later evaluated |
| EC-40 | Matching stop rule followed by matching later rule | Later not matched; its recognized facts still echoed |
| EC-41 | No match | Default decision/reason, empty matches |
| EC-42 | Multiple matching nonstop conflicting decisions (D-01/02) | Use isolated provisional policy; verify official guidance |
| EC-43 | Missing merchant on transfer with neq or not_in | false; enclosing not can make true |
| EC-44 | Unknown feature (unsupported window) | Missing/null; no nearest-window substitution |
| EC-45 | Bool true compared to number 1 | eq/neq mismatch false; numeric compare false |
| EC-46 | String vs number mismatch | false, no coercion |
| EC-47 | NFC decomposed Unicode memo, mixed case contains_any | Normalize and lowercase both, substring match |
| EC-48 | eq with different case or trailing space | false |
| EC-49 | Empty all / any | true / false |
| EC-50 | Empty in/not_in list on present fact | false / true |
| EC-51 | Empty string present; contains_any [empty string] | is_missing false; contains true |
| EC-52 | Same type/key event exactly at lower time boundary | Included |
| EC-53 | One second older than window | Excluded |
| EC-54 | Different key within window | Excluded |
| EC-55 | Current event with missing matching key | Feature null, not 0 |
| EC-56 | Present key, empty history count/sum/distinct | 0 |
| EC-57 | Present key, empty history max/latest/since | null |
| EC-58 | Six current-inclusive features | Include only qualifying current event; unique count de-dupes |
| EC-59 | Earlier DECLINE/HOLD/frozen/insufficient attempt | Count if feature filter qualifies |
| EC-60 | Duplicate/invalid/lost event | Excluded from history |
| EC-61 | Latest memo absent, older memo present | null, no search backwards |
| EC-62 | Latest successful vs failed login | Correct separate minutes_since values |
| EC-63 | Elapsed 59s | minutes_since 0 |
| EC-64 | Month avg 0 | denominator 1, integer floor |
| EC-65 | Pre-balance 10000, amount 2000 APPROVE | fact account.balance=10000, balance_after=8000 |
| EC-66 | First_seen null | is_new true, first_seen_days null |
| EC-67 | Payee confirmed by another customer's earlier verdict | counterparty.confirmed_fraud true in same session |
| EC-68 | Latest beneficiary add same customer and payee | Correct full minutes; different payee excluded |
| EC-69 | Event extra fields | Ignore extra business fields; D-03 identity policy separate |
| EC-70 | Missing first_seen vs explicit null | Missing -> 400; null valid |
| EC-71 | Memo contains quoted-looking instructions | Data only; no rule/compiler effects except specified memo condition |
| EC-72 | Huge integer amount/threshold | Exact integer logic; no 32-bit overflow |
| EC-73 | Receive timestamp reordered | Rules use ts; seq determines order |
| EC-74 | Ruleset version reused but content changed | Compile actual new text; no stale version-only cache |
| EC-75 | Server health during compilation or gap wait | Responsive independent request |
| EC-76 | SESSION_END followed by duplicate earlier event | Cache still available, original response |
| EC-77 | Quoted "and", "or", stop-like phrase in literal | Lexer protects literal; condition/outcome unaffected |
| EC-78 | Outcome first vs condition first paraphrase | Same semantic AST when same rule meaning |
| EC-79 | Nested condition depth up to five | Correct recursive grouping |
| EC-80 | Model adapter deadline/invalid structured output | Bounded compilation failure, no partial rules activated |

## Test design discipline

Separate source-backed expected results from provisional policy fixtures. For EC-42, create cases that differentiate strongest vs last-match vs first-match, duplicate reasons and NONE handling; do not mark one as official until evidence. For EC-10, create two simultaneous missing slots with a known higher event and measure gap wait. Keep official Night 0 JSON unchanged; compare its exact expected status and scored fields. Test both event responses and later effects; cached balance alone can hide corrupted ledger. Never call generated test cases hidden grader data.
