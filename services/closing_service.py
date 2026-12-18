"""Closing the trading day: count the drawer, save the result, write the report."""

from datetime import date, timedelta

import config
from models.closing_history import ClosingHistory
from models.day_close import DayClose, difference_status
from services import audit_service
from utils import closing_report, file_handler
from utils.database import execute, fetch_all
from utils.exceptions import AlreadyClosedError, DatabaseError, DataFileError, InvalidInputError
from utils.validation import validate_int, validate_text

SALES_SQL = (
    "SELECT payment_method, COUNT(*) AS orders, COALESCE(SUM(total), 0) AS revenue "
    "FROM orders WHERE status = 'paid' AND created_at >= %s AND created_at < %s "
    "GROUP BY payment_method"
)
REPORTS = [closing_report.TextReport(), closing_report.CsvReport()]   # one object per file type
SELECT_CLOSING = (
    "SELECT closing_id, closing_date, orders, opening_float, cash_sales, card_sales, "
    "expected_cash, counted_cash, difference, note, closed_by, closed_at FROM day_closings"
)


def parse_day(text=None):
    """None or '' -> today. '2026-12-03' -> that day. A day in the future cannot be closed."""
    if text in (None, ""):
        return config.today()
    try:
        day = date.fromisoformat(str(text))
    except ValueError as error:
        raise InvalidInputError("Day must look like 2026-12-03.") from error
    if day > config.today():
        raise InvalidInputError("A day in the future cannot be closed.")
    return day


def sales_for_day(day):
    """Orders, cash sales and card sales for one day, straight from the orders table."""
    rows = fetch_all(SALES_SQL, (day.isoformat(), (day + timedelta(days=1)).isoformat()))
    by_method = {row["payment_method"]: row["revenue"] for row in rows}   # dict comprehension
    return {
        "orders": sum(int(row["orders"]) for row in rows),
        "cash_sales": by_method.get("cash", 0),
        "card_sales": by_method.get("card", 0),
    }


def _finish(row):
    """Add the fields the browser needs (status, total, report text) to a saved record."""
    closing = dict(row)
    closing["status"] = difference_status(closing["difference"])
    closing["total_sales"] = closing["cash_sales"] + closing["card_sales"]
    closing["report_text"] = closing_report.format_closing_report(closing)
    closing["report_file"] = "data/reports/" + closing_report.report_path(closing).name
    return closing


def get_closing(day):
    rows = fetch_all(SELECT_CLOSING + " WHERE closing_date = %s", (day.isoformat(),))
    return _finish(rows[0]) if rows else None


def preview(day_text=None, opening_float=0):
    """What the system expects for this day. If it is already closed, show the saved record."""
    day = parse_day(day_text)
    closing = get_closing(day)
    if closing:
        return {"day": day.isoformat(), "closed": True, "closing": closing}
    figures = DayClose(day.isoformat(), opening_float=opening_float, **sales_for_day(day))
    return {"day": day.isoformat(), "closed": False, **figures.to_dict()}


def _clean_note(note):
    note = str(note or "").strip()
    return validate_text(note, "note", 1, 200) if note else ""


def close_day(day_text, counted_cash, opening_float, note, closed_by):
    day = parse_day(day_text)
    if get_closing(day):
        raise AlreadyClosedError(f"{day.isoformat()} is already closed.")

    figures = DayClose(day.isoformat(), opening_float=opening_float, **sales_for_day(day))
    figures.count_cash(counted_cash)          # validates the amount
    note = _clean_note(note)

    try:
        execute(
            "INSERT INTO day_closings (closing_date, orders, opening_float, cash_sales, card_sales, "
            "expected_cash, counted_cash, difference, note, closed_by) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (day.isoformat(), figures.orders, figures.opening_float, figures.cash_sales,
             figures.card_sales, figures.expected_cash, figures.counted_cash,
             figures.difference, note, closed_by),
        )
    except DatabaseError as error:
        # UNIQUE(closing_date): two people pressing the button at the same moment.
        if "Duplicate" in str(error):
            raise AlreadyClosedError(f"{day.isoformat()} is already closed.") from error
        raise

    closing = get_closing(day)
    audit_service.record(
        closed_by, "day_closed", day.isoformat(),
        f"expected {figures.expected_cash}, counted {figures.counted_cash}, {figures.status}",
    )
    try:
        for report in REPORTS:                # same call, different result for each child class
            report.save(closing)
        closing_report.append_to_log(closing)
    except DataFileError as error:
        file_handler.log_error(error)         # the day IS closed; only the file failed
        closing["report_file"] = None
    return closing


def _recent_rows(limit):
    limit = validate_int(limit, "limit", 1, 100)
    return fetch_all(SELECT_CLOSING + " ORDER BY closing_date DESC LIMIT %s", (limit,))


def list_closings(limit=10):
    return [_finish(row) for row in _recent_rows(limit)]


def history_summary(limit=10):
    """How accurate the cash drawer has been over the last few closed days."""
    history = ClosingHistory(DayClose.from_record(row) for row in _recent_rows(limit))
    return history.summary()