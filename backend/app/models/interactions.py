"""Personalization/interaction ORM models matching QPhong's 4 remaining ERD tables."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db


class UserGenrePreference(db.Model):
    """User selected genre preferences (`user_genre_preferences`)."""

    __tablename__ = "user_genre_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    genre_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("genres.id", ondelete="RESTRICT"),
        primary_key=True,
    )


class Favorite(db.Model):
    """User favorited movies (`favorites`) with composite PK preventing duplicates."""

    __tablename__ = "favorites"
    __table_args__ = (Index("ix_favorites_user_created_movie", "user_id", "created_at", "movie_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    movie_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("movies.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class Rating(db.Model):
    """User movie ratings (`ratings`), score 1.0..5.0 in steps of 0.5."""

    __tablename__ = "ratings"
    __table_args__ = (
        CheckConstraint("score >= 1.0 AND score <= 5.0", name="ck_ratings_score_range"),
        CheckConstraint("(score * 2) IN (2, 3, 4, 5, 6, 7, 8, 9, 10)", name="ck_ratings_score_half_step"),
        Index("ix_ratings_movie", "movie_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    movie_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("movies.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    score: Mapped[Decimal] = mapped_column(Numeric(2, 1), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class WatchProgress(db.Model):
    """User movie playback progress (`watch_progress`)."""

    __tablename__ = "watch_progress"
    __table_args__ = (
        CheckConstraint("position_seconds >= 0", name="ck_watch_progress_nonneg"),
        Index("ix_watch_progress_user_comp_upd_movie", "user_id", "completed", "updated_at", "movie_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    movie_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("movies.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    position_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
