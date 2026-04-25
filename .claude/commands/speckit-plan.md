---
description: Create technical implementation plan with Spec Kit - Define how to build it
---

> **v2 관계**: 이 커맨드는 **기술 계획서 (non-agent)** 작성 용도. Planner 에이전트 기반 Sprint Contract 는 `/plan` 사용.
> **언제 사용**: 아키텍처 문서, 설계 리뷰, 단일 세션 고민 정리. **Sprint Contract 는 `/plan → Generator → Evaluator` 루프 권장**.
> **관련 문서**: `/commands/README.md` 결정 트리, `/commands/speckit-migration-note.md`.

Use Spec Kit to create a technical implementation plan. This defines the technical approach, architecture decisions, and technology stack.

Execute the following command:
```bash
specify plan "$PROMPT"
```

Where $PROMPT should include:
- Technology stack and frameworks
- Architecture patterns
- Database design
- API design
- Security approach
- Integration points

Example:
```bash
specify plan "Use FastAPI with SQLAlchemy ORM, PostgreSQL database with separate schemas per microservice, JWT authentication using python-jose, RESTful API design with versioning, Docker containers for deployment, and pytest for testing."
```
