from csv import DictWriter
from pathlib import Path

import config
from utils.exceptions import DataFileError
from utils.validation import validate_int

BASE_DIR = Path(__file__).resolve().parent.parent
RECEIPT_DIR = BASE_DIR / "data" / "receipts"
EXPORT_DIR = BASE_DIR / "data" / "exports"
LOG_FILE = BASE_DIR / "data" / "logs" / "errors.log"

CAFE_NAME = "Lanka Brew Cafe"
WIDTH = 42


def money_row(label, value):
    """One line of the receipt: label on the left, amount on the right."""
    return f"{label:<28}{float(value):>14,.2f}"


def format_receipt(order):
    """Turn an order dictionary (from get_order) into receipt text."""
    divider = "-" * WIDTH
    lines = [
        CAFE_NAME.center(WIDTH),
        divider,
        f"Order #{order['order_id']:04d}",
        f"Date: {order['created_at']:%Y-%m-%d %H:%M}",
    ]
    kind = {"dine_in": "Dine-in", "takeaway": "Takeaway"}.get(order.get("order_type"), "")
    if kind:
        name = order.get("customer_name") or ""
        text = f"{kind} - {name}" if name else kind
        lines.append(text[:WIDTH])          # a long name must not break the 42-wide paper
    if order.get("status") == "void":
        lines.append("*** VOID - NOT A VALID BILL ***".center(WIDTH))
    lines.append(divider)
    for item in order["lines"]:
        lines.append(money_row(f"{item['quantity']} x {item['name']}", item["line_total"]))
    lines.append(divider)
    lines.append(money_row("Subtotal", order["subtotal"]))
    if float(order["discount"]) > 0:
        lines.append(money_row("Discount", -float(order["discount"])))
    lines.append(money_row("Tax", order["tax"]))
    lines.append(money_row("TOTAL", order["total"]))
    lines.append(divider)

    method = (order["payment_method"] or "").title()
    change = round(float(order["paid"]) - float(order["total"]), 2)
    lines.append(money_row(f"Paid by {method}", order["paid"]))
    lines.append(money_row("Change", change))
    lines.append(divider)
    lines.append("Thank you! Come again.".center(WIDTH))
    return "\n".join(lines)


def save_receipt(order):
    """Write the receipt to data/receipts/receipt_0001.txt and return its path."""
    path = RECEIPT_DIR / f"receipt_{order['order_id']:04d}.txt"
    try:
        RECEIPT_DIR.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as file:
            file.write(format_receipt(order) + "\n")
    except OSError as error:
        raise DataFileError(f"Could not write {path.name}: {error}") from error
    return path


def read_receipt(order_id):
    """Build the receipt from the database, so it works for every order (and shows VOID)."""
    from services import order_service   # imported here: order_service also imports this file

    order_id = validate_int(order_id, "Order id", minimum=1, maximum=10_000_000)
    return format_receipt(order_service.get_order(order_id))


def write_csv(filename, rows, columns):
    """Save a list of dictionaries as a CSV file in data/exports."""
    path = EXPORT_DIR / Path(filename).name  # .name drops any folder part
    try:
        EXPORT_DIR.mkdir(parents=True, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as file:
            writer = DictWriter(file, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
    except OSError as error:
        raise DataFileError(f"Could not write {path.name}: {error}") from error
    return path


def log_error(error):
    """Add one line to the error log. Logging must never crash the app."""
    stamp = config.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as file:
            file.write(f"{stamp} | {type(error).__name__} | {error}\n")
    except OSError:
        pass


def read_log(last=10):
    """Return the last few lines of the error log."""
    try:
        with open(LOG_FILE, "r", encoding="utf-8") as file:
            return [line.rstrip("\n") for line in file][-last:]
    except FileNotFoundError:
        return []