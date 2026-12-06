"""Encryption at rest for secrets stored in the database (spec §12).

Fernet (AES-128-CBC + HMAC-SHA256) with the key from the TENMS_SECRET_KEY setting, which is
held outside the database. Never log plaintexts or the key.

Outside dev/test the key (and JWT_SECRET) is checked at startup (`check_startup_settings`,
called from app.main): a missing, placeholder or malformed key refuses to start. In dev/test it is
checked when first used, with the same message.
"""

from urllib.parse import urlparse

from cryptography.fernet import Fernet, InvalidToken

from app.config import Settings, get_settings

__all__ = ["InvalidToken", "check_startup_settings", "decrypt", "encrypt", "public_url_ok"]

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}
KEY_HELP = ('generate one with: python -c "from cryptography.fernet import Fernet; '
            'print(Fernet.generate_key().decode())"')


def _fernet_for(key: str | None) -> Fernet:
    if not key or key.startswith("CHANGE_ME"):
        raise RuntimeError(f"TENMS_SECRET_KEY is not set; {KEY_HELP}")
    try:
        return Fernet(key.encode())
    except (ValueError, TypeError) as e:
        raise RuntimeError(
            f"TENMS_SECRET_KEY is not a valid Fernet key (32 url-safe base64 bytes); {KEY_HELP}"
        ) from e


def _fernet() -> Fernet:
    return _fernet_for(get_settings().tenms_secret_key)


def encrypt(plain: str) -> str:
    return _fernet().encrypt(plain.encode()).decode()


def decrypt(token: str) -> str:
    """Raises InvalidToken when the value was encrypted with another key (or is corrupt)."""
    return _fernet().decrypt(token.encode()).decode()


def public_url_ok(settings: Settings) -> bool:
    """PUBLIC_BASE_URL can receive Safaricom callbacks: https and not a local host. Dev and
    test accept anything."""
    if settings.env in ("dev", "test"):
        return True
    u = urlparse(settings.public_base_url)
    return u.scheme == "https" and bool(u.hostname) and u.hostname not in LOCAL_HOSTS


MIN_JWT_SECRET = 32


def check_startup_settings(settings: Settings) -> None:
    """Refuse to start outside dev/test with a placeholder or short (< 32 characters)
    JWT_SECRET, an unusable TENMS_SECRET_KEY, a PUBLIC_BASE_URL that is not public https or
    no SMTP email backend."""
    if settings.env in ("dev", "test"):
        return
    jwt = settings.jwt_secret or ""
    if jwt.startswith("CHANGE_ME") or len(jwt) < MIN_JWT_SECRET:
        raise RuntimeError(
            f"JWT_SECRET must be a random string of at least {MIN_JWT_SECRET} characters "
            'outside dev/test; generate one with: python -c "import secrets; '
            'print(secrets.token_urlsafe(48))"')
    _fernet_for(settings.tenms_secret_key)
    if not public_url_ok(settings):
        raise RuntimeError("PUBLIC_BASE_URL must be a public https URL outside dev/test "
                           f"(got {settings.public_base_url!r})")
    if settings.email_backend != "smtp" or not (settings.smtp_host or "").strip():
        raise RuntimeError("EMAIL_BACKEND must be 'smtp' with SMTP_HOST set outside dev/test "
                           "(invitations and password resets are sent by email)")
