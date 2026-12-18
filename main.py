from models.order import Discount, FixedDiscount, Order, PercentDiscount
from services import analytics_service, menu_service, order_service
from utils import file_handler
from utils.exceptions import CafeError, DatabaseError, DataFileError
from utils.validation import (
    CATEGORIES,
    PAYMENT_METHODS,
    ask,
    validate_amount,
    validate_choice,
    validate_int,
    validate_text,
)

SERIOUS_ERRORS = (DatabaseError, DataFileError)


def money(value):
    return f"Rs. {float(value):,.2f}"


def report(error):
    """Show an error to the cashier. Serious ones also go to the log file."""
    print(f"  ! {error}")
    if isinstance(error, SERIOUS_ERRORS):
        file_handler.log_error(error)


def ask_item(prompt="Item id: "):
    item_id = ask(prompt, validate_int, "Item id", 1, 10_000_000)
    return menu_service.get_item(item_id)


# ---------- menu ----------

def show_menu():
    for category, items in menu_service.items_by_category().items():
        print(f"\n{category}")
        for item in items:
            warning = "  (low stock!)" if item.is_low_stock else ""
            print(
                f"  {item.item_id:>3}  {item.name:<22}"
                f"{money(item.price):>14}  stock {item.stock}{warning}"
            )


def search_menu():
    word = ask("Search for: ", validate_text, "Search word")
    items = menu_service.search_items(word)
    if not items:
        print("  No items found.")
        return
    for item in items:
        print(f"  {item.item_id:>3}  {item}")


# ---------- orders ----------

def print_order(order):
    print()
    for line in order.lines.values():
        print(f"  {line.quantity} x {line.item.name:<22}{money(line.line_total):>14}")
    print(f"  Subtotal: {money(order.subtotal)}")
    if order.discount_amount:
        print(f"  Discount ({order.discount.label}): -{money(order.discount_amount)}")
    print(f"  Tax: {money(order.tax)}")
    print(f"  TOTAL: {money(order.total)}")


def apply_discount(order):
    kind = ask(
        "Discount type (percent / fixed / none): ",
        validate_choice, "Discount type", ("percent", "fixed", "none"),
    )
    if kind == "percent":
        order.discount = PercentDiscount(ask("Percent: ", validate_amount, "Percent", 0, 100))
    elif kind == "fixed":
        order.discount = FixedDiscount(ask("Amount: ", validate_amount, "Amount", 0))
    else:
        order.discount = Discount()


def finish_order(order):
    """Take payment, save the order and print the receipt. True when done."""
    if not order.lines:
        print("  ! Add at least one item first.")
        return False

    print(f"  Total to pay: {money(order.total)}")
    method = ask(
        "Payment method (cash / card): ",
        validate_choice, "Payment method", PAYMENT_METHODS,
    )
    paid = ask("Amount received: ", validate_amount, "Amount")
    change = order.pay(method, paid)

    order_id = order_service.save_order(order)
    receipt = order_service.get_order(order_id)
    print()
    print(file_handler.format_receipt(receipt))
    print(f"\n  Change to give: {money(change)}")

    try:
        path = file_handler.save_receipt(receipt)
        print(f"  Receipt saved: {path.name}")
    except DataFileError as error:
        report(error)
        print("  The order is saved, but the receipt file was not written.")
    return True


def new_order():
    order = Order()
    while True:
        print_order(order)
        choice = input("\n  [a]dd  [r]emove  [d]iscount  [p]ay  [c]ancel\n> ").strip().lower()
        try:
            if choice == "a":
                item = ask_item()
                quantity = ask("Quantity: ", validate_int, "Quantity", 1, 100)
                order.add_item(item, quantity)
            elif choice == "r":
                order.remove_item(ask_item("Item id to remove: ").name)
            elif choice == "d":
                apply_discount(order)
            elif choice == "p":
                if finish_order(order):
                    return
            elif choice == "c":
                print("  Order cancelled.")
                return
            else:
                print("  ! Choose a, r, d, p or c.")
        except CafeError as error:
            report(error)


def recent_orders():
    orders = order_service.list_orders(10)
    if not orders:
        print("  No orders yet.")
        return
    for row in orders:
        print(
            f"  #{row['order_id']:04d}  {row['created_at']:%Y-%m-%d %H:%M}"
            f"  {money(row['total']):>14}  {row['payment_method']}"
        )


def view_receipt():
    order_id = ask("Order number: ", validate_int, "Order number", 1, 10_000_000)
    print()
    print(file_handler.read_receipt(order_id))


# ---------- reports ----------

def sales_report():
    days = ask("How many days (1-90): ", validate_int, "Days", 1, 90)
    s = analytics_service.summary(days=days)
    print(f"\n  {s['start']} to {s['end']}")
    print(f"  Orders: {s['orders']}   Items sold: {s['items_sold']}")
    print(f"  Revenue: {money(s['revenue'])}   Average order: {money(s['average_order'])}")

    print("\n  Top items:")
    top = analytics_service.top_items(days=days, limit=5)
    for rank, row in enumerate(top, start=1):
        print(
            f"   {rank}. {row['name']:<22}{row['quantity_sold']:>5} sold"
            f"  {money(row['revenue']):>14}"
        )

    peak = analytics_service.busiest_hour(days=days)
    if peak:
        print(f"\n  Busiest hour: {peak['hour']:02d}:00 ({peak['orders']} orders)")

    print("\n  By category:")
    for row in analytics_service.sales_by_category(days=days):
        print(f"   {row['category']:<14}{money(row['revenue']):>16}  {row['percent']:>5}%")


def export_top_items():
    days = ask("How many days (1-90): ", validate_int, "Days", 1, 90)
    rows = analytics_service.top_items(days=days, limit=20)
    path = file_handler.write_csv(
        "top_items.csv", rows, ["name", "category", "quantity_sold", "revenue"]
    )
    print(f"  Saved {len(rows)} rows to {path}")


# ---------- menu management ----------

def add_menu_item():
    name = ask("Name: ", validate_text, "Name")
    category = ask(
        f"Category ({', '.join(CATEGORIES)}): ",
        validate_choice, "Category", CATEGORIES,
    )
    price = ask("Price: ", validate_amount, "Price")
    stock = ask("Starting stock: ", validate_int, "Stock", 0, 100_000)
    item = menu_service.add_item(name, category, price, stock)
    print(f"  Added #{item.item_id}: {item}")


def change_price():
    item = ask_item()
    price = ask(f"New price for {item.name}: ", validate_amount, "Price")
    print(f"  {menu_service.update_price(item.item_id, price)}")


def restock_item():
    item = ask_item()
    quantity = ask("How many to add: ", validate_int, "Quantity", 1, 100_000)
    print(f"  {menu_service.restock(item.item_id, quantity)}")


def hide_item():
    item = ask_item()
    menu_service.deactivate_item(item.item_id)
    print(f"  '{item.name}' is now hidden from the menu.")


def low_stock_report():
    items = menu_service.low_stock_items()
    if not items:
        print("  Nothing is low on stock.")
        return
    for item in items:
        print(f"  {item.name:<22}{item.stock} left")


MENU = {
    "1": ("Show menu", show_menu),
    "2": ("New order", new_order),
    "3": ("Search item", search_menu),
    "4": ("Recent orders", recent_orders),
    "5": ("View a receipt", view_receipt),
    "6": ("Sales report", sales_report),
    "7": ("Export top items to CSV", export_top_items),
    "8": ("Add menu item", add_menu_item),
    "9": ("Change a price", change_price),
    "10": ("Restock an item", restock_item),
    "11": ("Hide an item", hide_item),
    "12": ("Low stock report", low_stock_report),
}


def main():
    print("Lanka Brew Cafe - POS")
    while True:
        print("\n=== MAIN MENU ===")
        for key, (label, _) in MENU.items():
            print(f"  {key:>2}. {label}")
        print("   0. Exit")

        choice = input("Choose: ").strip()
        if choice == "0":
            print("Goodbye!")
            break

        entry = MENU.get(choice)
        if entry is None:
            print("  ! Choose a number from the menu.")
            continue

        try:
            entry[1]()
        except CafeError as error:
            report(error)
        except Exception as error:  # last safety net
            print("  ! Something unexpected went wrong. It was written to the log.")
            file_handler.log_error(error)


if __name__ == "__main__":
    main()