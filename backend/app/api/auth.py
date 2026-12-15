"""Authentication & current user profile blueprint (`/api/v1/auth/*`)."""

from __future__ import annotations

from flask import Blueprint, g, jsonify

from app.schemas.auth_schema import validate_login_payload, validate_register_payload
from app.schemas.validators import parse_json_object
from app.security.decorators import jwt_required
from app.security.rate_limit import rate_limit_auth
from app.services.auth_service import AuthService

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@auth_bp.post("/register")
@rate_limit_auth("auth:register")
def register_user():
    payload = parse_json_object()
    data = validate_register_payload(payload)
    result = AuthService.register(data)
    resp = jsonify(result)
    resp.status_code = 201
    resp.headers["Location"] = "/api/v1/auth/me"
    return resp


@auth_bp.post("/login")
@rate_limit_auth("auth:login")
def login_user():
    payload = parse_json_object()
    data = validate_login_payload(payload)
    result = AuthService.login(data)
    return jsonify(result), 200


@auth_bp.get("/me")
@jwt_required
def get_current_user_profile():
    result = AuthService.get_profile(g.current_user)
    return jsonify(result), 200
