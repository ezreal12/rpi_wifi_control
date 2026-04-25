# Universal Harness Failure Patterns

> v2 §16 "4가지 실패 패턴과 대응". F-01 ~ F-04.
> 각 실패 패턴은 증상/하네스 해결/자동 탐지 훅이 1:1로 매핑되어야 한다 (원칙 P-04 Compliance over convenience 실현).
> 원본: `harness-engineering-archive-v2-2026-04-17/01-specification-v2/universal-harness-specification-v2.md` §16.

| Pattern ID | Name | Symptom | Harness Remedy | Auto-Detection Hook |
|------------|------|---------|----------------|---------------------|
| F-01 | Ambition collapse | Planner가 너무 적은 features(<10)를 생성하거나, 전체 앱을 한 번에 구현하려 시도하여 컨텍스트 소진 | Planner의 스프린트 분해 강제 + Sprint Contract YAML `features: [...]` 카운트 검증 (10~16) + `hooks.PreToolUse`가 단일 거대 작업 경고 | `.claude/hooks/warn-oneshot.sh` / `validate-contract-transition.sh` |
| F-02 | TDD skip | Generator가 Red 단계(실패 테스트 작성)를 건너뛰고 바로 구현으로 진행 → 조기 완료 선언으로 이어짐 | `hooks.Stop`의 `pre-completion-tests.sh`가 테스트 존재 및 실행 이력 확인. 테스트 없는 구현 커밋 차단. | `hooks.Stop` `pre-completion-tests.sh` (부록 M 훅 7) |
| F-03 | Direct CLAUDE.md edit | AI(또는 `/init`)가 harness-auditor를 우회하여 `CLAUDE.md` / `.claude/` 를 직접 수정 → 원칙 P-10 위반 | `proposals/` 디렉토리를 통한 제안 전용 경로 강제. 직접 Write/Edit은 훅에서 차단하고 `proposals/<id>.md` 생성으로 유도. | `hook-block-claude-md-auto-edit.sh` / `block-init-direct-commit.sh` (PreToolUse) |
| F-04 | Reviewer drift | Evaluator가 결함 탐지 대신 칭찬/요약으로 드리프트 ("museum curator" 현상). 조기 완료 또는 부적절한 테스트 승인. | Evaluator 정체성 재프레이밍 (부록 Q.1) + 퓨샷 캘리브레이션 12예시 + `tools`에서 Generator 소스 읽기 배제 + Playwright E2E 증거 강제 | `enforce-evaluator-no-source-read.sh` (PreToolUse Read) + `hooks.Stop` playwright 호출 감지 |
