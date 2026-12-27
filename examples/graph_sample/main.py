"""Assemble one example checkout request."""
from shop.checkout import checkout


def run() -> bool:
    return checkout("example-user", 25)
