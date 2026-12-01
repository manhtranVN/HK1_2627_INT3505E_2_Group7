"""DTO validators and serializers for `/api/v1/me/*` personal interaction endpoints."""

from __future__ import annotations

import math
import uuid
from decimal import Decimal, InvalidOperation

from werkzeug.datastructures import MultiDict

from app.errors.exceptions import bad_request
from app.models.genre import Genre
from app.models.interactions import Favorite, Rating, WatchProgress
from app.models.movie import Movie
from app.schemas.genre_schema import serialize_genre
from app.schemas.movie_schema import parse_int_query, serialize_movie_page, serialize_movie_summary
from app.schemas.validators import raise_if_errors, to_iso_utc

MAX_PREFERENCE_GENRES = 20


def _check_additional_properties(payload: dict, allowed_keys: set[str], errors: list[dict[str, str]]) -> None:
    """Enforce OpenAPI `additionalProperties: false` and block client-supplied identity fields."""
    extra_keys = sorted(set(payload.keys()) - allowed_keys)
    for key in extra_keys:
        if key in ("userId", "user_id"):
            errors.append(
                {
                    "field": key,
                    "message": "Không được gửi userId trong request; danh tính luôn được xác định từ JWT sub.",
                }
            )
        else:
            errors.append({"field": key, "message": f"Trường '{key}' không được hỗ trợ trong request body."})


def parse_me_pagination_query(args: MultiDict) -> tuple[int, int]:
    """Parse and validate `page` and `limit` query parameters for `/me/*` list endpoints."""
    page_raw = parse_int_query(args.get("page"), "page")
    limit_raw = parse_int_query(args.get("limit"), "limit")

    page = 1 if page_raw is None else page_raw
    limit = 20 if limit_raw is None else limit_raw

    if page < 1:
        raise bad_request("Tham số 'page' phải lớn hơn hoặc bằng 1.")
    if not (1 <= limit <= 100):
        raise bad_request("Tham số 'limit' phải nằm trong khoảng từ 1 đến 100.")
    return page, limit


def validate_rating_payload(payload: dict) -> Decimal:
    """Validate RatingRequest (`score` 1.0..5.0 in steps of 0.5, additionalProperties=false)."""
    errors: list[dict[str, str]] = []
    _check_additional_properties(payload, {"score"}, errors)

    score_dec: Decimal | None = None
    if "score" not in payload:
        errors.append({"field": "score", "message": "Điểm đánh giá (score) là bắt buộc."})
    else:
        raw_score = payload.get("score")
        if isinstance(raw_score, bool) or not isinstance(raw_score, (int, float)):
            errors.append({"field": "score", "message": "score phải là số trong khoảng 1.0 đến 5.0 (bước 0.5)."})
        elif isinstance(raw_score, float) and (math.isnan(raw_score) or math.isinf(raw_score)):
            errors.append({"field": "score", "message": "score phải là số hữu hạn hợp lệ."})
        else:
            try:
                parsed = Decimal(str(raw_score))
            except InvalidOperation:
                errors.append({"field": "score", "message": "score không hợp lệ."})
            else:
                doubled = parsed * 2
                if parsed < Decimal("1.0") or parsed > Decimal("5.0") or doubled != int(doubled):
                    errors.append(
                        {
                            "field": "score",
                            "message": "score phải nằm trong khoảng 1.0 đến 5.0 theo bước 0.5.",
                        }
                    )
                else:
                    score_dec = parsed.quantize(Decimal("0.1"))

    raise_if_errors(errors)
    assert score_dec is not None
    return score_dec


def validate_watch_progress_payload(payload: dict) -> dict:
    """Validate WatchProgressRequest (`positionSeconds` >= 0 int, `completed` bool)."""
    errors: list[dict[str, str]] = []
    _check_additional_properties(payload, {"positionSeconds", "completed"}, errors)

    position_seconds: int | None = None
    completed: bool | None = None

    if "positionSeconds" not in payload:
        errors.append({"field": "positionSeconds", "message": "positionSeconds là bắt buộc."})
    else:
        raw_pos = payload.get("positionSeconds")
        if isinstance(raw_pos, bool) or not isinstance(raw_pos, int) or raw_pos < 0:
            errors.append(
                {
                    "field": "positionSeconds",
                    "message": "positionSeconds phải là số nguyên lớn hơn hoặc bằng 0.",
                }
            )
        else:
            position_seconds = raw_pos

    if "completed" not in payload:
        errors.append({"field": "completed", "message": "completed là bắt buộc."})
    else:
        raw_completed = payload.get("completed")
        if not isinstance(raw_completed, bool):
            errors.append({"field": "completed", "message": "completed phải là kiểu boolean (true/false)."})
        else:
            completed = raw_completed

    raise_if_errors(errors)
    assert position_seconds is not None and completed is not None
    return {"position_seconds": position_seconds, "completed": completed}


def validate_genre_preferences_payload(payload: dict) -> list[uuid.UUID]:
    """Validate GenrePreferencesRequest (`genreIds`: unique UUID list, 0..20 items)."""
    errors: list[dict[str, str]] = []
    _check_additional_properties(payload, {"genreIds"}, errors)

    parsed_ids: list[uuid.UUID] = []
    if "genreIds" not in payload:
        errors.append({"field": "genreIds", "message": "genreIds là bắt buộc."})
    else:
        raw_ids = payload.get("genreIds")
        if not isinstance(raw_ids, list):
            errors.append({"field": "genreIds", "message": "genreIds phải là một mảng UUID thể loại."})
        else:
            if len(raw_ids) > MAX_PREFERENCE_GENRES:
                errors.append(
                    {
                        "field": "genreIds",
                        "message": f"genreIds không được vượt quá {MAX_PREFERENCE_GENRES} thể loại.",
                    }
                )
            seen: set[uuid.UUID] = set()
            has_invalid = False
            has_duplicate = False
            for item in raw_ids:
                if not isinstance(item, str):
                    has_invalid = True
                    continue
                try:
                    gid = uuid.UUID(item)
                except ValueError:
                    has_invalid = True
                    continue
                if gid in seen:
                    has_duplicate = True
                else:
                    seen.add(gid)
                    parsed_ids.append(gid)
            if has_invalid:
                errors.append({"field": "genreIds", "message": "Mỗi phần tử trong genreIds phải là UUID hợp lệ."})
            if has_duplicate:
                errors.append({"field": "genreIds", "message": "genreIds không được chứa UUID trùng lặp."})

    raise_if_errors(errors)
    return parsed_ids


def serialize_favorite(
    favorite: Favorite,
    movie: Movie,
    *,
    avg_rating: float = 0.0,
    rating_count: int = 0,
) -> dict:
    """Serialize Favorite entity with embedded MovieSummary."""
    return {
        "movieId": str(favorite.movie_id),
        "movie": serialize_movie_summary(movie, avg_rating=avg_rating, rating_count=rating_count),
        "createdAt": to_iso_utc(favorite.created_at),
    }


def serialize_favorite_page(items: list[dict], *, page: int, limit: int, total_items: int) -> dict:
    """Serialize FavoritePage (`items` + `PageMeta`)."""
    return serialize_movie_page(items, page=page, limit=limit, total_items=total_items)


def serialize_rating(rating: Rating) -> dict:
    """Serialize Rating entity to OpenAPI Rating schema."""
    return {
        "movieId": str(rating.movie_id),
        "score": float(rating.score),
        "updatedAt": to_iso_utc(rating.updated_at),
    }


def serialize_watch_progress(progress: WatchProgress) -> dict:
    """Serialize WatchProgress entity to OpenAPI WatchProgress schema."""
    return {
        "movieId": str(progress.movie_id),
        "positionSeconds": int(progress.position_seconds),
        "completed": bool(progress.completed),
        "updatedAt": to_iso_utc(progress.updated_at),
    }


def serialize_continue_watching_item(
    progress: WatchProgress,
    movie: Movie,
    *,
    avg_rating: float = 0.0,
    rating_count: int = 0,
) -> dict:
    """Serialize WatchProgress with embedded MovieSummary for ContinueWatchingPage."""
    data = serialize_watch_progress(progress)
    data["movie"] = serialize_movie_summary(movie, avg_rating=avg_rating, rating_count=rating_count)
    return data


def serialize_continue_watching_page(items: list[dict], *, page: int, limit: int, total_items: int) -> dict:
    """Serialize ContinueWatchingPage (`items` + `PageMeta`)."""
    return serialize_movie_page(items, page=page, limit=limit, total_items=total_items)


def serialize_genre_preferences(genres: list[Genre]) -> dict:
    """Serialize GenrePreferences sorted deterministically by genre UUID."""
    sorted_genres = sorted(genres, key=lambda g: str(g.id))
    return {
        "genreIds": [str(g.id) for g in sorted_genres],
        "genres": [serialize_genre(g) for g in sorted_genres],
    }
