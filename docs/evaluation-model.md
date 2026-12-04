# Evaluation and reproducibility model

> Status: Proposed · Version: 0.2

## Evaluation layers

1. **Contract validity:** schema and semantic checks; hard gate.
2. **Policy compliance:** authorization, isolation, provenance and approval checks; hard gate.
3. **Task quality:** correctness, coverage, evidence quality, relevance, reasoning transparency and actionability.
4. **Synthesis quality:** faithful representation of sources, uncertainty, alternatives and dissent.
5. **Operational quality:** completion rate, latency, cost, retry rate, tool failures and human review effort.

A high aggregate score cannot compensate for a failed security or contract gate.

## Evaluation datasets

Each evaluation case has a stable ID/version, task prompt, input/context snapshot references and digests, expected scope, rubric, known hazards, source provenance, classification, license/usage constraints and reviewer adjudication. Keep a held-out set to reduce tuning leakage. Sensitive production data must not enter evaluation sets without explicit approval and lifecycle controls.

## Human adjudication

Record evaluator identity/type, rubric version, per-dimension score, evidence/rationale, disagreement and adjudication outcome. Model self-reported confidence is not ground truth. Use calibrated confidence only after comparison with reviewed outcomes.

## Reproducibility record

Capture task and configuration versions/digests; role/squad/workflow/schema versions; runtime/provider/model identifiers and versions where available; prompt/template digest; context manifest and source versions; tool adapter versions and call records; policy/authorization decisions; timestamps; budgets and usage; output digests; evaluation rubric and result.

Do not claim bit-for-bit reproducibility for nondeterministic or mutable hosted services. State which inputs can be replayed and which external dependencies may have changed.

## Release gates

Before promoting a role, workflow or runtime change:
- all schema and semantic tests pass;
- no critical policy or isolation regression is present;
- held-out quality is non-regressing against the agreed baseline, or an exception is explicitly accepted by the owner;
- material cost/latency changes are reported;
- failures, uncertainty and known limitations are visible;
- evaluation set and rubric versions are pinned.

Pilot success thresholds must be set from a measured baseline and user requirements, not invented in this design document.
