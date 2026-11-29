"""Personal interaction endpoints (`/api/v1/me/*`) owned by authenticated JWT sub."""

from __future__ import annotations

from flask import Blueprint, Response, g, jsonify, request

from app.schemas.me_schema import (
    parse_me_pagination_query,
    validate_genre_preferences_payload,
    validate_rating_payload,
    validate_watch_progress_payload,
)
from app.schemas.validators import parse_json_object, parse_uuid_v4
from app.security.decorators import jwt_required
from app.services.me_service import MeService

me_bp = Blueprint("me", __name__, url_prefix="/me")


@me_bp.get("/favorites")
@jwt_required
def list_my_favorites():
    page, limit = parse_me_pagination_query(request.args)
    result = MeService.list_favorites(g.current_user_id, page=page, limit=limit)
    return jsonify(result), 200


@me_bp.put("/favorites/<movie_id>")
@jwt_required
def put_my_favorite(movie_id: str):
    movie_uuid = parse_uuid_v4(movie_id, "movieId")
    favorite, created = MeService.put_favorite(g.current_user_id, movie_uuid)
    resp = jsonify(favorite)
    if created:
        resp.status_code = 201
        resp.headers["Location"] = f"/api/v1/me/favorites/{movie_uuid}"
    else:
        resp.status_code = 200
    return resp


@me_bp.delete("/favorites/<movie_id>")
@jwt_required
def delete_my_favorite(movie_id: str):
    movie_uuid = parse_uuid_v4(movie_id, "movieId")
    MeService.delete_favorite(g.current_user_id, movie_uuid)
    return Response(status=204)


@me_bp.put("/ratings/<movie_id>")
@jwt_required
def put_my_rating(movie_id: str):
    movie_uuid = parse_uuid_v4(movie_id, "movieId")
    payload = parse_json_object()
    score = validate_rating_payload(payload)
    rating = MeService.put_rating(g.current_user_id, movie_uuid, score)
    return jsonify(rating), 200


@me_bp.get("/watch-progress")
@jwt_required
def list_my_continue_watching():
    page, limit = parse_me_pagination_query(request.args)
    result = MeService.list_continue_watching(g.current_user_id, page=page, limit=limit)
    return jsonify(result), 200


@me_bp.put("/watch-progress/<movie_id>")
@jwt_required
def put_my_watch_progress(movie_id: str):
    movie_uuid = parse_uuid_v4(movie_id, "movieId")
    payload = parse_json_object()
    fields = validate_watch_progress_payload(payload)
    progress = MeService.put_watch_progress(
        g.current_user_id,
        movie_uuid,
        position_seconds=fields["position_seconds"],
        completed=fields["completed"],
    )
    return jsonify(progress), 200


@me_bp.get("/preferences/genres")
@jwt_required
def get_my_genre_preferences():
    prefs = MeService.get_genre_preferences(g.current_user_id)
    return jsonify(prefs), 200


@me_bp.put("/preferences/genres")
@jwt_required
def put_my_genre_preferences():
    payload = parse_json_object()
    genre_ids = validate_genre_preferences_payload(payload)
    prefs = MeService.put_genre_preferences(g.current_user_id, genre_ids)
    return jsonify(prefs), 200
