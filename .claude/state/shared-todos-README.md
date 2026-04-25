# shared-todos.json — Agent Teams 수준 2 공유 TODO

v2 §9 매트릭스의 수준 2 (Agent Teams) 기반 장치. 여러 Claude 세션이 동일 프로젝트에서 작업할 때 TODO 경쟁을 차단.

## 포맷
`schemas/shared-todos.schema.json` Draft-07 준수.

## 구조
- `version`: 항상 "1.0"
- `owners`: 현재 활성 세션 + 에이전트 역할 + 하트비트
- `todos`: TODO 엔트리 (pending/locked/in_progress/completed/blocked)

## 락 규약
TODO 를 작업하려는 세션:
1. `status: pending` → `status: locked` + `owner_session: <id>` + `locked_at` 설정
2. 다른 세션은 동일 `owner_session` 이 아니면 수정 불가 (enforce-shared-todo-lock.sh 훅)
3. 작업 완료 → `status: completed`

## 하트비트
`owners[].last_heartbeat` 이 5분 이상 갱신 안 되면 TODO 자동 unlock (미구현, 수준 3에서 도입).

## 수준 3 (Team Agents)
tmux 기반 다중 Claude 풀 운영은 `docs/team-agents-reference.md` 참조.
