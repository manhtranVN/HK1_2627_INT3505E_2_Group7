"""DTO parsers and serializers for AI recommendation endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from werkzeug.datastructures import MultiDict

from app.errors.exceptions import bad_request, validation_error
from app.models.movie import Movie
from app.schemas.movie_schema import serialize_movie_summary
from app.schemas.validators import to_iso_utc

DEFAULT_RECOMMENDATION_LIMIT = 10
MIN_RECOMMENDATION_LIMIT = 1
MAX_RECOMMENDATION_LIMIT = 50


def parse_recommendation_limit_query(args: MultiDict) -> int:
    """Parse and validate `?limit=` query parameter (1..50, default 10)."""
    raw = args.get("limit")
    if raw is None:
        return DEFAULT_RECOMMENDATION_LIMIT

    try:
        limit = int(raw)
    except ValueError as exc:
        raise bad_request("Tham số 'limit' phải là số nguyên hợp lệ.") from exc

    if not (MIN_RECOMMENDATION_LIMIT <= limit <= MAX_RECOMMENDATION_LIMIT):
        raise validation_error(
            [
                {
                    "field": "limit",
                    "message": (
                        f"Tham số limit phải nằm trong khoảng từ "
                        f"{MIN_RECOMMENDATION_LIMIT} đến {MAX_RECOMMENDATION_LIMIT}."
                    ),
                }
            ]
        )
    return limit


def serialize_recommendation_item(
    movie: Movie,
    *,
    avg_rating: float,
    rating_count: int,
    score: float,
    reason: str,
) -> dict:
    """Serialize a single RecommendationItem matching OpenAPI schema."""
    clamped_score = round(max(0.0, min(1.0, float(score))), 4)
    return {
        "movie": serialize_movie_summary(
            movie,
            avg_rating=avg_rating,
            rating_count=rating_count,
        ),
        "score": clamped_score,
        "reason": reason[:500],
    }


def serialize_recommendation_result(
    *,
    items: list[dict],
    strategy: str,
    model_version: str | None,
) -> dict:
    """Serialize RecommendationResult matching OpenAPI schema."""
    return {
        "items": items,
        "strategy": strategy,
        "modelVersion": model_version,
        "generatedAt": to_iso_utc(datetime.now(timezone.utc)),
    }
