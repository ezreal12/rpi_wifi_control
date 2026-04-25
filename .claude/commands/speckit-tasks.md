---
description: Generate actionable task list with Spec Kit - Break down the work
---

> **v2 관계**: 이 커맨드는 **작업 분해 (task decomposition)** 용도. Sprint Contract 의 acceptance_criteria 수준 이하 세부 태스크 쪼개기에 활용.
> **언제 사용**: Generator 가 작업을 청크로 나눌 때 보조 도구. `/generate` 호출 전 micro-planning.
> **관련 문서**: `/commands/README.md` 결정 트리, `/commands/speckit-migration-note.md`.

Use Spec Kit to generate a list of actionable tasks from your specifications and plan. This breaks down the work into concrete implementation steps.

Execute the following command:
```bash
specify tasks
```

This will analyze your existing specifications and plan, then generate:
- Ordered list of implementation tasks
- Dependencies between tasks
- Estimated complexity
- Task priorities

The tasks will be organized sequentially and can be used to update your FEATURE_ROADMAP.md.
