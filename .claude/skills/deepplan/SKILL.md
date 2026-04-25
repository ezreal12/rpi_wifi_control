---
name: deepplan
description: Use when the user invokes /deepplan or requests a thorough implementation plan for a non-trivial change (service migration, cross-file refactor, architecture decision, high-risk rollout) — runs a local 4-stage multi-agent pipeline (3 parallel Specialist Explorers + Main Agent Synthesis + sequential Critic) that replicates Claude Code's cloud ultraplan Deep Plan variant without any cloud dependency, producing a 5-section markdown plan (Summary/Files/Steps/Testing/Risks) with conditional Mermaid diagrams saved under docs/plans/
---

# Deepplan — Local Multi-Agent Deep Planning

## Overview

Replicate Claude Code's `/ultraplan` Deep Plan variant entirely on the local machine. Dispatch three Specialist Explorers in parallel, synthesize their findings in the Main Agent, critique the draft via a sequential Critic agent, then save a 5-section plan markdown. No cloud session, no GitHub snapshot, no teleport.

Core principle: **depth comes from parallel specialist exploration + adversarial critique, not from model size.**

## When to Use

- User runs `/deepplan <goal>` or explicitly asks for a deep / multi-agent / ultra plan.
- Goal is non-trivial: cross-file refactor, service migration, architecture decision, compliance-driven change, high-risk rollout.
- User needs a reviewable artifact before implementation, not just a chat explanation.

## When NOT to Use

- Small single-file change — use plain conversation or `brainstorming`.
- Config tweak or one-liner — the pipeline overhead is wasted.
- Debugging existing failure — use `systematic-debugging` / `root-cause-tracing` instead.
- User wants both plan AND immediate implementation — this skill stops at plan approval; chain to `executing-plans` manually.

## The 4-Stage Pipeline (불변)

```
Stage 1: Parallel Explorer dispatch  (3 × Task in a SINGLE message)
Stage 2: Main Agent synthesis          (no subagent)
Stage 3: Sequential Critic              (1 × Task after synthesis)
Stage 4: Incorporate critique + save plan file + stop for approval
```

### Stage 1 — Dispatch Three Parallel Explorers

Dispatch the three Specialist Explorers **in a single message** using parallel Task calls. Sequential dispatch breaks the parallelism guarantee.

| Role | subagent_type | thoroughness | Prompt source |
|------|---------------|--------------|---------------|
| Architecture | `Explore` | very thorough | `references/explorer-prompts.md` §1 |
| File Discovery | `Explore` | medium | `references/explorer-prompts.md` §2 |
| Risk | `general-purpose` | — | `references/explorer-prompts.md` §3 |

Load `references/explorer-prompts.md` before dispatching. Substitute the user goal into each prompt's `<USER_GOAL>` placeholder.

Follow `dispatching-parallel-agents` skill pattern: three Task calls in one assistant message block.

### Stage 2 — Main Agent Synthesis (No Subagent)

Receive the three Explorer reports. Synthesize directly in the Main Agent context. Do NOT delegate synthesis to another subagent — the leaked ultraplan prompt specifies synthesis happens in the orchestrator.

**MANDATORY Pre-Synthesis Verification** — before writing ANY draft content, the Main Agent MUST execute the checklist in `references/synthesis-checklist.md`. This checklist is non-optional and covers:

1. **Project-rule pre-load** — read `CLAUDE.md` + `MEMORY.md` + every `.claude/rules/always-loaded/*.md` in the repo root. Extract any build-command / path / forbidden-command rules. These rules trump any Specialist suggestion.
2. **Numeric & list ground-truth** — for every count, enumeration, or exhaustive list the draft will contain (tool lists, provider lists, file counts, "N tools", "M providers"), run an actual `ls` / `Glob` / `Grep` and record the real value. **Never invent or round numbers.** If the draft says "N tools", N must equal the output of a verified command.
3. **Superset reconciliation** — when Specialists report different lists for the same category (e.g., providers, files, tools), the default is the **union (superset)** — then prune by actual verification. Never silently take the shorter list.
4. **Path-prefix normalization** — if the repo is a monorepo / multi-extension workspace, establish the canonical path prefix via `ls` at project root and rewrite every Specialist-reported path that is missing or inconsistent with that prefix.
5. **Conflict verification (existing rule)** — direct Grep/Read for any conflicting claim between Specialists before incorporating either version.

Produce a draft conforming to the 5-section template in `references/plan-template.md`:
1. Summary
2. Files
3. Implementation Steps
4. Testing
5. Risks

Apply the Mermaid/ASCII conditional rule from `references/plan-template.md` — include a diagram only when structural dependencies exist; skip it for linear changes.

**Every numeric claim, exhaustive list, and command in the draft must be traceable to one of the verification steps above.** If you cannot produce a trace, do not put the claim in the draft.

### Stage 3 — Sequential Critic

After synthesis completes, spawn a single Critic agent (Task, `general-purpose`) using the full prompt in `references/critic-prompt.md`. The Critic receives the draft plan and the original user goal.

The Critic is invoked **once** — no iterative critique loops. This matches the leaked prompt's single `a critique agent` phrasing and prevents cost / loop hazards.

### Stage 4 — Incorporate & Save

Route on the Critic's Verdict:

| Verdict | Action |
|---------|--------|
| PASS | Save draft unchanged |
| REVISE | Main Agent fixes each Critical Issue directly (may re-call one Specialist if information gap). Save the revised plan. Do NOT re-invoke Critic. |
| BLOCK | Abort save. Report the fundamental gap to the user and end the skill. |

Save path: `docs/plans/YYYY-MM-DD-<topic>-deepplan.md`. Derive `<topic>` per the slug rule in `references/plan-template.md`.

After saving, report the path to the user and STOP. Do not auto-invoke `executing-plans`. The user decides when to implement.

## Revision Loop (User-Initiated)

After the plan file is saved, the user may request revisions using natural language section references (no anchor IDs required):

- `"Risks 섹션 다시 — 동시성 이슈 추가"` → re-invoke Risk Specialist with augmented prompt, regenerate Risks section, re-save
- `"Files 목록에 tests/config.ts 누락"` → re-invoke File Discovery Specialist, update Files section
- `"전체 리비전"` → re-run Stage 1–4 from scratch

Partial regenerations modify only the affected section. The saved file is overwritten in place. No separate revision metadata — the file on disk is always the authoritative latest version.

## Slash Command Integration

Users typically invoke this skill via `/deepplan <goal>`, defined at `.claude/commands/deepplan.md`. The slash command passes the `ARGUMENTS` variable (dollar-prefixed in the command file) as the goal. The skill can also be invoked directly via `Skill(deepplan)`.

## Failure Handling

- Specialist fails → retry once → if still fails, proceed with partial findings and include a warning in the plan's Summary.
- ≥2 Specialists fail → abort and report to user.
- Critic fails twice → save draft unchanged with an `⚠️ Critic review unavailable` warning.
- File write fails → print the full plan inline and instruct the user to save manually.

## Reference Files

- `references/explorer-prompts.md` — Architecture / File Discovery / Risk Specialist prompts (load before Stage 1)
- `references/synthesis-checklist.md` — Pre-synthesis verification checklist (load and EXECUTE before Stage 2 drafting)
- `references/critic-prompt.md` — Critic agent prompt + verdict handling (load before Stage 3)
- `references/plan-template.md` — 5-section schema + Mermaid rules + slug derivation + evidence-required rule (load before Stage 2 and Stage 4)

## Key Constraints

- Stage 1 MUST be parallel (single message, three Task calls).
- Stage 2 synthesis MUST stay in Main Agent — no subagent delegation.
- Stage 3 Critic is sequential and single-shot.
- Stage 4 MUST stop at save — never auto-execute the plan.
- Every Specialist / Critic prompt includes the `using-superpowers` check (CLAUDE.md project rule).
- No `WebSearch` / `WebFetch` — if web research needed, use `mcp__tavily__` only (CLAUDE.md project rule).

## Verification Before Completion

Before declaring the skill invocation complete, confirm:
- 5 sections present in the saved file
- Mermaid diagram included iff structural change exists
- File path matches `docs/plans/YYYY-MM-DD-<topic>-deepplan.md`
- User notified with the path and explicit "awaiting approval" message
- No implementation started
