"""Genre catalog domain service."""

from __future__ import annotations

from app.errors.exceptions import conflict
from app.extensions import db
from app.repositories.genre_repository import GenreRepository
from app.schemas.genre_schema import serialize_genre, serialize_genre_list
from app.services.recommendation_service import RecommendationService


class GenreService:
    """Business logic for listing and creating movie genres."""

    @staticmethod
    def list_genres() -> dict:
        genres = GenreRepository.list_all()
        return serialize_genre_list(genres)

    @staticmethod
    def create_genre(data: dict) -> dict:
        if GenreRepository.get_by_slug(data["slug"]) is not None:
            raise conflict(
                f"Slug thể loại '{data['slug']}' đã tồn tại.",
                error_code="SLUG_ALREADY_EXISTS",
            )
        if GenreRepository.get_by_name_ci(data["name"]) is not None:
            raise conflict(
                f"Tên thể loại '{data['name']}' đã tồn tại.",
                error_code="CONFLICT",
            )

        genre = GenreRepository.create(name=data["name"], slug=data["slug"])
        db.session.commit()
        RecommendationService.invalidate_cache("genre_created")
        return serialize_genre(genre)
