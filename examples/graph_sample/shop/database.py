"""An in-memory stand-in for persistence."""


def read_user(name: str) -> str | None:
    return name if name else None


def record_payment(amount: int) -> bool:
    return amount > 0
