"""Simple messages share a formatting helper."""
from .utils import normalize


class Logger:
    def emit(self, message: str) -> str:
        return normalize(message)
