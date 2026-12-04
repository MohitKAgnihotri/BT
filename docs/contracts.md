# Core domain contracts

> Status: Proposed · Version: 0.1

## Purpose

The first implementation milestone needs stable concepts before it needs a framework. This contract set defines the minimum records required to run a bounded engineering task, preserve independent findings and record a human decision.

Machine-readable definitions are in [schemas/core-v1.schema.json](../schemas/core-v1.schema.json). [The technical design review example](../examples/technical-design-review.json) shows how a task and independent assignments fit together.

## Contract principles

- IDs are stable within the selected persistence scope; implementations must document uniqueness and collision handling.
- Timestamps use ISO 8601 date-time values; persisted timestamps should be normalized to UTC.
- References point to records or external sources; they do not imply permission to read the target.
- Schemas validate structure, not truth, authorization, access control or semantic consistency.
- Unknown fields are rejected in core records so contract drift is deliberate and reviewable. Extensible metadata is isolated.
- Schema versioning is independent from prompts and provider adapters.
- Sensitive content should be stored by reference where possible, subject to source-specific access and retention rules.

## Core records

| Record | Purpose | Key invariant |
|---|---|---|
| Task | Objective, ownership, constraints and lifecycle | Accountable owner and decision owner |
| Assignment | One bounded unit of agent work | Role/version, question, dependencies, capabilities and action policy |
| Finding | A claim produced by an assignment | Distinguishes observation, inference, assumption, hypothesis and recommendation |
| Evidence | Provenance for a source or observation | Captures source type, time and provenance; access is checked separately |
| Artifact | Versioned output | Identifies producer, content reference and input provenance |
| Decision | Human-owned outcome | Records owner, status, rationale and dissent/alternatives |
| WorkflowEvent | Append-only lifecycle/audit event | Captures actor, time, event type and correlation ID |

## Validation beyond JSON Schema

The application must additionally enforce:

1. Every assignment references an existing task and registered role/version.
2. Dependencies belong to the same workflow and cannot form cycles.
3. Every evidence reference resolves to a record accessible to the current actor.
4. Finding evidence references exist; material unsupported claims are labelled assumptions or hypotheses.
5. Artifact versions are immutable; updates create a new version.
6. Only the designated decision owner or authorized delegate may record a decision.
7. A decision cannot complete a task while required reviews or safety gates remain unresolved.
8. A preauthorized scoped action is permitted only when policy defines its capability, target scope, limits and expiry.

## Compatibility and evolution

- Core v1 is a proposed baseline, not yet an accepted compatibility promise.
- Breaking changes require a new schema version and migration/compatibility note.
- Additive fields are deliberate; update examples and validation tests in the same change.
- Provider-specific request/response fields belong in adapter metadata, not core domain records.
- Avoid embedding full prompts, secrets or provider payloads in domain objects. Store versioned prompt/config references and redacted execution metadata separately.

## Not specified yet

Persistence encoding, database, API transport, authentication, tenancy, encryption, retention, event delivery and model invocation remain pilot decisions. These contracts are not a complete production security model.
