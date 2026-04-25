---
name: wake
description: Resume previous session state from .claude/state/sessions/.
allowed-tools: [Read, Bash]
harness_mapping:
  concepts: [M-04]
  principles: [P-02]
  failure_patterns: []
  assumptions: [".claude/state/sessions/ maintained by session-start/end hooks"]
  stale_check: "Update after session state schema changes"
---

Read `.claude/state/progress.json` and `.claude/state/sessions/latest.md`.
Display:
- Current sprint + status
- Last commit
- Outstanding blockers
- Next suggested action

Then load the session context into current working memory.
