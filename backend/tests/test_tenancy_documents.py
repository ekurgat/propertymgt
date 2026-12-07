"""Tenancy agreement: an optional file (PDF, PNG or JPEG) attached to a tenancy."""

import pytest
from sqlalchemy import text

from app import clock
from app.config import get_settings
from app.main import UPLOAD_ENVELOPE
from tests.factories import add_membership, login, make_user
from tests.test_tenants import TODAY, _enrol, _setup

PDF = b"%PDF-1.7\n" + b"x" * 64
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
TOO_LARGE = {"detail": "file_too_large"}


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: TODAY)


@pytest.fixture(autouse=True)
def storage(tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def _put(client, tid, data=PDF, name="Lease 2026.pdf", ctype="application/pdf"):
    return client.put(f"/api/tenancies/{tid}/agreement", files={"file": (name, data, ctype)})


def _files(storage):
    d = storage / "documents"
    return sorted(p for p in d.rglob("*") if p.is_file()) if d.exists() else []


def _audits(owner_engine, co):
    with owner_engine.begin() as c:
        return [r[0] for r in c.execute(text(
            "select action from audit_log where company_id = :c and action like "
            "'tenancy.agreement%' order by id"), {"c": co})]


def _tenancy(client, tenant_id, tid):
    t = client.get(f"/api/tenants/{tenant_id}").json()
    return next(x for x in t["tenancies"] if x["id"] == tid)


def test_upload_download_replace_delete(client, owner_engine, storage):
    co, _, uid = _setup(owner_engine, client)
    out = _enrol(client, uid).json()
    tid, tenant_id = out["tenancy_id"], out["tenant_id"]
    assert _tenancy(client, tenant_id, tid)["agreement"] is None
    assert client.get(f"/api/tenancies/{tid}/agreement").json() == {"detail": "no_agreement"}

    r = _put(client, tid)
    assert r.status_code == 200, r.text
    meta = r.json()
    assert (meta["filename"], meta["content_type"], meta["size"]) == (
        "Lease 2026.pdf", "application/pdf", len(PDF))
    assert meta["uploaded_at"]
    [first] = _files(storage)
    assert first.parent == storage / "documents" / str(co)
    assert first.suffix == ".pdf" and first.stem != "Lease 2026"
    assert first.read_bytes() == PDF
    assert _tenancy(client, tenant_id, tid)["agreement"] == meta

    g = client.get(f"/api/tenancies/{tid}/agreement")
    assert g.status_code == 200
    assert g.content == PDF
    assert g.headers["content-type"] == "application/pdf"
    assert g.headers["content-disposition"].startswith("inline")
    assert "Lease%202026.pdf" in g.headers["content-disposition"]

    # replace with an image: one agreement, the old file removed after commit
    r = _put(client, tid, data=PNG, name="scan.png", ctype="image/png")
    assert r.status_code == 200, r.text
    assert (r.json()["filename"], r.json()["content_type"]) == ("scan.png", "image/png")
    [second] = _files(storage)
    assert second != first and second.suffix == ".png"
    g = client.get(f"/api/tenancies/{tid}/agreement")
    assert (g.content, g.headers["content-type"]) == (PNG, "image/png")
    with owner_engine.begin() as c:
        assert c.execute(text("select count(*) from tenancy_documents")).scalar_one() == 1

    assert client.delete(f"/api/tenancies/{tid}/agreement").status_code == 204
    assert _files(storage) == []
    assert _tenancy(client, tenant_id, tid)["agreement"] is None
    assert client.delete(f"/api/tenancies/{tid}/agreement").json() == {"detail": "no_agreement"}
    assert client.get(f"/api/tenancies/{tid}/agreement").status_code == 404

    assert _audits(owner_engine, co) == ["tenancy.agreement_uploaded",
                                         "tenancy.agreement_replaced",
                                         "tenancy.agreement_removed"]


def test_jpeg_accepted_type_from_content(client, owner_engine, storage):
    _, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    # the browser's declared type does not matter: the magic bytes do
    r = _put(client, tid, data=JPEG, name="photo.jpeg", ctype="application/octet-stream")
    assert r.status_code == 200, r.text
    assert r.json()["content_type"] == "image/jpeg"
    assert _files(storage)[0].suffix == ".jpg"


@pytest.mark.parametrize("data", [b"GIF89a" + b"\x00" * 20, b"not a pdf at all", b""])
def test_wrong_content_is_415_and_nothing_stored(client, owner_engine, storage, data):
    _, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    r = _put(client, tid, data=data, name="fake.pdf")
    assert (r.status_code, r.json()) == (415, {"detail": "unsupported_file_type"})
    assert _files(storage) == []
    with owner_engine.begin() as c:
        assert c.execute(text("select count(*) from tenancy_documents")).scalar_one() == 0


def test_over_10mb_is_413_and_nothing_stored(client, owner_engine, storage):
    from app.tenants import documents

    assert documents.MAX_AGREEMENT_BYTES == 10 * 1024 * 1024
    _, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    # just over the cap: within the middleware's envelope, refused by the route
    r = _put(client, tid, data=PDF + b"x" * (documents.MAX_AGREEMENT_BYTES - len(PDF) + 1))
    assert (r.status_code, r.json()) == (413, TOO_LARGE)
    # far over: refused by the body limit before the route runs
    r = _put(client, tid, data=PDF + b"x" * (documents.MAX_AGREEMENT_BYTES + UPLOAD_ENVELOPE))
    assert (r.status_code, r.json()) == (413, TOO_LARGE)
    assert _files(storage) == []
    # exactly 10 MB is fine
    r = _put(client, tid, data=PDF + b"x" * (documents.MAX_AGREEMENT_BYTES - len(PDF)))
    assert r.status_code == 200, r.text
    assert r.json()["size"] == documents.MAX_AGREEMENT_BYTES


def test_chunked_upload_over_cap_is_413_before_form_parse(client, owner_engine, storage,
                                                          monkeypatch):
    from starlette import formparsers

    from app.tenants import documents

    _, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    monkeypatch.setattr(documents, "MAX_AGREEMENT_BYTES", 1000)
    limit = 1000 + UPLOAD_ENVELOPE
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
            f'filename="a.pdf"\r\nContent-Type: application/pdf\r\n\r\n').encode()

    def body():  # a generator: no Content-Length, sent chunked
        yield head + PDF
        for _ in range(400):
            yield b"x" * 1024
        yield f"\r\n--{boundary}--\r\n".encode()

    r = client.put(f"/api/tenancies/{tid}/agreement", content=body(),
                   headers={"content-type": f"multipart/form-data; boundary={boundary}"})
    assert (r.status_code, r.json()) == (413, TOO_LARGE)
    assert fed[0] <= limit
    assert _files(storage) == []


def test_db_failure_after_write_removes_the_new_file(client, owner_engine, storage,
                                                     monkeypatch):
    from app.tenants import documents

    _, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    assert _put(client, tid).status_code == 200
    [kept] = _files(storage)

    def boom(*a, **k):
        raise RuntimeError("audit down")

    monkeypatch.setattr(documents, "write_audit", boom)
    with pytest.raises(RuntimeError):
        _put(client, tid, data=PNG, name="new.png", ctype="image/png")
    # the new file is gone, the old one (still referenced) kept
    assert _files(storage) == [kept]
    with owner_engine.begin() as c:
        assert c.execute(text("select content_type from tenancy_documents")).scalar_one() == (
            "application/pdf")


def test_other_company_is_404(client, owner_engine, storage):
    _, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    assert _put(client, tid).status_code == 200
    client.cookies.clear()
    _setup(owner_engine, client, name="Beta", email="b@beta.co.ke")
    assert client.get(f"/api/tenancies/{tid}/agreement").json() == {"detail": "not_found"}
    assert _put(client, tid, data=PNG).json() == {"detail": "not_found"}
    assert client.delete(f"/api/tenancies/{tid}/agreement").json() == {"detail": "not_found"}
    assert len(_files(storage)) == 1
    with owner_engine.begin() as c:
        assert c.execute(text("select content_type from tenancy_documents")).scalar_one() == (
            "application/pdf")


def test_staff_allowed_tenant_session_denied(client, owner_engine, storage):
    co, _, uid = _setup(owner_engine, client)
    out = _enrol(client, uid).json()
    tid = out["tenancy_id"]
    with owner_engine.begin() as c:
        add_membership(c, co, make_user(c, "staff@acme.co.ke"), "company_staff")
        tu = make_user(c, "steve@x.com")
        add_membership(c, co, tu, "tenant")
        c.execute(text("update tenants set user_id = :u where id = :t"),
                  {"u": tu, "t": out["tenant_id"]})
    client.cookies.clear()
    login(client, "staff@acme.co.ke")
    assert _put(client, tid).status_code == 200
    client.cookies.clear()
    login(client, "steve@x.com")
    assert client.get(f"/api/tenancies/{tid}/agreement").status_code == 403
    assert _put(client, tid, data=PNG).status_code == 403
    assert client.delete(f"/api/tenancies/{tid}/agreement").status_code == 403
    with owner_engine.begin() as c:
        assert c.execute(text("select content_type from tenancy_documents")).scalar_one() == (
            "application/pdf")


@pytest.mark.parametrize("raw, data, expected", [
    ("Lease.pdf", PDF, "Lease.pdf"),
    ("photo.jpeg", JPEG, "photo.jpeg"),
    ("photo.JPG", JPEG, "photo.JPG"),
    ("scan.png", PDF, "scan.pdf"),
    ("lease.pdf", PNG, "lease.png"),
    ("noext", PDF, "noext.pdf"),
    ("lease v1.2", PDF, "lease v1.2.pdf"),
    ("report\u202egpj.pdf", PNG, "reportgpj.png"),  # bidi override removed, then retyped
    ("\u200flease\u2066.pdf\u2069", PDF, "lease.pdf"),
    (".pdf", PNG, "agreement.png"),
])
def test_stored_name_is_clean_and_matches_the_type(client, owner_engine, storage, raw, data, expected):
    _, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    r = _put(client, tid, data=data, name=raw, ctype="application/octet-stream")
    assert r.status_code == 200, r.text
    assert r.json()["filename"] == expected
