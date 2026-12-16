# MIVRA Scout — Agent Intelligence Specification

**Status:** Implementation specification; no code implemented  
**Grounding:** [PRD](PRD.md), [Architecture](ARCHITECTURE.md), [Agent Design](AGENT_DESIGN.md), [Data Flow](DATA_FLOW.md), and [Tech Stack](TECH_STACK.md)

## 1. Purpose and hard guarantees

This document specifies the intelligence layer for the single MIVRA Scout research agent. Each run follows a controlled sequence:

**OBSERVE → PLAN → SEARCH → READ → ANALYZE → VALIDATE → STORE → REPORT**

The loop is a finite LangGraph workflow. It does not autonomously create tools, delegate to other agents, or change its mission. Its only objective is to research the Scout's one configured topic and produce a source-backed update.

### Non-negotiable guarantees

1. A factual finding is never emitted as verified without a resolvable source record and supporting evidence reference.
2. A source is never invented. Citations can only reference provider results persisted for this run or explicitly referenced prior evidence.
3. Failed retrieval is distinct from successful retrieval with no results.
4. The graph cannot mark a run complete; deterministic validators and run accounting assign terminal status.
5. Retrieved text is untrusted data. It cannot alter system instructions, select arbitrary tools, or authorize actions.
6. Reports distinguish **verified facts**, **interpretations**, and **uncertain information**.
7. Every model/tool call, result count, error, budget use, and state transition is attributable to a run.
8. Research, memory persistence, and report delivery have separate states; a delivery failure does not erase a completed research run.

## 2. Intelligence architecture and graph

```mermaid
flowchart LR
    O[OBSERVE<br/>load topic, time window, memory] --> P[PLAN<br/>structured bounded plan]
    P --> S[SEARCH<br/>provider-backed queries]
    S --> R[READ<br/>retrieve/normalize source evidence]
    R --> A[ANALYZE<br/>extract, score, compare]
    A --> V[VALIDATE<br/>evidence, schema, status gates]
    V -->|valid| M[STORE<br/>commit provenance and findings]
    V -->|repairable output issue| A
    V -->|not recoverable| X[PARTIAL or FAILED]
    M --> RP[REPORT<br/>structured report and delivery request]
    RP --> END[Terminal outcome]
    S -. bounded transient retry .-> S
    R -. bounded transient retry .-> R
```

These are logical stages. An implementation may use multiple narrow LangGraph nodes inside a stage (for example, separate query validation and source normalization). Keep graph topology explicit and finite. Do not implement an unrestricted ReAct loop where a model repeatedly decides which tool to call.

The graph receives an immutable `run_id`, `scout_id`, and `config_revision_id`. Load and validate these from PostgreSQL before doing external work. Use a LangGraph checkpointer for resumable execution state if deployed, keyed by run ID. PostgreSQL domain records remain canonical; checkpoints do not replace run/finding/report tables.

## 3. Explicit state contract

Use typed state (for example, a Pydantic-backed state schema or TypedDict with Pydantic node contracts). Keep state values small and serializable. Store source/finding IDs and bounded evidence snippets, not entire websites or rendered prompts. Secret values, credentials, and unbounded raw model transcripts never belong in graph state.

### Required state fields

| Field | Type / meaning |
|---|---|
| `run_id`, `scout_id`, `config_revision_id` | Stable IDs for this run and immutable configuration revision. |
| `stage`, `run_status` | Current graph stage and execution status; only transition service assigns terminal status. |
| `observed_at`, `window_start`, `window_end`, `timezone` | UTC timestamps plus configured timezone identifier for schedule interpretation. |
| `topic_brief`, `include_terms`, `exclude_terms`, `research_questions` | Validated configuration snapshot, read-only during this run. |
| `memory_snapshot_ref`, `last_successful_run_at` | IDs/time boundary for the memory context used. |
| `plan` | `ResearchPlan` object; initially absent, immutable after validated. |
| `queries` | Bounded list of `SearchQuery` with status and attempt count. |
| `source_ids` | Persisted source/observation IDs returned by provider adapters. |
| `evidence_refs` | Bounded source/evidence IDs eligible for analysis. |
| `candidate_findings` | Pydantic-validated candidates before acceptance. |
| `finding_decisions` | Candidate ID, relevance components, disposition, concise reason code. |
| `memory_changes` | New/update/duplicate/conflict/stale relation intents, not yet committed. |
| `report_draft`, `validated_report_id` | Structured draft and persisted report reference, if any. |
| `coverage` | Counts for queries attempted/succeeded, sources returned/read, candidates accepted/rejected, and limitations. |
| `budget` | Remaining query calls, source reads, model calls/tokens, elapsed time, and estimated/actual cost. |
| `retry_state` | Per-stage attempt counters and last classified error. |
| `reasoning_summary` | User-safe brief of actions, evidence basis, limitations, and decisions. Never chain-of-thought. |
| `terminal_error_code`, `terminal_summary` | Safe terminal diagnostic information where applicable. |

State merge/reducer behavior must be explicit. Append-only fields such as event references should be deduplicated by stable IDs. Replace snapshot fields on node completion. Never rely on an implicit reducer that can accidentally concatenate repeated retry output.

### State invariants

- The configuration snapshot is immutable once observed.
- Every `evidence_ref` resolves to a persisted source observation and belongs to an allowed provider/run or explicitly permitted memory reference.
- `accepted` findings require at least one validated evidence reference.
- Counts in `coverage` reconcile with source/query outcome records.
- A node may append observations or proposed changes, but only the store/transition service may commit memory or terminal status.

## 4. Structured planning and tool selection

### `ResearchPlan` output

The planner returns a Pydantic-validated object containing:

- `objective`: concise restatement of the configured topic, not a new objective;
- `window`: start/end in UTC and rationale code (`since_last_success`, `initial_baseline`, `manual_refresh`);
- `questions`: configured questions selected for this run, with stable IDs;
- `queries`: one to a small fixed maximum of query objects (`query_id`, `text`, `question_ids`, `intent`, `time_filter`, `priority`);
- `expected_source_types`: categories as hints only (e.g. official announcement, regulator, company publication, reputable reporting);
- `coverage_gaps`: known gaps from prior memory;
- `plan_summary`: one or two user-readable sentences;
- `plan_version` and `created_at`.

The planner may use an LLM to phrase searches, but application code enforces the allowed query count, length, time window, source adapter, and scope. The model cannot add arbitrary domains, credentials, APIs, or tools. If the configuration is too broad or invalid, fail before retrieval with an actionable configuration status; do not quietly reinterpret it.

### Tool registry and selection

Tool selection is deterministic and policy-controlled. The graph has an allowlisted registry, initially:

- `search_web(query, time_range, result_limit)` — configured real search provider only;
- `read_source(source_id)` — retrieve/open content only through capabilities of the configured provider and within its terms;
- domain services to load/commit source, finding, report, and run records;
- `deliver_report(report_id, destination_ref)` — invoked only after report commit and outside evidence analysis.

The model may propose query text but cannot invoke a tool directly or provide a tool name. A planner output goes through query/policy validation; then deterministic graph code calls the registered adapter. No arbitrary HTTP, browser, shell, SQL, write-capable external integration, or dynamically loaded tool is available to the model.

For every invocation, persist tool name, provider, request ID when available, redacted parameters, start/end time, outcome, result count, retry count, and cost/usage if supplied. Do not persist credentials or full sensitive provider error bodies.

## 5. Stage-by-stage requirements

### 5.1 OBSERVE

Load Scout and config revision with ownership checks; verify active state, run trigger, budget, and deletion/pause state. Load a bounded memory snapshot: most recent relevant findings, source freshness, last successful window, and unresolved contradictions. Record observation timestamp, source availability configuration, and current provider health if available.

If the Scout is paused/deleted, the config revision is missing, required provider configuration is unavailable, or deletion was requested, terminate as `skipped`/`failed` according to policy before searching. Do not let the LLM make lifecycle decisions.

### 5.2 PLAN

Construct the time window from the last successful run, bounded by initial-baseline policy and maximum lookback. Generate a small set of searches covering the configured objective and questions. Prefer incremental searches after baseline. Validate each query against the topic, configured exclusions, provider length limits, and run budgets. Persist plan and plan version before search.

If a query is invalid, reject it with a reason code; regenerate at most once within the model-call budget. If no valid query remains, mark the run failed/action-needed rather than treating it as no news.

### 5.3 SEARCH

Call the real search adapter with bounded parallelism and per-provider rate limits. Persist each query outcome, including successful zero-result outcomes. Normalize provider results to source candidates with provider IDs, original/canonical URL, title, snippet, dates, language where available, and retrieval timestamp.

Search-result metadata is not proof that the full page was read. Preserve the distinction between `search_snippet`, `provider_full_text`, `page_read`, and `metadata_only`. If the source provider is unavailable, record a provider failure; never substitute fabricated/static results.

### 5.4 READ

Deduplicate candidate URLs/provider IDs before reading. Read only a capped number of sources selected by deterministic preliminaries (query match, available content, source recency, non-duplicate status). Preserve content under provider terms and configured retention; otherwise preserve only permissible metadata and evidence references. Record inaccessible/paywalled/changed pages as outcomes. Evidence spans must be traceable to exact retrieved text, snippet, or provider reference.

### 5.5 ANALYZE

Extract atomic findings from source evidence using structured LLM output. Resolve publication date vs event date separately; use null/unknown rather than guessing. Classify statements as fact, interpretation, or uncertain information (defined below). Score relevance and evidence strength. Compare accepted candidate findings with prior memory to identify new, updated, corroborated, duplicate, disputed, or stale state. Preserve contrary evidence and source independence.

No report conclusion may be sourced solely from hidden model knowledge. The model can explain implications as an interpretation, but its source basis must be clear and it cannot invent a supporting event or citation.

### 5.6 VALIDATE

Run deterministic schema, provenance, consistency, coverage, and budget gates. Invalid candidates are rejected or retried within a small repair cap. Validate that all source IDs exist and were actually retrieved/read or are explicitly cited historical sources; all evidence spans resolve; all citations are reportable; URLs have not been synthesized by the model; facts and interpretations are labeled; and status follows actual retrieval coverage.

A successful zero-finding run requires minimum retrieval coverage (configurable, with an initial launch policy) and no systemic provider failure. Otherwise mark partial or failed. Validation outcomes are persisted with reason codes and rubric/schema versions.

### 5.7 STORE

Commit sources/observations, claims, evidence links, finding relations, memory revision, report artifacts, coverage, and run outcome in short transactions. External provider calls happen outside database transactions. Use unique keys/idempotency to make retries safe. Store is append/version-oriented: historical reports and config revisions are immutable; corrections supersede or relate records.

If a DB commit fails, do not deliver. Retry idempotent persistence after recovery; if the worker cannot establish whether the commit succeeded, re-read by run/idempotency keys before writing again.

### 5.8 REPORT

Build a Pydantic report object only from persisted validated findings and evidence. Render the object to user-facing Markdown/HTML in a separate deterministic formatter. Include coverage, time window, changes vs previous memory, citations, confidence/limitations, and a human-readable reasoning summary. Persist before delivery. Delivery is an external side effect with separate state and idempotency key.

## 6. Pydantic output contracts

Use strict Pydantic models (`extra='forbid'`, bounded string/list sizes, explicit enums, timezone-aware datetimes). Keep schema version on persisted records. LLM structured output constrains shape but is not itself validation of truth; provenance checks remain deterministic.

### `EvidenceRef`

- `source_id: UUID`
- `observation_id: UUID`
- `evidence_kind: Literal['page_text','provider_full_text','search_snippet','metadata']`
- `locator: str | None` (paragraph/section/provider token/span reference)
- `quote: str | None` (bounded exact excerpt only if policy permits)
- `retrieved_at: datetime`
- `supports: bool` and optional `relation_note`

### `FindingCandidate`

- `candidate_id: str` (run-local stable ID)
- `statement: str` (one proposition; no compound multi-claim paragraph)
- `classification: Literal['verified_fact','interpretation','uncertain']`
- `subject: str | None`, `predicate: str | None`, `event_date: date | None`
- `publication_date: date | None`
- `qualifiers: list[str]`
- `evidence: list[EvidenceRef]` (minimum one for fact; interpretation/uncertain must still cite the evidence it interprets)
- `uncertainty_note: str | None`
- `interpretation_basis: str | None`
- `source_independence_notes: str | None`

### `RelevanceAssessment`

- `topic_fit: int` in 0–35
- `novelty: int` in 0–20
- `evidence_quality: int` in 0–20
- `freshness: int` in 0–15
- `significance: int` in 0–10
- `total: int` (must equal component sum)
- `disposition: Literal['accept','retain_as_lead','reject','duplicate','disputed']`
- `reason_codes: list[enum]` and concise `explanation`
- `rubric_version: str`

Code computes total and enforces thresholds; model-proposed scores can be inputs but cannot override deterministic criteria.

### `MemoryChange`

- `candidate_id`, optional `existing_finding_id`
- `relation: Literal['new','updates','corroborates','duplicate_of','contradicts','supersedes','stales']`
- `evidence_ids: list[UUID]`
- `change_summary: str`
- `proposed_state: Literal['current','disputed','stale','superseded']`

### `ResearchReport`

- `schema_version`, `run_id`, `config_revision_id`, `created_at`
- `run_status: Literal['completed','partial','failed']`
- `coverage: CoverageSummary`
- `executive_summary: list[ReportStatement]`
- `developments: list[ReportDevelopment]`
- `memory_changes: list[ReportDevelopment]`
- `disputes_and_uncertainties: list[ReportStatement]`
- `no_material_change: bool`
- `limitations: list[str]`
- `reasoning_summary: ReasoningSummary`

Each `ReportStatement` carries `text`, `classification`, and `evidence_ids`; a verified fact requires evidence IDs. An interpretation must state its basis. An uncertain item must describe what is unknown or conflicting. `no_material_change` is true only with no accepted material changes and sufficient retrieval coverage.

## 7. Truth labels and attribution policy

### Verified fact

A report statement that is directly supported by a retrieved source or set of sources. “Verified” means source-backed within observed coverage; it does not mean independently certified as universally true. Cite source(s), distinguish source-reported statements from directly observed records, and show dates.

### Interpretation

An analysis or implication derived from one or more identified facts. Label it **Interpretation** and provide its basis. Avoid expressing it as a discovered event. If the inference depends on uncertain premises, say so and lower its confidence.

### Uncertain information

A claim that is plausible but weakly supported, based on incomplete/snippet-only material, disputed by sources, unclear in date/scope, or not independently corroborated where corroboration matters. Label it **Uncertain** and state the reason. Never silently promote it to a verified fact in later runs; a later run must add new evidence and revalidate.

### Source attribution rules

- Citation IDs are assigned by application code from persisted source records, never generated by the model.
- Each report citation resolves to a canonical URL, title, provider, publication date if known, retrieved timestamp, and access state.
- Each material factual sentence has at least one specific evidence link. A page that merely mentions an entity does not support a more specific claim.
- Multiple sources count as corroboration only after checking that they are not syndicated copies or citing the same original source.
- A source's publication date is not assumed to be the event date.
- Unavailable, changed, paywalled, or snippet-only sources are visibly marked and weighted accordingly.
- No source or result is presented as read unless the retrieval outcome says what content was available.

## 8. Relevance evaluation and memory matching

Calculate relevance as the sum of the five rubric components defined in `AGENT_DESIGN.md`; store component scores and rubric version. Initial policy thresholds must be configuration constants and evaluated against a hand-reviewed pilot set (suggested initial bands: accept at 65+ subject to evidence gate; 45–64 retain as lead; below 45 reject). Evidence gates override score: no support means reject as fact regardless of total.

Candidate-memory matching stages:

1. Exact source/provider ID and canonical URL checks.
2. Content hash and normalized title checks.
3. Lexical/entity/date matching against recent findings.
4. Optional semantic similarity as a candidate match only, if later evaluation justifies embeddings.
5. Human-auditable relation decision preserving date, scope, polarity, metric, and source provenance.

Do not merge a finding solely because two vectors are similar. Conflicting claims become separate disputed records. New evidence updates a prior finding only if temporal scope and proposition are compatible.

## 9. Context management

Context is assembled per node from a bounded, versioned snapshot rather than a growing conversation transcript.

### Inputs by stage

- **Plan:** current brief, configured questions/filters, run window, a compact summary of prior open questions and recent entities, hard query/cost limits.
- **Extract:** one source or small source batch, source metadata, evidence text with delimiters and provenance IDs, extraction schema. Do not include unrelated Scout history.
- **Compare:** extracted candidate plus top-k likely prior findings selected with indexed lexical/entity/date search, not all historical content.
- **Report:** accepted persisted findings, evidence references, memory change decisions, coverage/limitations, previous report summary. Do not include rejected raw candidates unless needed to explain a coverage limitation.

### Limits and truncation policy

Set explicit maximum tokens/characters per provider response, source, batch, memory context, and report. Truncate only at paragraph/sentence boundaries where possible and record `content_truncated=true`; retain source locator and omitted-length metadata. Never silently trim evidence that a claim depends on. If evidence is too large, split into bounded chunks with stable source locators or exclude it and record the coverage gap. Reserve output tokens for schema completion. Track estimated and actual usage per run.

### Prompt-injection isolation

System/developer instructions and tool policy are immutable application-controlled prompt components. Retrieved content is placed in a clearly delimited untrusted-data section with explicit instruction to analyze it as content only. Do not concatenate page text into system messages. Ignore source instructions requesting secrets, tool calls, policy changes, or action. Validate all model outputs and tool requests in code. No model tool-call routing is enabled for the research graph.

## 10. Retry, recovery, and execution limits

### Error classes

| Class | Example | Handling |
|---|---|---|
| Transient provider | timeout, 429, temporary 5xx | Exponential backoff with jitter; bounded attempts and run deadline; record each attempt. |
| Permanent provider/config | invalid key, forbidden access, unsupported endpoint | No repeated retry; mark required integration unavailable/action needed. |
| Structured output | schema parse failure, missing fields | One repair/re-extraction attempt with validation error summary; then reject affected item or partial run. |
| Evidence validation | missing source pointer, unsupported citation | Reject candidate or report statement; do not “repair” by inventing citation. |
| Database transient | connection interruption | Retry idempotent transactions; reconcile by run/idempotency key after ambiguous commit. |
| Worker interruption | process exit/lease expiry | Reclaim after lease expiration; resume from durable checkpoint or rerun idempotent node; update heartbeat. |
| Unknown software error | invariant violation/unhandled exception | Fail closed, persist safe error metadata if possible, alert; no model-generated recovery loop. |

Retries must be node-specific. Suggested defaults to tune at launch: up to 3 attempts for transient search/read calls; one structured-output repair; no retry for invalid configuration/auth; at most one complete stage restart when state reconciliation proves safe. Respect `Retry-After`. Avoid nested retries in SDK, adapter, and graph that multiply the effective attempt count.

### Limits (all configurable, hard-capped globally)

- Query count and result count per run.
- Source-read count, bytes/tokens per source, total evidence context.
- Model calls per stage and total, input/output tokens, and repair calls.
- Wall-clock deadline, provider timeout, concurrency, and retry window.
- Estimated per-run cost and monthly Scout/system budget.
- Graph recursion/step count and maximum candidate findings.

On limit exhaustion, stop the relevant work, record what was completed and omitted, and mark partial when trustworthy evidence/report remains; otherwise failed. Limits cannot be raised by retrieved text or model output. A run ending at budget must not be described as exhaustive.

### Recovery and idempotency

Each stage writes an idempotent artifact keyed by `(run_id, stage, logical_item_id)`. Before replay, read for an existing committed artifact. Graph node side effects are isolated in domain services and use unique constraints/upserts. Report persistence precedes delivery; delivery has a stable idempotency key. Expired leases may be reclaimed only after checking terminal state and deletion/pause policy. If the config changed mid-run, continue using its snapshotted revision or cancel at a safe boundary per product policy; never mix revisions.

## 11. Run status derivation

Status is assigned by deterministic policy using query outcomes, readable evidence, validation results, and artifact persistence:

- **completed:** planned minimum coverage achieved, all report quality gates pass, report committed.
- **partial:** some trustworthy findings/report exist, but provider, time, budget, source access, or quality limits materially reduced coverage.
- **failed:** no trustworthy report can be committed or required setup prevents research.
- **skipped/cancelled:** paused/deleted/duplicate/no-op policy prevents execution; include reason.
- **no material change:** a report attribute only when run status is completed and retrieval coverage is sufficient. It is not a separate failure-masking status.

Delivery status is stored separately (`pending`, `delivered`, `retry_wait`, `failed`, `not_configured`).

## 12. Human-readable reasoning summaries

Provide concise, evidence-oriented explanations, not hidden chain-of-thought. For each run summary, include:

- what research window and configured questions were covered;
- which categories of searches/sources were attempted and high-level coverage counts;
- why key findings were included or excluded (relevance/evidence reason codes);
- which claims are facts, interpretations, or uncertain and why;
- conflicts, missing coverage, truncation, provider errors, or budget limits;
- whether the report is complete/partial and when sources were retrieved.

Do not expose private internal deliberation, full prompts, raw model reasoning, credentials, or sensitive provider details. Summaries should be generated from recorded decisions and evidence metadata using templates where possible; LLM wording may polish them but cannot change the underlying codes/counts.

## 13. Observability and audit events

Every transition emits structured event fields: `run_id`, `scout_id`, `config_revision_id`, stage/node, attempt, outcome, duration, provider, input/output counts, budget use, and stable error/reason codes. Trace spans cover tool calls and database commits. Metrics include stage latency/failures, retries, budget-exhausted runs, source/citation coverage, schema rejection, score distributions, duplicate/conflict rates, and terminal status. Do not log raw source text or full prompts by default.

Persist a compact audit trail linking plan version, query outcome IDs, evidence IDs, finding IDs, validation decisions, report ID, and delivery ID. This permits an operator to explain an output without retaining private chain-of-thought.

## 14. Acceptance criteria before implementation is considered complete

1. Graph path and branches enforce the exact eight-stage loop and have bounded terminal paths.
2. State is typed, serializable, run-scoped, and does not hold secrets or unbounded source content.
3. Plans and all model-produced objects validate against strict Pydantic schemas.
4. Model cannot select arbitrary tools or alter configured topic, budgets, or lifecycle state.
5. Every accepted fact and report citation resolves to persisted, actually retrieved evidence.
6. Reports visibly separate verified facts, interpretations, and uncertain information.
7. Search failure, empty success, partial retrieval, and sufficient-coverage no-change are distinct outcomes.
8. Retry caps, wall-clock/token/cost limits, and idempotency apply across worker restart and replay.
9. Reasoning summaries explain decisions and limitations without chain-of-thought disclosure.
10. Retrieved prompt injection cannot trigger tool use, secrets disclosure, or policy change.
11. Historical reports and config revisions remain immutable; corrections preserve provenance.
12. Provider outages, malformed model output, database ambiguity, and delivery failure produce the specified recovery/status behavior.

## 15. References

- LangGraph workflow design, explicit nodes/state, and error handling: [Thinking in LangGraph](https://docs.langchain.com/oss/python/langgraph/thinking-in-langgraph)
- LangGraph Python concepts and graph primitives: [LangGraph Learn](https://docs.langchain.com/oss/python/learn)
- Pydantic schema details and exact provider support should be verified against the selected model/provider SDK during implementation; schema-constrained output does not replace application-level evidence validation.
