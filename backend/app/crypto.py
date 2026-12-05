"""Encryption at rest for secrets stored in the database (spec §12).

Fernet (AES-128-CBC + HMAC-SHA256) with the key from the TENMS_SECRET_KEY setting, which is
held outside the database. Never log plaintexts or the key.
"""

from cryptography.fernet import Fernet

from app.config import get_settings


def _fernet() -> Fernet:
    key = get_settings().tenms_secret_key
    if not key:
        raise RuntimeError("TENMS_SECRET_KEY is not set")
    return Fernet(key.encode())


def encrypt(plain: str) -> str:
    return _fernet().encrypt(plain.encode()).decode()


def decrypt(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()
