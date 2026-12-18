class CafeError(Exception):
    """Base class for all errors in the café system."""


class InvalidInputError(CafeError):
    """Raised when a value given by the user is not valid."""


class ItemNotFoundError(CafeError):
    """Raised when a menu item or an order does not exist."""


class OutOfStockError(CafeError):
    """Raised when there is not enough stock for an item."""

    def __init__(self, item_name, available, requested):
        self.item_name = item_name
        self.available = available
        self.requested = requested
        super().__init__(
            f"Only {available} of '{item_name}' left, but {requested} requested."
        )


class EmptyOrderError(CafeError):
    """Raised when someone tries to save an order with no items."""


class PaymentError(CafeError):
    """Raised when the payment is less than the bill total."""

    def __init__(self, total, paid):
        self.total = total
        self.paid = paid
        super().__init__(
            f"Payment of Rs. {paid:,.2f} is not enough. Bill total is Rs. {total:,.2f}."
        )


class DatabaseError(CafeError):
    """Raised when the database cannot be reached or a query fails."""
    
class DataFileError(CafeError):
    """Raised when a receipt, export or other data file cannot be read or written."""
    


class AuthenticationError(CafeError):
    """Raised when a login fails or nobody is logged in."""


class PermissionDeniedError(CafeError):
    """Raised when a logged-in user is not allowed to do something."""
    
class AlreadyClosedError(CafeError):
    """Raised when someone tries to close a day that was already closed."""