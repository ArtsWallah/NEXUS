"""Payment service and its local logger."""
from .database import record_payment
from .logging import Logger as BaseLogger


class PaymentLogger(BaseLogger):
    def write(self, message: str) -> str:
        return self.emit(message)

    def emit(self, message: str) -> str:
        return message.strip()


def process(amount: int) -> bool:
    return record_payment(amount)
