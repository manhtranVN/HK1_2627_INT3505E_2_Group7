"""Authentication and profile domain service."""

from __future__ import annotations

from flask import current_app

from app.errors.exceptions import conflict, unauthorized
from app.extensions import db
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.auth_schema import serialize_auth_token, serialize_user_profile
from app.security.jwt_utils import issue_access_token
from app.security.passwords import hash_password, verify_password


class AuthService:
    """Business logic for user registration, login, and profile lookup."""

    @staticmethod
    def register(data: dict) -> dict:
        if UserRepository.get_by_email(data["email"]) is not None:
            raise conflict(
                f"Email '{data['email']}' đã được đăng ký trong hệ thống.",
                error_code="EMAIL_ALREADY_EXISTS",
            )

        user = UserRepository.create(
            email=data["email"],
            password_hash=hash_password(data["password"]),
            display_name=data["display_name"],
            role="user",
        )
        db.session.commit()

        expires = current_app.config["JWT_EXPIRES_SECONDS"]
        token = issue_access_token(
            user_id=user.id,
            role=user.role,
            secret_key=current_app.config["JWT_SECRET_KEY"],
            expires_seconds=expires,
        )
        return serialize_auth_token(user, token, expires)

    @staticmethod
    def login(data: dict) -> dict:
        user = UserRepository.get_by_email(data["email"])
        if user is None or user.status != "active" or not verify_password(data["password"], user.password_hash):
            raise unauthorized("Email hoặc mật khẩu không chính xác.")

        expires = current_app.config["JWT_EXPIRES_SECONDS"]
        token = issue_access_token(
            user_id=user.id,
            role=user.role,
            secret_key=current_app.config["JWT_SECRET_KEY"],
            expires_seconds=expires,
        )
        return serialize_auth_token(user, token, expires)

    @staticmethod
    def get_profile(user: User) -> dict:
        return serialize_user_profile(user)
