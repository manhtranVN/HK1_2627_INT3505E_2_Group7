"""Initial MNP 8-table schema with 10 NOT NULL FKs, composite PKs, CHECK constraints, and B-Tree indexes.

Revision ID: 20261129_0001
Revises:
Create Date: 2026-11-29 23:25:00
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20261129_0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON_CAST_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    # 1. users
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("display_name", sa.String(length=100), nullable=False),
        sa.Column("role", sa.String(length=16), server_default=sa.text("'user'"), nullable=False),
        sa.Column("status", sa.String(length=16), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("role IN ('user', 'admin')", name="ck_users_role"),
        sa.CheckConstraint("status IN ('active', 'disabled')", name="ck_users_status"),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )

    # 2. genres
    op.create_table(
        "genres",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_genres_name_nonempty"),
        sa.PrimaryKeyConstraint("id", name="pk_genres"),
        sa.UniqueConstraint("name", name="uq_genres_name"),
        sa.UniqueConstraint("slug", name="uq_genres_slug"),
    )

    # 3. movies
    op.create_table(
        "movies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tmdb_id", sa.BigInteger(), nullable=True),
        sa.Column("slug", sa.String(length=255), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("release_date", sa.Date(), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=False),
        sa.Column("poster_url", sa.Text(), nullable=True),
        sa.Column("video_path", sa.Text(), nullable=True),
        sa.Column("is_published", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("director", sa.String(length=255), server_default=sa.text("''"), nullable=False),
        sa.Column("cast", JSON_CAST_TYPE, server_default=sa.text("'[]'"), nullable=False),
        sa.CheckConstraint("duration_seconds > 0", name="ck_movies_duration_positive"),
        sa.CheckConstraint("tmdb_id IS NULL OR tmdb_id > 0", name="ck_movies_tmdb_id_positive"),
        sa.PrimaryKeyConstraint("id", name="pk_movies"),
        sa.UniqueConstraint("slug", name="uq_movies_slug"),
        sa.UniqueConstraint("tmdb_id", name="uq_movies_tmdb_id"),
    )
    op.create_index(
        "ix_movies_pub_release_id",
        "movies",
        ["is_published", "release_date", "id"],
        unique=False,
    )

    # 4. movie_genres (FK #1, #2)
    op.create_table(
        "movie_genres",
        sa.Column("movie_id", sa.Uuid(), nullable=False),
        sa.Column("genre_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["movie_id"], ["movies.id"], name="fk_movie_genres_movie_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["genre_id"], ["genres.id"], name="fk_movie_genres_genre_id", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("movie_id", "genre_id", name="pk_movie_genres"),
    )
    op.create_index(
        "ix_movie_genres_genre_movie",
        "movie_genres",
        ["genre_id", "movie_id"],
        unique=False,
    )

    # 5. user_genre_preferences (FK #3, #4)
    op.create_table(
        "user_genre_preferences",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("genre_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_user_genre_preferences_user_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["genre_id"], ["genres.id"], name="fk_user_genre_preferences_genre_id", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("user_id", "genre_id", name="pk_user_genre_preferences"),
    )

    # 6. favorites (FK #5, #6)
    op.create_table(
        "favorites",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("movie_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_favorites_user_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["movie_id"], ["movies.id"], name="fk_favorites_movie_id", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("user_id", "movie_id", name="pk_favorites"),
    )
    op.create_index(
        "ix_favorites_user_created_movie",
        "favorites",
        ["user_id", sa.text("created_at DESC"), "movie_id"],
        unique=False,
    )

    # 7. ratings (FK #7, #8)
    op.create_table(
        "ratings",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("movie_id", sa.Uuid(), nullable=False),
        sa.Column("score", sa.Numeric(precision=2, scale=1), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("score >= 1.0 AND score <= 5.0", name="ck_ratings_score_range"),
        sa.CheckConstraint("(score * 2) IN (2, 3, 4, 5, 6, 7, 8, 9, 10)", name="ck_ratings_score_half_step"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_ratings_user_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["movie_id"], ["movies.id"], name="fk_ratings_movie_id", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("user_id", "movie_id", name="pk_ratings"),
    )
    op.create_index(
        "ix_ratings_movie",
        "ratings",
        ["movie_id"],
        unique=False,
    )

    # 8. watch_progress (FK #9, #10)
    op.create_table(
        "watch_progress",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("movie_id", sa.Uuid(), nullable=False),
        sa.Column("position_seconds", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("completed", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("position_seconds >= 0", name="ck_watch_progress_nonneg"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_watch_progress_user_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["movie_id"], ["movies.id"], name="fk_watch_progress_movie_id", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("user_id", "movie_id", name="pk_watch_progress"),
    )
    op.create_index(
        "ix_watch_progress_user_comp_upd_movie",
        "watch_progress",
        ["user_id", "completed", sa.text("updated_at DESC"), "movie_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_watch_progress_user_comp_upd_movie", table_name="watch_progress")
    op.drop_table("watch_progress")

    op.drop_index("ix_ratings_movie", table_name="ratings")
    op.drop_table("ratings")

    op.drop_index("ix_favorites_user_created_movie", table_name="favorites")
    op.drop_table("favorites")

    op.drop_table("user_genre_preferences")

    op.drop_index("ix_movie_genres_genre_movie", table_name="movie_genres")
    op.drop_table("movie_genres")

    op.drop_index("ix_movies_pub_release_id", table_name="movies")
    op.drop_table("movies")

    op.drop_table("genres")
    op.drop_table("users")
