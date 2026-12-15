"""AI recommendation endpoints (`/api/v1/me/recommendations` and `/api/v1/movies/<movie_id>/similar`)."""

from __future__ import annotations

from flask import Blueprint, g, jsonify, request

from app.schemas.recommendation_schema import parse_recommendation_limit_query
from app.schemas.validators import parse_json_object, parse_uuid_v4
from app.security.decorators import jwt_optional, jwt_required
from app.services.ai_story_service import AiStoryService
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


@recommendations_bp.get("/movies/<movie_id>/ai-story")
@jwt_optional
def get_movie_ai_story(movie_id: str):
    movie_uuid = parse_uuid_v4(movie_id, "movieId")
    result = AiStoryService.get_story_analysis(movie_uuid, g.current_role)
    return jsonify(result), 200


@recommendations_bp.post("/movies/<movie_id>/ai-ending")
@jwt_optional
def create_movie_ai_ending(movie_id: str):
    movie_uuid = parse_uuid_v4(movie_id, "movieId")
    payload = parse_json_object()
    tone = payload.get("tone")
    custom_prompt = payload.get("customPrompt")
    variation = payload.get("variation", 1)
    if tone is not None and not isinstance(tone, str):
        tone = str(tone)
    if custom_prompt is not None and not isinstance(custom_prompt, str):
        custom_prompt = str(custom_prompt)
    result = AiStoryService.generate_alternate_ending(
        movie_uuid,
        tone=tone,
        custom_prompt=custom_prompt,
        caller_role=g.current_role,
        variation=variation,
    )
    return jsonify(result), 200
