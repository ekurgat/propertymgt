from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    database_url: str  # tenms_app (NOBYPASSRLS)
    owner_database_url: str  # tenms_owner (migrations)
    platform_database_url: str  # tenms_platform (BYPASSRLS)
    jwt_secret: str
    frontend_base_url: str = "http://localhost:5173"
    email_backend: Literal["console", "smtp"] = "console"
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None
    storage_dir: Path = BACKEND_DIR / "storage"

    # Test database URLs (used by tests/conftest.py only)
    test_database_url: str | None = None
    test_owner_database_url: str | None = None
    test_platform_database_url: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
