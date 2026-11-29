"""User data access repository."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select

from app.extensions import db
from app.models.user import User


class UserRepository:
    """Encapsulates queries and persistence for `users` table."""

    @staticmethod
    def get_by_id(user_id: uuid.UUID) -> User | None:
        return db.session.get(User, user_id)

    @staticmethod
    def get_by_email(email: str) -> User | None:
        normalized = email.strip().lower()
        stmt = select(User).where(func.lower(User.email) == normalized)
        return db.session.scalar(stmt)

    @staticmethod
    def create(*, email: str, password_hash: str, display_name: str, role: str = "user") -> User:
        user = User(
            email=email.strip().lower(),
            password_hash=password_hash,
            display_name=display_name,
            role=role,
            status="active",
        )
        db.session.add(user)
        db.session.flush()
        return user
