# Deployment, runtime reliability and submission

**Official basis:** PS §§4,5,12–13. Hosting is your choice; below is a proposed single-worker Docker deployment. No server has been deployed by this pack.

## 1. Build and run after implementation

The starter Dockerfile uses Python 3.11 slim, installs requirements, copies source, exposes 8000 and runs Uvicorn with one worker. Host must forward HTTPS to container port. If hosting uses a `PORT` variable, use the provided shell CMD default 8000. Confirm no host auto-scaling to multiple independent instances; persistent storage not needed for in-memory single process, but restart loses session state. Prefer a stable always-on instance for the entire 48-hour window. Free tier can be sufficient per PDF, not a guarantee. Ensure RAM/CPU and outbound model access if approved, avoid provider suspension/rate limits.

```sh
python -m pip install -r requirements.txt
python -m pytest -q
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
# after local tests:
docker build -t night-watch:submission .
docker run --rm -p 8000:8000 --env-file .env night-watch:submission
```

Create local `.env` from `.env.example` only if needed. Do not commit `.env` or tokens. Verify exact installed versions with `pip freeze`, pin tested versions before final build. Do not install unneeded runtime dependencies. Use host secrets manager only if optional runtime API allowed. Do not assume development agent plan includes provider API key. If no approved runtime LLM, set deterministic mode and do not call provider. Git ignore and Docker ignore must exclude `.env`, keys, venv, caches, worktree clutter and private test artifacts as appropriate.

## 2. Health and smoke

```sh
curl -i https://YOUR-REAL-HOST/health
curl -i -X POST https://YOUR-REAL-HOST/decide -H 'Content-Type: application/json' -d '[]'
```

Expected health 200 {"status":"ok"}; second 400 {"error":"MALFORMED_JSON"}. Use actual deployed URL, not example. Test a complete valid synthetic start/transfer/end with unique session_id and correct timestamps, then duplicates and out-of-order/gap. Ensure no auth, path redirect, non-JSON error page or WAF blocks grader (unless official guidelines specify otherwise). Verify HTTPS certificate and routing publicly reachable. Health route fast, no model calls. Cold start first health <=90s. Measure `/decide` maximum response latency <=8s under ~30 concurrent requests; target <=7.5s with margin. Do not use synthetic test session IDs that conflict with actual grader nights. Run actual Night 0 replay if available, not fake.

## 3. Operational safety

Single state owner (`--workers 1`, one replica) unless robust shared transactional design tested. Disable dev reload. Retain session caches for duplicates and complete history for new rules, including ended sessions. Avoid restart/scale-down due to idle or memory. Check host plan/uptime policy. Runtime log session/seq, HTTP status, decision, latency, compile/gap failures; avoid secrets and full customer payloads. Monitor startup and endpoint availability using permitted read-only checks; no automatic redeploy after lock. If provider fails during evaluation, official checks fail until recovery; no reruns. Do not change code/config after submission unless organizer explicitly permits it.

## 4. Final submission gates

| Deliverable | Verify |
|---|---|
| HTTPS base URL | Correct real root (not /decide), reachable |
| GitHub repository | Public or shared with organizer's account per guidelines, correct final commit |
| Explanation video | Actual architecture, tested behaviour, no inflated claims; tie-break only |

Suggested concise video content (length must follow Participant Guidelines if specified): 15% problem/requirements, 35% architecture and English compiler, 30% state/ordering/ledger demo, 20% test evidence and deployment. Show actual outputs including a duplicate, gap, rule update, HOLD/FRAUD/LEGIT, and freeze if time; disclose unresolved policies and practice-file gaps. Do not spend critical coding time on frontend or polished graphics.

Before 10 Dec 2026 22:00 Bangladesh time: verify full suite, replay, commit, build, public smoke, repo access, video, submit form and save confirmation. No commit/redeploy after lock. Keep service reachable until 12 Dec 2026 22:00. Participant Guidelines unavailable: exact video duration/form details/allowed tooling must be checked directly before submission.
