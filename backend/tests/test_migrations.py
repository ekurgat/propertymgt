"""Migrations must upgrade, fully downgrade and re-upgrade on an empty database.

Runs in a throwaway database so neither the dev DB nor the shared test DB schema is touched.
CREATE DATABASE needs a role with CREATEDB: the test owner role is tried first, then the
optional TEST_ADMIN_DATABASE_URL env var (e.g. a superuser URL); otherwise the test skips.
"""

import os
import secrets

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from alembic import command
from app.config import get_settings
from tests.conftest import BACKEND_DIR


INSUFFICIENT_PRIVILEGE = "42501"


def _create_scratch(name: str):
    """Return (admin_engine, owner_url_for_scratch) or skip if no role can CREATE DATABASE."""
    owner_url = make_url(get_settings().owner_database_url)
    candidates = [owner_url]
    if os.environ.get("TEST_ADMIN_DATABASE_URL"):
        candidates.append(make_url(os.environ["TEST_ADMIN_DATABASE_URL"]))
    last_err = None
    for admin_url in candidates:
        engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
        try:
            with engine.connect() as conn:
                conn.execute(text(f'CREATE DATABASE "{name}" OWNER "{owner_url.username}"'))
            return engine, owner_url.set(database=name)
        except DBAPIError as exc:
            engine.dispose()
            if getattr(exc.orig, "sqlstate", None) != INSUFFICIENT_PRIVILEGE:
                raise  # only a missing CREATEDB privilege may skip the test
            last_err = exc
    pytest.skip(f"no available role can CREATE DATABASE ({type(last_err.orig).__name__}); "
                "grant CREATEDB to the owner role or set TEST_ADMIN_DATABASE_URL")


def test_migrations_round_trip():
    name = f"tenms_migrate_test_{secrets.token_hex(4)}"
    admin, scratch_url = _create_scratch(name)
    try:
        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        cfg.set_main_option(
            "sqlalchemy.url", scratch_url.render_as_string(hide_password=False).replace("%", "%%")
        )
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "base")
        engine = create_engine(scratch_url)
        try:
            with engine.connect() as conn:
                left = conn.execute(
                    text(
                        "select tablename from pg_tables where schemaname = 'public' "
                        "and tablename <> 'alembic_version'"
                    )
                ).scalars().all()
        finally:
            engine.dispose()
        assert left == []
        command.upgrade(cfg, "head")
    finally:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()
