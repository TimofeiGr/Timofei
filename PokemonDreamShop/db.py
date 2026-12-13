"""SQLite connections, additive migration and explicit unit of work."""

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from seed import PRODUCTS

ROOT = Path(__file__).resolve().parent


class UnitOfWork:
    def __init__(self, connection):
        self.connection = connection

    def __enter__(self):
        self.connection.execute("BEGIN IMMEDIATE")
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type:
            self.connection.rollback()
        else:
            try:
                self.connection.commit()
            except sqlite3.Error:
                self.connection.rollback()
                raise


class Database:
    def __init__(self, path):
        self.path = Path(path)

    def connect(self):
        connection = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.create_function("CASEFOLD", 1, lambda v: str(v).casefold(), deterministic=True)
        return connection

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        existed = self.path.exists()
        with closing(self.connect()) as connection:
            tables = {
                r[0]
                for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            product_columns = {r[1] for r in connection.execute("PRAGMA table_info(products)")}
            needs_migration = "products" in tables and "is_purchasable" not in product_columns
            order_columns = {r[1] for r in connection.execute("PRAGMA table_info(orders)")}
            item_columns = {r[1] for r in connection.execute("PRAGMA table_info(order_items)")}
            migrate_names = "order_items" in tables and "product_name" not in item_columns
            if existed and (
                (
                    "products" in tables
                    and connection.execute("PRAGMA user_version").fetchone()[0] == 0
                )
                or migrate_names
                or needs_migration
                or ("products" in tables and "is_visible" not in product_columns)
                or ("orders" in tables and "owner_token" not in order_columns)
            ):
                backup_dir = self.path.parent / "backups"
                backup_dir.mkdir(exist_ok=True)
                backup = backup_dir / f"{self.path.stem}-{datetime.now():%Y%m%d-%H%M%S-%f}.db"
                with closing(sqlite3.connect(backup)) as destination:
                    connection.backup(destination)
            connection.executescript((ROOT / "database/schema.sql").read_text(encoding="utf-8"))
            with UnitOfWork(connection):
                if migrate_names:
                    connection.execute("ALTER TABLE order_items ADD COLUMN product_name TEXT")
                    # An older order can only recover the name available at migration time.
                    connection.execute(
                        "UPDATE order_items SET product_name = "
                        "(SELECT name FROM products WHERE products.id = order_items.product_id)"
                    )
                if needs_migration:
                    connection.execute(
                        "ALTER TABLE products ADD COLUMN is_purchasable INTEGER NOT NULL DEFAULT 1 CHECK (is_purchasable IN (0, 1))"
                    )
                    # Identify the existing special item only during the legacy migration.
                    connection.execute(
                        "UPDATE products SET is_purchasable = 0 WHERE name = ?",
                        ("Сон «Алые грёзы»",),
                    )
                if "products" in tables and "is_visible" not in product_columns:
                    connection.execute(
                        "ALTER TABLE products ADD COLUMN is_visible INTEGER NOT NULL DEFAULT 1 CHECK (is_visible IN (0, 1))"
                    )
                for column in ("owner_token", "request_key"):
                    if "orders" in tables and column not in order_columns:
                        connection.execute(f"ALTER TABLE orders ADD COLUMN {column} TEXT")
                connection.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS idx_order_request ON orders(request_key) WHERE request_key IS NOT NULL"
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS idx_orders_owner ON orders(owner_token)"
                )
                if not existed or "products" not in tables:
                    connection.executemany(
                        "INSERT INTO products (name, description, category, price, stock, accent_color, is_purchasable) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        PRODUCTS,
                    )
                # Older files and the original seed list express amounts in whole rubles.
                if connection.execute("PRAGMA user_version").fetchone()[0] == 0:
                    connection.execute("UPDATE products SET price = price * 100")
                    connection.execute("UPDATE order_items SET price = price * 100")
                    connection.execute("UPDATE orders SET total = total * 100")
                    connection.execute("PRAGMA user_version = 1")
