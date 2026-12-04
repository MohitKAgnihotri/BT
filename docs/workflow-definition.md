# Workflow definition model

> Status: Proposed · Version: 0.1

## Purpose

A workflow defines the order and conditions under which squad members receive work. It is a declarative execution graph, not an agent conversation transcript or provider-specific chain.

## Stage model

A stage has:
- stable ID and human-readable name;
- one or more target squad member slots; the reserved `decision-owner` target represents the task's human decision owner and is not a squad agent slot;
- a stage type: planning, investigation, critique, synthesis, human review or validation;
- input references and required upstream outputs;
- dependency conditions;
- execution mode: sequential, parallel or fan-out/fan-in;
- completion criteria and output contract;
- timeout/retry budget and failure policy;
- optional human checkpoint.

## Initial reference flow

1. **Intake and planning:** coordinator validates objective and constraints, identifies missing information and proposes assignments.
2. **Independent investigation:** architecture, implementation and risk reviewers work in parallel from the same approved source snapshot.
3. **Independent critique:** critic evaluates the source material and initial findings. It receives independent outputs only if the workflow explicitly allows that after first-pass submissions.
4. **Synthesis:** synthesizer produces options, evidence map, trade-offs, unresolved disagreement and recommendation.
5. **Human review:** decision owner accepts, rejects, defers or requests another iteration.
6. **Close-out:** persist decision, rationale, artifacts and run summary.

## Dependency semantics

- A stage starts only when all required dependencies satisfy their declared condition.
- A dependency can require success, a specific output type, a minimum number of completed members or an explicit human waiver.
- A blocked or failed required stage does not silently become successful.
- Optional stage failure is visible in the run record and may be tolerated only where the workflow declares that policy.
- Parallel work uses a stable input snapshot; updates to source context require a new iteration or explicit rebase event.

## Failure and retry

Retries are bounded, preserve prior attempts and must not duplicate side effects. The initial review workflow is read-only, so retrying analysis is safe within configured budgets. If future workflows add side effects, idempotency and approval are enforced by the tool gateway, not by workflow instructions alone.

## Human checkpoints

A human checkpoint is an explicit workflow stage with:
- required decision-owner identity or authorized delegate;
- the exact artifact/version being reviewed;
- allowed outcomes and required rationale;
- optional expiry/escalation behavior;
- an append-only decision event.

No response is not approval. A checkpoint may pause indefinitely or expire according to policy, but must never infer consent.

## Workflow invariants

1. Workflow definitions are immutable once a run starts; edits create a new version.
2. Every run records the resolved squad, role and workflow versions.
3. Inputs and upstream outputs are explicit references.
4. Parallel first-pass reviews remain independent until their outputs are committed.
5. Synthesis must retain conflicting findings and their provenance.
6. Human approval is a separate event from agent completion.
7. A run cannot report success when a required stage is failed, blocked or waived without an explicit, auditable waiver.
8. Runtime enforces authorization independently of the workflow graph.

## Open questions for a later ADR

- Whether workflows need loops/conditional branches in the first runtime.
- How human review is represented when the decision owner is temporarily unavailable.
- Whether workflow definitions are authored only as files initially or also through an API/UI.
- Which evaluation gates are hard blockers versus advisory signals.
