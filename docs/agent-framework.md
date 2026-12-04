# Agent framework and role contracts

> Status: Proposed · Version: 0.1 · 2026-12-04

## Design goal
An agent is a configured worker with a bounded responsibility, not an autonomous persona with implicit authority. Roles describe the work and expected outputs; model choice, prompt templates and tool adapters are replaceable configuration.

## Role definition
A role declares:
- id and version for stable identity and change tracking;
- name, purpose, scope and explicit exclusions;
- required inputs and output schema;
- capabilities and permitted tools;
- policy, permission tier and approval requirements;
- time, iteration and resource budgets;
- quality checks, completion criteria and handoff rules.

Role definitions are versioned. Each run records the exact version used.

## Initial role catalogue

### Coordinator / Planner
Breaks the task into independent bounded assignments, identifies dependencies and missing information, and proposes sequencing. It does not decide technical truth or approve consequential actions. Output: execution plan, assignment graph and clarification requests.

### Domain Specialist
Investigates one assigned technical or product perspective. Produces evidence-backed findings, assumptions and options. Does not expand scope or duplicate other roles without reason. Output: structured findings and artifacts.

### Independent Critic
Challenges assumptions, evidence quality, edge cases and omitted alternatives. Distinguishes blocking defects from non-blocking concerns and works independently of the synthesis. Output: objections, counterexamples, confidence gaps and proposed tests.

### Risk / Security Reviewer
Examines trust boundaries, permissions, privacy, misuse, failure modes and operational risk. Identifies controls and residual risks. A language-model review is not a security certification. Output: risk register and validation requirements.

### Synthesizer
Combines findings without flattening disagreement. Compares alternatives against stated criteria and constraints. Separates facts, assumptions, estimates and recommendations. Output: decision brief, trade-offs, dissent and open questions.

### Implementer (later, permission-gated)
Produces a patch, script, configuration or other bounded artifact in an explicitly scoped workspace. Write operations require policy authorization; consequential operations may require human approval. Output: artifact, change summary, test evidence and limitations.

## Avoiding role overlap
Each assignment must answer: "What unique question does this role resolve?" If roles have the same inputs, scope and expected output, combine them or deliberately use one as an independent reviewer. Parallelism is useful only when work is independent.

A practical design-task squad could include a coordinator, two or three specialists with distinct lenses, an independent critic and a synthesizer. The user/decision owner remains outside the agent voting process.

## Structured finding model
A finding includes:
- id and statement;
- classification: observation, inference, assumption, hypothesis or recommendation;
- impact: critical, high, medium, low or informational;
- confidence/uncertainty with rationale, not false precision;
- evidence references and counter-evidence;
- limitations and suggested validation.

A material claim without evidence must be labelled an assumption or hypothesis.

## Coordination patterns
- **Sequential:** later work depends on earlier findings.
- **Parallel fan-out / fan-in:** independent perspectives share a brief.
- **Critique loop:** draft receives adversarial review and revision.
- **Human checkpoint:** before a decision or consequential tool action.
- **Escalation:** evidence is insufficient, policies conflict or scope is exceeded.

Avoid unconstrained agent-to-agent conversations by default. Prefer orchestrator-mediated assignments with explicit handoffs and bounded context.

## Evaluation
Use representative tasks and human-reviewed references. Track factual correctness, evidence quality, useful defect discovery, duplication, uncertainty calibration, completion rate, latency, cost, policy compliance, tool-call correctness, reviewer effort and decision usefulness. Remove or redesign roles that add no distinct value.
