from collections.abc import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

_settings = get_settings()

app_engine = create_engine(_settings.database_url, pool_pre_ping=True)
platform_engine = create_engine(_settings.platform_database_url, pool_pre_ping=True)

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


def set_context(db: Session, *, company_id: int | None, user_id: int | None) -> None:
    """Set transaction-local RLS context ('' when None)."""
    db.execute(
        text("select set_config('app.company_id', :c, true), set_config('app.user_id', :u, true)"),
        {
            "c": "" if company_id is None else str(company_id),
            "u": "" if user_id is None else str(user_id),
        },
    )
