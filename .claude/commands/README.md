# Slash Commands — Decision Tree

이 디렉토리는 Harness v2 표준 흐름과 보조 커맨드를 제공합니다. 아래 가이드는 어떤 커맨드를 언제 사용해야 하는지, 유사해 보이는 커맨드들 (예: `/plan` vs `/speckit-plan`) 사이에서 어떻게 선택해야 하는지 결정 트리 형태로 안내합니다.

---

## 1. v2 표준 흐름

v2 표준 흐름은 네 개의 슬래시 커맨드로 구성된 에이전트 기반 SPRINT 루프입니다.

- **`/plan`** — Planner 에이전트를 디스패치하여 새 스프린트의 Sprint Contract 를 협상합니다. 요구사항, 제약조건, Taste Invariants, 인수 기준을 structured negotiation 으로 정합니다.
- **`/generate`** — Generator 에이전트를 디스패치하여 협상된 contract 를 구현합니다. contract 에 명시된 taste invariant 를 준수하며 TDD 기반으로 코드를 작성합니다.
- **`/qa`** — Evaluator-aggregator 를 디스패치하여 4개 기준 (correctness, taste, coverage, regression) 의 QA 를 통합 실행하고 결과를 수렴합니다.
- **`/audit`** — `harness-audit.sh` 를 실행하여 스프린트 산출물이 harness 규칙을 준수하는지 compliance check 를 수행합니다 (주간 감사 기본).

---

## 2. 결정 트리

```
사용자 의도?
├── "AI 에이전트가 협상·검증하는 구조화된 개발 루프 (SPRINT 기반)"
│   → /plan → /generate → /qa → /audit
│   (Planner / Generator / Evaluator-aggregator + 4 기준 / harness-auditor 순서)
│
├── "빠른 기술 계획서 / 설계 검토 (Non-agent)"
│   → /speckit-plan (기술 계획서 작성)
│   → /speckit-tasks (작업 분해)
│
├── "프로젝트 원칙 문서화"
│   → /speckit-constitution
│
├── "명세 초안 작성 (Sprint Contract 이전 단계)"
│   → /speckit-specify
│
├── "단일 세션 구현 (에이전트 오케스트레이션 불필요)"
│   → /speckit-implement 또는 /amplifier:modular-build
│
├── "세션 복원"
│   → /wake
│
└── "자가 개선 루프"
    ├── 관찰 기록 → /observe
    └── 규칙 제안 → /propose-rule
```

---

## 3. 커맨드별 요약 표

| Command | Role | Dispatches | When |
|---------|------|------------|------|
| /plan | Planner agent | Task(planner) | 새 스프린트 시작 |
| /generate | Generator agent | Task(generator) | 협상된 contract 구현 |
| /qa | Evaluator aggregator | Task(evaluator-aggregator) | QA 통합 실행 |
| /audit | Compliance check | Bash(harness-audit.sh) | 주간 감사 |
| /wake | Session restore | Read(state/sessions/) | 세션 이어가기 |
| /propose-rule | Self-improvement | Task(harness-auditor) | 규칙 제안 |
| /observe | Observation record | Write(state/observations/) | 관찰 기록 |
| /speckit-constitution | Project principles | Non-agent | 원칙 작성 |
| /speckit-specify | Spec writing | Non-agent | 명세 초안 |
| /speckit-plan | Tech design doc | Non-agent | 기술 계획서 |
| /speckit-tasks | Task breakdown | Non-agent | 작업 분해 |
| /speckit-implement | Direct impl | Non-agent | 단일 세션 구현 |

---

## 4. 충돌 해결: `/plan` vs `/speckit-plan`

두 커맨드 모두 "plan" 을 작성한다는 공통점이 있으나 목적과 실행 모델이 근본적으로 다릅니다. Task 11.1 에서 다음과 같이 역할을 분리했습니다.

- **`/plan`** — **Agent-based, Harness v2 전용.** Planner 서브에이전트가 Sprint Contract 를 협상합니다. 산출물은 `state/contracts/` 에 저장되며, 후속 `/generate`, `/qa`, `/audit` 커맨드가 이 contract 를 참조하여 에이전트 루프를 구동합니다. 상태 전이·락·taste invariant 검증 등 harness 규칙을 준수합니다.
- **`/speckit-plan`** — **Non-agent, Technical Design Document.** 단일 세션에서 사용자가 직접 작성하는 기술 계획서입니다. 에이전트 디스패치 없이 사용자와 Claude 간의 대화만으로 설계 문서를 정리합니다. Sprint Contract 의 전단계 (또는 v2 루프 밖에서의 경량 설계 검토) 에 적합합니다.

**선택 기준:**
- 에이전트가 협상·검증하는 구조화된 루프를 원하면 → `/plan`
- 빠르게 기술 계획서 문서만 작성하고 싶으면 → `/speckit-plan`
- Sprint Contract 이전의 명세 초안이 필요하면 → `/speckit-specify`
