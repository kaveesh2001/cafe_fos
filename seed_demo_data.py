"""Fill the database with demo orders so the analytics have something to show.

WARNING: this deletes ALL existing orders first. Use it for demo data only.
"""
import random
from datetime import timedelta

import config
from models.order import Discount, FixedDiscount, Order, PercentDiscount
from services.menu_service import get_all_items
from utils.database import get_connection
from utils.validation import PAYMENT_METHODS

DAYS = 14
ORDERS_PER_DAY = (12, 30)
HOURS = range(8, 21)  # the café is open 8:00 - 20:59
HOUR_WEIGHTS = [3, 5, 3, 2, 6, 7, 3, 3, 4, 5, 4, 2, 1]  # lunch time is busiest


def make_order(items):
    discount = random.choice(
        [Discount(), Discount(), PercentDiscount(10), FixedDiscount(100)]
    )
    order = Order(discount)
    for item in random.sample(items, random.randint(1, 4)):
        order.add_item(item, random.randint(1, 3))
    method = random.choices(PAYMENT_METHODS, weights=[6, 4])[0]
    order.pay(method, order.total + random.choice([0, 0, 50, 100, 500]))
    return order


def random_time(day):
    hour = random.choices(HOURS, weights=HOUR_WEIGHTS)[0]
    moment = day.replace(
        hour=hour,
        minute=random.randint(0, 59),
        second=random.randint(0, 59),
        microsecond=0,
    )
    if moment > config.now():  # no orders in the future
        moment -= timedelta(days=1)
    return moment


def seed():
    random.seed(2026)
    items = get_all_items()
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("DELETE FROM orders")  # order_items go too (CASCADE)

        count = 0
        for days_ago in range(DAYS - 1, -1, -1):
            day = config.now() - timedelta(days=days_ago)
            for _ in range(random.randint(*ORDERS_PER_DAY)):
                order = make_order(items)
                cursor.execute(
                    "INSERT INTO orders (created_at, subtotal, discount, tax, total, "
                    "payment_method, paid) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (
                        random_time(day),
                        order.subtotal,
                        order.discount_amount,
                        order.tax,
                        order.total,
                        order.payment_method,
                        order.paid,
                    ),
                )
                order_id = cursor.lastrowid
                for line in order.lines.values():
                    cursor.execute(
                        "INSERT INTO order_items (order_id, item_id, quantity, unit_price) "
                        "VALUES (%s, %s, %s, %s)",
                        (order_id, line.item.item_id, line.quantity, line.unit_price),
                    )
                count += 1

        connection.commit()
        print(f"Created {count} demo orders over {DAYS} days.")
    finally:
        connection.close()


if __name__ == "__main__":
    seed()