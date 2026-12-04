# Milestone 3 — Squad, role and workflow model

> Status: Proposed · Owner: BT maintainers · Baseline: 0.1 · Tracking: [GitHub issue #3](https://github.com/MohitKAgnihotri/BT/issues/3)

Work items: [docs/work-items.md](work-items.md)

## Objective

Define a provider- and runtime-neutral configuration model that can describe reusable squads, role responsibilities and collaboration workflows. Validate the model with one technical design review example before selecting or implementing an agent framework.

## Scope

### In scope
- Squad definition and member slots.
- Role definition, output expectations and evaluation criteria.
- Workflow stages, dependencies, parallelism and human checkpoints.
- JSON Schema contracts and a complete reference example.
- Validation rules not expressible in JSON Schema.
- GitHub work items that sequence the follow-up design and implementation.

### Out of scope
- Selecting an LLM provider, model, agent framework or database.
- Runtime implementation, API server, UI and deployment.
- Autonomous agent discovery or dynamic self-modification.
- General-purpose free-form agent chat.
- Production security certification.

## Design decisions for this milestone

1. A role is a reusable responsibility contract, not a model or prompt.
2. A squad is a versioned composition of named role slots.
3. A workflow is a declarative graph of stages and dependencies.
4. Runtime/provider selection is bound per execution, outside the reusable domain definitions.
5. The decision owner is a human governance identity, not another voting agent.
6. First-pass reviewers operate independently; synthesis preserves dissent.
7. The initial reference workflow is read-only and uses bounded retries.

## Work breakdown

| ID | Work item | Deliverable | Acceptance criteria |
|---|---|---|---|
| M3-01 | Confirm conceptual boundaries | Squad/role/workflow model docs | Definitions, ownership and versioning are unambiguous |
| M3-02 | Define role contract | Role schema and reference role catalogue | Inputs, outputs, scope, exclusions, capabilities and evaluation represented |
| M3-03 | Define squad contract | Squad schema and member-slot model | Role references/version pins, cardinality and governance represented |
| M3-04 | Define workflow contract | Workflow schema and dependency model | Stage types, dependencies, execution mode, gates and failure policy represented |
| M3-05 | Build reference configuration | Technical design review example | Every stage targets a valid member slot and every role reference resolves |
| M3-06 | Add semantic validation rules | Validation specification and tests plan | Cross-reference, cycle, independence and governance rules documented |
| M3-07 | Review and baseline | PR review and accepted ADRs if needed | Open questions recorded; no provider/framework commitment slipped in |

## Proposed sequencing

- **Phase A — Model:** M3-01, then M3-02 to M3-04.
- **Phase B — Demonstrate:** M3-05 using the complete reference configuration.
- **Phase C — Validate:** M3-06 with positive and negative examples.
- **Phase D — Review:** M3-07; revise based on design feedback and accept the baseline.

## Definition of done

- Concepts and relationships are documented.
- All three schemas parse and validate their example documents.
- Cross-document references and workflow dependencies are internally consistent.
- Required/optional roles and human decision ownership are explicit.
- Parallel review isolation and synthesis preservation are specified.
- At least one invalid configuration is rejected by semantic validation rules.
- No provider, model, orchestration framework, persistence or UI is selected prematurely.
- Work items are tracked in GitHub and linked from this plan.

## Risks to watch

- Overfitting the domain to a single technical-review use case.
- Conflating agent role, agent instance and model deployment.
- Treating JSON Schema as a complete authorization or semantic validator.
- Making workflows too expressive before a first vertical slice exists.
- Treating multiple agents as independent when they share the same context or derived answer.
