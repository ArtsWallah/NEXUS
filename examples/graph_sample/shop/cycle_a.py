"""Controlled dependency and mutual recursion fixture."""


def ping(remaining: int) -> int:
    from .cycle_b import pong
    return pong(remaining - 1) if remaining else 0
