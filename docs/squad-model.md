# Squad model

> Status: Proposed · Version: 0.1

## Purpose

A squad is a versioned, reusable composition of role slots and collaboration policies. It is not a set of permanently bound model instances. The same squad can be executed by different providers, models, runtimes or human participants without changing its domain meaning.

## Conceptual model

```
Squad Definition
  ├── Member slots ── references ──> Role Definition
  ├── Workflow reference ─────────> Workflow Definition
  ├── Execution defaults
  └── Governance policy

Workflow Definition
  └── Stages ── assign work to ──> Squad member slots

Role Definition
  ├── Mission and scope
  ├── Inputs and output contract
  ├── Instructions and evaluation rubric
  └── Capability requirements

Execution binding (created per run)
  ├── Squad + role + workflow versions
  ├── Agent runtime / provider binding (optional)
  ├── Task context and budgets
  └── Authorization decisions
```

### Squad

A squad definition contains:
- stable ID, human-readable name, version and purpose;
- named member slots, each referencing a role definition and pinned role version;
- whether each slot is required, optional or conditionally activated;
- multiplicity (minimum and maximum number of participants in a slot);
- a workflow reference containing the workflow ID, exact version and bundle-relative path, plus squad-level execution defaults;
- governance requirements such as independent review and human decision ownership.

A squad definition describes the intended collaboration, not a deployment topology. A member slot may be fulfilled by an agent, a human, or an explicitly supported hybrid participant. The initial pilot should use agent participants and a human decision owner.

### Member slot

A member slot is a stable name used by workflows, for example `architecture_specialist`. It points to a role, not to a specific model. Multiple slots may reference the same role definition where repeated independent perspectives are intentionally required; the workflow must state whether those perspectives need isolation.

### Execution binding

At run creation, the orchestrator resolves the squad, role and workflow versions and records immutable references. Runtime-specific choices—provider, model, endpoint, prompt template, tool implementation, timeout and cost budget—belong in execution bindings or adapter configuration, not in the reusable role definition.

This separation prevents provider-specific fields from contaminating the domain model and allows the same squad definition to be tested with different runtimes.

## Independence and collaboration

- Independent reviewers must not receive other reviewers' conclusions before submitting their first-pass findings, unless the workflow explicitly defines a different review method.
- The critic receives the relevant source material and declared claims; it should not merely restate the synthesizer's output.
- The synthesizer receives all eligible findings, evidence references, limitations and dissent.
- The synthesizer cannot modify or delete source findings.
- A required reviewer that fails or is blocked prevents the workflow from silently claiming a complete review. The owner may explicitly waive the requirement, with an audit event and rationale.
- Agent count is not a voting system. No majority vote automatically determines a decision.

## Versioning

Squad, role and workflow definitions are independently versioned. A run pins exact versions and records any resolved runtime bindings. Updating a definition creates a new version; it must not retroactively alter an existing run.

The local `workflow_ref` is an object with `id`, `version` and `path`. Configuration validation resolves `path` only inside the configuration bundle and requires the resolved definition to match the declared ID and exact version. A participant slot's `min_participants` cannot exceed `max_participants`; this cross-field comparison is enforced by deterministic semantic validation because Draft 2020-12 JSON Schema cannot compare the two values.

## Initial technical design review squad

The reference squad contains:
1. Coordinator / Planner — decomposes the request and creates bounded assignments.
2. Architecture Specialist — assesses system fit, boundaries and architectural trade-offs.
3. Implementation Specialist — assesses implementation feasibility, testability and maintainability.
4. Risk Reviewer — assesses security, privacy, safety and operational failure modes.
5. Independent Critic — challenges assumptions, gaps and unsupported conclusions.
6. Synthesizer — builds a balanced review while retaining dissent and uncertainty.

The human decision owner is a task-level governance identity, not an autonomous squad agent. The coordinator cannot approve its own consequential actions or substitute for the decision owner.

## Not in scope yet

Dynamic agent spawning, self-modifying squads, agent-to-agent free-form chat, marketplace/discovery of agents, automatic model selection and multi-tenant deployment are not part of this first configuration contract.
