# Sprint Contract Negotiation Protocol (v2 §11.3)

This document details the 7-step negotiation protocol that brings a Sprint
Contract from a blank YAML to an enforceable `status: agreed` artifact. Each
step enumerates its trigger, responsible agent, YAML field mutations, and
completion condition. Steps MUST execute in order; `stop-if-no-contract.sh`
blocks the Generator until Step 6 publishes `status: agreed`.

## Step 1 — Planner Drafts

- Trigger: A new sprint begins (user request or sprint-start hook).
- Responsible agent: Planner.
- YAML field changes: `sprint_id` set, `status: draft`, `features[]`
  populated (10–16 items) with ≥3 `testable_behaviors` and ≥3
  `acceptance_criteria` each. `hard_failures[]`, `thresholds{}`, and
  `negotiation_history[0]` (round 1, planner, action draft) filled.
- Completion: YAML parses, totals ≥27 acceptance criteria, file
  committed.

## Step 2 — Generator Reviews

- Trigger: Planner publishes `status: draft`.
- Responsible agent: Generator.
- YAML field changes: Generator appends `negotiation_history[]` entry
  (round 1, agent generator, action review) with proposed `changes[]`
  (ambiguous behaviors, missing acceptance criteria, infeasible scope).
- Completion: Every feature has at least one feasibility note or an
  explicit "no objection" entry.

## Step 3 — Evaluator Reviews

- Trigger: Generator completes its review entry.
- Responsible agent: Evaluator.
- YAML field changes: Evaluator appends `negotiation_history[]` entry
  (round 1, agent evaluator, action review) with `changes[]` focused on
  measurable criteria, `hard_failures[]` additions, and `thresholds{}`
  challenges (DQ/OG/CR/FN).
- Completion: Each acceptance criterion is verifiable via UI, API, or
  artifact inspection; coverage documented.

## Step 4 — Planner Merges (draft_v2)

- Trigger: Both Generator and Evaluator reviews are present.
- Responsible agent: Planner.
- YAML field changes: Planner reconciles proposed `changes[]`, rewrites
  `features[]`, updates `hard_failures[]` and `thresholds{}`, flips
  `status: draft_v2`, appends `negotiation_history[]` entry (round 2,
  agent planner, action merge) with per-change resolutions.
- Completion: No unresolved change from Step 2 or Step 3 remains; YAML
  still parses and totals satisfy Step 1 minimums.

## Step 5 — Second Review Round

- Trigger: `status: draft_v2` published.
- Responsible agents: Generator, then Evaluator.
- YAML field changes: Each appends round 2 review entries in
  `negotiation_history[]` with either `changes: []` (accept) or a short
  residual list. `app_url` is populated by the Generator once a
  deployable preview exists so the Evaluator can plan verification.
- Completion: Both round 2 entries carry `changes: []` or a shared note
  accepting the residual items.

## Step 6 — All Agree

- Trigger: Step 5 closes with no unresolved changes.
- Responsible agent: Planner (authoritative writer).
- YAML field changes: `status: agreed`, append final
  `negotiation_history[]` entry (agent planner, action agree) recording
  the commit hash and timestamp.
- Completion: Contract is immutable except for recorded amendments; the
  Evaluator's thresholds become enforcement gates.

## Step 7 — Hooks Enforce

- Trigger: Any Generator or Evaluator invocation after Step 6.
- Responsible agent: Harness hooks (`stop-if-no-contract.sh`).
- YAML field changes: None — hooks read `status` and reject work when it
  is not `agreed`, or when `hard_failures[]` and `thresholds{}` drift
  from the frozen artifact.
- Completion: Sprint executes strictly against the agreed contract;
  violations surface as hook blocks rather than silent drift.
