"""Tests for Alembic 8-table migration, DB constraints, PostgreSQL DDL generation, and idempotent seed."""

from __future__ import annotations

import io
import uuid
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app import create_app
from app.config import TestingConfig
from app.extensions import db
from app.models import Favorite, Genre, Movie, Rating, User, UserGenrePreference, WatchProgress
from scripts.seed import DEFAULT_DEV_ADMIN_PASSWORD, DEFAULT_DEV_USER_PASSWORD, seed_database

REPO_ROOT = Path(__file__).resolve().parents[2]
ALEMBIC_INI = REPO_ROOT / "backend" / "alembic.ini"

EXPECTED_TABLES = {
    "users",
    "genres",
    "movies",
    "movie_genres",
    "user_genre_preferences",
    "favorites",
    "ratings",
    "watch_progress",
}


def _make_alembic_config(db_url: str) -> AlembicConfig:
    cfg = AlembicConfig(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_alembic_upgrade_schema_constraints_and_downgrade(tmp_path: Path):
    db_file = tmp_path / "alembic_test.sqlite3"
    db_url = f"sqlite:///{db_file.as_posix()}"
    cfg = _make_alembic_config(db_url)

    command.upgrade(cfg, "head")

    engine = create_engine(db_url)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names()) - {"alembic_version"}
    assert tables == EXPECTED_TABLES

    # Verify 10 NOT NULL foreign keys across the 5 join/interaction tables
    fk_tables = ["movie_genres", "user_genre_preferences", "favorites", "ratings", "watch_progress"]
    all_fks = []
    for tbl in fk_tables:
        fks = inspector.get_foreign_keys(tbl)
        assert len(fks) == 2, f"Expected 2 FKs on {tbl}, got {len(fks)}"
        cols = {c["name"]: c for c in inspector.get_columns(tbl)}
        for fk in fks:
            for col_name in fk["constrained_columns"]:
                assert cols[col_name]["nullable"] is False
            all_fks.append((tbl, fk["referred_table"], fk.get("options", {}).get("ondelete")))
    assert len(all_fks) == 10

    # Verify composite PKs on the 5 join/interaction tables
    assert inspector.get_pk_constraint("movie_genres")["constrained_columns"] == ["movie_id", "genre_id"]
    assert inspector.get_pk_constraint("user_genre_preferences")["constrained_columns"] == ["user_id", "genre_id"]
    assert inspector.get_pk_constraint("favorites")["constrained_columns"] == ["user_id", "movie_id"]
    assert inspector.get_pk_constraint("ratings")["constrained_columns"] == ["user_id", "movie_id"]
    assert inspector.get_pk_constraint("watch_progress")["constrained_columns"] == ["user_id", "movie_id"]

    # Verify all 5 B-Tree indexes exist
    assert any(idx["name"] == "ix_movies_pub_release_id" for idx in inspector.get_indexes("movies"))
    assert any(idx["name"] == "ix_movie_genres_genre_movie" for idx in inspector.get_indexes("movie_genres"))
    assert any(idx["name"] == "ix_favorites_user_created_movie" for idx in inspector.get_indexes("favorites"))
    assert any(idx["name"] == "ix_ratings_movie" for idx in inspector.get_indexes("ratings"))
    assert any(
        idx["name"] == "ix_watch_progress_user_comp_upd_movie"
        for idx in inspector.get_indexes("watch_progress")
    )

    # Verify DB CHECK constraints reject invalid values directly in SQL
    with engine.begin() as conn:
        conn.execute(text("PRAGMA foreign_keys=ON"))
        uid = uuid.uuid4().hex
        mid = uuid.uuid4().hex
        conn.execute(
            text(
                "INSERT INTO users (id, email, password_hash, display_name, role, status) "
                "VALUES (:id, 'check@example.com', 'hash', 'Checker', 'user', 'active')"
            ),
            {"id": uid},
        )
        conn.execute(
            text(
                "INSERT INTO movies (id, slug, title, description, duration_seconds, is_published, director, \"cast\") "
                "VALUES (:id, 'check-movie', 'Check', '', 120, 1, '', '[]')"
            ),
            {"id": mid},
        )

    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO ratings (user_id, movie_id, score) VALUES (:u, :m, 4.7)"),
                {"u": uid, "m": mid},
            )

    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO watch_progress (user_id, movie_id, position_seconds, completed) "
                    "VALUES (:u, :m, -5, 0)"
                ),
                {"u": uid, "m": mid},
            )

    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO movies (id, slug, title, description, duration_seconds, is_published, director, \"cast\") "
                    "VALUES (:id, 'bad-dur', 'Bad', '', 0, 1, '', '[]')"
                ),
                {"id": uuid.uuid4().hex},
            )

    engine.dispose()

    # Verify clean downgrade to base drops all 8 tables, and re-upgrade works cleanly
    command.downgrade(cfg, "base")
    engine2 = create_engine(db_url)
    remaining = set(inspect(engine2).get_table_names()) - {"alembic_version"}
    assert remaining == set()
    engine2.dispose()

    command.upgrade(cfg, "head")
    engine3 = create_engine(db_url)
    restored = set(inspect(engine3).get_table_names()) - {"alembic_version"}
    assert restored == EXPECTED_TABLES
    engine3.dispose()


def test_alembic_generates_postgresql_ddl_offline():
    cfg = _make_alembic_config("postgresql+psycopg2://user:pass@localhost:5432/mnp_db")
    buf = io.StringIO()
    cfg.attributes["output_buffer"] = buf
    with redirect_stdout(buf):
        command.upgrade(cfg, "head", sql=True)
    ddl = buf.getvalue()

    for table in EXPECTED_TABLES:
        assert f"CREATE TABLE {table}" in ddl
    assert "JSONB" in ddl
    assert "UUID" in ddl
    assert "NUMERIC(2, 1)" in ddl
    assert "ON DELETE CASCADE" in ddl
    assert "ON DELETE RESTRICT" in ddl
    assert "created_at DESC" in ddl
    assert "updated_at DESC" in ddl


def test_seed_script_is_idempotent_and_satisfies_week13_baseline(tmp_path: Path):
    db_file = tmp_path / "seed_test.sqlite3"
    db_url = f"sqlite:///{db_file.as_posix()}"

    # Migrate with Alembic first (matching real Docker entrypoint flow!)
    cfg = _make_alembic_config(db_url)
    command.upgrade(cfg, "head")

    class FileTestingConfig(TestingConfig):
        SQLALCHEMY_DATABASE_URI = db_url

    app = create_app(FileTestingConfig)
    with app.app_context():
        first_run = seed_database(app_env="development")
        assert first_run["users"] == 3
        assert first_run["genres"] == 8
        assert first_run["movies"] == 12
        assert first_run["preferences"] >= 2
        assert first_run["favorites"] >= 2
        assert first_run["ratings"] >= 3
        assert first_run["watch_progress"] >= 1

        # Verify counts and requirements from Week 13 checklist
        users = db.session.query(User).all()
        assert sum(1 for u in users if u.role == "admin") >= 1
        assert sum(1 for u in users if u.role == "user") >= 2

        genres = db.session.query(Genre).all()
        assert len(genres) >= 6
        assert any(g.slug == "animation" for g in genres)

        movies = db.session.query(Movie).all()
        assert 10 <= len(movies) <= 12
        published_with_video = [m for m in movies if m.is_published and m.video_path]
        hidden_movies = [m for m in movies if not m.is_published]
        assert 2 <= len(published_with_video) <= 3
        assert 1 <= len(hidden_movies) <= 2

        # Snapshot timestamps before 2nd run
        fav_timestamps_before = {
            (f.user_id, f.movie_id): f.created_at for f in db.session.query(Favorite).all()
        }

        # Run seed a SECOND time — must create 0 new rows and raise no error
        second_run = seed_database(app_env="development")
        assert all(count == 0 for count in second_run.values())

        fav_timestamps_after = {
            (f.user_id, f.movie_id): f.created_at for f in db.session.query(Favorite).all()
        }
        assert fav_timestamps_after == fav_timestamps_before
        assert db.session.query(User).count() == 3
        assert db.session.query(Genre).count() == 8
        assert db.session.query(Movie).count() == 12
        assert db.session.query(UserGenrePreference).count() == first_run["preferences"]
        assert db.session.query(Rating).count() == first_run["ratings"]
        assert db.session.query(WatchProgress).count() == first_run["watch_progress"]

    # Verify seeded accounts can log in and query seeded catalog/personal data
    client = app.test_client()
    login_admin = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@mnp.local", "password": DEFAULT_DEV_ADMIN_PASSWORD},
    )
    assert login_admin.status_code == 200
    assert login_admin.get_json()["user"]["role"] == "admin"

    login_user = client.post(
        "/api/v1/auth/login",
        json={"email": "minh.nguyen@example.com", "password": DEFAULT_DEV_USER_PASSWORD},
    )
    assert login_user.status_code == 200
    user_token = login_user.get_json()["accessToken"]
    headers = {"Authorization": f"Bearer {user_token}"}

    anim_movies = client.get("/api/v1/movies?genre=animation")
    assert anim_movies.status_code == 200
    assert anim_movies.get_json()["meta"]["totalItems"] >= 5

    my_favs = client.get("/api/v1/me/favorites", headers=headers)
    assert my_favs.status_code == 200
    assert my_favs.get_json()["meta"]["totalItems"] == 2

    my_progress = client.get("/api/v1/me/watch-progress", headers=headers)
    assert my_progress.status_code == 200
    assert my_progress.get_json()["meta"]["totalItems"] == 1
    assert my_progress.get_json()["items"][0]["movie"]["slug"] == "sintel-2010"

    my_prefs = client.get("/api/v1/me/preferences/genres", headers=headers)
    assert my_prefs.status_code == 200
    assert len(my_prefs.get_json()["genreIds"]) == 2

    # Ensure Decimal check works smoothly
    with app.app_context():
        sintel = db.session.query(Movie).filter_by(slug="sintel-2010").one()
        minh = db.session.query(User).filter_by(email="minh.nguyen@example.com").one()
        rating = db.session.get(Rating, (minh.id, sintel.id))
        assert rating is not None and Decimal(str(rating.score)) == Decimal("4.5")
