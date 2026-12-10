# Request validation and exact error mapping

**Official basis:** PS §§5.1,7,8.4; RL §1.8. Grader's invalid test event has exactly one problem; error precedence when multiple defects is not specified. Avoid framework coercion and default FastAPI 422. `specs/request_schema.json` describes shape but cannot alone enforce exact Python types, semantics or error selection.

## 1. Exact codes

| HTTP | Code | Condition |
|---:|---|---|
| 400 | MALFORMED_JSON | Body invalid JSON, or root is not a JSON object |
| 400 | MISSING_FIELD | Required listed field absent/null, except explicit nullable fields |
| 400 | INVALID_FIELD | Present field wrong type/impossible value, e.g. nonpositive/noninteger amount, unknown rail, malformed timestamp |
| 400 | UNKNOWN_TYPE | type is a string not in 15 event types |
| 400 | UNKNOWN_SESSION | Non-start event has no existing SESSION_START |
| 400 | UNKNOWN_ACCOUNT | Money source or INTERNAL receiver not in session config.accounts |
| 409 | PAYLOAD_MISMATCH | Already accepted seq with a different payload |
| 409 | STALE_SEQ | Late event after missing seq was skipped |
| 422 | COMPILATION_FAILED | English compilation fails on valid start/update; never expected answer |

Error body exactly `{"error":"CODE"}` with corresponding status. 400 changes no state, not stored, no seq consumption. 409 no new state mutation/sequence turn. 422 consumes turn, cached; preserves previous rules on update and config/default on start. Do not expose stack trace to grader.

## 2. Suggested validation sequence

1. Read raw request bytes; strict JSON decoder (reject NaN/Infinity; root must be dict). JSON syntax/root failure → MALFORMED_JSON. Do not let JSON parser coerce numbers or strings. Content-Type is not a graded explicit error; parse body when possible.
2. Check envelope presence and strict types. `session_id` string, `seq` positive integer, `type` string, `ts` and `received_at` strings in exact format and calendar-valid. Unknown type → UNKNOWN_TYPE; wrong type (e.g. integer) → INVALID_FIELD. `received_at` not earlier than ts (declared invariant); never use it for business processing. Seq 1 always start in valid tests; do not invent post-end special errors.
3. Resolve existing session if any and canonical identity. For already accepted seq, return cached/await pending if exact match, mismatch if different. If skipped and seq behind cursor, STALE_SEQ. For unaccepted new event, validate all event-specific fields and nested blocks before registering/mutating. Unknown session non-start → UNKNOWN_SESSION. An invalid start must not create a session. Use short global lock when creating valid new session to avoid duplicate creation.
4. For each required field, distinguish absent/null (MISSING_FIELD) from wrong type (INVALID_FIELD). Nested block required and object; wrong type INVALID_FIELD; then validate its required subkeys. Only exceptions: optional memo missing/null; required counterparty.first_seen may be null. Validate all explicit enum fields. Unknown fields allowed and ignored for business semantics. No automatic trim, case changes, parsing numeric strings, or default missing required values. `rules` and config.rules guaranteed well-formed (RL §1.1); validate required outer field/block but do not create extra errors for English unknown fact or deliberate DSL type mismatch.
5. For money event, check positive integer amount, known account_id, and known INTERNAL receiver. Amount bool is invalid. For valid data sender account belongs to customer; a known account/customer mismatch is an impossible value but not explicitly mapped; see D-06. Only check receiver account membership for INTERNAL. Do not demand external X-account exists. Never require a new beneficiary to be registered before allowing transfer: rules govern that.
6. Normalize known fields for business processing, retain exact raw parsed canonical identity separately (D-03), parse datetime for calculation. No banking effects until ordered processing. Validate only currently available immutable state; validation must not read changing balance or rules to decide acceptance. Frozen and insufficient funds are valid 200 decisions, not 400 errors.

## 3. Strict scalar and collection semantics

| Input | Expected |
|---|---|
| amount 5000 | valid integer |
| amount 0, -1 | INVALID_FIELD |
| amount true, "5000", 5.5 | INVALID_FIELD |
| amount null/absent | MISSING_FIELD |
| success true/false | valid |
| success 1 or "true" | INVALID_FIELD |
| rail "npsb" | INVALID_FIELD (case-sensitive enum) |
| first_seen null (key present) | valid |
| first_seen omitted | MISSING_FIELD |
| first_seen "2026-02-30" | INVALID_FIELD |
| memo missing, null, "", Bangla | valid |
| memo 123 | INVALID_FIELD when memo applicable |
| customer null | MISSING_FIELD |
| customer [] | INVALID_FIELD |
| unknown extra field | accepted, ignored for business processing |
| valid JSON array root | MALFORMED_JSON |

Python `isinstance(True, int)` is true; use `type(x) is int`. Treat fractional JSON number or float lexical 5000.0 as not a whole-integer representation under proposed strict design (D-06). Do not assume arbitrary max int. Strict timestamp regex then parse calendar, enforce +06:00, no fractions. Date first_seen exact YYYY-MM-DD. Use source enums only; method, geo, bank, names, biller/merchant categories, source country are open strings. Config known account and integer balance/hold/gap fields; rulesets guaranteed well-formed. Avoid overly broad constraints that reject otherwise valid synthetic input (e.g. regex requiring account ID length, nonempty open strings, forcing country format, imposing undocumented cross-field business rules).

## 4. Validation tests and boundaries

Parametrize all 15 event types with valid envelope and required fields. For each required key and nested required key, test missing/null separately except nullable first_seen. Test unknown rail, age band, segment, entry mode, verdict, wrong timestamp/date, bool-as-int, wrong type, unknown account/internal recipient, unknown session, unknown type, malformed JSON, root primitives, huge integer, extra key. Test invalid then corrected same seq and invalid then missing gap; state and cache unchanged after invalid event. Test exact replay before/after rule change and conflict while buffered. Assert raw HTTP status and exact JSON error code, no default validation body. Do not create non-contract errors for rule-language missing/unknown facts. Negative / conflicting values not addressed by spec should be recorded as design choices in DECISIONS rather than assumed official expectations.
