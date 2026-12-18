from models.order import Discount, FixedDiscount, Order, PercentDiscount
from services import menu_service, order_service
from utils import file_handler
from utils.exceptions import DataFileError, InvalidInputError
from utils.validation import validate_choice


def build_discount(data):
    """Make a Discount object from {"type": "percent", "value": 10}."""
    if not data:
        return Discount()
    if not isinstance(data, dict):
        raise InvalidInputError('Discount must look like {"type": "percent", "value": 10}.')

    kind = validate_choice(data.get("type", "none"), "Discount type", ("percent", "fixed", "none"))
    if kind == "percent":
        return PercentDiscount(data.get("value", 0))
    if kind == "fixed":
        return FixedDiscount(data.get("value", 0))
    return Discount()


def build_order(payload):
    """Make an Order from the JSON the web page sends. Nothing is saved yet."""
    if not isinstance(payload, dict):
        raise InvalidInputError("Order data must be a JSON object.")

    items = payload.get("items")
    if not isinstance(items, list) or not items:
        raise InvalidInputError("The order needs a non-empty 'items' list.")

    order = Order(
        build_discount(payload.get("discount")),
        order_type=payload.get("order_type") or "takeaway",
        customer_name=payload.get("customer_name", ""),
    )
    for entry in items:
        if not isinstance(entry, dict):
            raise InvalidInputError("Each order item must be an object.")
        item = menu_service.get_item(entry.get("item_id"))  # price comes from the database
        order.add_item(item, entry.get("quantity", 1))
    return order


def preview(payload):
    """Work out the totals without taking payment or saving anything."""
    return build_order(payload).to_dict()


def checkout(payload):
    """Take payment, save the order, write the receipt file."""
    order = build_order(payload)
    order.pay(payload.get("payment_method"), payload.get("paid"))

    order_id = order_service.save_order(order)
    saved = order_service.get_order(order_id)

    receipt_file = None
    try:
        receipt_file = file_handler.save_receipt(saved).name
    except DataFileError as error:
        file_handler.log_error(error)  # the order is saved, only the file failed

    return {
        "order_id": order_id,
        "order": saved,
        "change": order.change,
        "receipt_text": file_handler.format_receipt(saved),
        "receipt_file": receipt_file,
    }