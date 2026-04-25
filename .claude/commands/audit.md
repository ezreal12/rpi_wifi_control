---
name: audit
description: Run v2 §22 compliance checklist across current project.
allowed-tools: [Bash, Read, Grep, Glob]
harness_mapping:
  concepts: [M-35, M-42]
  principles: [P-04]
  failure_patterns: [F-03]
  assumptions: ["harness-audit.sh exists at .claude/scripts/"]
  stale_check: "Revise when v2 compliance checklist (§22) updates"
---

Run `.claude/scripts/harness-audit.sh` (auto-installed by setup) and report:
1. CLAUDE.md line count + tokens (via measure-tokens.py)
2. Missing required agents/skills/hooks
3. Stale observations with no promotion after 6 months
4. Rules without obs ID comments
5. Template ↔ .claude/ drift detection

Output as markdown table with status (PASS/WARN/FAIL) per item.
