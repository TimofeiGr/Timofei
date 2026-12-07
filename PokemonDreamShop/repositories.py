"""Parameterized SQL; repositories never commit their caller's transaction."""

from models import Product


class ProductRepository:
    def __init__(self, connection):
        self.connection = connection

    @staticmethod
    def model(row):
        return Product(**dict(row)) if row else None

    def find(self, product_id):
        return self.model(
            self.connection.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        )

    def search(self, query="", category=""):
        rows = self.connection.execute(
            "SELECT * FROM products WHERE (CASEFOLD(name) LIKE ? OR CASEFOLD(description) LIKE ?) AND (? = ? OR category = ?) ORDER BY category, name",
            (f"%{query.casefold()}%", f"%{query.casefold()}%", category, "", category),
        ).fetchall()
        return [self.model(r) for r in rows]

    def categories(self):
        return self.connection.execute(
            "SELECT DISTINCT category FROM products ORDER BY category"
        ).fetchall()

    def decrease_stock(self, product_id, quantity):
        return (
            self.connection.execute(
                "UPDATE products SET stock = stock - ? WHERE id = ? AND stock >= ? AND is_purchasable = 1",
                (quantity, product_id, quantity),
            ).rowcount
            == 1
        )


class OrderRepository:
    def __init__(self, connection):
        self.connection = connection

    def existing(self, key, owner):
        return self.connection.execute(
            "SELECT id FROM orders WHERE request_key = ? AND owner_token = ?", (key, owner)
        ).fetchone()

    def insert(self, order, owner, key):
        cursor = self.connection.execute(
            "INSERT INTO orders (customer_name, phone, address, total, owner_token, request_key) VALUES (?, ?, ?, ?, ?, ?)",
            (order.customer_name, order.phone, order.address, order.calculate_total(), owner, key),
        )
        order_id = cursor.lastrowid
        self.connection.executemany(
            "INSERT INTO order_items (order_id, product_id, quantity, price) VALUES (?, ?, ?, ?)",
            [(order_id, i.product.id, i.quantity, i.price) for i in order.items],
        )
        return order_id

    def list_recent(self, owner):
        return self.connection.execute(
            "SELECT id, customer_name, phone, address, total, status, created_at FROM orders WHERE owner_token = ? ORDER BY created_at DESC, id DESC",
            (owner,),
        ).fetchall()
