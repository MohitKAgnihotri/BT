# BT — AI Engineering Decision Platform

> **Status:** Early design proposal · **Version:** 0.1 · **Last updated:** 2026-12-04

BT is a working proposal for a model-agnostic, extensible platform in which configurable AI agents help engineering teams investigate problems, develop options, challenge assumptions, and produce traceable decisions—with people retaining authority.

The repository is the source of truth for the evolving design. It is intentionally starting with concepts and contracts rather than committing prematurely to a framework, model provider, or user interface.

## Why this exists

Engineering decisions often require several kinds of expertise, evidence from different systems, explicit trade-offs, and review by accountable people. A single assistant can help, but it is difficult to inspect how conclusions were reached, preserve meaningful disagreement, or reuse a decision process across domains.

BT explores a structured way to compose specialist agents around a shared task, evidence base, and decision record.

## Design principles

1. **Human authority:** agents advise and execute only within explicitly granted permissions; accountable people own consequential decisions.
2. **Model/provider neutrality:** models are replaceable capabilities, not the architecture.
3. **Explicit roles and contracts:** agent responsibilities, inputs, outputs, tools, and limits are declared.
4. **Evidence before confidence:** material claims should link to sources, observations, or reproducible work.
5. **Constructive disagreement:** conflicting analyses remain visible; synthesis must not erase dissent.
6. **Traceability:** preserve task context, prompts/configuration versions, evidence, agent contributions, reviews, and decisions.
7. **Least privilege:** tools and integrations receive only the access required for a task.
8. **Incremental adoption:** useful workflows should work without requiring every proposed integration.

## Current proposal

- A task/workspace is the unit of collaboration.
- An orchestrator coordinates configured agents through explicit workflow stages.
- Specialist agents investigate bounded questions and return structured findings.
- A critic/reviewer challenges assumptions, evidence quality, risks, and alternatives.
- A synthesis step produces options, trade-offs, unresolved questions, and a proposed decision.
- A human decision owner accepts, rejects, or requests further work.
- An append-only activity/evidence history makes the outcome reviewable.
- External knowledge systems (for example, Confluence) are adapters, not foundational dependencies.

## Documentation

- [Vision and scope](docs/vision.md)
- [Architecture and component boundaries](docs/architecture.md)
- [Agent framework and role contracts](docs/agent-framework.md)
- [Core domain contracts](docs/contracts.md)
- [Workflow state machine](docs/workflow-state-machine.md)
- [Roadmap](docs/roadmap.md)
- [Architecture decision records](docs/decisions/0001-model-and-provider-neutrality.md)
- [Core JSON Schema definitions](schemas/core-v1.schema.json)
- [Technical design review example](examples/technical-design-review.json)

These documents are proposals, not commitments to a specific implementation stack.

## Non-goals for the first iteration

- Building a general-purpose autonomous agent that can act without review.
- Locking the platform to Gemini, OpenAI, Anthropic, or any single model vendor.
- Replacing issue trackers, source control, documentation platforms, or engineering judgement.
- Treating a majority vote among agents as a decision.
- Hiding uncertainty or forcing artificial consensus.
- Starting with a large microservice architecture before validating a real workflow.

## How to contribute

1. Read the proposal and identify assumptions that need validation.
2. Open an issue for a new requirement, concern, or alternative.
3. Use an ADR when a decision changes a foundational constraint or interface.
4. Keep proposals explicit about evidence, trade-offs, and consequences.
5. Prefer small reviewable pull requests.

Design status vocabulary: **Proposed**, **Accepted**, **Superseded**, and **Rejected**. A proposal becomes accepted only after an explicit human review.

## Repository structure

```
.
├── README.md
├── docs/
│   ├── vision.md
│   ├── architecture.md
│   ├── agent-framework.md
│   ├── contracts.md
│   ├── workflow-state-machine.md
│   ├── roadmap.md
│   └── decisions/
│       └── 0001-model-and-provider-neutrality.md
├── schemas/
│   └── core-v1.schema.json
└── examples/
    └── technical-design-review.json
```

## License

No license has been selected yet. Until one is added, all rights remain with the copyright holder.
