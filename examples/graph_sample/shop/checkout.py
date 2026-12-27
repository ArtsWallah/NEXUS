"""Checkout coordinates authentication, payment and notifications."""
from . import payment
from .auth import authenticate
from .notifications import notify


def checkout(name: str, amount: int) -> bool:
    if authenticate(name) and payment.process(amount):
        notify(name)
        return True
    return False
