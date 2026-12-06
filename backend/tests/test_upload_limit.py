from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.main import app
from app.payments import statements
from app.upload_limit import UploadLimitMiddleware
from tests.test_payments import _upload, co  # noqa: F401  (co: company + logged-in client)

TOO_LARGE = {"detail": "file_too_large"}


def _bare(limit: int, reached: list):
    a = FastAPI()

    @a.post("/up")
    async def up(request: Request):
        await request.body()
        reached.append(1)
        return {"ok": True}

    @a.post("/other")
    async def other():
        return {"ok": True}

    a.add_middleware(UploadLimitMiddleware, paths={"/up"}, limit=limit)
    return TestClient(a)


def test_content_length_over_limit_413(client, co, monkeypatch):  # noqa: F811
    monkeypatch.setattr(statements, "MAX_BYTES", 1000)
    called = []
    monkeypatch.setattr(statements, "preview", lambda *a, **k: called.append(1))
    r = _upload(client, b"x" * (70 * 1024))
    assert (r.status_code, r.json()) == (413, TOO_LARGE)
    assert called == []


def test_chunked_upload_over_limit_413(client, co, monkeypatch):  # noqa: F811
    monkeypatch.setattr(statements, "MAX_BYTES", 1000)
    called = []
    monkeypatch.setattr(statements, "preview", lambda *a, **k: called.append(1))
    boundary = "bnd"
    head = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
            f'filename="s.csv"\r\nContent-Type: text/csv\r\n\r\n').encode()
    tail = f"\r\n--{boundary}--\r\n".encode()

    def body():  # a generator: no Content-Length, sent chunked
        yield head
        for _ in range(80):
            yield b"x" * 1024
        yield tail

    r = client.post("/api/statements", content=body(),
                    headers={"content-type": f"multipart/form-data; boundary={boundary}"})
    assert (r.status_code, r.json()) == (413, TOO_LARGE)
    assert called == []


def test_chunked_body_is_cut_off_and_handler_not_reached():
    reached: list = []
    c = _bare(100, reached)
    r = c.post("/up", content=(b"y" * 50 for _ in range(10)))
    assert (r.status_code, r.json()) == (413, TOO_LARGE)
    assert reached == []  # the handler never finished reading the body
    assert c.post("/up", content=(b"y" * 50 for _ in range(2))).status_code == 200  # == limit
    assert c.post("/other", content=b"z" * 500).status_code == 200  # other paths unchecked
    assert c.get("/up").status_code == 405  # only POST is limited


def test_upload_under_limit_ok(client, co):  # noqa: F811
    r = _upload(client, b"Receipt No.,Completion Time,Paid In\n")
    assert r.status_code in (201, 422)  # reached the endpoint (parsed or rejected by it)
    assert r.json().get("detail") != "file_too_large"


def test_upload_limit_is_installed_first():
    # outermost user middleware, so nothing reads the body before the count
    assert app.user_middleware[0].cls is UploadLimitMiddleware
