---
description: Create project constitution with Spec Kit - Define project principles, standards, and guidelines
---

> **v2 관계**: 이 커맨드는 **프로젝트 원칙/헌법 문서 작성** 용도. v2 하네스 3-agent 루프와는 독립이며 **병행 사용 권장**.
> **언제 사용**: 프로젝트 핵심 가치, 불변 규약 정의. Sprint Contract 이전 단계.
> **관련 문서**: `/commands/README.md` 결정 트리, `/commands/speckit-migration-note.md`.

Use Spec Kit to create or update the project constitution. The constitution defines the core principles, standards, and guidelines for the project.

Execute the following command:
```bash
specify constitution "$PROMPT"
```

Where $PROMPT should contain:
- Code quality principles
- Testing standards
- User experience guidelines
- Performance requirements
- Security principles
- Architecture guidelines

Example:
```bash
specify constitution "Create principles focused on code quality with 600 line file limit, testing standards using curl for backend and Chrome DevTools for frontend, user experience consistency with shadcn/ui, and performance requirements with real data only (no mocks)."
```
