from contextlib import contextmanager

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db as db_mod
from app.auth.deps import DbDep
from app.platform.router import PlatformDb


class _BoomSession:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def commit(self):
        raise RuntimeError("commit failed")

    def rollback(self):
        pass


def _app() -> FastAPI:
    app = FastAPI()

    @app.get("/app")
    def a(db: DbDep) -> dict:
        return {"ok": True}

    @app.get("/plat")
    def p(db: PlatformDb) -> dict:
        return {"ok": True}

    return app


def test_commit_failure_is_not_reported_as_success(monkeypatch):
    # With request-scoped yield deps the commit runs after the 2xx is sent.
    monkeypatch.setattr(db_mod, "AppSession", lambda: _BoomSession())
    monkeypatch.setattr(db_mod, "PlatformSession", lambda: _BoomSession())
    with TestClient(_app(), raise_server_exceptions=False) as c:
        assert c.get("/app").status_code == 500
        assert c.get("/plat").status_code == 500
