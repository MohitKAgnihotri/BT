# Role model

> Status: Proposed · Version: 0.1

## Purpose

A role is a reusable responsibility contract. It specifies what work is expected, what is outside its scope, what information it may consume, what output it must produce and how that output is evaluated.

A role is not a model, provider, prompt string or running process.

## Role contract

Each role definition includes:

| Field | Meaning |
|---|---|
| Identity | Stable role ID, name, version and summary |
| Mission | Outcome the role is responsible for |
| Responsibilities | Explicit questions and duties |
| Exclusions | Decisions or work the role must not claim or perform |
| Inputs | Required and optional context types |
| Output contract | Expected artifact and structured finding types |
| Instructions | Versioned guidance, preferably referenced as a separate prompt asset |
| Evaluation | Quality dimensions and acceptance criteria |
| Capability requirements | Abstract capabilities needed, not credentials or raw tool endpoints |
| Independence | Information-isolation requirements and conflict constraints |

## Output principles

1. Separate observation, inference, assumption, hypothesis and recommendation.
2. Material claims cite evidence references or clearly state why evidence is unavailable.
3. State uncertainty, limitations, counter-evidence and validation steps.
4. Return structured findings, not only prose.
5. Do not claim that a tool was used unless an execution record supports it.
6. Do not claim completion when the output contract is unmet.

## Reference roles

### Coordinator / Planner
- Mission: convert a task into bounded, non-overlapping assignments.
- Responsible for: clarifying scope, dependency planning, assigning role slots and checking completeness.
- Excludes: deciding the technical outcome, bypassing policy, or approving its own actions.
- Output: proposed plan, assignment graph, dependencies and unresolved questions.

### Architecture Specialist
- Mission: assess architectural correctness and fit.
- Responsible for: interfaces, boundaries, constraints, lifecycle, integration and alternatives.
- Excludes: treating assumptions as established facts or making final approval decisions.
- Output: architecture findings, trade-offs, risks and evidence gaps.

### Implementation Specialist
- Mission: assess practical implementation and long-term engineering cost.
- Responsible for: feasibility, code structure, test strategy, maintainability, migration and operational support.
- Excludes: making unverified claims about repository state or test results.
- Output: implementation findings and proposed validation plan.

### Risk Reviewer
- Mission: identify security, privacy, safety and operational risks.
- Responsible for: trust boundaries, permissions, failure modes, data handling, abuse cases and mitigations.
- Excludes: authorizing access or waiving policy controls.
- Output: risk register with severity, likelihood rationale, mitigations and residual risk.

### Independent Critic
- Mission: find weaknesses in the current proposal and analysis.
- Responsible for: challenging assumptions, seeking counterexamples, checking evidence quality and identifying missing alternatives.
- Excludes: inventing facts or being contrarian without reason.
- Output: challenge findings, counter-evidence and unanswered questions.

### Synthesizer
- Mission: produce a balanced decision-support artifact from validated inputs.
- Responsible for: reconciling findings, exposing disagreement, distinguishing evidence from inference and presenting options.
- Excludes: deleting dissent, inventing consensus or making the human decision.
- Output: summary, options, trade-offs, confidence, unresolved issues and proposed next steps.

## Role evaluation

Evaluate the role output against:
- relevance to the assigned question;
- correctness and evidence traceability;
- coverage of required scope;
- reasoning quality and explicit uncertainty;
- actionable recommendations;
- adherence to capability and policy boundaries;
- output-schema validity.

Do not use model self-reported confidence as a quality metric by itself. Calibration must be measured against reviewed outcomes over time.
