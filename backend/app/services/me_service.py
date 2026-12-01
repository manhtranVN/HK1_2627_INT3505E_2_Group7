"""Domain service for personal interaction endpoints (`/api/v1/me/*`)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.exc import IntegrityError

from app.errors.exceptions import not_found, validation_error
from app.extensions import db
from app.models.movie import Movie
from app.repositories.genre_repository import GenreRepository
from app.repositories.me_repository import MeRepository
from app.repositories.movie_repository import MovieRepository
from app.schemas.me_schema import (
    serialize_continue_watching_item,
    serialize_continue_watching_page,
    serialize_favorite,
    serialize_favorite_page,
    serialize_genre_preferences,
    serialize_rating,
    serialize_watch_progress,
)


def _require_published_movie(movie_id: uuid.UUID) -> Movie:
    movie = MovieRepository.get_by_id(movie_id)
    if movie is None or not movie.is_published:
        raise not_found(f"Không tìm thấy phim với ID '{movie_id}'.")
    return movie


class MeService:
    """Business logic enforcing JWT ownership, idempotency, and cross-table rules on `/me/*`."""

    # --- Favorites ---

    @staticmethod
    def list_favorites(user_id: uuid.UUID, *, page: int, limit: int) -> dict:
        rows, total_items = MeRepository.list_favorites_paginated(user_id, page=page, limit=limit)
        items = [
            serialize_favorite(fav, movie, avg_rating=avg, rating_count=cnt)
            for fav, movie, avg, cnt in rows
        ]
        return serialize_favorite_page(items, page=page, limit=limit, total_items=total_items)

    @staticmethod
    def put_favorite(user_id: uuid.UUID, movie_id: uuid.UUID) -> tuple[dict, bool]:
        """Idempotently ensure `(user_id, movie_id)` exists in `favorites`.

        Returns `(serialized_favorite, created)`:
        - First call creates row and returns `created=True` (HTTP 201 + Location).
        - Repeated call preserves `created_at` unchanged and returns `created=False` (HTTP 200).
        """
        movie = _require_published_movie(movie_id)
        existing = MeRepository.get_favorite(user_id, movie.id)
        created = False

        if existing is None:
            try:
                existing = MeRepository.create_favorite(user_id, movie.id)
                db.session.commit()
                created = True
            except IntegrityError:
                # Concurrent duplicate PUT: roll back and read the committed row cleanly.
                db.session.rollback()
                movie = _require_published_movie(movie_id)
                existing = MeRepository.get_favorite(user_id, movie.id)
                if existing is None:
                    raise
                created = False

        avg_rating, rating_count = MovieRepository.get_rating_stats(movie.id)
        return serialize_favorite(existing, movie, avg_rating=avg_rating, rating_count=rating_count), created

    @staticmethod
    def delete_favorite(user_id: uuid.UUID, movie_id: uuid.UUID) -> None:
        """Delete favorite for JWT sub; always succeeds (204) without leaking movie visibility."""
        MeRepository.delete_favorite(user_id, movie_id)
        db.session.commit()

    # --- Ratings ---

    @staticmethod
    def put_rating(user_id: uuid.UUID, movie_id: uuid.UUID, score: Decimal) -> dict:
        """Create or replace user's rating; identical score is a no-op preserving `updated_at`."""
        movie = _require_published_movie(movie_id)
        existing = MeRepository.get_rating(user_id, movie.id)

        if existing is None:
            rating = MeRepository.create_rating(user_id, movie.id, score)
            db.session.commit()
        elif Decimal(str(existing.score)) == score:
            # Same score -> strict no-op, do not touch updated_at
            rating = existing
        else:
            existing.score = score
            existing.updated_at = datetime.now(timezone.utc)
            db.session.commit()
            rating = existing

        return serialize_rating(rating)

    # --- Watch Progress ---

    @staticmethod
    def list_continue_watching(user_id: uuid.UUID, *, page: int, limit: int) -> dict:
        rows, total_items = MeRepository.list_continue_watching_paginated(user_id, page=page, limit=limit)
        items = [
            serialize_continue_watching_item(progress, movie, avg_rating=avg, rating_count=cnt)
            for progress, movie, avg, cnt in rows
        ]
        return serialize_continue_watching_page(items, page=page, limit=limit, total_items=total_items)

    @staticmethod
    def put_watch_progress(
        user_id: uuid.UUID,
        movie_id: uuid.UUID,
        *,
        position_seconds: int,
        completed: bool,
    ) -> dict:
        """Create or replace watch progress with cross-table upper-bound check against `movies.duration_seconds`."""
        movie = _require_published_movie(movie_id)
        if not movie.video_path:
            raise not_found(f"Phim '{movie_id}' hiện chưa có nguồn video để lưu tiến độ xem.")

        if position_seconds > movie.duration_seconds:
            raise validation_error(
                [
                    {
                        "field": "positionSeconds",
                        "message": (
                            f"positionSeconds ({position_seconds}) không được vượt quá "
                            f"thời lượng phim ({movie.duration_seconds} giây)."
                        ),
                    }
                ]
            )

        existing = MeRepository.get_watch_progress(user_id, movie.id)
        if existing is None:
            progress = MeRepository.create_watch_progress(
                user_id,
                movie.id,
                position_seconds=position_seconds,
                completed=completed,
            )
            db.session.commit()
        elif existing.position_seconds == position_seconds and bool(existing.completed) is completed:
            # Same state -> strict no-op preserving updated_at
            progress = existing
        else:
            existing.position_seconds = position_seconds
            existing.completed = completed
            existing.updated_at = datetime.now(timezone.utc)
            db.session.commit()
            progress = existing

        return serialize_watch_progress(progress)

    # --- Genre Preferences ---

    @staticmethod
    def get_genre_preferences(user_id: uuid.UUID) -> dict:
        genres = MeRepository.list_genre_preferences(user_id)
        return serialize_genre_preferences(genres)

    @staticmethod
    def put_genre_preferences(user_id: uuid.UUID, genre_ids: list[uuid.UUID]) -> dict:
        """Atomically replace user's genre preferences in one transaction.

        - `[]` clears all selections.
        - Unknown genre UUID raises 404 with zero DB modifications.
        - Reordering the identical set is a no-op.
        """
        genres = GenreRepository.get_by_ids(genre_ids) if genre_ids else []
        if genre_ids:
            found_ids = {g.id for g in genres}
            missing = [str(gid) for gid in genre_ids if gid not in found_ids]
            if missing:
                raise not_found(f"Không tìm thấy thể loại với ID: {', '.join(missing)}.")

        existing_ids = MeRepository.get_preference_genre_ids(user_id)
        if existing_ids != set(genre_ids):
            MeRepository.replace_genre_preferences(user_id, genre_ids)
            db.session.commit()

        return serialize_genre_preferences(genres)
