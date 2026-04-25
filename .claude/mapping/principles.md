# Universal Harness Principles

> v2 §2 Principles. P-01 ~ P-11. 각 원칙은 부록 A의 개념(M-xx) 및 부록 C 역인덱스의 장치 경로에 의해 실현되어야 한다.
> 원본: `harness-engineering-archive-v2-2026-04-17/01-specification-v2/universal-harness-specification-v2.md` §2.

| Principle ID | Name | Source | Verification Signal |
|--------------|------|--------|---------------------|
| P-01 | Defect detector, not reviewer | Anthropic (Research 03) | Evaluator는 "칭찬"이 아닌 "결함 탐지기"로 정체성 재프레이밍. `.claude/agents/evaluator.md` 첫 단락이 결함 탐지 임무를 명시. `tools`에서 Generator 소스 접근(Read/Grep) 배제. |
| P-02 | File-based agent communication | Research 03 §2.2 / §4.2 | 에이전트 간 통신은 `.claude/state/` 파일 + `Task` 반환값으로만 수행. 공유 변수/글로벌 상태 금지. |
| P-03 | Ambitious scoping (10-16 features) | Research 03 §4.4 / §11.3 | Planner는 최소 10~16 features, feature당 3+ acceptance criteria(총 27+) 요구. Ambition collapse 방지. |
| P-04 | Compliance over convenience | Research 04 §3.3 | 구조적 제약(hooks/permissions)이 프롬프트 지시를 이긴다. §17 금지 10건 중 최소 7건이 hooks로 자동 탐지. |
| P-05 | TDD Red → Green → Refactor | Research 03 §4 | Generator는 테스트 먼저 작성(Red) → 최소 구현(Green) → 개선(Refactor). 테스트 없이 구현 시 hooks가 차단. |
| P-06 | 3-way information asymmetry | Research 03 §3.3 / §10.5 | Subagent `tools` + `permissions` + `hooks` 3중 강제. Evaluator는 Generator 소스를 절대 읽을 수 없다. |
| P-07 | Agreed contract precondition | Research 03 §4.5 / §11.3 | Generator 실행 전 Sprint Contract YAML 협상 완료 필수. `hook-stop-if-no-contract.sh`가 계약 없는 생성 차단. |
| P-08 | Evidence-based evaluation | Research 03 §7.1 | Evaluator의 모든 판정은 Playwright E2E 증거(스크린샷/트레이스) 기반. unit test/curl만으로는 불가. |
| P-09 | 10-16 features, 27+ criteria | Research 03 §4.4 | Sprint Contract `features: [...]` 10~16, `acceptance_criteria: [...]` 합계 27+. hooks가 카운트 검증. |
| P-10 | Proposal-only self-improvement | Research 04 §3.4 / §14.2 | 하네스 자기 개선은 `proposals/` 초안으로만 제출. `.claude/` 또는 CLAUDE.md 직접 수정은 `hook-block-claude-md-auto-edit.sh`로 차단. 인간 리뷰 후에만 편입. |
| P-11 | Byte-identical Linux/Windows mirror | Research 05 §3 / §7 | Tier 1/2 템플릿 및 장치 정의가 `claude_env_setup/` (Linux) 과 `claude_env_setup_windows/` (Windows) 에서 바이트 동일. 설치 스크립트 동시 수정 강제. |
