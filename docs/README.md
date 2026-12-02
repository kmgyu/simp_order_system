# 프로젝트 문서 안내

현재 트랜잭션 검증 목적에 따른 작업 순서와 완료 조건은 [목표와 마일스톤](planning/MILESTONES.md)을 기준으로 합니다. 기존 SaaS 제품화 일정은 당시 제안으로 참고합니다.

| 위치 | 주 독자 | 내용 |
| --- | --- | --- |
| [planning/](planning/README.md) | 팀 | 제품 기획, 로드맵, 백로그, 설계 제안 |
| [issues/](issues/) | 팀과 에이전트 | 이슈와 재현 기록 |
| [engineering/](engineering/) | 팀과 에이전트 | [프로젝트 상태와 실행 방법](engineering/PROJECT_CONTEXT.md), [현재 설계](engineering/ARCHITECTURE.md), [완료 기준](engineering/DEFINITION_OF_DONE.md), [ADR 템플릿](engineering/ADR_TEMPLATE.md), [배포 체크리스트](engineering/RELEASE_CHECKLIST.md) |
| [AGENTS.md](../AGENTS.md) 및 [.agents/](../.agents/) | 에이전트 | 저장소 공통 지침, 작업별 세부 규칙과 스킬 |

[초기 참고 링크](01.md)와 [팀 공유용 계획서 초안](pub-order-project-plan-v0.2.md)은 기존 기획 자료다. 새 기획 문서는 `planning/`에 둔다.

새 문서를 작성하거나 이동할 때는 [개발 및 문서 컨벤션](../README-RULES.md)을 따른다.

트랜잭션 단계 로그와 외부 조회 도구의 구성은 [화이트박스 관측 계획](engineering/TRANSACTION_OBSERVABILITY.md)을 따른다.

Podman 실행·환경 변수·MS1.1 검증 절차는 [로컬 환경 안내](engineering/LOCAL_ENVIRONMENT.md)에 있다.

MS1.3의 재고 결함 3건과 대조 사례는 [재고 결함 재현 기록](issues/stock-defect-reproduction.md)에 있다.
