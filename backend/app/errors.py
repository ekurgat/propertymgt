from typing import Any


class DomainError(Exception):
    """Domain failure rendered as HTTP `status` with body {"detail": code, **extra}."""

    def __init__(self, status: int, code: str, **extra: Any) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.extra = extra
