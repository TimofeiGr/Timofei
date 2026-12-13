"""External E2E suite: no app factory, SQL, mocks or server startup."""

import os
import secrets
import unittest
from urllib.parse import urlencode

from tests.e2e.http_client import Browser, field


class ShopE2ETests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = os.environ.get("E2E_BASE_URL")
        if not cls.base:
            raise RuntimeError("Set E2E_BASE_URL to an already running dedicated test environment")
        _, _, headers = Browser(cls.base).get("/")
        if headers.get("X-Shop-Environment") != "e2e":
            raise RuntimeError("Refusing writes: server must be started with SHOP_ENV=e2e")

    def setUp(self):
        self.browser = Browser(self.base)

    def test_catalog_search_filter_detail(self):
        self.assertEqual(self.browser.get("/")[1].count('class="product-card"'), 7)
        text = self.browser.get("/?" + urlencode({"search": "пикачу", "category": "Покемоны"}))[1]
        self.assertEqual(text.count('class="product-card"'), 1)
        self.assertIn("Характеристики", self.browser.get("/products/1")[1])

    def test_add_update_remove(self):
        self.browser.post("/cart/add/1")
        self.browser.post("/cart", {"quantity_1": "2"})
        self.assertIn("3980,00 ₽", self.browser.get("/cart")[1])
        self.browser.post("/cart", {"quantity_1": "0"})
        self.assertIn("Корзина пуста", self.browser.get("/cart")[1])

    def test_checkout_order_history_idempotency_and_privacy(self):
        self.browser.post("/cart/add/1")
        token = field(self.browser.get("/checkout")[1], "quote_token")
        buyer = "E2E-" + secrets.token_hex(6)
        data = dict(
            customer_name=buyer,
            phone="70000000000",
            address="Fictional test street",
            quote_token=token,
        )
        status, text, _ = self.browser.post("/checkout", data)
        self.assertEqual(status, 200)
        self.assertIn("успешно оформлен", text)
        self.assertIn("Корзина пуста", self.browser.get("/cart")[1])
        self.assertIn("успешно оформлен", self.browser.post("/checkout", data)[1])
        self.assertNotIn(buyer, self.browser.get("/orders")[1])
        self.assertNotIn(buyer, Browser(self.base).get("/orders")[1])

    def test_missing_contacts(self):
        self.browser.post("/cart/add/1")
        token = field(self.browser.get("/checkout")[1], "quote_token")
        text = self.browser.post(
            "/checkout", dict(quote_token=token, customer_name="", phone="", address="")
        )[1]
        self.assertIn("Заполните", text)
        self.assertNotIn("Корзина пуста", self.browser.get("/cart")[1])

    def test_invalid_quantity_keeps_cart(self):
        self.browser.post("/cart/add/1")
        text = self.browser.post("/cart", {"quantity_1": "-1"})[1]
        self.assertIn("Количество должно", text)
        self.assertIn('value="1"', text)

    def test_priceless_cannot_be_added(self):
        self.assertIn("Бесценно", self.browser.get("/products/7")[1])
        self.assertIn("бесценный", self.browser.post("/cart/add/7")[1])
        self.assertIn("Корзина пуста", self.browser.get("/cart")[1])

    def test_csrf_and_missing_product(self):
        self.assertEqual(self.browser.request("/cart/add/1", {})[0], 400)
        self.assertEqual(self.browser.get("/products/999999")[0], 404)

    def test_injection_and_escaping(self):
        text = self.browser.get("/?" + urlencode({"search": "' OR 1=1 --"}))[1]
        self.assertEqual(text.count('class="product-card"'), 0)
        text = self.browser.get("/?" + urlencode({"search": "<script>alert(1)</script>"}))[1]
        self.assertNotIn("<script>alert(1)</script>", text)


if __name__ == "__main__":
    unittest.main()
