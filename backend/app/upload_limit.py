import re
from collections.abc import Callable

from starlette.types import ASGIApp, Message, Receive, Scope, Send

_BODY = b'{"detail":"file_too_large"}'


class UploadLimitMiddleware:
    """Pure ASGI request-body size limit: POST uploads (paths), POST/PUT uploads with their own
    limit (path_limits: an exact path, or a compiled pattern the whole path must match, for
    routes with a path parameter) and a default cap for every other request. Content-Length
    over the limit is refused before anything is read; a body without one (chunked) is counted as it streams, and
    once it passes the limit the app is fed a disconnect, whatever it then answers is
    dropped, and the client gets 413 file_too_large."""

    def __init__(self, app: ASGIApp, paths: set[str], limit: int | Callable[[], int],
                 path_limits: dict[str | re.Pattern[str], int | Callable[[], int]] | None = None,
                 default_limit: int | None = None) -> None:
        self.app = app
        self.paths = paths
        self._limit = limit
        self.path_limits = path_limits or {}
        self.default_limit = default_limit

    @staticmethod
    def _value(v: int | Callable[[], int]) -> int:
        return v() if callable(v) else v

    @property
    def limit(self) -> int:
        return self._value(self._limit)

    def _limit_for(self, scope: Scope) -> int | None:
        """POST uploads and per-path limits first, every other request gets the default."""
        path, method = scope["path"], scope["method"]
        if method == "POST" and path in self.paths:
            return self.limit
        if method in ("POST", "PUT"):
            for key, value in self.path_limits.items():
                if key == path if isinstance(key, str) else key.fullmatch(path):
                    return self._value(value)
        return self.default_limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        limit = self._limit_for(scope) if scope["type"] == "http" else None
        if limit is None:
            await self.app(scope, receive, send)
            return
        try:
            declared = int(dict(scope["headers"]).get(b"content-length") or 0)
        except ValueError:
            declared = 0
        if declared > limit:
            await self._refuse(send)
            return

        seen = 0
        exceeded = False
        started = False

        async def counting_receive() -> Message:
            nonlocal seen, exceeded
            if exceeded:
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    exceeded = True
                    return {"type": "http.disconnect"}
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal started
            if exceeded:
                return
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, counting_receive, guarded_send)
        except Exception:
            if not exceeded:
                raise
        # if the app had already started a response before the cut-off, the client gets
        # that (truncated) response instead; no second response is sent
        if exceeded and not started:
            await self._refuse(send)

    @staticmethod
    async def _refuse(send: Send) -> None:
        await send({"type": "http.response.start", "status": 413, "headers": [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(_BODY)).encode())]})
        await send({"type": "http.response.body", "body": _BODY})
