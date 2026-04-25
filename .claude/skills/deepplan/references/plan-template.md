# Plan Template & Output Schema

원본 Claude Code `/ultraplan` (Deep Plan 변형)의 유출된 시스템 프롬프트 말미에 명시된 **5-section 스키마**와 **Mermaid/ASCII 조건부 규칙**을 정확히 따른다.

---

## Final Output Schema (5 Sections, 불변)

Stage 4에서 메인 에이전트가 저장하는 최종 MD 파일은 **반드시** 다음 5 섹션을 이 순서로 포함한다:

```markdown
# <Topic> — Deep Plan

**Goal:** <사용자가 /deepplan 에 전달한 목표를 한 줄로>

**Generated:** <YYYY-MM-DD HH:MM>

---

## Summary

접근 방식의 명확한 한 줄 요약으로 시작한 뒤, 2–3 문장으로 핵심 접근(어떤 구조 변화가 일어나고, 왜 이 접근을 선택했는지)을 설명한다.

[조건부: 구조적 변화가 있을 때 Mermaid 또는 ASCII 다이어그램 삽입]

---

## Files

생성/수정 대상 파일을 의존성 순서대로 나열한다. 각 항목은 다음을 포함한다:
- 파일 경로 (절대/상대 명시)
- 변경 종류: Create / Modify / Delete
- 구체적 변경 내용 (한 줄 요약 + 필요 시 세부)

예시:
- `src/auth/jwt.ts` — **Create** — JWT verify/sign 유틸. jose 라이브러리 래핑.
- `src/middleware/authenticate.ts:45-89` — **Modify** — session 쿠키 검증 로직을 JWT verify 호출로 교체.
- `src/config/session.ts` — **Delete** — 세션 스토어 설정 전체 제거.

---

## Implementation Steps

의존성 순서에 따라 step-by-step 구현 단계를 나열한다. 각 step은 **2–5분 작업 단위**로 쪼갠다 (writing-plans 스킬 컨벤션).

1. <한 번에 실행 가능한 구체적 행동>
2. <다음 단계>
3. ...

각 step은 다음 템플릿 중 필요한 요소만 포함:
- **Files touched:** (해당 step에서 수정/생성하는 파일)
- **Test first:** (TDD 원칙상 실패 테스트 먼저)
- **Command:** (실행할 명령)
- **Expected:** (기대 결과)

---

## Testing

구현 검증 전략을 단계별로 기술한다:

- **Unit:** 각 함수·유닛 테스트 명령과 커버리지 요구
- **Integration:** 엔드투엔드 시나리오 및 검증 명령
- **Manual verification:** (프론트엔드면) devtools-mcp-testing 스킬 적용 필수
- **Regression:** 기존 테스트 스위트 명령과 기대 결과

각 테스트 항목에 **실행 명령 + 기대 출력**을 구체적으로 명시한다 (writing-plans 스킬 규칙).

---

## Risks

잠재적 리스크와 각 리스크의 구체적 완화책(mitigation)을 나열한다. 포맷:

- **<Risk A>:** <무엇이 어떤 상황에서 깨지는지> → **Mitigation:** <구체적 완화 전략>
- **<Risk B>:** ... → **Mitigation:** ...

Risks 섹션은 롤백 전략도 포함한다:
- **Rollback:** <승인된 플랜을 되돌리는 구체적 절차>

```

---

## Mermaid / ASCII 다이어그램 조건부 규칙

원격 ultraplan 시스템 프롬프트의 규칙을 그대로 준수한다.

### 언제 다이어그램을 **포함**하는가

다음 중 하나라도 해당하면 Summary 섹션에 다이어그램을 **반드시** 삽입:
1. **의존성 순서**가 있는 편집 (파일 A 변경 → 파일 B 변경 → 파일 C 변경)
2. **컴포넌트 간 데이터 흐름**이 변경됨 (예: 요청 경로, 상태 전파)
3. **before/after 구조**가 의미 있게 다름 (아키텍처 전환)

### 언제 다이어그램을 **생략**하는가

다음 중 하나라도 해당하면 다이어그램 **없음** (억지로 그리지 말 것):
1. 단일 파일 수정
2. 선형적 변화 (step 간 의존성이 단순 순차)
3. 시각화할 구조 자체가 없는 변경 (버그 수정, 타입 주석 추가 등)

### 포맷 선택

- **Mermaid 선호**: 렌더 지원 환경이 넓음. `flowchart`, `sequenceDiagram`, `graph TD` 등을 상황에 맞게 선택.
- **ASCII fallback**: Mermaid 렌더 실패나 프로젝트 정책상 원하지 않을 때.

### 다이어그램 내용 규칙

- **구조만 표시**: 구현 디테일은 산문에 맡긴다. 다이어그램은 "형태"만.
- **exhaustive map 금지**: 구조를 담는 노드만 포함. 모든 파일·함수를 다 그리지 않는다.

---

## Mermaid 템플릿 예시 (참고용)

### 의존성 순서 플로우
```mermaid
flowchart LR
    A[Task 1: JWT util 생성] --> B[Task 2: middleware 교체]
    B --> C[Task 3: session store 제거]
    C --> D[Task 4: 테스트 업데이트]
```

### 데이터 흐름 before/after
```mermaid
flowchart TD
    subgraph Before
        R1[Request] --> S1[Session cookie]
        S1 --> V1[Session store lookup]
        V1 --> H1[Handler]
    end
    subgraph After
        R2[Request] --> S2[JWT bearer]
        S2 --> V2[JWT verify]
        V2 --> H2[Handler]
    end
```

---

## 파일명 규칙

**저장 경로**: `docs/plans/YYYY-MM-DD-<topic>-deepplan.md`

- `YYYY-MM-DD`: 실행 일자 (로컬 타임존)
- `<topic>`: 사용자 목표에서 자동 파생된 kebab-case 슬러그 (최대 40자, 특수문자 제거)
- `-deepplan` suffix: 프로젝트의 다른 플랜 유형과 구분

**슬러그 자동 파생 규칙**:
1. 사용자 목표 문자열을 소문자화.
2. 영문·숫자·공백만 남기고 제거.
3. 공백을 하이픈으로 치환.
4. 40자로 절단 (단어 경계에서).
5. **비ASCII / 빈 슬러그 fallback**: 위 규칙으로 빈 문자열이 나오거나 의미 없는 잘림이 발생한 경우, Main Agent는 목표 문자열에서 **핵심 명사구 1–3개를 추출해 직접 kebab-case 슬러그를 생성**한다. 이 경우 사용자에게 "Saved as `<path>`. Slug chosen from goal: `<slug>`. Reply with a different slug if you'd prefer." 형태로 override 기회를 제공한다.
6. **완전 fallback**: 핵심 명사구 추출도 실패하면 short content hash 4–6자 + `plan` (예: `a7f3-plan`) 사용.

예시:
- 입력: `"Migrate session auth to JWT"` → 슬러그: `migrate-session-auth-to-jwt`
  - 저장: `docs/plans/2026-04-13-migrate-session-auth-to-jwt-deepplan.md`
- 입력(한국어): `"세션 인증을 JWT로 마이그레이션"` → 규칙 1–4는 빈 문자열 → **규칙 5 적용**: 핵심 명사구 "JWT migration" 추출 → 슬러그: `jwt-migration`
  - 저장: `docs/plans/2026-04-13-jwt-migration-deepplan.md`
- 입력(긴 영어): `"Add a pre-commit git hook that validates..."` → 규칙 4 절단: `add-a-precommit-git-hook-that-validates` (의미 불명확) → **규칙 5 적용**: 핵심 명사구 "SKILL.md precommit validation" → 슬러그: `skill-md-precommit-validation`

---

## Evidence-Required 규칙 (플랜 본문 작성 시 상시 적용)

플랜에 적히는 **모든 정량·열거 주장**은 실측 근거를 가져야 한다. 이는 Stage 2 `synthesis-checklist.md`의 Step 2/3/4에서 수집한 근거와 1:1 대응해야 한다.

금지 패턴:
- **근거 없는 숫자**: "25-tool 매트릭스"라고 적고 실제 표에는 22행 → 즉시 교정(헤딩 숫자 = 표 행수).
- **Specialist 대략치 전재**: "60+ providers", "약 120개 파일" 같은 hedging을 최종 플랜에 그대로 옮김 → 실측 정수로 교체.
- **Subset 채택**: Specialist A/B/C가 서로 다른 목록을 보고했을 때 편의상 짧은 목록을 선택 → superset + 실측 가지치기로 교체.
- **규칙 위반 커맨드**: 프로젝트 `CLAUDE.md`/`MEMORY.md`가 금지하는 커맨드(또는 강제하는 대안 커맨드 무시) → 규칙 준수 커맨드로 교체.
- **Prefix 불일치**: 멀티 익스텐션 monorepo에서 일부 경로만 prefix 포함 → 모든 경로 동일 prefix 규약.

권장 패턴:
- 숫자·개수를 적을 때는 scratch에서 "(verified via `ls tools/ | wc -l`)" 같은 주석을 머릿속에 달아두고, 플랜에 노출할 필요는 없더라도 자기 추적이 가능해야 한다.
- 헤딩에 숫자를 쓰려면 해당 섹션의 표/리스트 행 수와 일치시킨다. 불일치 시 헤딩을 실측 값으로 교정한다.

---

## 최종 체크리스트 (Stage 4 저장 직전)

- [ ] 5 섹션이 모두 존재하는가 (Summary / Files / Implementation Steps / Testing / Risks)
- [ ] Summary가 한 줄 요약 + 2–3 문장 접근 설명을 포함하는가
- [ ] Files 섹션이 의존성 순서대로 정렬되어 있는가
- [ ] Implementation Steps의 각 항목이 2–5분 작업 단위인가
- [ ] Testing 섹션이 실행 명령 + 기대 출력을 구체적으로 명시하는가
- [ ] Risks 섹션이 각 리스크마다 mitigation을 동반하는가
- [ ] Rollback 전략이 Risks 말미에 포함되는가
- [ ] 구조적 변화가 있다면 Mermaid/ASCII 다이어그램이 포함되었는가
- [ ] 선형적 변화라면 억지 다이어그램이 **없는가**
- [ ] 파일명이 `YYYY-MM-DD-<topic>-deepplan.md` 규칙과 일치하는가
- [ ] **모든 헤딩 숫자가 해당 섹션의 표/리스트 행 수와 일치하는가** (예: "22-tool 매트릭스" 헤딩 → 22행 표)
- [ ] **모든 커맨드가 `CLAUDE.md`/`MEMORY.md`/`.claude/rules/` 규칙과 일치하는가** (금지 커맨드 없음 / 강제 커맨드 사용)
- [ ] **모든 exhaustive list가 실제 디렉터리 enumeration의 superset 기반인가** (프로바이더·툴·파일 전수 확인)
- [ ] **모든 경로가 동일 prefix 규약을 따르는가** (monorepo prefix 일관성)
