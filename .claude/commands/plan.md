---
name: plan
description: Invoke Planner agent to create Sprint Contract draft.
allowed-tools: [Task]
harness_mapping:
  concepts: []  # TODO: map
  principles: []
  failure_patterns: []
  assumptions: []
  stale_check: "TODO: review"
---

Use the Task tool to dispatch the `planner` agent with the user's product brief.

User brief: $ARGUMENTS

After planner completes:
1. Display the created Sprint Contract
2. Prompt user to proceed with Generator review (next: /generate)
