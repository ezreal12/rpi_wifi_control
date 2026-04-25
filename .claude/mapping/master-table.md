# Universal Harness Mapping Master Table

> v2 Appendix A. Concept → Device 매핑 마스터 테이블 (M-01 ~ M-45).
> 원본: `harness-engineering-archive-v2-2026-04-17/01-specification-v2/universal-harness-specification-v2.md` §부록 A.
> 이 테이블은 `.claude/` 아래의 모든 장치(Subagent, Hook, Skill, Slash, MCP, File, Tier)가 어떤 연구 근거/개념을 실현하는지 1:1 / 1:n / n:1 관계로 기록한다.

| Concept ID | Source | Device | Path | Relation | Notes |
|------------|--------|--------|------|----------|-------|
| M-01 | R01 §2.1 컨텍스트 불안 | Hooks, settings.json | `hooks.PreCompact` + `env.MAX_CONTEXT_TOKENS` | n:1 | Opus 4.6 이상 dead weight |
| M-02 | R01 §2.1 자기 평가 편향 | Subagent | `.claude/agents/evaluator.md` | 1:1 | 원칙 1 실현 |
| M-03 | R01 §3 Planner | Subagent | `.claude/agents/planner.md` | 1:1 | frontend-design skill 의존 |
| M-04 | R01 §3 Generator | Subagent | `.claude/agents/generator.md` | 1:1 | Sprint Contract 의존 |
| M-05 | R01 §3 Evaluator | Subagent + MCP | `.claude/agents/evaluator.md` + `mcpServers.playwright` | 1:n | 정보 비대칭 3중 강제 |
| M-06 | R03 §2.2 에이전트 통신 | Task 도구 + Files | Task 반환값 + `.claude/state/` | n:1 | §4.2 이분법 |
| M-07 | R03 §4 Sprint Contract | Files + Skill | `.claude/state/contracts/*.yaml` + `.claude/skills/sprint-contract/` | 1:n | 부록 P 템플릿 |
| M-08 | R01 §2.1 컨텍스트 리셋 | Hooks + Slash | `hooks.PreCompact` + `.claude/commands/reset.md` | n:1 | 대안: MAX_CONTEXT_TOKENS |
| M-09 | R01 §3 progress.txt | File | `.claude/state/progress.json` (JSON 포맷) | 1:1 | 부록 O 스키마 |
| M-10 | R01 §3 init.sh | Slash + Script | `.claude/commands/init.md` + `init.sh` | 1:n | 부록 N |
| M-11 | R01 §7.2 Frontend Design Skill | Skill | `.claude/skills/frontend-design/SKILL.md` | 1:1 | Planner `tools`에 등록 |
| M-12 | R01 §6.3 execute(name, input) | Task 도구 | `Task(subagent_type, prompt)` | 1:1 | SDK 매핑 |
| M-13 | R01 §7.1 Playwright MCP | MCP | `mcpServers.playwright` | 1:1 | Evaluator 전용 |
| M-14 | R02 §2.1 Ghostty 3카테고리 | CLAUDE.md 섹션 | `## Commands` / `## Directory Structure` / `## Issue and PR Guidelines` | n:1 | 소규모 프로젝트용 |
| M-15 | R02 §3.4 Progressive Disclosure | Skills 동적 로드 | `SKILL.md` frontmatter `description` | 1:1 | 트리거 동사 |
| M-16 | R02 §6.2 관찰 기반 작성 | Hooks + Slash + File | `hooks.PostToolUse` + `.claude/commands/observe.md` + `.claude/state/observations/` | 1:n | 원칙 3 |
| M-17 | R02 §6.1 Tier 3 Reference Files | File | `agent_docs/*.md` (Skills와 구분) | 1:1 | 명시 Read만 |
| M-18 | R02 §6.2 린터 위임 | Hooks | `hooks.PostToolUse` 린트 자동 실행 | n:1 | 원칙 9 |
| M-19 | R02 §4.2 OpenAI 6항목 | CLAUDE.md 섹션 | `## Repo Layout` ~ `## Definition of Done` | n:1 | 중/대규모용 |
| M-20 | R03 §2.1 GAN 적대 긴장 | Subagent 격리 | 각 Subagent 독립 컨텍스트 윈도우 | 1:1 | Claude Code 자동 |
| M-21 | R03 §2.2 파일 기반 통신 | Files + Task 도구 | `.claude/state/` + Task 반환값 | n:1 | §4.2 이분법 |
| M-22 | R03 §3.3 정보 비대칭 | Subagent tools + permissions + Hooks | 3중 강제 | 1:n | §10.5 |
| M-23 | R03 §7.1 퓨샷 캘리브레이션 | Skill | `.claude/skills/qa-evaluator/qa-evaluator-calibration.md` | 1:1 | 12 예시 |
| M-24 | R03 §7.1 평가자 튜닝 4단계 | Slash + Hooks | `/audit-evaluator` + `hooks.PostToolUse` 로그 저장 | n:1 | §12.2 |
| M-25 | R03 §7.4 정체성 재프레이밍 | Subagent 본문 | `.claude/agents/evaluator.md` 첫 단락 | 1:1 | 부록 Q.1 |
| M-26 | R03 §3.2 하드 임계값 | File + Hooks | Sprint Contract YAML `hard_failures` + `hooks.PostToolUse` | n:1 | 즉시 실패 |
| M-27 | R03 §6 디자인 4기준 병렬 | Subagent 4종 + Task 병렬 | `.claude/agents/evaluator-*.md` 4파일 | 1:n | §10.6 |
| M-28 | R03 §7.2 4-파일 스킬 패키지 | Skill | `.claude/skills/qa-evaluator/` 4파일 | 1:n | 부록 L |
| M-29 | R03 §7.3 멀티 에이전트 3수준 | Task / 다중 세션 / tmux | §9 매트릭스 | n:1 | 수준별 매핑 |
| M-30 | R03 §4.5 협상 7단계 | Files + Subagent | `.claude/state/contracts/<id>.draft-*.yaml` | 1:n | §11.3 |
| M-31 | R03 §4.4 27개 검증 기준 | File 구조 | Sprint Contract YAML `acceptance_criteria: [...]` | 1:1 | feature당 3+ |
| M-32 | R03 §7.3 Sub-agent 반환 | Task 반환값 | `Task → String` JSON 포맷 | 1:1 | §4.3 |
| M-33 | R03 §7.3 Agent Teams | 다중 세션 + File | `.claude/state/shared-todos.json` | n:1 | 수준 2 |
| M-34 | R03 §7.3 Team Agents | tmux + 외부 스크립트 | `init.sh`의 `tmux new-session ...` | n:1 | 수준 3 |
| M-35 | R04 §1.3 사이버네틱스 | 원칙 체계 | 피드백 루프 3수준 (§14.1) | 1:n | 이론 기반 |
| M-36 | R04 §3.2 4단계 실패 인코딩 | Hooks + Agents + MCP | §8.1 × 매핑 | 1:n | 승급 자동 기록 |
| M-37 | R04 §3.3 taste invariants | Hooks | `hooks.PreToolUse` 5종 린트 (부록 R) | 1:n | §8.3 |
| M-38 | R04 §3.3 교정 지시 주입 | Hooks JSON 출력 | `{"decision": "block", "reason": "..."}` | 1:1 | §8.4 |
| M-39 | R04 §4.3 3-수준 피드백 | Hooks + Files + Slash | §14.1 매핑 | n:1 | 수준별 장치 |
| M-40 | R04 §3.4 자기 개선 제안 | Subagent + Hooks + File | `harness-auditor.md` + `proposals/` + 편집 차단 훅 | 1:n | §14.2 |
| M-41 | R04 §8.2 wake(sessionId) | Slash + CLI | `/wake` + `claude --resume` | n:1 | §14.4 |
| M-42 | R04 §6.4 3~4 세션 한계 | statusLine + Hooks | `.claude/settings.json` `statusLine` 표시 | 1:n | 운영 한계 |
| M-43 | R04 §8 Managed Agents SDK | Task 도구 | §18.1 1:1 매핑 | 1:1 | 인터페이스 안정 |
| M-44 | R05 §3 Tier 계층 | 3개 CLAUDE.md | `~/.claude/CLAUDE.md` + `<project>/CLAUDE.md` + `.claude/skills/` | 1:n | §2.1 |
| M-45 | R05 §7 55줄 참조 구현 | 부록 J | 2종 초안 본문 수록 | 1:1 | 부록 J (Ghostty-style) |
