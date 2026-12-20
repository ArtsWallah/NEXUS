"""User lookup delegates persistence."""
from .database import read_user


def get_user(name: str) -> str | None:
    return read_user(name)
