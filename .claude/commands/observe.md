---
name: observe
description: Record an observation (friction, repeated mistake, process issue) to .claude/state/observations/.
harness_mapping:
  concepts: []  # TODO: map
  principles: []
  failure_patterns: []
  assumptions: []
  stale_check: "TODO: review"
---

Write to `.claude/state/observations/obs-$(date +%Y%m%d-%H%M%S).md`:
- ID: obs-<timestamp>
- Pattern: <user's observation>
- Context: <link to session/commit>
- Suggested response: <initial thought>

These observations accumulate for harness-auditor analysis.
