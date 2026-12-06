from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.main import UPLOAD_ENVELOPE, app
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
    from starlette import formparsers

    monkeypatch.setattr(statements, "MAX_BYTES", 1000)
    limit = 1000 + UPLOAD_ENVELOPE
    called = []
    monkeypatch.setattr(statements, "preview", lambda *a, **k: called.append(1))
    # count what the multipart parser (downstream of the middleware) is actually fed
    fed = [0]
    orig_init = formparsers.MultiPartParser.__init__

    def spy_init(self, headers, stream, *a, **k):
        async def counted():
            async for chunk in stream:
                fed[0] += len(chunk)
                yield chunk
        orig_init(self, headers, counted(), *a, **k)

    monkeypatch.setattr(formparsers.MultiPartParser, "__init__", spy_init)
    boundary = "bnd"
    head = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
            f'filename="s.csv"\r\nContent-Type: text/csv\r\n\r\n').encode()
    tail = f"\r\n--{boundary}--\r\n".encode()
    chunk = 1024

    def body():  # a generator: no Content-Length, sent chunked
        yield head
        for _ in range(400):  # ~400 KB, far over the limit
            yield b"x" * chunk
        yield tail

    r = client.post("/api/statements", content=body(),
                    headers={"content-type": f"multipart/form-data; boundary={boundary}"})
    assert (r.status_code, r.json()) == (413, TOO_LARGE)
    assert called == []
    assert fed[0] <= limit  # the downstream app never saw bytes past the limit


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
    assert r.status_code == 201


def test_upload_limit_is_installed_first():
    # outermost user middleware, so nothing reads the body before the count
    assert app.user_middleware[0].cls is UploadLimitMiddleware


def test_oversized_json_body_to_a_normal_endpoint_413_unauthenticated(client):
    r = client.post("/api/auth/login", content=b'{"x":"' + b"a" * (1024 * 1024 + 10) + b'"}',
                    headers={"content-type": "application/json"})
    assert (r.status_code, r.json()) == (413, TOO_LARGE)


def test_oversized_chunked_json_body_413(client):
    r = client.post("/api/auth/login", content=(b"a" * 1024 for _ in range(1100)),
                    headers={"content-type": "application/json"})
    assert (r.status_code, r.json()) == (413, TOO_LARGE)


def test_normal_requests_unaffected_by_default_cap(client, co):  # noqa: F811
    assert client.get("/api/auth/me").status_code == 200
    r = client.post("/api/auth/login", json={"email": "nobody@x.io", "password": "p"})
    assert r.status_code != 413


def test_daraja_callback_with_normal_payload_unaffected(client):
    r = client.post("/api/daraja/sometoken/confirmation", json={"TransID": "X" * 10})
    assert r.status_code != 413


def test_logo_over_its_cap_chunked_413_before_form_parse(client, co, monkeypatch):  # noqa: F811
    from starlette import formparsers

    from app.company import router as company_router_mod

    monkeypatch.setattr(company_router_mod, "MAX_LOGO_BYTES", 1000)
    limit = 1000 + UPLOAD_ENVELOPE
    created = []
    orig_init = formparsers.MultiPartParser.__init__
    fed = [0]

    def spy_init(self, headers, stream, *a, **k):
        created.append(1)

        async def counted():
            async for chunk in stream:
                fed[0] += len(chunk)
                yield chunk
        orig_init(self, headers, counted(), *a, **k)

    monkeypatch.setattr(formparsers.MultiPartParser, "__init__", spy_init)
    boundary = "bnd"
    head = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
            f'filename="l.png"\r\nContent-Type: image/png\r\n\r\n').encode()

    def body():
        yield head
        for _ in range(400):
            yield b"x" * 1024
        yield f"\r\n--{boundary}--\r\n".encode()

    r = client.post("/api/company/logo", content=body(),
                    headers={"content-type": f"multipart/form-data; boundary={boundary}"})
    assert (r.status_code, r.json()) == (413, TOO_LARGE)
    assert fed[0] <= limit


def test_logo_over_its_cap_with_content_length_413_unauthenticated(client, monkeypatch):
    from app.company import router as company_router_mod

    monkeypatch.setattr(company_router_mod, "MAX_LOGO_BYTES", 1000)
    r = client.post("/api/company/logo", files={"file": ("l.png", b"x" * 70000, "image/png")})
    assert (r.status_code, r.json()) == (413, TOO_LARGE)
