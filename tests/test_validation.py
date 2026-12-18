import unittest

from utils.exceptions import InvalidInputError
from utils.validation import (
    PAYMENT_METHODS, validate_amount, validate_choice, validate_int, validate_text,
)


class ValidateIntTests(unittest.TestCase):
    def test_accepts_number_text(self):
        self.assertEqual(validate_int("5", "quantity"), 5)

    def test_rejects_letters(self):
        with self.assertRaises(InvalidInputError):
            validate_int("abc", "quantity")

    def test_rejects_below_minimum(self):
        with self.assertRaises(InvalidInputError):
            validate_int("-1", "quantity")

    def test_rejects_above_maximum(self):
        with self.assertRaises(InvalidInputError):
            validate_int("10001", "quantity")

    def test_limits_themselves_are_allowed(self):
        self.assertEqual(validate_int("0", "quantity"), 0)
        self.assertEqual(validate_int("10000", "quantity"), 10_000)


class ValidateAmountTests(unittest.TestCase):
    def test_accepts_thousands_comma(self):
        self.assertAlmostEqual(float(validate_amount("1,250.5", "price")), 1250.5)

    def test_rounds_to_two_decimals(self):
        self.assertAlmostEqual(float(validate_amount("10.456", "price")), 10.46)

    def test_rejects_nan_and_inf(self):
        for bad in ("nan", "inf", "-inf"):
            with self.subTest(value=bad):
                with self.assertRaises(InvalidInputError):
                    validate_amount(bad, "price")

    def test_rejects_words(self):
        with self.assertRaises(InvalidInputError):
            validate_amount("free", "price")


class ValidateTextTests(unittest.TestCase):
    def test_rejects_empty(self):
        with self.assertRaises(InvalidInputError):
            validate_text("", "name")


if __name__ == "__main__":
    unittest.main()
    
class ValidateChoiceTests(unittest.TestCase):
    def test_accepts_any_capitalisation(self):
        self.assertEqual(validate_choice("CASH", "payment", PAYMENT_METHODS), "cash")

    def test_rejects_unknown_choice(self):
        with self.assertRaises(InvalidInputError):
            validate_choice("bitcoin", "payment", PAYMENT_METHODS)


class ValidateTextLengthTests(unittest.TestCase):
    def test_rejects_too_long(self):
        with self.assertRaises(InvalidInputError):
            validate_text("x" * 61, "name")      # max_length is 60

    def test_accepts_exactly_max_length(self):
        self.assertEqual(len(validate_text("x" * 60, "name")), 60)