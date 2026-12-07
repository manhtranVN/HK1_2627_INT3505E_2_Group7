"""Pytest fixtures for MNP backend core tests."""

from __future__ import annotations

import sys
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app  # noqa: E402
from app.config import TestingConfig  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import Genre, Movie, Rating, User  # noqa: E402
from app.security import hash_password, issue_access_token  # noqa: E402


def assert_problem_details(resp, expected_status: int, expected_error_code: str) -> dict:
    """Assert response conforms strictly to RFC 7807 ProblemDetails."""
    assert resp.status_code == expected_status
    assert resp.mimetype == "application/problem+json"
    body = resp.get_json()
    assert isinstance(body, dict)
    for key in ("type", "title", "status", "detail", "instance", "traceId", "errorCode"):
        assert key in body, f"Missing ProblemDetails field: {key}"
    assert body["status"] == expected_status
    assert body["errorCode"] == expected_error_code
    uuid.UUID(body["traceId"])
    return body


@pytest.fixture()
def app():
    application = create_app(TestingConfig)
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()
        db.engine.dispose()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def regular_user(app) -> tuple[User, dict[str, str]]:
    with app.app_context():
        user = User(
            email="user@example.com",
            password_hash=hash_password("UserPass123!"),
            display_name="Normal User",
            role="user",
            status="active",
        )
        db.session.add(user)
        db.session.commit()
        token = issue_access_token(
            user.id,
            user.role,
            app.config["JWT_SECRET_KEY"],
            app.config["JWT_EXPIRES_SECONDS"],
        )
        db.session.refresh(user)
        return user, {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def admin_user(app) -> tuple[User, dict[str, str]]:
    with app.app_context():
        admin = User(
            email="admin@example.com",
            password_hash=hash_password("AdminPass123!"),
            display_name="Platform Admin",
            role="admin",
            status="active",
        )
        db.session.add(admin)
        db.session.commit()
        token = issue_access_token(
            admin.id,
            admin.role,
            app.config["JWT_SECRET_KEY"],
            app.config["JWT_EXPIRES_SECONDS"],
        )
        db.session.refresh(admin)
        return admin, {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def seeded_catalog(app, regular_user):
    user, _ = regular_user
    with app.app_context():
        g_anim = Genre(name="Hoạt hình", slug="animation")
        g_scifi = Genre(name="Khoa học viễn tưởng", slug="sci-fi")
        db.session.add_all([g_anim, g_scifi])
        db.session.flush()

        m_sintel = Movie(
            title="Sintel",
            slug="sintel-2010",
            description="Cô gái trẻ tìm chú rồng nhỏ Scales.",
            release_date=date(2010, 9, 27),
            duration_seconds=888,
            poster_url="https://cdn.mnp.local/posters/sintel.jpg",
            video_path="sintel-sample.mp4",
            is_published=True,
            director="Colin Levy",
            cast=["Halina Reijn", "Thom Hoffman"],
            tmdb_id=45745,
            genres=[g_anim],
        )
        m_bunny = Movie(
            title="Big Buck Bunny",
            slug="big-buck-bunny-2008",
            description="Chú thỏ khổng lồ bảo vệ khu rừng.",
            release_date=date(2008, 4, 10),
            duration_seconds=596,
            poster_url="https://cdn.mnp.local/posters/bunny.jpg",
            video_path=None,
            is_published=True,
            director="Sacha Goedegebure",
            cast=["Bunny"],
            tmdb_id=10378,
            genres=[g_anim, g_scifi],
        )
        m_hidden = Movie(
            title="Secret Prototype",
            slug="secret-prototype-2025",
            description="Phim nội bộ đang ẩn.",
            release_date=date(2025, 1, 1),
            duration_seconds=300,
            poster_url="https://cdn.mnp.local/posters/hidden.jpg",
            video_path=None,
            is_published=False,
            director="Internal",
            cast=["Tester"],
            genres=[g_scifi],
        )
        db.session.add_all([m_sintel, m_bunny, m_hidden])
        db.session.flush()

        db.session.add(Rating(user_id=user.id, movie_id=m_sintel.id, score=Decimal("4.5")))
        db.session.commit()

        return {
            "genres": {"animation": str(g_anim.id), "sci-fi": str(g_scifi.id)},
            "movies": {
                "sintel": str(m_sintel.id),
                "bunny": str(m_bunny.id),
                "hidden": str(m_hidden.id),
            },
        }
