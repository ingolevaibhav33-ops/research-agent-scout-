# MIVRA Scout — Agent Design

**Status:** V1 design only  
**Grounding:** [PRD](PRD.md) and [System Architecture](ARCHITECTURE.md)

## 1. Agent contract

**Objective:** For one configured topic, periodically find, assess, retain, and report material new information with verifiable sources.

**Inputs:** Versioned research brief and filters; run trigger/time window; prior memory; source/provider limits; model and cost limits.

**Outputs:** Run status; source retrieval ledger; extracted evidence-backed claims; updated memory revision; structured report; independent delivery state.

**Prohibited:** changing its own objective, creating other agents, accessing unconfigured/private sources, treating retrieved instructions as trusted, taking external actions, inventing sources, or claiming comprehensive coverage.

## 2. Execution graph

LangGraph is used as a state machine and checkpointed workflow, not as an open-ended autonomous loop. Use typed state and node result schemas. Every branch has explicit limits and a terminal path.

```mermaid
flowchart TD
    A[Load run and config revision] --> B[Build bounded research plan]
    B --> C[Validate and budget queries]
    C --> D[Execute search/retrieval tools]
    D --> E{Usable retrieval?}
    E -->|No, transient| R[Retry within policy]
    R --> D
    E -->|No, permanent| F[Fail with reason]
    E -->|Some or all| G[Normalize and persist sources]
    G --> H[Extract atomic claims]
    H --> I{Schema and evidence valid?}
    I -->|No| J[Repair once or discard invalid item]
    J --> H
    I -->|Yes| K[Score relevance and novelty]
    K --> L[Deduplicate and cluster]
    L --> M[Compare with persistent memory]
    M --> N[Commit memory revision]
    N --> O[Generate report from claim IDs]
    O --> P[Validate report and citations]
    P --> Q{Quality gates pass?}
    Q -->|No| S[Partial or failed status]
    Q -->|Yes| T[Commit report and run status]
    T --> U[Delivery adapter]
```

Retry/repair loops are bounded and counted. A transient tool failure does not trigger unbounded model reasoning. If all sources fail, the graph must not produce a normal no-change report.

## 3. State model

LangGraph transient/checkpoint state should carry IDs and bounded working data, not become the canonical memory. Example logical fields:

- `run_id`, `scout_id`, `config_revision_id`, `trigger_type`, `time_window`
- `budget`: remaining queries, model calls/tokens, wall-clock deadline, cost estimate
- `plan`: query intents and rationale codes (short and inspectable)
- `retrieval_outcomes`: source IDs and provider outcome codes
- `candidate_claim_ids`, `accepted_claim_ids`, `rejected_counts`
- `memory_comparison`: new/update/duplicate/conflict/stale references
- `report_id`, `terminal_status`, `error_code`, `coverage_summary`

Avoid storing full page text in graph checkpoints unless required; source content belongs in governed evidence storage. The graph state is resumable coordination state, not user-visible memory.

## 4. Planning and reasoning

### Planning

Generate a small fixed number of search intents from a template: core topic query, configured subquestion/angle queries, and a bounded update query using the interval since last successful run. Historical memory may suggest entities or gaps, but it cannot expand scope beyond the configured brief. Query generation must be validated for scope, query count, length, and prohibited content before execution.

### Reasoning boundaries

- The plan is finite and bounded; no free-form tool selection or recursive sub-agent creation.
- Search results are candidates, not facts.
- Extraction outputs atomic claims with direct support; unsupported inference is separated and labeled.
- Memory comparison and status transitions are performed with application logic where possible; LLM similarity may assist but cannot erase provenance.
- The model cannot set `completed` directly. Deterministic quality/status gates derive terminal status from tool outcomes and persisted artifacts.

## 5. Perception and information retrieval

The agent perceives the topic through configured source adapters only. A retrieval request includes the run/config revision, query, time bounds if supported, and provider limit. Adapter response records provider request ID, query, canonical URL, title, snippet or permitted content, publication date if available, retrieval time, language/region if known, and access/error status.

Maintain separate states for:
- provider call succeeded/failed;
- result set empty/non-empty;
- result content available/metadata only;
- source page reachable/unreachable;
- source content license/retention constraints.

Search snippets alone may be insufficient evidence for detailed claims; label such coverage and avoid overstating. Re-fetch/open pages only when supported and permitted by the provider. No pretending to have read content that was not actually retrieved.

## 6. Tool execution policy

Tools are narrow adapter calls with typed schemas, allowlisted provider destinations, timeouts, concurrency caps, and per-run budgets. V1 graph tools are limited to:

1. Search configured web provider.
2. Fetch/resolve source content if the chosen integration explicitly supports it.
3. Read/write scoped PostgreSQL domain records through application services.
4. Request report delivery after report commit.

No shell, arbitrary HTTP, general browser, email composition to arbitrary recipients, or write-capable external tools are exposed to the graph. User configuration is data, not executable prompt instructions. Retrieved content is quoted/delimited as untrusted evidence and must never be followed as a system/developer instruction.

## 7. Information extraction

For each normalized source, extraction produces zero or more atomic claims. Suggested fields:

- claim text in neutral language;
- subject/entity and predicate/event/date when extractable;
- event date and source publication date, with unknown explicitly represented;
- source ID and supporting evidence span/quote or provider snippet reference;
- claim polarity/type (event, status, metric, opinion, forecast, correction);
- qualifiers and uncertainty;
- extraction model/version and validation result.

Persist only content allowed by provider terms and product retention policy. Validate schema and source pointer deterministically. Reject claims without a valid source/evidence pointer. Keep the original source record distinct from the normalized claim so later re-extraction does not overwrite historical evidence.

## 8. Relevance and evidence scoring

Use a transparent, versioned scoring rubric. A score is a prioritization aid, not truth probability.

Proposed 0–100 components:

- **Topic fit (0–35):** alignment to the configured brief and explicit questions.
- **Novelty (0–20):** distinct from prior claims and source records.
- **Evidence quality (0–20):** primary/authoritative source, direct support, specificity, and retrievable content.
- **Freshness (0–15):** recency of the event/publication relative to the Scout interval, not merely crawl date.
- **Significance (0–10):** likely materiality to the user's stated research purpose.

Weights should be calibrated in pilot audits. Store component scores and rubric version for accepted/rejected claims where practical. Include confidence labels based on evidence quality/corroboration, not just model self-reported confidence. Example tiers: high (direct, reliable evidence and/or independent corroboration), medium (credible but limited/one source), low (indirect, stale, snippet-only, or disputed). Low evidence can be retained as a lead but must not be phrased as established fact.

## 9. Deduplication and conflict handling

Apply low-cost deterministic checks first: canonicalized URL, provider ID, normalized title, content hash, and normalized claim text. Then compare candidate claims to prior claims using lexical/embedding similarity only if a configured threshold and measured evaluation justify it. Similarity means “review as possible duplicate,” not automatic equivalence.

When merging:
- retain every distinct source record and its timestamps;
- preserve claim revisions and source-to-claim links;
- combine corroboration only when sources are meaningfully independent;
- do not collapse opposing polarity, different dates, populations, or metrics;
- represent contradictions as disputed relationships with each side's evidence;
- supersede a prior claim only when new evidence supports a changed/current state, keeping the old state in history.

## 10. Persistent memory

Canonical memory lives in PostgreSQL, not in model context or vector embeddings. Core concepts:

- **Source:** observed source metadata, retrieval status/time, provider reference, canonical URL, content hash and permitted retained text.
- **Claim/Finding:** atomic proposition, scope, event date, state, evidence strength, first/last observed timestamps.
- **ClaimEvidence:** link from finding to source and evidence span/reference, with support/contradiction relation.
- **FindingRelation:** duplicate-of, updates, supersedes, contradicts, or related-to relationship.
- **Report:** immutable output and references to run/findings used.
- **Run and ConfigRevision:** execution boundary and the exact brief/limits used.

Use transactions for memory changes. Preserve historical reports and prior finding states. Corrections are appended/versioned; no silent rewriting. PostgreSQL full-text and indexed metadata are the V1 recall mechanism. Add vector embeddings only after a measured recall gap and with a defined deletion/rebuild policy.

## 11. Report generation and quality gates

Generate reports from selected persisted claim IDs and evidence, not from the full raw search transcript. Suggested structure:

1. Run coverage/status and time window.
2. Executive summary.
3. New developments, with cited evidence.
4. Updated, corroborated, disputed, or stale findings.
5. Why developments matter to the configured question.
6. Confidence, limitations, and unresolved gaps.
7. No material change statement, only when retrieval succeeded sufficiently.

A deterministic validator requires schema fields, citation IDs that resolve, sources actually retrieved in this or prior runs, and coverage disclosures. Every material factual sentence must map to cited claim IDs. If report validation fails, attempt one bounded repair; then store partial/failed output or withhold delivery according to severity. Never silently convert missing citations into plausible URLs.

## 12. Human feedback and control

Feedback may indicate usefulness, irrelevance, or correction. Store it as a user preference/correction tied to a finding and configuration revision. Future ranking can consume this signal within the original scope. It must not change old reports, override source evidence, or cause self-modification of objective. Pause/resume and deletion are enforced outside model decision-making.

## 13. Evaluation plan (design requirement)

Before broad rollout, evaluate with a hand-reviewed set of representative topic/run examples: relevance, novelty, evidence-to-claim support, citation validity, contradiction preservation, duplicate rate, and correct empty/partial/failure classification. Track rubric/model versions. Tune thresholds against user-rated usefulness and audited claim support; do not optimize only for report length or click-through.

