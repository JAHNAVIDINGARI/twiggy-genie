"""Money is stored as whole paise and shown as rupees."""

from decimal import Decimal, InvalidOperation

from app.errors import DomainError


def rupees(minor: int) -> int | float:
    return minor // 100 if minor % 100 == 0 else minor / 100


def to_minor(value: int | float | str | Decimal) -> int:
    try:
        minor = Decimal(str(value)) * 100
        if not 0 < minor <= 100_000_000 or minor != minor.to_integral_value():
            raise InvalidOperation
    except InvalidOperation:
        raise DomainError("INVALID_AMOUNT", "Enter a positive amount in rupees.") from None
    return int(minor)
