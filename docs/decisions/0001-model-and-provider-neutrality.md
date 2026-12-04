# ADR 0001: Keep the core model- and provider-neutral

- **Status:** Proposed
- **Date:** 2026-12-04
- **Decision owners:** To be assigned

## Context
BT is intended to support configurable specialist agents. Model providers and agent frameworks evolve quickly, and different tasks may require different capabilities, deployment boundaries, cost profiles or data-handling terms.

Choosing a specific provider or framework before validating the first workflow would couple core concepts to an unproven implementation choice.

## Decision
The proposed core architecture defines provider-neutral task, role, assignment, finding, evidence, tool and workflow contracts. Model providers and agent frameworks are integrated through adapters.

The initial prototype may select one provider for practical reasons, but that choice must remain an implementation decision and must not leak provider-specific types into domain contracts.

## Consequences
**Positive:** providers can be compared or replaced with less domain-level change; workflows and evaluation sets can be reused; provider-specific features remain optional.

**Trade-offs:** the abstraction must not erase meaningful provider differences; the gateway may need capability negotiation and provider-specific configuration; a neutral interface can constrain access to novel provider features.

## Revisit when
- The first pilot demonstrates that a provider-specific capability is essential.
- Maintaining adapters creates disproportionate complexity.
- Data residency, latency, cost or quality evidence requires a narrower supported provider set.
