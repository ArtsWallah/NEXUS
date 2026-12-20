"""Notifications have a local log sink."""
from .logging import Logger


def notify(name: str) -> str:
    logger = Logger()
    return logger.emit(f"Receipt for {name}")
