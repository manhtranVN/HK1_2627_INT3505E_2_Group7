"""Data access repository for personal interaction tables (`/api/v1/me/*`)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import delete, func, select

from app.extensions import db
from app.models.genre import Genre
from app.models.interactions import Favorite, Rating, UserGenrePreference, WatchProgress
from app.models.movie import Movie


def _rating_stats_subquery():
    return (
        select(
            Rating.movie_id.label("movie_id"),
            func.coalesce(func.avg(Rating.score), 0.0).label("avg_rating"),
            func.count(Rating.score).label("rating_count"),
        )
        .group_by(Rating.movie_id)
        .subquery()
    )


class MeRepository:
    """Encapsulates queries and mutations for favorites, ratings, watch_progress, and preferences."""

    # --- Favorites ---

    @staticmethod
    def get_favorite(user_id: uuid.UUID, movie_id: uuid.UUID) -> Favorite | None:
        return db.session.get(Favorite, (user_id, movie_id))

    @staticmethod
    def create_favorite(user_id: uuid.UUID, movie_id: uuid.UUID) -> Favorite:
        favorite = Favorite(
            user_id=user_id,
            movie_id=movie_id,
            created_at=datetime.now(timezone.utc),
        )
        db.session.add(favorite)
        db.session.flush()
        return favorite

    @staticmethod
    def delete_favorite(user_id: uuid.UUID, movie_id: uuid.UUID) -> int:
        stmt = delete(Favorite).where(
            Favorite.user_id == user_id,
            Favorite.movie_id == movie_id,
        )
        result = db.session.execute(stmt)
        return int(result.rowcount or 0)

    @staticmethod
    def list_favorites_paginated(
        user_id: uuid.UUID,
        *,
        page: int,
        limit: int,
    ) -> tuple[list[tuple[Favorite, Movie, float, int]], int]:
        rating_subq = _rating_stats_subquery()
        avg_col = func.coalesce(rating_subq.c.avg_rating, 0.0)
        cnt_col = func.coalesce(rating_subq.c.rating_count, 0)

        count_stmt = (
            select(func.count(Favorite.movie_id))
            .join(Movie, Movie.id == Favorite.movie_id)
            .where(Favorite.user_id == user_id, Movie.is_published.is_(True))
        )
        total_items = int(db.session.scalar(count_stmt) or 0)

        stmt = (
            select(Favorite, Movie, avg_col, cnt_col)
            .join(Movie, Movie.id == Favorite.movie_id)
            .outerjoin(rating_subq, Movie.id == rating_subq.c.movie_id)
            .where(Favorite.user_id == user_id, Movie.is_published.is_(True))
            .order_by(Favorite.created_at.desc(), Favorite.movie_id.asc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        rows = [
            (row[0], row[1], float(row[2] or 0.0), int(row[3] or 0))
            for row in db.session.execute(stmt).all()
        ]
        return rows, total_items

    # --- Ratings ---

    @staticmethod
    def get_rating(user_id: uuid.UUID, movie_id: uuid.UUID) -> Rating | None:
        return db.session.get(Rating, (user_id, movie_id))

    @staticmethod
    def create_rating(user_id: uuid.UUID, movie_id: uuid.UUID, score: Decimal) -> Rating:
        rating = Rating(
            user_id=user_id,
            movie_id=movie_id,
            score=score,
            updated_at=datetime.now(timezone.utc),
        )
        db.session.add(rating)
        db.session.flush()
        return rating

    # --- Watch Progress ---

    @staticmethod
    def get_watch_progress(user_id: uuid.UUID, movie_id: uuid.UUID) -> WatchProgress | None:
        return db.session.get(WatchProgress, (user_id, movie_id))

    @staticmethod
    def create_watch_progress(
        user_id: uuid.UUID,
        movie_id: uuid.UUID,
        *,
        position_seconds: int,
        completed: bool,
    ) -> WatchProgress:
        progress = WatchProgress(
            user_id=user_id,
            movie_id=movie_id,
            position_seconds=position_seconds,
            completed=completed,
            updated_at=datetime.now(timezone.utc),
        )
        db.session.add(progress)
        db.session.flush()
        return progress

    @staticmethod
    def list_continue_watching_paginated(
        user_id: uuid.UUID,
        *,
        page: int,
        limit: int,
    ) -> tuple[list[tuple[WatchProgress, Movie, float, int]], int]:
        rating_subq = _rating_stats_subquery()
        avg_col = func.coalesce(rating_subq.c.avg_rating, 0.0)
        cnt_col = func.coalesce(rating_subq.c.rating_count, 0)

        filters = (
            WatchProgress.user_id == user_id,
            WatchProgress.completed.is_(False),
            WatchProgress.position_seconds > 0,
            Movie.is_published.is_(True),
        )

        count_stmt = (
            select(func.count(WatchProgress.movie_id))
            .join(Movie, Movie.id == WatchProgress.movie_id)
            .where(*filters)
        )
        total_items = int(db.session.scalar(count_stmt) or 0)

        stmt = (
            select(WatchProgress, Movie, avg_col, cnt_col)
            .join(Movie, Movie.id == WatchProgress.movie_id)
            .outerjoin(rating_subq, Movie.id == rating_subq.c.movie_id)
            .where(*filters)
            .order_by(WatchProgress.updated_at.desc(), WatchProgress.movie_id.asc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        rows = [
            (row[0], row[1], float(row[2] or 0.0), int(row[3] or 0))
            for row in db.session.execute(stmt).all()
        ]
        return rows, total_items

    # --- Genre Preferences ---

    @staticmethod
    def list_genre_preferences(user_id: uuid.UUID) -> list[Genre]:
        stmt = (
            select(Genre)
            .join(UserGenrePreference, UserGenrePreference.genre_id == Genre.id)
            .where(UserGenrePreference.user_id == user_id)
            .order_by(Genre.id.asc())
        )
        return list(db.session.scalars(stmt).all())

    @staticmethod
    def get_preference_genre_ids(user_id: uuid.UUID) -> set[uuid.UUID]:
        stmt = select(UserGenrePreference.genre_id).where(UserGenrePreference.user_id == user_id)
        return set(db.session.scalars(stmt).all())

    @staticmethod
    def replace_genre_preferences(user_id: uuid.UUID, genre_ids: list[uuid.UUID]) -> None:
        """Atomically replace a user's genre preference set within the active transaction."""
        target_ids = set(genre_ids)
        existing_ids = MeRepository.get_preference_genre_ids(user_id)

        to_remove = existing_ids - target_ids
        to_add = target_ids - existing_ids

        if to_remove:
            db.session.execute(
                delete(UserGenrePreference).where(
                    UserGenrePreference.user_id == user_id,
                    UserGenrePreference.genre_id.in_(to_remove),
                )
            )
        if to_add:
            db.session.add_all(
                [UserGenrePreference(user_id=user_id, genre_id=gid) for gid in sorted(to_add, key=str)]
            )
        db.session.flush()
