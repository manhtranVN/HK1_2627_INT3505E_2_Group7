"""End-to-End happy path, negative 4xx RFC 7807 matrix, and cross-user anti-IDOR QA suite."""

from __future__ import annotations

import uuid
from datetime import date

from app.extensions import db
from app.models import Genre, Movie
from conftest import assert_problem_details


def _register_and_headers(client, email: str, display_name: str, password: str = "StrongPass123!"):
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "displayName": display_name},
    )
    assert resp.status_code == 201
    token = resp.get_json()["accessToken"]
    return resp.get_json()["user"], {"Authorization": f"Bearer {token}"}


def test_full_e2e_user_journey_from_register_to_recommendations(client, seeded_catalog):
    # 1. Register new user
    reg_resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "e2e.viewer@example.com",
            "password": "ViewerPass123!",
            "displayName": "E2E Viewer",
        },
    )
    assert reg_resp.status_code == 201
    assert reg_resp.headers["Location"] == "/api/v1/auth/me"

    # 2. Login and obtain JWT
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "e2e.viewer@example.com", "password": "ViewerPass123!"},
    )
    assert login_resp.status_code == 200
    headers = {"Authorization": f"Bearer {login_resp.get_json()['accessToken']}"}

    # 3. Browse catalog by genre
    browse_resp = client.get("/api/v1/movies?genre=animation")
    assert browse_resp.status_code == 200
    movies = browse_resp.get_json()["items"]
    assert len(movies) == 2
    sintel_id = seeded_catalog["movies"]["sintel"]
    bunny_id = seeded_catalog["movies"]["bunny"]

    # 4. Save preferred genres -> cold-start genre_fallback
    pref_resp = client.put(
        "/api/v1/me/preferences/genres",
        json={"genreIds": [seeded_catalog["genres"]["animation"]]},
        headers=headers,
    )
    assert pref_resp.status_code == 200

    rec_cold = client.get("/api/v1/me/recommendations?limit=5", headers=headers)
    assert rec_cold.status_code == 200
    assert rec_cold.get_json()["strategy"] == "genre_fallback"
    assert rec_cold.get_json()["modelVersion"] is None

    # 5. Favorite (idempotent 201 -> 200) and rate Sintel
    fav1 = client.put(f"/api/v1/me/favorites/{sintel_id}", headers=headers)
    assert fav1.status_code == 201
    created_at_first = fav1.get_json()["createdAt"]

    fav2 = client.put(f"/api/v1/me/favorites/{sintel_id}", headers=headers)
    assert fav2.status_code == 200
    assert fav2.get_json()["createdAt"] == created_at_first

    rate_resp = client.put(
        f"/api/v1/me/ratings/{sintel_id}",
        json={"score": 5.0},
        headers=headers,
    )
    assert rate_resp.status_code == 200

    # 6. Personalized content_based recommendations + similar movies + detail view
    rec_warm = client.get("/api/v1/me/recommendations?limit=5", headers=headers)
    assert rec_warm.status_code == 200
    warm_body = rec_warm.get_json()
    assert warm_body["strategy"] == "content_based"
    assert warm_body["modelVersion"] == "1.0.0"
    assert [item["movie"]["id"] for item in warm_body["items"]] == [bunny_id]

    sim_resp = client.get(f"/api/v1/movies/{sintel_id}/similar?limit=5")
    assert sim_resp.status_code == 200
    assert [item["movie"]["id"] for item in sim_resp.get_json()["items"]] == [bunny_id]

    detail_resp = client.get(f"/api/v1/movies/{bunny_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.get_json()["id"] == bunny_id


def test_negative_rfc7807_matrix_400_401_403_404_409_422(
    client, regular_user, admin_user, seeded_catalog
):
    _, user_headers = regular_user
    _, admin_headers = admin_user
    sintel_id = seeded_catalog["movies"]["sintel"]
    hidden_id = seeded_catalog["movies"]["hidden"]

    # 400 Bad Request: invalid UUID & invalid integer query
    assert_problem_details(client.get("/api/v1/movies/bad-uuid"), 400, "BAD_REQUEST")
    assert_problem_details(client.get("/api/v1/movies/bad-uuid/similar"), 400, "BAD_REQUEST")
    assert_problem_details(
        client.put("/api/v1/me/favorites/bad-uuid", headers=user_headers),
        400,
        "BAD_REQUEST",
    )
    assert_problem_details(
        client.get("/api/v1/me/recommendations?limit=notanint", headers=user_headers),
        400,
        "BAD_REQUEST",
    )

    # 401 Unauthorized: missing JWT on protected routes
    assert_problem_details(client.get("/api/v1/auth/me"), 401, "UNAUTHORIZED")
    assert_problem_details(client.get("/api/v1/me/favorites"), 401, "UNAUTHORIZED")
    assert_problem_details(client.get("/api/v1/me/recommendations"), 401, "UNAUTHORIZED")

    # 403 Forbidden: regular user calling Admin endpoints
    assert_problem_details(
        client.post("/api/v1/genres", json={"name": "Action", "slug": "action"}, headers=user_headers),
        403,
        "FORBIDDEN",
    )
    assert_problem_details(
        client.delete(f"/api/v1/movies/{sintel_id}", headers=user_headers),
        403,
        "FORBIDDEN",
    )

    # 404 Not Found: hidden movie masked from guest and regular user
    assert_problem_details(client.get(f"/api/v1/movies/{hidden_id}"), 404, "NOT_FOUND")
    assert_problem_details(client.get(f"/api/v1/movies/{hidden_id}/similar"), 404, "NOT_FOUND")
    assert_problem_details(
        client.put(f"/api/v1/me/favorites/{hidden_id}", headers=user_headers),
        404,
        "NOT_FOUND",
    )
    assert_problem_details(client.get(f"/api/v1/movies/{uuid.uuid4()}"), 404, "NOT_FOUND")

    # 409 Conflict: duplicate email and duplicate genre slug
    assert_problem_details(
        client.post(
            "/api/v1/auth/register",
            json={"email": "user@example.com", "password": "UserPass123!", "displayName": "Dup"},
        ),
        409,
        "EMAIL_ALREADY_EXISTS",
    )
    assert_problem_details(
        client.post(
            "/api/v1/genres",
            json={"name": "Hoạt hình 2", "slug": "animation"},
            headers=admin_headers,
        ),
        409,
        "SLUG_ALREADY_EXISTS",
    )

    # 422 Unprocessable Entity: invalid score step, invalid recommendation limit, invalid progress
    assert_problem_details(
        client.put(f"/api/v1/me/ratings/{sintel_id}", json={"score": 4.7}, headers=user_headers),
        422,
        "VALIDATION_ERROR",
    )
    assert_problem_details(
        client.get("/api/v1/me/recommendations?limit=0", headers=user_headers),
        422,
        "VALIDATION_ERROR",
    )
    assert_problem_details(
        client.put(
            f"/api/v1/me/watch-progress/{sintel_id}",
            json={"positionSeconds": 99999, "completed": False},
            headers=user_headers,
        ),
        422,
        "VALIDATION_ERROR",
    )


def test_cross_user_anti_idor_isolation_including_recommendations(app, client):
    with app.app_context():
        g_anim = Genre(name="Hoạt hình", slug="animation")
        g_scifi = Genre(name="Khoa học viễn tưởng", slug="sci-fi")
        db.session.add_all([g_anim, g_scifi])
        db.session.flush()
        m_anim = Movie(
            title="Anim Film",
            slug="anim-film",
            description="Cartoon adventure",
            release_date=date(2020, 1, 1),
            duration_seconds=600,
            poster_url="https://cdn.mnp.local/posters/anim.jpg",
            is_published=True,
            director="Dir A",
            cast=["Actor A"],
            genres=[g_anim],
        )
        m_scifi = Movie(
            title="SciFi Film",
            slug="scifi-film",
            description="Space exploration",
            release_date=date(2021, 1, 1),
            duration_seconds=600,
            poster_url="https://cdn.mnp.local/posters/scifi.jpg",
            is_published=True,
            director="Dir B",
            cast=["Actor B"],
            genres=[g_scifi],
        )
        db.session.add_all([m_anim, m_scifi])
        db.session.commit()
        anim_genre_id, scifi_genre_id = str(g_anim.id), str(g_scifi.id)
        anim_movie_id, scifi_movie_id = str(m_anim.id), str(m_scifi.id)

    _, headers_a = _register_and_headers(client, "alice.qa@example.com", "Alice QA")
    _, headers_b = _register_and_headers(client, "bob.qa@example.com", "Bob QA")

    # Alice chooses animation + favorites Anim Film
    assert client.put("/api/v1/me/preferences/genres", json={"genreIds": [anim_genre_id]}, headers=headers_a).status_code == 200
    assert client.put(f"/api/v1/me/favorites/{anim_movie_id}", headers=headers_a).status_code == 201

    # Bob chooses sci-fi only (no favorites)
    assert client.put("/api/v1/me/preferences/genres", json={"genreIds": [scifi_genre_id]}, headers=headers_b).status_code == 200

    # Verify strict isolation: Bob has 0 favorites and gets SciFi Film via genre_fallback
    bob_favs = client.get("/api/v1/me/favorites", headers=headers_b).get_json()
    assert bob_favs["items"] == []

    bob_recs = client.get("/api/v1/me/recommendations", headers=headers_b).get_json()
    assert bob_recs["strategy"] == "genre_fallback"
    assert [item["movie"]["id"] for item in bob_recs["items"]] == [scifi_movie_id]

    # Alice deleting Bob's non-existent favorite has no effect and does not expose Bob's state
    assert client.delete(f"/api/v1/me/favorites/{scifi_movie_id}", headers=headers_a).status_code == 204
    alice_favs = client.get("/api/v1/me/favorites", headers=headers_a).get_json()
    assert [item["movie"]["id"] for item in alice_favs["items"]] == [anim_movie_id]
