from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from utils.exceptions import InvalidInputError

CATEGORIES = ("Coffee", "Tea", "Cold Drinks", "Food", "Dessert")
PAYMENT_METHODS = ("cash", "card")


def validate_text(value, field, min_length=1, max_length=60):
    """Return the text without extra spaces, or raise InvalidInputError."""
    text = str(value).strip()
    if len(text) < min_length:
        raise InvalidInputError(f"{field} cannot be empty.")
    if len(text) > max_length:
        raise InvalidInputError(f"{field} must be at most {max_length} characters.")
    return text


def validate_int(value, field, minimum=0, maximum=10_000):
    """Return a whole number between minimum and maximum."""
    try:
        number = int(str(value).strip())
    except ValueError as error:
        raise InvalidInputError(f"{field} must be a whole number.") from error
    if not minimum <= number <= maximum:
        raise InvalidInputError(f"{field} must be between {minimum} and {maximum}.")
    return number


CENT = Decimal("0.01")


def to_money(value):
    """Any number -> a Decimal with exactly 2 decimals, rounded half up (12.345 -> 12.35)."""
    if isinstance(value, float):
        value = repr(value)          # 2.675 as a float is really 2.67499..., repr gives "2.675"
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def validate_amount(value, field, minimum=0, maximum=1_000_000):
    """Return a money amount as a Decimal with 2 decimals. '1,250.5' is allowed."""
    try:
        number = Decimal(str(value).strip().replace(",", ""))
    except InvalidOperation as error:
        raise InvalidInputError(f"{field} must be a number.") from error
    if not number.is_finite():
        raise InvalidInputError(f"{field} must be a real number.")
    if not Decimal(str(minimum)) <= number <= Decimal(str(maximum)):
        raise InvalidInputError(
            f"{field} must be between {minimum:,.2f} and {maximum:,.2f}."
        )
    return to_money(number)


def validate_choice(value, field, choices):
    """Match the value to one of the choices, ignoring upper/lower case."""
    text = str(value).strip().lower()
    for choice in choices:
        if choice.lower() == text:
            return choice
    raise InvalidInputError(f"{field} must be one of: {', '.join(choices)}.")


def ask(prompt, validator, *args, **kwargs):
    """Keep asking in the console until the validator accepts the input."""
    while True:
        raw = input(prompt)
        try:
            return validator(raw, *args, **kwargs)
        except InvalidInputError as error:
            print(f"  ! {error}")