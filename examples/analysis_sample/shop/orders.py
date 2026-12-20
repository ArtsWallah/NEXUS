"""Dispatch order quotes and example discount rules."""
from decimal import Decimal

from .pricing import TaxedCalculator


def discount(level: str, items: int) -> Decimal:
    """Select a discount rate."""
    match level:
        case "gold" if items > 1:
            return Decimal("0.10")
        case "silver":
            return Decimal("0.05")
        case _:
            return Decimal("0")


async def quote_order(prices: list[Decimal]) -> Decimal:
    """Expose an asynchronous quoting interface."""
    calculator = TaxedCalculator()
    return calculator.quote(prices)
