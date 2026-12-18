"""The cash and card maths for one trading day (pure Python, no database)."""

from utils.exceptions import InvalidInputError
from utils.validation import to_money, validate_amount


def difference_status(difference):
    """'balanced', 'short' (less cash than expected) or 'over' (more cash than expected).

    Money is Decimal, so balanced means exactly zero. No float tolerance is needed."""
    difference = to_money(difference)
    if difference == 0:
        return "balanced"
    return "over" if difference > 0 else "short"


class DayClose:
    """One trading day: what the system says should be in the drawer vs what was counted."""

    closed_days_created = 0                              # class attribute: shared by every object

    def __init__(self, day, orders, cash_sales, card_sales, opening_float=0):
        self.day = day                                   # "2026-12-03"
        self.orders = int(orders)
        self.cash_sales = to_money(cash_sales)
        self.card_sales = to_money(card_sales)
        self.opening_float = validate_amount(opening_float, "opening float")
        self._counted_cash = None                        # private: only count_cash() may set it
        DayClose.closed_days_created += 1

    # ---------- alternative constructor and helper ----------

    @classmethod
    def from_record(cls, record):
        """Rebuild a DayClose from a saved database row (a dictionary)."""
        close = cls(str(record["closing_date"]), record["orders"], record["cash_sales"],
                    record["card_sales"], record["opening_float"])
        close.count_cash(record["counted_cash"])
        return close

    @staticmethod
    def format_money(value):
        """No self and no cls: just a helper that belongs to the idea of money in this class."""
        return f"Rs. {to_money(value):,.2f}"

    # ---------- the maths ----------

    @property
    def total_sales(self):
        return self.cash_sales + self.card_sales

    @property
    def expected_cash(self):
        """Card money never enters the drawer. Cash sales do, on top of the opening float."""
        return self.opening_float + self.cash_sales

    @property
    def counted_cash(self):
        return self._counted_cash

    def count_cash(self, amount):
        self._counted_cash = validate_amount(amount, "counted cash")

    @property
    def difference(self):
        """Counted minus expected. Negative means the drawer is short."""
        if self._counted_cash is None:
            raise InvalidInputError("Count the cash drawer first.")
        return self._counted_cash - self.expected_cash

    @property
    def status(self):
        return difference_status(self.difference)

    # ---------- special (dunder) methods ----------

    def __eq__(self, other):
        if not isinstance(other, DayClose):
            return NotImplemented
        return self.day == other.day                     # one trading day = one DayClose

    def __hash__(self):
        return hash(self.day)                            # needed because we wrote __eq__

    def __lt__(self, other):
        if not isinstance(other, DayClose):
            return NotImplemented
        return self.day < other.day                      # lets sorted() put days in order

    def __repr__(self):
        return (f"DayClose(day={self.day!r}, orders={self.orders}, "
                f"cash_sales={self.cash_sales}, card_sales={self.card_sales})")

    def __str__(self):
        if self._counted_cash is None:
            return f"{self.day}: expected {self.format_money(self.expected_cash)}, not counted yet"
        return (f"{self.day}: expected {self.format_money(self.expected_cash)}, "
                f"counted {self.format_money(self._counted_cash)} ({self.status})")

    def to_dict(self):
        counted = self._counted_cash is not None
        return {
            "day": self.day,
            "orders": self.orders,
            "cash_sales": self.cash_sales,
            "card_sales": self.card_sales,
            "total_sales": self.total_sales,
            "opening_float": self.opening_float,
            "expected_cash": self.expected_cash,
            "counted_cash": self._counted_cash,
            "difference": self.difference if counted else None,
            "status": self.status if counted else None,
        }