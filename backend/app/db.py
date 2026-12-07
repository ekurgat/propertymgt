import logging
from collections.abc import Callable, Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

log = logging.getLogger(__name__)
_settings = get_settings()

# hide_parameters: SQL errors and logs never carry bound values (payer names, phones, secrets)
app_engine = create_engine(_settings.database_url, pool_pre_ping=True, hide_parameters=True)
platform_engine = create_engine(
    _settings.platform_database_url, pool_pre_ping=True, hide_parameters=True
)

AppSession = sessionmaker(app_engine, expire_on_commit=False)
PlatformSession = sessionmaker(platform_engine, expire_on_commit=False)


_ON_COMMIT = "tenms_on_commit"
_ON_ROLLBACK = "tenms_on_rollback"


def on_commit(db: Session, fn: Callable[[], None]) -> None:
    """Run `fn` once the request transaction has committed (e.g. delete a replaced file)."""
    db.info.setdefault(_ON_COMMIT, []).append(fn)


def on_rollback(db: Session, fn: Callable[[], None]) -> None:
    """Run `fn` if the request transaction is rolled back (e.g. delete a just-written file)."""
    db.info.setdefault(_ON_ROLLBACK, []).append(fn)


def _run_hooks(db: Session, key: str) -> None:
    for fn in db.info.pop(key, []):
        try:
            fn()
        except Exception:
            log.exception("%s hook failed", key)


def app_session() -> Iterator[Session]:
    """One transaction per request: commit on success, rollback on error (then the request's
    on_commit / on_rollback hooks)."""
    with AppSession() as db:
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            db.info.pop(_ON_COMMIT, None)
            _run_hooks(db, _ON_ROLLBACK)
            raise
        db.info.pop(_ON_ROLLBACK, None)
        _run_hooks(db, _ON_COMMIT)


def platform_session() -> Iterator[Session]:
    """One transaction per request over the BYPASSRLS platform role."""
    with PlatformSession() as db:
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise


def set_context(
    db: Session, *, company_id: int | None, user_id: int | None, tenant_id: int | None = None
) -> None:
    """Set transaction-local RLS context ('' when None).

    tenant_id is set only for portal (tenant) requests; it restricts tenant-owned rows to that
    tenant. Staff requests leave it empty and see the whole company.
    """
    db.execute(
        text(
            "select set_config('app.company_id', :c, true), set_config('app.user_id', :u, true), "
            "set_config('app.tenant_id', :t, true)"
        ),
        {
            "c": "" if company_id is None else str(company_id),
            "u": "" if user_id is None else str(user_id),
            "t": "" if tenant_id is None else str(tenant_id),
        },
    )
