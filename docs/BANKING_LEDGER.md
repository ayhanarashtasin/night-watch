# Banking ledger, decisions and analyst verdicts

**Official basis:** PS §§7.7, 8, 10.1–10.5; RL §§1.5–1.6. The proposed internal representation is available balance + explicit hold records. All monetary values are integer Taka.

## 1. State and invariants

For each session, initialize balance map from config.accounts, customer-account mapping, empty frozen set, empty hold records, empty hold usage by Dhaka date/hour, empty confirmed fraud payee set. No state shared across sessions. Use account_id as key for balances and freeze, seq as key for holds and records. Each customer owns exactly one account; profile stays constant. Available balance is opening balance + applied credits − approved debits − currently reserved amounts − captured debits (do not count a captured reserve twice). Represent it directly as `balances[account_id]` and update incrementally. A held amount is not spendable. Freeze does not move money or erase holds. Every valid new processed event is recorded, regardless of money effect. Do not mutate event profiles or first_seen.

## 2. Exact money decision pipeline (order is mandatory)

1. Incoming money (SALARY_CREDIT / REMITTANCE_IN): credit amount, return APPROVE, `["NONE"]`, empty matches/actions, balance_after. Even frozen. No rules/facts.
2. Outgoing source frozen: DECLINE, `["ACCOUNT_FROZEN"]`, empty matches/actions, unchanged balance. Do not check insufficient funds or rules.
3. Outgoing amount greater than available balance: DECLINE, `["INSUFFICIENT_FUNDS"]`, empty matches/actions, unchanged balance. Equal balance is sufficient. No rules.
4. Evaluate live rules with pre-event state and historical facts; output pre-capacity decision, reasons, matched rules, facts. No money mutation during rule evaluation.
5. If pre-capacity decision HOLD and hourly quota exhausted, override final decision to APPROVE and reason_codes to `["HOLD_CAPACITY_EXCEEDED"]`; matched rules and facts unchanged. This is intentional, never convert to DECLINE to protect money.
6. If final decision DECLINE and any matched DECLINE rule has freeze true, add source to frozen set and actions exactly `[{"type":"FREEZE","account_id": source}]`. Otherwise actions empty. A HOLD or APPROVE cannot freeze from a rule match.
7. Apply final financial effect, compute balance_after (available source balance), build explanation faithful to actual outcome, commit result and event history and cache once. Early pipeline responses also commit record. Non-money events do not use this pipeline.

## 3. Money transitions

| Event/decision | Source available balance | Receiver balance | Other effect |
|---|---|---|---|
| Salary or remittance | +amount | N/A | Always approve |
| Outgoing APPROVE, external or card/bill/MFS | −amount | No local credit | Final debit |
| INTERNAL APPROVE | −amount | +amount | Both atomic |
| Any outgoing HOLD | −amount | Unchanged | Create OPEN hold; consume one hour quota |
| Any outgoing DECLINE | unchanged | unchanged | Optional freeze only from pipeline |
| FRAUD on OPEN HOLD | +reserved amount | unchanged | RELEASED |
| LEGIT on OPEN HOLD (external) | unchanged | no local credit | CAPTURED |
| LEGIT on OPEN HOLD (INTERNAL) | unchanged | +reserved amount | CAPTURED |

INTERNAL receiver must be a known A-account from same config. External receiver X-account is not part of ledger. No synthetic receiver event for an approved or captured INTERNAL credit: ledger changes only; history has original transfer and actual analyst events. Atomic source and receiver changes even if another request references the recipient. Do not recompute history from net ledger change; features measure event attempts, not realized debits.

## 4. HOLD capacity

Quota is per simulated Dhaka clock hour of the held event's `ts`, not arrival/processing wall time or rolling last 60 minutes. Recommended key `(year, month, day, hour)` derived from timezone-aware ts. `hold_used[key]` starts zero. Count only FINAL HOLDs, including a default HOLD if no rule matches. Check and increment within the same ordered atomic event. Do not refund quota when analyst resolves hold or freeze occurs. A HOLD changed to APPROVE consumes no quota. A new clock hour starts a new bucket. Capacity zero means all rule HOLDs become APPROVE. Source frozen/insufficient-funds path does not touch capacity.

Example: capacity 2, at 23:05 and 23:20 final HOLD, at 23:30 another rule HOLD becomes APPROVE even if 23:05 hold was already released; at 00:05 capacity is fresh. A late-delivered event retains the hour of its ts once ordered.

## 5. Analyst verdict algorithm

ANALYST_VERDICT has `ref_seq` and `verdict` FRAUD/LEGIT. Lookup only previously committed records for same night. Invalid future/skipped/never-processed/non-money or non-HOLD reference produces no money effect and is still a valid ACK. Do not retroactively edit previous responses or balances except current hold resolution.

```python
record = state.records_by_seq.get(event.data['ref_seq'])
if record is not None:
    if record.event.type == 'TRANSFER' and verdict == 'FRAUD':
        state.confirmed_fraud_payees.add(record.event.data['counterparty']['account_id'])
    hold = state.holds.get(ref_seq)
    if hold is not None and hold.status == 'OPEN':
        if verdict == 'FRAUD':
            state.balances[hold.source] += hold.amount
            hold.status = 'RELEASED'
        elif verdict == 'LEGIT':
            if hold.internal_receiver is not None:
                state.balances[hold.internal_receiver] += hold.amount
            hold.status = 'CAPTURED'
# Always commit this valid event's ACK; never rerun rule engine.
```

FRAUD verdict on a processed TRANSFER confirms payee regardless of original APPROVE/HOLD/DECLINE, including insufficient/frozen decline. Confirmation is session-scoped, permanent for later transfers to same payee by any customer, initially false. A verdict on a previously approved or declined payment does NOT claw back or credit money. Only open holds have monetary resolution. Repeated identical verdict deliveries are exact replay; a distinct subsequent verdict event for an already resolved hold does not move money again. Contradictory later verdicts: hold remains resolved; see D-05 for chosen payee-confirmation interpretation. Freeze does not prevent resolving an existing hold or receiving credits. No expiry, auto-resolution or end-of-night refund is specified; do not invent one.

## 6. Worked scenario (synthetic, not official Night 0)

Initial A=10000, B=2000, capacity 2/hour. Rule outcomes below are supplied by an illustrative evaluator stub.

| seq | Event | Final | A | B | Hold state |
|---:|---|---|---:|---:|---|
| 1 | SESSION_START | ACK | 10000 | 2000 | — |
| 2 | A->B INTERNAL 3000 | HOLD | 7000 | 2000 | 2 OPEN |
| 3 | Analyst LEGIT ref 2 | ACK | 7000 | 5000 | 2 CAPTURED |
| 4 | Repeat LEGIT as new seq | ACK | 7000 | 5000 | unchanged |
| 5 | A external transfer 2000 | HOLD | 5000 | 5000 | 5 OPEN |
| 6 | FRAUD ref 5 | ACK | 7000 | 5000 | 5 RELEASED; payee confirmed |
| 7 | A transfer 1000, rule HOLD same hour | APPROVE (capacity exceeded) | 6000 | 5000 | no new hold |
| 8 | A outgoing 1000, rule DECLINE+FREEZE | DECLINE | 6000 | 5000 | A frozen |
| 9 | A salary 10000 | APPROVE | 16000 | 5000 | A stays frozen |
| 10 | A outgoing 1 | DECLINE (ACCOUNT_FROZEN) | 16000 | 5000 | unchanged |

Duplicate seq 2 must replay original HOLD response with balance_after=7000 even now; no receiver credit or reserve a second time. A later transfer from B to confirmed payee reads true if a rule references `counterparty.confirmed_fraud`.

## 7. Tests and correctness gates

Verify balance not negative after outgoing approvals/reservations, exact funds accepted, incoming frozen credited, internal credit source/recipient atomic, duplicate never double apply, quota exhaustion overrides only reason/decision, FRAUD release restores reserved amount exactly once, LEGIT capture never debits twice, repeated/invalid ref safe, prior confirmed payee available to a new rule, and history includes denied attempts. Use integer arithmetic throughout. Test source and recipient balances independently and after verdict. No hidden score claims.
