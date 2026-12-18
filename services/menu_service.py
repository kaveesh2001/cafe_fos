import base64
import binascii

from models.menu_item import MenuItem
from services import audit_service
from utils.database import execute, fetch_all
from utils.exceptions import InvalidInputError, ItemNotFoundError
from utils.validation import CATEGORIES, validate_choice, validate_int, validate_text

BASE_SELECT = """
    SELECT m.item_id, m.name, c.name AS category,
           m.price, m.stock, m.is_active,
           IF(m.image IS NULL, 0, m.image_version) AS image_version
    FROM menu_items m
    JOIN categories c ON m.category_id = c.category_id
"""


def get_all_items(category=None, include_inactive=False):
    """Return MenuItem objects, optionally for one category only."""
    sql = BASE_SELECT
    conditions = []
    params = []

    if not include_inactive:
        conditions.append("m.is_active = TRUE")
    if category is not None:
        conditions.append("c.name = %s")
        params.append(validate_choice(category, "Category", CATEGORIES))

    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY c.category_id, m.name"

    rows = fetch_all(sql, tuple(params))
    return [MenuItem.from_row(row) for row in rows]


def get_item(item_id):
    """Return one MenuItem or raise ItemNotFoundError."""
    item_id = validate_int(item_id, "Item id", minimum=1, maximum=10_000_000)
    rows = fetch_all(BASE_SELECT + " WHERE m.item_id = %s", (item_id,))
    if not rows:
        raise ItemNotFoundError(f"No menu item with id {item_id}.")
    return MenuItem.from_row(rows[0])


def search_items(keyword):
    """Find active items whose name contains the keyword."""
    keyword = validate_text(keyword, "Search word")
    rows = fetch_all(
        BASE_SELECT
        + " WHERE m.is_active = TRUE AND m.name LIKE %s ORDER BY m.name",
        (f"%{keyword}%",),
    )
    return [MenuItem.from_row(row) for row in rows]


def add_item(name, category, price, stock=0, by="console"):
    """Add a new item to the menu and return it with its new id."""
    item = MenuItem(name, category, price, stock)  # validates everything

    if fetch_all("SELECT item_id FROM menu_items WHERE name = %s", (item.name,)):
        raise InvalidInputError(f"'{item.name}' is already on the menu.")

    category_rows = fetch_all(
        "SELECT category_id FROM categories WHERE name = %s", (item.category,)
    )
    item.item_id = execute(
        "INSERT INTO menu_items (name, category_id, price, stock) "
        "VALUES (%s, %s, %s, %s)",
        (item.name, category_rows[0]["category_id"], item.price, item.stock),
    )
    audit_service.record(by, "item_added", item.name, f"price={item.price}, stock={item.stock}")
    return item


def update_price(item_id, new_price, by="console"):
    item = get_item(item_id)
    old_price = item.price
    item.price = new_price  # the setter validates the new price
    execute(
        "UPDATE menu_items SET price = %s WHERE item_id = %s",
        (item.price, item.item_id),
    )
    audit_service.record(by, "price_changed", item.name, f"{old_price} -> {item.price}")
    return item


def restock(item_id, quantity, by="console"):
    item = get_item(item_id)
    item.add_stock(quantity)
    execute(
        "UPDATE menu_items SET stock = %s WHERE item_id = %s",
        (item.stock, item.item_id),
    )
    audit_service.record(by, "restocked", item.name, f"+{quantity}, now {item.stock}")
    return item


def deactivate_item(item_id, by="console"):
    """Hide an item from the menu. (Old bills still need it, so we don't delete.)"""
    item = get_item(item_id)
    execute(
        "UPDATE menu_items SET is_active = FALSE WHERE item_id = %s",
        (item.item_id,),
    )
    item.is_active = False
    audit_service.record(by, "item_hidden", item.name)
    return item


def low_stock_items():
    return [item for item in get_all_items() if item.is_low_stock]


def items_by_category(items=None):
    """Group items into a dictionary: category name -> list of items."""
    if items is None:
        items = get_all_items()
    grouped = {}
    for item in items:
        grouped.setdefault(item.category, []).append(item)
    return grouped


# ---------- photos ----------

MAX_IMAGE_BYTES = 1_000_000          # 1 MB. The browser shrinks photos before sending them.

# The first bytes of a file tell what it really is (a renamed .exe is not a photo).
IMAGE_SIGNATURES = {
    b"\xff\xd8\xff": "image/jpeg",
    b"\x89PNG\r\n\x1a\n": "image/png",
}


def _image_type(data):
    for signature, kind in IMAGE_SIGNATURES.items():
        if data.startswith(signature):
            return kind
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def set_image(item_id, data_url, by="console"):
    """Save a photo for an item. data_url looks like 'data:image/jpeg;base64,/9j/4AAQ...'."""
    item = get_item(item_id)
    text = str(data_url or "")
    if "," in text:
        text = text.split(",", 1)[1]               # drop the 'data:image/jpeg;base64' part
    try:
        data = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError) as error:
        raise InvalidInputError("The photo could not be read.") from error

    if not data:
        raise InvalidInputError("Choose a photo first.")
    if len(data) > MAX_IMAGE_BYTES:
        raise InvalidInputError("The photo is too big (1 MB at most).")
    kind = _image_type(data)
    if kind is None:
        raise InvalidInputError("The photo must be a JPEG, PNG or WebP image.")

    execute(
        "UPDATE menu_items SET image = %s, image_type = %s, image_version = image_version + 1 "
        "WHERE item_id = %s",
        (data, kind, item.item_id),
    )
    audit_service.record(by, "photo_changed", item.name, f"{len(data) // 1024} KB")
    return get_item(item.item_id)


def remove_image(item_id, by="console"):
    item = get_item(item_id)
    execute(
        "UPDATE menu_items SET image = NULL, image_type = NULL, "
        "image_version = image_version + 1 WHERE item_id = %s",
        (item.item_id,),
    )
    audit_service.record(by, "photo_removed", item.name)
    return get_item(item.item_id)


def get_image(item_id):
    """(bytes, content type) of an item's photo. Raises ItemNotFoundError if it has none."""
    item_id = validate_int(item_id, "Item id", minimum=1, maximum=10_000_000)
    rows = fetch_all("SELECT image, image_type FROM menu_items WHERE item_id = %s", (item_id,))
    if not rows or rows[0]["image"] is None:
        raise ItemNotFoundError(f"Item {item_id} has no photo.")
    return bytes(rows[0]["image"]), rows[0]["image_type"]