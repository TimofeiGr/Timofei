"""Adapter for a signed Flask cookie; stores only IDs and quantities."""

from errors import ValidationError
from models import Cart
from policy import MAX_CART_ITEMS, MAX_QUANTITY, ProductPolicy


class SessionCartStore:
    def __init__(self, session):
        self.session = session

    def load(self) -> Cart:
        raw = self.session.get("cart", {})
        if not isinstance(raw, dict) or len(raw) > MAX_CART_ITEMS:
            self.save(Cart())
            return Cart()
        result = Cart()
        try:
            for key, value in raw.items():
                product_id = ProductPolicy.product_id(key)
                # Older signed sessions may contain quantities allowed by the former limit.
                if type(value) is int and MAX_QUANTITY < value <= 9999:
                    value = MAX_QUANTITY
                quantity = ProductPolicy.quantity(value)
                result.set_quantity(product_id, quantity)
        except ValidationError:
            self.save(Cart())
            return Cart()
        return result

    def save(self, cart: Cart) -> None:
        self.session["cart"] = cart.quantities.copy()
