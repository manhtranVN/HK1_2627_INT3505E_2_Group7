"""Genre DTO validator and serializers."""

from __future__ import annotations

from app.models.genre import Genre
from app.schemas.validators import is_valid_slug, raise_if_errors


def validate_create_genre_payload(payload: dict) -> dict:
    """Validate CreateGenreRequest against OpenAPI constraints."""
    errors: list[dict[str, str]] = []

    name = payload.get("name")
    if not isinstance(name, str) or len(name.strip()) < 1 or len(name.strip()) > 64:
        errors.append({"field": "name", "message": "Tên thể loại phải có độ dài từ 1 đến 64 ký tự."})

    slug = payload.get("slug")
    if not isinstance(slug, str) or not (1 <= len(slug) <= 64) or not is_valid_slug(slug):
        errors.append(
            {
                "field": "slug",
                "message": "Slug thể loại phải dùng chữ thường kebab-case (a-z, 0-9, '-'), tối đa 64 ký tự.",
            }
        )

    raise_if_errors(errors)
    return {"name": name.strip(), "slug": slug}


def serialize_genre(genre: Genre) -> dict:
    """Serialize Genre ORM object to Genre schema."""
    return {
        "id": str(genre.id),
        "name": genre.name,
        "slug": genre.slug,
    }


def serialize_genre_list(genres: list[Genre]) -> dict:
    """Serialize GenreListResponse schema."""
    return {
        "items": [serialize_genre(g) for g in genres],
        "total": len(genres),
    }
