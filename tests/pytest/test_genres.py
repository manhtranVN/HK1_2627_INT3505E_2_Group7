"""Tests for Genres endpoints (`GET /genres`, `POST /genres`)."""

from __future__ import annotations

from conftest import assert_problem_details


def test_list_and_create_genre_rbac_and_conflict(client, regular_user, admin_user):
    _, user_headers = regular_user
    _, admin_headers = admin_user

    empty_list = client.get("/api/v1/genres")
    assert empty_list.status_code == 200
    assert empty_list.get_json() == {"items": [], "total": 0}

    unauth = client.post("/api/v1/genres", json={"name": "Action", "slug": "action"})
    assert_problem_details(unauth, 401, "UNAUTHORIZED")

    forbid = client.post("/api/v1/genres", json={"name": "Action", "slug": "action"}, headers=user_headers)
    assert_problem_details(forbid, 403, "FORBIDDEN")

    bad_slug = client.post(
        "/api/v1/genres",
        json={"name": "Action Movies", "slug": "Action Movies!"},
        headers=admin_headers,
    )
    assert_problem_details(bad_slug, 422, "VALIDATION_ERROR")

    created = client.post(
        "/api/v1/genres",
        json={"name": "Hành động", "slug": "action"},
        headers=admin_headers,
    )
    assert created.status_code == 201
    assert created.headers["Location"] == "/api/v1/genres?slug=action"
    assert created.get_json()["slug"] == "action"

    dup_slug = client.post(
        "/api/v1/genres",
        json={"name": "Hành động 2", "slug": "action"},
        headers=admin_headers,
    )
    assert_problem_details(dup_slug, 409, "SLUG_ALREADY_EXISTS")

    dup_name = client.post(
        "/api/v1/genres",
        json={"name": "Hành động", "slug": "action-alt"},
        headers=admin_headers,
    )
    assert_problem_details(dup_name, 409, "CONFLICT")

    listed = client.get("/api/v1/genres")
    assert listed.status_code == 200
    assert listed.get_json()["total"] == 1
