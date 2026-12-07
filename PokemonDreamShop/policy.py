"""Shared validation rules used by cart and order services."""

from errors import StockError, ValidationError
from models import Product

MAX_CART_ITEMS = 20
MAX_QUANTITY = 9999


class ProductPolicy:
    @staticmethod
    def quantity(value: object) -> int:
        text = str(value)
        if not text.isascii() or not text.isdigit() or len(text) > 4:
            raise ValidationError("Количество должно быть целым числом от 0 до 9999.")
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
        ("phone", "Телефон", 32),
        ("address", "Адрес", 300),
    ]:
        value = str(data.get(key, "")).strip()
        if not value:
            raise ValidationError("Заполните все поля для оформления заказа.")
        if len(value) > limit:
            raise ValidationError(f"{label}: не более {limit} символов.")
        result[key] = value
    return result
