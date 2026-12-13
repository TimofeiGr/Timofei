"""Shared validation rules used by cart and order services."""

import re

from errors import StockError, ValidationError
from models import Product

MAX_CART_ITEMS = 20
MAX_QUANTITY = 99


class ProductPolicy:
    @staticmethod
    def quantity(value: object) -> int:
        text = str(value)
        if not text.isascii() or not text.isdigit() or len(text) > 2:
            raise ValidationError("Количество должно быть целым числом от 0 до 99.")
        return int(text)

    @staticmethod
    def product_id(value: object) -> int:
        text = str(value)
        if not text.isascii() or not text.isdigit() or len(text) > 9 or int(text) <= 0:
            raise ValidationError("Некорректный идентификатор товара.")
        return int(text)

    @staticmethod
    def validate(product: Product | None, quantity: int) -> None:
        if product is None:
            raise ValidationError("Товар не найден.")
        if not product.is_purchasable:
            raise ValidationError("Этот сон бесценный и не продаётся.")
        if not 0 < quantity <= MAX_QUANTITY:
            raise ValidationError("Недопустимое количество товара.")
        if quantity > product.stock:
            raise StockError(f"«{product.name}»: доступно {product.stock} шт.")


def validate_contacts(data: dict) -> dict[str, str]:
    result = {}
    for key, label, limit in [
        ("customer_name", "ФИО", 100),
        ("phone", "Телефон", 16),
        ("address", "Адрес", 300),
    ]:
        value = str(data.get(key, "")).strip()
        if not value:
            raise ValidationError("Заполните все поля для оформления заказа.")
        if key == "phone":
            value = re.sub(r"[ ()-]", "", value)
            if not re.fullmatch(r"\+?[0-9]{10,15}", value):
                raise ValidationError("Телефон должен содержать от 10 до 15 цифр.")
        if key == "customer_name" and len(value) < 2:
            raise ValidationError("Имя должно содержать от 2 до 100 символов.")
        if len(value) > limit:
            raise ValidationError(f"{label}: не более {limit} символов.")
        result[key] = value
    return result


def validate_product(data: dict) -> dict:
    """Validate administrator input before it reaches SQL."""
    text_fields = (
        ("name", "Название", 100),
        ("description", "Описание", 2000),
        ("category", "Категория", 80),
    )
    result = {}
    for key, label, limit in text_fields:
        value = str(data.get(key, "")).strip()
        if not value or len(value) > limit:
            raise ValidationError(f"{label}: от 1 до {limit} символов.")
        result[key] = value
    price = str(data.get("price", "")).strip()
    if not re.fullmatch(r"[0-9]{1,6}(?:[.,][0-9]{1,2})?", price):
        raise ValidationError("Введите цену в рублях с точностью до двух знаков.")
    rubles, _, fraction = price.replace(",", ".").partition(".")
    result["price"] = int(rubles) * 100 + int(fraction.ljust(2, "0"))
    if not result["price"]:
        raise ValidationError("Цена должна быть больше нуля.")
    stock = str(data.get("stock", ""))
    if not re.fullmatch(r"[0-9]{1,6}", stock):
        raise ValidationError("Количество должно быть целым числом от 0 до 999999.")
    result["stock"] = int(stock)
    result["accent_color"] = str(data.get("accent_color", "#7c8cff")).strip() or "#7c8cff"
    result["is_purchasable"] = 1 if data.get("is_purchasable") else 0
    return result
