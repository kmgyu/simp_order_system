"""
pytest 공통 픽스처

SQLite in-memory DB로 MySQL 없이 단위 테스트를 실행한다.

구현 노트:
    create_app()이 config.py를 통해 MySQL URI를 읽는다.
    SQLAlchemy는 init_app() 시점에 URI를 확정하므로,
    환경변수를 'sqlite:///:memory:'로 주입한 뒤 create_app()을 호출해야 한다.

    DB_PORT 등 변수가 없으면 config.py의 URI 조립 식에서 'None' 문자열이 들어가
    SQLAlchemy URL 파싱 오류(ValueError: invalid literal for int())가 발생한다.
    따라서 아래에서 DATABASE_URL 전체를 직접 설정하는 방식을 사용한다.
"""

import os
import pytest

# ──────────────────────────────────────────────────────────────
# create_app() 호출 전에 SQLALCHEMY_DATABASE_URI를 확정한다.
# config.py가 os.getenv로 URI를 조립하므로 환경변수 주입이 필요하다.
# ──────────────────────────────────────────────────────────────
os.environ["DB_USER"] = "test"
os.environ["DB_PASS"] = "test"
os.environ["DB_HOST"] = "localhost"
os.environ["DB_PORT"] = "3306"
os.environ["DB_NAME"] = "testdb"
os.environ["SECRET_KEY"] = "test-secret"

# Flask-SQLAlchemy는 SQLALCHEMY_DATABASE_URI를 직접 오버라이드하면
# 위 환경변수보다 이 값이 우선한다.
# create_app()이 Config.SQLALCHEMY_DATABASE_URI를 사용하므로,
# Config 클래스 속성도 직접 패치한다.
import sys
# config 모듈 임포트 전에 패치를 적용하기 위해 경로를 추가한다.
sys.path.insert(0, str(os.path.join(os.path.dirname(__file__), "..")))

import config as _config_module
_config_module.Config.SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"

from app import create_app
from app.models import db as _db, Category, Menu, StoreTable


# ──────────────────────────────────────────
# 앱 픽스처 (세션 범위)
# ──────────────────────────────────────────
@pytest.fixture(scope="session")
def app():
    """테스트 전용 Flask 앱 인스턴스."""
    application = create_app()
    application.config["TESTING"] = True
    return application


# ──────────────────────────────────────────
# DB 픽스처 (함수 범위 — 테스트마다 초기화)
# ──────────────────────────────────────────
@pytest.fixture()
def db(app):
    """각 테스트 전에 테이블을 생성하고, 완료 후 제거한다."""
    with app.app_context():
        _db.create_all()
        yield _db
        _db.session.remove()
        _db.drop_all()


# ──────────────────────────────────────────
# Flask 테스트 클라이언트
# ──────────────────────────────────────────
@pytest.fixture()
def client(app, db):
    """HTTP 요청을 보낼 수 있는 테스트 클라이언트."""
    return app.test_client()


# ──────────────────────────────────────────
# 공통 시드 데이터 픽스처
# ──────────────────────────────────────────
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
