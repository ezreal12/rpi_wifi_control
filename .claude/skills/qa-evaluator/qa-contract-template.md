# Sprint Contract ↔ QA Evaluator Mapping

This document defines how a Sprint Contract (see `skills/sprint-contract/template.yaml`) is consumed by the qa-evaluator subagents. It establishes the explicit mapping rules so the Planner can draft contracts that the Evaluator can enforce unambiguously.

## Mapping conventions

### `acceptance_criteria` → criterion assignment

Each `acceptance_criteria` entry MUST declare a `criterion` field scoped to one of `design_quality | originality | craft | functionality`. The aggregator routes the entry to the matching evaluator subagent. Entries without `criterion` are rejected by the contract validator.

```yaml
acceptance_criteria:
  - id: AC-01
    criterion: functionality
    behavior: "User can submit signup with valid email + password"
    testable_behavior: "ac-01-signup-happy-path"
  - id: AC-07
    criterion: design_quality
    behavior: "Hero section passes museum-curator test (DQ >= 3.5)"
    testable_behavior: "ac-07-hero-visual-capture"
```

Routing rule: `criterion=design_quality` → `evaluator-design-quality` subagent, etc.

### `hard_failures` → overall FAIL regardless of score

`hard_failures` are boolean conditions that, if observed, force `status="failed"` on the aggregated result regardless of composite score. They are evaluated independently from the 1~5 rubric.

```yaml
hard_failures:
  - id: HF-01
    condition: "Any uncaught JavaScript exception in console during critical flow"
    severity: hard_failure
  - id: HF-02
    condition: "axe-core critical or serious violation on primary route"
    severity: hard_failure
  - id: HF-03
    condition: "Any acceptance_criteria with criterion=functionality scoring below 3.0"
    severity: hard_failure
```

Evaluator subagents emit `hard_failures_observed: [HF-01, ...]`; aggregator ORs the lists.

### `thresholds` → default minimum scores

Default thresholds (v2 §12.4 weights, v2 §13 definitions):

```yaml
thresholds:
  design_quality: 3.5
  originality: 3.5
  craft: 4.0
  functionality: 4.5
```

Rationale:
- **DQ / OG 3.5** — above "competent vernacular" (anchor 3 in calibration), demanding at least one intentional design risk.
- **CR 4.0** — Claude performs naturally well on craft; 4.0 raises the bar to ship-review quality.
- **FN 4.5** — functionality is load-bearing; near-ceiling threshold leaves only room for gracefully-handled rare edges.

Threshold overrides per sprint are allowed but MUST be documented in the Sprint Contract's `thresholds_rationale` field.

## PASS / FAIL decision

Aggregator computes:

```
overall_status = "failed" if (
  any(hard_failures_observed) OR
  DQ < thresholds.design_quality OR
  OG < thresholds.originality OR
  CR < thresholds.craft OR
  FN < thresholds.functionality
) else "passed"

composite_score = 0.30*DQ + 0.30*OG + 0.20*CR + 0.20*FN
```

`composite_score` is reported for trend analysis but does not override threshold-based FAIL.

## Writing the contract

The Planner drafts the contract using `skills/sprint-contract/template.yaml`, then this skill's conventions are applied. Reference example YAML (excerpt):

```yaml
sprint_id: sprint-042
status: agreed
features:
  - id: FEAT-01
    description: "User signup with email verification"
acceptance_criteria:
  - id: AC-01
    feature: FEAT-01
    criterion: functionality
    testable_behavior: "Submit valid email+password → receive verification mail within 30s"
  - id: AC-02
    feature: FEAT-01
    criterion: design_quality
    testable_behavior: "Signup card passes DQ >= 3.5 against calibration anchors"
hard_failures:
  - id: HF-01
    condition: "Uncaught JS exception on any signup route"
thresholds:
  design_quality: 3.5
  originality: 3.5
  craft: 4.0
  functionality: 4.5
```

## Cross-skill references

- `skills/sprint-contract/template.yaml` — authoritative contract YAML schema (v2 Appendix P).
- `qa-evaluator-prompt.md` — identity reframing system prompt injected into every evaluator subagent.
- `qa-evaluator-calibration.md` — 12 few-shot anchors for the 1~5 rubric.
- `.claude/hooks/enforce-evaluator-no-source-read.sh` (v2 Appendix M.3) — runtime enforcement of information asymmetry.
