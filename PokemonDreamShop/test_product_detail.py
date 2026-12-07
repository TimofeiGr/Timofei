import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import app as shop


class ProductDetailTests(unittest.TestCase):
    def setUp(self):
        directory = Path(__file__).resolve().parent / "artifacts" / "tmp"
        directory.mkdir(parents=True, exist_ok=True)
        self.directory = tempfile.TemporaryDirectory(dir=directory)
        self.database_path = Path(self.directory.name) / "test.db"
        self.app = shop.create_app(
            dict(
                TESTING=True,
                WTF_CSRF_ENABLED=False,
                SECRET_KEY="test-detail",
                DATABASE_PATH=self.database_path,
            )
        )
        self.client = self.app.test_client()
        self.client.get("/")
        with closing(sqlite3.connect(self.database_path)) as db:
            self.products = db.execute("SELECT id, name FROM products").fetchall()

    def tearDown(self):
        self.directory.cleanup()

    def test_all_products_have_linked_details(self):
        catalog = self.client.get("/").get_data(as_text=True)
        for product_id, name in self.products:
            with self.subTest(name=name):
                self.assertIn(f'href="/products/{product_id}"', catalog)
                response = self.client.get(f"/products/{product_id}")
                self.assertEqual(response.status_code, 200)
                text = response.get_data(as_text=True)
                self.assertIn(f"<h1>{name}</h1>", text)
                self.assertIn("Характеристики", text)
                self.assertIn(f"PDS-{product_id:04d}", text)

    def test_missing_product(self):
        self.assertEqual(self.client.get("/products/999999").status_code, 404)
        self.assertEqual(self.client.get("/products/not-a-number").status_code, 404)

    def test_add_and_return_to_detail(self):
        product_id = self.products[0][0]
        response = self.client.post(
            f"/cart/add/{product_id}",
            headers={"Referer": f"http://localhost/products/{product_id}"},
            follow_redirects=True,
        )
        text = response.get_data(as_text=True)
        self.assertIn("В вашей корзине: 1 шт.", text)
        self.assertIn("Перейти в корзину", text)
        self.assertIn("Добавить ещё одну", text)
        self.assertIn(
            f'href="/products/{product_id}"', self.client.get("/cart").get_data(as_text=True)
        )

    def test_priceless_cannot_be_bought(self):
        product_id = next(i for i, name in self.products if name == "Сон «Алые грёзы»")
        text = self.client.get(f"/products/{product_id}").get_data(as_text=True)
        self.assertIn("Бесценно", text)
        self.assertNotIn(f'action="/cart/add/{product_id}"', text)
        self.client.post(f"/cart/add/{product_id}")
        with self.client.session_transaction() as session:
            self.assertNotIn(str(product_id), session.get("cart", {}))

    def test_unavailable_and_cart_limit(self):
        product_id = self.products[0][0]
        with closing(sqlite3.connect(self.database_path)) as db:
            db.execute("UPDATE products SET stock = 0 WHERE id = ?", (product_id,))
            db.commit()
        text = self.client.get(f"/products/{product_id}").get_data(as_text=True)
        self.assertIn("disabled", text)
        self.assertIn("Нет в наличии", text)
        with closing(sqlite3.connect(self.database_path)) as db:
            db.execute("UPDATE products SET stock = 2 WHERE id = ?", (product_id,))
            db.commit()
        with self.client.session_transaction() as session:
            session["cart"] = {str(product_id): 2}
        text = self.client.get(f"/products/{product_id}").get_data(as_text=True)
        self.assertIn("Все доступные единицы в корзине", text)
        self.assertIn("disabled", text)


if __name__ == "__main__":
    unittest.main()
