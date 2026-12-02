# 개인 프로젝트 목표와 마일스톤

계획 기준일 2026-11-25, 진척 평가일 2026-12-02. 개발자 1명과 Codex가 주문 시스템을 통해 트랜잭션 제어를 검증한다. 현재 증거와 미검증 항목은 진척 평가에 기록하며, 일정은 첫 실험 소요 시간을 바탕으로 산정한다.

## 우선 목표

주문·상세·재고·테이블 상태의 원자성, 동시 요청의 정합성, 재시도 멱등성을 화이트박스로 확인한다. 요청별 실행 단계와 commit/rollback 결과를 구조화 로그로 연결하고 API 응답과 독립 DB 조회를 대조한다. 조회에는 Grafana·Loki·Alloy를 재사용한다.

[화이트박스 관측 계획](../engineering/TRANSACTION_OBSERVABILITY.md)은 이벤트 필드, 조회 구성과 실패 판정 기준을 정의한다. 초기 관측은 Compose logs와 테스트 캡처로 시작하고 이후 동일 JSON 로그를 Grafana에서 조회한다.

## 순차 마일스톤

| 단계 | 작업 | 완료 조건 | 기존 연결 |
| --- | --- | --- | --- |
| MS1 | 실행 기준과 단계 로그 | Compose 연결·시드·독립 테스트 DB를 확인한다. 정상 주문과 실패 요청을 run_id/request_id로 연결하고 DB 전후 상태·로그·명령·DB 버전/격리수준을 기록한다. 기존 재고 결함을 재현한다. | T01, TC01/05 |
| MS2 | 주문 원자성과 취소 복원 | 입력 검증, 유한/무제한 재고 정책, 주문·상세·재고·테이블 트랜잭션 경계를 정한다. 중간 오류는 전체 rollback되고 취소 복원은 1회다. 고객·수동 주문·수정·취소 경로의 정책과 회귀 테스트를 남긴다. | MS1 → T02/T06, TC01/05/06/08 |
| MS3 | 외부 조회와 동시성·멱등성 | Alloy→Loki→Grafana에서 각 요청의 단계와 종료 결과를 조회한다. 실제 InnoDB 독립 연결로 마지막 재고 경쟁 시 성공 1건·재고 0이다. 동일 키/본문 20건은 주문 1건, 키 충돌과 응답 유실 재시도 정책을 검증한다. 동시 취소와 다중 메뉴 교착·락 대기 실패도 확인한다. | MS2 → T02/T03, TC02/03/04/08 |
| MS4 | 필요한 업무 상태와 시연 | 주문·결제·취소 상태와 금액/이름 스냅샷을 검증한다. 관리 API 최소 권한과 핵심 주문/재고 화면을 연결해 새로고침·다른 세션·SSE 재연결 후 DB 확정 상태가 일치하는지 확인한다. 테이블 이용회차는 시연 범위에 포함할 때 검증한다. | MS3 → T04/T05/T09/T10/T11/T12, TC07/09/10/11/13/14 |
| MS5 | 자동 검증·복구·결과 보고 | CI에서 핵심 회귀·InnoDB 검사를 실행하고 테스트 DB 마이그레이션과 백업 복원을 검증한다. 경쟁 실험을 같은 조건으로 20회 반복한다. 정합성, 오류율, p95와 근거가 있는 락·교착 정보를 기록하고 수정 전후·정책·관측 비용·한계를 보고한다. | MS3/MS4 → T06, 테스트 계획 5절 |

MS2의 입력 검증은 잘못된 JSON, 누락·빈 항목, 존재하지 않는 메뉴, 0·음수·비정수·과도한 수량, 중복 메뉴, 재고 0이면서 판매 가능인 경우를 포함한다. 중간 실패 후 API 오류와 로그뿐 아니라 DB 최종 상태를 검증한다.

MS3은 요청별 단계 로그를 시간순으로 보는 것과 실제 DB 락 상태를 구분한다. 락 정책·재시도 한도·유실 결과 복구를 ADR에 남긴다. 상세 조회 도입은 업무 트랜잭션과 독립적인 관측 경로로 구성한다.

## 현재 진척 평가

평가일 2026-12-02. 저장소 코드·설정·테스트 파일을 정적으로 대조하고 프로젝트 venv에서 MySQL·SQLite 전체 테스트를 실행하고 환경 분리도 확인했다. 현재 위치는 MS1 진행 중이다. MS2와 MS4에 기존 구현 자산이 일부 있지만, 선행 단계와 해당 완료 조건의 검증이 남아 있다. 완료로 판정한 상위 마일스톤은 없다.

| 단계 | 현재 상태 | 확인한 근거 | 완료까지 남은 사항 |
| --- | --- | --- | --- |
| MS1 | 일부 진행 | 개발·테스트 Compose 분리, SQLite/MySQL 픽스처와 재고 4건·환경 5건 검증 | 실험 실행 기록의 통합. MS1.1~MS1.4 환경·결함 재현·요청별 JSON 단계 로그는 완료했다. |
| MS2 | 일부 구현·미검증 | 필수값·테이블·판매 가능 검사, 주문 저장/commit, 이미 취소된 주문 검사 존재 | 수량·재고 정책, 원자적 차감·복원, 중간 오류 rollback, 전체 변경 경로 및 경계값 회귀 검증 |
| MS3 | 설계만 작성 | 외부 조회와 동시성 실험 계획 존재 | Alloy·Loki·Grafana 실행 구성, 동시성·멱등성·교착 제어와 실제 InnoDB 실험 |
| MS4 | 일부 구현·미검증 | 주문 상태·Payment 모델, 단가/소계 저장, 고객 API와 SSE 연결 코드 존재 | 상태 전이·결제 이력·이름 스냅샷, 관리 권한, 운영 화면 서버 연동과 E2E 검증 |
| MS5 | 실행 증거 미확인 | 테스트 계획과 DB 변경·복구 계획 존재 | CI, 실제 migration·복원, 경쟁 실험 반복·측정·최종 결과 보고 |

기존 코드의 기능 존재와 완료 조건 충족을 구분한다. 프로젝트 venv의 실제 실행에서 재고 결함 3건을 재현했다. 실패한 assertion은 결함 재현 증거이며 수정 완료는 이후 통과 결과로 판단한다. 소요 시간과 작업량을 측정하지 않았으므로 전체 진행률을 백분율로 환산하지 않는다.

### MS1 서브 마일스톤

| ID | 확인 단위 | 상태 | 근거와 다음 조건 |
| --- | --- | --- | --- |
| MS1.1 | 로컬 환경 구성과 기동 검증 | 완료 (2026-12-01) | Podman 5.7.1 + Compose 제공자 5.0.0에서 새 볼륨으로 dev-up.ps1 통과. mysql:3306 연결, MySQL 8.0.46/REPEATABLE-READ, InnoDB 7개와 초기 시드 확인. 호스트 API·화면 HTTP 200. [환경 안내](../engineering/LOCAL_ENVIRONMENT.md)와 [검증기](../../scripts/verify-env.ps1)로 재현한다. |
| MS1.2 | 격리된 테스트 환경 | 완료 (2026-12-02) | [테스트 Compose](../../compose.test.yml)의 별도 프로젝트·네트워크·볼륨·DB·계정·포트로 구성했다. MySQL 8.0.46/REPEATABLE-READ. [환경 검사](../../capybara_qr_order/tests/test_database_environment.py) 5건 통과, 실패 테스트 이후 정리·동시 세션 거부 확인. [실행 안내](../engineering/LOCAL_ENVIRONMENT.md)의 MS1.2 절 참조. |
| MS1.3 | 기존 결함 테스트 작성과 실행 | 완료 (2026-12-02, 결함 재현 단계) | [재고 테스트](../../capybara_qr_order/tests/test_a01_stock_defect.py) 4건으로 API 응답과 주문·상세·재고·상태·점유를 확인했다. SQLite·MySQL 각각 3 failed, 1 passed. 전체는 각각 3 failed, 6 passed. 재고 0/판매 가능 경계값 결함을 추가로 재현했다. [재현 기록](../issues/stock-defect-reproduction.md)에 명령·기대값·실제 DB 상태·관측 한계를 기록했다. 결함 수정은 MS2에 남아 있다. |
| MS1.4 | 요청별 단계 로그 | 완료 (2026-12-02) | [계측 모듈](../../capybara_qr_order/app/transaction_logging.py)로 제출·취소의 요청/실험/시도 ID, 순번, UTC·경과 시간과 commit/rollback 결과를 JSON stdout에 기록한다. [로그 검사](../../capybara_qr_order/tests/test_transaction_logging.py) 13건이 SQLite·전용 MySQL에서 통과했다. 커밋 전후 예외·정리 실패·동시 요청 분리·DB 최종 상태 및 JSON 출력 확인. [관측 안내](../engineering/TRANSACTION_OBSERVABILITY.md)의 MS1.4 절 참조. |
| MS1.5 | 실험 기준과 실행 증거 | 일부 문서화 | [프로젝트 컨텍스트](../engineering/PROJECT_CONTEXT.md)는 목적을 기록했으나 실행·테스트 명령, 검증 상태와 환경 정보는 대부분 템플릿이다. 정상/실패 요청의 API·DB 전후 상태·로그를 연결한 실행 기록이 필요하다. |

### MS2 서브 마일스톤

| ID | 확인 단위 | 상태 | 근거와 다음 조건 |
| --- | --- | --- | --- |
| MS2.1 | 입력·재고 검증 | 일부 구현 | [submit_order](../../capybara_qr_order/app/routes/order.py)는 필수값·테이블·판매 가능을 검사한다. 수량은 int 변환만 하며 양수·재고 초과·잘못된 입력 구조의 포괄 검증이 남아 있다. |
| MS2.2 | 주문 원자성과 오류 복구 | 일부 기반 코드·미검증 | 주문·상세 저장과 commit은 존재한다. 재고 차감 및 실패 경로의 명시적 rollback·복구 테스트는 확인되지 않는다. 요청 종료 시 세션 정리만으로 원자성 검증 완료를 판정할 수 없다. |
| MS2.3 | 취소 보정과 중복 방지 | 일부 구현·결함 잔존 | [cancel_order](../../capybara_qr_order/app/routes/cashier.py)는 취소 상태를 검사하고 수량을 증가시킨다. 고객 주문 시 차감이 없고 NULL 재고에 대한 덧셈 보호도 없다. 동시 취소의 단일 보정은 검증되지 않았다. |
| MS2.4 | 전체 변경 경로와 회귀 범위 | 일부 준비 | 재고 재현 테스트 4건은 있다. 수동 주문·수정까지 포함한 정책 적용, 두 번째 항목 오류 주입, 무제한 재고와 경계값 테스트는 확인되지 않는다. 기존 [재고 정책 ADR](docs/adr/0002-stock-reservation-policy.md)을 현재 구현·검증 결과로 확정해야 한다. |

### MS4 서브 마일스톤

| ID | 확인 단위 | 상태 | 근거와 다음 조건 |
| --- | --- | --- | --- |
| MS4.1 | 업무 상태와 결제 기록 | 일부 구현 | [모델](../../capybara_qr_order/app/models/__init__.py)에 Order/Payment가 있고 캐셔 확인 경로는 결제대기만 허용한다. 범용 상태 변경은 허용 문자열만 검사하며 전이 규칙이 없다. 결제 확인 경로의 Payment 갱신은 확인되지 않는다. |
| MS4.2 | 주문 스냅샷 | 일부 구현 | OrderDetail에 unit_price/subtotal은 있다. 이름 스냅샷은 없고 조회는 현재 Menu 이름을 사용한다. 메뉴 변경 전후 불변성 검증이 필요하다. |
| MS4.3 | 화면·API·SSE | 일부 연결·미검증 | [고객 API](../../mnu_pub_order_system/src/services/api.js), [고객 주문 화면](../../mnu_pub_order_system/src/pages/order/OrderPage.vue)에 호출·SSE 코드가 있다. [재고 스토어](../../mnu_pub_order_system/src/stores/inventoryStore.js)에는 로컬 샘플 상태가 남아 있다. 두 세션·재연결 결과 검증이 필요하다. |
| MS4.4 | 관리 권한·이용회차 | 미구현 또는 범위 결정 대기 | 앱 초기화와 라우트에서 관리 인증·인가 적용을 확인하지 못했다. table_sessions 모델도 확인되지 않는다. 최소 관리 권한을 구현하고 이용회차를 시연에 포함할지 결정해야 한다. |

### 검증 이력과 다음 작업

- PASS — Python compile()로 tests/__init__.py, conftest.py, test_a01_stock_defect.py 3개 문법 검사.
- 기존 평가 정정 — 전역 Python의 pytest 설치 여부를 기준으로 실행 불가로 판단한 것은 venv 확인 누락이었다. 프로젝트 테스트는 capybara_qr_order/venv/Scripts/python.exe를 기준으로 실행한다.
- 실행 완료 — capybara_qr_order에서 ./venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q tests 실행. 2 failed, 1 passed, 11 warnings. 실패 2건은 재고 차감·취소 복원 결함을 재현했고, 판매 불가 메뉴 주문 거절은 통과했다. SQLAlchemy Query.get() 관련 경고가 발생했다.
- PASS (2026-12-01 갱신) — Podman Compose로 로컬 환경을 기동하고 DB·시드·조회 API·화면을 검증했다. 실제 사용 런타임은 Podman이며, 독립 MySQL 트랜잭션 실험은 남아 있다.
- 정적 확인 — 저장소 루트 .github/workflows가 없고, 검색 범위에서 migration 실행 파일·관측 서비스·경쟁 실험 구현을 확인하지 못했다.

- PASS (2026-12-02 갱신) — ./scripts/test-mysql.ps1 환경 검사 5건 통과. MySQL·SQLite 전체는 각각 2 failed, 6 passed, 11 warnings. 기존 재고 결함 2건이 남아 있다. 전용 DB/계정/포트/볼륨/네트워크 분리와 동시 세션 차단 및 실행 후 테이블 0개를 확인했다.

- 갱신 (2026-12-02, MS1.3) — 재고 0/판매 가능 조합을 추가해 SQLite·MySQL 재현 테스트는 각각 3 failed, 1 passed이며 환경 검사 포함 전체는 3 failed, 6 passed, 10 warnings다. [재현 기록](../issues/stock-defect-reproduction.md)에 기대·실제 결과를 남겼다.

- 갱신 (2026-12-02, MS1.4) — 로그 검사 13건 통과. SQLite·MySQL 전체는 각각 3 failed, 19 passed, 27 warnings다. 커밋 전·후 예외는 unknown으로 기록하고 DB 실제 상태와 대조했다. stdout JSON 17개와 추가 조회의 별도 attempt_id, 요청 종료 정리·동시 요청 로그 분리를 확인했다.

MS1.1·MS1.2는 완료했다. MS1.3도 재고 0/판매 가능 경계값과 DB 상태 검증·재현 기록을 보완해 완료했다. MS1.4 요청별 JSON 단계 로그도 완료했다. 다음은 MS1.5의 정상·실패 실험 증거 통합 기록이다. 이후 MS2의 원자성 구현을 진행한다.

## 선택 확장

| 단계 | 목표 | 수용 조건 |
| --- | --- | --- |
| EX1 | Mock 결제·환불·대사 | 중복·역순 이벤트, 승인 응답 유실, 환불 한도와 거래 합계 검증 |
| EX2 | Outbox·ERP 모의 연동 | 주문과 이벤트 원자적 기록, 수신처 실패 후 재처리와 중복 효과 방지 |
| EX3 | 멀티매장 격리 | 다른 매장 ID·계정으로 조회·변경을 시도해 격리 확인 |
| EX4 | Prometheus 수치 집계 | 요청별 ID 없이 commit/rollback 횟수와 지연을 수집하고 로그 실험 결과와 대조 |

기존 SaaS 테마·입점·과금·파일럿 제안은 제품화 확장 자료다. 기존 백로그의 P0/P1은 과거 출시 우선순위이며 현재 작업 순서는 위 마일스톤을 따른다.

## 완료 기록과 근거

사용자는 정책과 결과를 검토하고 Codex는 구현·검증·분석을 지원한다. 단계마다 상태, 변경 기준, 환경, 실행 명령, 로그, API 응답, DB 상태, 테스트 결과와 미검증 항목을 남긴다. [완료 기준](../engineering/DEFINITION_OF_DONE.md)과 각 단계의 수용 조건으로 진척을 판정한다.

- [헌장](01_PROJECT_CHARTER.md), [개인 로드맵](06_TEAM_ROADMAP.md), [기존 백로그](03_PRODUCT_BACKLOG.md)
- [불변식 테스트 계획](10_DOMAIN_INVARIANTS_TESTS.md), [DB 변경 계획](11_DB_MIGRATION_PLAN.md), [결제·ERP 설계](05_PAYMENT_ERP.md)
