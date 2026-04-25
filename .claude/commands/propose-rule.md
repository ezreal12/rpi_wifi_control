---
name: propose-rule
description: Manually trigger harness-auditor to create a CLAUDE.md/rules update proposal.
allowed-tools: [Task]
harness_mapping:
  concepts: []  # TODO: map
  principles: []
  failure_patterns: []
  assumptions: []
  stale_check: "TODO: review"
---

Dispatch the harness-auditor agent. Context: $ARGUMENTS

After proposal is written:
1. Show proposal diff
2. Prompt for human review and optional acceptance
