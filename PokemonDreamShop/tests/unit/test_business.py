import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from cart_store import SessionCartStore
from errors import PriceChanged, StockError, StorageError, ValidationError
from models import Cart, CartSummary, Order, OrderItem, Product
from policy import ProductPolicy, validate_contacts
from security import QuoteSigner
from services import CartService, CatalogService, OrderService


def product(**changes):
    return replace(
        Product(1, "Пикачу", "Описание", "Покемоны", 1990, 3, "#ffff00", "", True), **changes
    )


class ModelTests(unittest.TestCase):
    def test_item_subtotal(self):
        self.assertEqual(OrderItem(product(), 3).subtotal(), 5970)

    def test_order_total(self):
        self.assertEqual(Order("A", "B", "C", [OrderItem(product(), 2)]).calculate_total(), 3980)

    def test_empty_order_total(self):
        self.assertEqual(Order("A", "B", "C", []).calculate_total(), 0)

    def test_cart_set_remove_clear(self):
        cart = Cart()
        cart.set_quantity(1, 2)
        self.assertFalse(cart.is_empty())
        cart.set_quantity(1, 0)
        self.assertTrue(cart.is_empty())
        cart.set_quantity(1, 1)
        cart.clear()
        self.assertTrue(cart.is_empty())

    def test_availability(self):
        self.assertTrue(product().available(3))
        self.assertFalse(product().available(4))
        self.assertFalse(product(is_purchasable=False).available(1))


class PolicyTests(unittest.TestCase):
    def test_quantity_zero(self):
        self.assertEqual(ProductPolicy.quantity("0"), 0)

    def test_quantity_maximum(self):
        self.assertEqual(ProductPolicy.quantity("99"), 99)

    def test_quantity_invalid(self):
        for value in ["-1", "1.5", "abc", "", "10000", "１", True, None, " 2 "]:
            with self.subTest(value=value), self.assertRaises(ValidationError):
                ProductPolicy.quantity(value)

    def test_id_invalid(self):
        for value in ["0", "-1", "x", "1234567890"]:
            with self.subTest(value=value), self.assertRaises(ValidationError):
                ProductPolicy.product_id(value)

    def test_validate_exact_stock(self):
        ProductPolicy.validate(product(), 3)

    def test_validate_over_stock(self):
        with self.assertRaises(StockError):
            ProductPolicy.validate(product(), 4)

    def test_validate_missing(self):
        with self.assertRaises(ValidationError):
            ProductPolicy.validate(None, 1)

    def test_validate_priceless(self):
        with self.assertRaises(ValidationError):
            ProductPolicy.validate(product(is_purchasable=False), 1)

    def test_validate_zero(self):
        with self.assertRaises(ValidationError):
            ProductPolicy.validate(product(), 0)

    def test_contacts_trimmed(self):
        self.assertEqual(
            validate_contacts(
                dict(customer_name=" Ан ", phone=" +7 (999) 123-45-67 ", address=" C ")
            )["phone"],
            "+79991234567",
        )

    def test_contacts_missing(self):
        with self.assertRaises(ValidationError):
            validate_contacts(dict(customer_name=" ", phone="7", address="A"))

    def test_contacts_length(self):
        for field, limit in [("customer_name", 100), ("phone", 15), ("address", 300)]:
            values = dict(customer_name="Ан", phone="70000000000", address="B")
            values[field] = ("1" if field == "phone" else "x") * limit
            validate_contacts(values)
            values[field] += "x"
            with self.subTest(field=field), self.assertRaises(ValidationError):
                validate_contacts(values)

    def test_design_contact_boundaries(self):
        for name, phone in [("Я", "79991234567"), ("Ан", "123456789"), ("Ан", "12345abc67890")]:
            with self.subTest(name=name, phone=phone), self.assertRaises(ValidationError):
                validate_contacts(dict(customer_name=name, phone=phone, address="Дом"))
        for phone in ["1234567890", "+123456789012345"]:
            self.assertEqual(
                validate_contacts(dict(customer_name="Ан", phone=phone, address="Дом"))["phone"],
                phone,
            )

    def test_design_quantity_limit(self):
        self.assertEqual(ProductPolicy.quantity("99"), 99)
        with self.assertRaises(ValidationError):
            ProductPolicy.quantity("100")


class StoreTests(unittest.TestCase):
    def test_round_trip(self):
        store = SessionCartStore({})
        store.save(Cart({"1": 2}))
        self.assertEqual(store.load().quantities, {"1": 2})

    def test_bad_session_recovers(self):
        for raw in [[], {"x": 1}, {"1": -2}, {str(i): 1 for i in range(21)}]:
            with self.subTest(raw=raw):
                self.assertTrue(SessionCartStore({"cart": raw}).load().is_empty())


class CartServiceTests(unittest.TestCase):
    def setUp(self):
        self.products = Mock()
        self.products.find.return_value = product()
        self.store = SessionCartStore({})
        self.service = CartService(self.products, self.store)

    def test_add(self):
        self.service.add(1)
        self.assertEqual(self.store.load().quantities, {"1": 1})

    def test_add_exact_limit(self):
        self.store.save(Cart({"1": 3}))
        with self.assertRaises(StockError):
            self.service.add(1)
        self.assertEqual(self.store.load().quantities, {"1": 3})

    def test_max_distinct(self):
        self.store.save(Cart({str(i): 1 for i in range(1, 21)}))
        with self.assertRaises(ValidationError):
            self.service.add(21)

    def test_update_atomic_on_invalid(self):
        self.store.save(Cart({"1": 1}))
        with self.assertRaises(ValidationError):
            self.service.update({"1": "2", "2": "-1"})
        self.assertEqual(self.store.load().quantities, {"1": 1})

    def test_update_zero_removes(self):
        self.store.save(Cart({"1": 1}))
        self.service.update({"1": "0"})
        self.assertTrue(self.store.load().is_empty())

    def test_summary_total(self):
        self.store.save(Cart({"1": 2}))
        self.assertEqual(self.service.summary().total, 3980)

    def test_priceless_removed_with_message(self):
        self.store.save(Cart({"1": 1}))
        self.products.find.return_value = product(is_purchasable=False)
        result = self.service.summary()
        self.assertEqual(result.items, [])
        self.assertTrue(result.messages)

    def test_catalog_delegates(self):
        CatalogService(self.products).list_products("a", "b")
        self.products.search.assert_called_with("a", "b")

    def test_search_too_long(self):
        with self.assertRaises(ValidationError):
            CatalogService(self.products).list_products("a" * 201)


class QuoteTests(unittest.TestCase):
    def setUp(self):
        self.signer = QuoteSigner("test-secret")

    def test_valid_quote(self):
        token = self.signer.sign([[1, 1, 1990]], "owner")
        self.assertEqual(self.signer.read(token, "owner")["items"], [[1, 1, 1990]])

    def test_wrong_owner(self):
        with self.assertRaises(ValidationError):
            self.signer.read(self.signer.sign([], "owner"), "another")

    def test_bad_signature(self):
        with self.assertRaises(ValidationError):
            self.signer.read("fake-token", "owner")

    def test_expired_quote(self):
        with patch("itsdangerous.timed.time.time", return_value=1000):
            token = self.signer.sign([], "owner")
        with patch("itsdangerous.timed.time.time", return_value=2000):
            with self.assertRaises(ValidationError):
                self.signer.read(token, "owner")


class OrderServiceTests(unittest.TestCase):
    def setUp(self):
        self.connection = Mock()
        self.products, self.orders = Mock(), Mock()
        self.products.find.return_value = product()
        self.products.decrease_stock.return_value = True
        self.orders.existing.return_value = None
        self.orders.insert.return_value = 42
        self.signer = QuoteSigner("test")
        self.service = OrderService(self.products, self.orders, self.connection, self.signer)
        self.token = self.signer.sign([[1, 1, 1990]], "owner")
        self.contacts = dict(customer_name="Ан", phone="70000000000", address="B")

    def test_success_commits(self):
        self.assertEqual(
            self.service.place(Cart({"1": 1}), self.contacts, self.token, "owner"), (42, False)
        )
        self.connection.commit.assert_called_once()

    def test_price_change_rolls_back(self):
        self.products.find.return_value = product(price=2000)
        with self.assertRaises(PriceChanged):
            self.service.place(Cart({"1": 1}), self.contacts, self.token, "owner")
        self.connection.rollback.assert_called_once()
        self.orders.insert.assert_not_called()

    def test_out_of_stock_rolls_back(self):
        self.products.find.return_value = product(stock=0)
        with self.assertRaises(StockError):
            self.service.place(Cart({"1": 1}), self.contacts, self.token, "owner")
        self.connection.rollback.assert_called_once()

    def test_write_error_rolls_back(self):
        import sqlite3

        self.orders.insert.side_effect = sqlite3.OperationalError("simulated")
        with self.assertRaises(StorageError):
            self.service.place(Cart({"1": 1}), self.contacts, self.token, "owner")
        self.connection.rollback.assert_called_once()

    def test_order_does_not_update_catalog_availability(self):
        self.service.place(Cart({"1": 1}), self.contacts, self.token, "owner")
        self.products.decrease_stock.assert_not_called()

    def test_idempotent_replay(self):
        self.orders.existing.return_value = {"id": 42}
        self.assertEqual(self.service.place(Cart(), self.contacts, self.token, "owner"), (42, True))
        self.orders.insert.assert_not_called()

    def test_empty_cart_rejected(self):
        with self.assertRaises(ValidationError):
            self.service.place(Cart(), self.contacts, self.token, "owner")

    def test_empty_preview_rejected(self):
        with self.assertRaises(ValidationError):
            self.service.preview(CartSummary([]), "owner")


class InfrastructureTests(unittest.TestCase):
    def test_commit_failure_rolls_back(self):
        import sqlite3

        from db import UnitOfWork

        connection = Mock()
        connection.commit.side_effect = sqlite3.OperationalError("simulated commit failure")
        with self.assertRaises(sqlite3.OperationalError):
            with UnitOfWork(connection):
                pass
        connection.rollback.assert_called_once()

    def test_production_requires_secret(self):
        from config import settings

        with patch.dict("os.environ", {"SHOP_ENV": "production"}, clear=True):
            with self.assertRaises(RuntimeError):
                settings()

    def test_cart_too_many_updates(self):
        service = CartService(Mock(), SessionCartStore({}))
        with self.assertRaises(ValidationError):
            service.update({str(i): "1" for i in range(1, 22)})
