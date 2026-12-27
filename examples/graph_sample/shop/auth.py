"""Authentication uses the user service."""
from .users import get_user


def authenticate(name: str) -> bool:
    return get_user(name) is not None
