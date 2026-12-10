> **SUPERSEDED (10 Dec 2026, 19:40):** the two-agent plan was replaced by a single Claude Code build. The implementation lives in `app/`; see README.md and AGENTS.md. Night 0 JSON is in the repo root and is replayed by `tests/test_night0.py`.

# Verified implementation progress

**Initial state:** context pack prepared; backend not implemented or tested. Documentation creation is not a successful grader run. The actual Night 0 and Participant Guidelines are not available in this pack. Record real evidence only. Central file owned by integrator; individual agents update STATUS_RULES.md / STATUS_BACKEND.md on their branches.

| Workstream | Owner | Initial status | Evidence |
|---|---|---|---|
| Supplied PDF reference and context documents | I | READY_FOR_REVIEW | Included two original PDFs, 20 core MD docs, 3 JSON specs |
| Obtain missing official companion files / conduct | I | BLOCKED | Actual files not supplied/found; request from organizer |
| Clarify multi-match aggregation | I | BLOCKED | D-01 / D-02 pending official evidence |
| Shared contracts and repository initialization | I | TODO | No source code implemented |
| Validation and HTTP endpoints | B | TODO | Not run |
| Session/sequence/concurrency | B | TODO | Not run |
| Banking ledger and analyst | B | TODO | Not run |
| Rule compiler and evaluator | A | TODO | Not run |
| All feature calculations | A | TODO | Not run |
| Merge and integration | I | TODO | Not run |
| Unit and generated edge tests | A/B/I | TODO | Not run |
| Official Night 0 replay | I | BLOCKED | Actual practice JSON unavailable |
| Production HTTPS deploy/smoke | I | TODO | Not deployed |
| Explanation video and submission | I | TODO | Not submitted |

## Update template

```text
Timestamp (Bangladesh time):
Agent / branch / commit:
Task IDs / requirements:
Files changed:
Status: TODO | IN_PROGRESS | BLOCKED | VERIFIED
Commands actually run:
Test outcome: passed / failed / skipped; actual numbers
Latency evidence: environment, p50/p95/max, if measured
Known issues / decision IDs:
Next task / owner:
```

## Release evidence (fill only after actual checks)

- [ ] Shared interfaces reviewed, both branches use same contract.
- [ ] All focused and full tests run, results recorded.
- [ ] Official Night 0 replay performed if actual file obtained; else explicitly skipped.
- [ ] Provisional aggregation and other ambiguities reviewed; remaining risks acknowledged.
- [ ] Production base URL, health status and real POST smoke verified.
- [ ] Concurrency/timeout measurements recorded.
- [ ] Participant Guidelines reviewed and submission checklist complete.
- [ ] Git commit and host configuration frozen before deadline.

No implementation completion percentage is asserted in this initial pack. A later progress number must be derived from verified TASKS.md items and labeled as project progress, not official marks.
