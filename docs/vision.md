# Vision and scope

> Status: Proposed · Version: 0.1 · 2026-12-04

## Vision
BT aims to make multi-agent engineering work dependable, inspectable, and reusable. A user gives a bounded engineering task to configured specialist agents, understands how each reached its findings, compares alternatives, and makes an accountable decision.

The goal is not to maximize the number of agents or automate every action. The goal is better engineering outcomes through complementary analysis, explicit evidence, and controlled execution.

## Problem
Engineering work spans architecture, implementation, testing, reliability, security, operations and product constraints. Unstructured multi-agent prompting can create duplicated work, conflicting outputs, hidden assumptions, ungrounded confidence and unclear ownership.

BT proposes a repeatable workflow with a shared task brief; explicitly scoped specialist responsibilities; common evidence and artifact models; independent analysis; deliberate challenge; human-owned decisions; and a durable activity record.

## Primary users
- **Engineering lead / decision owner:** frames the question, sets constraints, reviews options and owns the decision.
- **Engineer / contributor:** delegates bounded investigation or implementation work and reviews outputs.
- **Workflow designer:** configures roles, tools, policies and reusable workflows.
- **Reviewer:** inspects evidence, changes, approvals and provenance.

## Initial use cases
1. Architecture exploration: compare designs against requirements, constraints, operational cost, migration and failure modes.
2. Technical investigation: parallelize bounded hypotheses, inspect evidence, identify unknowns and propose experiments.
3. Implementation planning: turn an accepted direction into sequenced tasks, dependencies and acceptance criteria.
4. Code and change review: apply independent lenses such as correctness, maintainability, security, performance and testability.
5. Decision preparation: assemble alternatives, evidence, dissent, impact and an explicit approval request.

The first demonstrator should focus on one workflow with a clear input, output and human evaluation.

## Product principles
- Human accountability: agent consensus never substitutes for an accountable owner.
- Independent perspectives: do not force agreement before analyses are recorded.
- Evidence-linked claims: distinguish observations, assumptions, hypotheses and recommendations.
- Bounded autonomy: every action has a declared permission level and scope.
- Reproducibility: retain workflow, role, prompt/configuration and tool versions where practical.
- Composable design: roles and providers can change without rewriting workflows.
- Useful failure: timeouts, missing evidence, tool errors and disagreement remain visible.
- Small vertical slices: validate end-to-end value before adding infrastructure.

## Scope boundaries
**Initial scope:** task/workspace lifecycle; agent role and capability contracts; orchestration; evidence, artifact and decision records; tool access and approval boundaries; observability and evaluation; one demonstrator.

**Non-goals:** unrestricted autonomous operation; self-modifying agents or policies; automatic production deployment or irreversible actions; a universal agent marketplace; vendor-specific prompt features as core abstractions; mandatory dependency on a particular knowledge platform; distributed microservices before justified.

## Success criteria to validate
Evaluate findings against a human-reviewed reference; evidence coverage for material claims; useful critique; time to reviewable decision; reviewer effort; reproducibility; and safe handling of denied permissions, tool failures and untrusted content. Set quantitative targets after establishing a representative baseline.

## Open questions
1. Which engineering workflow is the best first pilot?
2. Is the first interface CLI, web, chat integration or an existing engineering tool?
3. What task/context data may be persisted, and for how long?
4. Which integrations are essential for the pilot?
5. What evaluation set and human review process will establish quality?
