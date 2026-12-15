"""Preview `/api/v2/movies*` blueprint demonstrating controlled breaking API evolution."""

from __future__ import annotations

from flask import Blueprint, g, jsonify, request

from app.errors.exceptions import validation_error
from app.schemas.movie_schema import parse_bool_query, parse_int_query, parse_movie_list_query
from app.schemas.validators import parse_uuid_v4
from app.security.decorators import jwt_optional
from app.services.movie_service import MovieService

movies_v2_bp = Blueprint("movies_v2", __name__, url_prefix="/movies")


def _to_v2_movie(item: dict) -> dict:
    """Restructure v1 movie DTO into v2 nested rating/playback shape (intentional breaking change)."""
    v2 = dict(item)
    v2["rating"] = {
        "average": v2.pop("averageRating", 0.0),
        "count": v2.pop("ratingCount", 0),
    }
    playback: dict = {
        "hasVideo": bool(v2.pop("hasVideo", False)),
        "rangeSupported": True,
    }
    stream_url = v2.pop("streamUrl", None)
    if stream_url is not None:
        playback["streamUrl"] = stream_url
    v2["playback"] = playback
    return v2


@movies_v2_bp.get("")
@jwt_optional
def list_movies_v2():
    query = parse_movie_list_query(request.args)
    if "cursor" in request.args:
        # shortcut: cursor maps to 1-based offset page; switch to keyset WHERE created_at < ... if catalog > 50k rows
        cursor_val = parse_int_query(request.args.get("cursor"), "cursor")
        if cursor_val is None or cursor_val < 1:
            raise validation_error([{"field": "cursor", "message": "cursor phải là số nguyên dương >= 1."}])
        query["page"] = cursor_val

    v1_page = MovieService.list_movies(query, caller_role=g.current_role)
    meta = v1_page["meta"]
    cur_page = meta["page"]
    next_cursor = str(cur_page + 1) if meta["hasNext"] else None

    return (
        jsonify(
            {
                "apiVersion": "2.0.0",
                "items": [_to_v2_movie(item) for item in v1_page["items"]],
                "pagination": {
                    "cursor": str(cur_page),
                    "limit": meta["limit"],
                    "nextCursor": next_cursor,
                    "hasMore": meta["hasNext"],
                    "totalItems": meta["totalItems"],
                },
            }
        ),
        200,
    )


@movies_v2_bp.get("/<movie_id>")
@jwt_optional
def get_movie_v2(movie_id: str):
    movie_uuid = parse_uuid_v4(movie_id, "movieId")
    include_hidden = parse_bool_query(request.args.get("includeHidden"), "includeHidden", default=False)
    detail = MovieService.get_movie_detail(movie_uuid, caller_role=g.current_role, include_hidden=include_hidden)
    payload = _to_v2_movie(detail)
    payload["apiVersion"] = "2.0.0"
    return jsonify(payload), 200
