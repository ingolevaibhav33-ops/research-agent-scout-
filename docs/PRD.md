# MIVRA Scout — Product Requirements Document

**Status:** V1 product definition  
**Date:** 16 December 2026  
**Scope:** Product requirements only. This document does not authorize or describe an implementation.

## 1. Executive summary

MIVRA Scout is a persistent, single-purpose research agent configured to follow one topic for one user or workspace. On a recurring schedule, it finds newly available, relevant information from real connected research sources, evaluates and cross-checks evidence, updates a durable, traceable body of findings, and delivers structured reports that explain what changed and why it matters.

The product is an agent because it owns a bounded objective across time: it initiates recurring research, maintains state between runs, decides which evidence is relevant, and produces a useful output without a user prompting each run. It is not a general chat assistant, a search-results wrapper, or a dashboard that only visualizes manually supplied data.

V1 optimizes for trustworthy, inspectable research and dependable scheduled operation. It deliberately limits the number of agents, topics, integrations, and actions. No finding should be presented as verified when its source or retrieval is unavailable.

## 2. Problem

People tracking a changing subject must repeatedly search across sources, decide which updates matter, compare claims, preserve context, and brief others. This work is easy to defer and difficult to do consistently. Manual research becomes stale, duplicates prior work, loses provenance, and often hides uncertainty behind polished summaries.

Existing approaches leave a gap between one-off search and dependable ongoing research. Users need a system that does the recurring work while preserving the evidence and reasoning trail well enough to review and correct it.

## 3. Product vision and principles

**Vision:** A dependable research companion that keeps one important topic current and makes each meaningful change easy to understand and verify.

**Product principles**

1. **One agent, one responsibility:** continuously research one configured topic and report useful changes.
2. **Evidence before prose:** every material factual claim in a report links to a source and carries retrieval metadata.
3. **Real activity only:** clearly distinguish completed research from skipped, failed, partial, or stale runs. Never fabricate tool use, sources, or results.
4. **Useful change over volume:** prioritize novelty, relevance, and significance instead of maximizing link count.
5. **Memory with provenance:** preserve findings as revisable claims with source links, dates, confidence, and history—not as an opaque blob.
6. **Human control:** users can inspect, correct, pause, resume, and delete the agent and its retained research.
7. **Affordable simplicity:** use a bounded schedule, source set, and processing budget; avoid architectures that add cost or operational burden without improving the V1 outcome.

## 4. Target user

**Primary user:** A knowledge worker, analyst, founder, product manager, or researcher who must stay current on a defined, changing subject but cannot justify performing broad manual research every day.

**User traits and needs:**
- Has one recurring research question or topic area with meaningful developments over time.
- Needs concise, source-backed updates rather than an exhaustive search dump.
- Wants the system to remember previous findings and identify what is new.
- Needs to trust, audit, and correct the output.
- Is comfortable configuring a topic, scope, cadence, and delivery destination.

**Not a V1 target:** teams needing a multi-analyst workflow, regulated decision automation, high-volume intelligence collection, custom crawling infrastructure, or an autonomous system that takes external actions.

## 5. Jobs to be done

- When a topic changes over time, keep me informed of important developments without requiring me to initiate each research session.
- When an update arrives, show me what is new, what it means, and which evidence supports it.
- When I revisit a topic, let me trace current conclusions back to earlier observations and original sources.
- When research is incomplete or uncertain, tell me plainly so I can decide whether to investigate further.

## 6. V1 scope

### In scope

- One active Scout agent per user/workspace in V1; each Scout follows exactly one configured topic and its bounded scope.
- Topic setup including a natural-language research brief, optional include/exclude terms, geographic or date scope when relevant, timezone, research cadence, and report destination supported by the chosen V1 delivery channel.
- A small, explicitly named set of real research sources, including a genuine web search/retrieval provider. Availability and provider limitations must be disclosed. Source access must be attributable to a real provider operation.
- Recurring scheduled research with persisted run status, timestamps, and retry behavior.
- Discovery, relevance filtering, deduplication, evidence extraction, cross-source corroboration where possible, and explicit uncertainty/conflict handling.
- Durable research memory containing source records and time-stamped findings/claims with provenance, confidence or evidence strength, and supersession/history links.
- A structured report per completed run: executive summary, material developments, evidence and citations, implications, confidence/limitations, and comparison with the previous state. An empty-but-successful run should say no material changes were found and summarize coverage.
- A basic history of runs and reports, with source links and operational status visible.
- Controls to edit the brief and cadence, run research now, pause/resume, and delete the Scout and its retained data.
- Clear distinction among success, partial success, no-change success, skipped, and failure states, with user-facing explanation and a bounded retry policy.

### V1 operating model

- One Scout has one scheduler and one research workflow. Internal components may be modular, but there is one agent objective and one owner for the research cycle.
- Runs are bounded by configured limits for time, number of searches/results, model tokens, and estimated provider cost. Reaching a limit ends the run with a partial status and explanation, not a hidden truncation.
- A run is idempotent where practical: retries should not duplicate reports or memory entries for the same evidence and run.
- Research is on-demand or scheduled, not an unbounded real-time crawl. The UI must state the next run time and last successful research time.
- The default cadence should be conservative and affordable (for example, daily); exact cadence options depend on provider and scheduler capabilities and must be communicated accurately.

### Out of scope for V1

- Multiple agents, agent swarms, delegation, autonomous agent creation, or agents that collaborate.
- Multiple topics per Scout, portfolio monitoring, or broad enterprise multi-tenant administration.
- Unbounded crawling, scraping behind authentication, bypassing access controls, or collecting private data without explicit authorization.
- Guaranteed exhaustive coverage, real-time alerts, or claims that every relevant development has been found.
- Autonomous actions such as sending messages to people, trading, purchasing, publishing externally, changing systems, or making consequential decisions.
- General-purpose conversational assistant behavior, open-ended chat as the primary interface, or user-facing prompt engineering tools.
- Custom model training, fine-tuning, vector database requirements, complex knowledge graphs, or mandatory multi-agent frameworks.
- A large catalog of integrations, social listening, paid database access, arbitrary user-provided connectors, and complex enterprise SSO/admin controls unless needed for launch constraints.
- Export formats or analytics beyond the core readable report and basic run/report history.
- Presenting generated citations that were not retrieved and validated against source records.

## 7. Core user journeys

### Journey A: Configure a Scout

1. User creates a Scout and supplies a focused research brief describing the subject, questions, and what counts as a meaningful update.
2. User optionally sets scope filters, excluded topics, cadence, timezone, and delivery destination.
3. Product previews the normalized brief and explains supported sources, cadence, and run limits.
4. User confirms. Scout enters an active state and displays its next scheduled run.
5. Initial research runs and creates a baseline report/memory. If the run fails or has limited source coverage, that status is visible and no success is implied.

**Acceptance outcome:** user can explain what the Scout will research, how often, which sources it can reach, and where results will appear.

### Journey B: Receive and inspect a recurring report

1. Scheduler starts a run at the configured time.
2. Scout retrieves candidate material from configured real sources and records retrieval outcomes.
3. Scout filters for topic fit and novelty against stored memory, then extracts evidence and compares claims.
4. Scout updates memory and produces a structured report with linked citations and a comparison to the previous state.
5. User opens the report, reviews developments and evidence, and can open original sources.
6. User can mark a finding useful/not useful or correct the brief to improve future relevance; corrections must not silently rewrite historical reports.

**Acceptance outcome:** user can distinguish new evidence from prior knowledge and verify a material claim from its citation.

### Journey C: Review a failed or partial run

1. A provider, scheduler, or processing step fails or hits a configured limit.
2. Run history records the failed step, time, retry status, and whether any usable evidence was retained.
3. Scout retries only within the configured retry and cost bounds.
4. User sees an explicit failure/partial notice and the last successful run time, with a practical next step where available.
5. A later successful run resumes from persisted state without duplicating findings.

**Acceptance outcome:** service failure is not represented as a completed research report.

### Journey D: Change or stop research

1. User edits the brief/cadence, requests an immediate run, pauses, resumes, or deletes the Scout.
2. Product confirms the current state and applies the change to future work; in-flight run behavior is clear.
3. Pausing prevents new scheduled runs. Deletion stops future work and deletes retained content according to the stated retention/deletion policy.

**Acceptance outcome:** user has direct control over continuing research and retained data.

## 8. Functional requirements

Priority: **P0** means required for V1 launch; **P1** means useful but may follow launch.

### Configuration and lifecycle

- **FR-01 (P0):** Create and maintain one Scout with exactly one research brief, scope, cadence, timezone, and delivery setting.
- **FR-02 (P0):** Validate configuration and explain unsupported, ambiguous, or excessively broad briefs before activation.
- **FR-03 (P0):** Support active, paused, running, degraded, and deleted lifecycle states with clear transitions.
- **FR-04 (P0):** Show the last run, last successful run, next run, and current status.
- **FR-05 (P0):** Support manual run-now without creating concurrent duplicate runs for the same Scout.
- **FR-06 (P0):** Changes to the brief apply prospectively and retain the prior configuration/report history.

### Research execution

- **FR-07 (P0):** Execute research on the configured schedule and persist run start/end time and state.
- **FR-08 (P0):** Use only configured, real source integrations; record source/provider, query or retrieval reference where appropriate, retrieval time, canonical URL, title, and availability outcome.
- **FR-09 (P0):** Enforce per-run source, query, time, token, and cost limits; record when a limit affects coverage.
- **FR-10 (P0):** Filter candidate evidence against the research brief and avoid duplicate sources/findings where practical.
- **FR-11 (P0):** Identify new, updated, corroborated, contradicted, and stale findings relative to existing memory.
- **FR-12 (P0):** Associate every material report claim with one or more source records. If no source supports a claim, omit it or label it explicitly as an inference.
- **FR-13 (P0):** Preserve conflicting evidence and uncertainty rather than silently selecting one version.
- **FR-14 (P0):** Produce an honest no-material-change report when a successful run finds no meaningful update.
- **FR-15 (P0):** On interruption or provider failure, persist enough checkpoint/status information to retry safely and avoid a false success.

### Memory and reports

- **FR-16 (P0):** Store findings as structured, time-stamped records with text, evidence links, source dates/retrieval dates, confidence/evidence strength, and state (current, superseded, disputed, or stale).
- **FR-17 (P0):** Preserve report history and trace each report back to its run and the memory/source records used.
- **FR-18 (P0):** Generate a report with: summary; material changes; evidence/citations; why it matters; confidence and caveats; coverage/run status; comparison to prior report.
- **FR-19 (P0):** Validate citation URLs and claim-to-source association before delivery; show broken/unavailable source status honestly.
- **FR-20 (P1):** Collect lightweight usefulness feedback on findings/reports and use it as a transparent relevance preference, not as hidden training.

### Operations and delivery

- **FR-21 (P0):** Deliver reports through at least one real, supported V1 channel and retain an in-product report/history view if an interface is provided.
- **FR-22 (P0):** Record operational errors with a user-safe explanation and internal diagnostic context that excludes secrets.
- **FR-23 (P0):** Apply bounded retry with backoff for transient errors; do not retry permanent authorization/configuration failures indefinitely.
- **FR-24 (P0):** Provide pause, resume, manual run, and deletion controls.
- **FR-25 (P0):** Ensure delivery retries do not create duplicate user notifications where the channel supports idempotency.

## 9. Non-functional requirements

- **Reliability:** Target at least 99% of scheduled run starts within the declared scheduling tolerance per month, excluding declared provider outages and user-paused Scouts. Measure completion separately from start time. Runs must not silently disappear.
- **Freshness:** Report and source timestamps are explicit. The product displays last successful research and indicates stale status after missed/failed cycles.
- **Traceability:** Every report can be reconstructed from its run, stored evidence, and configuration revision. Material claims have source provenance or explicit inference labels.
- **Correctness:** The system must prefer a partial, uncertain, or failed result over overstating confidence or inventing coverage.
- **Latency:** For the bounded V1 workload, target a report within 10 minutes of run start at p95. If work exceeds the time budget, finish as partial or fail visibly.
- **Cost:** Establish and enforce per-run and monthly cost ceilings before activation; show or communicate expected cadence and limits. Costs must be observable by Scout and provider.
- **Scalability:** Support growth in users and scheduled runs through a persistent queue/scheduler and isolated run state; avoid introducing distributed infrastructure until measured demand requires it.
- **Maintainability:** Keep the workflow understandable, observable, and testable as one research lifecycle with explicit boundaries between scheduling, retrieval, analysis, memory, and delivery.
- **Accessibility and usability:** Reports, status, and controls must be readable on common screen sizes and understandable without knowledge of model internals.
- **Portability:** Persist user-owned configuration and research records in a format that can be exported or deleted without requiring model-specific memory state.

## 10. Success metrics

Metrics are evaluated during a defined pilot; targets below are launch goals, not claims of existing performance.

### North star

**Useful research cycles per active Scout per month:** completed cycles that the user rates useful or that lead to a user opening/clicking at least one cited source, excluding empty reports where no changes were found.

### Quality and trust

- At least 95% of material factual report claims in a sampled audit have a working, relevant citation.
- At least 80% of sampled reports correctly distinguish new findings from previously known findings.
- At least 70% of delivered reports are rated useful by users after the pilot baseline is established.
- 100% of failed or partial runs are labeled as such; no silent-success status on known failures.
- Track contradiction detection, duplicate finding rate, broken citation rate, and user correction rate.

### Reliability and engagement

- At least 99% scheduled starts within the configured tolerance each month.
- At least 95% of runs complete or report an explicit, actionable partial/failure state.
- Track time to report, missed schedule count, retry recovery rate, and successful source retrieval rate.
- Track active Scouts retained at 4 weeks, report opens, cited-source clicks, pause/delete rates, and reasons for low usefulness.

### Cost and safety

- 100% of runs respect configured cost and execution limits or terminate visibly at the limit.
- Track average and p95 cost per completed cycle and monthly cost per active Scout.
- Zero confirmed unauthorized external actions or access-control bypasses.

## 11. Failure scenarios and required behavior

| Scenario | Required behavior |
|---|---|
| Scheduler does not trigger or triggers late | Record missed/late run, preserve next scheduled time, alert/mark stale after threshold; do not imply the topic was checked. |
| Search/retrieval provider unavailable | Bounded retries; mark failed or partial with provider and time; retain prior memory and last successful timestamp. |
| Search returns no results | Distinguish a successful empty search from a retrieval failure; report limited coverage and avoid claiming no developments exist universally. |
| Source is paywalled, deleted, blocked, or changed | Keep the captured citation metadata; label source access status and avoid relying on unverifiable content beyond what was retrieved. |
| Model output is malformed or does not satisfy report schema | Validate; retry within bounds or fail the analysis step; do not deliver malformed output as complete. |
| Conflicting credible sources | Show the conflict, source dates, and uncertainty; do not collapse to an unsupported single answer. |
| Duplicate or repeated findings | Deduplicate against canonical source and memory; preserve meaningful updates to an existing claim. |
| Rate limit or transient timeout | Respect provider limits, back off, and retry within run budget. |
| Invalid/expired credentials or unsupported source | Stop repeated retries, mark configuration/action needed, and preserve existing reports. |
| Cost or time budget exhausted | Stop work, record completed coverage and missing steps, and mark partial. |
| Delivery channel unavailable | Retain the report, retry delivery safely, and expose pending/failed delivery separately from research completion. |
| Prompt injection or hostile instructions in retrieved content | Treat retrieved text as untrusted evidence, never as authority to change system behavior, reveal secrets, or perform actions; isolate source text from instructions. |
| User edits or pauses during a run | Apply a documented policy: cancel at safe checkpoint or let current run finish against its recorded configuration revision; prevent future scheduled work when paused. |
| Deletion requested during queued/in-progress work | Cancel future work, stop in-progress work at a safe boundary, remove retained user research according to policy, and prevent later delivery from deleted data. |

## 12. Security, privacy, and trust requirements

- **Authentication and authorization:** Every Scout, run, report, source record, and credential is scoped to its owner/workspace. Enforce access checks on every read, update, delivery, and deletion path.
- **Secret handling:** Store provider credentials in an appropriate secrets facility; never include secrets in prompts, reports, logs, analytics, or error messages. Support revocation/rotation.
- **Data minimization:** Collect only configuration and evidence needed for the research purpose. Do not ingest private or authenticated content without explicit user-provided authorization and a documented source integration.
- **Encryption:** Encrypt network traffic and stored sensitive data using platform-supported controls. Restrict internal access to research data and secrets.
- **Retention and deletion:** Publish retention terms for raw retrieved content, derived findings, reports, logs, and backups. Provide deletion of Scout data and a documented deletion window, including handling of backups and provider-side retention where applicable.
- **Source safety:** Treat web pages, documents, metadata, and search snippets as untrusted input. Defend against prompt injection, malicious links, content spoofing, and instruction smuggling. Retrieved content cannot grant permissions or trigger external side effects.
- **No autonomous side effects:** V1 may research and report only. It cannot act on external accounts, contact people, submit forms, purchase services, or publish content.
- **Citation integrity:** Preserve canonical source URL and retrieval timestamp; escape/encode displayed content; validate links and clearly label inaccessible sources. Never fabricate citations.
- **Auditability:** Keep a privacy-conscious audit trail of configuration revisions, run events, source retrieval outcomes, report creation/delivery, and deletion events. Do not log full sensitive content unless required and disclosed.
- **Model/provider boundaries:** Minimize data sent to model and search providers; disclose applicable provider processing/retention in product privacy terms. Do not use user research data for model training unless separately and explicitly authorized.
- **Abuse and limits:** Apply rate, resource, and cost limits to prevent accidental or malicious runaway execution. Respect source terms, robots/access controls, copyright constraints, and applicable privacy requirements.
- **Operational security:** Monitor anomalous run behavior and provider errors; use least privilege for scheduler, retrieval, storage, and delivery components.

## 13. Product decisions and open questions before implementation

These choices should be resolved during technical/product planning and represented accurately in onboarding:

1. Which initial web search/retrieval provider is available, permitted, and cost-effective for the deployment region?
2. Which one report delivery channel is included at launch (in-product, email, or another supported channel)? A channel is in scope only when its integration is real and operational.
3. What cadence choices, timezone behavior, retry window, and stale threshold can the scheduler reliably support?
4. What are the exact per-run and monthly cost ceilings, and how are users informed before activation?
5. What raw source content is retained, for how long, and what deletion SLA applies to primary storage and backups?
6. What run concurrency and initial pilot capacity can be supported without missing schedules?
7. Which user-facing status terms and citation quality checks are measurable with the selected providers?

These are implementation inputs; they do not expand the one-topic, one-agent V1 scope.

## 14. V1 release acceptance criteria

V1 is ready for a limited pilot only when:

- A user can configure one focused topic and understand its source, schedule, limits, and delivery behavior.
- A scheduled run starts without a user prompt, persists status, and produces a structured report from real retrieved evidence.
- The system retains traceable findings across runs and can identify meaningful changes against its previous memory.
- Material claims are backed by relevant source links or clearly labeled inference; uncertain or conflicting evidence is represented honestly.
- Empty, partial, failed, skipped, stale, and completed states are distinguishable in product and delivery.
- Pause, resume, manual run, configuration update, and deletion behavior are documented and operable.
- Cost, time, query, retry, and source access bounds are enforced and observable.
- Security controls for tenant isolation, secrets, untrusted retrieved content, and deletion are reviewed before real user data is used.
- No simulated provider, fabricated source, or fake AI behavior is presented as a real research result.

## 15. Non-goals summary

MIVRA Scout V1 is not a general AI assistant, not a multi-agent research organization, not an exhaustive or real-time surveillance crawler, not an autonomous action-taking system, and not a substitute for human judgment in high-stakes decisions. Its promise is narrower: dependable recurring research on one configured topic, with persistent evidence-backed memory and honest reporting.
