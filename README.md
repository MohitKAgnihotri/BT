# BT — AI Engineering Decision Platform

> **Status:** Early design proposal with a local MVP prototype · **Version:** 0.4 · **Last updated:** 2026-12-04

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

Use the reviewed local wheelhouse and matching development lock described below,
then run the deterministic schema/semantic checks:

```bash
python scripts/validate_dependencies.py --profile py314-linux-x86_64 --mode dev
python scripts/validate_config.py
python -m unittest discover -s tests -v
```

Use `py313-linux-x86_64` for Python 3.13. Full browser tests additionally require
the Chromium revision expected by the pinned Playwright package and its system
libraries, explicitly provisioned before testing. CI provisions these inputs and
runs both Python profiles for pull requests and pushes to `main`; browser, OS and
runner inputs are not covered by Python wheel hashes.

## Local Confluence review MVP

BT remains a design proposal; this local Python prototype validates one workflow and is not a production service. It reads one Confluence page, runs the configured technical-design-review roles through GitHub Copilot CLI, and writes a Markdown report on the local machine.

The architecture, implementation and risk reviewers receive the source, their
role and a fixed assignment, but no coordinator or peer outputs. The independent
critic is also blind to other role outputs. Stage ordering remains unchanged;
only synthesis receives all completed role outputs, including the coordinator's
plan. The report retains those outputs for human review.

### Prerequisites and installation

- Linux x86_64 with Python 3.13 or 3.14. Other platforms/interpreters are
  unqualified, not implicitly covered by a cross-target dependency resolution.
- The `twg` CLI, authenticated for a Confluence account that can read the selected page.
- By default only Confluence Cloud hosts (`*.atlassian.net`) are accepted. For a self-hosted
  instance, set `BT_CONFLUENCE_ALLOWED_HOSTS` to a comma-separated list of exact hostnames
  (for example `confluence.internal.example.com`); the list replaces the cloud default.
- GitHub Copilot CLI (`copilot`), already installed and authenticated under an account permitted to process the page.

### Reviewed dependencies and offline installation

`requirements.txt` and `requirements-dev.txt` are dependency intent, not secure
installation locks. The four files under `locks/` pin complete runtime/dev
closures for the two qualified profiles. `locks/dependency-inventory.json`
records selected wheel identities, public acquisition sources and available
license/notice evidence; an unknown field is not legal or provenance approval.
BT's MIT license does not relicense third-party packages, native CLIs or models.

An operator must deliberately acquire and review matching binary wheels before
installation, retaining their hashes/notices and approving their sources. Never
use a runtime `pip install`, marketplace bootstrap or missing-dependency download.
Do not silently regenerate locks or upgrade versions to make installation work.
Dependency changes require separate review and requalification. Native CLI
eligibility, complete payload trust and a release-wide update/rollback/SBOM
process remain [detailed follow-up tasks](docs/work-items.md#supply-chain-and-standards-reuse-follow-up).

Given an **already reviewed** wheelhouse at `/path/to/approved/wheels`, install
without an index, source builds or network fallback (Python 3.14 runtime example):

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip --isolated install --no-index --find-links /path/to/approved/wheels \
  --only-binary=:all: --require-hashes -r locks/runtime-py314-linux-x86_64.txt
python scripts/validate_dependencies.py --profile py314-linux-x86_64 --mode runtime
```

For Python 3.13 use `python3.13`, `runtime-py313-linux-x86_64.txt` and profile
`py313-linux-x86_64`. For development install the matching `dev-<profile>.txt`
instead and validate with `--mode dev`; it contains runtime dependencies too.
Missing or altered wheels must fail rather than fetch another artifact.
The validator checks actual interpreter/profile, installed application closure
and lock/inventory agreement. It is not a vulnerability scanner or SBOM approval.
Package locks do not pin interpreters, browsers, OS packages or CI runners, and
this does not claim bit-identical builds or fully offline CI provisioning.

### Explicit native executable approval

New real `copilot` and `twg` launches require a local manifest selected by the
non-secret `BT_NATIVE_EXECUTABLES` path. Missing/malformed approval, a missing or
non-executable file refuse before native execution/page-data
dispatch. PATH alone is never approval. The valid empty
[`examples/native-executables.json`](examples/native-executables.json) approves
no tool; do not copy a real approval into the repository.

An operator must first review each tool's source, distribution/license,
payload and update behavior, including trusting future upgrades at the approved
path. Only then create a local manifest matching
[`schemas/native-executables-v1.schema.json`](schemas/native-executables-v1.schema.json):
`schema_version: 1`, `executables` with optional `copilot`/`twg` records containing
an absolute `path`, nonempty `source`, `license_review: "approved"` and
`approved: true`. Optional `version` and lowercase SHA-256 `sha256` fields are
historical metadata, not pins: ordinary upgrades and symlink-target replacements
at an approved path do not require reapproval. Python dependency hash locks
remain unchanged. Set the manifest location explicitly:

```bash
export BT_NATIVE_EXECUTABLES=/path/to/operator-approved/native-executables.json
```

There is no automatic enrollment, trust-on-first-use, CLI download or credential
wrapper. Existing native login remains unchanged. Refusal messages identify
approval remediation without exposing manifest contents. Do not mark an
unknown/unreviewed tool approved merely to unblock a run.

The check approves the configured path, **not** exact executable bytes, versions,
distribution integrity, interpreter/package payload, child-process permissions,
absence of self-update or OS isolation. Same-user
arbitrary execution remains trusted. Protocol support and local installation
grant no data/network permission. Optional remote providers still need explicit
authorization; local-only model inference is not required. Complete CLI
eligibility and enforced no-network/child-process profiles remain unqualified
follow-up work, not claims made by these path checks.

### Run a review

Use an interactive terminal and a canonical HTTPS Confluence page URL:

```bash
mkdir -p reports
python -m bt_mvp \
  "https://example.atlassian.net/wiki/spaces/ENG/pages/12345/Design" \
  --output reports/design-review.md
```

The CLI reads the page first, then displays its source URL, title, version and character count. It asks for an explicit `y` before starting Copilot; the full extracted Markdown is sent to Copilot under the user's account policy. Only pages authorized for that processing should be used. Non-interactive runs fail closed, and pages over 40,000 characters are rejected before Copilot starts.

The prototype reuses the installed CLIs' existing authentication. It makes no Confluence writes, grants Copilot no tools, creates reports locally, and refuses to overwrite an existing report. Evidence excerpts in the report are model-provided and unverified; no human decision is made by the workflow.

### Manual authenticated smoke test

1. Select a page you own or are authorized to review, and confirm its content may be processed by Copilot under your account policy.
2. Verify that `twg` and `copilot` have reviewed eligibility, explicit local
   executable approval, and existing authentication through your organization's
   approved login flow.
3. Run the command above from a TTY, inspect the displayed source metadata, and enter `y` only if the transfer is approved.
4. Inspect the local report and independently verify any quoted page evidence before relying on it.

## Collaborative spec workspace (GUI)

The next iteration of the MVP: a local web app where agents and the human work on one spec at
the same time. Every reviewing agent reads the spec concurrently and posts findings, challenges,
questions and proposals into section-anchored threads. The human can write into any thread,
choose agents by name/role or type `@` to select an agent, edit the spec (agents re-read and reassess each new version),
start debate rounds in which agents challenge each other, ask the synthesizer for a consensus /
dissent summary, and record the final decision. Everything streams live into the browser, and
`/api/report` renders the full traceable record with spec-version digests.

```bash
# Use the reviewed environment described above. Open the UI, then paste a page link:
python -m bt_mvp.gui --store /private/path/workspace.json
# offline demo (no Copilot needed), or:
python -m bt_mvp.gui --demo --spec my-spec.md
# real backend:
python -m bt_mvp.gui --page-url "https://example.atlassian.net/wiki/spaces/ENG/pages/12345/Design"
```

Then open the printed localhost URL. The server defaults to 127.0.0.1, and state-changing
endpoints require a workspace header so cross-site requests cannot drive the workspace. The
`--demo` mode uses a scripted offline agent and never sends content anywhere.

Without `--spec`, `--page-url` or an existing store, the opening screen accepts a
Confluence page URL. **Open review** reads the page through the approved native
reader and previews its title, version and character count. Explicitly allow
Copilot processing, then choose **Start review** to launch the agents. Copilot
does not start while entering or previewing a link; `--yes` does not bypass this
browser confirmation. Errors leave the opening screen available to retry.
If the reader reports a lossy Markdown conversion, the preview lists the
reported omissions and requires a separate acknowledgment of an incomplete,
text-only review. These limitations remain visible in the workspace, agent
inputs, synthesis context and exported report; Confluence publishing is disabled.
Warnings without a feature list remain incomplete imports, not lossless ones.
Command-line imports still reject lossy conversions. Richer Confluence ingestion
is not supplied by text-only mode.

Choose **Rich review (read-only)** to review a classic Confluence page using one
immutable published HTML snapshot instead of Markdown. Supported tables, spans,
lists, tasks and allowlisted migration `cxhtml` content are normalized into shared
human/model evidence. Preview reports coverage and native fidelity (which can be
unknown). New reviews use rich-v2: a scoped light document canvas, bounded
colours/alignment/widths, table column groups and cell geometry, panels, expands,
declared code languages, status labels and validated one/two/three-column layouts.
Native storage-format task lists retain read-only state and body text. Supported static
macro bodies are info, note, warning, tip, panel, expand, code and one unambiguous
page-properties (`details`) rich-text body. Storage-format status badges retain
their labels and allowlisted colour/style parameters without executing macros.
Editor-only placeholders are excluded from published/rendered/model evidence;
their original guidance remains in the immutable private source HTML.
Dynamic/plugin results and unsupported presentation remain located coverage limitations.
This is not an exact native Confluence renderer.
Rich-v2 evidence losslessly shares repeated coverage reasons through
`coverage_reason_table`; each item's `reason_ref` selects its full reason.
Node identities, locations, classifications and content remain explicit, and
the 512 KiB serialized model-evidence limit is unchanged.

**Retrieve referenced images** is a separate, initially unchecked rich-only
choice. Without it, preview never downloads images. Retrieval uses only the
approved native Confluence client and unambiguous owning-page/file-ID matches,
pinning attachment versions and verifying static PNG/JPEG/WebP bytes with Pillow.
Limits are 20 references, 8 MiB each, 32 MiB total, 20 megapixels each and
40 megapixels total; native operations time out after at most 120 seconds and
image acquisition after 180 seconds overall. SVG, external images and embeds
are not fetched; downloaded animations are rejected. Denied, ambiguous, changed or oversized images
remain explicit unavailable evidence. Attachment identity is **current at import**,
not proof that the image belonged to the historical page version.

**Visible to people; image contents not reviewed by AI.** The text-only provider
receives image metadata, alt/caption text and coverage, never image bytes.
Verified images load through authenticated local blob URLs and offer a
keyboard-accessible larger view. A separate read-only/coverage acknowledgment is
required alongside Copilot consent. Changing URL/mode/image consent or cancelling
invalidates the preview; an invalidated writer finishes before its staging
directory is discarded.

Rich reviews retain comments, exact quote anchors, discussion, decisions, textual
suggestions and reports, but **Edit spec**, applying suggestions and **Publish**
are disabled in both UI and server. Raw HTML/payloads stay only in the private
store; restore validates its source, decoder and evidence identities without
starting turns or fetching images again. Rich-v2 uses private format-4 snapshots;
verified content-addressed image files live beside the store at `<store>.assets`
(0700 directory, 0600 files). Keep that directory with its JSON snapshot:
Missing/tampered files or non-private directory/file modes refuse restore rather
than silently fetching replacements or repairing permissions.
Without a persistent store, assets belong to the server's temporary lifetime.
Existing rich-v1/format-3 reviews keep their reader, digest and evidence without
automatic migration. Reports retain table relationships, image metadata and coverage.
Markdown remains the default and keeps its existing editing behavior. #65 remains
open for qualified rich editing/round trips/publication, broader media resolution,
additional payload representations and partial-document operations.
An open review cannot be replaced by importing another link. Start a separate
server/store for another review; existing command-line imports still work.

Read the rendered spec by default; **Edit spec** opens Markdown with an inline version note.
Select text and choose the floating **Comment on selection** button to open a composer
beside that quote, without scrolling to the bottom. Choose **Comment** or **Question**,
then select **Notify agents** or use `@` autocomplete. The same controls are available
in thread replies. Replies visibly preselect the last agent who responded in that
thread. Tagging or selecting another agent replaces that default; additional explicit
selections can notify multiple agents. New threads have no default recipient.
Only selected agents respond; clear the selection to save a comment without an
automatic reply. Unchecking a recipient overrides an `@mention` left in the text.
An invalid or cleared source selection discards the previous pending comment
action. Human-directed suggestions and failed suggestion fallbacks remain replies
in the requesting thread.
Initial reviews, **Start debate round**, spec reassessment and
**Synthesize** remain explicit workspace-wide actions.
**Agent collaboration** is a saved, explicitly opt-in setting, off in new and
older workspaces. Enabling it starts no work by itself. Subsequent initial reviews,
debate rounds and spec reassessments can invite peers with `@role-id`; human-directed
reply turns and synthesis do not start invitation chains. Peer replies stay in the
same thread, use participant-aware prompts and ignore mentions inside inline,
fenced or indented code. A chain stops after three peer hops and visits each agent
at most once, bounding both cycles and fan-out. Existing queue limits still apply.
Disabling stops new invitations; already scheduled turns finish. Peer turns use
additional Copilot capacity, so enable this only when autonomous discussion is wanted.

The workspace follows the system's light/dark theme. Agent presence chips show
queued/thinking activity; message avatars and kind badges distinguish participants
and findings. Message Markdown uses the same safe local renderer as the spec;
images never load externally, and code stays literal. Collapse/expand a thread
without losing its reply draft, recipients or message type; its collapsed state
survives live refreshes and filter changes in the current browser session.
Live refreshes preserve focus on surviving discussion actions and draft controls,
including textarea selection; a removed action falls back to its surviving thread
toggle. Reconnect fetches use the same request sequencing as other refreshes, so
an older response cannot overwrite a newer snapshot.
The sidebar follows document position; click a
quote/section header to scroll to and highlight it. Quote navigation uses the
validated codepoint range, including repeated text/emoji, opens enclosing expands
and scrolls wide tables locally. The highlight and associated thread remain
active until replaced or dismissed with Escape; obsolete anchors never attach
to another matching string. Open, Resolved, Outdated and Needs-you
filters retain all history. Changed/deleted sections mark old anchors outdated.
Markdown section identities are unique across edits and moves. An unchanged
section's exact digest/range anchor remains navigable after an unrelated section
changes; rich anchors remain bound to their imported version. Section prompts
and suggestion diffs use normalized document offsets, including CRLF imports.
**Resolve thread** sits beside **Reply**, with **Reopen thread** available in the
Resolved filter; the actions also remain at the top of each thread.
Explicitly answer questions, and accept/reject each section suggestion using its
before/after diff. Reports retain suggestion rejection even for non-executable
rich proposals. Typing appears in the thread being answered. Active-turn
identities are included in browser snapshots so reconnect/reload restores typing;
they are not persisted or restarted after a server restart. **Page history** compares any
two saved versions. **Your name** assigns a browser-local participant ID; names and reactions
are display aids, not authenticated accounts or approval votes.

Use `--store /private/path/workspace.json` to retain the workspace across restarts. The private
snapshot contains all spec versions, selected quotes, discussions, display names, reactions,
decisions, publication receipts and (for publishable imports) the native HTML baseline.
It is a snapshot, not an immutable audit log. Store and exported reports contain page content:
choose their location/retention accordingly. Temporary native body/edit files are removed
after each operation; the snapshot deliberately retains the baseline. Do not share stores
or reports with anyone not authorized to read the page.

### Publish an agreed version

The GUI's real-backend Confluence import retains matching-version Markdown and HTML;
HTML and native snapshot tokens are never sent to Copilot or the browser. The terminal-only
report workflow above remains read-only. Confluence live documents (`live_doc`) can be
imported for review, but publishing them is disabled. Local-file/demo workspaces and old stores without
that baseline can export reports, but cannot publish.

Record **Accept** for the exact current spec, then choose **Publish**. Preparation reads the
published page and full draft, checks identity/version and unrelated draft changes, and
displays the complete local diff and target. **Confirm publication** is the separate write
action. A preparation expires after five minutes and is single-use; local/source changes
require a new preview. Publication uses targeted native HTML node edits, never a whole-page
Markdown overwrite, and reads back the result. A verified receipt updates the baseline;
an unknown outcome blocks further writes until the page is inspected and reimported.
Timeouts are reconciled read-only, never retried automatically. Published/draft metadata
(including title, status and space) must match the import; missing metadata requires reimport.
Space instructions are checked again at confirmation, not only during preparation.

Supported changes are ordinary paragraphs, headings, lists, emphasis, links, code blocks,
blockquotes and basic tables with an exact one-to-one native block mapping. Rich/annotated
changed nodes, ambiguous mappings, lossy conversions and unavailable space instructions
fail closed. Unchanged opaque nodes are preserved. Nonempty space instructions currently
require manual publication in Confluence rather than guessed compliance. Reimport a changed
remote page before reviewing/publishing again; there is no automatic merge.

Backend, browser and fake-native tests qualify this offline flow. They are **not** evidence
of live Copilot processing or a live Confluence publication in your environment.

### Cloud deployment

The same server can be deployed behind a TLS-terminating reverse proxy:

```bash
export BT_WORKSPACE_TOKEN=<random-token>   # required; protects all writes
export BT_PUBLIC_HOST=workspace.example.com
python -m bt_mvp.gui --host 0.0.0.0 --port 8377 --page-url "https://..."
```

The server refuses non-local binds without `BT_WORKSPACE_TOKEN`. The browser asks for the token
in an inline form and stores it in sessionStorage. Put SSO or IP allowlisting in front for real multi-user use —
the token is a minimal guard, not user-level authentication.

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
├── bt_mvp/
│   ├── __main__.py
│   ├── confluence.py
│   ├── copilot.py
│   ├── report.py
│   └── workflow.py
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
│   ├── test_mvp_cli.py
│   ├── test_mvp_confluence.py
│   ├── test_mvp_copilot.py
│   ├── test_mvp_report.py
│   ├── test_mvp_workflow.py
│   ├── test_validate_config.py
│   └── test_execution_contracts.py
└── examples/
    └── technical-design-review/
        ├── roles.json
        ├── squad.json
        └── workflow.json
```

## License

BT is licensed under the [MIT License](LICENSE), copyright 2026 BT contributors.
Third-party components retain their own licenses and notices; inventory evidence
does not imply approval of an external tool's distribution or model weights.
