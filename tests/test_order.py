import unittest

from models.menu_item import MenuItem
from models.order import FixedDiscount, Order, PercentDiscount
from utils.exceptions import EmptyOrderError, OutOfStockError, PaymentError


def number(order, name):
    """Read order.subtotal / order.total / ... whether it is a property or a method."""
    attribute = getattr(order, name)
    return attribute() if callable(attribute) else attribute


def coffee(stock=50):
    return MenuItem("Espresso", "Coffee", 100, stock=stock)


def order_of_two(discount=None):
    """2 x Rs. 100 = Rs. 200 before tax."""
    order = Order(discount)
    order.add_item(coffee(), 2)
    return order


class TotalsTests(unittest.TestCase):
    def test_empty_order_is_zero(self):
        self.assertAlmostEqual(number(Order(), "subtotal"), 0)

    def test_subtotal(self):
        self.assertAlmostEqual(number(order_of_two(), "subtotal"), 200)

    def test_same_item_added_twice_merges(self):
        order = Order()
        item = coffee()
        order.add_item(item, 1)
        order.add_item(item, 1)
        self.assertAlmostEqual(number(order, "subtotal"), 200)

    def test_tax_and_total_without_discount(self):
        order = order_of_two()
        self.assertAlmostEqual(number(order, "tax"), 20)       # 10% of 200
        self.assertAlmostEqual(number(order, "total"), 220)


class DiscountTests(unittest.TestCase):
    def test_percent_discount(self):
        order = order_of_two(PercentDiscount(10))
        self.assertAlmostEqual(number(order, "discount_amount"), 20)
        self.assertAlmostEqual(number(order, "tax"), 18)       # tax on 180
        self.assertAlmostEqual(number(order, "total"), 198)

    def test_fixed_discount(self):
        order = order_of_two(FixedDiscount(50))
        self.assertAlmostEqual(number(order, "discount_amount"), 50)
        self.assertAlmostEqual(number(order, "tax"), 15)       # tax on 150
        self.assertAlmostEqual(number(order, "total"), 165)


class StockTests(unittest.TestCase):
    def test_cannot_order_more_than_stock(self):
        order = Order()
        with self.assertRaises(OutOfStockError):
            order.add_item(coffee(stock=3), 4)

    def test_failed_add_leaves_order_empty(self):
        order = Order()
        try:
            order.add_item(coffee(stock=3), 4)
        except OutOfStockError:
            pass
        self.assertAlmostEqual(number(order, "subtotal"), 0)


class PaymentTests(unittest.TestCase):
    def test_cash_gives_change(self):
        order = order_of_two()                  # total 220
        order.pay("cash", 300)
        self.assertAlmostEqual(number(order, "change"), 80)

    def test_exact_card_payment_has_no_change(self):
        order = order_of_two()
        order.pay("card", 220)
        self.assertAlmostEqual(number(order, "change"), 0)

    def test_underpayment_is_rejected(self):
        with self.assertRaises(PaymentError):
            order_of_two().pay("cash", 100)

    def test_cannot_pay_for_empty_order(self):
        with self.assertRaises(EmptyOrderError):
            Order().pay("cash", 100)


if __name__ == "__main__":
    unittest.main()