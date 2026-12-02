"""Request/transaction logging must reflect actual calls without leaking payloads."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Barrier

import pytest
from sqlalchemy import func, select, text

from app.models import Menu, Order, OrderDetail, StoreTable
from app.transaction_logging import LOGGER, Session


@pytest.fixture()
def trace_events(app, caplog):
    LOGGER.addHandler(caplog.handler)
    try:
        yield lambda: [
            json.loads(record.getMessage())
            for record in caplog.records
            if record.name == LOGGER.name
        ]
    finally:
        LOGGER.removeHandler(caplog.handler)


def _payload(seed_data):
    return {
        "table_id": seed_data["table_id"],
        "depositor": "private-depositor-marker",
        "items": [{"menu_id": seed_data["menu_id"], "quantity": 2}],
    }


def _stages(events):
    return [event["stage"] for event in events]


def _assert_empty_order_state(db, seed_data):
    with db.engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(Order)) == 0
        assert connection.scalar(select(func.count()).select_from(OrderDetail)) == 0
        assert connection.scalar(select(Menu.stock_quantity)) == seed_data["initial_stock"]
        assert not connection.scalar(select(StoreTable.is_occupied))


def test_submit_logs_ordered_correlated_json(client, db, seed_data, trace_events):
    key = "private-idempotency-marker"
    response = client.post(
        "/order/submit", json=_payload(seed_data),
        headers={"X-Run-ID": "ms14-submit", "Idempotency-Key": key},
    )
    assert response.status_code == 201
    events = trace_events()
    stages = _stages(events)
    assert stages[0] == "request_received"
    assert stages[-1] == "request_finished"
    assert "session_transaction_started" in stages
    assert "connection_transaction_started" in stages
    assert stages.index("order_flushed") < stages.index("commit_requested")
    assert stages.index("commit_requested") < stages.index("commit_result")
    assert stages.index("commit_result") < stages.index("response_prepared")
    assert [event["sequence"] for event in events] == list(range(1, len(events) + 1))
    assert {event["request_id"] for event in events} == {response.headers["X-Request-ID"]}
    assert {event["run_id"] for event in events} == {"ms14-submit"}
    assert {event["operation"] for event in events} == {"order.submit"}
    assert response.headers["X-Run-ID"] == "ms14-submit"
    assert {event["idempotency_hash"] for event in events} == {
        hashlib.sha256(key.encode()).hexdigest()
    }
    assert all(len(event["attempt_id"]) == 32 for event in events)
    attempts = [event["attempt_id"] for event in events
                if event["stage"] == "session_transaction_started"]
    assert len(attempts) == len(set(attempts))
    flushed = next(event for event in events if event["stage"] == "order_flushed")
    committed = next(event for event in events if event["stage"] == "commit_result")
    assert flushed["attempt_id"] == committed["attempt_id"]
    assert all(datetime.fromisoformat(event["timestamp"]).utcoffset().total_seconds() == 0
               for event in events)
    assert [event["duration_ms"] for event in events] == sorted(
        event["duration_ms"] for event in events
    )
    assert all(event["duration_ms"] >= 0 for event in events)
    assert all(event["state"] == "uncommitted" for event in events if "state" in event)
    assert next(event for event in events if event["stage"] == "commit_result")["outcome"] == "succeeded"
    serialized = json.dumps(events)
    assert "private-depositor-marker" not in serialized
    assert key not in serialized
    assert "local-test-password" not in serialized
    with db.engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(Order)) == 1
        assert connection.scalar(select(func.count()).select_from(OrderDetail)) == 1


def test_cancel_logs_pending_stock_change(client, db, seed_data, trace_events, caplog):
    submitted = client.post("/order/submit", json=_payload(seed_data))
    assert submitted.status_code == 201
    caplog.clear()
    cancelled = client.delete(
        "/cashier/order/delete", json={"order_id": submitted.get_json()["order_id"]},
        headers={"X-Run-ID": "ms14-cancel"},
    )
    assert cancelled.status_code == 200
    events = trace_events()
    stages = _stages(events)
    assert events[0]["sequence"] == 1
    assert {event["operation"] for event in events} == {"order.cancel"}
    assert stages.index("inventory_change_requested") < stages.index("inventory_change_staged")
    assert stages.index("inventory_change_staged") < stages.index("commit_result")
    pending = next(event for event in events if event["stage"] == "inventory_change_staged")
    assert pending["state"] == "uncommitted"
    assert pending["stock_after"] == 7
    assert stages[-1] == "request_finished"
    with db.engine.connect() as connection:
        assert connection.scalar(select(Menu.stock_quantity)) == pending["stock_after"]
        assert connection.scalar(select(Order.order_status)) == "취소"


def test_early_rejection_has_no_transaction(client, trace_events):
    response = client.post("/order/submit", json={})
    assert response.status_code == 400
    events = trace_events()
    assert _stages(events) == [
        "request_received", "validation_rejected", "response_prepared", "request_finished"
    ]
    assert events[-1]["outcome"] == "rejected"


def test_late_rejection_logs_rollback_and_db_matches(client, db, seed_data, trace_events):
    payload = _payload(seed_data)
    payload["items"].append({"menu_id": 999999, "quantity": 1})
    response = client.post("/order/submit", json=payload)
    assert response.status_code == 400
    events = trace_events()
    stages = _stages(events)
    assert "order_flushed" in stages
    assert "order_detail_staged" in stages
    assert "commit_requested" not in stages
    assert stages.index("validation_rejected") < stages.index("rollback_requested")
    assert stages.index("rollback_requested") < stages.index("rollback_result")
    assert stages[-1] == "request_finished"
    rollback = next(event for event in events if event["stage"] == "rollback_result")
    assert rollback["outcome"] == "succeeded"
    assert rollback["source"] == "session_close"
    _assert_empty_order_state(db, seed_data)


def test_unhandled_exception_logs_only_error_type(client, db, seed_data, trace_events):
    payload = _payload(seed_data)
    payload["items"][0]["quantity"] = "private-invalid-quantity"
    with pytest.raises(ValueError):
        client.post("/order/submit", json=payload)
    events = trace_events()
    failure = next(event for event in events if event["stage"] == "request_exception")
    assert failure["error_type"] == "ValueError"
    assert "private-invalid-quantity" not in json.dumps(events)
    assert events[-1]["stage"] == "request_finished"
    assert events[-1]["outcome"] == "error"
    assert events[-1]["http_status"] is None
    assert any(event["stage"] == "rollback_result" and event["outcome"] == "succeeded"
               for event in events)
    _assert_empty_order_state(db, seed_data)


@pytest.mark.parametrize("commit_first", [False, True], ids=["before-commit", "after-commit"])
def test_commit_error_never_claims_success(
    client, db, seed_data, trace_events, monkeypatch, commit_first
):
    original_commit = Session.commit

    def fail_commit(session):
        if commit_first:
            original_commit(session)
        raise RuntimeError("private-commit-error")

    monkeypatch.setattr(Session, "commit", fail_commit)
    with pytest.raises(RuntimeError):
        client.post("/order/submit", json=_payload(seed_data))
    events = trace_events()
    commit_results = [event for event in events if event["stage"] == "commit_result"]
    assert len(commit_results) == 1
    assert commit_results[0]["outcome"] == "unknown"
    assert commit_results[0]["error_type"] == "RuntimeError"
    assert "private-commit-error" not in json.dumps(events)
    with db.engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(Order)) == int(commit_first)
        assert connection.scalar(select(func.count()).select_from(OrderDetail)) == int(commit_first)
        assert bool(connection.scalar(select(StoreTable.is_occupied))) is commit_first


def test_cleanup_error_never_claims_rollback_success(
    client, db, seed_data, trace_events, monkeypatch
):
    def fail_close(session):
        raise RuntimeError("private-close-error")

    with monkeypatch.context() as patch:
        patch.setattr(Session, "close", fail_close)
        with pytest.raises(RuntimeError):
            client.post("/order/submit", json=_payload(seed_data))
    db.session.remove()
    events = trace_events()
    rollback_results = [event for event in events if event["stage"] == "rollback_result"]
    assert len(rollback_results) == 1
    assert rollback_results[0]["outcome"] == "unknown"
    assert events[-1]["outcome"] == "error"
    assert "private-close-error" not in json.dumps(events)


def test_explicit_rollback_is_observed(app, db, trace_events):
    with app.test_request_context("/order/submit", method="POST", json={}):
        app.preprocess_request()
        db.session.execute(text("SELECT 1"))
        db.session.rollback()
        app.process_response(app.make_response(("", 204)))
    events = trace_events()
    rollback = next(event for event in events if event["stage"] == "rollback_result")
    assert rollback["source"] == "explicit"
    assert rollback["outcome"] == "succeeded"
    assert events[-1]["stage"] == "request_finished"


def test_bad_json_records_rejection(client, trace_events):
    response = client.post("/order/submit", data="{", content_type="application/json")
    assert response.status_code == 400
    events = trace_events()
    assert "validation_rejected" in _stages(events)
    assert "commit_requested" not in _stages(events)
    assert events[-1]["outcome"] == "rejected"


@pytest.mark.parametrize("run_id", ["invalid run id", "x" * 65])
def test_invalid_run_id_is_replaced(client, trace_events, run_id):
    response = client.post("/order/submit", json={}, headers={"X-Run-ID": run_id})
    events = trace_events()
    assert response.headers["X-Run-ID"] == response.headers["X-Request-ID"]
    assert all(event["run_id"] != run_id for event in events)


def test_parallel_requests_keep_separate_sequences(app, trace_events, monkeypatch):
    barrier = Barrier(2)
    original = app.view_functions["order.submit_order"]

    def synchronized_submit():
        barrier.wait(timeout=10)
        return original()

    monkeypatch.setitem(app.view_functions, "order.submit_order", synchronized_submit)

    def submit():
        with app.test_client() as client:
            response = client.post("/order/submit", json={}, headers={"X-Run-ID": "parallel"})
            assert response.status_code == 400
            return response.headers["X-Request-ID"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        request_ids = list(pool.map(lambda _: submit(), range(2)))
    assert len(set(request_ids)) == 2
    events = trace_events()
    attempt_ids = []
    for request_id in request_ids:
        group = [event for event in events if event["request_id"] == request_id]
        assert _stages(group) == [
            "request_received", "validation_rejected", "response_prepared", "request_finished"
        ]
        assert [event["sequence"] for event in group] == [1, 2, 3, 4]
        assert {event["run_id"] for event in group} == {"parallel"}
        attempt_ids.append(group[0]["attempt_id"])
    assert len(set(attempt_ids)) == 2
