"""Parameterized SQL; repositories never commit their caller's transaction."""

from models import Product


class ProductRepository:
    def __init__(self, connection):
        self.connection = connection

    @staticmethod
    def model(row):
        return Product(**dict(row)) if row else None

    def find(self, product_id, *, include_hidden=False):
        return self.model(
            self.connection.execute(
                "SELECT * FROM products WHERE id = ? AND (is_visible = 1 OR ?)",
                (product_id, include_hidden),
            ).fetchone()
        )

    def search(self, query="", category=""):
        rows = self.connection.execute(
            "SELECT * FROM products WHERE is_visible = 1 AND (CASEFOLD(name) LIKE ? OR CASEFOLD(description) LIKE ?) AND (? = ? OR category = ?) ORDER BY category, name",
            (f"%{query.casefold()}%", f"%{query.casefold()}%", category, "", category),
        ).fetchall()
        return [self.model(r) for r in rows]

    def all_for_admin(self):
        return [
            self.model(r)
            for r in self.connection.execute("SELECT * FROM products ORDER BY id DESC").fetchall()
        ]

    def create(self, values):
        cursor = self.connection.execute(
            "INSERT INTO products (name, description, category, price, stock, accent_color, is_purchasable, is_visible) VALUES (?, ?, ?, ?, ?, ?, ?, 1)",
            (
                values["name"],
                values["description"],
                values["category"],
                values["price"],
                values["stock"],
                values["accent_color"],
                values["is_purchasable"],
            ),
        )
        return cursor.lastrowid

    def update(self, product_id, values):
        return (
            self.connection.execute(
                "UPDATE products SET name=?, description=?, category=?, price=?, stock=?, accent_color=?, is_purchasable=? WHERE id=?",
                (
                    values["name"],
                    values["description"],
                    values["category"],
                    values["price"],
                    values["stock"],
                    values["accent_color"],
                    values["is_purchasable"],
                    product_id,
                ),
            ).rowcount
            == 1
        )

    def hide(self, product_id):
        return (
            self.connection.execute(
                "UPDATE products SET is_visible = 0 WHERE id = ?", (product_id,)
            ).rowcount
            == 1
        )

    def restore(self, product_id):
        return (
            self.connection.execute(
                "UPDATE products SET is_visible = 1 WHERE id = ?", (product_id,)
            ).rowcount
            == 1
        )

    def categories(self):
        return self.connection.execute(
            "SELECT DISTINCT category FROM products WHERE is_visible = 1 ORDER BY category"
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
            "INSERT INTO order_items (order_id, product_id, product_name, quantity, price) VALUES (?, ?, ?, ?, ?)",
            [(order_id, i.product.id, i.product.name, i.quantity, i.price) for i in order.items],
        )
        return order_id

    def list_recent(self, owner):
        return self.connection.execute(
            "SELECT id, customer_name, phone, address, total, status, created_at FROM orders WHERE owner_token = ? ORDER BY created_at DESC, id DESC",
            (owner,),
        ).fetchall()

    def all_for_admin(self):
        return self.connection.execute(
            "SELECT id, customer_name, phone, address, total, status, created_at FROM orders ORDER BY created_at DESC, id DESC"
        ).fetchall()

    def items_by_order(self):
        grouped = {}
        for row in self.connection.execute(
            "SELECT order_id, product_name, quantity, price FROM order_items ORDER BY order_id, id"
        ):
            grouped.setdefault(row["order_id"], []).append(row)
        return grouped

    def update_status(self, order_id, status):
        return (
            self.connection.execute(
                "UPDATE orders SET status = ? WHERE id = ? AND status = 'new'", (status, order_id)
            ).rowcount
            == 1
        )
