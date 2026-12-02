# 개발 및 문서 컨벤션

## 문서 배치

- 팀이 논의할 제품 기획·로드맵·설계 제안은 `docs/planning/`에 둔다. 이슈와 재현 기록은 `docs/issues/`에 둔다.
- 사람과 에이전트가 함께 참고하는 현재 프로젝트 상태, 실행 방법, 아키텍처, 완료·배포 기준은 `docs/engineering/`에 둔다.
- 에이전트 공통 지침은 [AGENTS.md](AGENTS.md)에 둔다. 작업별 세부 규칙은 `.agents/rules/`에 두고 적용 조건을 `AGENTS.md`에 연결한다. 구현·리뷰 등 반복 절차는 `.agents/skills/<skill>/SKILL.md`에 두고 `name`과 `description`을 작성한다.
- Codex는 `AGENTS.md`와 저장소 스킬을 각자의 탐색 규칙에 따라 읽는다. 세부 규칙은 `AGENTS.md`가 지정한 작업에 적용한다. [Codex 저장소 지침](https://learn.chatgpt.com/docs/agent-configuration/agents-md) · [Codex 스킬](https://learn.chatgpt.com/docs/build-skills)

## 문서 작성과 갱신

- 문서 첫 부분에 목적, 적용 범위와 상태를 적는다. 기획안과 초안은 현재 구현과 구분한다.
- 기술 스택과 실행 명령은 코드·설정과 대조해 [프로젝트 컨텍스트](docs/engineering/PROJECT_CONTEXT.md)에 기록한다. 실행하지 않은 명령과 확인하지 않은 동작은 미검증으로 표시한다.
- 규칙은 적용 조건과 확인 가능한 행동을 함께 적는다. 여러 문서가 공유하는 절차는 기준 문서 한 곳에 두고 상대 경로로 연결한다.
- 문서를 추가하거나 옮길 때는 [문서 안내](docs/README.md)와 영향을 받는 링크를 함께 갱신한다.
