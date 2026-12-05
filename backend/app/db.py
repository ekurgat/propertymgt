from collections.abc import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

_settings = get_settings()

# hide_parameters: SQL errors and logs never carry bound values (payer names, phones, secrets)
app_engine = create_engine(_settings.database_url, pool_pre_ping=True, hide_parameters=True)
platform_engine = create_engine(
    _settings.platform_database_url, pool_pre_ping=True, hide_parameters=True
)

AppSession = sessionmaker(app_engine, expire_on_commit=False)
PlatformSession = sessionmaker(platform_engine, expire_on_commit=False)


def app_session() -> Iterator[Session]:
    """One transaction per request: commit on success, rollback on error."""
    with AppSession() as db:
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise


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
