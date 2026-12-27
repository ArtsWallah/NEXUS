"""The second half of the controlled cycle."""


def pong(remaining: int) -> int:
    from .cycle_a import ping
    return ping(remaining - 1) if remaining else 0
