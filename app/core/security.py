"""Password hashing and JWT helpers (no third-party auth framework)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError

# A fixed hash used to keep failed-login timing roughly constant for unknown emails.
_DUMMY_HASH = (
    b"$2b$10$WbPFSnEyPxYucEk5faUD6.XUkHv2UcAIlCTpK6EAZ1my/E/K9SMsy"
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    if len(password) < 8:
        raise ValueError("password must be at least 8 characters")
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode()


def verify_password(password: str, password_hash: str | None) -> bool:
    candidate = password.encode("utf-8")
    try:
        return bcrypt.checkpw(candidate, (password_hash or "").encode("utf-8"))
    except (ValueError, TypeError):
        # Burn comparable time for malformed/unknown hashes.
        try:
            bcrypt.checkpw(candidate, _DUMMY_HASH)
        except (ValueError, TypeError):
            pass
        return False


def create_access_token(
    *,
    user_id: str,
    email: str,
    role: str,
    name: str,
) -> tuple[str, int]:
    settings = get_settings()
    now = utcnow()
    expires = now + timedelta(minutes=settings.access_token_expire_minutes)
    payload: dict[str, Any] = {
        "sub": user_id,
        "email": email,
        "role": role,
        "name": name,
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, settings.access_token_expire_minutes * 60


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "sub"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Token has expired") from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError("Invalid authentication token") from exc
    if not payload.get("sub"):
        raise UnauthorizedError("Invalid authentication token")
    return payload
