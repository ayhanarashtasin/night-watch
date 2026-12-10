# Night Watch — real-time rule engine (Byte City AI Hackathon, Mission 01)

RUET CSE Fest 2K27. A deterministic HTTPS service exposing `GET /health` and `POST /decide`.
It keeps each simulated banking night's state (balances, holds, freezes, history), puts
events back in `seq` order, answers duplicates exactly, and applies the risk desk's
**spoken English rules**, which are translated once per ruleset by an LLM (Google
`gemini-2.5-flash`, with Groq `openai/gpt-oss-120b` / `gpt-oss-20b` / `qwen3.8-27b` as
fallbacks) into an exact rule AST and then evaluated deterministically.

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
   Because later events are still graded against the correct rules (RL §1.8), a failed
   translation (e.g. a rate limit) is retried in the background (after 4 s, 20 s, 40 s) and,
   if it succeeds, installed for the following events, unless a newer RULES_UPDATE arrived.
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
Live: **https://night-watch-hi7z.onrender.com** (Render, Docker, Singapore, one instance).
Single process, single instance (state is in memory). `Dockerfile` and `render.yaml` are
included; `GROQ_API_KEY` is a secret environment variable on the host. The service pings its
own `/health` every 5 minutes (`RENDER_EXTERNAL_URL`) so a free instance never idles to sleep.
Never use serverless hosting or more than one instance/worker.

## Verified results (10 Dec 2026)
| Check | Result |
|---|---|
| `pytest` (Night 0 replay with stubbed translator, ledger, ordering, validation, 49-feature cases) | 16 passed |
| Night 0 replay against the live URL with real Groq translation | 7/7 deliveries exactly correct |
| Translation accuracy, `openai/gpt-oss-120b` | 14/14 check set, 8/8 holdout set the prompt never saw |
| Translation latency (≤4 rules per call, medium reasoning) | 1.9–4.2 s, inside the 7 s budget |
| Translation accuracy, `gemini-2.5-flash` (production primary) | 14/14 check set, 8/8 holdout, 1.0–2.6 s per call |
| Live rush, 30 concurrent requests | ordered, no overdraft, max 376 ms |
| Live gap timeout / stale late copy / duplicate | given up after 1.57 s, 409 STALE_SEQ, identical replay |

## Configuration
| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | — | key for `gemini-*` models (OpenAI-compatible endpoint) |
| `GROQ_API_KEY` | — | key for Groq models |
| `GROQ_MODEL` | `openai/gpt-oss-120b` (production: `gemini-2.5-flash`) | primary translator (any provider) |
| `GROQ_FALLBACK_MODELS` | `qwen/qwen3.8-27b,openai/gpt-oss-20b` | tried in order when the primary is rate-limited or down (holdout accuracy 8/8 and 7/8) |
| `GROQ_REASONING_EFFORT` | `medium` | reasoning effort for gpt-oss models (retries drop to `low` when time is short) |
| `GROQ_RULES_PER_CALL` | `4` | rules per Groq call; larger rulesets are split into parallel calls |
| `COMPILE_BUDGET_S` | `7.0` | translation time budget inside the 8 s limit |

## Organizer clarifications (10 Dec 2026), implemented
- Several matched rules: the strictest decision wins (DECLINE > HOLD > APPROVE).
- `reason_codes` holds the reasons only of matched rules whose decision is the winning
  decision, in evaluation order (`app/rules.py::combine`).
- A duplicate delivery has the same `session_id`, `seq` and payload, except that
  `received_at` may differ; it replays the first answer (`app/validator.py::fingerprint`).

## Docs
`docs/` holds the requirement analysis (feature registry, ledger rules, edge cases,
decisions). `docs/TASKS.md`, `docs/AGENT_ASSIGNMENTS.md` and the `STATUS_*` files describe an
earlier two-agent plan that was replaced by a single-agent build.
