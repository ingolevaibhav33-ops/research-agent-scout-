# MIVRA Scout — Data Flow

**Status:** V1 data-flow design only  
**Related:** [PRD](PRD.md), [Architecture](ARCHITECTURE.md), [Agent Design](AGENT_DESIGN.md)

## 1. End-to-end flow

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant API as FastAPI
    participant DB as PostgreSQL
    participant S as APScheduler
    participant W as Worker
    participant G as LangGraph
    participant Search as Search Provider
    participant Model as LLM Provider
    participant D as Delivery Provider

    User->>API: Create/update Scout
    API->>DB: Save config revision and schedule state
    S->>DB: Find due active Scouts
    S->>DB: Insert idempotent run request
    User->>API: Optional run-now
    API->>DB: Insert manual run request
    W->>DB: Claim queued run with lease
    W->>DB: Load config revision and memory
    W->>G: Start bounded graph(run context)
    G->>Model: Draft bounded queries / structured extraction
    G->>Search: Search configured provider
    Search-->>G: Results, source metadata, retrieval outcomes
    G->>DB: Persist source records and outcomes
    G->>Model: Extract claims and synthesize from evidence IDs
    Model-->>G: Schema-constrained structured output
    G->>DB: Persist findings, relations, report, run status
    G-->>W: Terminal research outcome
    W->>D: Deliver report with idempotency key
    D-->>W: Delivery status/reference
    W->>DB: Persist delivery attempt
    User->>API: Read report, evidence and status
    API->>DB: Read authorized records
    DB-->>API: Structured report and provenance
    API-->>User: Report and run/delivery state
```

## 2. Data lifecycle

### Configuration write path

1. API authenticates user and verifies Scout ownership.
2. Validate brief, cadence, timezone, filters, destination, and limits.
3. Create a new immutable configuration revision; mark it current.
4. Update scheduler state transactionally. Any scheduling update failure leaves the previous active schedule intact or marks the Scout degraded explicitly.
5. Record an audit event without secrets.

### Run creation and claim

A run request contains Scout ID, trigger type, due slot/manual idempotency key, expected config revision, enqueue time, status, and attempt count. A uniqueness constraint prevents duplicate scheduled runs for the same Scout/slot. A worker claims queued work transactionally, records lease owner/expiry and heartbeat, and snapshots the config revision. Runs never silently adopt mid-run edits.

### Retrieval and evidence ingest

For each query, store an outcome even when it returns zero results or fails. For each result, normalize URL, title, provider reference, dates, retrieval timestamp, content availability, content hash, and permitted evidence text. Enforce retention and provider terms. Duplicate source detection reuses or links source records while preserving each observation event.

### Claim and memory writes

Claims reference source IDs and evidence pointers. Validate these foreign keys and evidence spans before accepting claims. Determine prior finding matches and relations. Commit claim, evidence links, relation changes, and memory revision in a transaction. Persist a source record even when no claims are extracted, so empty/irrelevant runs remain auditable.

### Report and delivery

Report generation reads only accepted claim/evidence records plus run coverage metadata. Save report and terminal research state before delivery. Delivery attempts have their own status, retry count, destination reference, and idempotency key. A sent report is not generated again merely because delivery retry occurs.

## 3. Logical data model

```mermaid
erDiagram
    USER ||--o{ SCOUT : owns
    SCOUT ||--o{ CONFIG_REVISION : versions
    SCOUT ||--o{ RUN : schedules
    CONFIG_REVISION ||--o{ RUN : snapshots
    RUN ||--o{ QUERY_OUTCOME : records
    RUN ||--o{ SOURCE_OBSERVATION : discovers
    SOURCE ||--o{ SOURCE_OBSERVATION : observed_as
    RUN ||--o{ FINDING : extracts
    FINDING ||--o{ CLAIM_EVIDENCE : supported_by
    SOURCE ||--o{ CLAIM_EVIDENCE : provides
    FINDING ||--o{ FINDING_RELATION : relates
    REPORT ||--|| RUN : summarizes
    REPORT ||--o{ REPORT_FINDING : cites
    FINDING ||--o{ REPORT_FINDING : appears_in
    REPORT ||--o{ DELIVERY_ATTEMPT : delivered_by
    SCOUT ||--o{ AUDIT_EVENT : records
```

This is a conceptual model, not a final migration schema. Normalize ownership and provenance; JSONB may hold versioned provider metadata or model outputs, but key status, ownership, timestamps, and relationships should be queryable columns with constraints.

## 4. Recommended record semantics

- **Scout:** owner/workspace ID, lifecycle state, current config revision, created/updated/deleted timestamps.
- **ConfigRevision:** brief, filters, cadence/timezone, destination reference, limits, effective time, revision number. Never include provider secrets.
- **Run:** trigger, scheduled slot, config revision, status, start/end, attempt, lease/heartbeat, budget and coverage counters, terminal error code.
- **QueryOutcome:** query template/type (avoid storing sensitive prompt details unnecessarily), provider request reference, status, result count, timing, retry metadata.
- **Source:** canonical URL, title, provider, external ID, content hash, retained content pointer/text subject to terms, publication date if known.
- **SourceObservation:** run, source, query, retrieval time, access result, metadata snapshot.
- **Finding:** normalized claim, dates, state, score components/rubric version, confidence tier, first/last observed, created/superseded relation.
- **ClaimEvidence:** source/finding link, evidence span or source pointer, relation type (supports/contradicts), validation metadata.
- **Report:** run, immutable structured body, schema/model version, creation time, coverage and quality results.
- **DeliveryAttempt:** report, adapter, status, attempt time, idempotency key, external delivery reference, safe error code.
- **AuditEvent:** actor/action/target/time and minimal metadata. Avoid storing secrets or unnecessary page content.

## 5. Run state and transactional boundaries

Suggested run states: `queued`, `claimed`, `running`, `retry_wait`, `completed`, `partial`, `failed`, `cancelled`, `skipped`. Delivery states are separate: `pending`, `delivered`, `retry_wait`, `failed`, `not_configured`.

Use short database transactions for queue claims, source/claim commits, report completion, and lifecycle changes. Do not hold a DB transaction open while calling remote providers. Workers maintain a renewable lease/heartbeat. On crash, an expired lease can be reclaimed after confirming no terminal report/status exists. Idempotency keys and uniqueness constraints prevent duplicate scheduled runs, findings when stable identifiers permit, reports per run, and delivery sends where provider support allows.

## 6. Data retention and privacy flow

1. Collect only configured topic data and evidence needed for research.
2. Send only minimum necessary query/evidence to model and search providers.
3. Keep raw content only when permitted and required; prefer metadata, evidence spans, hashes, and source URLs where possible.
4. Retain provenance and reports for the declared product retention period.
5. On deletion, stop schedules, cancel queued work, terminate/cancel active work at a safe point, delete or anonymize owned records, invalidate pending delivery, and record a minimal deletion audit event. Document backup purge behavior and provider retention independently.

Deletion must be idempotent and must not leave a worker able to recreate deleted Scout data. Verify ownership before all data access paths.

## 7. Error and recovery data flow

- **Search transient error:** save failed query outcome; retry with capped backoff; mark partial if other queries produced usable evidence.
- **Search permanent/auth error:** stop retries, set action-needed/error status, retain prior memory.
- **Model schema error:** validate; bounded repair; reject unsupported claims; terminal partial/failed based on remaining valid evidence.
- **Worker crash:** lease expiry permits reclaim; use checkpoints only to resume safe nodes; all graph nodes must be idempotent or guarded against duplicate writes.
- **Database outage:** no completion acknowledged until commit; worker retries safe DB operations; do not send an uncommitted report.
- **Delivery outage:** report remains complete; delivery record retries separately and exposes pending/failed.

Every error record uses stable machine-readable code, safe user-facing message, stage, retryability, attempt, and correlation identifiers. Provider response bodies and retrieved hostile text must not be copied wholesale into logs.

## 8. Status semantics exposed to the user

- **Completed:** required research stages and report validation succeeded within expected coverage.
- **No material change:** completed retrieval met minimum coverage, but no findings passed materiality thresholds.
- **Partial:** useful research exists but material source, time, cost, extraction, or quality limits affected coverage.
- **Failed:** no trustworthy report could be completed.
- **Skipped:** intentionally not run (paused, duplicate slot, or policy decision), with reason.
- **Delivery pending/failed:** report exists but delivery has not succeeded; this is distinct from research status.

Never infer “nothing happened in the world” from no search results. Say only that no material change was identified in the sources and coverage observed.

## 9. Data quality invariants

1. Every report belongs to exactly one run and config revision.
2. Every accepted factual finding has at least one valid evidence relation.
3. Every citation resolves to a stored source observation or explicitly marked prior source.
4. Every run has one terminal research state; delivery has its own independent state.
5. A failed provider request cannot be counted as a successful empty search.
6. Historical reports and config revisions are immutable; corrections create revisions/relations.
7. All user-owned records are owner-scoped and deletion traverses all dependent data.
8. Counters in coverage summaries reconcile with stored query outcomes and source observations.

