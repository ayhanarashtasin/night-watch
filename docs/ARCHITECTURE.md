# Architecture — shared module contract

**Status:** Proposed engineering design. Official semantics come from PS §§2,5–10,12 and RL §§1–2. This is the agreed starting interface; integrator must freeze a real `app/contracts.py` before parallel edits. Do not treat this design as additional contest rules.

## 1. Goals and chosen stack
Python 3.11+ (or another tested compatible version), FastAPI/Starlette, asyncio, Uvicorn with one worker, pure Python recursive rule evaluator, registry-based feature resolver, in-memory state per session, pytest + HTTPX. Prefer raw JSON validation or strict Pydantic models with explicit error mapping; never return framework-default 422 for invalid events. Python arbitrary-precision int avoids 32-bit overflow. Use timezone-aware datetime, integer seconds and integer division. No frontend, database migration, RAG, ML training or new fraud model. Start simple, measure, then optimize. A single in-memory process sacrifices restart durability; choose stable hosting or an explicitly tested persistent transactional design if necessary, not multiple workers with isolated memory.

## 2. System flow

```mermaid
flowchart TD
    G[Grader HTTPS] --> API[FastAPI /decide]
    API --> V[Parse and validate raw JSON]
    V --> S[Session registry and seq coordinator]
    S --> P[Serialized event processor]
    P --> C[Compile only on start or update]
    P --> L[Ledger and analyst handling]
    P --> E[Money-out decision pipeline]
    E --> F[Resolve facts from pre-event state]
    F --> R[Evaluate compiled rules]
    R --> L
    C --> K[Commit state, history and cached response]
    L --> K
    K --> S
    S --> API
```

Validation precedes sequencing for new events (see exact replay/conflict order in VALIDATION.md). The per-session coordinator owns queue, cursor and timer. The processor handles exactly one ordered event and commits state before another event sees it. Incoming money, frozen and insufficient funds bypass rules. Compiler only executes on control events. All earlier valid events are stored. Response cache must be immutable or copied on return. No external call may mutate state directly.

## 3. Module ownership

| Path | Interface / responsibility | Owner |
|---|---|---|
| `app/contracts.py` | Shared dataclasses, type aliases, constants; no business logic | I |
| `app/main.py` | HTTP route, raw body parsing, status conversion, lifespan | B |
| `app/validator.py` | Envelope and per-type field validation; projection, error codes | B |
| `app/session_manager.py` | Registry, atomic creation, session lookup; lifetime | B |
| `app/sequence_manager.py` | Cursor, pending map, shared futures, gap timer, cached deliveries | B |
| `app/event_processor.py` | Dispatch and official decision pipeline, orchestrate compilation | B |
| `app/ledger.py` | Financial mutations, hold quota, analyst, freeze | B |
| `app/response_builder.py` | Canonical ACK, money and error bodies | B |
| `app/keyword_registry.py` | Load exact feature registry, path resolution and type semantics helpers | A |
| `app/feature_engine.py` | Resolve event/built-in/history facts; snapshot facts | A |
| `app/rule_compiler.py` | Async compile complete English ruleset into AST | A |
| `app/rule_engine.py` | Pure evaluator, sort/match/stop and referenced fact extraction | A |
| `app/rule_policy.py` | Isolated decision/reason aggregation; provisional pending clarification | A |
| `tests/` | Per-owner suites; integration tests after merge | A/B/I |

A = Claude rules/features; B = Codex backend/banking; I = human/integration owner. Neither agent should redefine shared data models. Read-only imports are fine. A may add helpers under `app/rules/`; B under `app/backend/`. Avoid circular imports: contracts depend only on standard library; rule and ledger modules depend on contracts; processor wires them; HTTP layer never contains money logic.

## 4. Shared data model (freeze before coding)

Use dataclasses and type aliases or equivalent structures with these field names and semantics. `JsonObject = dict[str, Any]`; canonical event payloads and response bodies remain JSON serializable; datetime derived separately. Implementers may add private fields but must not change public interfaces without coordinated commit.

```python
# app/contracts.py — design contract, not code already implemented
from dataclasses import dataclass, field
from typing import Any, Literal, Mapping, Protocol
from datetime import datetime

JsonObject = dict[str, Any]
Decision = Literal['APPROVE', 'HOLD', 'DECLINE', 'ACK']
MoneyDecision = Literal['APPROVE', 'HOLD', 'DECLINE']

@dataclass(frozen=True)
class Event:
    session_id: str
    seq: int
    type: str
    ts: datetime          # aware, derived from original ts string
    received_at: datetime # parsed/validated, not used for business facts
    data: JsonObject      # recognized fields, including original envelope
    fingerprint: str     # canonical full parsed JSON identity, see DECISIONS

@dataclass(frozen=True)
class HttpResult:
    status: int
    body: JsonObject

@dataclass(frozen=True)
class CompiledRule:
    id: str
    priority: int
    enabled: bool
    when: JsonObject
    decision: MoneyDecision
    reason: str
    freeze: bool
    stop: bool

@dataclass(frozen=True)
class CompiledRuleset:
    version: str
    default_decision: MoneyDecision
    default_reason: str
    rules: tuple[CompiledRule, ...]
    referenced_facts: frozenset[str] # all enabled condition leaves

@dataclass(frozen=True)
class RuleResult:
    decision: MoneyDecision
    reason_codes: tuple[str, ...]
    matched_rules: tuple[CompiledRule, ...] # preserve evaluation order
    facts: JsonObject                    # recognized built-ins/features only

@dataclass
class Hold:
    seq: int
    source: str
    amount: int
    internal_receiver: str | None
    status: Literal['OPEN', 'RELEASED', 'CAPTURED'] = 'OPEN'

@dataclass(frozen=True)
class EventRecord:
    event: Event
    result: HttpResult

@dataclass
class BankState:
    session_id: str
    config: JsonObject
    balances: dict[str, int]
    customer_accounts: dict[str, str] # customer ID -> account ID
    frozen_accounts: set[str] = field(default_factory=set)
    holds: dict[int, Hold] = field(default_factory=dict)
    hold_used: dict[tuple[int, int, int, int], int] = field(default_factory=dict)
    confirmed_fraud_payees: set[str] = field(default_factory=set)
    history: list[EventRecord] = field(default_factory=list)
    records_by_seq: dict[int, EventRecord] = field(default_factory=dict)
    ruleset: CompiledRuleset | None = None
    ended: bool = False

class FactReader(Protocol):
    def get(self, keyword: str) -> Any: ...
    def echo(self, keywords: frozenset[str]) -> JsonObject: ...
```

BankState.ruleset must contain a default-only `CompiledRuleset` with empty rules after failed SESSION_START, so subsequent rule evaluation is total. `None` only during session creation before any money event. State is mutable only under ordered processing. Frozen dataclasses do not deep-freeze dicts; make defensive copies on commit/read as needed. The coordinator keeps `pending: dict[int, PendingDelivery]`, `cache: dict[int, CachedDelivery]`, `skipped: set[int]` or intervals, `next_seq`, lock/condition, monotonic gap timer, and per-pending future outside BankState. `records_by_seq` enables analyst lookups; response cache includes consumed 422. Do not accidentally allow skipped seq to be reused.

## 5. Function signatures and responsibilities

```python
# app/validator.py (B)
def parse_json(raw: bytes) -> JsonObject: ... # raise ContractError
# split identity envelope and full validation so known cached identity can be checked
def validate_envelope(payload: JsonObject) -> None: ...
def validate_event(payload: JsonObject, state: BankState | None) -> Event: ...

# app/rule_compiler.py (A)
async def compile_ruleset(raw: JsonObject, *, deadline: float) -> CompiledRuleset: ...
# deadline = asyncio loop monotonic absolute time; raises CompilationError on failure

# app/feature_engine.py (A)
def make_fact_reader(event: Event, state: BankState) -> FactReader: ...

# app/rule_engine.py (A)
def evaluate_rules(ruleset: CompiledRuleset, facts: FactReader) -> RuleResult: ...
def eval_condition(condition: JsonObject, facts: FactReader) -> bool: ...

# app/rule_policy.py (A)
def combine_matches(matches: tuple[CompiledRule, ...], ruleset: CompiledRuleset) -> tuple[MoneyDecision, tuple[str, ...]]: ...

# app/ledger.py (B)
def initialize_bank(event: Event) -> BankState: ...
def credit_money_in(state: BankState, event: Event) -> None: ...
def apply_money_out(state: BankState, event: Event, decision: MoneyDecision) -> None: ...
def apply_analyst_verdict(state: BankState, event: Event) -> None: ...
def hold_capacity_available(state: BankState, event: Event) -> bool: ...

# app/event_processor.py (B)
async def process_event(state: BankState, event: Event, *, deadline: float) -> HttpResult: ...
# Owns logical commit of state/history/record (exactly once) after a valid accepted event.

# app/session_manager.py (B)
async def decide(payload: JsonObject, *, deadline: float) -> HttpResult: ...
```

Integrator defines `ContractError(status: int, code: str)` and `CompilationError` in contracts. `initialize_bank` is called by session manager for first start; processor compiles/ACKs/records it; prevent another request from processing before start commit. `compile_ruleset` must return immutable result or fail without state mutation. `make_fact_reader` computes lazy/memoized facts from a consistent pre-event view; `evaluate_rules` echoes all enabled referenced facts before financial effects. Hold quota increment happens exactly once inside final HOLD apply. Processor controls freeze action and applies state effects atomically, appending history last; coordinator stores immutable HttpResult and advances cursor as part of the same logical ordered commit before resolving all waiters. Use copy-on-write/staged ledger deltas or a small rollback plan if a mutation can raise; do not leave a half-applied event. No await between partial ledger mutation and record commit.

## 6. Concurrency model

Single worker process owns registry. Global lock only for session creation/lookups, never for an entire request or model call. Per-session coordinator protects pending/cache/skip/next_seq. One runner per session handles committed events sequentially; different sessions may run concurrently. A waiter for a future seq must release the lock immediately so earlier events can arrive. Gap timer uses monotonic time, not `ts` or `received_at`, and must not start for an in-flight expected seq. Late dropped events return STALE_SEQ. A client timeout/cancel must not cancel a shared future or silently apply after deadline. Use `asyncio.shield` for shared waiters and an internal processing budget; compiler is bounded, with no late mutation. See EVENT_PROCESSING.md for race semantics.

## 7. Persistence and performance
Retain all session history and response caches throughout evaluation, including ended sessions for duplicates; avoid TTL that breaks replay. Never share ruleset state between sessions (a cache of immutable compiled rule content keyed by compiler version + exact text may be shared as a design optimization only). Do not hold a global lock while compiling. Warm feature registry at startup. Use O(history) feature scan initially; per-event memoization and candidate indexes if measured needed. Retain full history even after rule changes. Health must remain responsive under request bursts. Monitor p95/p99/max latency, gap waits, compilation failures, duplicate/conflict counts; do not log private keys or full raw payloads by default.

## 8. Acceptance and integration
Both branches must import the same contract commit and run targeted tests. Integration owner performs a merge, contract smoke check, full tests and official practice replay. Keep ambiguity-sensitive behaviour in policy helpers; don't spread fallback assumptions across ledger and features. If interfaces change, edit architecture and contracts together and rebase both worktrees before continuing. A human must approve major design changes and deployment.
