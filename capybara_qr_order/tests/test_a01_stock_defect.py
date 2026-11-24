"""
A01 재고 결함 재현 테스트

결함 설명:
    - order.py submit_order(): 주문 생성 시 stock_quantity를 차감하지 않는다.
    - cashier.py cancel_order(): 취소 시 stock_quantity를 증가시킨다.
    → 주문 후 취소하면 재고가 초기값보다 늘어나는 부풀림(inflation) 결함이 발생한다.

테스트 상태:
    이 파일의 테스트는 결함이 수정되기 전까지 FAIL이 정상(Red 단계)이다.
    3단계 버그 픽스 완료 후 모두 PASS(Green)로 전환되어야 한다.

    TC-A01-1: 주문 생성 후 재고 차감 확인 → 현재 FAIL (차감 로직 없음)
    TC-A01-2: 주문 취소 후 재고 부풀림 없음 확인 → 현재 FAIL (증가만 발생)
"""

import json
import pytest
from app.models import Menu


# ──────────────────────────────────────────────────────────────────────────────
# 헬퍼
# ──────────────────────────────────────────────────────────────────────────────

def _submit_order(client, table_id, menu_id, quantity=2):
    """POST /order/submit 요청을 보내고 응답을 반환한다."""
    payload = {
        "table_id": table_id,
        "depositor": "테스터",
        "items": [{"menu_id": menu_id, "quantity": quantity}],
    }
    return client.post(
        "/order/submit",
        data=json.dumps(payload),
        content_type="application/json",
    )


def _cancel_order(client, order_id):
    """DELETE /cashier/order/delete 요청을 보내고 응답을 반환한다."""
    payload = {"order_id": order_id}
    return client.delete(
        "/cashier/order/delete",
        data=json.dumps(payload),
        content_type="application/json",
    )


def _get_stock(app, menu_id):
    """DB에서 menu_id의 현재 stock_quantity를 조회한다."""
    with app.app_context():
        menu = Menu.query.get(menu_id)
        return menu.stock_quantity


# ──────────────────────────────────────────────────────────────────────────────
# TC-A01-1: 주문 생성 시 재고가 차감되어야 한다
# ──────────────────────────────────────────────────────────────────────────────

def test_stock_decremented_after_submit(app, client, seed_data):
    """
    [TC-A01-1] submit_order 호출 후 menu.stock_quantity가 주문 수량만큼 감소해야 한다.

    기대값: initial_stock(5) - order_quantity(2) = 3
    현재 동작(결함): 차감 없이 초기값 5 그대로 → FAIL
    """
    menu_id = seed_data["menu_id"]
    table_id = seed_data["table_id"]
    initial_stock = seed_data["initial_stock"]   # 5
    order_quantity = 2

    resp = _submit_order(client, table_id, menu_id, quantity=order_quantity)
    assert resp.status_code == 201, f"주문 생성 실패: {resp.get_json()}"

    stock_after = _get_stock(app, menu_id)
    expected = initial_stock - order_quantity   # 3

    assert stock_after == expected, (
        f"[TC-A01-1 FAIL] 재고 차감 결함 확인\n"
        f"  초기 재고: {initial_stock}\n"
        f"  주문 수량: {order_quantity}\n"
        f"  기대 재고: {expected}\n"
        f"  실제 재고: {stock_after}  ← 차감이 이루어지지 않음"
    )


# ──────────────────────────────────────────────────────────────────────────────
# TC-A01-2: 주문 취소 후 재고가 초기값보다 늘어나면 안 된다
# ──────────────────────────────────────────────────────────────────────────────

def test_stock_not_inflated_after_cancel(app, client, seed_data):
    """
    [TC-A01-2] 주문 생성 → 취소 사이클 후 stock_quantity가 초기값과 같아야 한다.

    현재 동작(결함):
        - 주문 생성 시 차감 없음 → stock = 5
        - 취소 시 +2 증가        → stock = 7  (초기값 5 초과)
    기대 동작(수정 후):
        - 주문 생성 시 -2        → stock = 3
        - 취소 시 +2 복구        → stock = 5  (초기값과 동일)
    """
    menu_id = seed_data["menu_id"]
    table_id = seed_data["table_id"]
    initial_stock = seed_data["initial_stock"]   # 5
    order_quantity = 2

    # 1) 주문 생성
    resp = _submit_order(client, table_id, menu_id, quantity=order_quantity)
    assert resp.status_code == 201, f"주문 생성 실패: {resp.get_json()}"
    order_id = resp.get_json()["order_id"]

    # 2) 주문 취소
    resp_cancel = _cancel_order(client, order_id)
    assert resp_cancel.status_code == 200, f"주문 취소 실패: {resp_cancel.get_json()}"

    stock_after_cancel = _get_stock(app, menu_id)

    assert stock_after_cancel == initial_stock, (
        f"[TC-A01-2 FAIL] 재고 부풀림(inflation) 결함 확인\n"
        f"  초기 재고:          {initial_stock}\n"
        f"  주문 후 기대 재고:  {initial_stock - order_quantity} (현재 미차감)\n"
        f"  취소 후 실제 재고:  {stock_after_cancel}  ← 초기값보다 {stock_after_cancel - initial_stock} 증가\n"
        f"  취소 후 기대 재고:  {initial_stock}  (주문 전 상태로 복원)"
    )


# ──────────────────────────────────────────────────────────────────────────────
# TC-A01-3: 재고 0인 메뉴는 주문 거절되어야 한다 (경계값)
# ──────────────────────────────────────────────────────────────────────────────

def test_order_rejected_when_stock_zero(app, client, db, seed_data):
    """
    [TC-A01-3] stock_quantity=0이고 is_available=False인 메뉴는 주문 시 400을 반환해야 한다.

    이 테스트는 is_available 체크에만 의존하므로 버그 픽스 전후 모두 동일하게 동작해야 한다.
    (품절 처리의 정합성 확인용)
    """
    menu_id = seed_data["menu_id"]
    table_id = seed_data["table_id"]

    # 메뉴를 품절 상태로 변경
    with app.app_context():
        menu = Menu.query.get(menu_id)
        menu.stock_quantity = 0
        menu.is_available = False
        db.session.commit()

    resp = _submit_order(client, table_id, menu_id, quantity=1)
    assert resp.status_code == 400, (
        f"[TC-A01-3 FAIL] 품절 메뉴 주문 거절 실패\n"
        f"  기대 상태코드: 400\n"
        f"  실제 상태코드: {resp.status_code}"
    )
