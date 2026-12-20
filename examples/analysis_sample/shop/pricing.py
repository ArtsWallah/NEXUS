"""Order pricing with a few different callable shapes."""
from decimal import Decimal
from functools import wraps

DEFAULT_RATE: Decimal = Decimal("0.08")


def tracked(function):
    """Preserve metadata while delegating to the wrapped function."""
    @wraps(function)
    def wrapper(*args, **kwargs):
        return function(*args, **kwargs)
    return wrapper


class Calculator:
    """Compute subtotals for a list of prices."""
    currency = "USD"

    def __init__(self, rate: Decimal = DEFAULT_RATE):
        self.rate = rate

    @staticmethod
    def valid(price: Decimal) -> bool:
        """Check that a price is nonnegative."""
        return price >= 0

    @classmethod
    def from_rate(cls, rate: str) -> "Calculator":
        """Construct a calculator from a decimal string."""
        return cls(Decimal(rate))

    def subtotal(self, prices: list[Decimal]) -> Decimal:
        """Sum eligible prices and round to cents."""
        def round_value(value: Decimal) -> Decimal:
            return value.quantize(Decimal("0.01"))

        return round_value(sum(price for price in prices if self.valid(price)))


class TaxedCalculator(Calculator):
    """Apply tax to eligible orders."""

    @tracked
    def quote(self, prices: list[Decimal], *, taxable: bool = True) -> Decimal:
        """Return the final charge."""
        total = self.subtotal(prices)
        if taxable and total > 0:
            return total * (1 + self.rate)
        return total
