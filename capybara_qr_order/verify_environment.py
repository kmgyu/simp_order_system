"""Read-only verification of the local MS1.1 database and seed environment."""

import json
import sys

from sqlalchemy import create_engine, text

from config import Config


EXPECTED_TABLES = {
    "categories", "store_tables", "menus", "orders",
    "order_details", "payments", "qr_codes",
}


def verify():
    engine = create_engine(
        Config.SQLALCHEMY_DATABASE_URI,
        connect_args={"connect_timeout": 5},
    )
    try:
        with engine.connect() as connection:
            metadata = connection.execute(
                text("SELECT VERSION(), @@transaction_isolation")
            ).one()
            rows = connection.execute(text(
                "SELECT TABLE_NAME, ENGINE FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = DATABASE()"
            )).all()
            tables = dict(rows)
            if not EXPECTED_TABLES.issubset(tables):
                raise ValueError("Required schema tables are missing.")
            if any(tables[name] != "InnoDB" for name in EXPECTED_TABLES):
                raise ValueError("Required tables must use InnoDB.")

            seed_checks = {
                "categories": ("category_id", 3),
                "store_tables": ("table_id", 12),
                "menus": ("menu_id", 9),
                "qr_codes": ("qr_id", 12),
            }
            counts = {}
            # Identifiers come only from the fixed schema above.
            for table, (column, expected) in seed_checks.items():
                count = connection.execute(
                    text(f"SELECT COUNT(*) FROM {table} WHERE {column} BETWEEN 1 AND :last"),
                    {"last": expected},
                ).scalar_one()
                if count != expected:
                    raise ValueError(f"Required seed IDs are missing from {table}.")
                counts[table] = count

            print(json.dumps({
                "result": "PASS",
                "database_version": metadata[0],
                "isolation_level": metadata[1],
                "innodb_tables": len(EXPECTED_TABLES),
                "seed_counts": counts,
            }))
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        verify()
    except Exception as error:
        # Connection errors can contain credentials or internal connection details.
        print(f"Environment verification failed ({type(error).__name__}).", file=sys.stderr)
        sys.exit(1)
