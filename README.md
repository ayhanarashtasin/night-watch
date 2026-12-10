# Night Watch — real-time rule engine (Byte City AI Hackathon, Mission 01)

RUET CSE Fest 2K27. A deterministic HTTPS service exposing `GET /health` and `POST /decide`.
It keeps each simulated banking night's state (balances, holds, freezes, history), puts
events back in `seq` order, answers duplicates exactly, and applies the risk desk's
**spoken English rules**, which are translated once per ruleset by an LLM on Groq
(`openai/gpt-oss-120b`) into an exact rule AST and then evaluated deterministically.

## How a request flows
1. **Validate** (`app/validator.py`): strict JSON types, exact 400 codes
   (`MALFORMED_JSON`, `MISSING_FIELD`, `INVALID_FIELD`, `UNKNOWN_TYPE`, `UNKNOWN_SESSION`,
   `UNKNOWN_ACCOUNT`). Invalid events change nothing and take no seq turn.
2. **Sequence** (`app/engine.py`): one ordered drain task per night. Early arrivals wait for
   the missing seq up to `gap_timeout_ms` (1500 ms), then the slot is given up; a late copy
   gets `409 STALE_SEQ`. Same seq + same payload replays the first response byte-for-byte;
   a different payload gets `409 PAYLOAD_MISMATCH`.
3. **Compile** (`app/compiler.py`, only on `SESSION_START` / `RULES_UPDATE`): enabled rule
   texts are batched into one Groq call with the full keyword table and the desk's wording
   conventions; the JSON reply is validated (keywords, operators, value types, outcome) and
   cached by exact text. Unknown concepts become `unknown.*` facts (always missing). If any
   enabled rule cannot be translated within the 8 s budget the answer is
   `422 COMPILATION_FAILED` (previous ruleset kept; default-only after a failed start).
4. **Decide** (money events, PS §10.2): money-in → frozen → insufficient funds → rules →
   hold capacity (per Dhaka clock hour) → freeze → apply & store.
5. **Facts** (`app/features.py`): all 36 event fields, 8 built-ins and 49 history features,
   computed from the pre-event state; every fact read by any enabled rule is returned.

## Run locally
```sh
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt pytest   # Linux/macOS: .venv/bin/python
cp .env.example .env    # then put your real GROQ_API_KEY in .env (never commit it)
.venv/Scripts/python -m pytest -q
.venv/Scripts/python -m uvicorn app.main:app --port 8000 --workers 1
.venv/Scripts/python scripts/replay_night0.py --base-url http://127.0.0.1:8000
.venv/Scripts/python scripts/compile_check.py
```

## Deploy
Single process, single instance, always-on (state is in memory). `Dockerfile` and
`render.yaml` are included; set `GROQ_API_KEY` as a secret environment variable on the host.
Do not use serverless hosting or a plan that sleeps when idle.

## Configuration
| Variable | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY` | — | required for rule translation |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | primary translator |
| `GROQ_FALLBACK_MODELS` | `openai/gpt-oss-20b` | used if the primary is rate-limited or down |
| `GROQ_REASONING_EFFORT` | `medium` | reasoning effort for gpt-oss models (retries drop to `low` when time is short) |
| `GROQ_RULES_PER_CALL` | `4` | rules per Groq call; larger rulesets are split into parallel calls |
| `COMPILE_BUDGET_S` | `7.0` | translation time budget inside the 8 s limit |

## Known provisional choices
The official documents do not define how several matching non-stop rules combine. We use:
most severe decision wins (DECLINE > HOLD > APPROVE); reason codes are the matched rules'
reasons in evaluation order, de-duplicated, with `NONE` dropped when another reason exists
(`app/rules.py::combine`, `docs/DECISIONS.md` D-01/D-02).

## Docs
`docs/` holds the requirement analysis (feature registry, ledger rules, edge cases,
decisions). `docs/TASKS.md`, `docs/AGENT_ASSIGNMENTS.md` and the `STATUS_*` files describe an
earlier two-agent plan that was replaced by a single-agent build.
