"""JSON transaction events for the order submission and cancellation experiments."""

import hashlib
import json
import logging
import re
import sys
from datetime import datetime, timezone
from time import perf_counter
from uuid import uuid4

from flask import g, has_request_context, request
from flask_sqlalchemy.session import Session
from sqlalchemy import event


LOGGER = logging.getLogger("capybara.transactions")
OPERATIONS = {"order.submit_order": "order.submit", "cashier.cancel_order": "order.cancel"}
SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


def _trace():
    if has_request_context():
        return g.get("transaction_trace")
    return None


def log_stage(stage, outcome="observed", **fields):
    trace = _trace()
    if trace is None:
        return
    trace["sequence"] += 1
    if stage == "validation_rejected":
        trace["validation_rejected"] = True
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "request_id": trace["request_id"],
        "run_id": trace["run_id"],
        "attempt_id": trace["attempt_id"],
        "sequence": trace["sequence"],
        "operation": trace["operation"],
        "stage": stage,
        "outcome": outcome,
        "duration_ms": round((perf_counter() - trace["started"]) * 1000, 3),
        **fields,
    }
    if trace["idempotency_hash"] is not None:
        payload["idempotency_hash"] = trace["idempotency_hash"]
    LOGGER.info(json.dumps(payload, ensure_ascii=False))


class ObservedSession(Session):
    def commit(self):
        log_stage("commit_requested", "pending", scope="sqlalchemy_session")
        try:
            super().commit()
        except Exception as error:
            log_stage("commit_result", "unknown", scope="sqlalchemy_session", error_type=type(error).__name__)
            raise
        log_stage("commit_result", "succeeded", scope="sqlalchemy_session")

    def rollback(self):
        active = self.in_transaction()
        if active:
            log_stage("rollback_requested", "pending", scope="sqlalchemy_session", source="explicit")
        try:
            super().rollback()
        except Exception as error:
            if active:
                log_stage("rollback_result", "unknown", scope="sqlalchemy_session", error_type=type(error).__name__)
            raise
        if active:
            log_stage("rollback_result", "succeeded", scope="sqlalchemy_session", source="explicit")

    def close(self):
        active = self.in_transaction()
        if active:
            log_stage("rollback_requested", "pending", scope="sqlalchemy_session", source="session_close")
        try:
            super().close()
        except Exception as error:
            if active:
                log_stage("rollback_result", "unknown", scope="sqlalchemy_session", error_type=type(error).__name__)
            raise
        if active:
            log_stage("rollback_result", "succeeded", scope="sqlalchemy_session", source="session_close")


@event.listens_for(ObservedSession, "after_transaction_create")
def _session_transaction_created(session, transaction):
    trace = _trace()
    if trace is not None and transaction.parent is None:
        if trace["transaction_count"]:
            trace["attempt_id"] = uuid4().hex
        trace["transaction_count"] += 1
        log_stage("session_transaction_started", scope="sqlalchemy_session")


@event.listens_for(ObservedSession, "after_begin")
def _connection_transaction_started(session, transaction, connection):
    log_stage(
        "connection_transaction_started",
        scope="sqlalchemy_connection",
        database_engine=connection.dialect.name,
    )


def init_transaction_logging(app):
    from app.models import db

    if not any(getattr(handler, "transaction_json", False) for handler in LOGGER.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.transaction_json = True
        handler.setFormatter(logging.Formatter("%(message)s"))
        LOGGER.addHandler(handler)
    LOGGER.setLevel(logging.INFO)
    LOGGER.propagate = False

    @app.before_request
    def start_transaction_trace():
        operation = OPERATIONS.get(request.endpoint)
        if operation is None:
            return
        request_id = uuid4().hex
        run_id = request.headers.get("X-Run-ID", "")
        if SAFE_ID.fullmatch(run_id) is None:
            run_id = request_id
        key = request.headers.get("Idempotency-Key")
        g.transaction_trace = {
            "request_id": request_id,
            "run_id": run_id,
            "attempt_id": uuid4().hex,
            "sequence": 0,
            "operation": operation,
            "started": perf_counter(),
            "transaction_count": 0,
            "validation_rejected": False,
            "idempotency_hash": hashlib.sha256(key.encode()).hexdigest() if key else None,
            "http_status": None,
        }
        log_stage("request_received")

    @app.after_request
    def trace_response(response):
        trace = _trace()
        if trace is None:
            return response
        trace["http_status"] = response.status_code
        if 400 <= response.status_code < 500 and not trace["validation_rejected"]:
            log_stage("validation_rejected", "rejected", reason="http_error")
        log_stage("response_prepared", http_status=response.status_code)
        response.headers["X-Request-ID"] = trace["request_id"]
        response.headers["X-Run-ID"] = trace["run_id"]
        return response

    @app.teardown_request
    def finish_transaction_trace(error):
        trace = _trace()
        if trace is None:
            return
        status = trace["http_status"]
        outcome = "error" if error is not None or status is None or status >= 500 else (
            "rejected" if status >= 400 else "succeeded"
        )
        if error is not None:
            log_stage("request_exception", "error", error_type=type(error).__name__)
        try:
            # Normal Flask app-context cleanup also removes this session.
            # Do it here so rollback and trace completion have an explicit order,
            # including tests that keep an outer app context alive.
            db.session.remove()
        except Exception as cleanup_error:
            outcome = "error"
            log_stage("request_cleanup_failed", "unknown", error_type=type(cleanup_error).__name__)
            raise
        finally:
            log_stage("request_finished", outcome, http_status=status)
            g.pop("transaction_trace", None)
