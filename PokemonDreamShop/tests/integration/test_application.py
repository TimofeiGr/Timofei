import re
import secrets
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from werkzeug.security import generate_password_hash

from app import create_app
from db import Database
from errors import StockError
from models import Cart, CartSummary, OrderItem
from repositories import OrderRepository, ProductRepository
from security import QuoteSigner
from services import OrderService

ROOT = Path(__file__).resolve().parents[2]


def hidden(text, name):
    return re.search(r'name="' + name + r'" value="([^"]+)"', text).group(1)


TEST_PASSWORD = secrets.token_urlsafe(24)
TEST_HASH = generate_password_hash(TEST_PASSWORD)


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        directory = ROOT / "artifacts" / "tmp"
        directory.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=directory)
        self.path = Path(self.temp.name) / "test.db"
        self.app = create_app(
            dict(
                ADMIN_PASSWORD_HASH=TEST_HASH,
                TESTING=True,
                SECRET_KEY="integration-secret",
                DATABASE_PATH=self.path,
            )
        )
        self.client = self.app.test_client()
        self.client.get("/")

    def tearDown(self):
        self.temp.cleanup()

    def sql(self, sql, args=()):
        with closing(Database(self.path).connect()) as connection:
            return connection.execute(sql, args).fetchall()

    def post(self, path, data=None, client=None, **kwargs):
        client = client or self.client
        token = hidden(client.get("/").get_data(as_text=True), "csrf_token")
        return client.post(path, data=dict(csrf_token=token, **(data or {})), **kwargs)

    def checkout_data(self):
        self.post("/cart/add/1")
        text = self.client.get("/checkout").get_data(as_text=True)
        return dict(
            customer_name="Test Buyer",
            phone="70000000000",
            address="Test address",
            quote_token=hidden(text, "quote_token"),
        )

    def login_admin(self):
        return self.post(
            "/admin/login",
            {"username": "admin", "password": TEST_PASSWORD},
            follow_redirects=True,
        )

    def test_catalog_and_local_images(self):
        text = self.client.get("/").get_data(as_text=True)
        self.assertEqual(text.count('class="product-card"'), 7)
        for name in ["pikachu", "bulbasaur", "charmander"]:
            with self.client.get(f"/static/images/{name}-artwork.jpg") as response:
                self.assertEqual(response.status_code, 200)

    def test_case_insensitive_cyrillic_search(self):
        text = self.client.get("/?search=пИкАчУ").get_data(as_text=True)
        self.assertEqual(text.count('class="product-card"'), 1)

    def test_category_filter(self):
        text = self.client.get("/", query_string={"category": "Покемоны"}).get_data(as_text=True)
        self.assertEqual(text.count('class="product-card"'), 3)

    def test_no_search_matches(self):
        self.assertIn("не найдены", self.client.get("/?search=zzzzzzz").get_data(as_text=True))

    def test_detail_and_not_found(self):
        self.assertIn("Характеристики", self.client.get("/products/1").get_data(as_text=True))
        self.assertEqual(self.client.get("/products/99999").status_code, 404)

    def test_add_and_total(self):
        self.post("/cart/add/1")
        self.post("/cart/add/1")
        self.assertIn("3980,00 ₽", self.client.get("/cart").get_data(as_text=True))

    def test_remove(self):
        self.post("/cart/add/1")
        self.post("/cart", {"quantity_1": "0"})
        self.assertIn("Корзина пуста", self.client.get("/cart").get_data(as_text=True))

    def test_invalid_quantities_preserve_cart(self):
        self.post("/cart/add/1")
        for value in ["-1", "abc", "9999", "1.5"]:
            response = self.post("/cart", {"quantity_1": value}, follow_redirects=True)
            self.assertEqual(response.status_code, 200)
            with self.client.session_transaction() as session:
                self.assertEqual(session["cart"], {"1": 1})

    def test_priceless_rename_does_not_enable_sale(self):
        self.sql("UPDATE products SET name = ? WHERE id = 7", ("Другой сон",))
        self.post("/cart/add/7")
        with self.client.session_transaction() as session:
            self.assertNotIn("7", session.get("cart", {}))
        self.assertIn("Бесценно", self.client.get("/products/7").get_data(as_text=True))

    def test_stale_priceless_cart_cleaned(self):
        with self.client.session_transaction() as session:
            session["cart"] = {"7": 1}
        self.assertIn("удалена", self.client.get("/cart").get_data(as_text=True))

    def test_empty_checkout(self):
        self.assertEqual(self.client.get("/checkout").status_code, 302)

    def test_order_persists_snapshot_and_clears_cart(self):
        data = self.checkout_data()
        self.post("/checkout", data)
        self.assertEqual(self.sql("SELECT stock FROM products WHERE id=1")[0][0], 18)
        self.assertEqual(self.sql("SELECT quantity, price FROM order_items")[0][:], (1, 199000))
        with self.client.session_transaction() as session:
            self.assertEqual(session["cart"], {})
        self.sql("UPDATE products SET price=2500 WHERE id=1")
        self.assertEqual(self.sql("SELECT price FROM order_items")[0][0], 199000)

    def test_missing_contact_preserves_cart(self):
        data = self.checkout_data()
        data["phone"] = ""
        self.assertIn("Заполните", self.post("/checkout", data).get_data(as_text=True))
        self.assertFalse(self.sql("SELECT * FROM orders"))

    def test_quote_price_change_requires_confirmation(self):
        data = self.checkout_data()
        self.sql("UPDATE products SET price=2500 WHERE id=1")
        response = self.post("/checkout", data).get_data(as_text=True)
        self.assertIn("изменились", response)
        self.assertFalse(self.sql("SELECT * FROM orders"))
        data["quote_token"] = hidden(response, "quote_token")
        self.post("/checkout", data)
        self.assertEqual(self.sql("SELECT total FROM orders")[0][0], 2500)

    def test_unavailable_product_is_rejected(self):
        data = self.checkout_data()
        self.sql("UPDATE products SET is_purchasable=0 WHERE id=1")
        self.assertEqual(self.post("/checkout", data).status_code, 302)
        self.assertFalse(self.sql("SELECT * FROM orders"))

    def test_db_failure_rolls_back_everything(self):
        data = self.checkout_data()
        with patch.object(
            OrderRepository, "insert", side_effect=sqlite3.OperationalError("simulated")
        ):
            self.assertEqual(self.post("/checkout", data).status_code, 200)
        self.assertFalse(self.sql("SELECT * FROM orders"))
        self.assertFalse(self.sql("SELECT * FROM order_items"))
        self.assertEqual(self.sql("SELECT stock FROM products WHERE id=1")[0][0], 18)
        with self.client.session_transaction() as session:
            self.assertEqual(session["cart"], {"1": 1})

    def test_repeated_post_creates_one_order(self):
        data = self.checkout_data()
        self.post("/checkout", data)
        self.post("/checkout", data)
        self.assertEqual(len(self.sql("SELECT * FROM orders")), 1)
        self.assertEqual(self.sql("SELECT stock FROM products WHERE id=1")[0][0], 18)

    def test_other_browser_cannot_read_order(self):
        self.post("/checkout", self.checkout_data())
        self.assertEqual(self.client.get("/orders").status_code, 302)
        self.login_admin()
        self.assertIn(
            "Test Buyer", self.client.get("/orders", follow_redirects=True).get_data(as_text=True)
        )
        stranger = self.app.test_client()
        self.assertNotIn("Test Buyer", stranger.get("/orders").get_data(as_text=True))

    def test_csrf_missing(self):
        self.assertEqual(self.client.post("/cart/add/1").status_code, 400)

    def test_csrf_wrong(self):
        self.assertEqual(
            self.client.post("/cart/add/1", data={"csrf_token": "fake"}).status_code, 400
        )

    def test_bad_quote(self):
        data = self.checkout_data()
        data["quote_token"] = "fake"
        self.assertIn("повреждено", self.post("/checkout", data).get_data(as_text=True))
        self.assertFalse(self.sql("SELECT * FROM orders"))

    def test_sql_injection_is_data(self):
        response = self.client.get("/", query_string={"search": "' OR 1=1 --"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_data(as_text=True).count('class="product-card"'), 0)
        self.assertEqual(len(self.sql("SELECT * FROM products")), 7)

    def test_xss_is_escaped(self):
        text = self.client.get("/", query_string={"search": "<script>alert(1)</script>"}).get_data(
            as_text=True
        )
        self.assertNotIn("<script>alert(1)</script>", text)
        self.assertIn("&lt;script&gt;", text)

    def test_open_redirect_is_blocked(self):
        response = self.post(
            "/cart/add/1", headers={"Referer": "https://example.invalid/products/1"}
        )
        self.assertEqual(response.location, "/")

    def test_headers(self):
        response = self.client.get("/")
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")

    def test_foreign_keys(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.sql(
                "INSERT INTO order_items(order_id,product_id,quantity,price) VALUES(999,1,1,1)"
            )

    def test_concurrent_orders_keep_data_consistent(self):
        self.sql("UPDATE products SET stock=1 WHERE id=1")

        def place(owner):
            with closing(Database(self.path).connect()) as connection:
                products = ProductRepository(connection)
                service = OrderService(
                    products, OrderRepository(connection), connection, QuoteSigner("shared")
                )
                quote = service.preview(CartSummary([OrderItem(products.find(1), 1)]), owner)
                try:
                    service.place(
                        Cart({"1": 1}),
                        dict(customer_name="Ан", phone="70000000000", address="B"),
                        quote,
                        owner,
                    )
                    return "success"
                except StockError:
                    return "stock-error"

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(place, ["owner-a", "owner-b"]))
        self.assertCountEqual(results, ["success", "success"])
        self.assertEqual(self.sql("SELECT stock FROM products WHERE id=1")[0][0], 1)

    def test_legacy_migration_preserves_data(self):
        old = Path(self.temp.name) / "old.db"
        schema = (ROOT / "database/schema.sql").read_text(encoding="utf-8")
        schema = schema.replace(
            ",\n    is_purchasable INTEGER NOT NULL DEFAULT 1 CHECK (is_purchasable IN (0, 1))", ""
        )
        schema = schema.replace(",\n    owner_token TEXT,\n    request_key TEXT", "")
        with closing(sqlite3.connect(old)) as connection:
            connection.executescript(schema)
            connection.execute(
                "INSERT INTO products(id,name,description,category,price,stock) VALUES(42,?,'d','Сны',1990,1)",
                ("Сон «Алые грёзы»",),
            )
            connection.execute(
                "INSERT INTO orders(customer_name,phone,address,total) VALUES('Old','7','A',1990)"
            )
            connection.commit()
        Database(old).initialize()
        Database(old).initialize()
        with closing(Database(old).connect()) as connection:
            self.assertEqual(
                connection.execute("SELECT id,is_purchasable FROM products").fetchone()[:], (42, 0)
            )
            self.assertEqual(
                connection.execute("SELECT customer_name FROM orders").fetchone()[0], "Old"
            )
            self.assertEqual(connection.execute("SELECT price FROM products").fetchone()[0], 199000)
            self.assertEqual(connection.execute("SELECT total FROM orders").fetchone()[0], 199000)
        self.assertEqual(len(list((old.parent / "backups").glob("*.db"))), 1)

    def test_long_search_is_rejected(self):
        text = self.client.get("/", query_string={"search": "x" * 201}).get_data(as_text=True)
        self.assertIn("Слишком длинный", text)

    def test_duplicate_quantity_fields_rejected(self):
        from werkzeug.datastructures import MultiDict

        self.post("/cart/add/1")
        token = hidden(self.client.get("/").get_data(as_text=True), "csrf_token")
        response = self.client.post(
            "/cart",
            data=MultiDict([("csrf_token", token), ("quantity_1", "1"), ("quantity_1", "2")]),
            follow_redirects=True,
        )
        self.assertIn("Повторяющееся", response.get_data(as_text=True))

    def test_database_failure_returns_neutral_error(self):
        with patch.object(
            ProductRepository, "find", side_effect=sqlite3.OperationalError("private detail")
        ):
            response = self.client.get("/products/1")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private detail", response.get_data(as_text=True))

    def test_heart_route_csrf_protected(self):
        self.assertEqual(self.client.post("/guardian/heart").status_code, 400)
        self.assertIn(
            "сердечко", self.post("/guardian/heart", follow_redirects=True).get_data(as_text=True)
        )

    def test_cli_init_preserves_catalog(self):
        result = self.app.test_cli_runner().invoke(args=["init-db"])
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(len(self.sql("SELECT * FROM products")), 7)

    def test_lost_priceless_cart_rejected_on_checkout(self):
        data = self.checkout_data()
        self.sql("UPDATE products SET is_purchasable=0 WHERE id=1")
        self.assertEqual(self.post("/checkout", data).status_code, 302)

    def test_admin_login_and_logout(self):
        self.assertIn(
            "Неверный",
            self.post("/admin/login", {"username": "bad", "password": "bad"}).get_data(
                as_text=True
            ),
        )
        self.assertIn("Управление магазином", self.login_admin().get_data(as_text=True))
        token = hidden(self.client.get("/admin").get_data(as_text=True), "csrf_token")
        self.client.post("/admin/logout", data={"csrf_token": token})
        self.assertEqual(self.client.get("/admin").status_code, 302)

    def test_admin_product_lifecycle(self):
        self.login_admin()
        page = self.client.get("/admin/products/new").get_data(as_text=True)
        token = hidden(page, "csrf_token")
        values = dict(
            csrf_token=token,
            name="Тестовый товар",
            description="Описание",
            category="Тест",
            price="100",
            stock="0",
            accent_color="#123456",
            is_purchasable="on",
        )
        response = self.client.post("/admin/products/new", data=values, follow_redirects=True)
        self.assertIn("Товар создан", response.get_data(as_text=True))
        product_id = self.sql("SELECT id FROM products WHERE name = ?", ("Тестовый товар",))[0][0]
        page = self.client.get(f"/admin/products/{product_id}/edit").get_data(as_text=True)
        values["csrf_token"] = hidden(page, "csrf_token")
        values["name"] = "Изменённый товар"
        self.client.post(f"/admin/products/{product_id}/edit", data=values)
        self.assertEqual(
            self.sql("SELECT name FROM products WHERE id = ?", (product_id,))[0][0],
            "Изменённый товар",
        )
        page = self.client.get("/admin").get_data(as_text=True)
        self.client.post(
            f"/admin/products/{product_id}/hide", data={"csrf_token": hidden(page, "csrf_token")}
        )
        self.assertNotIn("Изменённый товар", self.client.get("/").get_data(as_text=True))
        self.post(f"/admin/products/{product_id}/restore", {})
        self.assertIn("Изменённый товар", self.client.get("/").get_data(as_text=True))

    def test_fractional_price_and_description(self):
        self.login_admin()
        values = dict(
            name="Тест",
            description="а" * 2000,
            category="Сны",
            price="12,35",
            stock="999",
            accent_color="#123456",
            is_purchasable="on",
        )
        self.post("/admin/products/new", values)
        pid, amount = self.sql("SELECT id,price FROM products WHERE name='Тест'")[0]
        self.assertEqual(amount, 1235)
        self.post(f"/cart/add/{pid}")
        self.post("/cart", {f"quantity_{pid}": "2"})
        self.assertIn("24,70 ₽", self.client.get("/cart").get_data(as_text=True))
        self.post(f"/admin/products/{pid}/edit", dict(values, description="а" * 2001))
        self.post(f"/admin/products/{pid}/edit", dict(values, price="12.345"))
        self.assertEqual(
            tuple(self.sql("SELECT length(description),price FROM products WHERE id=?", (pid,))[0]),
            (2000, 1235),
        )

    def test_admin_sees_order_snapshot(self):
        self.post("/checkout", self.checkout_data())
        row = self.sql("SELECT product_id, product_name, quantity, price FROM order_items")[0]
        self.assertTrue(row[1])
        self.login_admin()
        page = self.client.get("/admin").get_data(as_text=True)
        self.assertIn(f"{row[1]} · {row[2]} шт. × {row[3] // 100},{row[3] % 100:02d} ₽", page)

    def test_admin_changes_order_status(self):
        self.post("/checkout", self.checkout_data())
        order_id = self.sql("SELECT id FROM orders")[0][0]
        self.login_admin()
        page = self.client.get("/admin").get_data(as_text=True)
        self.client.post(
            f"/admin/orders/{order_id}/status",
            data={"csrf_token": hidden(page, "csrf_token"), "status": "processed"},
        )
        self.assertEqual(
            self.sql("SELECT status FROM orders WHERE id = ?", (order_id,))[0][0], "processed"
        )
        page = self.client.get("/admin").get_data(as_text=True)
        self.client.post(
            f"/admin/orders/{order_id}/status",
            data={"csrf_token": hidden(page, "csrf_token"), "status": "cancelled"},
        )
        self.assertEqual(
            self.sql("SELECT status FROM orders WHERE id = ?", (order_id,))[0][0], "processed"
        )

    def test_cancel_new_order_is_final(self):
        self.post("/checkout", self.checkout_data())
        order_id = self.sql("SELECT id FROM orders")[0][0]
        self.login_admin()
        for status in ("cancelled", "new", "processed"):
            self.post(f"/admin/orders/{order_id}/status", {"status": status})
            self.assertEqual(
                self.sql("SELECT status FROM orders WHERE id=?", (order_id,))[0][0], "cancelled"
            )

    def test_hidden_product_blocks_stale_checkout_and_direct_purchase(self):
        data = self.checkout_data()
        self.sql("UPDATE products SET is_visible=0 WHERE id=1")
        self.assertEqual(self.client.get("/products/1").status_code, 404)
        self.post("/checkout", data)
        self.assertFalse(self.sql("SELECT id FROM orders"))
        self.post("/cart/add/1")
        self.post("/cart", {"quantity_1": "1"})
        with self.client.session_transaction() as session:
            self.assertFalse(session.get("cart"))
        self.login_admin()
        self.assertEqual(self.client.get("/admin/products/1/edit").status_code, 200)
