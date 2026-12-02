# 트랜잭션 화이트박스 관측 계획

기준일 2026-11-25. 적용 범위는 로컬 개발·테스트 환경의 주문·취소 실험이다. MS1.4의 주문·취소 JSON 단계 로그와 테스트 검증을 구현했다. Grafana·Loki·Alloy 설치와 연결은 후속 작업이다.

## 조회 도구와 도입 순서

Python logging으로 JSON 이벤트를 stdout에 출력한다. 초기에는 Podman Compose logs와 테스트 캡처로 이벤트를 확인하고, Grafana Alloy가 컨테이너 로그를 수집해 Loki에 전달하고 Grafana Explore에서 요청별로 검색하는 구성을 추가한다. 실험에 필요한 Grafana 조회 설정은 저장소에 보관해 재현한다.

| 선택지 | 추가 작업과 상대 부담 | 이번 적용 |
| --- | --- | --- |
| JSON 로그와 Compose logs | 앱 계측·상관관계 ID·로그 테스트, 가장 작음 | 첫 단계에서 사용 |
| Grafana·Loki·Alloy | 같은 계측에 수집·저장·조회 설정과 볼륨 관리 추가, 중간 | 브라우저 조회 기본 방향 |
| Prometheus | 수치 계측·수집·대시보드 구성 추가 | 커밋/롤백 횟수·지연 집계가 필요할 때 확장 |
| 별도 실험 페이지 | 조회 API·UI·접근 제어·테스트 유지보수 추가 | 기존 조회 도구의 부족한 기능이 확인되면 재검토 |

작업량 비교는 구성 요소를 바탕으로 한 추정이다. 소요 기간은 첫 계측과 수집 실험 후 산정한다. Prometheus는 수치 시계열 수집을 제공하며 Loki는 로그 저장·검색에 사용한다.

- [Prometheus 개요](https://prometheus.io/docs/introduction/overview/)
- [Loki Docker/Compose와 Alloy 설치](https://grafana.com/docs/loki/latest/setup/install/docker/)

## 단계 이벤트

최소 기록 단계는 요청 수신, 검증 완료/거절, DB 트랜잭션 시작 관측, 재고 변경 시도/결과, 주문·상세 저장, commit 요청/성공, rollback 요청/성공/실패, 응답 완료다. 실제 실행된 이벤트만 기록한다. SQLAlchemy 세션의 논리 트랜잭션과 실제 DB 트랜잭션을 구분해 의미를 정의한다.

각 이벤트에는 UTC timestamp, request_id, 실험 실행 run_id, 트랜잭션 시도 attempt_id, 요청 내 sequence, operation, stage, outcome, duration_ms를 둔다. 필요한 경우 order_id, menu_id, 수량 변화와 안전한 오류 분류를 더한다. 멱등키 원문 대신 해시를 사용하고 본문 전체와 SQL 바인딩 값은 기록하지 않는다.

rollback된 주문 ID와 flush된 값도 미확정 상태로 표시한다. commit 성공은 DB 호출이 성공한 뒤 기록한다. 결과를 확정할 수 없는 연결 유실은 unknown으로 남기고 멱등 조회 및 독립 DB 검증으로 확인한다. 프로세스 종료나 수집 장애로 마지막 로그가 유실될 수 있으므로 마지막 이벤트의 부재만으로 rollback을 판정하지 않는다.

동시 요청의 순서는 각 요청의 sequence와 attempt_id로 해석한다. 락 획득은 계측 근거가 있을 때만 표시한다. SQL 소요 시간만으로 락 대기 시간을 확정하지 않고, 필요 시 MySQL의 락·트랜잭션 관측 정보를 별도로 수집한다.

request_id·order_id·멱등키 해시는 Loki의 고유값이 많은 인덱스 라벨로 사용하지 않고 JSON 필드로 검색한다. Prometheus 확장 시에도 요청별 ID를 라벨로 사용하지 않는다.

## 필수 실험과 확인 지점

| 실험 | 확인할 단계와 결과 |
| --- | --- |
| 정상 주문 | 검증 → 변경 → commit 성공, 독립 연결에서 주문·상세·재고 확인 |
| 두 번째 항목 실패 | 첫 변경 시도 → 오류 → rollback 완료, 주문·상세·재고·테이블 상태가 시작 상태로 복구 |
| 마지막 재고 경쟁 | 요청별 변경 결과와 commit/rollback을 구분, 성공 1건·주문 1건·재고 0 |
| 중복 요청과 응답 유실 | 최초 시도와 재시도를 구분, 주문 ID와 재고 효과가 단일 결과로 수렴 |
| 동시 취소 | 보정 적용/중복 거절을 구분, 복원 1회 |
| 교착·대기 실패 | 실패 분류와 rollback, 재시도 attempt를 연결하고 중복 효과 확인 |

화이트박스 확인은 관측 가능한 이벤트와 테스트용 동기화 지점으로 수행한다. 단계 일시정지·오류 주입은 명시적인 로컬 테스트 설정에서만 활성화하며 제한 시간과 실패 시 정리 절차를 둔다. 정상 실행에는 추가 대기 시간을 넣지 않는다.

## 완료 조건

한 실험 run_id와 request_id로 이벤트 순서와 commit/rollback 결과를 조회할 수 있고, DB 전후 상태와 테스트 assertion이 일치해야 한다. 동시 실험은 독립 연결과 시작 장벽으로 구성하고 환경·DB 버전·격리수준을 기록한다.

Grafana 조회 결과와 같은 요청의 원본 JSON 로그를 비교하고 수집기 재시작 시 유실·중복 여부도 기록한다. 수집 시각과 이벤트 시각을 구분한다. 로컬 조회 포트는 localhost에 제한하고 예제 계정·인증 설정과 보관·정리 방법을 실행 문서에 적는다.

진척은 [마일스톤](../planning/MILESTONES.md)에서 관리한다.

## MS1.4 구현과 검증 (2026-12-02)

현재 구현 범위는 POST /order/submit과 DELETE /cashier/order/delete다. [계측 모듈](../../capybara_qr_order/app/transaction_logging.py)은 Python logging으로 JSON 한 줄을 stdout에 출력한다. 요청 종료 시 세션 정리를 명시적으로 수행한 뒤 request_finished를 기록한다. 기존 업무 처리와 MS1.3의 재고 결함 3건은 회귀 테스트로 대조했다.

### 식별자와 시간

| 필드 | 의미 |
| --- | --- |
| request_id | 서버가 요청마다 새로 발급하는 UUID hex. X-Request-ID 응답 헤더로 확인 |
| run_id | X-Run-ID의 영문·숫자·점·밑줄·하이픈 식별자, 최대 64자. 누락·형식 오류는 request_id로 대체 |
| attempt_id | 첫 시도는 요청 수신 시 미리 발급. SQLAlchemy 루트 세션 트랜잭션을 다시 시작하면 새로 발급 |
| sequence | 요청 내부에서 1부터 증가하는 순번 |
| timestamp | UTC 이벤트 시각 |
| duration_ms | 요청 시작 이후 누적 경과 시간 |
| operation | order.submit 또는 order.cancel |
| stage / outcome | 실제 관측 단계와 결과 |

run_id는 X-Run-ID 응답 헤더에도 반환한다. 실험용 식별자에는 개인정보를 넣지 않는다. Idempotency-Key가 있으면 SHA-256 해시만 기록한다. 업무상 멱등 처리는 MS3에서 구현한다.

### 이벤트 해석

| 단계 | 관측 의미 |
| --- | --- |
| request_received | 요청 처리 시작 |
| session_transaction_started | SQLAlchemy 루트 세션 트랜잭션 시작 |
| connection_transaction_started | Session.after_begin에서 관측한 SQLAlchemy Connection 트랜잭션. scope로 계층을 표시 |
| validation_completed / validation_rejected | 기존 검사 통과 또는 거절. 제출의 completed는 required_fields_and_table 범위 |
| table_staged / order_staged / order_flushed / order_detail_staged | 변경 준비 및 명시적 flush. state=uncommitted |
| inventory_observed | 제출 경로에서 읽은 현재 재고와 수량 |
| inventory_change_requested / inventory_change_staged | 취소 경로에서 재고 증가 시도와 미확정 변경 |
| commit_requested / commit_result | Session.commit 호출과 반환 결과 |
| rollback_requested / rollback_result | 명시적 rollback 또는 Session.close 정리 호출과 반환 결과 |
| response_prepared | HTTP 응답 작성 완료. 실제 네트워크 전달 완료는 별도 확인 대상 |
| request_exception / request_cleanup_failed | 안전한 예외 종류와 오류 분류 |
| request_finished | 세션 정리 이후 요청 관측 종료 |

commit/rollback 결과는 호출이 정상 반환하면 succeeded, 예외가 발생하면 unknown으로 기록한다. scope=sqlalchemy_session은 세션 API의 관측 범위다. DB 연결 유실 뒤 실제 확정 상태는 별도 조회로 확인한다. rollback의 source=explicit과 session_close로 호출 원인을 구분한다. 응답 작성 전에 예외가 전파된 테스트에서는 http_status=null로 기록한다.

주문 커밋 후 만료된 ORM 속성을 읽으면 추가 조회 트랜잭션이 시작될 수 있다. 이 조회에는 새 attempt_id가 붙고 요청 종료 시 정리된다. 실제 MySQL 제출 검증에서는 요청별 17개 JSON 이벤트를 확인했고 commit_result와 이후 조회 정리는 서로 다른 attempt_id로 연결됐다.

InnoDB 내부 트랜잭션 ID·락 획득·SQL별 소요 시간은 후속 관측 대상이다. 현재 begin 이벤트는 SQLAlchemy 계층의 관측을 뜻한다. 입금자명·요청 본문·원문 멱등키·SQL 바인딩·예외 메시지는 구조화 이벤트에서 제외했다.

### 실행과 확인

백엔드 컨테이너가 실행 중일 때 저장소 루트에서 확인한다.

```powershell
podman compose logs -f backend
```

서버 시작과 기본 접근 로그도 함께 표시된다. 거래 이벤트 한 줄은 JSON 형식이다. 바로 재현하려면 프로젝트 venv를 사용해 capybara_qr_order 디렉터리에서 실행한다. MySQL은 MS1.2 테스트 컨테이너를 먼저 준비한다.

```powershell
# 단계 로그 검증
./venv/Scripts/python.exe -B -m pytest --mysql -p no:cacheprovider -q tests/test_transaction_logging.py
./venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q tests/test_transaction_logging.py

# 정상 주문 JSON 이벤트를 stdout에서 확인
./venv/Scripts/python.exe -B -m pytest --mysql -s -p no:cacheprovider -q tests/test_transaction_logging.py::test_submit_logs_ordered_correlated_json
```

[로그 테스트](../../capybara_qr_order/tests/test_transaction_logging.py)는 13건이다. 정상 주문·취소, 조기 거절·두 번째 항목 실패, 처리 예외, 커밋 전·후 예외, 정리 실패, 명시적 rollback, 잘못된 JSON, 식별자 검증과 동시 요청 로그 분리를 확인한다. 예외 주입은 pytest monkeypatch에 한정된다.

SQLite·전용 MySQL 전체 결과는 각각 3 failed, 19 passed, 27 warnings다. 실패 3건은 MS1.3 재고 결함이며 로그 검사 13건은 통과했다. 단계 결과와 독립 DB 조회를 대조했다. Grafana·Loki·Alloy 구성은 MS3에, 실험 실행 기록의 통합은 MS1.5에 남아 있다.
