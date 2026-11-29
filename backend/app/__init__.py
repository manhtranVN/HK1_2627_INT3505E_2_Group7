"""Flask application factory for MNP - Movie Navigator Promax."""

from __future__ import annotations

from flask import Flask

from app.api import register_blueprints
from app.config import Config
from app.errors import register_error_handlers
from app.extensions import cors, db


def create_app(config_object: type[Config] | object = Config) -> Flask:
    """Create and configure the Flask Modular Monolith application."""
    app = Flask(__name__)
    app.config.from_object(config_object)
    app.url_map.strict_slashes = False

    db.init_app(app)
    cors.init_app(app, resources={r"/api/*": {"origins": app.config.get("CORS_ORIGINS", "*")}})

    # Import all 8 ORM models so SQLAlchemy metadata is populated consistently.
    from app import models as _models  # noqa: F401

    register_error_handlers(app)
    register_blueprints(app)
    return app
