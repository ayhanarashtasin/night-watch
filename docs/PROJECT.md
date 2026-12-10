# Project definition — Night Watch

**Source:** Problem Statement §§1–6, 9–14; Rule Language §§1–2. This document summarizes official requirements; proposed technologies are labeled separately.

## 1. Problem and deliverable
Byte City Bank is fictional. The grader delivers synthetic events from several independent simulated nights. Fraudsters, ordinary customers, account state and analyst decisions are simulated. A risk desk defines fraud rules in spoken English and replaces the complete ruleset mid-night. The service must translate those rules, evaluate them exactly, and maintain a correct ledger despite concurrent, delayed, duplicate, missing and out-of-order deliveries. The grader judges one exact synchronous response to each event. No real money, real bank, frontend, training dataset or model training is required.

Deliver a public HTTPS HTTP service with `GET /health` and `POST /decide`. Use any implementation language/framework/storage; a Python implementation is our choice, not a contest requirement. The grader does not call any other endpoint. Each request is a JSON event, identified by `(session_id, seq)`. The response is JSON with exact enum strings and status codes. Each simulated night is a separate state machine; same account IDs may recur in another night with no shared history, balances, counters or fraud confirmations.

## 2. Five fraud families (reason labels, not independent detectors)

| Family | Concept |
|---|---|
| ACCOUNT_TAKEOVER | Unauthorized control of a customer's account |
| MULE_ACTIVITY | Receiving and passing on stolen funds |
| SOCIAL_ENGINEERING_SCAM | Customer tricked into paying |
| CARD_TESTING | Stolen card tried with small payments |
| DORMANT_REACTIVATION | Long-inactive account suddenly abused |

Never infer a new rule from a reason label or a suspicious memo. The English text alone determines the compiled rule. A correct service may approve some fraud or block some legitimate payments if required by the official rules.

## 3. Core engineering objectives
- Translate each rule text to a structured AST with fact/operator/value leaves, all/any/not, decision, reason, freeze and stop. Metadata (ID, priority, enabled, default) comes from JSON. Use exact keywords, not invented facts.
- Compute built-in and historical features on demand from all previously committed valid events, including before rule updates. Respect inclusive windows, strict types, current-event flags and null values.
- Validate raw JSON and return specified 400/409/422 codes. Buffer gaps without waiting forever, order by sequence, replay duplicate responses verbatim, and keep sessions isolated.
- Enforce official pipeline: money-in; frozen; insufficient funds; rules; capacity; freeze; ledger update. Maintain available balance, open holds, per-hour hold usage, confirmed payees, and frozen accounts.
- Handle ruleset compilation failures atomically. Keep previous rules on failed update; initialize night/default on failed start. Cache exact errors that consume a turn.
- Stay within latency and uptime limits; run practice and generated tests before submission.

## 4. Evaluation priorities

| Dimension | Marks | Primary verification |
|---|---:|---|
| Facts & features | 18 | All recognized feature/built-in values and edge cases |
| Rule engine | 14 | Compilation, recursive semantics, ordering, reasons/actions |
| Concurrency | 12 | Simultaneous requests, no overdraft or double apply |
| Out-of-order handling | 12 | Gaps, late arrivals, sequence restoration |
| Consequences (Taka) | 12 | Correct rule enforcement; later simulated attacks |
| Ledger | 10 | Credits, debits, holds, analyst and internal transfers |
| Idempotency | 9 | Exact replay and payload mismatch |
| Validation | 7 | Status and exact error codes |
| Isolation | 6 | Independent night state |
| Total | 100 | Field-by-field grader checks |

Each dimension score = weight × fraction of its checks passed. Consequence score uses average per-fraud-night clamped ratio of your Saved to correct-service Saved × 12 (see Problem Statement §11.1; reference is grader-side). Saved = fraud amount held/declined − 1.5 × legitimate amount held/declined. Do not implement this metric as a new runtime decision policy. All-decline scores zero in the official description. Ranking: total score, total Taka saved, explanation video. Later responses are assessed against the night resulting from earlier answers; a duplicate must repeat your actual original answer. No hidden grader or live leaderboard during development.

## 5. Timeline and constraints

| Bangladesh time | Event |
|---|---|
| 10 Dec 2026 18:00 | Release, build starts |
| 10 Dec 2026 22:00 | Submission locks, no further commits or redeploys |
| 10 Dec 22:00–12 Dec 22:00 | 48-hour evaluation; keep service online |
| 14 Dec 22:00 | Top 40 finalists announcement |
| 1–2 Jan 2027 | Onsite final |

90-second health readiness, 8-second /decide response timeout (including compile and buffering), 1500 ms gap timeout, out-of-order stagger at most 100 ms, late dropped-event copy at least 4 s after skipping, bursts up to about 30 requests, several sessions in parallel. All time logic for events uses `ts` in UTC+06:00; use monotonic real time only for network waiting/deadlines.

## 6. What counts as done
Public endpoint responds to a full valid night, official Night 0 replay is verified if available, all feature/operator and banking edge tests pass, no state leakage under concurrency, all critical requests below deadline, clean Git commit, reachable deployment, video ready, and participant guidelines checked. A running service alone is not done. Do not claim hidden score. See `REQUIREMENTS.md`, `TESTING.md`, `DEPLOYMENT.md`.
