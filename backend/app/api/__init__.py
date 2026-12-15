"""Central API blueprint registration under `/api/v1`."""

from __future__ import annotations

from flask import Blueprint, Flask

from app.api.auth import auth_bp
from app.api.docs import docs_bp
from app.api.genres import genres_bp
from app.api.health import health_bp
from app.api.me import me_bp
from app.api.media import media_bp
from app.api.movies import movies_bp
from app.api.movies_v2 import movies_v2_bp
from app.api.recommendations import recommendations_bp


def register_blueprints(app: Flask) -> None:
    """Register `/api/v1` and `/api/v2` blueprints, media streaming, and Swagger UI."""
    app.register_blueprint(docs_bp)
    app.register_blueprint(media_bp)

    api_v1 = Blueprint("api_v1", __name__, url_prefix="/api/v1")
    api_v1.register_blueprint(health_bp)
    api_v1.register_blueprint(auth_bp)
    api_v1.register_blueprint(genres_bp)
    api_v1.register_blueprint(movies_bp)
    api_v1.register_blueprint(me_bp)
    api_v1.register_blueprint(recommendations_bp)

    api_v2 = Blueprint("api_v2", __name__, url_prefix="/api/v2")
    api_v2.register_blueprint(movies_v2_bp)

    app.register_blueprint(api_v1)
    app.register_blueprint(api_v2)
