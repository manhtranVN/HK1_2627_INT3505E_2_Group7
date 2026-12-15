"""Tests for v1->v2 API lifecycle headers, cursor pagination, and breaking schema changes."""

from __future__ import annotations

from conftest import assert_problem_details


def test_v1_movies_emit_rfc8594_deprecation_headers(client, seeded_catalog):
    sintel_id = seeded_catalog["movies"]["sintel"]

    list_resp = client.get("/api/v1/movies")
    assert list_resp.status_code == 200
    assert list_resp.headers["Deprecation"] == "true"
    assert "2027" in list_resp.headers["Sunset"]
    assert list_resp.headers["Link"] == '</api/v2/movies>; rel="successor-version"'

    detail_resp = client.get(f"/api/v1/movies/{sintel_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.headers["Deprecation"] == "true"
    assert detail_resp.headers["Link"] == f'</api/v2/movies/{sintel_id}>; rel="successor-version"'


def test_v2_movies_list_cursor_pagination_and_nested_rating(client, seeded_catalog):
    page1 = client.get("/api/v2/movies?limit=1&sortBy=title&sortOrder=asc")
    assert page1.status_code == 200
    b1 = page1.get_json()
    assert b1["apiVersion"] == "2.0.0"
    assert "meta" not in b1
    assert b1["pagination"] == {
        "cursor": "1",
        "limit": 1,
        "nextCursor": "2",
        "hasMore": True,
        "totalItems": 2,
    }
    assert b1["items"][0]["rating"] == {"average": 0.0, "count": 0}
    assert b1["items"][0]["playback"] == {"hasVideo": False, "rangeSupported": True}
    assert "averageRating" not in b1["items"][0]
    assert "hasVideo" not in b1["items"][0]

    page2 = client.get("/api/v2/movies?limit=1&cursor=2&sortBy=title&sortOrder=asc")
    assert page2.status_code == 200
    b2 = page2.get_json()
    assert b2["pagination"]["cursor"] == "2"
    assert b2["pagination"]["nextCursor"] is None
    assert b2["pagination"]["hasMore"] is False
    assert b2["items"][0]["slug"] == "sintel-2010"


def test_v2_movies_cursor_validation_and_detail_breaking_shape(client, seeded_catalog, admin_user):
    _, admin_headers = admin_user
    sintel_id = seeded_catalog["movies"]["sintel"]
    hidden_id = seeded_catalog["movies"]["hidden"]

    detail = client.get(f"/api/v2/movies/{sintel_id}")
    assert detail.status_code == 200
    body = detail.get_json()
    assert body["apiVersion"] == "2.0.0"
    assert body["playback"] == {
        "hasVideo": True,
        "rangeSupported": True,
        "streamUrl": "http://localhost:5000/media/sintel-sample.mp4",
    }
    # Breaking changes vs v1: flat fields removed from root
    assert "streamUrl" not in body
    assert "averageRating" not in body

    assert_problem_details(client.get(f"/api/v2/movies/{hidden_id}"), 404, "NOT_FOUND")
    assert client.get(f"/api/v2/movies/{hidden_id}?includeHidden=true", headers=admin_headers).status_code == 200
    assert_problem_details(client.get("/api/v2/movies?cursor=0"), 422, "VALIDATION_ERROR")
    assert_problem_details(client.get("/api/v2/movies?cursor=abc"), 400, "BAD_REQUEST")
