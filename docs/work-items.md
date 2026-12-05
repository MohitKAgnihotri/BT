# BT work items

GitHub Issues are the execution tracker. This file is the repository-side index.

## Milestone 3 — Squad, role and workflow model

Parent: [#3 — Milestone 3: Squad, role and workflow model](https://github.com/MohitKAgnihotri/BT/issues/3)

| Work item | GitHub issue | Outcome |
|---|---|---|
| M3-01 Conceptual boundaries | [#4](https://github.com/MohitKAgnihotri/BT/issues/4) | Ratified squad/role/workflow separation |
| M3-02 Role contract | [#5](https://github.com/MohitKAgnihotri/BT/issues/5) | Role schema and reference role catalogue |
| M3-03 Squad contract | [#6](https://github.com/MohitKAgnihotri/BT/issues/6) | Squad schema and member-slot semantics |
| M3-04 Workflow contract | [#7](https://github.com/MohitKAgnihotri/BT/issues/7) | Workflow schema and dependency semantics |
| M3-05 Reference configuration | [#8](https://github.com/MohitKAgnihotri/BT/issues/8) | End-to-end technical design review configuration |
| M3-06 Semantic validation | [#9](https://github.com/MohitKAgnihotri/BT/issues/9) | Cross-reference and graph validation rules |
| M3-07 Review and baseline | [#10](https://github.com/MohitKAgnihotri/BT/issues/10) | Reviewed, versioned design baseline |

These issues track refinement, validation and acceptance; an initial draft alone does not mean the work item is complete.

## Design baseline review

Parent: [#12 — Design baseline review](https://github.com/MohitKAgnihotri/BT/issues/12)

The remediation baseline now includes deterministic schema/semantic validation, negative fixtures, CI, lifecycle/security/execution/evaluation design notes and a rule catalogue. The review issue remains the record for final human acceptance and any remaining remediation.

## Milestone 4 — Agent execution and interaction model

Plan: [docs/milestone-4-plan.md](milestone-4-plan.md) · Parent: [#14](https://github.com/MohitKAgnihotri/BT/issues/14)

| Work item | GitHub issue | Outcome |
|---|---|---|
| M4-01 Execution identities and lifecycle vocabulary | [#16](https://github.com/MohitKAgnihotri/BT/issues/16) | Canonical glossary, v2 execution schemas, lifecycle guards and semantic negative tests |
| M4-02 Participant bindings and runtime adapter | [#17](https://github.com/MohitKAgnihotri/BT/issues/17) | Common adapter contract with GitHub Copilot and OpenAI Codex compatibility profiles |
| M4-03 Invocation, attempt and cancellation | [#18](https://github.com/MohitKAgnihotri/BT/issues/18) | Retry, timeout, cancellation, idempotency and late-result rules |
| M4-04 Typed messaging and handoffs | [#19](https://github.com/MohitKAgnihotri/BT/issues/19) | Versioned messages, durable handoffs and correlation |
| M4-05 Context assembly and provenance | [#20](https://github.com/MohitKAgnihotri/BT/issues/20) | ACL enforcement, immutable snapshots and reviewer isolation |
| M4-06 Tool gateway authorization | [#21](https://github.com/MohitKAgnihotri/BT/issues/21) | Tool request/result, exact-action approval and audit semantics |
| M4-07 Reference trace and validation | [#22](https://github.com/MohitKAgnihotri/BT/issues/22) | End-to-end read-only trace and deterministic negative tests |

M4-01 establishes the canonical execution glossary and ownership model in [docs/execution-domain-model.md](execution-domain-model.md). The existing invocation, message, tool-request and context-snapshot schemas are starting points for M4, not proof that the runtime contracts are complete. Refine them in place and preserve compatibility/versioning notes.

## Collaboration & Feedback Management

Design baseline: [Requirements](collaboration-feedback-requirements.md) · [Architecture](collaboration-feedback-design.md)

This is a cross-cutting capability coordinated with M4-04 typed messaging, M4-05 context provenance/isolation and M4-06 authorization. It does not replace those work items.

| Work item | GitHub issue | Outcome |
|---|---|---|
| CFM-01 Domain and requirements baseline | Accepted in PR #25 | Accepted vocabulary, ownership boundaries, requirements and scenarios |
| CFM-02 Collaboration records and schemas | Accepted in PR #25 (historical; pre-deployment schema baseline superseded by design-schema remediation) | Versioned records, lifecycle semantics and semantic validation |
| CFM-03 Visibility and review isolation | Reference harness and negative tests in PR #26; production integration remains required | Audience policy and negative leakage tests across all read paths |
| CFM-04 Agent interaction and orchestration | Proposed | Provider-neutral operations, constraint context and feedback gates |
| CFM-05 Reference workflow and validation | Proposed | Human → implementer → reviewer → human trace and tests |
| CFM-06 Human reference UI | Proposed | Timeline, constraints, feedback inbox, target inspector and decision rail |

Issue numbers will be assigned when these work items are accepted and created in GitHub. UI work follows contract stabilization; no framework or persistence choice is implied.

The PR #25 acceptance remains part of the historical record. Its pre-deployment schema baseline is superseded by the in-place remediation documented in [the design review report](design-review-report.md); the corrected schema is not a deployed-reader compatibility promise, and no deployment/migration consumer exists.

## Following milestones

### Milestone 5 — Evaluation and observability
- Turn the evaluation model into an executable evaluation harness and versioned representative dataset.
- Define trace/event correlation, operational metrics and run-level diagnostics.
- Define provider-neutral accounting for cost, latency, tokens and tool usage.
- Define human feedback, regression gates and adjudication workflows.
- Validate quality gates independently from policy hard gates.

### Milestone 6 — Reference implementation
- Compare implementation options against accepted contracts through ADRs.
- Select a minimal runtime and persistence approach only after the execution model is accepted.
- Implement schema/semantic validation and a deterministic workflow runner.
- Run the read-only technical design review end to end.
- Add integration tests, failure injection and an operator-facing run report.

## Working agreement

Keep design proposals separate from accepted decisions. Every implementation item must reference the contract or ADR it implements. Prefer small reviewable pull requests with executable validation over large speculative frameworks.


## Milestone 4 runtime integration — Issue #27

| Slice | Status | Deliverable |
|---|---|---|
| M4-R0 Production ports and orchestration | In review via PR | Provider-neutral identity, policy, resource, context, invocation, tool, approval and audit ports; M4-05/M4-06 orchestration services |
| M4-R1 Authoritative identity and policy providers | Not started | Real authentication, membership, assignment, review, target ACL and grant authority |
| M4-R2 M4-05 production providers | Not started | Real resource catalog, source reader, immutable snapshot store and cross-read-path integration |
| M4-R3 M4-06 production providers | Not started | Real invocation store, registry, atomic approval consumption and isolated tool executor |
| M4-R4 Audit and resilience | Not started | Durable audit, revocation consistency, concurrency, failure injection and threat-model evidence |

The M4-R0 code is orchestration over explicit ports, not a deployed security system. The reference adapters remain test fixtures. Provider selection and persistence technology remain open pending ADRs.

## Supply-chain and standards-reuse follow-up

This section is the canonical detailed task breakdown for the supply-chain/reuse
assessment and G01--G27 feedback. The GitHub issues linked below track the
deferred tasks; creating an issue is not evidence that work has executed.
Existing milestone/CFM owners remain authoritative. No framework
adoption, new roadmap milestone, production-security acceptance or issue closure
is implied.

The immediate foundation adds BT's MIT license, exact/hash-locked Python
dependencies with license evidence, and mandatory native launcher approval.
Initially qualified profiles are Linux x86_64 / Python 3.13 and 3.14.
Controlled wheel acquisition is distinct from runtime execution: approved remote
data/provider APIs remain possible; local-only inference is not required.
Integrity evidence is not source/license approval or sandbox enforcement.

### Proposed requirements and owners

SR identifiers below mean **PROPOSED-SR**, not accepted production contracts.
Each future task needs its named decision, bounded implementation approval and
actual acceptance evidence. The immediate mechanism does not close an entire SR.

| ID | Proposed requirement | Immediate / remaining ownership |
|---|---|---|
| SR-01 | Inventory every direct/transitive release component's version, origin, digest, provenance and reviewed license status; distinguish model weights from code and never describe unknowns as approved OSS. Select BT's own license explicitly. | MIT/Python evidence now; SC-01 complete release SBOM lifecycle; SC-05 native eligibility. |
| SR-02 | Provision reviewed exact artifact identities per supported target, fail on missing/altered/unapproved inputs, and support controlled local sources without registry fallback. Hashes are not provenance approval. | Python locks/offline install now; SC-02 interpreter/browser/OS/CI; SC-05 native payload. |
| SR-03 | No automatic retrieval, installation, update or execution of unapproved packages/plugins/skills/scripts/binaries/models. Missing code fails clearly; remote data never authorizes installation. | Native launcher refusal now; SC-01/03/04/05 update and child-process enforcement. |
| SR-04 | Separate acquisition/review/test/approval from activation; record rollback. Pin CI/toolchain identities or name reproducibility limits; runtime processes must not self-update. | Explicit pins now; SC-01 lifecycle and SC-02 release inputs. |
| SR-05 | Independently authorize and enforce executable registration, process/filesystem and service/data permissions. Discovery, installation, remote documents and framework metadata grant no authority; enforcement failure denies. | G12/G13, SC-04, ST-03 and ST-05. |
| SR-06 | Before adopting infrastructure, document behavior replaced, unmet requirement, existing alternative, license/maintenance exposure, operating cost, measured acceptance and exit. A demo or unsupported savings claim is insufficient. | Required for every ST task; G26 canonical ownership. |
| SR-07 | Retain canonical BT domain/lifecycle/decision records independent of framework types. Declare adapter protocol/capability profiles and pass parity/failure/export tests; report unsupported capabilities and distinguish optional providers from core dependencies. | G14/ST-02, ST-03 and SC-05. |
| SR-08 | Give each shared contract one authority or deterministic drift gate. Separately qualify schema compatibility, semantic invariants and authorization. | ST-01 and ST-06/G03. |
| SR-09 | Distinguish measured zero, unreported, unavailable, unsupported and estimated usage/cost with provenance. Missing metrics cannot silently satisfy budgets. Telemetry export is optional/authorized and never replaces budget/audit authority. | G10/ST-04; ST-07 only for approved quality/usage measurement. |
| SR-10 | Separately demonstrate provisioned no-network core, permitted provider/data access and rejection of code acquisition. Provider failure must not silently become demo/offline-inference success; preserve independence, dissent, approvals, provenance and unknown side effects. | SC-03/04 plus adapter/evaluation acceptance tasks. |

### Task index and real prerequisites

Blocked means a named decision is missing even when no code prerequisite exists.
Independent assessments are not serialized. In particular update design does not
depend on approving a CLI; storage evaluation precedes G03; policy comparison
needs G12 inputs, not a fully implemented G13 content service.

| Task | Owner ID | Code/contract prerequisite | Decision gate |
|---|---|---|---|
| SC-01 Update lifecycle [#39](https://github.com/MohitKAgnihotri/BT/issues/39) | bt-supply-update-lifecycle | Immediate lock/inventory formats | Acquisition, approval, activation and rollback owners |
| SC-02 Target provenance [#40](https://github.com/MohitKAgnihotri/BT/issues/40) | bt-supply-target-provenance | Immediate profiles/inventory | Exact browser, OS/image and runner trust profile |
| SC-03 Offline profiles [#41](https://github.com/MohitKAgnihotri/BT/issues/41) | bt-supply-offline-profiles | Immediate provisioning controls | Core flows, isolation mechanism and permitted destinations |
| SC-04 Execution enforcement [#42](https://github.com/MohitKAgnihotri/BT/issues/42) | bt-supply-execution-enforcement | G12 and G13 contracts | Deployment/enforcement owner |
| ST-01 Contract drift [#43](https://github.com/MohitKAgnihotri/BT/issues/43) | bt-reuse-contract-drift | None | Per-contract authority/generation/compatibility owner |
| ST-02 ACP parity [#17](https://github.com/MohitKAgnihotri/BT/issues/17) | existing bt-fix-g14 | Existing adapter contracts | Supported providers/protocols and qualification access |
| ST-03 MCP decision [#44](https://github.com/MohitKAgnihotri/BT/issues/44) | bt-reuse-mcp-integration-gate | SC-04, G12/G13 | Concrete operation, server artifact and transport |
| ST-04 Usage/OTel [#45](https://github.com/MohitKAgnihotri/BT/issues/45) | existing bt-fix-g10 | Existing invocation/usage contracts | Missing-metric policy and convention profile |
| ST-05 Policy comparison [#46](https://github.com/MohitKAgnihotri/BT/issues/46) | bt-reuse-policy-engine-comparison | G12 authoritative inputs | Accepted CFM-03 fixture/deployment boundary |
| ST-06 Storage decision [#47](https://github.com/MohitKAgnihotri/BT/issues/47) | bt-reuse-storage-recovery-evaluation | None; **precedes G03** | Durability, workload and recovery objectives |
| ST-07 Evaluation harness [#48](https://github.com/MohitKAgnihotri/BT/issues/48) | bt-reuse-evaluation-harness-scope | G10 for token/cost comparison only | Dataset, rubric, export and run budget |
| SC-05 Native CLI eligibility [#49](https://github.com/MohitKAgnihotri/BT/issues/49) | bt-reuse-external-cli-approval | Immediate manifest/inventory | Tool provenance/license and update owner |

### SC-01: Controlled acquisition, SBOM, activation and rollback

**Status:** blocked on process ownership. **Requirements:** SR-01/02/03/04/06; G26.

- Owners/files: extend [security governance](security-and-data-governance.md),
  [evaluation](evaluation-model.md), this index and approved provisioning docs.
  Reuse a reviewed standard SBOM tool/format, not a custom registry or solver.
- Inputs: acquisition/store, license/provenance, release and rollback owners;
  retention/revocation policy. Task-specific PyPI permission is not standing
  organization-wide acquisition approval.
- Steps: define component/evidence identity; stage acquisition, quarantine,
  review, qualification and approval; separate activation; record old/new
  identities; reconcile release contents/transitive closure; exercise rollback.
- First negative: a correct hash without required provenance/license approval
  must not activate.
- Acceptance: one approved and one refused update are traceable end to end;
  rollback restores prior approved identity; missing artifacts never cause
  runtime installation or registry fallback. An SBOM is not certification.
- Non-goals: approve a tool/legal exception or deploy an artifact store.

### SC-02: Interpreter, browser, OS and CI provenance

**Status:** blocked on input policy. **Requirements:** SR-02/04/10; G26.

- Owners/files: existing CI workflow, `locks/`, README, evaluation and release
  inventory. Start with Linux x86_64 / Python 3.13 and 3.14; other targets remain
  unqualified until separately added.
- Steps: enumerate exact interpreter/browser/OS package/image/action inputs;
  record origin/digest and mutable-runner limits; establish update ownership;
  provision an isolated matching target and run full suites/artifact checks.
- Negatives: altered browser/runtime, missing OS prerequisite, mutable action tag
  presented as immutable, or unsupported target.
- Acceptance: unexpected inputs fail qualification or have explicit
  reproducibility limits; record actual target identities/results. A Python
  graph lock never proves bit-identical binaries or browser integrity.
- Non-goals: change shared-host packages or pin an unreviewed container.

### SC-03: Offline core and no-runtime-acquisition profiles

**Status:** blocked on isolation/profile choice. **Requirements:** SR-03/10; G26.

- Owners/files: README, security/evaluation docs, existing test fixtures and CI.
  Decide core flows, observation/enforcement boundary and permitted endpoints.
- Steps: define provisioning, offline-core, provider-enabled and update profiles;
  provision approved artifacts; run load/edit/comment/persist/restore/report
  with local fixtures under enforced no-network conditions; separately allow
  an approved data/provider endpoint while denying executable acquisition.
  Observe child processes as well as BT.
- Negatives: missing plugin/package/model; runtime update; remote document asks
  to install code; unavailable provider endpoint.
- Acceptance: provisioned local core works without network; missing code fails
  without a fetch attempt; API authorization does not grant installation.
  Report fixture and real-provider results separately; never silently use demo.
- Non-goals: offline hosted-model inference or shared-host network changes.

### SC-04: Process, filesystem, network and context enforcement

**Status:** blocked on G12/G13 decisions. **Requirements:** SR-05/10; G12/G13/G22,
CFM-03.

- Owners/files: `bt_runtime/security/ports.py`, `bt_runtime/security/services.py`,
  [runtime integration](m4-runtime-integration.md), security docs and CFM tests.
- Decide authenticated principal/authoritative attributes, deployment trust,
  filesystem/process/egress scopes and OS enforcement ownership.
- Steps: reuse current authorization/context/tool ports; map grants to real
  enforcement points; define parent/child inheritance, expiry and revocation;
  pass synthetic contract cases before approved real-provider integration.
  Preserve audit and single-use approval behavior.
- Negatives: approved tool requests unauthorized file/process/destination;
  revocation after selection; unavailable policy provider; remote/MCP metadata
  claiming extra privileges.
- Acceptance: deny before execution/delivery, reauthorize at delivery and retain
  evidence. Demonstrate enforcement, not merely a passing policy mock.
- Non-goals: describe immediate launcher hashing as a sandbox.

### ST-01: Contract authority and deterministic drift detection

**Status:** blocked on per-contract ownership. **Requirements:** SR-08; G10/G14/G26.

- Owners/files: [contracts](contracts.md), [M4 plan](milestone-4-plan.md),
  canonical schemas, `scripts/validate_execution_contracts.py` and its tests.
- Steps: inventory contracts/consumers; name canonical source or explicit parity
  rule; generate only to remove competing definitions; define compatibility/
  version policy and add drift gates to existing CI/validators.
- First negative: a generated or hand-written consumer accepts something
  incompatible with the authority; CI must detect it.
- Acceptance: positive/negative parity for each shared consumer, with separate
  semantic/cross-record and authorization fixtures.
- Non-goals: blanket Pydantic migration or a second canonical domain model.

### ST-02: Provider-neutral ACP capability, failure and export parity

**Owner:** existing bt-fix-g14, not a duplicate. **Status:** blocked on provider/
protocol/access decisions. **Requirements:** SR-06/07/10; G14 and dependent G11.

- Owners/files: `bt_mvp/copilot.py`, execution-domain/context docs, M4 plan,
  invocation/attempt schemas and ACP tests.
- Steps: distinguish package from negotiated protocol version; declare required/
  optional sessions, permissions, streaming, cancellation and usage; run an
  explicitly approved second adapter against the same BT fixtures; retain
  canonical invocation/attempt records and test export/reconstruction.
- Negatives: missing session/cancel/usage, timeout without confirmed cancellation,
  late result, unsupported continuation and unknown write.
- Acceptance: explicit capability/error records, no silent parity; no
  provider-specific domain types; preserve independence, provenance, approvals
  and unknown-side-effect behavior. Record artifact/license/source evidence.
- Non-goals: mandatory community Codex bridge or hosted vendor.

### ST-03: One concrete MCP integration decision and bounded prototype

**Status:** blocked on use case, G12/G13 and SC-04. **Requirements:**
SR-03/05/06/07/10; G12/G13/G14/G26.

- Owners/files: existing tool/context ports and security services, runtime/M4
  docs and isolated fixtures. Decide actual operation, approved preinstalled
  server artifact, protocol/transport/capabilities and data visibility.
- Steps: compare current native/API adapter with MCP; identify custom code
  replaced; enforce identity/permissions outside the protocol; run one approved
  read-only synthetic operation and refusal cases; record license, maintenance,
  operating costs and exit path before recommending adoption.
- Negatives: unregistered server, registry install request, metadata grants
  permission, unapproved context/destination or protocol downgrade.
- Acceptance: no discovery/install bypass, CFM-03 retained, explicit downgrade,
  no access on failure and reversible adapter with unchanged canonical records.
  A successful connection alone is insufficient.

### ST-04: Usage, budgets and an optional OpenTelemetry profile

**Owner:** existing bt-fix-g10. **Status:** blocked on accounting semantics.
**Requirements:** SR-09/10; G10, feeding G11.

- Owners/files: invocation/usage schemas, execution/context and evaluation docs,
  adapter response normalization and its tests.
- Decide measured/estimated/unsupported/unavailable/unreported vocabulary,
  hard-cap policy for unavailable metrics, cost-rate provenance and exact
  supported OpenTelemetry convention/release profile.
- Steps: define canonical meanings, map one adapter without inventing tokens,
  retain cost/usage provenance and compare a bounded OTel mapping. Collectors/
  export remain optional and explicitly authorized.
- Negatives: actual zero versus absence, estimates, unavailable collector,
  unapproved telemetry export and missing usage under a hard budget.
- Acceptance: no missing-to-zero conversion, false budget guarantee,
  telemetry-based authorization or sensitive prompt export by default.
  Pin the supported profile rather than following moving GenAI documentation.
- Non-goals: universal provider metrics or replacing authoritative audit.

### ST-05: OPA/Cedar versus existing policy code

**Status:** blocked on G12 inputs; does not wait for G13 implementation.
**Requirements:** SR-05/06; G12/G26; CFM-03.

- Owners/files: existing governance/runtime docs, policy port and accepted
  CFM-03 fixtures; one bounded decision artifact, not parallel architecture.
- Steps: freeze principal/action/resource/context and authoritative attributes;
  compare existing code with OPA/Cedar on identical allow/deny/revocation/
  unavailable-provider cases; record deployment, distribution, license,
  maintenance, operational obligations and rollback/exit cost.
- Negatives: caller-supplied identity/attributes, unavailable engine, stale grant
  and remote content claiming permission.
- Acceptance: identical BT-required decisions and fail-closed behavior; retain
  authentication, approvals and enforcement ownership outside the engine.
- Non-goals: invent a policy language, choose a winner or deploy either engine.

### ST-06: Persistence/recovery decision before G03 implementation

**Owner:** bt-reuse-storage-recovery-evaluation; implementation stays bt-fix-g03.
**Status:** blocked on workload/durability objectives. **Requirements:**
SR-06/08/10; G03/G26.

- Owners/files: `bt_mvp/workspace_store.py`, persistence tests, architecture,
  runtime integration and execution-domain docs.
- Decide concurrency, retained audit/event semantics, allowable data loss and
  recovery time, migration/backup and operating owners.
- Steps: measure current snapshot baseline; inject interrupted write/restart;
  compare stdlib SQLite transactions before custom journaling or a service;
  measure latency/durability and document migration/restore/exit. Select an
  approach explicitly before changing the authoritative store.
- Negatives: partial write, crash between approval and side effect, restart
  after unknown publication, duplicate delivery and missing durable history.
- Acceptance: recovery/consistency evidence tied to exact artifacts; never
  describe an in-memory queue as durable audit.
- Conditional escalation: PostgreSQL/SQLAlchemy/Alembic require demonstrated
  multi-user/concurrency needs; Temporal requires accepted long-running timer/
  crash recovery needs beyond existing mechanisms.

### ST-07: Optional model/prompt evaluation harness

**Status:** blocked on dataset/rubric/export/budget. **Requirements:**
SR-01/06/09/10; G10/G26.

- Owners/files: evaluation docs, existing test owners, approved synthetic data
  and decision artifact.
- Steps: choose one measurable question; define independence/dissent/quality/
  latency and optional usage/cost rubric; compare current deterministic/manual
  work with Promptfoo or a smaller existing alternative; review artifacts and
  networking/export before running.
- Negatives: sensitive/unapproved inputs, default external export and model
  scores presented as hard authorization acceptance.
- Acceptance: versioned data/rubric, repeatable baseline, explicit budget and
  run approval. Deterministic schema/semantic/CFM gates remain mandatory.
- Dependency: G10 is required for token/cost comparisons, not for writing a
  qualitative proposal. No model-score security certification.

### SC-05: Native CLI eligibility, payload coverage and approval

**Status:** blocked on per-tool evidence/owner. **Requirements:** SR-01/02/03/04/06.

- Owners/files: inventory, native approval manifest, README, security/evaluation
  docs. Immediate launcher identity is an input, not eligibility approval.
- Steps: classify `copilot`/`twg` distribution and required/optional status;
  review source/release/license/maintenance; enumerate script interpreters and
  package payload separately from launcher bytes; verify configured identities;
  establish update/self-update, revocation and exit owners before enrollment.
- Negatives: approved launcher with unreviewed payload, unknown license,
  unreviewed auto-update or valid hash without owner approval.
- Acceptance: explicit per-tool eligibility/approval; no automatic trust
  enrollment or credential inspection; unknown evidence prevents approval.
- Non-goals: change native authentication, call providers or approve proprietary
  code merely because remote API use is authorized.

### Existing feedback tasks: retained ownership and acceptance

Each G item retains its existing `bt-fix-gNN` owner and requires its own approved
scope/regression evidence. These are not new framework implementation tasks.

| ID | Disposition and required acceptance |
|---|---|
| G01 | Refresh fix implemented separately in PR #38; this work does not claim it merged/deployed. |
| G02 | Remove derived HTML persistence/history work; reuse section digests only with sanitizer/config compatibility. Measure exact snapshot/parse paths and preserve rendered output. |
| G03 | Blocked on ST-06 choice; implement accepted persistence approach with crash/rollback/event durability, store migration and unknown-receipt preservation. |
| G04 | Parse publish inputs once/offload preparation; compare exact output and event-loop progress without weakening identity checks. |
| G05 | Cache/parallelize only safe independent reads; prove confirm-time permission, instruction and source revalidation remains current. |
| G06 | Already dispositioned as bounded slow-SSE behavior; no new fix/reopened gap. |
| G07 | Remove repeated prompt representations with size/evidence regression tests; preserve independent review inputs. |
| G08 | Decide synthesis budget/overflow; retain unresolved findings/dissent or refuse explicitly. Test overflow, not just happy path. |
| G09 | Decide section/version/open-finding relevance and independent-review rules; compare selected identities and exclusions, not counts. |
| G10 | ST-04 details the existing accounting owner; no duplicate budget service. |
| G11 | After G10/G13/G14, compare immutable authorized context/cache with current repeated context. Never substitute inaccessible references for evidence. |
| G12 | Decide authenticated principal, designated decision owner and external-write authority before production/multi-user expansion. |
| G13 | Specify authorized versioned delivery/reconstruction; do not put raw content in the intentionally content-free manifest. |
| G14 | ST-02 details the existing adapter/parity owner. |
| G15 | Add missing page-read timeout/regressions while preserving native seam. Verify actual CLI retry behavior before backoff. |
| G16 | Product decision for external inline/footer writes; require G12, idempotency, audience and stale-anchor acceptance before live writes. |
| G17 | Decide fidelity/opaque mapping/partial reads; qualify macros/unchanged nodes. IDs alone do not justify weakening fail-closed block mapping. |
| G18 | Decide URL/site policy; normalize only through host protections and test wrong-tenant/redirect cases. |
| G19 | Compare only agreed material metadata; test volatile extras and every retained race/version/identity invariant. |
| G20 | Decide persisted-digest compatibility before consolidation; prove old consumers/data remain interpretable, not merely equal new hashes. |
| G21 | Sanitized diagnostics must preserve unknown outcomes, no blind retries and no false success. |
| G22 | Replace URL token handling only under G12 session/transport design; test leakage without real credential logging. |
| G23 | After G12 bind preparations to authoritative identity; qualify one-use/expiry/eviction and decide persistence. |
| G24 | Advisory: identify a concrete ownership/behavior defect before dispatch refactoring; otherwise defer. |
| G25 | Correct stale canonical status; distinguish implemented, qualified, accepted and deferred outcomes. |
| G26 | Map accepted requirements to existing owners; ADRs only for actual accepted choices, not speculative services/documents. |
| G27 | Obtain owner acceptance/explicit deferrals before issue closure; merged drafts alone do not close milestones. |

### Deferred until a measured trigger is accepted

- Broker/outbox: identify a transactional-delivery invariant and measured
  failure; a broker alone supplies neither atomicity nor durability.
- Vector retrieval: demonstrate an unresolved relevance/quality problem against
  G09 baseline, including access/deletion/version semantics.
- Local inference: explicit user need plus runtime/model artifact/license
  eligibility; not implied by remote-service independence.
- LangGraph/Agents SDK: demonstrate graph behavior missing from current bounded
  workflow, replaced code and exit/ownership cost. No framework is preselected.
