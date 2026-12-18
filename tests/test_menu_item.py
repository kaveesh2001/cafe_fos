import unittest

from models.menu_item import MenuItem

LOW_STOCK_LIMIT = MenuItem.LOW_STOCK_LIMIT
from utils.exceptions import InvalidInputError, OutOfStockError


def make_item(stock=20):
    return MenuItem("Brownie", "Dessert", 450, stock=stock)


class PriceTests(unittest.TestCase):
    def test_price_is_stored(self):
        self.assertEqual(make_item().price, 450)

    def test_negative_price_is_rejected(self):
        item = make_item()
        with self.assertRaises(InvalidInputError):
            item.price = -5

    def test_bad_price_does_not_change_old_price(self):
        item = make_item()
        try:
            item.price = -5
        except InvalidInputError:
            pass
        self.assertEqual(item.price, 450)


class StockTests(unittest.TestCase):
    def test_add_stock(self):
        item = make_item(stock=5)
        item.add_stock(10)
        self.assertEqual(item.stock, 15)

    def test_reduce_stock(self):
        item = make_item(stock=5)
        item.reduce_stock(3)
        self.assertEqual(item.stock, 2)

    def test_cannot_sell_more_than_stock(self):
        item = make_item(stock=5)
        with self.assertRaises(OutOfStockError):
            item.reduce_stock(99)

    def test_failed_sale_leaves_stock_unchanged(self):
        item = make_item(stock=5)
        try:
            item.reduce_stock(99)
        except OutOfStockError:
            pass
        self.assertEqual(item.stock, 5)


class LowStockTests(unittest.TestCase):
    def test_few_left_is_low(self):
        self.assertTrue(make_item(stock=5).is_low_stock)

    def test_plenty_is_not_low(self):
        self.assertFalse(make_item(stock=50).is_low_stock)

    def test_exactly_at_limit(self):
        # Boundary test: the dashboard says "ten or fewer left".
        self.assertTrue(make_item(stock=LOW_STOCK_LIMIT).is_low_stock)

    def test_just_above_limit(self):
        self.assertFalse(make_item(stock=LOW_STOCK_LIMIT + 1).is_low_stock)

    def test_to_dict_includes_low_stock_flag(self):
        self.assertTrue(make_item(stock=5).to_dict()["low_stock"])


if __name__ == "__main__":
    unittest.main()