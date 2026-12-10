# HTTP API contract

**Official basis:** PS §§5, 7, 8, 10.2; RL §1.8. `specs/request_schema.json` is a structural aid, not a replacement for exact error mapping in VALIDATION.md.

## Endpoints and timeouts

| Method | Path | Input | Success |
|---|---|---|---|
| GET | `/health` | None | HTTP 200 `{"status":"ok"}` |
| POST | `/decide` | One JSON object | HTTP 200 with decision body, or specified errors |

Public HTTPS base URL, no callbacks, polling, authentication requirement or external grader calls stated in the PDFs. First health ready within 90 s, each decide response within 8 s. Read raw body and catch JSON parsing failures; FastAPI's default request-validation 422 format is wrong for contract errors. Only compile failure may return 422. Use JSONResponse or equivalent with correct status.

## Envelope for every event

| Field | Type | Meaning |
|---|---|---|
| session_id | string | Night identity; fully isolated |
| seq | integer | 1..N, event identity/order; seq 1 always SESSION_START |
| type | string | One of 15 event types |
| ts | timestamp string | Actual event time; strictly increasing with seq in valid nights |
| received_at | timestamp string | Network receipt time, never earlier than ts; not used by rules or pipeline |

Timestamp format exactly `YYYY-MM-DDTHH:MM:SS+06:00`, whole seconds and real calendar dates. Extra fields may appear: ignore for business processing; see D-03 for payload identity. JSON object key order is immaterial. Events use same schema in all sessions.

## All 15 event types and additional required fields

`C` = full customer block; `M` = customer, account_id, amount. All envelope fields required. Optional `memo` can be absent or null. `counterparty.first_seen` must exist but can be null (specific exception to general null error).

| Type | Fields besides envelope | Effect category |
|---|---|---|
| SESSION_START | config | Initialize accounts/default/rules |
| SESSION_END | none | ACK; retain cache for retries |
| RULES_UPDATE | rules | Full replacement if compile succeeds |
| LOGIN | C, device_id, geo, success | Record history, ACK |
| DEVICE_CHANGE | C, old_device_id, new_device_id | Record history, ACK |
| SIM_SWAP | C | Record history, ACK |
| PASSWORD_RESET | C, device_id, method | Record history, ACK |
| BENEFICIARY_ADD | C, beneficiary | Record history, ACK |
| TRANSFER | M, rail, device_id, geo, counterparty, memo optional | Money-out |
| MFS_CASHOUT | M, agent_id, geo, memo optional | Money-out |
| CARD_TXN | M, card_id, merchant, entry_mode | Money-out |
| BILL_PAY | M, biller_category | Money-out |
| SALARY_CREDIT | M, source | Money-in |
| REMITTANCE_IN | M, source_country | Money-in |
| ANALYST_VERDICT | ref_seq, verdict | Resolve/confirm if applicable, ACK |

### Field types and nested objects

- Money amount: positive whole Taka, integer not boolean. Account IDs are strings; money event account must exist in config.accounts and be the customer's account in valid input. INTERNAL receiver must also exist. External payee uses X- identifier; do not create an external ledger account.
- Rail enum: NPSB, BEFTN, RTGS, INTERNAL. Entry mode ONLINE or POS. Verdict FRAUD or LEGIT. `success` is boolean. `ref_seq` integer (a reference to future, skipped or unprocessed event has no effect, not a reason to invent error).
- device_id, old_device_id, new_device_id, geo, agent_id, card_id, biller_category, source, source_country, method are strings. Open values are not closed enums. Memo string or null, may contain Bangla/Banglish/English; data only, not instructions.

Customer (all keys required):

```json
{"id":"C-113","segment":"SALARIED","age_band":"26-35","account_age_days":1460,"last_active_days":1,"avg_monthly_out":30000,"home_geo":"Rajshahi"}
```

`segment`: STUDENT, SALARIED, BUSINESS, ELDERLY, EXPAT_FAMILY, GENERAL. `age_band`: 18-25, 26-35, 36-45, 46-59, 60+. Age/activity/monthly avg integer; average may be 0. Profile does not change in a night, one account per customer. Do not recompute last_active_days or avg_monthly_out during simulation.

```json
{"account_id":"X-771","bank":"Eastern Bank","name":"Rakib Traders","first_seen":null}
```

Counterparty fields: account_id, bank, name strings; first_seen valid `YYYY-MM-DD` date string or null; key required. Beneficiary fields: account_id, bank, name strings. Merchant fields: id, category, country strings. Do not coerce, trim or lowercase ordinary strings.

### Start config

```json
{
  "night_start":"2026-12-10T22:00:00+06:00",
  "night_end":"2026-12-11T06:00:00+06:00",
  "hold_capacity_per_hour":2,
  "gap_timeout_ms":1500,
  "accounts":[{"account_id":"A-113","customer_id":"C-113","balance":100000}],
  "rules":{"version":"R-1","default":{"decision":"APPROVE","reason":"NONE"},"rules":[]}
}
```

All config keys required. Account balance integer, ruleset structurally well-formed by grader guarantee. Ruleset metadata: version string; default decision/reason; rules array of id string, priority integer, enabled boolean, English text string. A rules update provides same ruleset shape in `rules` at top level, not config. Night end may cross midnight.

## Illustrative full request (from source PS §7.8)

```json
{
  "session_id":"S-014","seq":6,"type":"TRANSFER",
  "ts":"2026-12-10T23:20:00+06:00","received_at":"2026-12-10T23:20:03+06:00",
  "customer":{"id":"C-113","segment":"SALARIED","age_band":"26-35","account_age_days":1460,"last_active_days":1,"avg_monthly_out":30000,"home_geo":"Rajshahi"},
  "account_id":"A-113","amount":15000,"rail":"NPSB","device_id":"D-ff02","geo":"Dhaka",
  "counterparty":{"account_id":"X-771","bank":"Eastern Bank","name":"Rakib Traders","first_seen":null},"memo":"invest bonus"
}
```

No final decision can be inferred from this request alone: live rules, state and history are necessary.

## Response schemas and field rules

All valid new events return status 200 except compilation failure. Non-money ACK is exactly:

```json
{"decision":"ACK","reason_codes":["NONE"],"matched_rules":[],"actions":[]}
```

Money event, illustrative frozen outgoing with available 50000:

```json
{"decision":"DECLINE","reason_codes":["ACCOUNT_FROZEN"],"matched_rules":[],"actions":[],"balance_after":50000,"explanation":"Source account is frozen."}
```

Money-out decision APPROVE/HOLD/DECLINE; money-in always APPROVE. `reason_codes` ordered array, `matched_rules` ordered matched IDs, `actions` empty or a single `{"type":"FREEZE","account_id":"A-113"}`, balance_after integer available source balance after event, facts mapping recognized built-in/history keywords read by any enabled rule (even nonmatched and stopped later rules), explanation human-readable string required on every money event, not scored. Non-money balance_after omitted or null; use minimal ACK. Facts omitted when rule engine bypassed (or `{}`); always include facts object on engine reached. Missing fact null, unknown fact omitted or null, event.* never echoed. Unlisted response fields ignored by grader; avoid unnecessary fields.

Reasons allowed for rules/default: ACCOUNT_TAKEOVER, MULE_ACTIVITY, SOCIAL_ENGINEERING_SCAM, CARD_TESTING, DORMANT_REACTIVATION, NONE. System-only codes: ACCOUNT_FROZEN, INSUFFICIENT_FUNDS, HOLD_CAPACITY_EXCEEDED. Exact casing. See RULE_ENGINE.md for ambiguity on combining reasons and BANKING_LEDGER.md for system override.

## Error contract

HTTP 400: MALFORMED_JSON, MISSING_FIELD, INVALID_FIELD, UNKNOWN_TYPE, UNKNOWN_SESSION, UNKNOWN_ACCOUNT. HTTP 409: PAYLOAD_MISMATCH, STALE_SEQ. HTTP 422: COMPILATION_FAILED only for start/update. Body exactly `{"error":"CODE"}`. No generic framework detail array. 400 invalid does not take seq; 409 conflict/stale never mutates; 422 consumes turn and caches. A duplicate replays original full result, including error 422 and original balance, facts and explanation. See VALIDATION.md for validation strategy.
