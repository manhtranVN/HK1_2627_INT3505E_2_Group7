"""JWT HS256 token issuance and verification helpers."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import jwt

from app.errors.exceptions import token_expired, unauthorized


def issue_access_token(
    user_id: uuid.UUID | str,
    role: str,
    secret_key: str,
    expires_seconds: int = 3600,
) -> str:
    """Create a signed HS256 JWT bearing sub (UUID), role, iat, exp, and jti."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_seconds)).timestamp()),
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, secret_key, algorithm="HS256")


def decode_access_token(token: str, secret_key: str) -> dict:
    """Decode and validate an HS256 JWT, raising RFC 7807 401 errors on failure."""
    try:
        payload = jwt.decode(token, secret_key, algorithms=["HS256"])
    except jwt.ExpiredSignatureError as exc:
        raise token_expired() from exc
    except jwt.InvalidTokenError as exc:
        raise unauthorized("JWT Bearer token không hợp lệ hoặc bị sai chữ ký.") from exc

    sub = payload.get("sub")
    if not sub:
        raise unauthorized("JWT payload thiếu claim 'sub'.")
    try:
        uuid.UUID(str(sub), version=4)
    except ValueError as exc:
        raise unauthorized("JWT claim 'sub' không đúng định dạng UUID.") from exc
    return payload
