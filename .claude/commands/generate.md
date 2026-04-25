---
name: generate
description: Invoke Generator agent to implement an agreed Sprint Contract.
allowed-tools: [Task]
harness_mapping:
  concepts: []  # TODO: map
  principles: []
  failure_patterns: []
  assumptions: []
  stale_check: "TODO: review"
---

Precondition: A Sprint Contract with status="agreed" must exist in .claude/state/contracts/. The stop-if-no-contract.sh hook enforces this.

Use the Task tool to dispatch the `generator` agent.

Sprint ID: $ARGUMENTS

After generator completes:
1. Display progress.json updates
2. Prompt user to proceed with QA (next: /qa)
