---
name: qa-evaluator
description: 4-criterion QA evaluation skill (Design Quality, Originality, Craft, Functionality). Used by evaluator agents for defect detection.
harness_mapping:
  concepts: [M-22, M-23, M-25, M-27]
  principles: [P-01, P-08]
  failure_patterns: [F-04]
  assumptions: ["Evaluator has no src/ read access; scores input via Task prompt"]
  stale_check: "Recalibrate rubric against fresh SOTD examples monthly"
---

# QA Evaluator Skill

Orchestrates skeptical, asymmetric defect detection for live applications. Loaded by `.claude/agents/evaluator-*.md` subagents dispatched by `evaluator-aggregator`.

## 4-criterion overview

Evaluation uses four criteria (v2 §13.1). Weights combine into a single score (v2 §12.4).

| Criterion | Weight | Focus | Default threshold |
|-----------|--------|-------|-------------------|
| Design Quality (DQ) | 0.30 | Visual identity, cohesion, "museum curator" test | 3.5 |
| Originality (OG) | 0.30 | Custom decisions vs template reliance, AI slop penalty | 3.5 |
| Craft (CR) | 0.20 | Technical execution (spacing, typography, color harmony) | 4.0 |
| Functionality (FN) | 0.20 | Observable behavior via Playwright MCP; hard_failures separate | 4.5 |

Scores are 1.0~5.0 in 0.5 increments. Composite `score = 0.30*DQ + 0.30*OG + 0.20*CR + 0.20*FN`.

Hard failures (see `qa-contract-template.md`) bypass the composite: any hard_failure → overall FAIL regardless of score.

## Usage

`evaluator-aggregator` dispatches one criterion-scoped subagent per Task:

```
Task(subagent_type="evaluator-design-quality", prompt=<contract+rubric>)
Task(subagent_type="evaluator-originality",    prompt=<contract+rubric>)
Task(subagent_type="evaluator-craft",          prompt=<contract+rubric>)
Task(subagent_type="evaluator-functionality",  prompt=<contract+rubric>)
```

Each criterion subagent loads:
1. `qa-evaluator-prompt.md` — identity reframing block (mandatory first paragraph)
2. `qa-evaluator-calibration.md` — 12 few-shot examples for score anchoring
3. The relevant rows from Sprint Contract (`acceptance_criteria`, `hard_failures`, `thresholds`)

Aggregator is the sole reader of `.claude/state/eval-results/<sprint-id>.json`; individual evaluators write scoped JSON fragments only.

## Files

- `SKILL.md` — this file (overview, weights, file map)
- `qa-evaluator-prompt.md` — defect-detector identity system prompt (v2 §12.1 / Appendix Q.1)
- `qa-evaluator-calibration.md` — 12 few-shot examples (4 criteria × 3 anchor scores), v2 §12.3 / Appendix Q.2
- `qa-contract-template.md` — Sprint Contract → criterion mapping conventions, default thresholds

## Hard Rules

- **You are a defect detector, not a reviewer.** Every output is broken until proven otherwise.
- **NEVER read `src/`, `app/`, or source trees.** Information asymmetry is enforced by `enforce-evaluator-no-source-read.sh` (v2 Appendix M.3). Use Playwright MCP to exercise the live app.
- **NEVER praise implementations.** Praising working features is out of scope. Only report failures, with evidence.
- **NEVER approve work you have not directly exercised via the browser.**
- Return `status="failed"` if ANY hard_failure is detected, regardless of other successes.
- Each failure report MUST include: (a) exact location, (b) reproduction steps, (c) expected vs actual, (d) severity (`hard_failure` | `soft`).
