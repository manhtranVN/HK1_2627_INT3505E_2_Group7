"""Genres catalog blueprint (`/api/v1/genres`)."""

from __future__ import annotations

from flask import Blueprint, jsonify

from app.schemas.genre_schema import validate_create_genre_payload
from app.schemas.validators import parse_json_object
from app.security.decorators import admin_required
from app.services.genre_service import GenreService

genres_bp = Blueprint("genres", __name__, url_prefix="/genres")


@genres_bp.get("")
def list_genres():
    return jsonify(GenreService.list_genres()), 200


@genres_bp.post("")
@admin_required
def create_genre():
    payload = parse_json_object()
    data = validate_create_genre_payload(payload)
    genre = GenreService.create_genre(data)
    resp = jsonify(genre)
    resp.status_code = 201
    resp.headers["Location"] = f"/api/v1/genres?slug={genre['slug']}"
    return resp
