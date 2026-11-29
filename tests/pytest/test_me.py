"""Tests for all 8 `/api/v1/me/*` personal interaction endpoints (idempotency, validation, anti-IDOR)."""

from __future__ import annotations

import time
import uuid

import pytest

from app.extensions import db
from app.models import Favorite, User
from app.security import hash_password, issue_access_token
from conftest import assert_problem_details


@pytest.fixture()
def second_user(app) -> tuple[User, dict[str, str]]:
    with app.app_context():
        user = User(
            email="second.user@example.com",
            password_hash=hash_password("SecondPass123!"),
            display_name="Second User",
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


def test_all_me_endpoints_require_jwt(client, seeded_catalog):
    sintel_id = seeded_catalog["movies"]["sintel"]
    anim_id = seeded_catalog["genres"]["animation"]

    assert_problem_details(client.get("/api/v1/me/favorites"), 401, "UNAUTHORIZED")
    assert_problem_details(client.put(f"/api/v1/me/favorites/{sintel_id}"), 401, "UNAUTHORIZED")
    assert_problem_details(client.delete(f"/api/v1/me/favorites/{sintel_id}"), 401, "UNAUTHORIZED")
    assert_problem_details(client.put(f"/api/v1/me/ratings/{sintel_id}", json={"score": 4.5}), 401, "UNAUTHORIZED")
    assert_problem_details(client.get("/api/v1/me/watch-progress"), 401, "UNAUTHORIZED")
    assert_problem_details(
        client.put(f"/api/v1/me/watch-progress/{sintel_id}", json={"positionSeconds": 100, "completed": False}),
        401,
        "UNAUTHORIZED",
    )
    assert_problem_details(client.get("/api/v1/me/preferences/genres"), 401, "UNAUTHORIZED")
    assert_problem_details(
        client.put("/api/v1/me/preferences/genres", json={"genreIds": [anim_id]}),
        401,
        "UNAUTHORIZED",
    )


def test_favorites_idempotent_put_list_hidden_exclusion_and_delete(
    client, app, seeded_catalog, regular_user, admin_user
):
    user, user_headers = regular_user
    _, admin_headers = admin_user
    sintel_id = seeded_catalog["movies"]["sintel"]
    bunny_id = seeded_catalog["movies"]["bunny"]
    hidden_id = seeded_catalog["movies"]["hidden"]

    # Bad UUID -> 400
    assert_problem_details(client.put("/api/v1/me/favorites/not-a-uuid", headers=user_headers), 400, "BAD_REQUEST")
    assert_problem_details(client.delete("/api/v1/me/favorites/not-a-uuid", headers=user_headers), 400, "BAD_REQUEST")

    # Hidden or nonexistent movie -> 404 on PUT
    assert_problem_details(client.put(f"/api/v1/me/favorites/{hidden_id}", headers=user_headers), 404, "NOT_FOUND")
    assert_problem_details(client.put(f"/api/v1/me/favorites/{uuid.uuid4()}", headers=user_headers), 404, "NOT_FOUND")

    # First PUT -> 201 + Location
    first = client.put(f"/api/v1/me/favorites/{sintel_id}", headers=user_headers)
    assert first.status_code == 201
    assert first.headers["Location"] == f"/api/v1/me/favorites/{sintel_id}"
    first_body = first.get_json()
    assert first_body["movieId"] == sintel_id
    assert first_body["movie"]["slug"] == "sintel-2010"
    assert first_body["movie"]["averageRating"] == 4.5
    assert first_body["movie"]["ratingCount"] == 1
    first_created_at = first_body["createdAt"]

    # Repeated PUT -> 200, identical createdAt, still 1 DB row
    time.sleep(0.02)
    second = client.put(f"/api/v1/me/favorites/{sintel_id}", headers=user_headers)
    assert second.status_code == 200
    assert "Location" not in second.headers
    second_body = second.get_json()
    assert second_body["createdAt"] == first_created_at

    with app.app_context():
        assert db.session.query(Favorite).filter_by(user_id=user.id).count() == 1

    # Add second favorite later -> newest appears first (createdAt DESC)
    time.sleep(0.02)
    add_bunny = client.put(f"/api/v1/me/favorites/{bunny_id}", headers=user_headers)
    assert add_bunny.status_code == 201

    listed = client.get("/api/v1/me/favorites?page=1&limit=10", headers=user_headers)
    assert listed.status_code == 200
    list_body = listed.get_json()
    assert list_body["meta"]["totalItems"] == 2
    assert [item["movieId"] for item in list_body["items"]] == [bunny_id, sintel_id]

    # Soft-deleting Bunny hides it from GET /me/favorites AND reduces pagination totals
    assert client.delete(f"/api/v1/movies/{bunny_id}", headers=admin_headers).status_code == 204
    listed_after_hide = client.get("/api/v1/me/favorites", headers=user_headers)
    assert listed_after_hide.status_code == 200
    assert listed_after_hide.get_json()["meta"]["totalItems"] == 1
    assert [item["movieId"] for item in listed_after_hide.get_json()["items"]] == [sintel_id]

    # Invalid pagination query -> 400
    assert_problem_details(client.get("/api/v1/me/favorites?page=abc", headers=user_headers), 400, "BAD_REQUEST")
    assert_problem_details(client.get("/api/v1/me/favorites?page=0", headers=user_headers), 400, "BAD_REQUEST")
    assert_problem_details(client.get("/api/v1/me/favorites?limit=101", headers=user_headers), 400, "BAD_REQUEST")

    # DELETE favorite -> 204 when present, when already absent, and for hidden/nonexistent movie
    del1 = client.delete(f"/api/v1/me/favorites/{sintel_id}", headers=user_headers)
    assert del1.status_code == 204
    assert del1.data == b""

    del_again = client.delete(f"/api/v1/me/favorites/{sintel_id}", headers=user_headers)
    assert del_again.status_code == 204

    del_hidden = client.delete(f"/api/v1/me/favorites/{hidden_id}", headers=user_headers)
    assert del_hidden.status_code == 204

    del_missing = client.delete(f"/api/v1/me/favorites/{uuid.uuid4()}", headers=user_headers)
    assert del_missing.status_code == 204

    empty = client.get("/api/v1/me/favorites", headers=user_headers)
    assert empty.get_json()["meta"]["totalItems"] == 0


def test_ratings_upsert_noop_validation_and_movie_aggregation(
    client, seeded_catalog, regular_user, second_user
):
    _, user1_headers = regular_user
    _, user2_headers = second_user
    sintel_id = seeded_catalog["movies"]["sintel"]
    bunny_id = seeded_catalog["movies"]["bunny"]
    hidden_id = seeded_catalog["movies"]["hidden"]

    # Create rating for Bunny (user1)
    r1 = client.put(f"/api/v1/me/ratings/{bunny_id}", json={"score": 3.5}, headers=user1_headers)
    assert r1.status_code == 200
    r1_body = r1.get_json()
    assert r1_body["movieId"] == bunny_id
    assert r1_body["score"] == 3.5
    ts1 = r1_body["updatedAt"]

    # Same score repeat -> no-op preserving updatedAt
    time.sleep(0.02)
    r1_repeat = client.put(f"/api/v1/me/ratings/{bunny_id}", json={"score": 3.5}, headers=user1_headers)
    assert r1_repeat.status_code == 200
    assert r1_repeat.get_json()["updatedAt"] == ts1

    # Different score -> replaces score and updates updatedAt
    time.sleep(0.02)
    r1_update = client.put(f"/api/v1/me/ratings/{bunny_id}", json={"score": 5}, headers=user1_headers)
    assert r1_update.status_code == 200
    assert r1_update.get_json()["score"] == 5.0
    assert r1_update.get_json()["updatedAt"] != ts1

    # User2 also rates Bunny 4.0 -> GET /movies/{bunnyId} reflects avg=4.5, count=2
    r2 = client.put(f"/api/v1/me/ratings/{bunny_id}", json={"score": 4.0}, headers=user2_headers)
    assert r2.status_code == 200
    detail = client.get(f"/api/v1/movies/{bunny_id}")
    assert detail.status_code == 200
    assert detail.get_json()["averageRating"] == 4.5
    assert detail.get_json()["ratingCount"] == 2

    # Negative validation cases (422 RFC 7807)
    for bad_score in (4.7, 0.5, 5.5, 0, -1, "4.5", True):
        resp = client.put(f"/api/v1/me/ratings/{sintel_id}", json={"score": bad_score}, headers=user1_headers)
        body = assert_problem_details(resp, 422, "VALIDATION_ERROR")
        assert any(e["field"] == "score" for e in body["errors"])

    # Missing body / malformed JSON -> 400
    assert_problem_details(client.put(f"/api/v1/me/ratings/{sintel_id}", headers=user1_headers), 400, "BAD_REQUEST")

    # Hidden / unknown movie -> 404
    assert_problem_details(
        client.put(f"/api/v1/me/ratings/{hidden_id}", json={"score": 4.0}, headers=user1_headers),
        404,
        "NOT_FOUND",
    )
    assert_problem_details(
        client.put(f"/api/v1/me/ratings/{uuid.uuid4()}", json={"score": 4.0}, headers=user1_headers),
        404,
        "NOT_FOUND",
    )


def test_watch_progress_bounds_continue_watching_and_video_requirement(
    client, seeded_catalog, regular_user
):
    _, user_headers = regular_user
    sintel_id = seeded_catalog["movies"]["sintel"]  # duration_seconds=888, video_path='sintel-sample.mp4'
    bunny_id = seeded_catalog["movies"]["bunny"]  # video_path=None
    hidden_id = seeded_catalog["movies"]["hidden"]

    # Movie without video_path or hidden -> 404
    assert_problem_details(
        client.put(
            f"/api/v1/me/watch-progress/{bunny_id}",
            json={"positionSeconds": 100, "completed": False},
            headers=user_headers,
        ),
        404,
        "NOT_FOUND",
    )
    assert_problem_details(
        client.put(
            f"/api/v1/me/watch-progress/{hidden_id}",
            json={"positionSeconds": 100, "completed": False},
            headers=user_headers,
        ),
        404,
        "NOT_FOUND",
    )

    # Cross-table upper bound: positionSeconds > movies.duration_seconds (888) -> 422
    over_bound = client.put(
        f"/api/v1/me/watch-progress/{sintel_id}",
        json={"positionSeconds": 889, "completed": False},
        headers=user_headers,
    )
    body_over = assert_problem_details(over_bound, 422, "VALIDATION_ERROR")
    assert body_over["errors"][0]["field"] == "positionSeconds"

    # Negative positionSeconds or missing completed -> 422
    assert_problem_details(
        client.put(
            f"/api/v1/me/watch-progress/{sintel_id}",
            json={"positionSeconds": -1, "completed": False},
            headers=user_headers,
        ),
        422,
        "VALIDATION_ERROR",
    )
    assert_problem_details(
        client.put(
            f"/api/v1/me/watch-progress/{sintel_id}",
            json={"positionSeconds": 100},
            headers=user_headers,
        ),
        422,
        "VALIDATION_ERROR",
    )

    # Valid create -> 200 and appears in Continue Watching
    p1 = client.put(
        f"/api/v1/me/watch-progress/{sintel_id}",
        json={"positionSeconds": 630, "completed": False},
        headers=user_headers,
    )
    assert p1.status_code == 200
    p1_body = p1.get_json()
    assert p1_body["movieId"] == sintel_id
    assert p1_body["positionSeconds"] == 630
    assert p1_body["completed"] is False
    ts1 = p1_body["updatedAt"]

    # Same state repeat -> preserves updatedAt
    time.sleep(0.02)
    p1_repeat = client.put(
        f"/api/v1/me/watch-progress/{sintel_id}",
        json={"positionSeconds": 630, "completed": False},
        headers=user_headers,
    )
    assert p1_repeat.status_code == 200
    assert p1_repeat.get_json()["updatedAt"] == ts1

    cw = client.get("/api/v1/me/watch-progress", headers=user_headers)
    assert cw.status_code == 200
    cw_body = cw.get_json()
    assert cw_body["meta"]["totalItems"] == 1
    assert cw_body["items"][0]["positionSeconds"] == 630
    assert cw_body["items"][0]["movie"]["slug"] == "sintel-2010"

    # Seeking backwards is allowed
    time.sleep(0.02)
    p_back = client.put(
        f"/api/v1/me/watch-progress/{sintel_id}",
        json={"positionSeconds": 120, "completed": False},
        headers=user_headers,
    )
    assert p_back.status_code == 200
    assert p_back.get_json()["positionSeconds"] == 120
    assert p_back.get_json()["updatedAt"] != ts1

    # Position 0 is excluded from Continue Watching
    assert (
        client.put(
            f"/api/v1/me/watch-progress/{sintel_id}",
            json={"positionSeconds": 0, "completed": False},
            headers=user_headers,
        ).status_code
        == 200
    )
    assert client.get("/api/v1/me/watch-progress", headers=user_headers).get_json()["meta"]["totalItems"] == 0

    # Exact duration boundary + completed=True is allowed and excluded from Continue Watching
    p_done = client.put(
        f"/api/v1/me/watch-progress/{sintel_id}",
        json={"positionSeconds": 888, "completed": True},
        headers=user_headers,
    )
    assert p_done.status_code == 200
    assert p_done.get_json()["completed"] is True
    assert client.get("/api/v1/me/watch-progress", headers=user_headers).get_json()["meta"]["totalItems"] == 0


def test_genre_preferences_atomic_replace_limits_and_rollback(client, seeded_catalog, regular_user):
    _, user_headers = regular_user
    anim_id = seeded_catalog["genres"]["animation"]
    scifi_id = seeded_catalog["genres"]["sci-fi"]
    expected_sorted = sorted([anim_id, scifi_id])

    # Empty initially
    init_resp = client.get("/api/v1/me/preferences/genres", headers=user_headers)
    assert init_resp.status_code == 200
    assert init_resp.get_json() == {"genreIds": [], "genres": []}

    # Replace with 2 genres (sent in reverse order -> returned sorted by genre UUID)
    put_resp = client.put(
        "/api/v1/me/preferences/genres",
        json={"genreIds": list(reversed(expected_sorted))},
        headers=user_headers,
    )
    assert put_resp.status_code == 200
    put_body = put_resp.get_json()
    assert put_body["genreIds"] == expected_sorted
    assert [g["id"] for g in put_body["genres"]] == expected_sorted

    # Unknown genre ID -> 404 AND zero changes applied to existing preferences!
    unknown_resp = client.put(
        "/api/v1/me/preferences/genres",
        json={"genreIds": [anim_id, str(uuid.uuid4())]},
        headers=user_headers,
    )
    assert_problem_details(unknown_resp, 404, "NOT_FOUND")
    after_fail = client.get("/api/v1/me/preferences/genres", headers=user_headers)
    assert after_fail.get_json()["genreIds"] == expected_sorted

    # Duplicate IDs -> 422
    dup_resp = client.put(
        "/api/v1/me/preferences/genres",
        json={"genreIds": [anim_id, anim_id]},
        headers=user_headers,
    )
    assert_problem_details(dup_resp, 422, "VALIDATION_ERROR")

    # More than 20 IDs -> 422
    too_many = [str(uuid.uuid4()) for _ in range(21)]
    over_resp = client.put(
        "/api/v1/me/preferences/genres",
        json={"genreIds": too_many},
        headers=user_headers,
    )
    assert_problem_details(over_resp, 422, "VALIDATION_ERROR")

    # Replace with single genre (replaces, does not append)
    replace_one = client.put(
        "/api/v1/me/preferences/genres",
        json={"genreIds": [scifi_id]},
        headers=user_headers,
    )
    assert replace_one.status_code == 200
    assert replace_one.get_json()["genreIds"] == [scifi_id]

    # Empty array clears all selections
    clear_resp = client.put(
        "/api/v1/me/preferences/genres",
        json={"genreIds": []},
        headers=user_headers,
    )
    assert clear_resp.status_code == 200
    assert clear_resp.get_json() == {"genreIds": [], "genres": []}


def test_anti_idor_isolation_between_two_users_and_admin_access(
    client, seeded_catalog, regular_user, second_user, admin_user
):
    user1, user1_headers = regular_user
    _, user2_headers = second_user
    _, admin_headers = admin_user
    sintel_id = seeded_catalog["movies"]["sintel"]
    anim_id = seeded_catalog["genres"]["animation"]
    scifi_id = seeded_catalog["genres"]["sci-fi"]

    # User1 populates personal data
    assert client.put(f"/api/v1/me/favorites/{sintel_id}", headers=user1_headers).status_code == 201
    assert (
        client.put(
            f"/api/v1/me/watch-progress/{sintel_id}",
            json={"positionSeconds": 300, "completed": False},
            headers=user1_headers,
        ).status_code
        == 200
    )
    assert (
        client.put("/api/v1/me/preferences/genres", json={"genreIds": [anim_id]}, headers=user1_headers).status_code
        == 200
    )

    # User2 trying to read User1's data via ?userId=<user1.id> only sees User2's own empty data
    u2_favs = client.get(f"/api/v1/me/favorites?userId={user1.id}", headers=user2_headers)
    assert u2_favs.status_code == 200
    assert u2_favs.get_json()["meta"]["totalItems"] == 0

    u2_cw = client.get(f"/api/v1/me/watch-progress?userId={user1.id}", headers=user2_headers)
    assert u2_cw.status_code == 200
    assert u2_cw.get_json()["meta"]["totalItems"] == 0

    # User2 trying to inject userId in JSON body -> 422 rejected, User1 untouched
    assert_problem_details(
        client.put(
            f"/api/v1/me/ratings/{sintel_id}",
            json={"score": 1.0, "userId": str(user1.id)},
            headers=user2_headers,
        ),
        422,
        "VALIDATION_ERROR",
    )
    assert_problem_details(
        client.put(
            f"/api/v1/me/watch-progress/{sintel_id}",
            json={"positionSeconds": 10, "completed": True, "userId": str(user1.id)},
            headers=user2_headers,
        ),
        422,
        "VALIDATION_ERROR",
    )
    assert_problem_details(
        client.put(
            "/api/v1/me/preferences/genres",
            json={"genreIds": [scifi_id], "userId": str(user1.id)},
            headers=user2_headers,
        ),
        422,
        "VALIDATION_ERROR",
    )

    # User2 deleting favorite does not touch User1's favorite
    assert client.delete(f"/api/v1/me/favorites/{sintel_id}", headers=user2_headers).status_code == 204
    u1_favs_after = client.get("/api/v1/me/favorites", headers=user1_headers)
    assert u1_favs_after.get_json()["meta"]["totalItems"] == 1

    # User1's preferences & progress remain intact
    assert client.get("/api/v1/me/preferences/genres", headers=user1_headers).get_json()["genreIds"] == [anim_id]
    assert client.get("/api/v1/me/watch-progress", headers=user1_headers).get_json()["items"][0]["positionSeconds"] == 300

    # Admin role can also manage its own personal `/me/*` interactions
    admin_fav = client.put(f"/api/v1/me/favorites/{sintel_id}", headers=admin_headers)
    assert admin_fav.status_code == 201
