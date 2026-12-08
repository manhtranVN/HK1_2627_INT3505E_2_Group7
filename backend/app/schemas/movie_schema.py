"""Movie DTO validators, query parsers, and DB<->API serializers."""

from __future__ import annotations

import math
import uuid
from datetime import date

from flask import current_app
from werkzeug.datastructures import MultiDict

from app.errors.exceptions import bad_request, validation_error
from app.models.movie import Movie
from app.schemas.genre_schema import serialize_genre
from app.schemas.validators import is_valid_slug, is_valid_uri, raise_if_errors, to_iso_utc

ALLOWED_SORT_BY = {"createdAt", "releaseYear", "averageRating", "title", "popularity"}
ALLOWED_SORT_ORDER = {"asc", "desc"}
ALLOWED_STATUS = {"published", "hidden"}


def parse_bool_query(raw: str | None, param_name: str, default: bool = False) -> bool:
    if raw is None:
        return default
    lowered = raw.strip().lower()
    if lowered in ("true", "1"):
        return True
    if lowered in ("false", "0"):
        return False
    raise bad_request(f"Tham số '{param_name}' phải là kiểu boolean (true/false).")


def parse_int_query(raw: str | None, param_name: str) -> int | None:
    if raw is None:
        return None
    stripped = raw.strip()
    if not stripped or "_" in stripped:
        raise bad_request(f"Tham số '{param_name}' phải là số nguyên hợp lệ.")
    try:
        return int(stripped)
    except ValueError as exc:
        raise bad_request(f"Tham số '{param_name}' phải là số nguyên hợp lệ.") from exc


def parse_movie_list_query(args: MultiDict) -> dict:
    """Parse and validate GET /movies query parameters per OpenAPI spec."""
    page_raw = parse_int_query(args.get("page"), "page")
    limit_raw = parse_int_query(args.get("limit"), "limit")
    year_raw = parse_int_query(args.get("year"), "year")
    include_hidden = parse_bool_query(args.get("includeHidden"), "includeHidden", default=False)

    page = 1 if page_raw is None else page_raw
    limit = 20 if limit_raw is None else limit_raw
    q = args.get("q")
    genre = args.get("genre")
    sort_by = args.get("sortBy", "createdAt")
    sort_order = args.get("sortOrder", "desc")

    errors: list[dict[str, str]] = []
    if page < 1:
        errors.append({"field": "page", "message": "Tham số page phải lớn hơn hoặc bằng 1."})
    if not (1 <= limit <= 100):
        errors.append({"field": "limit", "message": "Tham số limit phải nằm trong khoảng từ 1 đến 100."})
    if q is not None and (len(q.strip()) < 1 or len(q) > 100):
        errors.append({"field": "q", "message": "Từ khóa tìm kiếm q phải có từ 1 đến 100 ký tự."})
    if genre is not None and (len(genre.strip()) < 1 or len(genre) > 64):
        errors.append({"field": "genre", "message": "Tham số lọc genre phải có từ 1 đến 64 ký tự."})
    if year_raw is not None and not (1900 <= year_raw <= 2100):
        errors.append({"field": "year", "message": "Năm phát hành phải nằm trong khoảng từ 1900 đến 2100."})
    if sort_by not in ALLOWED_SORT_BY:
        errors.append({"field": "sortBy", "message": f"sortBy phải thuộc {sorted(ALLOWED_SORT_BY)}."})
    if sort_order not in ALLOWED_SORT_ORDER:
        errors.append({"field": "sortOrder", "message": "sortOrder phải là 'asc' hoặc 'desc'."})

    raise_if_errors(errors)
    return {
        "page": page,
        "limit": limit,
        "q": q.strip() if q is not None else None,
        "genre": genre.strip() if genre is not None else None,
        "year": year_raw,
        "sort_by": sort_by,
        "sort_order": sort_order,
        "include_hidden": include_hidden,
    }


def _validate_movie_fields(payload: dict, require_all: bool) -> dict:
    errors: list[dict[str, str]] = []
    cleaned: dict = {}

    def check_str(key: str, min_len: int, max_len: int, label: str) -> None:
        if key not in payload:
            if require_all:
                errors.append({"field": key, "message": f"{label} là bắt buộc."})
            return
        val = payload.get(key)
        if not isinstance(val, str) or len(val.strip()) < min_len or len(val.strip()) > max_len:
            errors.append({"field": key, "message": f"{label} phải có từ {min_len} đến {max_len} ký tự."})
        else:
            cleaned[key] = val.strip()

    check_str("title", 1, 200, "Tiêu đề phim")
    check_str("overview", 1, 4000, "Mô tả phim")
    check_str("director", 1, 120, "Đạo diễn")

    if "slug" in payload or require_all:
        slug = payload.get("slug")
        if not isinstance(slug, str) or not (1 <= len(slug) <= 200) or not is_valid_slug(slug):
            errors.append({"field": "slug", "message": "Slug phim phải là kebab-case (a-z, 0-9, '-'), dài 1..200 ký tự."})
        else:
            cleaned["slug"] = slug

    if "releaseYear" in payload or require_all:
        year = payload.get("releaseYear")
        if isinstance(year, bool) or not isinstance(year, int) or not (1900 <= year <= 2100):
            errors.append({"field": "releaseYear", "message": "Năm phát hành phải nằm trong khoảng từ 1900 đến 2100."})
        else:
            cleaned["release_date"] = date(year, 1, 1)

    if "durationMinutes" in payload or require_all:
        dur = payload.get("durationMinutes")
        if isinstance(dur, bool) or not isinstance(dur, int) or not (1 <= dur <= 600):
            errors.append({"field": "durationMinutes", "message": "Thời lượng phim phải từ 1 đến 600 phút."})
        else:
            cleaned["duration_seconds"] = dur * 60

    if "posterUrl" in payload or require_all:
        poster = payload.get("posterUrl")
        if not isinstance(poster, str) or not is_valid_uri(poster):
            errors.append({"field": "posterUrl", "message": "posterUrl phải là URI http/https hợp lệ."})
        else:
            cleaned["poster_url"] = poster.strip()

    if "streamUrl" in payload and payload.get("streamUrl") is not None:
        stream_url = payload.get("streamUrl")
        if not isinstance(stream_url, str) or not is_valid_uri(stream_url):
            errors.append({"field": "streamUrl", "message": "streamUrl phải là URI http/https hợp lệ."})
        else:
            cleaned["video_path"] = stream_url.strip()

    if "cast" in payload or require_all:
        cast = payload.get("cast")
        if (
            not isinstance(cast, list)
            or len(cast) < 1
            or any(not isinstance(actor, str) or not (1 <= len(actor.strip()) <= 120) for actor in cast)
        ):
            errors.append({"field": "cast", "message": "Danh sách diễn viên (cast) phải có ít nhất 1 tên hợp lệ."})
        else:
            cleaned["cast"] = [actor.strip() for actor in cast]

    if "genreIds" in payload or require_all:
        genre_ids = payload.get("genreIds")
        parsed_ids: list[uuid.UUID] = []
        if not isinstance(genre_ids, list) or len(genre_ids) < 1:
            errors.append({"field": "genreIds", "message": "genreIds phải chứa ít nhất 1 UUID thể loại."})
        else:
            seen: set[uuid.UUID] = set()
            valid = True
            for raw_id in genre_ids:
                if not isinstance(raw_id, str):
                    valid = False
                    break
                try:
                    uid = uuid.UUID(raw_id)
                except ValueError:
                    valid = False
                    break
                if uid in seen:
                    errors.append({"field": "genreIds", "message": "genreIds không được chứa UUID trùng lặp."})
                    valid = False
                    break
                seen.add(uid)
                parsed_ids.append(uid)
            if not valid and not any(e["field"] == "genreIds" for e in errors):
                errors.append({"field": "genreIds", "message": "Mỗi phần tử trong genreIds phải là UUID hợp lệ."})
            elif valid:
                cleaned["genre_ids"] = parsed_ids

    if "tmdbId" in payload and payload.get("tmdbId") is not None:
        tmdb_id = payload.get("tmdbId")
        if isinstance(tmdb_id, bool) or not isinstance(tmdb_id, int) or tmdb_id < 1:
            errors.append({"field": "tmdbId", "message": "tmdbId phải là số nguyên dương >= 1."})
        else:
            cleaned["tmdb_id"] = tmdb_id

    if "status" in payload:
        status = payload.get("status")
        if status not in ALLOWED_STATUS:
            errors.append({"field": "status", "message": "status phải là 'published' hoặc 'hidden'."})
        else:
            cleaned["is_published"] = status == "published"
    elif require_all:
        cleaned["is_published"] = True

    raise_if_errors(errors)
    return cleaned


def validate_create_movie_payload(payload: dict) -> dict:
    """Validate CreateMovieRequest."""
    return _validate_movie_fields(payload, require_all=True)


def validate_update_movie_payload(payload: dict) -> dict:
    """Validate UpdateMovieRequest (PATCH requires at least 1 updatable field)."""
    updatable_keys = {
        "title",
        "slug",
        "overview",
        "releaseYear",
        "durationMinutes",
        "posterUrl",
        "streamUrl",
        "director",
        "cast",
        "genreIds",
        "tmdbId",
        "status",
    }
    if not any(k in payload for k in updatable_keys):
        raise validation_error(
            [{"field": "body", "message": "Cập nhật phim yêu cầu ít nhất một trường hợp lệ."}],
            detail="PATCH yêu cầu tối thiểu 1 trường cập nhật hợp lệ.",
        )
    return _validate_movie_fields(payload, require_all=False)


def _resolve_stream_url(video_path: str | None) -> str | None:
    if not video_path:
        return None
    if video_path.startswith(("http://", "https://")):
        return video_path
    base = current_app.config.get("MEDIA_BASE_URL", "http://localhost:5000/media").rstrip("/")
    return f"{base}/{video_path.lstrip('/')}"


def serialize_movie_summary(movie: Movie, avg_rating: float = 0.0, rating_count: int = 0) -> dict:
    """Serialize Movie ORM entity to MovieSummary schema."""
    release_year = movie.release_date.year if movie.release_date else 1900
    duration_minutes = max(1, math.ceil(movie.duration_seconds / 60))
    return {
        "id": str(movie.id),
        "title": movie.title,
        "slug": movie.slug,
        "releaseYear": release_year,
        "durationMinutes": duration_minutes,
        "posterUrl": movie.poster_url or "",
        "genres": [serialize_genre(g) for g in movie.genres],
        "averageRating": round(float(avg_rating or 0.0), 2),
        "ratingCount": int(rating_count or 0),
        "hasVideo": bool(movie.video_path),
        "status": "published" if movie.is_published else "hidden",
    }


def serialize_movie_detail(movie: Movie, avg_rating: float = 0.0, rating_count: int = 0) -> dict:
    """Serialize Movie ORM entity to MovieDetail schema (never exposes internal video_path)."""
    data = serialize_movie_summary(movie, avg_rating=avg_rating, rating_count=rating_count)
    data.update(
        {
            "overview": movie.description,
            "director": movie.director,
            "cast": list(movie.cast or []),
            "createdAt": to_iso_utc(movie.created_at),
            "updatedAt": to_iso_utc(movie.updated_at),
        }
    )
    stream_url = _resolve_stream_url(movie.video_path)
    if stream_url:
        data["streamUrl"] = stream_url
    if movie.tmdb_id is not None:
        data["tmdbId"] = movie.tmdb_id
    return data


def serialize_movie_page(items: list[dict], page: int, limit: int, total_items: int) -> dict:
    """Serialize MoviePageResponse with PageMeta."""
    total_pages = math.ceil(total_items / limit) if total_items > 0 else 0
    return {
        "items": items,
        "meta": {
            "page": page,
            "limit": limit,
            "totalItems": total_items,
            "totalPages": total_pages,
            "hasNext": page < total_pages,
            "hasPrev": page > 1 and total_pages > 0,
        },
    }
