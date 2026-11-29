"""Movie data access repository with rating aggregations and deterministic sorting."""

from __future__ import annotations

import uuid

from sqlalchemy import String, cast, extract, func, or_, select

from app.extensions import db
from app.models.genre import Genre
from app.models.interactions import Favorite, Rating
from app.models.movie import Movie, MovieGenre


class MovieRepository:
    """Encapsulates queries, filters, aggregations, and persistence for `movies`."""

    @staticmethod
    def get_by_id(movie_id: uuid.UUID) -> Movie | None:
        return db.session.get(Movie, movie_id)

    @staticmethod
    def get_by_slug(slug: str) -> Movie | None:
        return db.session.scalar(select(Movie).where(Movie.slug == slug))

    @staticmethod
    def get_by_tmdb_id(tmdb_id: int) -> Movie | None:
        return db.session.scalar(select(Movie).where(Movie.tmdb_id == tmdb_id))

    @staticmethod
    def get_rating_stats(movie_id: uuid.UUID) -> tuple[float, int]:
        stmt = select(
            func.coalesce(func.avg(Rating.score), 0.0),
            func.count(Rating.score),
        ).where(Rating.movie_id == movie_id)
        avg_val, cnt_val = db.session.execute(stmt).one()
        return float(avg_val or 0.0), int(cnt_val or 0)

    @staticmethod
    def list_paginated(
        *,
        page: int,
        limit: int,
        q: str | None,
        genre: str | None,
        year: int | None,
        sort_by: str,
        sort_order: str,
        include_hidden: bool,
    ) -> tuple[list[tuple[Movie, float, int]], int]:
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

        avg_col = func.coalesce(rating_subq.c.avg_rating, 0.0)
        cnt_col = func.coalesce(rating_subq.c.rating_count, 0)
        pop_col = cnt_col + func.coalesce(fav_subq.c.fav_count, 0)

        filters = []
        if not include_hidden:
            filters.append(Movie.is_published.is_(True))

        if q:
            pattern = f"%{q}%"
            filters.append(
                or_(
                    Movie.title.ilike(pattern),
                    Movie.director.ilike(pattern),
                    Movie.description.ilike(pattern),
                    cast(Movie.cast, String).ilike(pattern),
                )
            )

        if year is not None:
            filters.append(Movie.release_date.is_not(None))
            filters.append(extract("year", Movie.release_date) == year)

        if genre:
            genre_filter_subq = select(MovieGenre.movie_id).join(
                Genre, Genre.id == MovieGenre.genre_id
            )
            try:
                genre_uuid = uuid.UUID(genre)
                genre_filter_subq = genre_filter_subq.where(Genre.id == genre_uuid)
            except ValueError:
                genre_filter_subq = genre_filter_subq.where(Genre.slug == genre)
            filters.append(Movie.id.in_(genre_filter_subq))

        count_stmt = select(func.count(Movie.id))
        if filters:
            count_stmt = count_stmt.where(*filters)
        total_items = int(db.session.scalar(count_stmt) or 0)

        sort_map = {
            "createdAt": Movie.created_at,
            "releaseYear": Movie.release_date,
            "averageRating": avg_col,
            "title": func.lower(Movie.title),
            "popularity": pop_col,
        }
        primary_col = sort_map[sort_by]
        order_expr = primary_col.asc() if sort_order == "asc" else primary_col.desc()

        stmt = (
            select(Movie, avg_col, cnt_col)
            .outerjoin(rating_subq, Movie.id == rating_subq.c.movie_id)
            .outerjoin(fav_subq, Movie.id == fav_subq.c.movie_id)
        )
        if filters:
            stmt = stmt.where(*filters)

        stmt = (
            stmt.order_by(order_expr, Movie.id.asc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        rows = [(row[0], float(row[1] or 0.0), int(row[2] or 0)) for row in db.session.execute(stmt).all()]
        return rows, total_items

    @staticmethod
    def create(fields: dict, genres: list[Genre]) -> Movie:
        movie = Movie(
            title=fields["title"],
            slug=fields["slug"],
            description=fields["overview"],
            release_date=fields["release_date"],
            duration_seconds=fields["duration_seconds"],
            poster_url=fields["poster_url"],
            video_path=fields.get("video_path"),
            is_published=fields.get("is_published", True),
            director=fields["director"],
            cast=fields["cast"],
            tmdb_id=fields.get("tmdb_id"),
            genres=genres,
        )
        db.session.add(movie)
        db.session.flush()
        return movie
