from decimal import Decimal

from utils.exceptions import (
    EmptyOrderError,
    InvalidInputError,
    ItemNotFoundError,
    OutOfStockError,
    PaymentError,
)
from utils.validation import (
    PAYMENT_METHODS,
    to_money,
    validate_amount,
    validate_choice,
    validate_int,
    validate_text,
)

ORDER_TYPES = ("dine_in", "takeaway")
TAX_RATE = Decimal("0.10")  # 10% service charge / tax on every bill
ZERO = Decimal("0.00")


class Discount:
    """Base class: no discount at all."""

    label = "No discount"

    def amount(self, subtotal):
        return ZERO


class PercentDiscount(Discount):
    """Take a percentage off the subtotal."""

    def __init__(self, percent):
        self.percent = validate_amount(percent, "Discount percent", 0, 100)
        self.label = f"{self.percent:g}% off"

    def amount(self, subtotal):
        return to_money(subtotal * self.percent / 100)


class FixedDiscount(Discount):
    """Take a fixed amount of rupees off the subtotal."""

    def __init__(self, value):
        self.value = validate_amount(value, "Discount amount", 0)
        self.label = f"Rs. {self.value:,.2f} off"

    def amount(self, subtotal):
        return min(self.value, subtotal)  # never more than the bill itself


class OrderLine:
    """One line on the bill: an item and how many."""

    def __init__(self, item, quantity):
        self.item = item
        self.quantity = validate_int(quantity, "Quantity", minimum=1, maximum=100)
        self.unit_price = item.price  # price at the time of the order

    @property
    def line_total(self):
        return to_money(self.unit_price * self.quantity)


class Order:
    """A bill being built at the counter."""

    def __init__(self, discount=None, order_type="takeaway", customer_name=""):
        self.lines = {}  # item name -> OrderLine
        self.discount = discount if discount is not None else Discount()
        self.order_type = validate_choice(order_type, "Order type", ORDER_TYPES)
        name = str(customer_name or "").strip()
        self.customer_name = validate_text(name, "Customer name", 1, 60) if name else ""
        self.payment_method = None
        self.paid = ZERO

    def add_item(self, item, quantity=1):
        quantity = validate_int(quantity, "Quantity", minimum=1, maximum=100)
        if not item.is_active:
            raise InvalidInputError(f"'{item.name}' is not on the menu right now.")

        already = self.lines[item.name].quantity if item.name in self.lines else 0
        wanted = already + quantity
        if wanted > item.stock:
            raise OutOfStockError(item.name, item.stock, wanted)

        self.lines[item.name] = OrderLine(item, wanted)

    def remove_item(self, name):
        if name not in self.lines:
            raise ItemNotFoundError(f"'{name}' is not in this order.")
        del self.lines[name]

    @property
    def subtotal(self):
        return to_money(sum((line.line_total for line in self.lines.values()), ZERO))

    @property
    def discount_amount(self):
        return to_money(self.discount.amount(self.subtotal))

    @property
    def tax(self):
        return to_money((self.subtotal - self.discount_amount) * TAX_RATE)

    @property
    def total(self):
        return to_money(self.subtotal - self.discount_amount + self.tax)

    @property
    def change(self):
        return to_money(max(self.paid - self.total, ZERO))

    def pay(self, method, paid):
        """Take the payment. Returns the change to give back."""
        if not self.lines:
            raise EmptyOrderError("Add at least one item before paying.")
        method = validate_choice(method, "Payment method", PAYMENT_METHODS)
        paid = validate_amount(paid, "Amount paid")
        if paid < self.total:
            raise PaymentError(self.total, paid)
        self.payment_method = method
        self.paid = paid
        return self.change

    def __len__(self):
        """Number of items (not lines) in the order."""
        return sum(line.quantity for line in self.lines.values())

    def to_dict(self):
        return {
            "lines": [
                {
                    "name": line.item.name,
                    "quantity": line.quantity,
                    "unit_price": line.unit_price,
                    "line_total": line.line_total,
                }
                for line in self.lines.values()
            ],
            "subtotal": self.subtotal,
            "discount_label": self.discount.label,
            "discount": self.discount_amount,
            "tax": self.tax,
            "total": self.total,
            "order_type": self.order_type,
            "customer_name": self.customer_name,
            "payment_method": self.payment_method,
            "paid": self.paid,
            "change": self.change,
        }