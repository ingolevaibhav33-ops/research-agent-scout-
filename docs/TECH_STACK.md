# MIVRA Scout — Technology Stack

**Status:** V1 technology recommendation, not implementation  
**Constraints:** One bounded agent, real integrations, affordable operations, inspectable evidence, derived from [PRD](PRD.md).

## 1. Recommended stack

| Area | V1 choice | Role and rationale |
|---|---|---|
| Language/runtime | Python 3.12+ (pin exact supported minor at build time) | Mature AI/provider libraries, typed domain logic, async I/O. Pin versions for repeatable builds. |
| HTTP API | FastAPI + Pydantic | Typed request/response validation, OpenAPI, async endpoints. API enqueues long work instead of running research inline. |
| Agent workflow | LangGraph | Explicit bounded graph, typed state, resumable checkpoints. One graph, no multi-agent supervisor. |
| Database | Managed PostgreSQL 16+ (confirm host-supported version) | Canonical persistence for configuration, queue, runs, provenance, memory, reports, and audit. JSONB only for flexible provider details. |
| ORM/migrations | SQLAlchemy 2.x + Alembic | Transactional persistence and controlled schema migrations; use explicit SQL for queue claim/locking where necessary. |
| Scheduler | APScheduler 4.x if stable and compatible at implementation time; otherwise pin a reviewed APScheduler 3.x version and use one scheduler instance | Calendar/interval triggers and timezone support. Single scheduler process initially; database uniqueness/leases protect run creation. |
| Background execution | Small Python worker process claiming Postgres run rows | Keeps requests fast, separates slow work from API, avoids broker cost at pilot scale. |
| Search | One selected genuine search/retrieval provider via adapter | Real, attributable research. Selection depends on terms, availability, geography, cost, and content access; no mock provider in production. |
| LLM | Provider API behind adapter with structured outputs | Use for query phrasing, evidence extraction, and synthesis. Use schemas, model pinning/config, limits, timeouts, and provider metadata. |
| Validation | Pydantic schemas plus deterministic citation/evidence validators | Prevent malformed or unsupported results from becoming accepted reports. |
| Logging/metrics/tracing | Standard structured logs; OpenTelemetry-compatible instrumentation; hosting platform metrics/alerts | Avoid heavyweight observability stack initially while retaining correlation and key run metrics. |
| Secrets | Hosting platform secrets manager | Keeps credentials out of database and source control; supports rotation. |
| Deployment | Containerized API, scheduler, worker; managed PostgreSQL | Reproducible deployment with independent process scaling and minimal ops. |
| Testing/evaluation | pytest, provider contract tests, recorded non-sensitive fixtures, hand-reviewed evaluation set | Separates integration reliability from claim/citation quality. Never use fixtures to present simulated research to users. |

**Version note:** Specific package and database versions change. Before implementation, verify currently supported releases, compatibility among LangGraph/APScheduler/SQLAlchemy, and provider SDK policies. Pin dependencies and review upgrades rather than relying on floating versions.

## 2. Component choices and tradeoffs

### Python and FastAPI

Python is the practical fit for the model and retrieval ecosystem. FastAPI provides clear contracts and makes asynchronous provider calls manageable. Keep domain operations independent from HTTP handlers. Use async end-to-end only where the actual SDK supports it; do not add complexity by mixing event loops with synchronous clients casually.

### LangGraph

Use LangGraph for explicit stateful orchestration, retries/checkpoint integration, and conditional paths. It is not itself the durable business database, scheduler, or general queue. Store canonical findings/reports in Postgres. Set graph recursion/step limits and explicit node budgets; avoid generic autonomous tool-calling loops.

### PostgreSQL instead of separate memory/vector services

V1's hardest requirement is provenance, history, and safe updates—not approximate semantic search at scale. Relational tables and full-text search keep citations and ownership enforceable with one database. A vector extension/service may be added only if evaluation demonstrates a meaningful retrieval benefit. If used later, embeddings are derived data and must be regenerable/deletable.

### APScheduler and queue semantics

APScheduler 4 redesigns its data stores to coordinate multiple schedulers and workers; APScheduler 3 has different behavior. The initial deployment still uses one scheduler process for simplicity and predictable operations. It enqueues durable work in a Postgres run table. Workers claim rows with transactions and leases. Scheduler coordination does not replace application-level run uniqueness, idempotency, or a durable research worker queue.

### Why no Redis or message broker in V1

A Postgres-backed queue is simpler and cost-effective at pilot volume. Its limitations—polling, lock contention, less sophisticated delayed/retry queues—are known. Add a dedicated broker only when measured throughput, latency, or isolation needs exceed the database queue's capacity.

### Real provider adapters

Search, language model, and delivery implementations are explicit provider adapters with contracts, timeouts, and version metadata. Production configuration must fail closed when credentials are missing. Development fixtures are for tests and must be visibly non-production; they cannot be surfaced as actual research results.

## 3. Process layout

```mermaid
flowchart TB
    subgraph Deployment[One application release]
      API[FastAPI process]
      SCHED[APScheduler process<br/>one active instance]
      WORKER[Worker process<br/>bounded concurrency]
    end
    API --> PG[(Managed PostgreSQL)]
    SCHED --> PG
    WORKER --> PG
    WORKER --> GRAPH[LangGraph workflow]
    GRAPH --> SEARCH[Search provider]
    GRAPH --> MODEL[LLM provider]
    WORKER --> DEST[Delivery provider]
    Secrets[Secrets manager] -. injects keys .-> API
    Secrets -. injects keys .-> SCHED
    Secrets -. injects keys .-> WORKER
```

The processes can share the same versioned image and code package but use distinct commands and permissions. For a very small prototype they may run in one deployment unit with separate process supervision, but production should isolate scheduler singleton and worker lifecycle from API restarts.

## 4. Operational configuration

Configuration should include database URL, search/LLM/delivery credentials, provider/model identifiers, connection timeouts, retry/backoff caps, per-run query/token/time/cost budgets, worker concurrency, scheduler timezone policy, log level, retention policy, and feature flags. Secrets are only secret-store injected values. User-specific destinations and preferences are separate, validated data.

Use environment-specific settings and safe startup validation. Missing production credentials should mark the relevant integration unavailable and prevent false-success reports. Use readiness checks for database and configured required providers; liveness checks should not fail merely because an external provider is temporarily unavailable.

## 5. Minimum operational signals

- Scheduler heartbeat and trigger lag.
- Queue count, oldest queued age, claim/lease expiry, worker heartbeat.
- Run counts by terminal state and stage; duration p50/p95.
- Search/provider success, latency, rate limits, result count, and retrieval coverage.
- LLM calls, schema failures, tokens, cost estimates, and retries.
- Accepted/rejected claim counts, citation resolution/support validation, duplicates/conflicts.
- Report delivery attempts and latency separate from research runs.
- Postgres connection pool saturation, query latency, storage/backup status.
- Per-Scout and global budget consumption.

Logs and traces are correlated by request/run/scout IDs. Avoid logging raw evidence, full prompts, credentials, or personal data by default.

## 6. Cost and capacity controls

- Fixed maximum searches and query length per run.
- Maximum retrieved source count and permitted content size.
- Maximum model calls, context size, output tokens, and repair attempts.
- Run wall-clock deadline and bounded concurrency.
- Per-Scout and global monthly usage ceilings/alerts.
- Provider-level timeouts and retry backoff; no retry storms.
- Store usage estimates/actual provider-reported usage per run where available.

## 7. Alternatives intentionally deferred

| Technology | Why deferred |
|---|---|
| Redis/Celery/RabbitMQ/SQS | More infrastructure than needed until queue throughput or retry semantics require it. |
| Kubernetes | Operational overhead disproportionate to initial bounded workload. |
| Vector database | No demonstrated V1 need; adds cost, data lifecycle, and consistency concerns. |
| Multiple LLM agents | Violates simplicity and adds coordination cost without a proven quality gain. |
| Browser automation/general-purpose crawler | Fragile, costly, and creates security/access-control concerns; use provider-supported retrieval. |
| Data lake/warehouse | No V1 analytics volume or requirements justify it. |
| Fine-tuned model | Requires data/evaluation investment; use prompt/schema iteration and provider models first. |

## 8. Technology selection gates before implementation

Confirm provider availability, contractual rights, geographic coverage, pricing, latency, source content access, retention, rate limits, and citation metadata. Verify library compatibility and support lifecycle. Define a pilot capacity and load target. Select one delivery channel. Establish retention/deletion policy and secrets handling. No adapter is production-ready until it has a real integration, observable failures, bounded cost, and contract tests.


