"""Domain data and calculations, independent of Flask and SQLite."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Product:
    id: int
    name: str
    description: str
    category: str
    price: int
    stock: int
    accent_color: str
    created_at: str
    is_purchasable: bool
    is_visible: bool = True

    def available(self, quantity: int) -> bool:
        return self.is_purchasable and 0 < quantity <= self.stock


@dataclass
class Cart:
    quantities: dict[str, int] = field(default_factory=dict)

    def set_quantity(self, product_id: int, quantity: int) -> None:
        if quantity:
            self.quantities[str(product_id)] = quantity
        else:
            self.remove(product_id)

    def remove(self, product_id: int) -> None:
        self.quantities.pop(str(product_id), None)

    def clear(self) -> None:
        self.quantities.clear()

    def is_empty(self) -> bool:
        return not self.quantities


@dataclass(frozen=True)
class OrderItem:
    product: Product
    quantity: int

    @property
    def price(self) -> int:
        return self.product.price

    def subtotal(self) -> int:
        return self.quantity * self.price


@dataclass(frozen=True)
class Order:
    customer_name: str
    phone: str
    address: str
    items: list[OrderItem]
    status: str = "new"

    def calculate_total(self) -> int:
        return sum(item.subtotal() for item in self.items)


@dataclass
class CartSummary:
    items: list[OrderItem]
    messages: list[str] = field(default_factory=list)

    @property
    def total(self) -> int:
        return sum(item.subtotal() for item in self.items)

    def template_items(self) -> list[dict]:
        return [
            dict(product=i.product, quantity=i.quantity, subtotal=i.subtotal()) for i in self.items
        ]
