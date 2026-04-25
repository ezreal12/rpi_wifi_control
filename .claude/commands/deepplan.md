---
description: Deep Plan — 로컬 멀티 에이전트 딥 플래닝 (ultraplan의 로컬 등가물). 3 Explorer 병렬 + Critic 순차 + 5-section MD 산출.
---

Invoke the `deepplan` skill to produce a thorough, multi-agent implementation plan for the goal below.

**User goal:** $ARGUMENTS

Workflow:
1. Invoke `Skill(deepplan)` to load the deepplan skill.
2. Pass the user goal above as the planning target.
3. Follow the skill's 4-stage orchestration flow exactly:
   - Stage 1: dispatch 3 parallel Specialist Explorers (Architecture / File Discovery / Risk) in a single message.
   - Stage 2: synthesize findings in the Main Agent (no subagent).
   - Stage 3: spawn a single sequential Critic agent.
   - Stage 4: incorporate critique, save to `docs/plans/YYYY-MM-DD-<topic>-deepplan.md`, and stop for user approval.
4. Do NOT auto-invoke `executing-plans` — the skill ends at approval.

Report the saved plan file path to the user and explicitly indicate the skill is awaiting their review.
