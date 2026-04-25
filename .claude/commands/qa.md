---
name: qa
description: Invoke evaluator-aggregator to run 4-criterion parallel QA evaluation.
allowed-tools: [Task]
harness_mapping:
  concepts: []  # TODO: map
  principles: []
  failure_patterns: []
  assumptions: []
  stale_check: "TODO: review"
---

Use the Task tool to dispatch the `evaluator-aggregator` agent. The aggregator will internally dispatch 4 criterion evaluators (design-quality, originality, craft, functionality) in parallel and merge scores.

Sprint ID: $ARGUMENTS

Aggregator is the SINGLE entry point — never dispatch criterion evaluators directly.

After qa completes:
1. Display merged score + hard_failures flags
2. If overall PASS: prompt user to proceed with deployment
3. If FAIL: show specific failures with evidence paths in .claude/state/eval-logs/
