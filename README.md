# Night Watch — real-time banking rule engine

**RUET CSE Fest 2K27 · Byte City AI Hackathon · Mission 01 (online preliminary)**

Night Watch is the bank's real-time rule engine. It receives every event of many simulated
banking nights, puts each night back in order, keeps every balance, hold and freeze correct,
and applies the risk desk's fraud rules, which arrive as **spoken English** and can be replaced
in the middle of a night. Rules are translated once per ruleset by an LLM into an exact rule
language and then evaluated **deterministically** for every event.

| | |
|---|---|
| **Live service** | `https://night-watch-hi7z.onrender.com` |
| **Endpoints** | `GET /health` → `{"status":"ok"}` · `POST /decide` → one decision per event |
| **Stack** | Python 3.11, FastAPI, asyncio, Uvicorn (one worker), Docker on Render |
| **Rule translator** | Google `gemini-2.5-flash`, with Groq `gpt-oss-120b` → `gpt-oss-20b` → `qwen3.8-27b` as fallbacks |
| **Tests** | 24 automated tests, including a replay of the official Night 0 file |

---

## 1. Architecture

```mermaid
flowchart LR
    G["Grader (HTTPS)"] -->|"POST /decide"| API["HTTP layer<br/>app/main.py"]
    API --> V["Validator<br/>app/validator.py"]
    V -->|"400 error"| API
    V --> REG["Session registry<br/>app/engine.py"]
    REG --> SEQ["Per-night sequencer<br/>ordered queue, gap timer,<br/>duplicate cache"]
    SEQ -->|"SESSION_START / RULES_UPDATE"| COMP["Rule compiler<br/>app/compiler.py"]
    COMP -->|"English rule text"| LLM["LLM providers<br/>gemini-2.5-flash, then<br/>Groq fallbacks"]
    LLM -->|"JSON rule"| COMP
    COMP --> RS["Compiled ruleset<br/>(rule AST, cached by text)"]
    SEQ -->|"money events, verdicts"| BANK["Bank pipeline<br/>ledger, holds, freeze"]
    BANK --> FACTS["Fact reader<br/>app/features.py"]
    BANK --> EVAL["Rule evaluator<br/>app/rules.py"]
    RS --> EVAL
    FACTS --> EVAL
    SEQ -->|"response (cached per seq)"| API
```

| Module | Responsibility |
|---|---|
| `app/main.py` | FastAPI routes, raw body handling, startup log, self keep-alive ping |
| `app/validator.py` | Strict JSON validation with the exact error codes, field projection, duplicate fingerprint |
| `app/engine.py` | Sessions, per-night ordered processing, gap timeout, idempotency cache, the money pipeline, holds, analyst verdicts, freeze, background ruleset recovery |
| `app/compiler.py` | English → rule AST through the LLM: prompt, provider routing, validation, caching, retries, fallbacks, rate-limit cooldowns |
| `app/rules.py` | Operators, `all` / `any` / `not`, priority and stop, combining several matched rules |
| `app/features.py` | Event fields, 8 built-in facts and 49 history features, computed from the pre-event state |
| `app/keywords.py` | The official keyword table: single source for the features and for the LLM prompt |

**Concurrency model.** One process with one asyncio event loop. Each night has exactly one
*drain task* that processes its events strictly in `seq` order; HTTP handlers only register a
delivery and wait for its result. All bank state of a night is changed only inside its drain
task, so there are no data races, and different nights run in parallel. State lives in memory,
so the service must run as **one instance with one worker**.

---

## 2. Life of a request

1. **Parse and validate** (`validator.py`): body must be a JSON object; envelope and every
   field of the event type are checked with strict types (a boolean is not a number) and exact
   enums. Errors return `400` with the exact code and change nothing.
2. **Duplicate or stale?** Same `seq` + same payload → the cached first response, byte for byte
   (also while the first copy is still being processed). Different payload → `409
   PAYLOAD_MISMATCH`. A `seq` the night already gave up → `409 STALE_SEQ`.
3. **Queue in order** (`engine.py`): the event joins its night's queue and is processed when all
   earlier `seq`s are done. If a `seq` is missing, later events wait at most `gap_timeout_ms`
   (1500 ms), counted from when the earliest waiting event arrived; then the missing slot is
   given up.
4. **Process**: rules events are compiled; money events go through the bank pipeline;
   analyst verdicts resolve holds; other events are recorded in the night's history.
5. **Store and answer**: the response is cached under its `seq` and returned to every waiting
   copy of the request.

---

## 3. Rule translation (English → rule language)

The desk speaks each rule as one English sentence, for example:

> *If the customer's SIM was swapped 60 minutes ago or less, and it's a transfer to a payee they
> have never paid before, and on top of both of those either the amount is 50000 Taka or more or
> the account has already sent 1 or more outgoing payments in the 10 minutes before this one,
> then decline it as an account takeover, freeze the account, and don't check any further rules.*

`compiler.py` turns it into the exact rule language of the Rule Language document:

```json
{"when": {"all": [
   {"fact": "f.mins_since_sim_swap", "op": "lte", "value": 60},
   {"fact": "counterparty.is_new", "op": "eq", "value": true},
   {"any": [{"fact": "event.amount", "op": "gte", "value": 50000},
            {"fact": "f.out_count_10m", "op": "gte", "value": 1}]}]},
 "decision": "DECLINE", "reason": "ACCOUNT_TAKEOVER", "freeze": true, "stop": true}
```

How it works:

- **Only at `SESSION_START` and `RULES_UPDATE`.** No LLM call ever happens for a money event;
  every decision is made by the deterministic evaluator.
- **Prompt** = the rule-language grammar + the desk's wording conventions (boundaries, `not`,
  lists, grouping, typed values) + the full keyword table generated from `app/keywords.py` +
  worked examples + disambiguation of look-alike keywords. Customer data never goes to the model.
- **Validation of every reply**: each node must be exactly one of `fact` / `all` / `any` / `not`;
  operators, decisions and reasons must be valid; enum values are normalized to their codes;
  a value type the text names (for example *the string "7000"*) is kept, never coerced.
  A fact the keyword table does not define becomes `unknown.*` and is always missing, as the
  rules require.
- **Speed and limits**: up to 4 rules per call, larger rulesets in parallel calls; a 6.5 s
  translation budget inside the grader's 8 s limit; every call has a hard wall-clock timeout.
- **Providers**: `gemini-2.5-flash` first, then Groq `gpt-oss-120b`, `gpt-oss-20b`,
  `qwen3.8-27b`. Rate limits (`429` / `413`), timeouts and bad replies put that model on a short
  cooldown and the next one is tried. Results are cached by exact rule text.
- **Failure handling**: if an enabled rule still cannot be translated, the answer is
  `422 COMPILATION_FAILED`; the previous ruleset stays in force (default-only after a failed
  start). Because later events are graded against the correct rules, the ruleset is retried in
  the background (after 4 s, 20 s, 40 s) and installed for later events, unless a newer
  `RULES_UPDATE` arrived or the night ended.

---

## 4. Rule evaluation

- Rules run by ascending `priority`, ties by `id`; disabled rules are skipped completely.
- A matching rule with `stop` ends evaluation; a non-matching stop rule has no effect.
- **Several matched rules**: the strictest decision wins (`DECLINE` > `HOLD` > `APPROVE`), and
  `reason_codes` holds the reasons of the matched rules whose decision is the winning one, in
  evaluation order (organizer clarification). No match → the ruleset's `default`.
- Operators: `eq`, `neq`, `gt`, `gte`, `lt`, `lte`, `in`, `not_in`, `contains_any` (Unicode NFC +
  lower-case substring), `is_missing`. Types are strict; a missing, null or wrongly typed fact
  makes every operator except `is_missing` false (including `neq` and `not_in`), and `not` then
  turns that into true, exactly as specified.
- `facts` in the response lists **every built-in fact and feature read by any enabled rule**,
  including rules skipped by a `stop`, computed from the state before the event, `null` when
  missing. `event.*` fields are never echoed.

## 5. Facts and features

| Kind | Count | Examples |
|---|---|---|
| Event fields | 36 | `event.amount`, `event.rail`, `event.customer.segment`, `event.memo` |
| Built-in facts | 8 | `account.balance`, `txn.hour`, `txn.geo_is_home`, `counterparty.is_new`, `counterparty.confirmed_fraud` |
| History features | 49 | `f.out_count_10m`, `f.failed_logins_45m`, `f.mins_since_sim_swap`, `f.senders_to_cp_60m` |

Features are computed from the night's full history (every valid processed event, whatever its
decision, including events from before a rules update), keyed by the same account, customer,
card, device or payee, over windows that include both ends. Only six features also count the
current event: `f.agents_90m`, `f.card_max_120m`, `f.cp_senders_30m`, `f.out_sum_30m_inc`,
`f.senders_15m`, `f.senders_to_cp_60m`. If the current event has no value at the feature's key
(for example a card feature on a transfer), the feature is missing, not 0.

---

## 6. Bank pipeline (money events)

```mermaid
flowchart TD
    E["Money event"] --> IN{"Money coming in?<br/>SALARY_CREDIT, REMITTANCE_IN"}
    IN -->|yes| CR["Credit the account<br/>APPROVE, NONE"]
    IN -->|no| FR{"Account frozen?"}
    FR -->|yes| D1["DECLINE, ACCOUNT_FROZEN"]
    FR -->|no| FU{"Available balance lower<br/>than the amount?"}
    FU -->|yes| D2["DECLINE, INSUFFICIENT_FUNDS"]
    FU -->|no| RU["Rule engine<br/>facts + rules, strictest decision"]
    RU --> HC{"HOLD and this hour's<br/>hold capacity used up?"}
    HC -->|yes| AP["APPROVE, HOLD_CAPACITY_EXCEEDED"]
    HC -->|no| FZ{"DECLINE and a matched<br/>DECLINE rule freezes?"}
    AP --> FZ
    FZ -->|yes| FA["FREEZE action<br/>account frozen for the night"]
    FZ -->|no| AS["Apply money effect<br/>store response"]
    FA --> AS
```

- `APPROVE` debits; `HOLD` reserves the amount (lowers the available balance); `DECLINE` changes
  nothing. Incoming money is always credited, even into a frozen account.
- An approved `INTERNAL` transfer credits the receiving account at once; a held one only when an
  analyst says `LEGIT`.
- Hold capacity is counted per Dhaka clock hour of the held event; only final holds use it and
  capacity never comes back within the hour.
- `ANALYST_VERDICT`: `FRAUD` on an open hold returns the money, `LEGIT` captures it; any other
  case has no money effect. A `FRAUD` verdict on a transfer marks its payee as a confirmed
  fraudster for the rest of the night.

---

## 7. Ordering, duplicates and error codes

| Situation | Behaviour |
|---|---|
| Events arrive out of order | buffered and processed in `seq` order |
| A `seq` never arrives | later events wait at most 1500 ms, then the slot is given up |
| Late copy of a given-up `seq` | `409 STALE_SEQ`, no effect |
| Same `seq`, same payload (`received_at` may differ) | the first response, byte for byte |
| Same `seq`, different payload | `409 PAYLOAD_MISMATCH` |
| Invalid event | `400` with exact code; changes nothing and takes no `seq` turn |
| Ruleset cannot be translated | `422 COMPILATION_FAILED`; takes its `seq` turn, previous rules stay |

`400` codes: `MALFORMED_JSON`, `MISSING_FIELD`, `INVALID_FIELD`, `UNKNOWN_TYPE`,
`UNKNOWN_SESSION`, `UNKNOWN_ACCOUNT`. Timestamps must be exactly `YYYY-MM-DDTHH:MM:SS+06:00`.

---

## 8. Verified results

| Check | Result |
|---|---|
| `pytest` (Night 0 replay, ledger, ordering, validation, features, recovery, provider routing) | **24 passed** |
| Official Night 0 replayed against the live URL, real LLM translation | **7/7 deliveries exactly correct** |
| `gemini-2.5-flash` translation accuracy (14-rule check set + 8-rule holdout set) | **14/14 and 8/8**, 1.0–2.6 s per call |
| 8 unseen rules sent to the live service in one ruleset | all 8 translated exactly, 2.16 s; follow-up decision and all 13 facts correct |
| `gpt-oss-120b` / `qwen3.8-27b` / `gpt-oss-20b` (fallbacks) | 14/14 + 8/8 / 8/8 holdout / 7/8 holdout |
| 30 concurrent requests in one night (live) | ordered, no overdraft, max 0.65 s |
| 150 concurrent requests, 5 nights (live) | 100% correct, max 1.26 s |
| Missing `seq` (live) | given up after 1.57 s; late copy → `409 STALE_SEQ`; duplicate identical |

## 9. Run and test locally

```sh
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt pytest     # Linux/macOS: .venv/bin/python
cp .env.example .env.local          # add GEMINI_API_KEY and/or GROQ_API_KEY (never commit it)
.venv/Scripts/python -m pytest -q
.venv/Scripts/python -m uvicorn app.main:app --port 8000 --workers 1
```

| Script | Purpose |
|---|---|
| `scripts/replay_night0.py --base-url URL` | replays the official Night 0 file (with its out-of-order wave) and compares every graded field |
| `scripts/live_smoke.py --base-url URL` | rush of 30 requests, gap timeout + stale copy, duplicate replay, night isolation |
| `scripts/burst_test.py URL [nights]` | N nights × 30 requests fired at once |
| `scripts/compile_check.py` | translation accuracy on 14 rules; `CHECK_SET=holdout` for the 8 unseen rules |

## 10. Deployment and configuration

Deployed on Render from this repository with the included `Dockerfile` (one Uvicorn worker,
one instance). The service pings its own `/health` every 5 minutes so the instance never
idles to sleep. Do not run it serverless or with more than one worker: state is in memory.

| Variable | Production value | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | secret | key for `gemini-*` models (Google's OpenAI-compatible endpoint) |
| `GROQ_API_KEY` | secret | key for Groq models (`GROQ_API_KEYS` adds more keys) |
| `GROQ_MODEL` | `gemini-2.5-flash` | primary translator (any provider) |
| `GROQ_FALLBACK_MODELS` | `openai/gpt-oss-120b,openai/gpt-oss-20b,qwen/qwen3.8-27b` | tried in order |
| `GEMINI_REASONING_EFFORT` | `low` | thinking effort for Gemini |
| `GROQ_REASONING_EFFORT` | `medium` | reasoning effort for gpt-oss models |
| `GROQ_RULES_PER_CALL` | `4` (default) | rules per LLM call |
| `COMPILE_BUDGET_S` | `6.5` (default) | translation budget inside the 8 s limit |
| `RECOVER_DELAYS_S` | `4,20,40` (default) | background retries after a failed translation |

## 11. Organizer clarifications implemented (10 Dec 2026)

- Several matched rules: the strictest decision wins (`DECLINE` > `HOLD` > `APPROVE`).
- `reason_codes` contains reasons only from matched rules whose decision is the winning decision.
- A duplicate has the same `session_id`, `seq` and payload, except that `received_at` may differ.

## 12. Known limits

- On Render's free instance (0.1 vCPU), about 300 requests arriving at the same instant take
  4–6 s to work through, and some waiting `seq`s can be given up; 150 at once is fully correct.
- State is in memory: a platform restart during a night loses that night's state.
- If every LLM provider is unavailable, a ruleset gets `422` and is recovered in the background.

## 13. Project structure

```
app/            service code (main, validator, engine, compiler, rules, features, keywords)
tests/          pytest suite (Night 0 replay, core behaviour, features)
scripts/        replay, smoke, burst and translation-accuracy tools
docs/           requirement analysis, feature registry, ledger rules, edge cases, decision log
Night_Watch_Night_0.json   official practice night with expected responses
Dockerfile, render.yaml, requirements.txt, .env.example
```

`docs/DECISIONS.md` records every design decision, the organizer clarifications and the audit
fixes, with dates.
