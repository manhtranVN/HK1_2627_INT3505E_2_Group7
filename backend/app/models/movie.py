"""Movie and MovieGenre ORM models matching PostgreSQL tables `movies` and `movie_genres`."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    false,
    func,
    text,
)
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.genre import Genre

JSON_CAST_TYPE = JSON().with_variant(postgresql.JSONB(), "postgresql")


class MovieGenre(db.Model):
    """Many-to-many join table between movies and genres (hidden from API)."""

    __tablename__ = "movie_genres"
    __table_args__ = (Index("ix_movie_genres_genre_movie", "genre_id", "movie_id"),)

    movie_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("movies.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    genre_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("genres.id", ondelete="RESTRICT"),
        primary_key=True,
    )


class Movie(db.Model):
    """Movie catalog item."""

    __tablename__ = "movies"
    __table_args__ = (
        CheckConstraint("duration_seconds > 0", name="ck_movies_duration_positive"),
        CheckConstraint("tmdb_id IS NULL OR tmdb_id > 0", name="ck_movies_tmdb_id_positive"),
        Index("ix_movies_pub_release_id", "is_published", "release_date", "id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tmdb_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, unique=True)
    slug: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default=text("''"))
    release_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    poster_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    video_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    director: Mapped[str] = mapped_column(String(255), nullable=False, default="", server_default=text("''"))
    cast: Mapped[list[str]] = mapped_column(
        JSON_CAST_TYPE,
        nullable=False,
        default=list,
        server_default=text("'[]'"),
    )

    genres: Mapped[list[Genre]] = relationship(
        Genre,
        secondary="movie_genres",
        order_by=Genre.name,
        lazy="selectin",
    )
