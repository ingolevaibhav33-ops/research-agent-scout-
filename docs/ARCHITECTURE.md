# MIVRA Scout — System Architecture

**Status:** V1 architecture design, derived from [PRD](PRD.md)  
**Implementation status:** Design only; no code is specified or created here.

## 1. Architecture goals

The system performs recurring, bounded research for one topic per Scout. It must preserve evidence and history, distinguish research from delivery status, recover safely from transient failures, and show when a run is incomplete. The architecture favors a small number of deployable components and PostgreSQL as the durable source of truth.

### Architectural principles

- A single agent workflow owns the research responsibility. LangGraph orchestrates explicit steps; it does not create or delegate to other agents.
- The workflow is bounded and mostly deterministic. The model is used for semantic tasks (query drafting within a template, extraction, synthesis), not for unbounded tool selection or control flow.
- External I/O is behind interfaces so provider changes do not infect domain logic.
- Every derived claim points to source evidence and a run/configuration revision.
- The API, scheduler, and worker may be separate processes for operational isolation, while remaining one application and one workflow.
- PostgreSQL is sufficient initially. No vector store, message broker, cache, or Kubernetes is a V1 requirement.

## 2. System context

```mermaid
flowchart LR
    U[User] -->|Configure, inspect, pause, run now| API[FastAPI]
    API --> DB[(PostgreSQL)]
    API -->|Enqueue run request| DB
    SCH[APScheduler process] -->|Due schedule claim| DB
    DB --> WORKER[Research worker]
    WORKER --> GRAPH[LangGraph bounded workflow]
    GRAPH --> SEARCH[Search/retrieval provider]
    GRAPH --> LLM[LLM provider]
    GRAPH --> DB
    WORKER --> DELIVERY[Delivery adapter]
    DELIVERY --> DEST[Configured report destination]
    API --> U
```

**Trust boundaries:** The user/API boundary; provider boundaries for search and language model calls; and the untrusted-content boundary around every retrieved document. Retrieved text is evidence, never executable instructions. No external side-effect tools are exposed to the research graph.

## 3. Logical architecture

### API/control plane — FastAPI

Responsibilities: authentication/authorization integration, Scout configuration and lifecycle APIs, manual-run requests, report/history reads, and health endpoints. It validates user input and stores versioned configuration. It must not run long research synchronously inside a request. A manual run creates a durable run request and returns its identifier/status.

### Scheduler — APScheduler

Responsibilities: create due run requests based on active Scouts and configured timezone/cadence. Use a persistent PostgreSQL job store only if its operational behavior is supported and tested with the chosen APScheduler version. For the simplest V1 deployment, run exactly one scheduler instance and persist schedule definitions/state in PostgreSQL. A scheduler tick should enqueue work, not perform research itself.

APScheduler 4 redesigns data stores to coordinate multiple schedulers and workers, while APScheduler 3 has different semantics. Select and pin a major version deliberately. Even with scheduler coordination, APScheduler is not the research-run business queue or an exactly-once guarantee: enforce due-run uniqueness, worker claiming, and idempotency in application tables using constraints and transactions.

### Run worker

A separate process polls/claims due or manual run records from PostgreSQL using transactional row locking (`FOR UPDATE SKIP LOCKED` where supported), marks ownership/lease and heartbeat, then executes one bounded graph. This avoids request timeouts and allows API availability when a provider is slow. Initial deployment can run one worker; scale worker count only after measuring backlog and provider rate limits.

### Research domain / LangGraph

A single graph implements the lifecycle from run context to report artifacts. Nodes have narrow inputs/outputs, explicit limits, persisted checkpoints where useful, and typed state. Graph decisions are limited to bounded branches (for example, partial retrieval or no relevant candidates), with a maximum iteration count. A graph checkpoint is operational recovery state; domain memory remains normalized in PostgreSQL.

### Provider adapters

- **Search/retrieval adapter:** one real, configured search provider in initial deployment. Returns provider IDs, URLs, titles, snippets/content if licensed and available, publication dates, retrieval timestamps, and errors. No fake fallback results.
- **LLM adapter:** structured-output extraction and report synthesis. Use a configurable provider/model, schemas, timeouts, token limits, and retry policy. Persist model/provider/version metadata for reproducibility.
- **Delivery adapter:** one real delivery route for V1. Delivery state is separate from research run state.

### PostgreSQL persistence

Stores users/workspaces and ownership references, Scout configuration revisions, scheduled/manual run records, evidence sources, extracted claims, memory state, reports, graph checkpoints if needed, delivery attempts, and audit events. Use migrations, foreign keys, uniqueness constraints, and indexes. PostgreSQL full-text search can support basic memory lookup initially. Add embeddings/vector search only if evaluation shows lexical/topic matching is insufficient.

## 4. Deployment topology

Recommended initial topology: one FastAPI service, one scheduler process, one worker process, and one managed PostgreSQL database. They can share a container image and application package while running distinct process commands. Keep database backups and migration management in the selected hosting platform. Avoid Redis and a dedicated broker initially because the run queue is modest and Postgres transactions provide adequate durability and claim semantics at pilot scale.

The API and worker should have separate resource limits and least-privilege credentials where practical. Provider keys are injected from a secrets manager/environment at runtime; they are never stored in Scout records. If a future workload needs high throughput or durable delayed queues, move dispatch to a broker without changing graph/domain contracts.

## 5. Agent execution lifecycle

1. **Trigger:** APScheduler detects a due active Scout, or API receives an authorized run-now request.
2. **Create/claim:** Insert an idempotent run request keyed by Scout and scheduled slot or manual idempotency key. Worker atomically claims it, records configuration revision, start time, lease, and budget.
3. **Load context:** Load topic brief, filters, recent memory, last successful run, and provider/cost limits.
4. **Plan:** Build bounded search intents from the brief plus known gaps/recent changes. Validate queries against policy and limits.
5. **Retrieve:** Execute queries through the configured search adapter. Persist outcomes, metadata, and permitted content. A failed provider call is not an empty result.
6. **Extract:** Normalize candidate documents; extract atomic claims with dates, entities, evidence spans, and source links using structured output. Reject malformed or unsupported records.
7. **Score and deduplicate:** Rank claims by fit, novelty, evidence quality, freshness, and significance. Merge exact/near duplicates while preserving source records and disagreements.
8. **Compare and update memory:** Link claims to prior findings, flag updates/conflicts/stale claims, and transactionally write new memory version.
9. **Synthesize:** Generate a schema-validated report from selected claim records only. Check citations, coverage and status; never ask the model to invent evidence.
10. **Commit:** Persist report, graph outcome, counters, and terminal run state atomically where possible.
11. **Deliver:** Attempt destination delivery with a separate idempotency key and state. Research can be completed even if delivery is pending or fails.
12. **Recover/close:** Update heartbeat/lease; transient errors retry within budget. On terminal outcome, release lease and expose the actual state.

```mermaid
stateDiagram-v2
    [*] --> Queued
    Queued --> Claimed: worker claim
    Claimed --> Retrieving
    Retrieving --> Extracting: retrieval available
    Retrieving --> Partial: bounded provider failure
    Extracting --> Comparing
    Comparing --> Reporting
    Reporting --> Completed: valid report committed
    Reporting --> Partial: coverage/quality limits
    Claimed --> RetryWait: transient failure
    Retrieving --> RetryWait: transient failure
    Extracting --> RetryWait: transient failure
    RetryWait --> Queued: retry budget remains
    RetryWait --> Failed: retry exhausted
    Completed --> DeliveryPending
    DeliveryPending --> Delivered
    DeliveryPending --> DeliveryFailed
    Partial --> DeliveryPending
    Failed --> [*]
    Delivered --> [*]
    DeliveryFailed --> [*]
```

## 6. API and data contracts

Keep API resources small and versioned: `Scout`, `ScoutConfigRevision`, `Run`, `Finding`, `Report`, and `DeliveryAttempt`. Use stable IDs, explicit UTC timestamps, and status enums. Do not return provider secrets or raw internal prompts. Report APIs return citations as structured source references, not only inline Markdown.

Potential operations include create/update/pause/resume/delete Scout; request run; list runs/reports; fetch report with evidence; and readiness/liveness health. Authentication method depends on deployment context and is an implementation decision; authorization must always scope by owner/workspace.

## 7. Key technical decisions

| Decision | Choice | Reason / tradeoff |
|---|---|---|
| Workflow orchestration | LangGraph, one bounded graph | Provides explicit stateful steps and checkpoints; graph is constrained to avoid arbitrary agent loops. |
| API | FastAPI | Typed request/response contracts and async I/O suit a Python service; long work remains off-request. |
| Durable state | PostgreSQL | Transactions, constraints, JSONB where useful, full-text search, and one managed datastore reduce infrastructure. |
| Background scheduling | APScheduler + DB-backed run records | Suitable for modest recurring schedules; database uniqueness/leases provide run safety. APScheduler is not treated as a distributed queue. |
| Worker transport | PostgreSQL queue table initially | Avoids a broker at pilot scale; row-lock claims and leases are inspectable. Tradeoff: throughput/queue semantics are limited. |
| Memory search | Relational and PostgreSQL full-text initially | Provenance and exact history matter more than semantic recall at V1. Add embeddings only after evaluation. |
| Model usage | Structured extraction and synthesis, bounded calls | Uses AI where language understanding helps while keeping retrieval, limits, persistence, and status deterministic. |
| Retrieval | Provider adapter with one real provider | Explicit provenance and manageable cost; provider outage is visible, not simulated. |
| Delivery | Adapter and separate delivery lifecycle | Prevents a delivery error from corrupting research completion status. |
| Scale | Vertical/worker-count scaling before platform complexity | Cost-conscious; introduce broker/vector infrastructure only with measured bottlenecks. |

## 8. Security and operational controls

Enforce tenant ownership in every query and mutation. Separate secrets from ordinary records. Treat retrieved documents and snippets as hostile untrusted input; delimit content and prohibit graph tools from interpreting it as instructions. Network egress should be limited to configured providers and destinations. Apply per-Scout and system-wide request, token, time, and estimated-cost budgets. Use provider timeouts and bounded retries. Audit configuration changes, run transitions, source retrieval metadata, and deletion without logging secrets.

## 9. Observability

Structured logs include `scout_id`, `run_id`, `config_revision`, `graph_node`, `provider`, and correlation ID, with sensitive content excluded. Metrics cover scheduled lag, queue depth/age, run duration/outcome, provider success/latency/rate limits, retrieved sources, citation validation, token/cost estimates, retries, delivery status, and stale Scouts. Traces follow trigger → claim → graph node → provider → commit → delivery. Alerts focus on missed schedules, growing queue age, repeated provider failures, stuck leases, unexpected cost, and database saturation.

## 10. Deferred architectural evolution

Add a broker when Postgres queue contention or latency becomes measurable; vector retrieval when memory recall tests demonstrate material misses; more providers only after operator and quality requirements justify the cost; multi-region or autoscaling infrastructure only after availability/volume demands. None of these changes alters the one-agent V1 responsibility.


