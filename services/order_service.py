from mysql.connector import Error as MySQLError

from services import audit_service
from utils.database import fetch_all, get_connection
from utils.exceptions import (
    AlreadyClosedError,
    DatabaseError,
    EmptyOrderError,
    InvalidInputError,
    ItemNotFoundError,
    OutOfStockError,
)
from utils.validation import validate_int, validate_text


def save_order(order):
    """Save a paid order and reduce the stock. All or nothing."""
    if not order.lines:
        raise EmptyOrderError("Cannot save an empty order.")
    if order.payment_method is None:
        raise InvalidInputError("Take the payment before saving the order.")

    connection = get_connection()
    try:
        cursor = connection.cursor()

        cursor.execute(
            "INSERT INTO orders (subtotal, discount, tax, total, payment_method, paid, "
            "order_type, customer_name) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (
                order.subtotal,
                order.discount_amount,
                order.tax,
                order.total,
                order.payment_method,
                order.paid,
                order.order_type,
                order.customer_name,
            ),
        )
        order_id = cursor.lastrowid

        for line in order.lines.values():
            # Only reduce stock if enough is still there.
            cursor.execute(
                "UPDATE menu_items SET stock = stock - %s "
                "WHERE item_id = %s AND stock >= %s",
                (line.quantity, line.item.item_id, line.quantity),
            )
            if cursor.rowcount == 0:
                cursor.execute(
                    "SELECT stock FROM menu_items WHERE item_id = %s",
                    (line.item.item_id,),
                )
                available = cursor.fetchone()[0]
                raise OutOfStockError(line.item.name, available, line.quantity)

            cursor.execute(
                "INSERT INTO order_items (order_id, item_id, quantity, unit_price) "
                "VALUES (%s, %s, %s, %s)",
                (order_id, line.item.item_id, line.quantity, line.unit_price),
            )

        connection.commit()
        return order_id

    except OutOfStockError:
        connection.rollback()
        raise
    except MySQLError as error:
        connection.rollback()
        raise DatabaseError(f"Could not save the order: {error}") from error
    finally:
        connection.close()


def get_order(order_id):
    """Return one saved order as a dictionary, with its lines."""
    order_id = validate_int(order_id, "Order id", minimum=1, maximum=10_000_000)
    rows = fetch_all("SELECT * FROM orders WHERE order_id = %s", (order_id,))
    if not rows:
        raise ItemNotFoundError(f"No order with id {order_id}.")

    order = rows[0]
    order["lines"] = fetch_all(
        """
        SELECT m.name, oi.quantity, oi.unit_price,
               oi.quantity * oi.unit_price AS line_total
        FROM order_items oi
        JOIN menu_items m ON oi.item_id = m.item_id
        WHERE oi.order_id = %s
        ORDER BY oi.order_item_id
        """,
        (order_id,),
    )
    return order


def list_orders(limit=20):
    """Return the most recent orders (newest first), paid and void."""
    limit = validate_int(limit, "Limit", minimum=1, maximum=500)
    return fetch_all(
        "SELECT order_id, created_at, total, payment_method, status, voided_by, void_reason, "
        "order_type, customer_name "
        "FROM orders ORDER BY created_at DESC, order_id DESC LIMIT %s",
        (limit,),
    )


def void_order(order_id, reason, voided_by, restock=True):
    """Cancel a paid order. The row is KEPT and marked 'void', so the records still add up.

    restock=True puts the items back in stock. Use False for food that was already made."""
    order_id = validate_int(order_id, "Order id", minimum=1, maximum=10_000_000)
    reason = validate_text(reason, "Reason", 3, 200)

    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        # FOR UPDATE locks this order row until commit: two people cannot void it at once.
        cursor.execute(
            "SELECT order_id, status, DATE(created_at) AS day FROM orders "
            "WHERE order_id = %s FOR UPDATE",
            (order_id,),
        )
        order = cursor.fetchone()
        if order is None:
            raise ItemNotFoundError(f"No order with id {order_id}.")
        if order["status"] == "void":
            raise InvalidInputError(f"Order #{order_id} is already void.")

        # A closed day is final: its cash was counted and its report was written.
        cursor.execute("SELECT 1 FROM day_closings WHERE closing_date = %s", (order["day"],))
        if cursor.fetchone():
            raise AlreadyClosedError(
                f"{order['day']} is already closed, so order #{order_id} cannot be voided."
            )

        if restock:
            cursor.execute(
                "SELECT item_id, quantity FROM order_items WHERE order_id = %s", (order_id,)
            )
            for line in cursor.fetchall():
                cursor.execute(
                    "UPDATE menu_items SET stock = stock + %s WHERE item_id = %s",
                    (line["quantity"], line["item_id"]),
                )

        cursor.execute(
            "UPDATE orders SET status = 'void', voided_at = NOW(), voided_by = %s, "
            "void_reason = %s WHERE order_id = %s",
            (voided_by, reason, order_id),
        )
        connection.commit()

    except MySQLError as error:
        connection.rollback()
        raise DatabaseError(f"Could not void the order: {error}") from error
    except Exception:
        connection.rollback()     # our own errors (already void, day closed) undo too
        raise
    finally:
        connection.close()

    audit_service.record(
        voided_by, "order_voided", f"order #{order_id}",
        f"reason: {reason}; items back in stock: {'yes' if restock else 'no'}",
    )
    return get_order(order_id)