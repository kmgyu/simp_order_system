"""MS1.3 stock-defect reproduction. Failing assertions remain regression tests."""

import pytest
from sqlalchemy import func, select

from app.models import Menu, Order, OrderDetail, StoreTable


def _submit_order(client, table_id, menu_id, quantity=2):
    return client.post(
        "/order/submit",
        json={
            "table_id": table_id,
            "depositor": "테스터",
            "items": [{"menu_id": menu_id, "quantity": quantity}],
        },
    )


def _cancel_order(client, order_id):
    return client.delete("/cashier/order/delete", json={"order_id": order_id})


def _database_state(app, db, menu_id, table_id):
    # End the request's test-scoped session before observing committed state.
    # This does not prove that the route itself implements explicit rollback.
    db.session.remove()
    with app.app_context():
        with db.engine.connect() as connection:
            return {
                "stock": connection.scalar(
                    select(Menu.stock_quantity).where(Menu.menu_id == menu_id)
                ),
                "orders": connection.scalar(select(func.count()).select_from(Order)),
                "details": connection.scalar(select(func.count()).select_from(OrderDetail)),
                "order_status": connection.scalar(select(Order.order_status)),
                "table_occupied": bool(connection.scalar(
                    select(StoreTable.is_occupied).where(StoreTable.table_id == table_id)
                )),
            }


def test_stock_decremented_after_submit(app, client, db, seed_data):
    """A committed order must reduce finite stock by its quantity."""
    menu_id = seed_data["menu_id"]
    table_id = seed_data["table_id"]
    before = _database_state(app, db, menu_id, table_id)

    response = _submit_order(client, table_id, menu_id, quantity=2)
    assert response.status_code == 201, response.get_json()

    after = _database_state(app, db, menu_id, table_id)
    assert after["orders"] == before["orders"] + 1
    assert after["details"] == before["details"] + 1
    assert after["order_status"] == "결제대기"
    assert after["table_occupied"] is True
    assert after["stock"] == before["stock"] - 2, (
        f"Stock decrement missing. before={before}, after={after}"
    )


def test_stock_not_inflated_after_cancel(app, client, db, seed_data):
    """Submitting and cancelling an order must restore the initial stock."""
    menu_id = seed_data["menu_id"]
    table_id = seed_data["table_id"]
    before = _database_state(app, db, menu_id, table_id)

    response = _submit_order(client, table_id, menu_id, quantity=2)
    assert response.status_code == 201, response.get_json()
    after_submit = _database_state(app, db, menu_id, table_id)

    cancelled = _cancel_order(client, response.get_json()["order_id"])
    assert cancelled.status_code == 200, cancelled.get_json()

    after_cancel = _database_state(app, db, menu_id, table_id)
    assert after_cancel["orders"] == before["orders"] + 1
    assert after_cancel["details"] == before["details"] + 1
    assert after_cancel["order_status"] == "취소"
    assert after_cancel["stock"] == before["stock"], (
        f"Stock inflated. before={before}, "
        f"after_submit={after_submit}, after_cancel={after_cancel}"
    )


@pytest.mark.parametrize("is_available", [False, True], ids=["disabled", "available"])
def test_order_rejected_when_stock_zero(app, client, db, seed_data, is_available):
    """Zero stock must reject an order regardless of the availability flag."""
    menu_id = seed_data["menu_id"]
    table_id = seed_data["table_id"]
    with app.app_context():
        menu = db.session.get(Menu, menu_id)
        menu.stock_quantity = 0
        menu.is_available = is_available
        db.session.commit()

    before = _database_state(app, db, menu_id, table_id)
    response = _submit_order(client, table_id, menu_id, quantity=1)
    after = _database_state(app, db, menu_id, table_id)

    assert response.status_code == 400, (
        f"Zero-stock order accepted: status={response.status_code}, "
        f"available={is_available}, before={before}, after={after}"
    )
    assert after == before, f"Rejected request changed committed state: {before} -> {after}"
