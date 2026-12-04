import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt

from app.config import get_settings
from app.errors import DomainError

ACCESS_TTL = timedelta(minutes=15)
REFRESH_TTL = timedelta(days=30)
_ALG = "HS256"


@dataclass(frozen=True)
class AccessClaims:
    user_id: int
    company_id: int | None


def create_access_token(user_id: int, company_id: int | None) -> str:
    payload = {
        "sub": str(user_id),
        "cid": company_id,
        "exp": datetime.now(UTC) + ACCESS_TTL,
    }
    return jwt.encode(payload, get_settings().jwt_secret, algorithm=_ALG)


def decode_access_token(token: str) -> AccessClaims:
    try:
        data = jwt.decode(
            token, get_settings().jwt_secret, algorithms=[_ALG], options={"require": ["exp", "sub"]}
        )
        cid = data.get("cid")
        return AccessClaims(user_id=int(data["sub"]), company_id=None if cid is None else int(cid))
    except (jwt.PyJWTError, ValueError, TypeError) as exc:
        raise DomainError(401, "invalid_token") from exc


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def new_opaque_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)
