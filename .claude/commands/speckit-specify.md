---
description: Create feature specification with Spec Kit - Define what needs to be built
---

> **v2 관계**: 이 커맨드는 **명세 초안 작성** 용도 (Sprint Contract 이전 단계). v2 의 Planner 에이전트는 `/plan` 이 디스패치.
> **언제 사용**: 요구사항 초안이 미정립된 상태에서 feature 윤곽 작성. `/plan` 호출 전 참고 자료로 활용.
> **관련 문서**: `/commands/README.md` 결정 트리, `/commands/speckit-migration-note.md`.

Use Spec Kit to create a detailed feature specification. This defines what needs to be built, including functional requirements, user stories, and acceptance criteria.

Execute the following command:
```bash
specify specify "$PROMPT"
```

Where $PROMPT should describe:
- Feature overview and purpose
- Functional requirements
- User interactions
- Expected behavior
- Acceptance criteria

Example:
```bash
specify specify "Build a REST API for user management with authentication using JWT, CRUD operations for user profiles, role-based access control with admin/user roles, and email verification for new registrations."
```
