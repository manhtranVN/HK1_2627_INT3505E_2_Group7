"""Tests for structured request/error logging, traceId correlation, redaction, and API edge cases."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import date

import pytest

from app import create_app
from app.config import Config
from app.extensions import db
from app.logging_middleware import (
    REDACTED,
    REQUEST_LOGGER_NAME,
    configure_http_logger,
    get_trace_id,
    redact_sensitive_text,
    sanitize_log_payload,
)
from app.models import Genre, Movie
from app.services.movie_service import MovieService
from conftest import assert_problem_details


def _parse_http_logs(caplog) -> list[dict]:
    parsed: list[dict] = []
    for record in caplog.records:
        if record.name == REQUEST_LOGGER_NAME:
            parsed.append(json.loads(record.getMessage()))
    return parsed


# ---------------------------------------------------------------------------
# 1. Structured Request & Error Logging + RFC 7807 traceId Correlation
# ---------------------------------------------------------------------------


def test_structured_logging_emits_required_fields_and_header_for_success(client, caplog):
    with caplog.at_level(logging.INFO, logger=REQUEST_LOGGER_NAME):
        resp = client.get("/api/v1/health")

    assert resp.status_code == 200
    header_trace_id = resp.headers.get("X-Trace-Id")
    assert header_trace_id is not None
    uuid.UUID(header_trace_id)

    logs = _parse_http_logs(caplog)
    assert len(logs) == 1
    entry = logs[0]
    assert entry["event"] == "http_request"
    assert entry["level"] == "INFO"
    assert entry["method"] == "GET"
    assert entry["path"] == "/api/v1/health"
    assert entry["status"] == 200
    assert isinstance(entry["duration_ms"], (int, float))
    assert entry["duration_ms"] >= 0
    assert entry["traceId"] == header_trace_id
    assert "errorCode" not in entry


def test_structured_logging_trace_id_reuse_and_injection_rejection(client, caplog):
    valid_uuid = str(uuid.uuid4())
    with caplog.at_level(logging.INFO, logger=REQUEST_LOGGER_NAME):
        resp_valid = client.get("/api/v1/health", headers={"X-Trace-Id": valid_uuid})
        resp_invalid = client.get("/api/v1/health", headers={"X-Trace-Id": "not-a-valid-uuid;drop-table"})

    assert resp_valid.headers["X-Trace-Id"] == valid_uuid
    assert resp_invalid.headers["X-Trace-Id"] != "not-a-valid-uuid;drop-table"
    uuid.UUID(resp_invalid.headers["X-Trace-Id"])

    logs = _parse_http_logs(caplog)
    assert logs[0]["traceId"] == valid_uuid
    assert logs[1]["traceId"] == resp_invalid.headers["X-Trace-Id"]


def test_structured_logging_trace_id_matches_rfc7807_across_4xx_errors(
    client, regular_user, seeded_catalog, caplog
):
    _, user_headers = regular_user
    sintel_id = seeded_catalog["movies"]["sintel"]
    hidden_id = seeded_catalog["movies"]["hidden"]

    cases = [
        ("GET", "/api/v1/auth/me", {}, 401, "UNAUTHORIZED"),
        (
            "POST",
            "/api/v1/genres",
            {"json": {"name": "Blocked", "slug": "blocked"}, "headers": user_headers},
            403,
            "FORBIDDEN",
        ),
        ("GET", f"/api/v1/movies/{hidden_id}", {"headers": user_headers}, 404, "NOT_FOUND"),
        ("PATCH", f"/api/v1/me/favorites/{sintel_id}", {"headers": user_headers}, 405, "BAD_REQUEST"),
        (
            "POST",
            "/api/v1/auth/login",
            {"data": '{"email":"user@example.com","password":"UserPass123!"}', "content_type": "text/plain"},
            415,
            "BAD_REQUEST",
        ),
        (
            "PUT",
            f"/api/v1/me/ratings/{sintel_id}",
            {"json": {"score": 4.7}, "headers": user_headers},
            422,
            "VALIDATION_ERROR",
        ),
    ]

    for method, path, kwargs, expected_status, expected_code in cases:
        caplog.clear()
        with caplog.at_level(logging.INFO, logger=REQUEST_LOGGER_NAME):
            resp = client.open(path, method=method, **kwargs)

        body = assert_problem_details(resp, expected_status, expected_code)
        logs = _parse_http_logs(caplog)
        assert len(logs) == 1
        entry = logs[0]
        assert entry["level"] == "WARNING"
        assert entry["method"] == method
        assert entry["path"] == path
        assert entry["status"] == expected_status
        assert entry["errorCode"] == expected_code
        assert entry["traceId"] == body["traceId"]
        assert resp.headers["X-Trace-Id"] == body["traceId"]


def test_structured_logging_500_unhandled_exception_correlates_trace_id_and_redacts(
    client, monkeypatch, caplog
):
    fake_jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3OCJ9.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"

    def _boom(*_args, **_kwargs):
        raise RuntimeError(f"DB boom with leaked Bearer {fake_jwt}")

    monkeypatch.setattr(MovieService, "list_movies", _boom)

    with caplog.at_level(logging.INFO, logger=REQUEST_LOGGER_NAME):
        resp = client.get("/api/v1/movies")

    body = assert_problem_details(resp, 500, "INTERNAL_SERVER_ERROR")
    logs = _parse_http_logs(caplog)
    assert len(logs) == 2

    exc_log = next(item for item in logs if item["event"] == "unhandled_exception")
    req_log = next(item for item in logs if item["event"] == "http_request")

    assert exc_log["traceId"] == body["traceId"]
    assert req_log["traceId"] == body["traceId"]
    assert resp.headers["X-Trace-Id"] == body["traceId"]
    assert exc_log["status"] == 500
    assert req_log["status"] == 500
    assert req_log["level"] == "ERROR"
    assert exc_log["exceptionType"] == "RuntimeError"
    assert fake_jwt not in exc_log["message"]
    assert REDACTED in exc_log["message"]


def test_logs_never_expose_password_jwt_or_authorization_header(client, caplog):
    secret_password = "UltraSecretPassword_W14_987!"

    with caplog.at_level(logging.DEBUG):
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "privacy.check@example.com",
                "password": secret_password,
                "displayName": "Privacy Check",
            },
        )
        assert reg.status_code == 201
        token = reg.get_json()["accessToken"]

        login_ok = client.post(
            "/api/v1/auth/login",
            json={"email": "privacy.check@example.com", "password": secret_password},
        )
        assert login_ok.status_code == 200

        login_bad = client.post(
            "/api/v1/auth/login",
            json={"email": "privacy.check@example.com", "password": secret_password + "wrong"},
        )
        assert login_bad.status_code == 401

        me_resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me_resp.status_code == 200

    all_log_text = "\n".join(record.getMessage() for record in caplog.records)
    assert secret_password not in all_log_text
    assert token not in all_log_text
    assert "Authorization" not in all_log_text
    assert "Bearer " not in all_log_text


def test_logging_helpers_sanitization_and_non_testing_logger_config():
    sample_jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjMifQ.signature123"
    dirty = {
        "method": "POST",
        "password": "MySecretPassword!",
        "Authorization": f"Bearer {sample_jwt}",
        "nested": {
            "accessToken": sample_jwt,
            "note": f"Header was Bearer {sample_jwt} and raw {sample_jwt}",
        },
        "items": ("safe", f"Bearer {sample_jwt}"),
    }
    clean = sanitize_log_payload(dirty)
    assert clean["method"] == "POST"
    assert clean["password"] == REDACTED
    assert clean["Authorization"] == REDACTED
    assert clean["nested"]["accessToken"] == REDACTED
    assert sample_jwt not in clean["nested"]["note"]
    assert clean["items"] == ["safe", f"Bearer {REDACTED}"]
    assert sample_jwt not in redact_sensitive_text(f"token={sample_jwt}")

    # Outside request context, get_trace_id still returns a valid UUID
    uuid.UUID(get_trace_id())

    # Non-testing logger configuration attaches exactly one handler idempotently
    class NonTestingConfig(Config):
        TESTING = False
        SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
        SQLALCHEMY_ENGINE_OPTIONS = {}

    runtime_app = create_app(NonTestingConfig)
    logger = configure_http_logger(runtime_app)
    structured_handlers = [h for h in logger.handlers if getattr(h, "_mnp_structured_handler", False)]
    assert len(structured_handlers) == 1
    assert logger.propagate is False

    # Re-configuring for testing mode cleans up handler and restores propagation
    runtime_app.testing = True
    configure_http_logger(runtime_app)
    assert not any(getattr(h, "_mnp_structured_handler", False) for h in logger.handlers)
    assert logger.propagate is True


# ---------------------------------------------------------------------------
# 2. Edge Cases: Empty Catalog & Page Exceeding totalPages
# ---------------------------------------------------------------------------


def test_empty_catalog_and_page_exceeding_total_pages(client, regular_user):
    _, user_headers = regular_user

    # Completely empty catalog
    empty_p1 = client.get("/api/v1/movies")
    assert empty_p1.status_code == 200
    body1 = empty_p1.get_json()
    assert body1["items"] == []
    assert body1["meta"] == {
        "page": 1,
        "limit": 20,
        "totalItems": 0,
        "totalPages": 0,
        "hasNext": False,
        "hasPrev": False,
    }

    empty_p5 = client.get("/api/v1/movies?page=5&limit=10")
    assert empty_p5.status_code == 200
    body5 = empty_p5.get_json()
    assert body5["items"] == []
    assert body5["meta"]["page"] == 5
    assert body5["meta"]["totalPages"] == 0
    assert body5["meta"]["hasNext"] is False
    assert body5["meta"]["hasPrev"] is False

    # Empty /me/favorites & /me/watch-progress & /me/recommendations
    fav_empty = client.get("/api/v1/me/favorites?page=3&limit=5", headers=user_headers)
    assert fav_empty.status_code == 200
    assert fav_empty.get_json()["items"] == []
    assert fav_empty.get_json()["meta"]["totalPages"] == 0
    assert fav_empty.get_json()["meta"]["hasPrev"] is False

    cw_empty = client.get("/api/v1/me/watch-progress?page=3&limit=5", headers=user_headers)
    assert cw_empty.status_code == 200
    assert cw_empty.get_json()["items"] == []
    assert cw_empty.get_json()["meta"]["totalPages"] == 0

    rec_empty = client.get("/api/v1/me/recommendations", headers=user_headers)
    assert rec_empty.status_code == 200
    assert rec_empty.get_json()["items"] == []
    assert rec_empty.get_json()["strategy"] == "popular_fallback"
    assert rec_empty.get_json()["modelVersion"] is None


def test_seeded_catalog_and_me_pages_exceeding_total_pages(client, seeded_catalog, regular_user):
    _, user_headers = regular_user
    sintel_id = seeded_catalog["movies"]["sintel"]

    # 2 published movies, limit=1 -> totalPages=2; requesting page=5 returns empty items
    beyond = client.get("/api/v1/movies?page=5&limit=1")
    assert beyond.status_code == 200
    body = beyond.get_json()
    assert body["items"] == []
    assert body["meta"] == {
        "page": 5,
        "limit": 1,
        "totalItems": 2,
        "totalPages": 2,
        "hasNext": False,
        "hasPrev": True,
    }

    # Add 1 favorite & 1 watch-progress, then request page=4&limit=1
    assert client.put(f"/api/v1/me/favorites/{sintel_id}", headers=user_headers).status_code == 201
    assert (
        client.put(
            f"/api/v1/me/watch-progress/{sintel_id}",
            json={"positionSeconds": 120, "completed": False},
            headers=user_headers,
        ).status_code
        == 200
    )

    fav_beyond = client.get("/api/v1/me/favorites?page=4&limit=1", headers=user_headers)
    assert fav_beyond.status_code == 200
    assert fav_beyond.get_json()["items"] == []
    assert fav_beyond.get_json()["meta"] == {
        "page": 4,
        "limit": 1,
        "totalItems": 1,
        "totalPages": 1,
        "hasNext": False,
        "hasPrev": True,
    }

    cw_beyond = client.get("/api/v1/me/watch-progress?page=4&limit=1", headers=user_headers)
    assert cw_beyond.status_code == 200
    assert cw_beyond.get_json()["items"] == []
    assert cw_beyond.get_json()["meta"]["totalPages"] == 1
    assert cw_beyond.get_json()["meta"]["hasNext"] is False
    assert cw_beyond.get_json()["meta"]["hasPrev"] is True


# ---------------------------------------------------------------------------
# 3. Edge Cases: /me/* Actions on Hidden Movies (Must Return 404)
# ---------------------------------------------------------------------------


def test_me_interactions_on_hidden_movie_with_video_return_404_for_user_and_admin(
    app, client, seeded_catalog, regular_user, admin_user
):
    _, user_headers = regular_user
    _, admin_headers = admin_user

    # Create a hidden movie that DOES have a valid video_path so 404 proves hidden masking
    with app.app_context():
        genre = db.session.get(Genre, uuid.UUID(seeded_catalog["genres"]["animation"]))
        hidden_with_video = Movie(
            title="Hidden With Video",
            slug="hidden-with-video-2026",
            description="Hidden film with attached sample stream.",
            release_date=date(2026, 1, 1),
            duration_seconds=600,
            poster_url="https://cdn.mnp.local/posters/hidden-video.jpg",
            video_path="sintel-sample.mp4",
            is_published=False,
            director="Secret Director",
            cast=["Actor"],
            genres=[genre],
        )
        db.session.add(hidden_with_video)
        db.session.commit()
        hidden_vid_id = str(hidden_with_video.id)

    for headers in (user_headers, admin_headers):
        assert_problem_details(
            client.put(f"/api/v1/me/favorites/{hidden_vid_id}", headers=headers),
            404,
            "NOT_FOUND",
        )
        assert_problem_details(
            client.put(f"/api/v1/me/ratings/{hidden_vid_id}", json={"score": 4.0}, headers=headers),
            404,
            "NOT_FOUND",
        )
        assert_problem_details(
            client.put(
                f"/api/v1/me/watch-progress/{hidden_vid_id}",
                json={"positionSeconds": 60, "completed": False},
                headers=headers,
            ),
            404,
            "NOT_FOUND",
        )

    # Soft-deleting Sintel hides it from subsequent /me/* writes and GET /me/watch-progress
    sintel_id = seeded_catalog["movies"]["sintel"]
    assert (
        client.put(
            f"/api/v1/me/watch-progress/{sintel_id}",
            json={"positionSeconds": 200, "completed": False},
            headers=user_headers,
        ).status_code
        == 200
    )
    assert client.delete(f"/api/v1/movies/{sintel_id}", headers=admin_headers).status_code == 204
    assert client.get("/api/v1/me/watch-progress", headers=user_headers).get_json()["meta"]["totalItems"] == 0
    assert_problem_details(
        client.put(f"/api/v1/me/favorites/{sintel_id}", headers=user_headers),
        404,
        "NOT_FOUND",
    )
    assert_problem_details(
        client.put(f"/api/v1/me/ratings/{sintel_id}", json={"score": 5.0}, headers=user_headers),
        404,
        "NOT_FOUND",
    )
    assert_problem_details(
        client.put(
            f"/api/v1/me/watch-progress/{sintel_id}",
            json={"positionSeconds": 210, "completed": False},
            headers=user_headers,
        ),
        404,
        "NOT_FOUND",
    )


# ---------------------------------------------------------------------------
# 4. Edge Cases: Wrong JSON Types & Missing/Wrong Content-Type
# ---------------------------------------------------------------------------


def test_missing_or_wrong_content_type_returns_rfc7807_415(client, regular_user, seeded_catalog):
    _, user_headers = regular_user
    sintel_id = seeded_catalog["movies"]["sintel"]

    # Missing Content-Type with valid JSON text
    resp_missing_ct = client.post(
        "/api/v1/auth/login",
        data='{"email": "user@example.com", "password": "UserPass123!"}',
    )
    assert_problem_details(resp_missing_ct, 415, "BAD_REQUEST")

    # Wrong Content-Type: text/plain
    resp_text_ct = client.put(
        f"/api/v1/me/ratings/{sintel_id}",
        data='{"score": 4.5}',
        content_type="text/plain",
        headers=user_headers,
    )
    assert_problem_details(resp_text_ct, 415, "BAD_REQUEST")

    # Wrong Content-Type: application/x-www-form-urlencoded (e.g., curl -d without -H)
    resp_form_ct = client.post(
        "/api/v1/auth/login",
        data="email=user@example.com&password=UserPass123!",
        content_type="application/x-www-form-urlencoded",
    )
    assert_problem_details(resp_form_ct, 415, "BAD_REQUEST")

    # Wrong Content-Type even with empty body
    resp_empty_wrong_ct = client.post(
        "/api/v1/auth/login",
        data="",
        content_type="text/plain",
    )
    assert_problem_details(resp_empty_wrong_ct, 415, "BAD_REQUEST")

    # Valid Content-Type with charset parameter succeeds
    resp_charset = client.post(
        "/api/v1/auth/login",
        data='{"email": "user@example.com", "password": "UserPass123!"}',
        content_type="application/json; charset=utf-8",
    )
    assert resp_charset.status_code == 200


@pytest.mark.parametrize("raw_body", ["[]", '"string"', "123", "true", "null", "   ", ""])
def test_non_object_or_empty_json_body_returns_rfc7807_400(client, regular_user, seeded_catalog, raw_body):
    _, user_headers = regular_user
    sintel_id = seeded_catalog["movies"]["sintel"]

    resp_login = client.post("/api/v1/auth/login", data=raw_body, content_type="application/json")
    assert_problem_details(resp_login, 400, "BAD_REQUEST")

    resp_rating = client.put(
        f"/api/v1/me/ratings/{sintel_id}",
        data=raw_body,
        content_type="application/json",
        headers=user_headers,
    )
    assert_problem_details(resp_rating, 400, "BAD_REQUEST")


def test_wrong_json_field_types_return_rfc7807_422(client, regular_user, admin_user, seeded_catalog):
    _, user_headers = regular_user
    _, admin_headers = admin_user
    sintel_id = seeded_catalog["movies"]["sintel"]

    reg_bad_types = client.post(
        "/api/v1/auth/register",
        json={"email": 12345, "password": ["secret"], "displayName": True},
    )
    body = assert_problem_details(reg_bad_types, 422, "VALIDATION_ERROR")
    assert {e["field"] for e in body["errors"]} == {"email", "password", "displayName"}

    wp_bad_types = client.put(
        f"/api/v1/me/watch-progress/{sintel_id}",
        json={"positionSeconds": True, "completed": "false"},
        headers=user_headers,
    )
    body_wp = assert_problem_details(wp_bad_types, 422, "VALIDATION_ERROR")
    assert {e["field"] for e in body_wp["errors"]} == {"positionSeconds", "completed"}

    prefs_bad_type = client.put(
        "/api/v1/me/preferences/genres",
        json={"genreIds": "not-a-list"},
        headers=user_headers,
    )
    assert_problem_details(prefs_bad_type, 422, "VALIDATION_ERROR")

    movie_bad_types = client.post(
        "/api/v1/movies",
        json={
            "title": 100,
            "slug": 200,
            "overview": False,
            "releaseYear": True,
            "durationMinutes": "15",
            "posterUrl": 123,
            "director": [],
            "cast": "Solo Actor",
            "genreIds": [123],
            "tmdbId": True,
            "status": "draft",
        },
        headers=admin_headers,
    )
    body_movie = assert_problem_details(movie_bad_types, 422, "VALIDATION_ERROR")
    assert {e["field"] for e in body_movie["errors"]} >= {
        "title",
        "slug",
        "overview",
        "releaseYear",
        "durationMinutes",
        "posterUrl",
        "director",
        "cast",
        "genreIds",
        "tmdbId",
        "status",
    }


# ---------------------------------------------------------------------------
# 5. Edge Cases: Rating Boundaries (0.5, 5.5, NaN, Infinity, 1.0, 5.0)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw_json",
    [
        '{"score": 0.5}',
        '{"score": 5.5}',
        '{"score": NaN}',
        '{"score": Infinity}',
        '{"score": -Infinity}',
        '{"score": "NaN"}',
        '{"score": null}',
        "{}",
    ],
)
def test_rating_invalid_boundaries_including_nan_return_422(client, regular_user, seeded_catalog, raw_json):
    _, user_headers = regular_user
    sintel_id = seeded_catalog["movies"]["sintel"]

    resp = client.put(
        f"/api/v1/me/ratings/{sintel_id}",
        data=raw_json,
        content_type="application/json",
        headers=user_headers,
    )
    body = assert_problem_details(resp, 422, "VALIDATION_ERROR")
    assert any(e["field"] == "score" for e in body["errors"])


@pytest.mark.parametrize("valid_score", [1.0, 1.5, 2.0, 3.5, 4.5, 5.0])
def test_rating_valid_boundaries_succeed(client, regular_user, seeded_catalog, valid_score):
    _, user_headers = regular_user
    bunny_id = seeded_catalog["movies"]["bunny"]

    resp = client.put(
        f"/api/v1/me/ratings/{bunny_id}",
        json={"score": valid_score},
        headers=user_headers,
    )
    assert resp.status_code == 200
    assert resp.get_json()["score"] == valid_score


# ---------------------------------------------------------------------------
# 6. Edge Cases: Limit Boundaries (0, 1, 50, 100, 51, 101, underscores)
# ---------------------------------------------------------------------------


def test_limit_boundaries_across_movies_me_and_recommendations(client, regular_user, seeded_catalog):
    _, user_headers = regular_user
    sintel_id = seeded_catalog["movies"]["sintel"]

    # /api/v1/movies (1..100)
    assert_problem_details(client.get("/api/v1/movies?limit=0"), 422, "VALIDATION_ERROR")
    assert_problem_details(client.get("/api/v1/movies?limit=101"), 422, "VALIDATION_ERROR")
    assert_problem_details(client.get("/api/v1/movies?limit=1_0"), 400, "BAD_REQUEST")

    for ok_limit in (1, 50, 100):
        resp = client.get(f"/api/v1/movies?limit={ok_limit}")
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["meta"]["limit"] == ok_limit
        assert len(body["items"]) <= ok_limit

    # /api/v1/me/favorites & /api/v1/me/watch-progress (1..100)
    for path in ("/api/v1/me/favorites", "/api/v1/me/watch-progress"):
        assert_problem_details(client.get(f"{path}?limit=0", headers=user_headers), 400, "BAD_REQUEST")
        assert_problem_details(client.get(f"{path}?limit=101", headers=user_headers), 400, "BAD_REQUEST")
        assert_problem_details(client.get(f"{path}?limit=1_0", headers=user_headers), 400, "BAD_REQUEST")
        for ok_limit in (1, 50, 100):
            resp = client.get(f"{path}?limit={ok_limit}", headers=user_headers)
            assert resp.status_code == 200
            assert resp.get_json()["meta"]["limit"] == ok_limit

    # /api/v1/me/recommendations & /api/v1/movies/{id}/similar (1..50)
    for path, headers in (
        ("/api/v1/me/recommendations", user_headers),
        (f"/api/v1/movies/{sintel_id}/similar", {}),
    ):
        assert_problem_details(client.get(f"{path}?limit=0", headers=headers), 422, "VALIDATION_ERROR")
        assert_problem_details(client.get(f"{path}?limit=51", headers=headers), 422, "VALIDATION_ERROR")
        assert_problem_details(client.get(f"{path}?limit=100", headers=headers), 422, "VALIDATION_ERROR")
        assert_problem_details(client.get(f"{path}?limit=1_0", headers=headers), 400, "BAD_REQUEST")
        for ok_limit in (1, 50):
            resp = client.get(f"{path}?limit={ok_limit}", headers=headers)
            assert resp.status_code == 200
            assert len(resp.get_json()["items"]) <= ok_limit
