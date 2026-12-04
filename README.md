# BT — AI Engineering Decision Platform

> **Status:** Early design proposal · **Version:** 0.4 · **Last updated:** 2026-12-04

BT is a model-agnostic, extensible platform proposal in which configurable AI agents help engineering teams investigate problems, develop options, challenge assumptions and produce traceable decisions—with people retaining authority.

The repository is the source of truth for the evolving design. It starts with domain concepts and contracts rather than committing prematurely to a framework, model provider, database or UI.

## Why this exists

Engineering decisions often require several kinds of expertise, evidence from different systems, explicit trade-offs and review by accountable people. BT explores a structured way to compose specialist roles around a shared task, evidence base and human-owned decision record.

## Design principles

1. **Human authority:** agents advise and execute only within explicitly granted permissions.
2. **Model/provider neutrality:** models are replaceable capabilities, not the architecture.
3. **Explicit contracts:** roles, inputs, outputs, tools and limits are declared.
4. **Evidence before confidence:** material claims link to sources or reproducible work.
5. **Constructive disagreement:** synthesis preserves conflicting analyses and dissent.
6. **Traceability:** configuration versions, evidence, contributions, reviews and decisions are retained.
7. **Least privilege:** tools receive only the access required for a task.
8. **Incremental adoption:** validate useful workflows before expanding infrastructure.

## Current design

- A task/workspace is the unit of collaboration.
- Core domain records define tasks, assignments, findings, evidence, artifacts, decisions and workflow events.
- A **role** is a reusable responsibility contract, not a model or runtime.
- A **squad** is a versioned composition of named role slots.
- A **workflow** is a declarative graph of stages, dependencies and human checkpoints.
- Runtime/provider selection is bound per execution, not embedded in reusable definitions.
- A human decision owner—not an agent vote—owns consequential outcomes.

## Documentation

### Foundation
- [Vision and scope](docs/vision.md)
- [Architecture and component boundaries](docs/architecture.md)
- [Agent framework](docs/agent-framework.md)
- [Core domain contracts](docs/contracts.md)
- [Task workflow state machine](docs/workflow-state-machine.md)
- [Lifecycle semantics](docs/lifecycle-semantics.md)
- [Execution record validator](scripts/validate_execution_contracts.py)
- [Canonical execution domain model (M4-01)](docs/execution-domain-model.md)
- [Execution and context model](docs/execution-and-context-model.md)
- [Security and data governance](docs/security-and-data-governance.md)
- [Evaluation and reproducibility](docs/evaluation-model.md)
- [Design review report](docs/design-review-report.md)
- [Review rule catalogue](docs/review-rule-catalogue.md)
- [Model/provider neutrality ADR](docs/decisions/0001-model-and-provider-neutrality.md)

### Milestone 3 — Squad, role and workflow model
- [Squad model](docs/squad-model.md)
- [Role model](docs/role-model.md)
- [Workflow definition model](docs/workflow-definition.md)
- [Configuration semantic validation](docs/configuration-validation.md)
- [Milestone 3 plan](docs/milestone-3-plan.md)
- [Work-item index](docs/work-items.md)

### Milestone 4 — Agent execution and interaction model
- [Milestone 4 plan](docs/milestone-4-plan.md)
- [Milestone 4 tracking issue](https://github.com/MohitKAgnihotri/BT/issues/14)
- [Invocation schema (v1 compatibility)](schemas/invocation-v1.schema.json)
- [Execution record contracts (v2)](schemas/execution-records-v2.schema.json)
- [Execution lifecycle contract](docs/lifecycle-semantics.md)
- [Message envelope schema](schemas/message-v1.schema.json)
- [Tool request schema](schemas/tool-request-v1.schema.json)
- [Context snapshot schema](schemas/context-snapshot-v1.schema.json)

### Collaboration and feedback
- [Collaboration and feedback requirements](docs/collaboration-feedback-requirements.md)
- [Collaboration and feedback architecture](docs/collaboration-feedback-design.md)
- [Collaboration authority and visibility decisions](docs/collaboration-feedback-authority-visibility.md)
- [Collaboration record schema](schemas/collaboration-v1.schema.json)
- [Collaboration semantic validator](scripts/validate_collaboration_contracts.py)
- [Adversarial contract review](docs/collaboration-contract-review.md)

- [CFM-03 visibility and authorization integration tests](docs/cfm-03-visibility-authorization-tests.md)
- [Reference security-boundary adapters](scripts/security_boundary.py)
- [Security-boundary integration tests](tests/test_security_boundary_integration.py)

### Schemas and examples
- [Core contracts](schemas/core-v1.schema.json)
- [Role definition](schemas/role-v1.schema.json)
- [Role catalogue](schemas/role-catalog-v1.schema.json)
- [Squad definition](schemas/squad-v1.schema.json)
- [Workflow definition](schemas/workflow-v1.schema.json)
- [Technical design review configuration](examples/technical-design-review/)

These documents and schemas are proposed design baselines, not yet production compatibility promises.

## Non-goals for the first iteration

- Building an autonomous agent that acts without review.
- Locking BT to Gemini, OpenAI, Anthropic or another single provider.
- Selecting an orchestration framework before validating the domain model.
- Replacing issue trackers, source control or engineering judgement.
- Treating a majority vote among agents as a decision.
- Starting with a distributed microservice architecture before validating a real workflow.

## Validate the reference configuration

Install development dependencies and run the deterministic schema/semantic checks:

```bash
python -m pip install -r requirements-dev.txt
python scripts/validate_config.py
python -m unittest discover -s tests -v
```

CI runs these checks for pull requests and pushes to `main`.

## How to contribute

1. Read the proposal and identify assumptions that need validation.
2. Open an issue for a requirement, concern or alternative.
3. Use an ADR when a decision changes a foundational constraint or interface.
4. Keep proposals explicit about evidence, trade-offs and consequences.
5. Prefer small reviewable pull requests.

Design status vocabulary: **Proposed**, **Accepted**, **Superseded** and **Rejected**. A proposal becomes accepted only after explicit human review.

## Repository structure

```
.
├── README.md
├── bt_runtime/
│   └── security/
│       ├── ports.py
│       └── services.py
├── docs/
│   ├── vision.md
│   ├── architecture.md
│   ├── agent-framework.md
│   ├── contracts.md
│   ├── workflow-state-machine.md
│   ├── lifecycle-semantics.md
│   ├── execution-and-context-model.md
│   ├── security-and-data-governance.md
│   ├── evaluation-model.md
│   ├── review-rule-catalogue.md
│   ├── design-review-report.md
│   ├── squad-model.md
│   ├── role-model.md
│   ├── workflow-definition.md
│   ├── configuration-validation.md
│   ├── milestone-3-plan.md
│   ├── milestone-4-plan.md
│   ├── work-items.md
│   └── decisions/
├── schemas/
│   ├── core-v1.schema.json
│   ├── execution-records-v2.schema.json
│   ├── role-v1.schema.json
│   ├── role-catalog-v1.schema.json
│   ├── squad-v1.schema.json
│   ├── workflow-v1.schema.json
│   ├── invocation-v1.schema.json
│   ├── message-v1.schema.json
│   ├── tool-request-v1.schema.json
│   └── context-snapshot-v1.schema.json
├── scripts/
│   ├── validate_config.py
│   └── validate_execution_contracts.py
├── tests/
│   ├── test_validate_config.py
│   └── test_execution_contracts.py
└── examples/
    └── technical-design-review/
        ├── roles.json
        ├── squad.json
        └── workflow.json
```

## License

No license has been selected yet. Until one is added, all rights remain with the copyright holder.
