"""Tests for AI recommendation endpoints (`GET /me/recommendations` and `GET /movies/{movieId}/similar`)."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from app.extensions import db
from app.models import Favorite, Genre, Movie, Rating, User
from app.security import hash_password, issue_access_token
from conftest import assert_problem_details


def _seed_ai_catalog(app):
    """Create rich multi-genre catalog (including 1 hidden movie) for AI ranking tests."""
    with app.app_context():
        g_anim = Genre(name="Hoạt hình", slug="animation")
        g_scifi = Genre(name="Khoa học viễn tưởng", slug="sci-fi")
        g_drama = Genre(name="Chính kịch", slug="drama")
        g_doc = Genre(name="Tài liệu", slug="documentary")
        db.session.add_all([g_anim, g_scifi, g_drama, g_doc])
        db.session.flush()

        m_dragon = Movie(
            title="Sintel Dragon Quest",
            slug="sintel-dragon-quest",
            description="A brave young warrior searches across mountains for her lost baby dragon Scales.",
            release_date=date(2010, 9, 27),
            duration_seconds=888,
            poster_url="https://cdn.mnp.local/posters/sintel.jpg",
            video_path="sintel-sample.mp4",
            is_published=True,
            director="Colin Levy",
            cast=["Halina Reijn", "Thom Hoffman"],
            genres=[g_anim],
        )
        m_dragon_sequel = Movie(
            title="Dragon Valley Legends",
            slug="dragon-valley-legends",
            description="Young dragon rider explores ancient mountain valleys with her loyal baby dragon.",
            release_date=date(2014, 5, 12),
            duration_seconds=1200,
            poster_url="https://cdn.mnp.local/posters/dragon-valley.jpg",
            video_path=None,
            is_published=True,
            director="Colin Levy",
            cast=["Halina Reijn"],
            genres=[g_anim],
        )
        m_cyber = Movie(
            title="Tears of Steel",
            slug="tears-of-steel-2012",
            description="Cybernetic robots and scientists fight inside futuristic Amsterdam laboratory.",
            release_date=date(2012, 9, 26),
            duration_seconds=734,
            poster_url="https://cdn.mnp.local/posters/tears.jpg",
            video_path="tears-of-steel-sample.mp4",
            is_published=True,
            director="Ian Hubert",
            cast=["Derek de Lint"],
            genres=[g_scifi],
        )
        m_drama = Movie(
            title="Quiet Autumn Harbor",
            slug="quiet-autumn-harbor",
            description="Two estranged musicians reconcile in a coastal town during autumn storms.",
            release_date=date(2020, 11, 2),
            duration_seconds=5400,
            poster_url="https://cdn.mnp.local/posters/harbor.jpg",
            video_path=None,
            is_published=True,
            director="Lan Anh",
            cast=["Minh Quan"],
            genres=[g_drama],
        )
        m_hidden_dragon = Movie(
            title="Hidden Dragon Director Cut",
            slug="hidden-dragon-director-cut",
            description="Unreleased baby dragon warrior cut by Colin Levy.",
            release_date=date(2025, 1, 1),
            duration_seconds=900,
            poster_url="https://cdn.mnp.local/posters/hidden.jpg",
            video_path=None,
            is_published=False,
            director="Colin Levy",
            cast=["Halina Reijn"],
            genres=[g_anim],
        )
        db.session.add_all([m_dragon, m_dragon_sequel, m_cyber, m_drama, m_hidden_dragon])
        db.session.commit()

        return {
            "genres": {
                "animation": str(g_anim.id),
                "sci-fi": str(g_scifi.id),
                "drama": str(g_drama.id),
                "documentary": str(g_doc.id),
            },
            "movies": {
                "dragon": str(m_dragon.id),
                "dragon_sequel": str(m_dragon_sequel.id),
                "cyber": str(m_cyber.id),
                "drama": str(m_drama.id),
                "hidden": str(m_hidden_dragon.id),
            },
        }


def _assert_valid_recommendation_payload(body: dict, expected_strategy: str, expect_model: bool):
    assert set(body.keys()) == {"items", "strategy", "modelVersion", "generatedAt"}
    assert body["strategy"] == expected_strategy
    if expect_model:
        assert isinstance(body["modelVersion"], str) and len(body["modelVersion"]) > 0
    else:
        assert body["modelVersion"] is None
    assert isinstance(body["generatedAt"], str) and body["generatedAt"].endswith("Z")

    prev_key = None
    seen_ids: set[str] = set()
    for item in body["items"]:
        assert set(item.keys()) == {"movie", "score", "reason"}
        movie = item["movie"]
        assert movie["status"] == "published"
        assert movie["id"] not in seen_ids
        seen_ids.add(movie["id"])
        assert 0.0 <= item["score"] <= 1.0
        assert isinstance(item["reason"], str) and 1 <= len(item["reason"]) <= 500
        sort_key = (-item["score"], movie["id"])
        if prev_key is not None:
            assert sort_key >= prev_key
        prev_key = sort_key


def test_personal_recommendations_requires_auth_and_validates_limit(client, regular_user):
    _, headers = regular_user

    resp_unauth = client.get("/api/v1/me/recommendations")
    assert_problem_details(resp_unauth, 401, "UNAUTHORIZED")

    resp_bad_int = client.get("/api/v1/me/recommendations?limit=abc", headers=headers)
    assert_problem_details(resp_bad_int, 400, "BAD_REQUEST")

    resp_zero = client.get("/api/v1/me/recommendations?limit=0", headers=headers)
    body_zero = assert_problem_details(resp_zero, 422, "VALIDATION_ERROR")
    assert any(err["field"] == "limit" for err in body_zero["errors"])

    resp_over = client.get("/api/v1/me/recommendations?limit=51", headers=headers)
    body_over = assert_problem_details(resp_over, 422, "VALIDATION_ERROR")
    assert any(err["field"] == "limit" for err in body_over["errors"])


def test_personal_recommendations_three_strategies_cold_start_to_content_based(
    app, client, regular_user, admin_user
):
    data = _seed_ai_catalog(app)
    _, user_headers = regular_user
    admin, admin_headers = admin_user

    # Add popularity signal from another account (admin) so popular_fallback ranks cyber highest
    with app.app_context():
        db.session.add(Rating(user_id=admin.id, movie_id=uuid.UUID(data["movies"]["cyber"]), score=Decimal("5.0")))
        db.session.add(Favorite(user_id=admin.id, movie_id=uuid.UUID(data["movies"]["cyber"])))
        db.session.commit()

    # 1) Fresh user with no preferences & no interactions -> popular_fallback
    resp_pop = client.get("/api/v1/me/recommendations?limit=5", headers=user_headers)
    assert resp_pop.status_code == 200
    body_pop = resp_pop.get_json()
    _assert_valid_recommendation_payload(body_pop, "popular_fallback", expect_model=False)
    assert len(body_pop["items"]) == 4  # 4 published, hidden excluded
    assert data["movies"]["hidden"] not in [item["movie"]["id"] for item in body_pop["items"]]
    assert body_pop["items"][0]["movie"]["id"] == data["movies"]["cyber"]

    # 2) User selects preferred genre (sci-fi) -> genre_fallback
    pref_resp = client.put(
        "/api/v1/me/preferences/genres",
        json={"genreIds": [data["genres"]["sci-fi"]]},
        headers=user_headers,
    )
    assert pref_resp.status_code == 200

    resp_genre = client.get("/api/v1/me/recommendations?limit=5", headers=user_headers)
    assert resp_genre.status_code == 200
    body_genre = resp_genre.get_json()
    _assert_valid_recommendation_payload(body_genre, "genre_fallback", expect_model=False)
    assert [item["movie"]["id"] for item in body_genre["items"]] == [data["movies"]["cyber"]]

    # 2b) User selects genre with 0 published movies (documentary) -> falls back to popular_fallback
    pref_doc = client.put(
        "/api/v1/me/preferences/genres",
        json={"genreIds": [data["genres"]["documentary"]]},
        headers=user_headers,
    )
    assert pref_doc.status_code == 200
    resp_doc_fallback = client.get("/api/v1/me/recommendations?limit=2", headers=user_headers)
    assert resp_doc_fallback.status_code == 200
    body_doc_fallback = resp_doc_fallback.get_json()
    _assert_valid_recommendation_payload(body_doc_fallback, "popular_fallback", expect_model=False)
    assert len(body_doc_fallback["items"]) == 2

    # 3) User favorites + rates Sintel Dragon Quest (5.0) -> content_based ranks Dragon Valley Legends #1
    fav_resp = client.put(f"/api/v1/me/favorites/{data['movies']['dragon']}", headers=user_headers)
    assert fav_resp.status_code == 201
    rate_resp = client.put(
        f"/api/v1/me/ratings/{data['movies']['dragon']}",
        json={"score": 5.0},
        headers=user_headers,
    )
    assert rate_resp.status_code == 200

    resp_cb = client.get("/api/v1/me/recommendations?limit=5", headers=user_headers)
    assert resp_cb.status_code == 200
    body_cb = resp_cb.get_json()
    _assert_valid_recommendation_payload(body_cb, "content_based", expect_model=True)
    returned_ids = [item["movie"]["id"] for item in body_cb["items"]]
    assert data["movies"]["dragon"] not in returned_ids  # already interacted
    assert data["movies"]["hidden"] not in returned_ids  # hidden excluded
    assert returned_ids[0] == data["movies"]["dragon_sequel"]

    # 4) Admin can also request personal recommendations for their own account
    resp_admin = client.get("/api/v1/me/recommendations?limit=3", headers=admin_headers)
    assert resp_admin.status_code == 200
    assert resp_admin.get_json()["strategy"] in {"content_based", "genre_fallback", "popular_fallback"}


def test_similar_movies_public_content_based_and_hidden_protection(app, client):
    data = _seed_ai_catalog(app)

    # Invalid UUID -> 400
    resp_bad_uuid = client.get("/api/v1/movies/not-a-uuid/similar")
    assert_problem_details(resp_bad_uuid, 400, "BAD_REQUEST")

    # Non-existent UUID -> 404
    resp_missing = client.get(f"/api/v1/movies/{uuid.uuid4()}/similar")
    assert_problem_details(resp_missing, 404, "NOT_FOUND")

    # Hidden movie -> 404
    resp_hidden = client.get(f"/api/v1/movies/{data['movies']['hidden']}/similar")
    assert_problem_details(resp_hidden, 404, "NOT_FOUND")

    # Invalid limit -> 422 / 400
    assert_problem_details(
        client.get(f"/api/v1/movies/{data['movies']['dragon']}/similar?limit=99"),
        422,
        "VALIDATION_ERROR",
    )
    assert_problem_details(
        client.get(f"/api/v1/movies/{data['movies']['dragon']}/similar?limit=xyz"),
        400,
        "BAD_REQUEST",
    )

    # Public call succeeds without Authorization header
    resp = client.get(f"/api/v1/movies/{data['movies']['dragon']}/similar?limit=5")
    assert resp.status_code == 200
    body = resp.get_json()
    _assert_valid_recommendation_payload(body, "content_based", expect_model=True)
    returned_ids = [item["movie"]["id"] for item in body["items"]]
    assert data["movies"]["dragon"] not in returned_ids
    assert data["movies"]["hidden"] not in returned_ids
    assert returned_ids[0] == data["movies"]["dragon_sequel"]


def test_similar_movies_empty_result_returns_200_genre_fallback(app, client):
    with app.app_context():
        g_only = Genre(name="Độc lập", slug="indie")
        db.session.add(g_only)
        db.session.flush()
        m_only = Movie(
            title="Solo Film",
            slug="solo-film",
            description="Only published movie in catalog.",
            release_date=date(2024, 1, 1),
            duration_seconds=600,
            poster_url="https://cdn.mnp.local/posters/solo.jpg",
            is_published=True,
            director="Solo Director",
            cast=["Solo Actor"],
            genres=[g_only],
        )
        db.session.add(m_only)
        db.session.commit()
        solo_id = str(m_only.id)

    resp = client.get(f"/api/v1/movies/{solo_id}/similar")
    assert resp.status_code == 200
    body = resp.get_json()
    _assert_valid_recommendation_payload(body, "genre_fallback", expect_model=False)
    assert body["items"] == []
