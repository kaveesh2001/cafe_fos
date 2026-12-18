from datetime import date, datetime, timedelta
from decimal import Decimal

import config
from utils.database import fetch_all
from utils.exceptions import InvalidInputError
from utils.validation import validate_int


def parse_date(value, field="Date"):
    """Accept a date object or a text like '2026-11-30'."""
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value).strip(), "%Y-%m-%d").date()
    except ValueError as error:
        raise InvalidInputError(f"{field} must look like 2026-11-30.") from error


def get_range(start=None, end=None, days=7):
    """Return (start, end) dates. Default: the last `days` days up to today."""
    end = parse_date(end, "End date") if end is not None else config.today()
    if start is not None:
        start = parse_date(start, "Start date")
    else:
        start = end - timedelta(days=validate_int(days, "Days", 1, 366) - 1)
    if start > end:
        raise InvalidInputError("Start date must not be after the end date.")
    return start, end


def _clean(row):
    """Turn Decimal values from MySQL into normal floats."""
    return {
        key: float(value) if isinstance(value, Decimal) else value
        for key, value in row.items()
    }


def summary(start=None, end=None, days=7):
    start, end = get_range(start, end, days)
    row = fetch_all(
        "SELECT COUNT(*) AS orders, "
        "COALESCE(SUM(total), 0) AS revenue, "
        "COALESCE(AVG(total), 0) AS average_order, "
        "COALESCE(SUM(discount), 0) AS discounts "
        "FROM orders WHERE status = 'paid' AND DATE(created_at) BETWEEN %s AND %s",
        (start, end),
    )[0]
    sold = fetch_all(
        "SELECT CAST(COALESCE(SUM(oi.quantity), 0) AS UNSIGNED) AS items_sold "
        "FROM order_items oi JOIN orders o ON oi.order_id = o.order_id "
        "WHERE o.status = 'paid' AND DATE(o.created_at) BETWEEN %s AND %s",
        (start, end),
    )[0]

    result = _clean(row)
    result["average_order"] = round(result["average_order"], 2)
    result["items_sold"] = sold["items_sold"]
    result["start"] = start.isoformat()
    result["end"] = end.isoformat()
    return result


def daily_sales(start=None, end=None, days=7):
    """One row per day, including days with no sales."""
    start, end = get_range(start, end, days)
    rows = fetch_all(
        "SELECT DATE(created_at) AS day, COUNT(*) AS orders, SUM(total) AS revenue "
        "FROM orders WHERE status = 'paid' AND DATE(created_at) BETWEEN %s AND %s "
        "GROUP BY DATE(created_at)",
        (start, end),
    )
    by_day = {row["day"]: _clean(row) for row in rows}

    result = []
    current = start
    while current <= end:
        row = by_day.get(current, {"day": current, "orders": 0, "revenue": 0.0})
        result.append({**row, "day": current.isoformat()})
        current += timedelta(days=1)
    return result


def sales_by_hour(start=None, end=None, days=7):
    """One row for every hour of the day (0-23)."""
    start, end = get_range(start, end, days)
    rows = fetch_all(
        "SELECT HOUR(created_at) AS hour, COUNT(*) AS orders, SUM(total) AS revenue "
        "FROM orders WHERE status = 'paid' AND DATE(created_at) BETWEEN %s AND %s "
        "GROUP BY HOUR(created_at)",
        (start, end),
    )
    by_hour = {row["hour"]: _clean(row) for row in rows}
    return [
        by_hour.get(hour, {"hour": hour, "orders": 0, "revenue": 0.0})
        for hour in range(24)
    ]


def busiest_hour(start=None, end=None, days=7):
    hours = sales_by_hour(start, end, days)
    best = max(hours, key=lambda row: row["orders"])
    return best if best["orders"] > 0 else None


def top_items(start=None, end=None, days=7, limit=5):
    start, end = get_range(start, end, days)
    limit = validate_int(limit, "Limit", minimum=1, maximum=100)
    rows = fetch_all(
        "SELECT m.name, c.name AS category, "
        "CAST(SUM(oi.quantity) AS UNSIGNED) AS quantity_sold, "
        "SUM(oi.quantity * oi.unit_price) AS revenue "
        "FROM order_items oi "
        "JOIN orders o ON oi.order_id = o.order_id "
        "JOIN menu_items m ON oi.item_id = m.item_id "
        "JOIN categories c ON m.category_id = c.category_id "
        "WHERE o.status = 'paid' AND DATE(o.created_at) BETWEEN %s AND %s "
        "GROUP BY m.item_id, m.name, c.name "
        "ORDER BY quantity_sold DESC, revenue DESC "
        "LIMIT %s",
        (start, end, limit),
    )
    return [_clean(row) for row in rows]


def sales_by_category(start=None, end=None, days=7):
    start, end = get_range(start, end, days)
    rows = fetch_all(
        "SELECT c.name AS category, "
        "CAST(SUM(oi.quantity) AS UNSIGNED) AS quantity_sold, "
        "SUM(oi.quantity * oi.unit_price) AS revenue "
        "FROM order_items oi "
        "JOIN orders o ON oi.order_id = o.order_id "
        "JOIN menu_items m ON oi.item_id = m.item_id "
        "JOIN categories c ON m.category_id = c.category_id "
        "WHERE o.status = 'paid' AND DATE(o.created_at) BETWEEN %s AND %s "
        "GROUP BY c.category_id, c.name "
        "ORDER BY revenue DESC",
        (start, end),
    )
    result = [_clean(row) for row in rows]
    grand_total = sum(row["revenue"] for row in result)
    for row in result:
        row["percent"] = round(100 * row["revenue"] / grand_total, 1) if grand_total else 0.0
    return result


def payment_split(start=None, end=None, days=7):
    start, end = get_range(start, end, days)
    rows = fetch_all(
        "SELECT payment_method, COUNT(*) AS orders, SUM(total) AS revenue "
        "FROM orders WHERE status = 'paid' AND DATE(created_at) BETWEEN %s AND %s "
        "GROUP BY payment_method",
        (start, end),
    )
    return [_clean(row) for row in rows]


def unsold_items(start=None, end=None, days=7):
    """Menu items that nobody bought in the period (uses set difference)."""
    start, end = get_range(start, end, days)
    all_names = {
        row["name"]
        for row in fetch_all("SELECT name FROM menu_items WHERE is_active = TRUE")
    }
    sold_names = {
        row["name"]
        for row in fetch_all(
            "SELECT DISTINCT m.name FROM order_items oi "
            "JOIN orders o ON oi.order_id = o.order_id "
            "JOIN menu_items m ON oi.item_id = m.item_id "
            "WHERE o.status = 'paid' AND DATE(o.created_at) BETWEEN %s AND %s",
            (start, end),
        )
    }
    return sorted(all_names - sold_names)