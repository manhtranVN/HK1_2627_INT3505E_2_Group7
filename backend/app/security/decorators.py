"""Authentication & RBAC route decorators."""

from __future__ import annotations

import uuid
from functools import wraps

from flask import current_app, g, request

from app.errors.exceptions import forbidden, unauthorized
from app.extensions import db
from app.models.user import User
from app.security.jwt_utils import decode_access_token


def _extract_bearer_token() -> str | None:
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        return None
    parts = auth_header.strip().split()
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1]:
        raise unauthorized("Header Authorization phải có dạng 'Bearer <token>'.")
    return parts[1]


def _load_authenticated_user(token: str) -> User:
    payload = decode_access_token(token, current_app.config["JWT_SECRET_KEY"])
    user_uuid = uuid.UUID(str(payload["sub"]))
    user = db.session.get(User, user_uuid)
    if user is None or user.status != "active":
        raise unauthorized("Tài khoản gắn với JWT không tồn tại hoặc đã bị vô hiệu hóa.")
    g.current_user = user
    g.current_user_id = user.id
    g.current_role = user.role
    return user


def jwt_required(fn):
    """Require a valid active JWT Bearer token (returns 401 otherwise)."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        token = _extract_bearer_token()
        if not token:
            raise unauthorized()
        _load_authenticated_user(token)
        return fn(*args, **kwargs)

    return wrapper


def jwt_optional(fn):
    """Authenticate caller if Bearer token is sent; otherwise treat as Guest."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        g.current_user = None
        g.current_user_id = None
        g.current_role = None
        token = _extract_bearer_token()
        if token:
            _load_authenticated_user(token)
        return fn(*args, **kwargs)

    return wrapper


def admin_required(fn):
    """Require authenticated JWT with role='admin' (401 unauthenticated, 403 non-admin)."""

    @wraps(fn)
    @jwt_required
    def wrapper(*args, **kwargs):
        if g.current_role != "admin":
            raise forbidden()
        return fn(*args, **kwargs)

    return wrapper
