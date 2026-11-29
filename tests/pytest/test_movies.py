"""Tests for Movies Catalog & Admin CRUD (`GET/POST /movies`, `GET/PATCH/DELETE /movies/{movieId}`)."""

from __future__ import annotations

import uuid

from conftest import assert_problem_details


def test_list_movies_filter_sort_and_hidden_masking(client, seeded_catalog, regular_user, admin_user):
    _, user_headers = regular_user
    _, admin_headers = admin_user

    guest_list = client.get("/api/v1/movies?includeHidden=true")
    assert guest_list.status_code == 200
    body = guest_list.get_json()
    assert body["meta"]["totalItems"] == 2
    slugs = {m["slug"] for m in body["items"]}
    assert slugs == {"sintel-2010", "big-buck-bunny-2008"}

    user_list = client.get("/api/v1/movies?includeHidden=true", headers=user_headers)
    assert user_list.status_code == 200
    assert user_list.get_json()["meta"]["totalItems"] == 2

    admin_list = client.get("/api/v1/movies?includeHidden=true", headers=admin_headers)
    assert admin_list.status_code == 200
    assert admin_list.get_json()["meta"]["totalItems"] == 3

    by_year = client.get("/api/v1/movies?year=2010&q=Colin&genre=animation&sortBy=averageRating&sortOrder=desc")
    assert by_year.status_code == 200
    y_items = by_year.get_json()["items"]
    assert len(y_items) == 1
    assert y_items[0]["slug"] == "sintel-2010"
    assert y_items[0]["durationMinutes"] == 15
    assert y_items[0]["averageRating"] == 4.5
    assert y_items[0]["ratingCount"] == 1
    assert y_items[0]["hasVideo"] is True


def test_get_movie_detail_and_hidden_protection(client, seeded_catalog, regular_user, admin_user):
    _, user_headers = regular_user
    _, admin_headers = admin_user
    sintel_id = seeded_catalog["movies"]["sintel"]
    bunny_id = seeded_catalog["movies"]["bunny"]
    hidden_id = seeded_catalog["movies"]["hidden"]

    detail_sintel = client.get(f"/api/v1/movies/{sintel_id}")
    assert detail_sintel.status_code == 200
    sd = detail_sintel.get_json()
    assert sd["streamUrl"] == "https://cdn.mnp.local/videos/sintel-sample.mp4"
    assert sd["hasVideo"] is True
    assert "video_path" not in sd

    detail_bunny = client.get(f"/api/v1/movies/{bunny_id}")
    assert detail_bunny.status_code == 200
    assert detail_bunny.get_json()["hasVideo"] is False
    assert "streamUrl" not in detail_bunny.get_json()

    assert_problem_details(client.get(f"/api/v1/movies/{hidden_id}"), 404, "NOT_FOUND")
    assert_problem_details(client.get(f"/api/v1/movies/{hidden_id}", headers=user_headers), 404, "NOT_FOUND")
    assert_problem_details(client.get(f"/api/v1/movies/{hidden_id}?includeHidden=true", headers=user_headers), 404, "NOT_FOUND")

    admin_hidden = client.get(f"/api/v1/movies/{hidden_id}?includeHidden=true", headers=admin_headers)
    assert admin_hidden.status_code == 200
    assert admin_hidden.get_json()["status"] == "hidden"

    bad_uuid = client.get("/api/v1/movies/not-a-uuid")
    assert_problem_details(bad_uuid, 400, "BAD_REQUEST")

    missing = client.get(f"/api/v1/movies/{uuid.uuid4()}")
    assert_problem_details(missing, 404, "NOT_FOUND")


def test_admin_create_patch_and_soft_delete_movie(client, seeded_catalog, regular_user, admin_user):
    _, user_headers = regular_user
    _, admin_headers = admin_user
    anim_id = seeded_catalog["genres"]["animation"]

    payload = {
        "title": "Tears of Steel",
        "slug": "tears-of-steel-2012",
        "overview": "Nhóm chiến binh khoa học viễn tưởng tại Amsterdam.",
        "releaseYear": 2012,
        "durationMinutes": 12,
        "posterUrl": "https://cdn.mnp.local/posters/tos.jpg",
        "streamUrl": "https://cdn.mnp.local/videos/tos.mp4",
        "director": "Ian Hubert",
        "cast": ["Derek de Lint", "Sergio Hasselbaink"],
        "genreIds": [anim_id],
        "tmdbId": 135825,
        "status": "published",
    }

    assert_problem_details(client.post("/api/v1/movies", json=payload), 401, "UNAUTHORIZED")
    assert_problem_details(client.post("/api/v1/movies", json=payload, headers=user_headers), 403, "FORBIDDEN")

    created = client.post("/api/v1/movies", json=payload, headers=admin_headers)
    assert created.status_code == 201
    created_body = created.get_json()
    movie_id = created_body["id"]
    assert created.headers["Location"] == f"/api/v1/movies/{movie_id}"
    assert created_body["releaseYear"] == 2012
    assert created_body["genres"][0]["slug"] == "animation"

    dup_slug = client.post("/api/v1/movies", json=payload, headers=admin_headers)
    assert_problem_details(dup_slug, 409, "SLUG_ALREADY_EXISTS")

    empty_patch = client.patch(f"/api/v1/movies/{movie_id}", json={}, headers=admin_headers)
    assert_problem_details(empty_patch, 422, "VALIDATION_ERROR")

    patched = client.patch(
        f"/api/v1/movies/{movie_id}",
        json={"overview": "Mô tả đã được cập nhật.", "durationMinutes": 13},
        headers=admin_headers,
    )
    assert patched.status_code == 200
    assert patched.get_json()["overview"] == "Mô tả đã được cập nhật."
    assert patched.get_json()["durationMinutes"] == 13

    deleted = client.delete(f"/api/v1/movies/{movie_id}", headers=admin_headers)
    assert deleted.status_code == 204
    assert deleted.data == b""

    # After soft delete, public/user sees 404 while admin with includeHidden sees hidden
    assert_problem_details(client.get(f"/api/v1/movies/{movie_id}"), 404, "NOT_FOUND")
    hidden_view = client.get(f"/api/v1/movies/{movie_id}?includeHidden=true", headers=admin_headers)
    assert hidden_view.status_code == 200
    assert hidden_view.get_json()["status"] == "hidden"


def test_list_movies_query_validation_errors(client):
    resp_400 = client.get("/api/v1/movies?page=abc")
    assert_problem_details(resp_400, 400, "BAD_REQUEST")

    resp_422 = client.get("/api/v1/movies?page=0&limit=500&year=1800&sortBy=invalid")
    body = assert_problem_details(resp_422, 422, "VALIDATION_ERROR")
    assert {e["field"] for e in body["errors"]} == {"page", "limit", "year", "sortBy"}
