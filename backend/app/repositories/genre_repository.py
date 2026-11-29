"""Genre data access repository."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select

from app.extensions import db
from app.models.genre import Genre


class GenreRepository:
    """Encapsulates queries and persistence for `genres` table."""

    @staticmethod
    def list_all() -> list[Genre]:
        stmt = select(Genre).order_by(Genre.name.asc(), Genre.id.asc())
        return list(db.session.scalars(stmt).all())

    @staticmethod
    def get_by_ids(genre_ids: list[uuid.UUID]) -> list[Genre]:
        if not genre_ids:
            return []
        stmt = select(Genre).where(Genre.id.in_(genre_ids)).order_by(Genre.name.asc())
        return list(db.session.scalars(stmt).all())

    @staticmethod
    def get_by_slug(slug: str) -> Genre | None:
        stmt = select(Genre).where(Genre.slug == slug)
        return db.session.scalar(stmt)

    @staticmethod
    def get_by_name_ci(name: str) -> Genre | None:
        stmt = select(Genre).where(func.lower(Genre.name) == name.strip().lower())
        return db.session.scalar(stmt)

    @staticmethod
    def create(*, name: str, slug: str) -> Genre:
        genre = Genre(name=name.strip(), slug=slug)
        db.session.add(genre)
        db.session.flush()
        return genre
