# Session lifecycle, ordering, concurrency and idempotency

**Official basis:** PS §§2,3,5,6,7,8.4,12. Queue design is our implementation proposal; exact timing and responses are official.

## 1. Session state and lifecycle

One session_id = one simulated night. Seq 1 is SESSION_START and seq N SESSION_END. Grader sends start alone and awaits ACK before other events. Several nights run at once. Initialize a session registry with independent per-session bank state, sequence cursor, pending buffer, response cache, skipped marker set, lock/condition and runner. Keep cache for ended sessions during entire evaluation; no reset when duplicate SESSION_START arrives. SESSION_END ACK and flag ended, but don't erase data/holds/cache. No explicit contract for events beyond SESSION_END; grader's valid sequence ends there; see DECISIONS. Use global lock only around registry access/creation; all bank work in per-session coordinator. Unknown non-start session -> 400 UNKNOWN_SESSION.

## 2. Data structures and identity

```text
SessionCoordinator
  next_seq: int = 1
  bank: BankState
  pending: dict[int, PendingDelivery(event, fingerprint, future, arrival_monotonic, deadline)]
  cache: dict[int, CachedDelivery(fingerprint, result)]
  skipped: set[int] (or skipped intervals)
  in_flight: PendingDelivery | None
  gap_started_at: monotonic timestamp | None
  lock: asyncio.Lock / condition
  runner: task or equivalent serialized drain
```

Exact same seq and payload replays original full status/body, including ACK, early declines, 422 and historical balance/facts/explanation. If in pending/in_flight, identical duplicate joins same future rather than double processing. Different payload for any already accepted seq -> 409 PAYLOAD_MISMATCH. Use canonical sorted JSON identity with strict JSON type distinctions, including received_at under proposed full-payload policy (D-03); don't compare raw byte ordering or dict equality that conflates true and 1. A 400 invalid event is never accepted into pending/cache; no seq turn. Stale seq is a skipped slot already behind cursor; 409 STALE_SEQ. Once a seq is skipped never reconstruct its effects. Cache lookup precedes stale check for processed seq.

## 3. Request admission and drain algorithm (design pseudocode)

```text
on POST:
  deadline = monotonic() + request_budget (<8s margin)
  payload = parse_json(raw); validate identity envelope
  get/create session only for valid SESSION_START, otherwise unknown error
  under short coordinator lock:
      if seq in cache/pending/in_flight:
          compare identity; mismatch -> 409; otherwise use existing result/future
      elif seq < next_seq: return 409 STALE_SEQ
      else:
          fully validate required fields and account membership, no mutation on 400
          enqueue unique pending; wake runner
  await shield(shared future) outside lock, bounded by caller deadline

runner per session:
  while pending or in_flight:
      if next_seq in pending:
          remove/mark in_flight under lock; clear gap timer
          process exactly this event with deadline (compile may await)
          commit state + record + cached response + cursor atomically
          resolve all waiters only after commit; wake drain
      elif any higher pending and no current in_flight:
          start gap timer once for current missing sequence, if not already running
          wait for signal or 1500ms deadline, releasing lock while waiting
          on timeout, recheck under lock; if missing still absent, skip to lowest buffered seq
          mark skipped interval; then drain; no synthetic events/history for lost slots
      else:
          return idle, no timer or background waiting forever
```

Exact gap multi-slot policy is not fully specified beyond waiting 1500 ms per gap; chosen skip-to-lowest buffered after one continuous gap wait avoids 8s budget exhaustion (D-04). Confirm with Night 0/organizer. Use config.gap_timeout_ms (1500 every official night). A new higher seq arrival must not keep restarting the same gap timer. An expected seq being compiled/in-flight is not missing. On timer expiry race, recheck pending expected seq under lock; process if already accepted before skip, otherwise skip and future late event becomes stale. Use condition/event and `asyncio` monotonic timing. Do not hold lock across waiting for earlier seq arrival. Only runner mutates BankState; state commit and cache/cursor advance are one logical transaction. Short lock admission for duplicates should remain responsive while compiler awaits. Keep same session events strictly serial even when different accounts, because ruleset updates, confirmed fraud, cross-account transfers and features can span accounts/devices/payees.

## 4. Examples

| Arrival sequence | Processing | Result |
|---|---|---|
| 1, 3, 2 (2 arrives within 100ms) | 1,2,3 | Correct response for each HTTP caller, 3 waits |
| 1, 4, 2, 3 | 1,2,3,4 | Buffer higher seq until expected arrives |
| 1,3 (2 absent >1500ms) | 1, skip 2, 3 | 3 processes after gap timeout |
| previous then late 2 (>=4s after skip) | no change | 409 STALE_SEQ |
| 1,2,2 same payload concurrently | 1,2 once | Both callers get identical response |
| 1,2,2 changed amount | 1,2 once | Second different payload 409 |
| 1, invalid 2, valid 2, 3 | 1,2,3 | 400 does not consume |
| 1, rules update at 3 arrives before 2 | 1,2,3 | Seq 2 old rules, 3 replaces |

Concurrent session A and B with same account/seq IDs must have isolated states and queues. A missing event in one session must not block B. Stress: opening 10000, concurrent 30 distinct 1000 withdrawals all default approve; only first ten in seq order approve, 20 insufficient funds, never negative. Mix a duplicate into wave and verify original cached balance. Internal receiver credit must precede next seq using receiver funds.

## 5. Timing, cancellation and reliability

Official per-request hard deadline 8 seconds including buffering and compilation. Track deadline at HTTP ingress; reserve margin (design target <=7.5 s), propagate earliest accepted deadline for queued event. Do not start fresh 8 seconds per internal step. Prioritize bounded compiler; optional model use only if permitted and time remains. Timer and network wait use monotonic; ts for history/capacity. Do not use received_at for ordering or gap duration. Handle cancellations via shield: individual cancelled caller must not cancel shared future or other caller. Avoid late money effects if event actually times out (official grader treats timeout as no money effect); pre-commit deadline guard and staged effects, record risk and test exact boundary. If internal timeout prevents valid processing, do not pretend success; 422 only compilation failure, not generic error. Design goal is no timeouts. Details of late server effects not fully specified; D-07.

## 6. Failure containment and tests

No shared mutable session dictionaries across workers. If a runner errors unexpectedly, resolve waiting callers safely (unexpected failures lose checks), do not leave orphaned futures or lock; avoid partially mutated state. Log reason and session/seq, not secrets. 422 compile failures are expected handled paths and take seq; all later events continue. Test reordered control events, same-seq duplicate while compiler pending, mismatch while pending, missing sequence with corrected invalid event, gap timeout, late stale, interleaved sessions, same-hour quota race, same-payee confirmation, 30 concurrent requests, startup health. Use real async request concurrency (`asyncio.gather`) rather than sequential loop for wave tests. Inject fake clock for deterministic timing unit tests and real time in smoke tests.
