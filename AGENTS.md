# Night Watch — coding-agent instructions

## Mission
RUET CSE Fest 2K27 Byte City, Mission 01: a deterministic public HTTPS service with
`GET /health` and `POST /decide` that applies the live English fraud rules exactly, keeps
per-night bank state, and survives late / duplicate / out-of-order / lost deliveries.
Maximize correctness under the official grader, not fraud-detection accuracy.

## Sources of truth (repo root)
1. `Night_Watch_Problem_Statement.pdf` (PS) and `Night_Watch_Rule_Language.pdf` (RL) — authoritative.
2. `Night_Watch_Night_0.json` — official practice night with exact expected responses.
3. `docs/*.md` — derived aids. If a doc disagrees with the PDFs, the PDFs win; fix the doc.
`docs/DECISIONS.md` records official facts, organizer clarifications (10 Dec 2026: multi-match decision, winning-decision reason codes, duplicates may differ in `received_at`) and our own choices.

## Layout
| Path | Responsibility |
|---|---|
| `app/main.py` | FastAPI routes; single worker |
| `app/validator.py` | strict validation, exact 400 codes, projection, duplicate fingerprint |
| `app/engine.py` | sessions, per-session ordered drain, gap timeout, idempotency cache, money pipeline, holds, verdicts, freeze |
| `app/features.py` | event fields, 8 built-ins, 49 history features |
| `app/keywords.py` | keyword table (single source for features and the compiler prompt) |
| `app/rules.py` | operators, all/any/not, priority/stop, provisional `combine` policy |
| `app/compiler.py` | English → AST via Groq (`openai/gpt-oss-120b`), validated, cached, bounded by deadline |
| `tests/` | pytest: official Night 0 replay (stubbed compiler) + synthetic core tests |
| `scripts/` | `replay_night0.py` (HTTP replay), `compile_check.py` (Groq translation accuracy) |

## Commands
```sh
python -m venv .venv && .venv/Scripts/python -m pip install -r requirements.txt pytest
.venv/Scripts/python -m pytest -q
.venv/Scripts/python -m uvicorn app.main:app --port 8000 --workers 1
.venv/Scripts/python scripts/replay_night0.py --base-url http://127.0.0.1:8000
.venv/Scripts/python scripts/compile_check.py
```
`GROQ_API_KEY` comes from the environment or a git-ignored `.env`. Never commit secrets.

## Non-negotiable rules
- Only `/health` and `/decide` are graded. No frontend, no ML training, no custom fraud heuristics,
  no hardcoded Night 0 answers in production code.
- Order by `seq` per session; never use `received_at`. One worker, one ordered drain per session.
  Invalid 400 events take no seq turn; 422 compilation failures do. Duplicates replay the exact
  first response.
- Strict JSON types (bool is not int), integer Taka, missing/null semantics exactly as RL 1.4.
- Facts: every built-in/feature read by any enabled rule, computed from pre-event state, null when
  missing, never `event.*`. Only the six current-inclusive features count the current event.
- The LLM runs only on SESSION_START / RULES_UPDATE, inside the 8 s budget, with output validated
  against the keyword table. Customer memo / event data never goes to the model.
- 8 s per request, 1500 ms gap timeout, 90 s health readiness, 48 h uptime, ~30-request bursts.
- No commits or redeploys after the 22:00 submission lock.
