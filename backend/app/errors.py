class DomainError(Exception):
    """Domain failure rendered as HTTP `status` with body {"detail": code}."""

    def __init__(self, status: int, code: str) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
