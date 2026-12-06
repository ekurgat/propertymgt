from collections.abc import Callable

from starlette.types import ASGIApp, Message, Receive, Scope, Send

_BODY = b'{"detail":"file_too_large"}'


class UploadLimitMiddleware:
    """Pure ASGI size limit for POST uploads. Content-Length over the limit is refused
    before anything is read; a body without one (chunked) is counted as it streams, and
    once it passes the limit the app is fed a disconnect, whatever it then answers is
    dropped, and the client gets 413 file_too_large."""

    def __init__(self, app: ASGIApp, paths: set[str], limit: int | Callable[[], int]) -> None:
        self.app = app
        self.paths = paths
        self._limit = limit

    @property
    def limit(self) -> int:
        return self._limit() if callable(self._limit) else self._limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (scope["type"] != "http" or scope["method"] != "POST"
                or scope["path"] not in self.paths):
            await self.app(scope, receive, send)
            return
        limit = self.limit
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
