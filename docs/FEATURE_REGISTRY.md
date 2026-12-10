# Feature registry and historical fact engine

**Source:** Rule Language §§1.4–1.6 and §2, pp. 5–15; Problem Statement §§8.2, 10.2, 10.4.

**Inventory:** 36 event-field keywords, 8 built-in facts, 49 expanded historical feature keywords. `specs/feature_registry.json` contains the exact same definitions. No arbitrary windows or aliases.

## 1. Event-field allowlist

| Keyword | Meaning |
|---|---|
| `event.type` | Event type |
| `event.amount` | Amount in whole Taka (money events) |
| `event.account_id` | Customer account |
| `event.customer.id` | Customer ID |
| `event.customer.segment` | Customer segment |
| `event.customer.age_band` | Customer age band |
| `event.customer.account_age_days` | Days since account opened |
| `event.customer.last_active_days` | Days since activity before tonight |
| `event.customer.avg_monthly_out` | Average monthly outgoing Taka |
| `event.customer.home_geo` | Usual city/district |
| `event.geo` | Event location |
| `event.device_id` | Device used |
| `event.rail` | Transfer rail |
| `event.memo` | Customer text; optional/nullable |
| `event.counterparty.account_id` | Payee account |
| `event.counterparty.bank` | Payee bank |
| `event.counterparty.name` | Payee name |
| `event.counterparty.first_seen` | First payment date or null |
| `event.agent_id` | Cash-out agent |
| `event.card_id` | Card used |
| `event.merchant.id` | Merchant ID |
| `event.merchant.category` | Merchant category |
| `event.merchant.country` | Merchant country |
| `event.entry_mode` | ONLINE or POS |
| `event.biller_category` | Bill category |
| `event.source` | Salary source |
| `event.source_country` | Remittance source country |
| `event.success` | Login success boolean |
| `event.old_device_id` | Old device |
| `event.new_device_id` | New device |
| `event.method` | Password reset method |
| `event.beneficiary.account_id` | Saved payee account |
| `event.beneficiary.bank` | Saved payee bank |
| `event.beneficiary.name` | Saved payee name |
| `event.ref_seq` | Referenced event seq |
| `event.verdict` | FRAUD or LEGIT |

Read a recognized dotted path from the current event only. Absent/null values are missing; empty strings are present. Arrays cannot be indexed by paths. Do not expose arbitrary extra fields as new facts. See `DECISIONS.md` for the handling of schema-extra fields on features that explicitly name an otherwise absent path.

## 2. Built-in facts

| Keyword | Type | Applicability and calculation |
|---|---|---|
| `account.balance` | integer | TRANSFER, MFS_CASHOUT, CARD_TXN, BILL_PAY: Available balance before current event. |
| `txn.hour` | integer | TRANSFER, MFS_CASHOUT, CARD_TXN, BILL_PAY: Dhaka clock hour of event.ts, 0-23. |
| `txn.geo_is_home` | boolean | Money-out events that carry a geo (TRANSFER, MFS_CASHOUT): exact equality of event.geo and customer.home_geo. **Missing (null) on CARD_TXN and BILL_PAY**, which have no geo (RL §1.5). |
| `txn.amount_pct_of_monthly_avg` | integer | TRANSFER, MFS_CASHOUT, CARD_TXN, BILL_PAY: Floor(amount * 100 / max(1, customer.avg_monthly_out)). |
| `counterparty.is_new` | boolean | TRANSFER: counterparty.first_seen is null. Do not infer from this night history. |
| `counterparty.first_seen_days` | integer | TRANSFER: Dhaka calendar date of ts minus first_seen in days; null when first_seen null. |
| `counterparty.confirmed_fraud` | boolean | TRANSFER: Whether this payee was confirmed by an earlier FRAUD verdict on a processed TRANSFER. False initially. |
| `counterparty.mins_since_beneficiary_add` | integer | TRANSFER: Full minutes since latest earlier BENEFICIARY_ADD for same customer and matching beneficiary.account_id; null if none. |

Do not update `counterparty.first_seen` when a transfer succeeds; it is provided input data. A prior FRAUD verdict updates confirmed fraud separately for all future transfers to that payee in the same session. `txn.amount_pct_of_monthly_avg` should use integer `//` to avoid floating-point loss. Use the current event's timestamp, not wall-clock time or `received_at`.

## 3. Exact historical feature catalog

Abbreviations: OUT = TRANSFER, MFS_CASHOUT, CARD_TXN, BILL_PAY; MFS = MFS_CASHOUT; CARD = CARD_TXN; TR = TRANSFER; CUST = customer.id; ACCT = account_id; CP = counterparty.account_id; DEV = device_id; CARD-ID = card_id. An em dash for window means whole earlier night history. All windows include both endpoints. The matching key is the same on candidate and current event. The current event is included only where explicitly marked YES. Count/sum/distinct empty = 0; max/latest/minutes empty = null. Missing current key = null regardless of aggregation.

| Exact keyword | Candidate types | Key | Window (min) | Aggregation / filter / selected value | Include current | Empty |
|---|---|---|---:|---|---|---|
| `f.agents_90m` | MFS | ACCT | 90 | distinct_count; agent_id | YES | 0 |
| `f.bills_20m` | BILL_PAY | ACCT | 20 | count | No | 0 |
| `f.card_30m` | CARD | CARD-ID | 30 | count | No | 0 |
| `f.card_cnt_5m` | CARD | CARD-ID | 5 | count | No | 0 |
| `f.card_count_10m` | CARD | CARD-ID | 10 | count | No | 0 |
| `f.card_max_120m` | CARD | CARD-ID | 120 | max; amount | YES | null |
| `f.card_max_30m` | CARD | CARD-ID | 30 | max; amount | No | null |
| `f.card_txn_15m` | CARD | CARD-ID | 15 | count | No | 0 |
| `f.cash_count_60m` | MFS | CUST | 60 | count | No | 0 |
| `f.cash_max_45m` | MFS | ACCT | 45 | max; amount | No | null |
| `f.cashouts_10m` | MFS | ACCT | 10 | count | No | 0 |
| `f.cp_senders_30m` | TR | CP | 30 | distinct_count; account_id | YES | 0 |
| `f.cust_amt_60m` | TR, LOGIN | CUST | 60 | sum; amount | No | 0 |
| `f.dev_big_60m` | TR, MFS | DEV | 60 | count; amount gte 10000 | No | 0 |
| `f.dev_fail_30m` | LOGIN | DEV | 30 | count; success eq false | No | 0 |
| `f.dev_people_60m` | LOGIN, TR | DEV | 60 | distinct_count; customer.id | No | 0 |
| `f.devices_60m` | LOGIN | CUST | 60 | distinct_count; device_id | No | 0 |
| `f.failed_25m` | LOGIN | CUST | 25 | count; success eq false | No | 0 |
| `f.failed_logins_20m` | LOGIN | CUST | 20 | count; success eq false | No | 0 |
| `f.failed_logins_30m` | LOGIN | CUST | 30 | count; success eq false | No | 0 |
| `f.failed_logins_45m` | LOGIN | CUST | 45 | count; success eq false | No | 0 |
| `f.failed_logins_60m` | LOGIN | CUST | 60 | count; success eq false | No | 0 |
| `f.last_memo` | TR | ACCT | — | latest_value; memo | No | null |
| `f.last_out_memo` | TR, MFS | ACCT | — | latest_value; memo | No | null |
| `f.last_reset_method` | PASSWORD_RESET | CUST | — | latest_value; method | No | null |
| `f.mins_since_device_change` | DEVICE_CHANGE | CUST | — | minutes_since | No | null |
| `f.mins_since_fail` | LOGIN | CUST | — | minutes_since; success eq false | No | null |
| `f.mins_since_login` | LOGIN | CUST | — | minutes_since; success eq true | No | null |
| `f.mins_since_out` | OUT | ACCT | — | minutes_since | No | null |
| `f.mins_since_reset` | PASSWORD_RESET | CUST | — | minutes_since | No | null |
| `f.mins_since_sim_swap` | SIM_SWAP | CUST | — | minutes_since | No | null |
| `f.new_device` | DEVICE_CHANGE | CUST | — | latest_value; new_device_id | No | null |
| `f.out_cnt_60m` | OUT | ACCT | 60 | count | No | 0 |
| `f.out_count_10m` | OUT | ACCT | 10 | count | No | 0 |
| `f.out_count_15m` | OUT | ACCT | 15 | count | No | 0 |
| `f.out_count_20m` | OUT | ACCT | 20 | count | No | 0 |
| `f.out_count_25m` | OUT | ACCT | 25 | count | No | 0 |
| `f.out_count_30m` | OUT | ACCT | 30 | count | No | 0 |
| `f.out_new_sum_90m` | TR | ACCT | 90 | sum; counterparty.first_seen is_missing null; amount | No | 0 |
| `f.out_sum_15m` | OUT | ACCT | 15 | sum; amount | No | 0 |
| `f.out_sum_30m` | OUT | ACCT | 30 | sum; amount | No | 0 |
| `f.out_sum_30m_inc` | OUT | ACCT | 30 | sum; amount | YES | 0 |
| `f.out_sum_60m` | OUT | ACCT | 60 | sum; amount | No | 0 |
| `f.out_sum_90m` | OUT | ACCT | 90 | sum; amount | No | 0 |
| `f.payers_60m` | TR | CP | 60 | distinct_count; account_id | No | 0 |
| `f.senders_15m` | TR | CP | 15 | distinct_count; account_id | YES | 0 |
| `f.senders_to_cp_60m` | TR | CP | 60 | distinct_count; account_id | YES | 0 |
| `f.small_card_10m` | CARD | CARD-ID | 10 | count; amount lte 100 | No | 0 |
| `f.tr_max_60m` | TR | ACCT | 60 | max; amount | No | null |

The six current-inclusive keywords: `f.agents_90m`, `f.card_max_120m`, `f.cp_senders_30m`, `f.out_sum_30m_inc`, `f.senders_15m`, `f.senders_to_cp_60m`. There are exactly six, not five.

## 4. Recommended generic evaluator

```python
def compute_feature(spec, event, history):
    key = read_path(event, spec.matching_key)
    if is_missing(key):
        return None
    t = event_ts(event)
    candidates = list(history)  # only this session, already committed in seq order
    if spec.include_current:
        candidates.append(event)
    qualifying = [h for h in candidates
        if h.type in spec.event_types
        and present_and_type_equal(read_path(h, spec.matching_key), key)
        and (spec.window_minutes is None or
             t - timedelta(minutes=spec.window_minutes) <= event_ts(h) <= t)
        and passes_filter(h, spec.filter)]
    return aggregate(qualifying, spec, t)
```

This pseudocode is a design, not production code. Never add current event to history before computing facts. History contains every valid event processed (including declined, frozen, insufficient-funds, held, and credits), not just successful debits. Exclude invalid, dropped, stale, duplicate deliveries. Record rules updates and control events in sequence; they naturally fail historical type filters. Treat a processed 422 control event as consumed and retain its identity; it cannot qualify for the listed financial/history features.

## 5. Aggregations and type semantics

- `count`: number of candidates.
- `sum`: sum integer amounts; skip candidates without amount. Do not substitute balance delta, and do not count internal receiver credits as new events.
- `max`: greatest present numeric amount; null if no candidate.
- `distinct_count`: unique present values with strict type-sensitive JSON equality; do not let Python bool and int collapse into one set entry.
- `latest_value`: select the latest earlier qualifying event by seq, then read value. If that event lacks it, return null rather than backfilling from an older event.
- `minutes_since`: choose latest earlier qualifying event and use elapsed full minutes (floor). `0` is valid when less than one minute elapsed.

## 6. Worked examples

At 00:00, prior OUT attempts on one account at 23:40 (5000), 23:45 (2000), 23:50 (3000), 23:55 (1000), with current amount 10000: `f.out_count_10m=2`, `f.out_count_20m=4`, `f.out_sum_15m=6000`, `f.out_sum_30m=11000`, `f.out_sum_30m_inc=21000`, `f.mins_since_out=5`. Decisions on prior attempts are irrelevant. At 23:20:59 after a SIM swap at 23:20:00, minutes since = 0. An exactly 45-minute-old failed login counts in a 45-minute window; a login one second older does not.

On a transfer without card_id, `f.card_30m=null`, not 0. On a card event with no earlier card payments, `f.card_30m=0`, `f.card_max_30m=null`, `f.card_max_120m` equals the current qualifying amount. A new ruleset reading failed logins sees earlier failed login events from before the update.

## 7. Fact response and performance

Collect every recognized built-in/feature keyword mentioned anywhere in any enabled compiled condition, including branches not reached by short-circuit and rules skipped by a matching stop. Compute using pre-event state; echo null for missing. Do not echo `event.*`; unknown facts may be omitted (chosen policy) or echoed null. Disabled rules contribute nothing. If the pipeline bypasses the rule engine, omit facts or use `{}`. For failed initial compilation, no compiled enabled rules exist: facts is `{}` when rule engine is reached.

Start with a single-pass or simple scan of in-memory history; profile before optimizing. Memoize each fact per event. If indexing, use same-key/type buckets and preserve the complete history for dynamic rules. Never truncate history solely by a feature currently active: latest/since features can span the whole night. Use independent feature unit tests driven by the JSON registry, plus hardcoded expected values from the examples and source.
