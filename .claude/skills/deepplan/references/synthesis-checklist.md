# Pre-Synthesis Verification Checklist (Stage 2)

Main Agent가 Explorer 보고서를 받은 직후, 드래프트에 **한 글자도 쓰기 전**에 반드시 수행한다. 이번 스킬 사용에서 발생한 3개 결함(근거 없는 숫자 25, MEMORY 규칙 위반 `build-installer.ps1`, 프로바이더 목록 subset 채택)은 **모두 이 체크리스트의 결락에서 비롯**되었다.

---

## 원칙

- **No unverified number.** 플랜에 등장하는 모든 정수·개수·크기·목록 길이는 실측 명령 또는 실제 파일 enumeration에서 나온 값이어야 한다. 추측·반올림·"약" 금지.
- **No unverified list.** 플랜에 등장하는 모든 exhaustive list(프로바이더, 툴, 파일, 컴포넌트)는 실제 `ls`/`Glob`/`Grep` 결과의 superset에서 시작해 가지치기한다. Specialist가 보고한 subset만 그대로 채택하지 않는다.
- **No rule-violating command.** 플랜의 모든 커맨드(빌드/배포/테스트/금지 스크립트)는 `CLAUDE.md`·`MEMORY.md`·`.claude/rules/always-loaded/*` 전수와 교차 확인한 후에만 기록한다.
- **Every claim traceable.** 드래프트의 모든 정량/목록 주장은 체크리스트의 어느 단계에서 검증했는지 스스로 추적할 수 있어야 한다.

---

## 체크리스트 (순서대로 실행, 건너뛰기 금지)

### 1. Project-Rule Pre-Load
- [ ] `CLAUDE.md` (레포 루트 + 하위 프로젝트 루트) 전부 Read.
- [ ] `MEMORY.md` (유저 메모리) Read.
- [ ] `.claude/rules/always-loaded/*.md` 전부 Read.
- [ ] 추출한 규칙 중 플랜에 영향 가능한 항목을 3줄 이내로 스스로 정리:
    - 빌드·배포·테스트 커맨드 규약 (예: "올인원 스크립트만")
    - 금지 커맨드 목록 (예: `--no-verify`, `git clean -fd`)
    - 경로·네이밍 규약 (예: 멀티 익스텐션 monorepo prefix)
    - 언어/응답 규약 (예: 한국어 응답)

**규칙 위반 감지:** 드래프트에 적을 모든 커맨드는 위 목록과 교차 확인. 일치하지 않으면 커맨드를 재작성.

### 2. Numeric & List Ground-Truth
각 "숫자·개수·목록" 주장별로:
- [ ] 검증 명령을 실제로 실행 (`ls dir/ | wc -l`, `Glob "**/*.ts"`, `Grep "pattern"` 등).
- [ ] 결과 값을 기록 후 드래프트에 동일 값을 삽입.
- [ ] **매트릭스/표의 행 수**와 **헤딩의 숫자**가 불일치하면 헤딩을 실측 값으로 교정.
- [ ] 드래프트가 "N개"라고 적으려는 순간, N이 방금 검증한 값과 일치하는지 한 번 더 확인.

**금지 패턴:**
- `25-tool 매트릭스` 같은 표현 + 실제 22행 표 → 즉시 교정.
- "60+ providers", "120+ files" 같은 Specialist의 대략치를 그대로 옮겨 적기 → 플랜에서는 정확한 수치로 대체.
- "대략", "약", "N+" 같은 hedging 표현은 실측으로 대체하거나, 실측이 불가능한 경우에만 "(verified: <command> 결과 기준)" 근거와 함께 사용.

### 3. Superset Reconciliation
Specialist 보고서 중 동일 카테고리(프로바이더·툴·파일·컴포넌트)가 다르게 열거된 경우:
- [ ] 세 보고서의 **합집합(superset)** 을 먼저 만든다.
- [ ] 합집합의 각 원소를 실제 파일 시스템에서 확인(`ls`, `Read`).
- [ ] 존재하지 않는 원소만 제거. **Specialist가 언급하지 않았다는 이유로 제거하지 않는다.**
- [ ] 드래프트의 해당 카테고리는 이 검증된 합집합과 일치해야 한다.

**금지 패턴:**
- Risk Specialist가 `ollama.ts`·`openai.ts`만 언급했다고 해서 File Discovery가 찾은 `lmstudio.ts`·`openai-native.ts`·`openai-codex.ts`를 드롭하기.
- 편의상 짧은 목록을 채택하기.

### 4. Path-Prefix Normalization
모노레포/멀티 익스텐션 환경에서:
- [ ] `ls` 프로젝트 루트로 최상위 구조 확인.
- [ ] 표준 prefix 결정 (예: `phase3/extensions/airgap-assistant-src/`).
- [ ] Specialist 보고서에서 prefix 누락 경로를 전수 교정.
- [ ] 드래프트의 모든 경로가 동일 prefix 규약을 따르는지 확인.

### 5. Conflict Verification (기존 규칙 유지)
Specialist 보고 간 직접 충돌(동일 파일의 역할 설명이 다름, 동일 함수의 인자 개수가 다름 등)에 대해:
- [ ] `Grep`/`Read`로 실체 확인.
- [ ] 승자 선택은 실측에 따름 (편의·양에 따르지 않는다).

### 6. Draft-Time Trace
드래프트를 쓰면서 다음을 준수:
- [ ] 모든 숫자 옆에 "(본 체크리스트 Step 2 검증)" 또는 실제 근거 표현이 붙을 수 있어야 한다(플랜 본문에 노출할 필요는 없지만, 자기 추적 가능).
- [ ] 모든 커맨드 옆에 "(Step 1 프로젝트 규칙 준수)" 표시 가능.
- [ ] 모든 목록 옆에 "(Step 3 superset 검증)" 표시 가능.
- [ ] 추적 불가능한 주장은 드래프트에서 **삭제하거나 실측으로 대체**한다.

---

## 이번 실패 사례 대응 체크

| 발생 결함 | 어느 Step이 잡았어야 하는가 |
|----------|---------------------------|
| "25-tool"이라 적고 실제 표는 22행 | Step 2 (Numeric Ground-Truth) + Step 6 (Draft-Time Trace) |
| `build-installer.ps1` 사용 (MEMORY는 `build-all.ps1`) | Step 1 (Project-Rule Pre-Load) |
| `lmstudio.ts`/`openai-native.ts`/`openai-codex.ts` 누락 | Step 3 (Superset Reconciliation) |
| Architecture Specialist의 prefix 누락 경로 혼재 | Step 4 (Path-Prefix Normalization) |

다음 실행에서 위 네 Step을 건너뛰면 같은 결함이 재발한다.
