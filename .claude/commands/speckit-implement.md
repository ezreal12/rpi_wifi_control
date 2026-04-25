---
description: Implement features with Spec Kit - Execute the plan
---

> **v2 관계**: 이 커맨드는 **non-agent 직접 구현** 경로. Generator 에이전트 경유는 `/generate`.
> **언제 사용**: 단일 세션 범위의 간단한 구현, 에이전트 오케스트레이션이 과한 경우. 복잡한 기능은 `/generate` 권장.
> **관련 문서**: `/commands/README.md` 결정 트리, `/commands/speckit-migration-note.md`.

Use Spec Kit to guide the implementation of your specified features. This uses your constitution, specifications, plan, and tasks to generate implementation guidance.

Execute the following command:
```bash
specify implement
```

Optional parameters:
- `--focus="tests"` - Focus on test implementation first (TDD approach)
- `--focus="implementation"` - Focus on main implementation
- `--focus="documentation"` - Focus on documentation

The implement command will:
1. Reference your project constitution for standards
2. Follow your technical plan
3. Implement tasks in order
4. Generate code aligned with specifications
5. Suggest tests and documentation

**Important**: Always use Container-Use environment when implementing to ensure isolated development and proper version control.
