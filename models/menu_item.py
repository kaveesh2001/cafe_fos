from utils.exceptions import OutOfStockError
from utils.validation import (
    CATEGORIES,
    validate_amount,
    validate_choice,
    validate_int,
    validate_text,
)


class MenuItem:
    """One item on the café menu."""

    LOW_STOCK_LIMIT = 10  # class attribute: same for every item

    def __init__(self, name, category, price, stock=0, item_id=None, is_active=True,
                 image_version=0):
        self.item_id = item_id
        self.image_version = int(image_version or 0)   # 0 = no photo; goes up by 1 on every new photo
        self.name = validate_text(name, "Name")
        self.category = validate_choice(category, "Category", CATEGORIES)
        self.price = price      # goes through the setter below
        self.stock = stock      # goes through the setter below
        self.is_active = is_active

    @property
    def price(self):
        return self._price

    @price.setter
    def price(self, value):
        self._price = validate_amount(value, "Price", minimum=0.0)

    @property
    def stock(self):
        return self._stock

    @stock.setter
    def stock(self, value):
        self._stock = validate_int(value, "Stock", minimum=0, maximum=100_000)

    @property
    def is_low_stock(self):
        return self._stock <= self.LOW_STOCK_LIMIT

    @property
    def image_url(self):
        """Where the browser gets the photo. ?v= changes with every new photo, so no old copy is shown."""
        if not self.image_version or self.item_id is None:
            return None
        return f"/api/menu/{self.item_id}/image?v={self.image_version}"

    def add_stock(self, quantity):
        self.stock = self._stock + validate_int(quantity, "Quantity", minimum=1)

    def reduce_stock(self, quantity):
        quantity = validate_int(quantity, "Quantity", minimum=1)
        if quantity > self._stock:
            raise OutOfStockError(self.name, self._stock, quantity)
        self.stock = self._stock - quantity

    @classmethod
    def from_row(cls, row):
        """Build a MenuItem from a database row (a dictionary)."""
        return cls(
            name=row["name"],
            category=row["category"],
            price=row["price"],
            stock=row["stock"],
            item_id=row.get("item_id"),
            is_active=bool(row.get("is_active", True)),
            image_version=row.get("image_version", 0),
        )

    def to_dict(self):
        return {
            "item_id": self.item_id,
            "name": self.name,
            "category": self.category,
            "price": self._price,
            "stock": self._stock,
            "is_active": self.is_active,
            "low_stock": self.is_low_stock,
            "image_url": self.image_url,
        }

    def __str__(self):
        return f"{self.name} ({self.category}) - Rs. {self._price:,.2f} [{self._stock} left]"