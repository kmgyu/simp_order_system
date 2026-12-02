"""Shared fixtures. SQLite is the default; --mysql selects the test container."""

import os
import sys
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.engine import URL

# Config is imported before create_app(), so avoid inheriting development values.
os.environ["DB_USER"] = "test"
os.environ["DB_PASS"] = "test"
os.environ["DB_HOST"] = "localhost"
os.environ["DB_PORT"] = "3306"
os.environ["DB_NAME"] = "testdb"
os.environ["SECRET_KEY"] = "test-secret"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config as _config_module
_config_module.Config.SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"

from app import create_app
from app.models import db as _db, Category, Menu, StoreTable


def pytest_addoption(parser):
    parser.addoption(
        "--mysql",
        action="store_true",
        help="Use only the dedicated Podman MySQL test database on port 13307.",
    )


@pytest.fixture(scope="session")
def app(request):
    use_mysql = request.config.getoption("--mysql")
    _config_module.Config.SQLALCHEMY_DATABASE_URI = (
        URL.create(
            "mysql+pymysql",
            username="order_test",
            password="local-test-password",
            host="127.0.0.1",
            port=13307,
            database="capybara_order_test",
        )
        if use_mysql else "sqlite:///:memory:"
    )
    application = create_app()
    application.config["TESTING"] = True

    with application.app_context():
        # A separate connection holds the server lock even when tests commit.
        lock_connection = None
        try:
            if use_mysql:
                lock_connection = _db.engine.connect()
                database, account = lock_connection.execute(
                    text("SELECT DATABASE(), CURRENT_USER()")
                ).one()
                if database != "capybara_order_test" or account.split("@")[0] != "order_test":
                    raise pytest.UsageError("Refusing a non-test database connection.")
                acquired = lock_connection.scalar(
                    text("SELECT GET_LOCK('capybara_pytest_session', 0)")
                )
                if acquired != 1:
                    raise pytest.UsageError("Another pytest session owns the test database.")
            yield application
        finally:
            _db.session.remove()
            if lock_connection is not None:
                # Closing this connection also releases its MySQL advisory lock.
                lock_connection.close()
            _db.engine.dispose()


@pytest.fixture()
def db(app):
    """Create fresh model tables and clean up even after an assertion fails."""
    with app.app_context():
        _db.drop_all()
        _db.create_all()
        try:
            yield _db
        finally:
            _db.session.remove()
            _db.drop_all()


@pytest.fixture()
def client(app, db):
    return app.test_client()


@pytest.fixture()
def seed_data(app, db):
    """
    A01 재고 결함 재현에 필요한 최소 시드 데이터를 삽입한다.

    - 카테고리 1개
    - 메뉴: stock_quantity=5 인 유한 재고 메뉴 1개
    - 테이블: 1번
    """
    with app.app_context():
        category = Category(category_name="분식", display_order=1)
        _db.session.add(category)
        _db.session.flush()

        menu = Menu(
            category_id=category.category_id,
            menu_name="어묵탕",
            description="테스트용 메뉴",
            price=5000,
            is_available=True,
            stock_quantity=5,
        )
        _db.session.add(menu)

        table = StoreTable(table_id=1, is_occupied=False)
        _db.session.add(table)

        _db.session.commit()

        return {
            "menu_id": menu.menu_id,
            "table_id": table.table_id,
            "initial_stock": menu.stock_quantity,
        }
