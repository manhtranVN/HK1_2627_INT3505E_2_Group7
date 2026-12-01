"""Movies catalog & admin CRUD blueprint (`/api/v1/movies*`)."""

from __future__ import annotations

from flask import Blueprint, Response, g, jsonify, request

from app.schemas.movie_schema import (
    parse_bool_query,
    parse_movie_list_query,
    validate_create_movie_payload,
    validate_update_movie_payload,
)
from app.schemas.validators import parse_json_object, parse_uuid_v4
from app.security.decorators import admin_required, jwt_optional
from app.services.movie_service import MovieService

movies_bp = Blueprint("movies", __name__, url_prefix="/movies")


@movies_bp.get("")
@jwt_optional
def list_movies():
    query = parse_movie_list_query(request.args)
    result = MovieService.list_movies(query, caller_role=g.current_role)
    return jsonify(result), 200


@movies_bp.post("")
@admin_required
def create_movie():
    payload = parse_json_object()
    fields = validate_create_movie_payload(payload)
    movie = MovieService.create_movie(fields)
    resp = jsonify(movie)
    resp.status_code = 201
    resp.headers["Location"] = f"/api/v1/movies/{movie['id']}"
    return resp


@movies_bp.get("/<movie_id>")
@jwt_optional
def get_movie_by_id(movie_id: str):
    movie_uuid = parse_uuid_v4(movie_id, "movieId")
    include_hidden = parse_bool_query(request.args.get("includeHidden"), "includeHidden", default=False)
    movie = MovieService.get_movie_detail(movie_uuid, caller_role=g.current_role, include_hidden=include_hidden)
    return jsonify(movie), 200


@movies_bp.patch("/<movie_id>")
@admin_required
def update_movie(movie_id: str):
    movie_uuid = parse_uuid_v4(movie_id, "movieId")
    payload = parse_json_object()
    fields = validate_update_movie_payload(payload)
    movie = MovieService.update_movie(movie_uuid, fields)
    return jsonify(movie), 200


@movies_bp.delete("/<movie_id>")
@admin_required
def delete_movie(movie_id: str):
    movie_uuid = parse_uuid_v4(movie_id, "movieId")
    MovieService.delete_movie(movie_uuid)
    return Response(status=204)
