"""Uploaded files kept in the database (STORAGE_BACKEND=db) and the cron endpoint that stands
in for the jobs loop on serverless hosts."""

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from app import storage
from app.config import get_settings
from app.jobs import runner
from tests.test_company_properties import PNG
from tests.test_company_properties import _setup as _company
from tests.test_tenancy_documents import PDF, _put
from tests.test_tenants import _enrol, _setup


@pytest.fixture
def db_storage(tmp_path, monkeypatch, owner_engine):
    monkeypatch.setenv("STORAGE_BACKEND", "db")
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def _keys(owner_engine):
    with owner_engine.begin() as c:
        return list(c.execute(text("select key from stored_files order by key")).scalars())


def test_write_read_replace_delete(db_storage, owner_engine):
    assert storage.read("a/b.pdf") is None and not storage.exists("a/b.pdf")
    storage.write("a/b.pdf", b"one")
    assert storage.read("a/b.pdf") == b"one" and storage.exists("a/b.pdf")
    storage.write("a/b.pdf", b"two")
    assert storage.read("a/b.pdf") == b"two"
    assert _keys(owner_engine) == ["a/b.pdf"]
    storage.delete("a/b.pdf")
    storage.delete("a/b.pdf")  # already gone: nothing happens
    assert storage.read("a/b.pdf") is None
    assert not any(db_storage.rglob("*"))  # nothing was written to disk


def test_app_role_cannot_read_stored_files(db_storage, owner_engine):
    storage.write("logos/1.png", PNG)
    engine = create_engine(get_settings().database_url)
    try:
        with engine.connect() as c, pytest.raises(DBAPIError):
            c.execute(text("select key from stored_files"))
    finally:
        engine.dispose()


def test_logo_in_database(client, owner_engine, db_storage):
    co = _company(owner_engine, client)
    assert client.get("/api/company/logo").status_code == 404
    r = client.post("/api/company/logo", files={"file": ("l.png", PNG, "image/png")})
    assert r.status_code == 200, r.text
    assert _keys(owner_engine) == [f"logos/{co}.png"]
    g = client.get("/api/company/logo")
    assert (g.status_code, g.headers["content-type"], g.content) == (200, "image/png", PNG)


def test_agreement_in_database(client, owner_engine, db_storage):
    _, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    assert _put(client, tid).status_code == 200
    [key] = _keys(owner_engine)
    assert key.startswith("documents/") and key.endswith(".pdf")
    g = client.get(f"/api/tenancies/{tid}/agreement")
    assert g.content == PDF
    assert g.headers["content-disposition"] == "inline; filename*=utf-8''Lease%202026.pdf"

    assert _put(client, tid, data=PDF + b"v2").status_code == 200  # the old file goes
    [key2] = _keys(owner_engine)
    assert key2 != key
    assert client.get(f"/api/tenancies/{tid}/agreement").content == PDF + b"v2"

    assert client.delete(f"/api/tenancies/{tid}/agreement").status_code == 204
    assert _keys(owner_engine) == []


@pytest.fixture
def cron_secret(monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "s3cret-for-cron")
    get_settings.cache_clear()
    yield "s3cret-for-cron"
    get_settings.cache_clear()


def test_cron_is_404_without_a_secret(client):
    assert client.get("/api/cron/jobs").status_code == 404


def test_cron_needs_the_bearer_secret(client, cron_secret, monkeypatch):
    ran = []
    monkeypatch.setattr(runner, "JOBS", [runner.Job(lambda today: ran.append(today), 60, 99)])
    assert client.get("/api/cron/jobs").status_code == 401
    wrong = client.get("/api/cron/jobs", headers={"Authorization": "Bearer nope"})
    assert wrong.status_code == 401 and ran == []
    r = client.get("/api/cron/jobs", headers={"Authorization": f"Bearer {cron_secret}"})
    assert r.status_code == 200 and len(r.json()["ran"]) == 1
    assert len(ran) == 1
