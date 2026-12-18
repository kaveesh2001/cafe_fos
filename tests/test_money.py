import unittest
from decimal import Decimal

from models.menu_item import MenuItem
from models.order import FixedDiscount, Order, PercentDiscount
from utils.exceptions import InvalidInputError
from utils.validation import to_money, validate_amount


class MoneyTests(unittest.TestCase):
    def test_amounts_are_decimal(self):
        self.assertIsInstance(validate_amount("12.5", "price"), Decimal)
        self.assertEqual(validate_amount("12.5", "price"), Decimal("12.50"))

    def test_no_float_error(self):
        # As floats, 0.1 + 0.2 = 0.30000000000000004
        self.assertEqual(to_money("0.1") + to_money("0.2"), Decimal("0.30"))

    def test_rounds_half_up(self):
        self.assertEqual(to_money("2.345"), Decimal("2.35"))
        self.assertEqual(to_money(2.675), Decimal("2.68"))   # a float 2.675 is really 2.67499...

    def test_rejects_nan_and_infinity(self):
        for bad in ("nan", "inf", "-inf", "abc", ""):
            with self.assertRaises(InvalidInputError):
                validate_amount(bad, "price")


class OrderMoneyTests(unittest.TestCase):
    def order(self, price="333.33", quantity=3, discount=None):
        order = Order(discount)
        order.add_item(MenuItem("Cake", "Dessert", price, stock=50), quantity)
        return order

    def test_totals_add_up_exactly(self):
        order = self.order()
        self.assertEqual(order.subtotal, Decimal("999.99"))
        self.assertEqual(order.tax, Decimal("100.00"))
        self.assertEqual(order.total, order.subtotal - order.discount_amount + order.tax)

    def test_percent_discount(self):
        order = self.order(discount=PercentDiscount(15))
        self.assertEqual(order.discount_amount, Decimal("150.00"))

    def test_fixed_discount_never_more_than_bill(self):
        order = self.order(price="100", quantity=1, discount=FixedDiscount(500))
        self.assertEqual(order.discount_amount, Decimal("100.00"))
        self.assertEqual(order.total, Decimal("0.00"))


if __name__ == "__main__":
    unittest.main()