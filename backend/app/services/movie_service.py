"""Movie catalog & admin CRUD domain service."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from app.errors.exceptions import conflict, not_found, validation_error
from app.extensions import db
from app.models.genre import Genre
from app.repositories.genre_repository import GenreRepository
from app.repositories.movie_repository import MovieRepository
from app.schemas.movie_schema import (
    serialize_movie_detail,
    serialize_movie_page,
    serialize_movie_summary,
)
from app.services.recommendation_service import RecommendationService


def _resolve_genres(genre_ids: list[uuid.UUID]) -> list[Genre]:
    genres = GenreRepository.get_by_ids(genre_ids)
    found_ids = {g.id for g in genres}
    missing = [str(gid) for gid in genre_ids if gid not in found_ids]
    if missing:
        raise validation_error(
            [{"field": "genreIds", "message": f"Không tìm thấy thể loại với UUID: {', '.join(missing)}."}]
        )
    return genres


class MovieService:
    """Business rules for movie listing, detail masking, creation, partial update, and soft delete."""

    @staticmethod
    def list_movies(query: dict, caller_role: str | None) -> dict:
        allow_hidden = caller_role == "admin" and query["include_hidden"]
        rows, total_items = MovieRepository.list_paginated(
            page=query["page"],
            limit=query["limit"],
            q=query["q"],
            genre=query["genre"],
            year=query["year"],
            sort_by=query["sort_by"],
            sort_order=query["sort_order"],
            include_hidden=allow_hidden,
        )
        items = [serialize_movie_summary(m, avg_rating=avg, rating_count=cnt) for m, avg, cnt in rows]
        return serialize_movie_page(items, page=query["page"], limit=query["limit"], total_items=total_items)

    @staticmethod
    def get_movie_detail(movie_id: uuid.UUID, caller_role: str | None, include_hidden: bool) -> dict:
        movie = MovieRepository.get_by_id(movie_id)
        if movie is None:
            raise not_found(f"Không tìm thấy phim với ID '{movie_id}'.")

        # Hide unpublished movies as 404 unless caller is admin requesting includeHidden=true
        if not movie.is_published and not (caller_role == "admin" and include_hidden):
            raise not_found(f"Không tìm thấy phim với ID '{movie_id}'.")

        avg_rating, rating_count = MovieRepository.get_rating_stats(movie.id)
        return serialize_movie_detail(movie, avg_rating=avg_rating, rating_count=rating_count)

    @staticmethod
    def create_movie(fields: dict) -> dict:
        if MovieRepository.get_by_slug(fields["slug"]) is not None:
            raise conflict(
                f"Slug phim '{fields['slug']}' đã tồn tại.",
                error_code="SLUG_ALREADY_EXISTS",
            )
        if fields.get("tmdb_id") is not None and MovieRepository.get_by_tmdb_id(fields["tmdb_id"]) is not None:
            raise conflict(
                f"tmdbId '{fields['tmdb_id']}' đã tồn tại trong hệ thống.",
                error_code="CONFLICT",
            )

        genres = _resolve_genres(fields["genre_ids"])
        movie = MovieRepository.create(fields, genres)
        db.session.commit()
        RecommendationService.invalidate_cache("movie_created")
        return serialize_movie_detail(movie, avg_rating=0.0, rating_count=0)

    @staticmethod
    def update_movie(movie_id: uuid.UUID, fields: dict) -> dict:
        movie = MovieRepository.get_by_id(movie_id)
        if movie is None:
            raise not_found(f"Không tìm thấy phim với ID '{movie_id}'.")

        if "slug" in fields and fields["slug"] != movie.slug:
            existing_slug = MovieRepository.get_by_slug(fields["slug"])
            if existing_slug is not None and existing_slug.id != movie.id:
                raise conflict(
                    f"Slug phim '{fields['slug']}' đã tồn tại.",
                    error_code="SLUG_ALREADY_EXISTS",
                )

        if "tmdb_id" in fields and fields["tmdb_id"] != movie.tmdb_id:
            existing_tmdb = MovieRepository.get_by_tmdb_id(fields["tmdb_id"])
            if existing_tmdb is not None and existing_tmdb.id != movie.id:
                raise conflict(
                    f"tmdbId '{fields['tmdb_id']}' đã tồn tại trong hệ thống.",
                    error_code="CONFLICT",
                )

        if "genre_ids" in fields:
            movie.genres = _resolve_genres(fields["genre_ids"])

        if "title" in fields:
            movie.title = fields["title"]
        if "slug" in fields:
            movie.slug = fields["slug"]
        if "overview" in fields:
            movie.description = fields["overview"]
        if "release_date" in fields:
            movie.release_date = fields["release_date"]
        if "duration_seconds" in fields:
            movie.duration_seconds = fields["duration_seconds"]
        if "poster_url" in fields:
            movie.poster_url = fields["poster_url"]
        if "video_path" in fields:
            movie.video_path = fields["video_path"]
        if "director" in fields:
            movie.director = fields["director"]
        if "cast" in fields:
            movie.cast = fields["cast"]
        if "tmdb_id" in fields:
            movie.tmdb_id = fields["tmdb_id"]
        if "is_published" in fields:
            movie.is_published = fields["is_published"]

        movie.updated_at = datetime.now(timezone.utc)
        db.session.commit()
        RecommendationService.invalidate_cache("movie_updated")
        avg_rating, rating_count = MovieRepository.get_rating_stats(movie.id)
        return serialize_movie_detail(movie, avg_rating=avg_rating, rating_count=rating_count)

    @staticmethod
    def delete_movie(movie_id: uuid.UUID) -> None:
        movie = MovieRepository.get_by_id(movie_id)
        if movie is None:
            raise not_found(f"Không tìm thấy phim với ID '{movie_id}'.")

        movie.is_published = False
        movie.updated_at = datetime.now(timezone.utc)
        db.session.commit()
        RecommendationService.invalidate_cache("movie_deleted")
