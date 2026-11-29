"""Health check blueprint (`GET /api/v1/health`)."""

from __future__ import annotations

from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify
from sqlalchemy import text

from app.errors.exceptions import internal_server_error
from app.extensions import db

health_bp = Blueprint("health", __name__)


@health_bp.get("/health")
def get_health_status():
    """Verify API service liveness and real PostgreSQL/database connectivity."""
    try:
        db.session.execute(text("SELECT 1"))
    except Exception as exc:
        current_app.logger.exception("Database health check failed", exc_info=exc)
        raise internal_server_error("Không thể kết nối tới cơ sở dữ liệu.") from exc

    return (
        jsonify(
            {
                "status": "ok",
                "service": current_app.config["SERVICE_NAME"],
                "version": current_app.config["API_VERSION"],
                "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "database": "ok",
            }
        ),
        200,
    )
