"""Reports for a closed day (file handling + inheritance and polymorphism)."""

import csv
import io
from pathlib import Path

from utils.exceptions import DataFileError

REPORT_DIR = Path(__file__).resolve().parent.parent / "data" / "reports"
CSV_NAME = "closings.csv"
CSV_FIELDS = [
    "closing_date", "orders", "card_sales", "cash_sales", "total_sales",
    "opening_float", "expected_cash", "counted_cash", "difference", "status",
    "closed_by", "closed_at", "note",
]


def _money(value):
    return f"Rs. {float(value):>12,.2f}"


def format_closing_report(closing):
    """Build the report text from one closing record (a dict)."""
    difference = float(closing["difference"])
    label = {"balanced": "BALANCED", "short": "SHORT", "over": "OVER"}[closing["status"]]
    lines = [
        "=" * 44,
        "      LANKA BREW CAFE - END OF DAY REPORT",
        "=" * 44,
        f"Date           : {closing['closing_date']}",
        f"Closed by      : {closing['closed_by']}",
        f"Closed at      : {closing['closed_at']}",
        "",
        f"Orders         : {int(closing['orders'])}",
        f"Card sales     : {_money(closing['card_sales'])}",
        f"Cash sales     : {_money(closing['cash_sales'])}",
        f"Total sales    : {_money(closing['total_sales'])}",
        "",
        "CASH DRAWER",
        f"Opening float  : {_money(closing['opening_float'])}",
        f"Expected cash  : {_money(closing['expected_cash'])}",
        f"Counted cash   : {_money(closing['counted_cash'])}",
        f"Difference     : {_money(difference)}  ({label})",
    ]
    if closing.get("note"):
        lines += ["", f"Note: {closing['note']}"]
    return "\n".join(lines) + "\n"


class Report:
    """Base class. A child decides HOW to write a closing (render). The base decides WHERE and saves it."""

    extension = ""          # each child sets its own
    newline = None          # how open() treats line endings

    def __init__(self, folder=None):
        self.folder = Path(folder) if folder else REPORT_DIR

    def render(self, closing):
        raise NotImplementedError("A child class must write its own render().")

    def path_for(self, closing):
        return self.folder / f"close_{closing['closing_date']}{self.extension}"

    def save(self, closing):
        """Same steps for every report type. Only render() changes (polymorphism)."""
        path = self.path_for(closing)
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8", newline=self.newline) as file:
                file.write(self.render(closing))
        except OSError as error:
            raise DataFileError(f"Could not save the day report: {error}") from error
        return path


class TextReport(Report):
    extension = ".txt"

    def render(self, closing):
        return format_closing_report(closing)


class CsvReport(Report):
    extension = ".csv"
    newline = ""            # the csv module writes its own line endings

    def render(self, closing):
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerow({**closing, "closing_date": str(closing["closing_date"])})
        return buffer.getvalue()


def report_path(closing):
    return TextReport().path_for(closing)


def append_to_log(closing, folder=None):
    """Add one row to the running closings.csv (one file that holds every day)."""
    folder = Path(folder) if folder else REPORT_DIR
    csv_path = folder / CSV_NAME
    try:
        folder.mkdir(parents=True, exist_ok=True)
        new_file = not csv_path.exists()
        with open(csv_path, "a", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=CSV_FIELDS, extrasaction="ignore")
            if new_file:
                writer.writeheader()
            writer.writerow({**closing, "closing_date": str(closing["closing_date"])})
    except OSError as error:
        raise DataFileError(f"Could not update the closings log: {error}") from error


def save_closing_report(closing, text=None):
    """Older helper kept so old code still works: the .txt report plus the log row."""
    path = TextReport().save(closing)
    append_to_log(closing)
    return path