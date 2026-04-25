---
name: sprint-contract
description: Create, negotiate, and enforce Sprint Contracts between Planner, Generator, and Evaluator agents. Use whenever starting a new sprint or iterating on acceptance criteria.
harness_mapping:
  concepts: [M-07, M-20, M-21]
  principles: [P-01, P-03]
  failure_patterns: [F-02]
  assumptions: ["stop-if-no-contract.sh blocks Generator without status=agreed"]
  stale_check: "Re-evaluate need for formal contracts after Opus 4.7+ (Opus 4.6 simplified sprint concept)"
---

# Sprint Contract Skill

## When to use
- Starting new sprint (Planner produces draft)
- Generator reviews Planner's draft
- Evaluator verifies acceptance criteria completeness
- Any 3-agent negotiation round

## 5-element structure (v2 §11.2)
1. **features** — what to build (10~16 items)
2. **testable_behaviors** — observable actions (≥3 per feature)
3. **acceptance_criteria** — pass/fail conditions (27+ total)
4. **hard_failures** — must-not-happen (any → overall FAIL)
5. **thresholds** — QA score minimums (DQ 3.5, OG 3.5, CR 4.0, FN 4.5)

## 7-step negotiation protocol (v2 §11.3)
1. Planner drafts (status: draft)
2. Generator reviews → proposes changes
3. Evaluator reviews → proposes changes
4. Planner merges (status: draft_v2)
5. Second review round
6. All agree → status: agreed
7. Hooks enforce (stop-if-no-contract.sh activates)

## Template
See `template.yaml` in this skill directory.

## Protocol details
See `negotiation-protocol.md`.
