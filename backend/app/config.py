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
    # Where uploaded files (logos, tenancy agreements) are kept: on disk under storage_dir, or
    # in the database (table stored_files) for hosts without a persistent disk (app.storage).
    storage_backend: Literal["disk", "db"] = "disk"
    # Fernet key (urlsafe base64, 32 bytes) for secrets stored in the database (Daraja
    # credentials). Kept outside the database; generate with
    # `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
    tenms_secret_key: str | None = None
    # Public https base URL Safaricom calls back (M-Pesa confirmation/validation URLs).
    public_base_url: str = "http://localhost:8000"

    # The platform owner: the issuer on the invoices TenMS sends to companies
    # (app/platform/invoice_pdf.py). Details = optional lines under the name (address,
    # phone, email, PIN); payment instructions = optional lines under the payment terms.
    platform_owner_name: str = "Double KG Technologies LTD"
    platform_owner_details: str | None = None
    platform_payment_instructions: str | None = None

    # Hourly background jobs (late rent penalties); never started when ENV=test.
    jobs_enabled: bool = True
    # Serverless hosts cannot keep the jobs loop alive: set JOBS_ENABLED=false there and have
    # the host's scheduler call GET /api/cron/jobs with "Authorization: Bearer <CRON_SECRET>".
    # The endpoint answers 404 while this is unset.
    cron_secret: str | None = None

    # Seeded demo accounts offered on the login page (a modal that fills the sign-in form).
    # Served to the browser, passwords included, only when ENV=dev (app.auth.demo); ignored
    # everywhere else. Never point these at real accounts.
    demo_platform_admin_email: str | None = None
    demo_platform_admin_password: str | None = None
    demo_admin_email: str | None = None
    demo_admin_password: str | None = None
    demo_staff_email: str | None = None
    demo_staff_password: str | None = None
    demo_tenant_email: str | None = None
    demo_tenant_password: str | None = None

    # Test database URLs (used by tests/conftest.py only)
    test_database_url: str | None = None
    test_owner_database_url: str | None = None
    test_platform_database_url: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
