"""Flask application factory for MNP - Movie Navigator Promax."""

from __future__ import annotations

from flask import Flask

from app.api import register_blueprints
from app.config import Config, _resolve_cors_origins
from app.errors import register_error_handlers
from app.extensions import cors, db
from app.logging_middleware import register_request_logging
from app.metrics import register_metrics
from app.security.headers import register_security_headers
from app.security.rate_limit import init_rate_limiter


def create_app(config_object: type[Config] | object = Config) -> Flask:
    """Create and configure the Flask Modular Monolith application."""
    app = Flask(__name__)
    app.config.from_object(config_object)
    app.url_map.strict_slashes = False

    app_env = str(app.config.get("APP_ENV", "development")).strip().lower()
    resolved_cors_origins = _resolve_cors_origins(app_env, app.config.get("CORS_ORIGINS", "*"))
    app.config["CORS_ORIGINS"] = resolved_cors_origins

    db.init_app(app)
    init_rate_limiter(app)
    cors.init_app(
        app,
        resources={
            r"/api/*": {
                "origins": resolved_cors_origins,
                "methods": ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
                "allow_headers": [
                    "Authorization",
                    "Content-Type",
                    "X-Trace-Id",
                    "X-Request-Id",
                    "Range",
                    "If-Range",
                ],
                "expose_headers": [
                    "X-Trace-Id",
                    "Location",
                    "Deprecation",
                    "Sunset",
                    "Link",
                    "Retry-After",
                    "X-RateLimit-Limit",
                    "X-RateLimit-Remaining",
                    "X-RateLimit-Reset",
                    "Deprecation",
                    "Sunset",
                    "Link",
                ],
                "supports_credentials": False,
                "max_age": 600,
            }
        },
    )

    # Import all 8 ORM models so SQLAlchemy metadata is populated consistently.
    from app import models as _models  # noqa: F401

    register_request_logging(app)
    register_metrics(app)
    register_security_headers(app)
    register_error_handlers(app)
    register_blueprints(app)
    return app
