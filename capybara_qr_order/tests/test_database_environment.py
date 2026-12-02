"""Checks database identity, InnoDB schema and fixture isolation."""

import pytest
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import DBAPIError

from app.models import Category


def test_database_identity(app, db, request):
    with app.app_context():
        if request.config.getoption("--mysql"):
            identity = db.session.execute(text(
                "SELECT DATABASE(), CURRENT_USER(), VERSION(), @@transaction_isolation"
            )).one()
            assert identity[0] == "capybara_order_test"
            assert identity[1].split("@")[0] == "order_test"
            assert identity[2].startswith("8.0.")
            assert identity[3] == "REPEATABLE-READ"
            assert db.engine.url.host == "127.0.0.1"
            assert db.engine.url.port == 13307
        else:
            assert db.engine.dialect.name == "sqlite"
            assert db.engine.url.database == ":memory:"


def test_schema_uses_expected_tables(app, db):
    with app.app_context():
        expected = set(db.metadata.tables)
        assert len(expected) == 7
        assert set(inspect(db.engine).get_table_names()) == expected
        if db.engine.dialect.name == "mysql":
            engines = db.session.execute(text(
                "SELECT ENGINE FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = DATABASE()"
            )).scalars().all()
            assert len(engines) == 7
            assert set(engines) == {"InnoDB"}


def test_committed_data_visible_from_independent_connection(app, db):
    with app.app_context():
        db.session.add(Category(category_name="fixture-isolation-probe"))
        db.session.commit()
        with db.engine.connect() as connection:
            assert connection.scalar(
                select(func.count()).select_from(Category)
            ) == 1


def test_each_test_starts_with_empty_tables(app, db):
    with app.app_context():
        for table in db.metadata.sorted_tables:
            assert db.session.scalar(
                select(func.count()).select_from(table)
            ) == 0, table.name


def test_mysql_account_cannot_read_development_schema(app, db):
    with app.app_context():
        if db.engine.dialect.name == "mysql":
            with db.engine.connect() as connection:
                with pytest.raises(DBAPIError) as caught:
                    connection.execute(text(
                        "SELECT COUNT(*) FROM capybara_order.orders"
                    ))
                # MySQL denies access before any development data is returned.
                assert caught.value.orig.args[0] in (1044, 1142)
        else:
            assert inspect(db.engine).get_schema_names() == ["main"]
