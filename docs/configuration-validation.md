# Configuration semantic validation

> Status: Proposed · Version: 0.1

JSON Schema validates each document's shape. BT must additionally validate relationships across role, squad, workflow and task documents before creating a run.

## Validation stages

1. Parse documents and validate each against its versioned JSON Schema.
2. Resolve local references within an explicitly bounded configuration bundle; do not follow arbitrary network references during validation.
3. Validate cross-document identity, version and relationship rules.
4. Build the workflow dependency graph and reject cycles or unreachable required stages.
5. Validate governance and independence invariants.
6. Produce deterministic diagnostics with file, JSON Pointer, rule ID and remediation.

## Semantic rules

| Rule | Requirement |
|---|---|
| CFG-001 | IDs are unique within their declared namespace. |
| CFG-002 | Every squad member's stable role ID and exact pinned version resolve to exactly one entry in the local role catalogue; network/fragment references are not followed. |
| CFG-003 | Squad slot IDs are unique; min participants do not exceed max participants. The cardinality comparison is semantic because standard JSON Schema cannot compare two instance values. |
| CFG-004 | Required slots have min participants >= 1; optional slots may have min participants = 0. |
| CFG-005 | Every workflow target resolves to a squad slot, except the reserved human decision-owner binding in human-review stages. |
| CFG-006 | Every typed dependency references an existing stage; no duplicate, self-dependency or cycle is allowed. |
| CFG-007 | All required stages are reachable from a dependency-free start stage and can reach a terminal/close-out stage. |
| CFG-008 | Stage input references are produced by task context or an upstream stage; no unresolved required input is allowed. |
| CFG-009 | A fan-in stage depends on the required fan-out/investigation stages it aggregates. |
| CFG-010 | First-pass independent reviewers cannot receive other reviewers' first-pass findings. |
| CFG-011 | Synthesis consumes validated findings and must retain source references, counter-evidence and dissent. |
| CFG-012 | Human decision owner is required; no agent slot may satisfy that governance identity. |
| CFG-013 | Required-stage failure blocks completion unless an authorized, reasoned waiver is recorded. Required stages cannot use optional-only skip policy or allow optional failure; explicit-waiver policy requires workflow waiver support. |
| CFG-014 | Retry and timeout limits are finite and bounded; side-effecting operations require separate idempotency/approval controls. |
| CFG-015 | A run pins exact squad, role, workflow and schema versions; mutable branch names are not sufficient provenance. The squad workflow reference resolves by ID, version and bundle-relative path. |
| CFG-016 | Dependency conditions are type-specific and satisfiable: output types must be produced by the prerequisite, and completed-member minima cannot exceed its configured participant capacity. |

## Reference example expectations

The technical design review bundle should pass all three JSON Schemas, role-reference resolution, exact workflow-reference resolution, workflow target/typed-dependency resolution, acyclic graph and stage input/output consistency, independent first-pass reviewer checks, explicit stage requiredness/skip behavior, exact human-checkpoint artifact/rationale, and mandatory human decision/dissent-preservation checks.

The entrypoint also validates the core Task and **every Assignment** against
their schema definitions, including required workspace IDs. Core internal
references must remain within their record's workspace, and an assignment must
belong to its task's workspace.

CFG-010 applies to each isolated role's first stage without an earlier occurrence
of that role in its dependency ancestry. Its declared required inputs cannot
include forbidden inputs, peer isolated-reviewer outputs or forbidden synthesized
conclusions. Dependency ordering alone does not grant content access. This check
validates explicit configuration inputs; runtime filtering and authorization must
still prevent undeclared peer content from entering prompts.

## Negative test cases

At minimum, add one failing fixture for each class:
- missing role reference or mismatched role version;
- duplicate squad slot or invalid cardinality;
- unknown workflow target;
- bare dependency ID, missing condition-specific value, unproduced output type or impossible completed-member minimum;
- missing stage requiredness/skip policy, disabled required-stage success, or checkpoint without an exact artifact/version and rationale;
- workflow reference whose ID/version does not match the bundle-local definition;
- dependency cycle;
- missing required stage input producer;
- reviewer receives another reviewer's first-pass findings;
- workflow omits human decision checkpoint;
- required stage failure incorrectly permits completion.

## Diagnostics contract

A validation error should contain a stable rule identifier (for example, CFG-006), severity (error or warning), document path and JSON Pointer, concise explanation, and remediation hint.

Validation must be deterministic and must not invoke an LLM or external service. LLM-based critique may supplement but never replace these hard checks.
