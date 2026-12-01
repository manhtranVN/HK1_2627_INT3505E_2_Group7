"""Data access repository for AI recommendation engine."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select

from app.extensions import db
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
