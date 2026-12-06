from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    # Safe by default: anything but an explicit ENV=dev/test runs the production startup
    # checks (app.crypto.check_startup_settings). Local backend/.env sets ENV=dev.
    env: Literal["dev", "test", "prod"] = "prod"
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
    # Fernet key (urlsafe base64, 32 bytes) for secrets stored in the database (Daraja
    # credentials). Kept outside the database; generate with
    # `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
    tenms_secret_key: str | None = None
    # Public https base URL Safaricom calls back (M-Pesa confirmation/validation URLs).
    public_base_url: str = "http://localhost:8000"

    # Hourly background jobs (late rent penalties); never started when ENV=test.
    jobs_enabled: bool = True

    # Test database URLs (used by tests/conftest.py only)
    test_database_url: str | None = None
    test_owner_database_url: str | None = None
    test_platform_database_url: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
