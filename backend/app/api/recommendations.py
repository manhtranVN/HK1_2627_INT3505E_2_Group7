"""AI recommendation endpoints (`/api/v1/me/recommendations` and `/api/v1/movies/<movie_id>/similar`)."""

from __future__ import annotations

from flask import Blueprint, g, jsonify, request

from app.schemas.recommendation_schema import parse_recommendation_limit_query
from app.schemas.validators import parse_uuid_v4
from app.security.decorators import jwt_required
from app.services.recommendation_service import RecommendationService

recommendations_bp = Blueprint("recommendations", __name__)


@recommendations_bp.get("/me/recommendations")
@jwt_required
def get_my_recommendations():
    limit = parse_recommendation_limit_query(request.args)
    result = RecommendationService.get_personal_recommendations(
        g.current_user_id,
        limit=limit,
    )
    return jsonify(result), 200


@recommendations_bp.get("/movies/<movie_id>/similar")
def list_similar_movies(movie_id: str):
    movie_uuid = parse_uuid_v4(movie_id, "movieId")
    limit = parse_recommendation_limit_query(request.args)
    result = RecommendationService.get_similar_movies(movie_uuid, limit=limit)
    return jsonify(result), 200
