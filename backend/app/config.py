"""Application configuration loaded cleanly from environment variables."""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / ".env")

_DEV_FALLBACK_JWT = "dev-insecure-jwt-secret-change-in-env-32bytes"


def _parse_env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    normalized = raw.strip().lower()
    if normalized in ("1", "true", "yes", "on"):
        return True
    if normalized in ("0", "false", "no", "off"):
        return False
    raise RuntimeError(f"{name} must be a boolean value ('true' or 'false'), got '{raw}'.")


def _parse_positive_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        parsed = int(raw.strip())
    except ValueError as exc:
        raise RuntimeError(f"{name} must be a positive integer, got '{raw}'.") from exc
    if parsed < 1:
        raise RuntimeError(f"{name} must be >= 1, got {parsed}.")
    return parsed


def _resolve_jwt_secret(app_env: str) -> str:
    secret = os.getenv("JWT_SECRET_KEY", "").strip()
    if app_env == "production":
        if not secret or secret.startswith("replace-with-") or len(secret.encode("utf-8")) < 32:
            raise RuntimeError("JWT_SECRET_KEY must be set to a strong (>=32-byte) secret in production.")
        return secret
    return secret or _DEV_FALLBACK_JWT


def _resolve_cors_origins(
    app_env: str,
    raw_origins: str | list[str] | None = None,
) -> str | list[str]:
    source = os.getenv("CORS_ORIGINS", "*") if raw_origins is None else raw_origins
    if isinstance(source, list):
        items = [str(item).strip().rstrip("/") for item in source if str(item).strip()]
    else:
        cleaned = str(source).strip()
        if cleaned == "*":
            items = ["*"]
        else:
            items = [item.strip().rstrip("/") for item in cleaned.split(",") if item.strip()]

    if app_env == "production":
        if not items or "*" in items:
            raise RuntimeError(
                "CORS_ORIGINS must specify explicit allowed origin(s) (not '*') in production."
            )
        for origin in items:
            parsed = urlparse(origin)
            if (
                parsed.scheme not in ("http", "https")
                or not parsed.netloc
                or not parsed.hostname
                or parsed.path
                or parsed.params
                or parsed.query
                or parsed.fragment
            ):
                raise RuntimeError(f"Invalid CORS origin '{origin}' in production.")
        return items

    if not items or "*" in items:
        return "*"
    return items


class Config:
    """Base configuration shared by development and production."""

    APP_ENV: str = os.getenv("APP_ENV", "development").strip().lower()
    TESTING: bool = False
    API_VERSION: str = "1.0.0"
    SERVICE_NAME: str = "mnp-api"

    SQLALCHEMY_DATABASE_URI: str = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg2://mnp_user:change_me_in_env@localhost:5432/mnp_db",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS: bool = False
    SQLALCHEMY_ENGINE_OPTIONS: dict = {"pool_pre_ping": True}

    JWT_SECRET_KEY: str = _resolve_jwt_secret(APP_ENV)
    JWT_EXPIRES_SECONDS: int = _parse_positive_int("JWT_EXPIRES_SECONDS", 3600)
    MEDIA_BASE_URL: str = os.getenv("MEDIA_BASE_URL", "http://localhost:5000/media").rstrip("/")
    MEDIA_DIR: str = os.getenv("MEDIA_DIR", str(REPO_ROOT / "static" / "videos"))
    CORS_ORIGINS: str | list[str] = _resolve_cors_origins(APP_ENV)
    OPENAPI_SPEC_PATH: str = str(REPO_ROOT / "openapi" / "openapi.yaml")

    RATE_LIMIT_ENABLED: bool = _parse_env_bool("RATE_LIMIT_ENABLED", True)
    RATE_LIMIT_AUTH_MAX_REQUESTS: int = _parse_positive_int("RATE_LIMIT_AUTH_MAX_REQUESTS", 10)
    RATE_LIMIT_AUTH_WINDOW_SECONDS: int = _parse_positive_int("RATE_LIMIT_AUTH_WINDOW_SECONDS", 60)
    TRUST_PROXY_HEADERS: bool = _parse_env_bool("TRUST_PROXY_HEADERS", False)


class TestingConfig(Config):
    """Isolated in-memory configuration used by pytest."""

    APP_ENV: str = "testing"
    TESTING: bool = True
    SQLALCHEMY_DATABASE_URI: str = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS: dict = {}
    JWT_SECRET_KEY: str = "test-jwt-secret-key-at-least-32-bytes-long"
    JWT_EXPIRES_SECONDS: int = 3600
    MEDIA_BASE_URL: str = "http://localhost:5000/media"
    CORS_ORIGINS: str | list[str] = "*"
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_AUTH_MAX_REQUESTS: int = 10
    RATE_LIMIT_AUTH_WINDOW_SECONDS: int = 60
    TRUST_PROXY_HEADERS: bool = False
