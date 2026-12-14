"""Uploaded files (company logos, tenancy agreements), addressed by key.

STORAGE_BACKEND=disk (the default): files under `storage_dir`, as `storage_dir/<key>`.
STORAGE_BACKEND=db: rows of `stored_files` (migration 0026), for hosts without a persistent
disk (serverless).

Either way a write or delete takes effect at once, outside the request's transaction, so
callers keep their on_commit / on_rollback hooks. The database backend uses the platform role:
`stored_files` is not readable by tenms_app, and callers decide who may see a key (they look
up the owning row under RLS first).
"""

from pathlib import Path

from sqlalchemy import text

from app.config import get_settings
from app.db import PlatformSession


def _use_db() -> bool:
    return get_settings().storage_backend == "db"


def _path(key: str) -> Path:
    return Path(get_settings().storage_dir) / key


def write(key: str, data: bytes) -> None:
    """Store `data` under `key`, replacing what was there."""
    if _use_db():
        with PlatformSession() as db:
            db.execute(text(
                "insert into stored_files (key, data) values (:k, :d) "
                "on conflict (key) do update set data = excluded.data, created_at = now()"),
                {"k": key, "d": data})
            db.commit()
        return
    path = _path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def read(key: str) -> bytes | None:
    """The file's bytes, or None when there is no such file."""
    if _use_db():
        with PlatformSession() as db:
            data = db.execute(text("select data from stored_files where key = :k"),
                              {"k": key}).scalar()
        return None if data is None else bytes(data)
    path = _path(key)
    return path.read_bytes() if path.is_file() else None


def exists(key: str) -> bool:
    if _use_db():
        with PlatformSession() as db:
            return db.execute(text("select 1 from stored_files where key = :k"),
                              {"k": key}).scalar() is not None
    return _path(key).is_file()


def delete(key: str) -> None:
    """Remove the file; nothing happens when it is not there."""
    if _use_db():
        with PlatformSession() as db:
            db.execute(text("delete from stored_files where key = :k"), {"k": key})
            db.commit()
        return
    _path(key).unlink(missing_ok=True)
