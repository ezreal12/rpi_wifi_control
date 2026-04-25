---
name: speckit-migration-note
description: v2 harness migration guide — relation between /speckit-* and /plan/generate/qa.
harness_mapping:
  concepts: [M-42]
  principles: [P-02]
  failure_patterns: []
  assumptions: ["/plan is agent-based; /speckit-plan is non-agent technical design doc"]
  stale_check: "Revisit after speckit v2 release or v2 harness major update"
---

# Spec Kit ↔ v2 Harness Migration Note

## 배경
v2 하네스는 3-에이전트 GAN (Planner/Generator/Evaluator-aggregator+4) 기반 표준 개발 루프를 제공한다. 기존 Spec Kit (Specify CLI) 의 5 커맨드와 일부 기능이 중복.

## 관계 결정표 (v1.1 확정)

| 기존 Spec Kit | 신규 v2 | 관계 | 처리 |
|---|---|---|---|
| /speckit-constitution | — | 독립 | 유지 (프로젝트 원칙) |
| /speckit-specify | — | Sprint Contract 이전 단계 | 유지 (Planner 전 feature-map 재료) |
| /speckit-plan | /plan | 중복 | `/speckit-plan` = 기술 계획서, `/plan` = Planner 에이전트 |
| /speckit-tasks | — | 작업 분해 | 유지 (Sprint Contract 하위 도구) |
| /speckit-implement | /generate | 중복 | `/speckit-implement` = non-agent 직접 구현, `/generate` = Generator 에이전트 |

## 사용자 선택 가이드
사용자는 `/commands/README.md` 결정 트리 참조. 요약:
- **AI 에이전트 협상 루프 원함** → `/plan → /generate → /qa`
- **빠른 non-agent 기술 계획서** → `/speckit-plan`
- **프로젝트 원칙 문서** → `/speckit-constitution`

## 각 speckit 커맨드 상단에 추가된 관계 주석
본 문서 작성 시 5 speckit 커맨드 상단에 "v2 관계" 주석 블록이 자동 삽입됨 (Task 11.2).
