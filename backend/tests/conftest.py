import os
from pathlib import Path

import pytest

from app.config import get_settings

# Point the app at the test database BEFORE app.db is imported.
_s = get_settings()
for _key, _val in {
    "ENV": "test",
    "DATABASE_URL": _s.test_database_url,
    "OWNER_DATABASE_URL": _s.test_owner_database_url,
    "PLATFORM_DATABASE_URL": _s.test_platform_database_url,
    # fixed Fernet key so tests never depend on the developer's key
    "TENMS_SECRET_KEY": "dGVubXMtdGVzdC1rZXktMzItYnl0ZXMtbG9uZyEhISE=",
    "PUBLIC_BASE_URL": "https://tenms.test",
}.items():
    if _val is None:
        raise RuntimeError(f"TEST_* database URLs must be set in backend/.env ({_key})")
    os.environ[_key] = _val
get_settings.cache_clear()

from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from alembic import command
from app.main import app

BACKEND_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def owner_engine():
    url = get_settings().owner_database_url
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def clean_db(owner_engine):
    yield
    with owner_engine.begin() as conn:
        tables = conn.execute(
            text(
                "select quote_ident(tablename) from pg_tables "
                "where schemaname = 'public' and tablename <> 'alembic_version'"
            )
        ).scalars().all()
        if tables:
            conn.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c
