"""Use cases orchestrating pure rules, repositories and transaction boundaries."""

import sqlite3

from db import UnitOfWork
from errors import PriceChanged, StorageError, ValidationError
from models import Cart, CartSummary, Order, OrderItem
from policy import MAX_CART_ITEMS, ProductPolicy, validate_contacts, validate_product


class CatalogService:
    def __init__(self, products):
        self.products = products

    def list_products(self, search="", category=""):
        if len(search) > 200 or len(category) > 80:
            raise ValidationError("Слишком длинный поисковый запрос.")
        return self.products.search(search, category)


class CartService:
    def __init__(self, products, store):
        self.products, self.store = products, store

    def add(self, product_id):
        cart = self.store.load()
        quantity = cart.quantities.get(str(product_id), 0) + 1
        ProductPolicy.validate(self.products.find(product_id), quantity)
        if str(product_id) not in cart.quantities and len(cart.quantities) >= MAX_CART_ITEMS:
            raise ValidationError("В корзине может быть не более 20 разных товаров.")
        cart.set_quantity(product_id, quantity)
        self.store.save(cart)

    def update(self, values):
        if len(values) > MAX_CART_ITEMS:
            raise ValidationError("В корзине может быть не более 20 разных товаров.")
        updated = Cart()
        for raw_id, raw_quantity in values.items():
            product_id = ProductPolicy.product_id(raw_id)
            quantity = ProductPolicy.quantity(raw_quantity)
            if quantity:
                ProductPolicy.validate(self.products.find(product_id), quantity)
                updated.set_quantity(product_id, quantity)
        self.store.save(updated)

    def summary(self):
        cart = self.store.load()
        items, messages = [], []
        for key, quantity in list(cart.quantities.items()):
            product = self.products.find(int(key))
            if product is None or not product.is_purchasable:
                cart.remove(int(key))
                messages.append("Недоступная или бесценная позиция удалена из корзины.")
                continue
            items.append(OrderItem(product, quantity))
        if messages:
            self.store.save(cart)
        return CartSummary(items, messages)


class OrderService:
    def __init__(self, products, orders, connection, signer):
        self.products, self.orders = products, orders
        self.connection, self.signer = connection, signer

    @staticmethod
    def snapshot(items):
        return sorted([[i.product.id, i.quantity, i.price] for i in items])

    def preview(self, summary, owner):
        if not summary.items:
            raise ValidationError("Добавьте товары в корзину перед оформлением заказа.")
        return self.signer.sign(self.snapshot(summary.items), owner)

    def place(self, cart, contacts, token, owner):
        quote = self.signer.read(token, owner)
        values = validate_contacts(contacts)
        try:
            with UnitOfWork(self.connection):
                existing = self.orders.existing(quote["key"], owner)
                if existing:
                    return existing["id"], True
                if cart.is_empty():
                    raise ValidationError("Корзина пуста.")
                items = []
                for key, quantity in cart.quantities.items():
                    product = self.products.find(int(key))
                    ProductPolicy.validate(product, quantity)
                    items.append(OrderItem(product, quantity))
                if self.snapshot(items) != quote["items"]:
                    raise PriceChanged(
                        "Цена или состав заказа изменились. Проверьте новый итог и подтвердите заказ ещё раз."
                    )
                order = Order(**values, items=items)
                order_id = self.orders.insert(order, owner, quote["key"])
                return order_id, False
        except sqlite3.Error as error:
            raise StorageError(
                "Не удалось сохранить заказ. Корзина сохранена; попробуйте позже."
            ) from error

    def list_orders(self, owner):
        return self.orders.list_recent(owner)


class AdminService:
    """Administrative use cases: catalog maintenance and order lifecycle."""

    STATUSES = {"processed", "cancelled"}

    def __init__(self, products, orders, connection):
        self.products, self.orders, self.connection = products, orders, connection

    def products_list(self):
        return self.products.all_for_admin()

    def create_product(self, data):
        with UnitOfWork(self.connection):
            return self.products.create(validate_product(data))

    def update_product(self, product_id, data):
        with UnitOfWork(self.connection):
            if not self.products.update(product_id, validate_product(data)):
                raise ValidationError("Товар не найден.")

    def hide_product(self, product_id):
        with UnitOfWork(self.connection):
            if not self.products.hide(product_id):
                raise ValidationError("Товар не найден.")

    def restore_product(self, product_id):
        with UnitOfWork(self.connection):
            if not self.products.restore(product_id):
                raise ValidationError("Товар не найден.")

    def order_items(self):
        return self.orders.items_by_order()

    def orders_list(self):
        return self.orders.all_for_admin()

    def change_status(self, order_id, status):
        if status not in self.STATUSES:
            raise ValidationError("Недопустимый статус заказа.")
        with UnitOfWork(self.connection):
            if not self.orders.update_status(order_id, status):
                raise ValidationError("Заказ отсутствует или его обработка уже завершена.")
