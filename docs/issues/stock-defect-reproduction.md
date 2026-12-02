# MS1.3 재고 결함 재현 기록

검증일 2026-12-02. 상태는 결함 재현 완료이며 재고 처리 결함은 미수정이다. 코드 기준은 HEAD ef13f00과 이번 작업의 재현 테스트 변경이다.

## 환경과 실행

프로젝트 venv의 Python과 MS1.2의 전용 Podman MySQL을 사용했다. MySQL 환경은 capybara-test 프로젝트, capybara_order_test DB, 127.0.0.1:13307, MySQL 8.0.46, REPEATABLE-READ다. SQLite는 메모리 DB로 별도 실행했다.

capybara_qr_order 디렉터리에서 실행한다.

```powershell
# 재현 테스트 4건
./venv/Scripts/python.exe -B -m pytest --mysql -p no:cacheprovider -q --tb=short tests/test_a01_stock_defect.py
./venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q --tb=short tests/test_a01_stock_defect.py

# 환경 검사 5건을 포함한 전체
./venv/Scripts/python.exe -B -m pytest --mysql -p no:cacheprovider -q --tb=no --disable-warnings tests
./venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q --tb=no --disable-warnings tests
```

컨테이너 준비는 저장소 루트의 ./scripts/test-mysql.ps1을 사용한다. 전체 명령은 기존 결함 때문에 종료 코드 1을 반환한다.

## 입력과 관측 결과

각 테스트는 메뉴 1개·테이블 1개를 별도 시드로 구성한다. 기본 재고는 5, 단가는 5,000이며 시작 주문·상세 건수는 0이다. 표의 결과는 SQLite와 MySQL에서 동일했다.

| 경우 | API 응답 | 기대 DB 상태 | 실제 DB 상태 | 결과 |
| --- | --- | --- | --- | --- |
| 2개 주문 | POST /order/submit → 201 | 재고 3, 주문·상세 각 1건 | 재고 5, 주문·상세 각 1건, 결제대기, 테이블 점유 | FAIL |
| 2개 주문 후 취소 | POST → 201, DELETE /cashier/order/delete → 200 | 최종 재고 5, 주문 취소 | 재고 5 → 주문 후 5 → 취소 후 7. 주문·상세 각 1건 보존, 취소 상태 | FAIL |
| 재고 0·판매 불가 | POST → 400 | 주문·상세 0건, 재고·점유 상태 유지 | 주문·상세 0건, 재고 0, 테이블 비점유 | PASS |
| 재고 0·판매 가능 | POST → 201 | 400 거절, 주문·상세 0건, 비점유 | 주문·상세 각 1건, 재고 0, 결제대기, 테이블 점유 | FAIL |

재현 테스트는 각각 3 failed, 1 passed, 10 warnings다. 환경 검사 포함 전체는 각각 3 failed, 6 passed, 10 warnings다. 경고는 기존 SQLAlchemy Query.get() 사용에서 발생한다.

## 원인과 수정 후 수용 조건

- [submit_order](../../capybara_qr_order/app/routes/order.py)는 메뉴 판매 가능 여부를 검사하고 주문·상세를 저장한다. 재고 잔량 검증과 차감이 빠져 있어 주문 저장과 재고가 어긋난다.
- [cancel_order](../../capybara_qr_order/app/routes/cashier.py)는 상세 수량을 재고에 더한다. 생성 시 차감이 없어 주문·취소 한 번으로 재고가 2 증가한다.
- 재고 0·판매 불가만 검사하던 기존 테스트를 두 판매 상태로 나눠, 판매 가능 표시가 재고 검증을 대신하던 빈틈을 드러냈다.

MS2에서 차감·복원 정책을 구현한 뒤 이 네 테스트가 모두 통과해야 한다. 동시성·무제한 재고·잘못된 수량·중간 실패는 해당 마일스톤의 추가 검증 대상이다.

## 관측 범위

[테스트](../../capybara_qr_order/tests/test_a01_stock_defect.py)는 요청 후 테스트 세션을 정리한 다음 SQLAlchemy Connection으로 DB 상태를 읽는다. MySQL에서는 별도 연결의 확정 상태를 확인한다. SQLite 메모리 엔진은 물리 연결의 분리를 보장하지 않는다.

판매 불가 요청의 DB 불변성은 세션 정리 후 상태를 기준으로 한다. 라우트 자체의 명시적 rollback과 실패 원자성은 MS2에서 검증한다. 요청별 단계 로그와 실행 중 트랜잭션 관측은 MS1.4·MS1.5에 남아 있다.

[마일스톤](../planning/MILESTONES.md)과 [로컬 환경 안내](../engineering/LOCAL_ENVIRONMENT.md)에서 현재 진행 상태와 DB 격리 방법을 확인할 수 있다.
