"""Data access repository for AI recommendation engine."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select

from app.extensions import db
from app.models.genre import Genre
from app.models.interactions import Favorite, Rating, UserGenrePreference, WatchProgress
from app.models.movie import Movie


@dataclass(frozen=True)
class MovieWithStats:
    """Published movie row paired with rating and popularity aggregates."""

    movie: Movie
    avg_rating: float
    rating_count: int
    favorite_count: int


@dataclass(frozen=True)
class UserInteractionProfile:
    """All personal signals for a user fetched from PostgreSQL."""

    favorite_movie_ids: set[uuid.UUID]
    ratings: dict[uuid.UUID, float]
    watch_progress: dict[uuid.UUID, tuple[int, bool]]
    preferred_genre_ids: set[uuid.UUID]


class RecommendationRepository:
    """Read-only database queries supplying catalog and user signals to AI services."""

    @staticmethod
    def get_published_movie_by_id(movie_id: uuid.UUID) -> Movie | None:
        stmt = select(Movie).where(Movie.id == movie_id, Movie.is_published.is_(True))
        return db.session.scalar(stmt)

    @staticmethod
    def list_published_movies_with_stats() -> list[MovieWithStats]:
        rating_subq = (
            select(
                Rating.movie_id.label("movie_id"),
                func.coalesce(func.avg(Rating.score), 0.0).label("avg_rating"),
                func.count(Rating.score).label("rating_count"),
            )
            .group_by(Rating.movie_id)
            .subquery()
        )
        fav_subq = (
            select(
                Favorite.movie_id.label("movie_id"),
                func.count(Favorite.movie_id).label("fav_count"),
            )
            .group_by(Favorite.movie_id)
            .subquery()
        )

        stmt = (
            select(
                Movie,
                func.coalesce(rating_subq.c.avg_rating, 0.0),
                func.coalesce(rating_subq.c.rating_count, 0),
                func.coalesce(fav_subq.c.fav_count, 0),
            )
            .outerjoin(rating_subq, Movie.id == rating_subq.c.movie_id)
            .outerjoin(fav_subq, Movie.id == fav_subq.c.movie_id)
            .where(Movie.is_published.is_(True))
            .order_by(Movie.id.asc())
        )
        rows = db.session.execute(stmt).all()
        return [
            MovieWithStats(
                movie=row[0],
                avg_rating=float(row[1] or 0.0),
                rating_count=int(row[2] or 0),
                favorite_count=int(row[3] or 0),
            )
            for row in rows
        ]

    @staticmethod
    def get_user_interaction_profile(user_id: uuid.UUID) -> UserInteractionProfile:
        fav_ids = set(
            db.session.scalars(
                select(Favorite.movie_id).where(Favorite.user_id == user_id)
            ).all()
        )
        rating_rows = db.session.execute(
            select(Rating.movie_id, Rating.score).where(Rating.user_id == user_id)
        ).all()
        ratings = {row[0]: float(row[1]) for row in rating_rows}

        watch_rows = db.session.execute(
            select(
                WatchProgress.movie_id,
                WatchProgress.position_seconds,
                WatchProgress.completed,
            ).where(WatchProgress.user_id == user_id)
        ).all()
        watch_progress = {row[0]: (int(row[1]), bool(row[2])) for row in watch_rows}

        pref_genre_ids = set(
            db.session.scalars(
                select(UserGenrePreference.genre_id).where(
                    UserGenrePreference.user_id == user_id
                )
            ).all()
        )

        return UserInteractionProfile(
            favorite_movie_ids=fav_ids,
            ratings=ratings,
            watch_progress=watch_progress,
            preferred_genre_ids=pref_genre_ids,
        )

    @staticmethod
    def get_catalog_signature() -> tuple[int, str | None, int]:
        """Lightweight aggregate signature to detect published catalog or genre mutations across workers."""
        movie_count, max_updated = db.session.execute(
            select(func.count(Movie.id), func.max(Movie.updated_at)).where(
                Movie.is_published.is_(True)
            )
        ).one()
        genre_count = db.session.scalar(select(func.count(Genre.id))) or 0
        max_updated_key = str(max_updated) if max_updated is not None else None
        return int(movie_count or 0), max_updated_key, int(genre_count)

    @staticmethod
    def get_rating_stats_for_movies(
        movie_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, tuple[float, int]]:
        """Fetch fresh (avg_rating, rating_count) only for a targeted set of movie IDs."""
        if not movie_ids:
            return {}
        rows = db.session.execute(
            select(
                Rating.movie_id,
                func.coalesce(func.avg(Rating.score), 0.0),
                func.count(Rating.score),
            )
            .where(Rating.movie_id.in_(movie_ids))
            .group_by(Rating.movie_id)
        ).all()
        return {row[0]: (float(row[1] or 0.0), int(row[2] or 0)) for row in rows}

    @staticmethod
    def list_movie_interaction_stats() -> dict[uuid.UUID, tuple[float, int, int]]:
        """Fetch aggregate (avg_rating, rating_count, favorite_count) per movie without ORM hydration."""
        rating_rows = db.session.execute(
            select(
                Rating.movie_id,
                func.coalesce(func.avg(Rating.score), 0.0),
                func.count(Rating.score),
            ).group_by(Rating.movie_id)
        ).all()
        fav_rows = db.session.execute(
            select(Favorite.movie_id, func.count(Favorite.movie_id)).group_by(Favorite.movie_id)
        ).all()

        stats: dict[uuid.UUID, tuple[float, int, int]] = {}
        for movie_id, avg_val, cnt_val in rating_rows:
            stats[movie_id] = (float(avg_val or 0.0), int(cnt_val or 0), 0)
        for movie_id, fav_cnt in fav_rows:
            avg_val, cnt_val, _ = stats.get(movie_id, (0.0, 0, 0))
            stats[movie_id] = (avg_val, cnt_val, int(fav_cnt or 0))
        return stats
