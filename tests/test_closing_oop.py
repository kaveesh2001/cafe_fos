import csv
import tempfile
import unittest
from pathlib import Path

from models.closing_history import ClosingHistory
from models.day_close import DayClose
from utils.closing_report import CsvReport, Report, TextReport
from utils.exceptions import DataFileError


def make_close(day, cash, counted, card=0, opening_float=0):
    close = DayClose(day, orders=3, cash_sales=cash, card_sales=card, opening_float=opening_float)
    close.count_cash(counted)
    return close


def record(**extra):
    return {
        "closing_date": "2026-12-03", "closed_by": "kaveesh", "closed_at": "2026-12-03 22:10:00",
        "orders": 5, "card_sales": 2000.0, "cash_sales": 1000.5, "total_sales": 3000.5,
        "opening_float": 0.0, "expected_cash": 1000.5, "counted_cash": 950.5,
        "difference": -50.0, "status": "short", "note": "", **extra,
    }


class DayCloseSpecialMethodTests(unittest.TestCase):
    def test_same_day_is_equal(self):
        self.assertEqual(make_close("2026-12-03", 100, 100), make_close("2026-12-03", 500, 0))

    def test_different_days_are_not_equal(self):
        self.assertNotEqual(make_close("2026-12-03", 100, 100), make_close("2026-12-04", 100, 100))

    def test_comparing_with_another_type_is_not_equal(self):
        self.assertNotEqual(make_close("2026-12-03", 100, 100), "2026-12-03")

    def test_sorted_puts_days_in_order(self):
        days = [make_close("2026-12-05", 1, 1), make_close("2026-12-01", 1, 1), make_close("2026-12-03", 1, 1)]
        self.assertEqual([close.day for close in sorted(days)], ["2026-12-01", "2026-12-03", "2026-12-05"])

    def test_equal_days_have_equal_hashes(self):
        self.assertEqual(len({make_close("2026-12-03", 1, 1), make_close("2026-12-03", 9, 9)}), 1)

    def test_repr_shows_the_day(self):
        self.assertIn("2026-12-03", repr(make_close("2026-12-03", 100, 100)))

    def test_str_says_balanced(self):
        self.assertIn("balanced", str(make_close("2026-12-03", 100, 100)))


class DayCloseHelperTests(unittest.TestCase):
    def test_format_money_is_a_static_method(self):
        self.assertEqual(DayClose.format_money(1234.5), "Rs. 1,234.50")

    def test_from_record_rebuilds_the_day(self):
        close = DayClose.from_record({"closing_date": "2026-12-03", "orders": 4, "cash_sales": 1000,
                                      "card_sales": 500, "opening_float": 200, "counted_cash": 1150})
        self.assertAlmostEqual(close.expected_cash, 1200)
        self.assertEqual(close.status, "short")

    def test_objects_are_counted_on_the_class(self):
        before = DayClose.closed_days_created
        make_close("2026-12-03", 1, 1)
        self.assertEqual(DayClose.closed_days_created, before + 1)


class ClosingHistoryTests(unittest.TestCase):
    def setUp(self):
        self.history = ClosingHistory([
            make_close("2026-12-03", 1000, 950),    # short 50
            make_close("2026-12-01", 500, 500),     # balanced
            make_close("2026-12-02", 800, 830),     # over 30
        ])

    def test_len_and_iteration(self):
        self.assertEqual(len(self.history), 3)
        self.assertEqual([close.day for close in self.history], ["2026-12-01", "2026-12-02", "2026-12-03"])

    def test_indexing(self):
        self.assertEqual(self.history[0].day, "2026-12-01")
        self.assertEqual(self.history[-1].day, "2026-12-03")

    def test_net_difference(self):
        self.assertAlmostEqual(self.history.net_difference, -20)

    def test_count_by_status(self):
        self.assertEqual(self.history.count_by_status(), {"balanced": 1, "short": 1, "over": 1})

    def test_worst_day_is_the_biggest_gap(self):
        self.assertEqual(self.history.worst_day().day, "2026-12-03")

    def test_empty_history(self):
        empty = ClosingHistory([])
        self.assertEqual(len(empty), 0)
        self.assertIsNone(empty.worst_day())
        self.assertEqual(empty.summary()["net_difference"], 0)
        self.assertIsNone(empty.summary()["worst_day"])


class ReportPolymorphismTests(unittest.TestCase):
    def test_base_class_cannot_render(self):
        with self.assertRaises(NotImplementedError):
            Report().render(record())

    def test_every_child_saves_with_the_same_call(self):
        with tempfile.TemporaryDirectory() as folder:
            for report in (TextReport(folder), CsvReport(folder)):
                with self.subTest(report=type(report).__name__):
                    path = report.save(record())
                    self.assertTrue(path.exists())
                    self.assertEqual(path.suffix, report.extension)

    def test_text_report_content(self):
        with tempfile.TemporaryDirectory() as folder:
            text = TextReport(folder).save(record()).read_text(encoding="utf-8")
        self.assertIn("SHORT", text)

    def test_csv_report_has_header_and_one_row(self):
        with tempfile.TemporaryDirectory() as folder:
            path = CsvReport(folder).save(record())
            with open(path, newline="", encoding="utf-8") as file:
                rows = list(csv.DictReader(file))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "short")

    def test_unwritable_folder_raises_data_file_error(self):
        with tempfile.TemporaryDirectory() as folder:
            blocker = Path(folder) / "blocker"
            blocker.write_text("a file, not a folder")
            with self.assertRaises(DataFileError):
                TextReport(blocker / "inside").save(record())


if __name__ == "__main__":
    unittest.main()