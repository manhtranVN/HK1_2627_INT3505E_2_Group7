"""Bcrypt password hashing and verification helpers."""

from __future__ import annotations

import bcrypt


def hash_password(plain_password: str) -> str:
    """Hash a UTF-8 plaintext password (<= 72 bytes) using bcrypt."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify plaintext password against stored bcrypt hash safely."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False
