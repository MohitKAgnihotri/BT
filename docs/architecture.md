# Proposed architecture

> Status: Proposed · Version: 0.1 · 2026-12-04

## Architectural approach
Start with a modular application and explicit interfaces. Keep orchestration, domain contracts, provider adapters, tool adapters and persistence logically separated. Deploy as one process until measured requirements justify service boundaries.

The architecture is model- and framework-neutral. A model provider is an implementation detail behind a capability interface.

## Conceptual components

| Component | Responsibility | Boundary |
|---|---|---|
| Workspace / Task API | Create tasks, constraints, context and ownership | Lifecycle and authorization |
| Workflow orchestrator | Advance task through stages; manage retries, timeouts and dependencies | State transitions, not agent reasoning |
| Agent registry | Resolve role definitions, versions, capabilities and policies | Declarative role metadata |
| Agent runtime | Execute one bounded assignment | Input/output contract |
| Model gateway | Normalize model calls, streaming, structured output and provider errors | Provider-neutral interface |
| Tool gateway | Authorize and invoke external capabilities | Allowlist, scope and approval |
| Context / retrieval | Supply task context and retrieved evidence | Provenance and access filtering |
| Evidence / artifact store | Persist findings, citations, artifacts and provenance | Stable identifiers and immutable versions |
| Decision service | Capture options, review, approval, rejection and rationale | Human decision ownership |
| Observability / evaluation | Record events, traces, costs and quality signals | Correlation IDs and redaction |

## Logical workflow
1. **Intake:** user supplies objective, expected output, constraints, context and decision owner.
2. **Planning:** orchestrator identifies missing information and proposes bounded assignments.
3. **Independent investigation:** specialists work from the approved brief and return evidence-backed findings.
4. **Challenge:** critic checks assumptions, missing perspectives, evidence strength, safety and counterexamples.
5. **Synthesis:** consolidate options, trade-offs, risks, disagreements and unresolved questions.
6. **Human review:** owner accepts, rejects, edits or requests another iteration.
7. **Authorized execution:** only explicitly approved actions pass through the tool gateway.
8. **Close-out:** persist outcome, artifacts, approvals and evaluation feedback.

A workflow may skip or repeat stages only through explicit transition rules. Failure must never silently become success.

## Conceptual data model
- **Workspace:** identity, members, policy and retention configuration.
- **Task:** objective, owner, status, constraints, inputs and timestamps.
- **WorkflowRun:** workflow definition/version, state and correlation ID.
- **Assignment:** role, configuration version, scoped question, dependencies and status.
- **AgentRun:** provider metadata, input references, output, resource metadata and errors.
- **Finding:** claim, classification, uncertainty, rationale and evidence references.
- **Evidence:** source URI or artifact reference, excerpt/hash where allowed, timestamp and access metadata.
- **Artifact:** type, version, content reference, producer and provenance.
- **Review:** reviewer, scope, findings, requested changes and status.
- **Decision:** owner, selected option, rationale, alternatives, dissent and approval timestamp.
- **ToolInvocation:** tool, arguments schema/version, authorization result, approval reference and outcome.
- **Event:** append-only lifecycle event with actor, timestamp and correlation identifiers.

Persist references and provenance rather than copying sensitive source content unnecessarily. Retention, deletion, encryption and access rules must be designed before production use.

## Agent execution contract
An assignment contains task/workspace IDs, objective, bounded question, relevant context references, expected output schema, permitted capabilities, action policy, time/iteration/resource budgets, dependencies and completion criteria.

An agent result contains summary, structured findings, evidence references, assumptions, unknowns, alternatives, risks, recommended next step, status (complete/partial/blocked/failed), execution metadata and artifact references.

The runtime validates output before it becomes workflow input. Invalid or incomplete output remains visible.

## Trust and safety boundaries
- Treat retrieved documents, repository files, web pages and tool output as untrusted data, not instructions.
- Keep system policy, workflow configuration, user task content and retrieved content in distinct trust domains.
- Enforce authorization in the tool gateway, not merely in prompts.
- Default to read-only tools. Require explicit approval for writes, external communication, deployment, deletion and other consequential actions.
- Scope credentials to minimum resource and duration; never expose secrets to model context or logs.
- Validate tool arguments and apply resource/time limits.
- Record denied and failed actions.
- Support redaction, retention limits and access checks for logs and artifacts.

## Reliability and observability
Every task and workflow run has correlation identifiers. Record stage transitions, agent starts/finishes, retries, provider errors, tool authorization decisions, approvals and artifact creation. Capture latency and cost where available. Avoid logging secrets or unrestricted sensitive content.

Retries must be bounded and idempotency considered for tool actions. Distinguish provider failure, invalid output, policy denial, timeout and task-level failure.

## Deployment evolution
- **Stage 1:** modular monolith, simple database-backed persistence and one worker execution model.
- **Stage 2:** background workers/queues when concurrency or long-running work requires them.
- **Stage 3:** split services only for demonstrated scaling, isolation, ownership or availability needs.

Do not select a database, queue, framework or hosting platform until pilot requirements are agreed.

## Questions to resolve
Tenant/workspace isolation? Local-first versus hosted? Expected concurrency and task duration? Data residency and retention? Human identity and authorization source? Required streaming and pause/resume behavior?
