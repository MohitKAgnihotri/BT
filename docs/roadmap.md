# Roadmap and validation plan

> Status: Proposed · Version: 0.1 · 2026-12-04

This roadmap is hypothesis-driven. Each phase ends with evidence and a review gate; dates and technology choices are intentionally not fixed.

## Phase 0 — Align on the problem
- Select one high-value engineering workflow.
- Identify user, decision owner, input sources and expected artifact.
- Document privacy, deployment, integration, budget and permission constraints.
- Define a human-reviewed evaluation set and baseline.

**Exit gate:** approve a bounded pilot brief, measurable success criteria and non-goals.

## Phase 1 — Define contracts
- Specify task, assignment, finding, evidence, artifact and decision schemas.
- Define workflow states and allowed transitions.
- Define role configuration and versioning.
- Define model and tool capability interfaces.
- Define authorization and human approval policy.

**Exit gate:** contracts describe the pilot end-to-end without binding to a provider or framework.

## Phase 2 — Build a thin vertical slice
- Implement task intake and workflow state.
- Run two distinct specialist roles against a shared brief.
- Persist structured outputs and evidence references.
- Add independent critique and synthesis.
- Present a decision brief for human review.
- Record the final decision and run history.

**Exit gate:** a user completes the pilot and inspects output provenance.

## Phase 3 — Evaluate and harden
- Test incomplete inputs, conflicting findings and low-evidence cases.
- Test provider errors, timeouts, malformed outputs and retries.
- Test denied permissions and untrusted instructions in retrieved content.
- Measure quality, latency, cost and reviewer effort against baseline.
- Refine roles and remove redundant stages.

**Exit gate:** pilot meets agreed quality/safety criteria or has a documented remediation plan.

## Phase 4 — Integrate selectively
- Add only source-control, issue-tracker, documentation or communication integrations required by validated workflows.
- Keep each integration behind a least-privilege adapter.
- Add background execution and richer UI only when justified.

**Exit gate:** integrations improve outcomes without weakening authorization or traceability.

## First demonstrator recommendation
A technical design review is a useful first demonstrator:
1. User provides problem statement, constraints and available evidence.
2. Coordinator produces a small plan.
3. Specialists independently analyze architecture, implementation/operations and risk.
4. Critic challenges assumptions and searches for failure modes.
5. Synthesizer prepares options, trade-offs, unresolved questions and recommendation.
6. Human owner records the decision.

This tests the core value proposition without initially granting agents write access to production systems.

## Backlog candidates
- [ ] Choose pilot workflow and evaluation examples.
- [ ] Agree task and finding schemas.
- [ ] Agree role configuration format.
- [ ] Define workflow state machine and event model.
- [ ] Define evidence reference and provenance format.
- [ ] Define tool permission tiers and approval UX.
- [ ] Select initial model/provider adapter based on pilot constraints.
- [ ] Select persistence approach based on retention and deployment requirements.
- [ ] Create a small human-reviewed evaluation set.
- [ ] Prototype one end-to-end task and review the result.

## Risks and mitigations
| Risk | Mitigation |
|---|---|
| Agents repeat analysis | Explicit role scopes and overlap review |
| Unsupported fluent claims | Evidence-linked findings and critic stage |
| False consensus | Preserve independent findings and dissent |
| Prompt injection through retrieved content | Trust-domain separation and tool-side authorization |
| Excessive cost/latency | Bounded fan-out, budgets and measured value |
| Premature framework lock-in | Small capability interfaces and ADRs |
| Overbuilt infrastructure | Modular monolith and vertical-slice validation |
| Rubber-stamp human review | Clear approval checkpoints and concise decision briefs |
