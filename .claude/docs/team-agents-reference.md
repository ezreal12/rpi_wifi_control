# Agent Teams Level 3 — Reference Guide

> **이 문서는 템플릿이 아닌 참조(reference) 자료입니다.**
> 실제 tmux 자동화 스크립트는 프로젝트별로 구현해야 하며,
> `setup-claude-env.sh` 가 설치하는 것은 본 가이드 문서 자체에 한합니다.
> 아래 패턴을 복사·수정하여 각 프로젝트 환경에 맞게 적용하시기 바랍니다.

---

## §1. 개념 — 3-Level Agent 매트릭스

v2 §9.3 (Agent Levels Matrix) 에서 정의한 3단계 구조를 요약하면 다음과 같습니다.

| 레벨 | 명칭 | 실행 단위 | 공유 자원 | 대표 스킬/도구 |
|------|------|----------|----------|--------------|
| 1 | Sub-agents | 단일 Claude 세션 내부의 Task 호출 | 호출자 세션 메모리 | `Task` 도구, `dispatching-parallel-agents` |
| 2 | Agent Teams | 동일 호스트의 다중 Claude 프로세스 (같은 워크트리) | 파일시스템, `state/shared-todos.json` | `subagent-driven-development`, worktree 분리 |
| 3 | **Team Agents** | **tmux pane 당 독립 Claude CLI 세션** | `shared-todos.json` + 파일 락 + 하트비트 | tmux, `enforce-shared-todo-lock.sh` |

본 가이드는 **Level 3 (Team Agents)** 에 한정된 참조 자료입니다.

---

## §2. Team Agents 정의

Level 3 는 **tmux pane 당 Claude CLI 세션 1개** 를 띄우고,
N 개의 pane 이 동일한 `state/shared-todos.json` 을 바라보며 TODO 를 경합적으로 처리하는 패턴입니다.

핵심 요건:

1. 각 pane 은 독립된 Claude 프로세스 — OS 수준에서 격리
2. 공유 TODO 는 `state/shared-todos.json` 하나 — 파일 락으로 동시 쓰기 방지
3. 각 에이전트는 작업 시작 시 자신의 `session_id` 로 entry 를 `locked` 상태로 전이
4. 작업 종료 또는 타임아웃 시 `released` 로 복원 — 다른 pane 이 재시도 가능

이 패턴은 동일 저장소에 대해 여러 Claude 가 동시에 코드 생성을 시도할 때 필요한
**동시성 제어** 를 파일 기반으로 해결합니다.

---

## §3. 벤치마크 사례 — OpenAI Codex

OpenAI 의 Codex 에이전트는 **일일 1,500 PR** 이라는 처리량을 보고한 바 있습니다 (Cognition AI, 2025 발표 인용).
해당 수준의 병렬성을 달성하려면 단일 Claude 세션만으로는 불가능하며,
아래와 같은 설계가 필수적입니다.

- 다중 프로세스(pane/container) 에서 에이전트 병렬 실행
- 공유 TODO 큐 + 락 기반 분배
- 실패·중단 세션의 자동 회수 (하트비트)
- PR 간 충돌 감지 및 자동 rebase/merge 정책

Level 3 Team Agents 는 이 설계의 **최소 구현체** 를 로컬 tmux 환경에서 재현합니다.

---

## §4. 최소 구현 패턴 — `tmux-new-team.sh`

아래는 **예시** 스크립트입니다. `setup-claude-env.sh` 가 설치하지 **않습니다**.
프로젝트별로 복사·수정하여 사용하십시오.

```bash
#!/bin/bash
# Example: Launch N Claude sessions in tmux panes for Level 3 team operation.
# NOT installed by setup-claude-env.sh — adapt per project.
set -e
TEAM_SIZE="${1:-3}"
SESSION_NAME="claude-team-$(date +%s)"

tmux new-session -d -s "$SESSION_NAME"
for i in $(seq 1 "$TEAM_SIZE"); do
  [ "$i" -gt 1 ] && tmux split-window -t "$SESSION_NAME"
  tmux send-keys -t "$SESSION_NAME.$((i-1))" "claude --agent-role=generator-$i" C-m
done
tmux select-layout -t "$SESSION_NAME" tiled
tmux attach-session -t "$SESSION_NAME"
```

사용 예:

```bash
# 3개 pane 에 각각 generator-1/2/3 역할의 Claude 세션 실행
./tmux-new-team.sh 3
```

각 pane 은 기동 직후 `state/shared-todos.json` 에서 `status=pending` entry 를
선점(claim) 하고, 자신의 `session_id` 를 `owner_session` 에 기록합니다.

---

## §5. `shared-todos.json` 락 규약 요약

상세 규격은 `state/shared-todos-README.md` 를 참조하십시오. 요약:

1. **Pending → Locked** 전이만 초기 claim 으로 허용
2. `owner_session` 과 현재 pane 의 `session_id` 가 일치해야 `Edit|Write` 허용
3. 불일치 시 `enforce-shared-todo-lock.sh` hook 이 Pre-tool 단계에서 block
4. 작업 종료 시 `Locked → Released` 로 복원, 실패 시 `Failed` 로 남기고 다음 pane 이 재시도
5. 모든 전이는 `state/audit/shared-todos-transitions.log` 에 append-only 로 기록

이 규약은 tmux 외부(CI, 다른 워크트리)에서도 동일하게 적용됩니다.

---

## §6. 하트비트 & 자동 unlock (향후 개선 영역)

현재 구현에서는 pane 가 비정상 종료된 경우 `locked` entry 가 그대로 남을 수 있습니다.
향후 개선 로드맵:

- 각 pane 이 N초 주기로 `state/heartbeats/<session_id>.json` 갱신
- 감시 프로세스(또는 Stop hook) 가 stale 하트비트 감지 시 entry 를 `released` 로 강제 복귀
- 복귀 시 `audit/shared-todos-transitions.log` 에 `reason=heartbeat_timeout` 기록

**본 항목은 현재 미구현 상태입니다.** 참조 설계만 제공합니다.

---

## §7. 주의사항

Level 3 도입 전 반드시 검토해야 할 리스크:

1. **토큰 비용**: N pane = N 배 토큰 — 평균 동시 실행 pane 수 × 세션당 평균 토큰을 사전 산정
2. **동시 실행 리소스**: 로컬 CPU/RAM 한계, MCP 서버(특히 Chrome DevTools) 동시 접속 한계
3. **Conflict resolution**: 같은 파일을 여러 pane 이 수정할 경우 — `git worktree` 분리 또는 파일 범위 분할 필수
4. **관측 가능성**: pane 별 로그가 분산되므로 `state/audit/` 집계 필수
5. **Abort 시나리오**: `tmux kill-session` 한 번에 모든 pane 종료 — 진행 중 작업의 rollback 정책 필요

---

## §8. 관련 링크

- `state/shared-todos-README.md` — 공유 TODO 파일 포맷 & 전이 규칙
- `hooks/enforce-shared-todo-lock.sh` — PreToolUse 락 강제 hook
- v2 §9.3 (Agent Levels Matrix) — 3단계 에이전트 구조 정의
- v2 §9 전반 — 에이전트 운용 원칙

---

*본 문서는 Level 3 Team Agents 운용의 참조 가이드이며, 실제 tmux 자동화·스크립트·
하트비트 데몬 등은 프로젝트별로 구현·운영해야 합니다.*
