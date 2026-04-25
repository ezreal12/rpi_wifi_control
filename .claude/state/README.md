# .claude/state/ — File-based Communication Protocol

v2 §4 표준 경로. 모든 에이전트 간 통신은 이 디렉토리를 통한다.

## 구조
- `progress.json` — 전체 진행 상태 (update-progress-json.sh 훅이 갱신)
- `specs/` — Planner가 작성한 feature 스펙
- `contracts/` — Sprint Contract YAML (Planner → Generator 협상)
- `observations/` — reflection-reminder 관찰 로그
- `eval-logs/` — Evaluator 상세 세션 로그
- `eval-results/` — Evaluator 점수 JSON
- `sessions/` — 세션 복원용 스냅샷

## 규약
- Write는 에이전트의 `tools` 화이트리스트에서만 허용
- JSON/YAML 포맷만 사용 (Markdown은 사람 읽기용 로그만)
- 파일명은 `<type>-<NNN>-<context>.<ext>` 형태 (예: `sprint-001-draft.yaml`)
