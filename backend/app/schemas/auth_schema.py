"""Auth DTO request validators and UserProfile / AuthTokenResponse serializers."""

from __future__ import annotations

from app.models.user import User
from app.schemas.validators import is_valid_email, raise_if_errors, to_iso_utc


def validate_register_payload(payload: dict) -> dict:
    """Validate RegisterRequest against OpenAPI constraints."""
    errors: list[dict[str, str]] = []

    raw_email = payload.get("email")
    if not isinstance(raw_email, str) or not raw_email.strip():
        errors.append({"field": "email", "message": "Email là bắt buộc."})
    elif not is_valid_email(raw_email.strip()):
        errors.append({"field": "email", "message": "Email không đúng định dạng."})

    raw_password = payload.get("password")
    if not isinstance(raw_password, str):
        errors.append({"field": "password", "message": "Mật khẩu là bắt buộc."})
    else:
        byte_len = len(raw_password.encode("utf-8"))
        if len(raw_password) < 8 or byte_len > 72:
            errors.append(
                {
                    "field": "password",
                    "message": "Mật khẩu phải có từ 8 ký tự trở lên và tối đa 72 byte.",
                }
            )

    raw_name = payload.get("displayName")
    if not isinstance(raw_name, str) or len(raw_name.strip()) < 2 or len(raw_name.strip()) > 80:
        errors.append(
            {
                "field": "displayName",
                "message": "Tên hiển thị phải từ 2 đến 80 ký tự.",
            }
        )

    raise_if_errors(errors)
    return {
        "email": raw_email.strip().lower(),
        "password": raw_password,
        "display_name": raw_name.strip(),
    }


def validate_login_payload(payload: dict) -> dict:
    """Validate LoginRequest against OpenAPI constraints."""
    errors: list[dict[str, str]] = []

    raw_email = payload.get("email")
    if not isinstance(raw_email, str) or not raw_email.strip():
        errors.append({"field": "email", "message": "Email là bắt buộc."})
    elif not is_valid_email(raw_email.strip()):
        errors.append({"field": "email", "message": "Email không đúng định dạng."})

    raw_password = payload.get("password")
    if not isinstance(raw_password, str) or len(raw_password) < 1 or len(raw_password.encode("utf-8")) > 72:
        errors.append({"field": "password", "message": "Mật khẩu không hợp lệ (1..72 byte)."})

    raise_if_errors(errors)
    return {
        "email": raw_email.strip().lower(),
        "password": raw_password,
    }


def serialize_user_profile(user: User) -> dict:
    """Serialize User ORM entity to public UserProfile (never exposes password_hash)."""
    return {
        "id": str(user.id),
        "email": user.email,
        "displayName": user.display_name,
        "role": user.role,
        "createdAt": to_iso_utc(user.created_at),
    }


def serialize_auth_token(user: User, access_token: str, expires_in: int) -> dict:
    """Serialize AuthTokenResponse schema."""
    return {
        "accessToken": access_token,
        "tokenType": "Bearer",
        "expiresIn": expires_in,
        "user": serialize_user_profile(user),
    }
