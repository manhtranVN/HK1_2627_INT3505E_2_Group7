"""Application configuration loaded cleanly from environment variables."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / ".env")

_DEV_FALLBACK_JWT = "dev-insecure-jwt-secret-change-in-env-32bytes"


def _resolve_jwt_secret(app_env: str) -> str:
    secret = os.getenv("JWT_SECRET_KEY", "").strip()
    if app_env == "production":
        if not secret or secret.startswith("replace-with-") or len(secret.encode("utf-8")) < 32:
            raise RuntimeError("JWT_SECRET_KEY must be set to a strong (>=32-byte) secret in production.")
        return secret
    return secret or _DEV_FALLBACK_JWT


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
    JWT_EXPIRES_SECONDS: int = int(os.getenv("JWT_EXPIRES_SECONDS", "3600"))
    MEDIA_BASE_URL: str = os.getenv("MEDIA_BASE_URL", "http://localhost:5000/media").rstrip("/")
    MEDIA_DIR: str = os.getenv("MEDIA_DIR", str(REPO_ROOT / "static" / "videos"))
    CORS_ORIGINS: str = os.getenv("CORS_ORIGINS", "*")
    OPENAPI_SPEC_PATH: str = str(REPO_ROOT / "openapi" / "openapi.yaml")


class TestingConfig(Config):
    """Isolated in-memory configuration used by pytest."""

    APP_ENV: str = "testing"
    TESTING: bool = True
    SQLALCHEMY_DATABASE_URI: str = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS: dict = {}
    JWT_SECRET_KEY: str = "test-jwt-secret-key-at-least-32-bytes-long"
    JWT_EXPIRES_SECONDS: int = 3600
    MEDIA_BASE_URL: str = "https://cdn.mnp.local/videos"
