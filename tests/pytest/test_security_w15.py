"""Week 15 Security Automated Test Suite & Missing Branch Coverage (QPhong).

Covers:
1. IP Rate Limiting (RFC 7807 HTTP 429, Retry-After, X-RateLimit-*, window reset, anti-spoofing, proxy headers).
2. HTTP Security Headers (X-Content-Type-Options: nosniff, X-Frame-Options: DENY, auth Cache-Control: no-store) & Production CORS guards.
3. JWT Authentication hardening (forged signature, tampered claims, alg=none, expired token, deleted/disabled user -> 401).
4. Privilege Escalation & Admin RBAC enforcement (register mass-assignment, demoted admin token, /admin API operations -> 403, 404 masking).
5. Cross-user Anti-IDOR isolation across /api/v1/me/* & spoofed userId parameter rejection.
6. Media streaming path traversal (/media/..) -> 404 & RFC 9110 Range edge cases in media.py.
7. Missing defensive branches in health.py (DB outage 500) and logging_middleware.py (list redaction & lazy traceId pinning).
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from flask import g
from sqlalchemy.exc import OperationalError
from werkzeug.exceptions import TooManyRequests

from app import create_app
from app.api.media import _stream_file_slice
from app.config import (
    TestingConfig,
    _parse_env_bool,
    _parse_positive_int,
    _resolve_cors_origins,
)
from app.extensions import db
from app.logging_middleware import (
    REDACTED,
    REQUEST_LOGGER_NAME,
    get_trace_id,
    sanitize_log_payload,
)
from app.models import User
from app.security.rate_limit import (
    RATE_LIMITER_EXT_KEY,
    InMemoryRateLimiter,
    get_rate_limiter,
)
from conftest import assert_problem_details


# ---------------------------------------------------------------------------
# 1. Rate Limiting (HTTP 429, Retry-After, X-RateLimit-*, Window Reset & IP)
# ---------------------------------------------------------------------------


def test_login_rate_limit_429_headers_rfc7807_and_window_reset(app, client, regular_user, caplog):
    app.config["RATE_LIMIT_AUTH_MAX_REQUESTS"] = 3
    app.config["RATE_LIMIT_AUTH_WINDOW_SECONDS"] = 60

    now_mono = [1000.0]
    now_wall = [1_765_740_000.0]
    limiter = get_rate_limiter(app)
    limiter.reset()
    limiter.set_clocks(mono_clock=lambda: now_mono[0], wall_clock=lambda: now_wall[0])

    ip_env = {"REMOTE_ADDR": "203.0.113.10"}

    # Requests 1..3 within window are processed (wrong password -> 401, with X-RateLimit-* headers)
    for attempt in range(1, 4):
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": "user@example.com", "password": "WrongPassword!"},
            environ_base=ip_env,
        )
        assert_problem_details(resp, 401, "UNAUTHORIZED")
        assert resp.headers["X-RateLimit-Limit"] == "3"
        assert resp.headers["X-RateLimit-Remaining"] == str(3 - attempt)
        assert int(resp.headers["X-RateLimit-Reset"]) == 1_765_740_060
        assert "Retry-After" not in resp.headers

    # Advance 15s inside the same 60s window -> 4th attempt is blocked with 429
    now_mono[0] += 15.0
    now_wall[0] += 15.0
    caplog.clear()
    with caplog.at_level(logging.INFO, logger=REQUEST_LOGGER_NAME):
        blocked = client.post(
            "/api/v1/auth/login",
            json={"email": "user@example.com", "password": "UserPass123!"},
            environ_base=ip_env,
        )

    body = assert_problem_details(blocked, 429, "RATE_LIMIT_EXCEEDED")
    assert body["type"] == "https://api.mnp.local/errors/rate-limit-exceeded"
    assert body["title"] == "Too Many Requests"
    assert body["instance"] == "/api/v1/auth/login"
    assert blocked.headers["X-Trace-Id"] == body["traceId"]
    assert blocked.headers["X-RateLimit-Limit"] == "3"
    assert blocked.headers["X-RateLimit-Remaining"] == "0"
    assert int(blocked.headers["X-RateLimit-Reset"]) == 1_765_740_060
    assert blocked.headers["Retry-After"] == "45"
    assert blocked.headers["X-Content-Type-Options"] == "nosniff"
    assert blocked.headers["X-Frame-Options"] == "DENY"

    # Structured log correlates 429 WARNING with traceId and errorCode
    http_logs = [
        json.loads(r.getMessage()) for r in caplog.records if r.name == REQUEST_LOGGER_NAME
    ]
    assert len(http_logs) == 1
    assert http_logs[0]["level"] == "WARNING"
    assert http_logs[0]["status"] == 429
    assert http_logs[0]["errorCode"] == "RATE_LIMIT_EXCEEDED"
    assert http_logs[0]["traceId"] == body["traceId"]

    # Different client IP is NOT affected by 203.0.113.10's exhausted bucket
    other_ip_ok = client.post(
        "/api/v1/auth/login",
        json={"email": "user@example.com", "password": "UserPass123!"},
        environ_base={"REMOTE_ADDR": "203.0.113.99"},
    )
    assert other_ip_ok.status_code == 200
    assert other_ip_ok.headers["X-RateLimit-Remaining"] == "2"

    # Advance past the 60s window -> window resets and 203.0.113.10 can log in normally
    now_mono[0] += 45.0
    now_wall[0] += 45.0
    after_reset = client.post(
        "/api/v1/auth/login",
        json={"email": "user@example.com", "password": "UserPass123!"},
        environ_base=ip_env,
    )
    assert after_reset.status_code == 200
    assert after_reset.headers["X-RateLimit-Limit"] == "3"
    assert after_reset.headers["X-RateLimit-Remaining"] == "2"
    assert int(after_reset.headers["X-RateLimit-Reset"]) == 1_765_740_120


def test_register_rate_limit_anti_spoofing_and_proxy_header_modes(app, client):
    app.config["RATE_LIMIT_AUTH_MAX_REQUESTS"] = 2
    app.config["RATE_LIMIT_AUTH_WINDOW_SECONDS"] = 30
    app.config["TRUST_PROXY_HEADERS"] = False

    limiter = get_rate_limiter(app)
    limiter.reset()

    attacker_env = {"REMOTE_ADDR": "198.51.100.50"}

    # Attacker tries to spoof X-Forwarded-For on every request while TRUST_PROXY_HEADERS=False
    for idx in range(1, 3):
        resp = client.post(
            "/api/v1/auth/register",
            json={
                "email": f"reg.{idx}@example.com",
                "password": "StrongPassword123!",
                "displayName": f"Reg {idx}",
            },
            headers={"X-Forwarded-For": f"10.0.0.{idx}"},
            environ_base=attacker_env,
        )
        assert resp.status_code == 201
        assert resp.headers["X-RateLimit-Remaining"] == str(2 - idx)

    # 3rd attempt with yet another spoofed X-Forwarded-For is STILL blocked by real REMOTE_ADDR
    spoof_blocked = client.post(
        "/api/v1/auth/register",
        json={
            "email": "reg.3@example.com",
            "password": "StrongPassword123!",
            "displayName": "Reg 3",
        },
        headers={"X-Forwarded-For": "10.0.0.99"},
        environ_base=attacker_env,
    )
    assert_problem_details(spoof_blocked, 429, "RATE_LIMIT_EXCEEDED")
    assert int(spoof_blocked.headers["Retry-After"]) >= 1

    # When deployed behind trusted reverse proxy (TRUST_PROXY_HEADERS=True), X-Forwarded-For & X-Real-IP work
    app.config["TRUST_PROXY_HEADERS"] = True
    limiter.reset()
    proxy_env = {"REMOTE_ADDR": "172.18.0.5"}

    xff_1 = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "WrongPassword!"},
        headers={"X-Forwarded-For": "203.0.113.7, 172.18.0.5"},
        environ_base=proxy_env,
    )
    xff_2 = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "WrongPassword!"},
        headers={"X-Forwarded-For": "203.0.113.7, 172.18.0.5"},
        environ_base=proxy_env,
    )
    xff_3 = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "WrongPassword!"},
        headers={"X-Forwarded-For": "203.0.113.7, 172.18.0.5"},
        environ_base=proxy_env,
    )
    assert xff_1.status_code == 401
    assert xff_2.status_code == 401
    assert_problem_details(xff_3, 429, "RATE_LIMIT_EXCEEDED")

    # Different client via X-Real-IP through the same proxy IP is allowed
    real_ip_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "WrongPassword!"},
        headers={"X-Real-IP": "203.0.113.88"},
        environ_base=proxy_env,
    )
    assert real_ip_resp.status_code == 401
    assert real_ip_resp.headers["X-RateLimit-Remaining"] == "1"

    # Proxy mode fallback when neither X-Forwarded-For nor X-Real-IP is present
    fallback_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "WrongPassword!"},
        environ_base={"REMOTE_ADDR": ""},
    )
    assert fallback_resp.status_code == 401


def test_rate_limiter_disable_flag_auto_init_pruning_and_werkzeug_429(app, client):
    @app.get("/api/v1/_test-werkzeug-429")
    def _raise_werkzeug_429():
        raise TooManyRequests("Upstream gateway rate limit.")

    # Disabling RATE_LIMIT_ENABLED skips limiter completely
    app.config["RATE_LIMIT_ENABLED"] = False
    app.config["RATE_LIMIT_AUTH_MAX_REQUESTS"] = 1
    for _ in range(3):
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@example.com", "password": "WrongPassword!"},
        )
        assert resp.status_code == 401
        assert "X-RateLimit-Limit" not in resp.headers

    # Re-enable and verify lazy re-initialization if extension entry was absent
    app.config["RATE_LIMIT_ENABLED"] = True
    app.extensions.pop(RATE_LIMITER_EXT_KEY, None)
    auto_limiter = get_rate_limiter(app)
    assert isinstance(auto_limiter, InMemoryRateLimiter)

    # Verify automatic pruning of expired IP buckets once threshold (512) is reached
    clock = [100.0]
    wall = [1_700_000_000.0]
    unit_limiter = InMemoryRateLimiter(mono_clock=lambda: clock[0], wall_clock=lambda: wall[0])
    for i in range(520):
        decision = unit_limiter.check(f"10.10.{i // 256}.{i % 256}", "auth:login", limit=2, window_seconds=10)
        assert decision.allowed is True
    clock[0] += 20.0
    wall[0] += 20.0
    fresh = unit_limiter.check("10.99.0.1", "auth:login", limit=2, window_seconds=10)
    assert fresh.allowed is True
    assert len(unit_limiter._buckets) == 1

    # Verify Werkzeug HTTPException 429 also renders unified RFC 7807 RATE_LIMIT_EXCEEDED
    w429 = client.get("/api/v1/_test-werkzeug-429")
    assert_problem_details(w429, 429, "RATE_LIMIT_EXCEEDED")


# ---------------------------------------------------------------------------
# 2. Security Headers & Production CORS Configuration Review
# ---------------------------------------------------------------------------


def test_security_headers_present_across_success_media_docs_and_errors(client, tmp_path, app):
    sample = tmp_path / "clip.mp4"
    sample.write_bytes(b"\x00\x00\x00\x18ftypisom" + b"X" * 256)
    app.config["MEDIA_DIR"] = str(tmp_path)

    responses = [
        client.get("/api/v1/health"),
        client.get("/docs"),
        client.get("/media/clip.mp4", headers={"Range": "bytes=0-63"}),
        client.get("/api/v1/auth/me"),
        client.get("/api/v1/does-not-exist"),
    ]
    for resp in responses:
        assert resp.headers.get("X-Content-Type-Options") == "nosniff"
        assert resp.headers.get("X-Frame-Options") == "DENY"
        assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
        assert resp.headers.get("X-Permitted-Cross-Domain-Policies") == "none"

    # Auth endpoints must enforce Cache-Control: no-store while media keeps public caching
    auth_resp = client.get("/api/v1/auth/me")
    assert auth_resp.headers.get("Cache-Control") == "no-store"
    media_resp = client.get("/media/clip.mp4")
    assert media_resp.headers.get("Cache-Control") == "public, max-age=3600"


def test_production_cors_guards_and_env_config_parsers(monkeypatch):
    # Env helper parsers validate strictly
    monkeypatch.setenv("TEST_BOOL_FLAG", "yes")
    assert _parse_env_bool("TEST_BOOL_FLAG", False) is True
    monkeypatch.setenv("TEST_BOOL_FLAG", "off")
    assert _parse_env_bool("TEST_BOOL_FLAG", True) is False
    monkeypatch.setenv("TEST_BOOL_FLAG", "   ")
    assert _parse_env_bool("TEST_BOOL_FLAG", True) is True
    monkeypatch.setenv("TEST_BOOL_FLAG", "not-a-bool")
    with pytest.raises(RuntimeError):
        _parse_env_bool("TEST_BOOL_FLAG", False)

    monkeypatch.setenv("TEST_INT_VAL", "25")
    assert _parse_positive_int("TEST_INT_VAL", 10) == 25
    monkeypatch.setenv("TEST_INT_VAL", "")
    assert _parse_positive_int("TEST_INT_VAL", 10) == 10
    monkeypatch.setenv("TEST_INT_VAL", "abc")
    with pytest.raises(RuntimeError):
        _parse_positive_int("TEST_INT_VAL", 10)
    monkeypatch.setenv("TEST_INT_VAL", "0")
    with pytest.raises(RuntimeError):
        _parse_positive_int("TEST_INT_VAL", 10)

    # Non-production CORS resolution supports wildcard or comma-separated list
    assert _resolve_cors_origins("development", "*") == "*"
    assert _resolve_cors_origins("development", "") == "*"
    assert _resolve_cors_origins("development", "http://localhost:3000/, http://localhost:5173") == [
        "http://localhost:3000",
        "http://localhost:5173",
    ]
    assert _resolve_cors_origins("development", ["http://localhost:3000", "*"]) == "*"

    # Production CORS strictly rejects wildcard '*', empty string, non-HTTP(S), or path-bearing origins
    for bad_cors in ("*", "", "https://app.mnp.vn, *", "ftp://app.mnp.vn", "https://app.mnp.vn/subpath"):
        with pytest.raises(RuntimeError):
            _resolve_cors_origins("production", bad_cors)

    valid_prod_origins = _resolve_cors_origins(
        "production",
        "https://app.mnp.vn/, https://admin.mnp.vn",
    )
    assert valid_prod_origins == ["https://app.mnp.vn", "https://admin.mnp.vn"]

    # Verify live Flask CORS enforcement with explicit allowlist in production mode
    class ProdCorsTestConfig(TestingConfig):
        APP_ENV = "production"
        CORS_ORIGINS = ["https://app.mnp.vn", "https://admin.mnp.vn"]

    prod_app = create_app(ProdCorsTestConfig)
    with prod_app.app_context():
        db.create_all()
        prod_client = prod_app.test_client()

        allowed = prod_client.get(
            "/api/v1/health",
            headers={"Origin": "https://app.mnp.vn"},
        )
        assert allowed.status_code == 200
        assert allowed.headers.get("Access-Control-Allow-Origin") == "https://app.mnp.vn"
        exposed = allowed.headers.get("Access-Control-Expose-Headers", "")
        assert "Retry-After" in exposed
        assert "X-RateLimit-Remaining" in exposed
        assert allowed.headers.get("Access-Control-Allow-Credentials") is None

        disallowed = prod_client.get(
            "/api/v1/health",
            headers={"Origin": "https://evil.attacker.example"},
        )
        assert disallowed.status_code == 200
        assert disallowed.headers.get("Access-Control-Allow-Origin") is None

        db.session.remove()
        db.drop_all()
        db.engine.dispose()


# ---------------------------------------------------------------------------
# 3. JWT Forgery / Expiration (401), Privilege Escalation & Admin RBAC (403)
# ---------------------------------------------------------------------------


def test_forged_tampered_alg_none_expired_and_orphaned_jwt_return_401(app, client, regular_user):
    user, valid_headers = regular_user
    secret = app.config["JWT_SECRET_KEY"]
    now = datetime.now(timezone.utc)

    # 1. Forged signature signed with wrong secret -> 401 UNAUTHORIZED
    forged_jwt = jwt.encode(
        {
            "sub": str(user.id),
            "role": "admin",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(hours=1)).timestamp()),
        },
        "wrong-attacker-secret-key-at-least-32-bytes-long",
        algorithm="HS256",
    )
    assert_problem_details(
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {forged_jwt}"}),
        401,
        "UNAUTHORIZED",
    )

    # 2. Tampered payload (swapping middle base64 segment to role=admin while keeping original signature)
    raw_valid_token = valid_headers["Authorization"].split()[1]
    header_seg, _, sig_seg = raw_valid_token.split(".")
    tampered_middle = (
        jwt.encode({"sub": str(user.id), "role": "admin"}, "any-key-32-bytes-long-placeholder!!", algorithm="HS256")
        .split(".")[1]
    )
    tampered_token = f"{header_seg}.{tampered_middle}.{sig_seg}"
    assert_problem_details(
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tampered_token}"}),
        401,
        "UNAUTHORIZED",
    )

    # 3. Unsigned alg="none" JWT attack -> 401 UNAUTHORIZED
    alg_none_token = jwt.encode(
        {"sub": str(user.id), "role": "admin"},
        "",
        algorithm="none",
    )
    assert_problem_details(
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {alg_none_token}"}),
        401,
        "UNAUTHORIZED",
    )

    # 4. Expired JWT -> 401 TOKEN_EXPIRED
    expired_token = jwt.encode(
        {
            "sub": str(user.id),
            "role": "user",
            "iat": int((now - timedelta(hours=2)).timestamp()),
            "exp": int((now - timedelta(seconds=5)).timestamp()),
        },
        secret,
        algorithm="HS256",
    )
    assert_problem_details(
        client.get("/api/v1/me/favorites", headers={"Authorization": f"Bearer {expired_token}"}),
        401,
        "TOKEN_EXPIRED",
    )

    # 5. Valid signature & valid UUID v4 sub, but user does not exist in DB -> 401 UNAUTHORIZED
    ghost_token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "role": "admin",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(hours=1)).timestamp()),
        },
        secret,
        algorithm="HS256",
    )
    assert_problem_details(
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {ghost_token}"}),
        401,
        "UNAUTHORIZED",
    )


def test_privilege_escalation_prevention_and_admin_rbac_403(app, client, regular_user, seeded_catalog):
    user, user_headers = regular_user
    sintel_id = seeded_catalog["movies"]["sintel"]
    hidden_id = seeded_catalog["movies"]["hidden"]
    anim_genre_id = seeded_catalog["genres"]["animation"]

    # 1. Mass-assignment attempt on /auth/register with role=admin is ignored
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "escalator@example.com",
            "password": "StrongPassword123!",
            "displayName": "Escalator",
            "role": "admin",
            "isAdmin": True,
            "status": "active",
        },
    )
    assert reg.status_code == 201
    reg_body = reg.get_json()
    assert reg_body["user"]["role"] == "user"
    escalator_headers = {"Authorization": f"Bearer {reg_body['accessToken']}"}

    # 2. Even if a signed JWT claims role="admin", backend verifies live DB role ("user") and blocks!
    stale_admin_claim_jwt = jwt.encode(
        {
            "sub": str(user.id),
            "role": "admin",
            "iat": int(datetime.now(timezone.utc).timestamp()),
            "exp": int((datetime.now(timezone.utc) + timedelta(hours=1)).timestamp()),
            "jti": str(uuid.uuid4()),
        },
        app.config["JWT_SECRET_KEY"],
        algorithm="HS256",
    )
    stale_claim_headers = {"Authorization": f"Bearer {stale_admin_claim_jwt}"}

    movie_payload = {
        "title": "Unauthorized Admin Film",
        "slug": "unauthorized-admin-film",
        "overview": "Should be blocked by RBAC.",
        "releaseYear": 2026,
        "durationMinutes": 95,
        "posterUrl": "https://cdn.mnp.local/posters/unauth.jpg",
        "director": "Intruder",
        "cast": ["Actor X"],
        "genreIds": [anim_genre_id],
        "status": "published",
    }

    # 3. Guest gets 401 while regular user / escalator / stale-admin-claim user gets 403 across all Admin APIs
    assert_problem_details(client.post("/api/v1/movies", json=movie_payload), 401, "UNAUTHORIZED")

    for caller_headers in (user_headers, escalator_headers, stale_claim_headers):
        assert_problem_details(
            client.post("/api/v1/movies", json=movie_payload, headers=caller_headers),
            403,
            "FORBIDDEN",
        )
        assert_problem_details(
            client.patch(
                f"/api/v1/movies/{sintel_id}",
                json={"title": "Hacked Title"},
                headers=caller_headers,
            ),
            403,
            "FORBIDDEN",
        )
        assert_problem_details(
            client.delete(f"/api/v1/movies/{sintel_id}", headers=caller_headers),
            403,
            "FORBIDDEN",
        )
        assert_problem_details(
            client.post(
                "/api/v1/genres",
                json={"name": "Admin Only", "slug": "admin-only"},
                headers=caller_headers,
            ),
            403,
            "FORBIDDEN",
        )

        # includeHidden=true is ignored for non-admin callers (404 masking preserved)
        list_resp = client.get("/api/v1/movies?includeHidden=true", headers=caller_headers)
        assert list_resp.status_code == 200
        returned_ids = {m["id"] for m in list_resp.get_json()["items"]}
        assert hidden_id not in returned_ids

        detail_hidden = client.get(
            f"/api/v1/movies/{hidden_id}?includeHidden=true",
            headers=caller_headers,
        )
        assert_problem_details(detail_hidden, 404, "NOT_FOUND")


# ---------------------------------------------------------------------------
# 4. Cross-User Anti-IDOR Isolation Across /api/v1/me/*
# ---------------------------------------------------------------------------


def test_cross_user_anti_idor_all_me_resources_and_spoofed_userid_ignored(client, seeded_catalog):
    sintel_id = seeded_catalog["movies"]["sintel"]
    bunny_id = seeded_catalog["movies"]["bunny"]
    anim_id = seeded_catalog["genres"]["animation"]
    scifi_id = seeded_catalog["genres"]["sci-fi"]

    reg_a = client.post(
        "/api/v1/auth/register",
        json={"email": "victim.a@example.com", "password": "StrongPassword123!", "displayName": "Victim A"},
    ).get_json()
    reg_b = client.post(
        "/api/v1/auth/register",
        json={"email": "attacker.b@example.com", "password": "StrongPassword123!", "displayName": "Attacker B"},
    ).get_json()

    victim_id = reg_a["user"]["id"]
    headers_a = {"Authorization": f"Bearer {reg_a['accessToken']}"}
    headers_b = {
        "Authorization": f"Bearer {reg_b['accessToken']}",
        "X-User-Id": victim_id,
    }

    # Victim A populates favorites, rating, watch progress, and genre preferences
    assert client.put(f"/api/v1/me/favorites/{sintel_id}", headers=headers_a).status_code == 201
    assert (
        client.put(f"/api/v1/me/ratings/{sintel_id}", json={"score": 5.0}, headers=headers_a).status_code
        == 200
    )
    assert (
        client.put(
            f"/api/v1/me/watch-progress/{sintel_id}",
            json={"positionSeconds": 320, "completed": False},
            headers=headers_a,
        ).status_code
        == 200
    )
    assert (
        client.put(
            "/api/v1/me/preferences/genres",
            json={"genreIds": [anim_id]},
            headers=headers_a,
        ).status_code
        == 200
    )

    # Attacker B tries to read Victim A's data via spoofed query/header userId -> sees only B's empty state
    b_profile = client.get(f"/api/v1/auth/me?userId={victim_id}", headers=headers_b).get_json()
    assert b_profile["id"] == reg_b["user"]["id"]
    assert b_profile["email"] == "attacker.b@example.com"

    assert client.get(f"/api/v1/me/favorites?userId={victim_id}", headers=headers_b).get_json()["items"] == []
    assert (
        client.get(f"/api/v1/me/watch-progress?userId={victim_id}", headers=headers_b).get_json()["items"]
        == []
    )
    assert (
        client.get(f"/api/v1/me/preferences/genres?userId={victim_id}", headers=headers_b).get_json()[
            "genreIds"
        ]
        == []
    )

    # Attacker B attempts to delete Victim A's favorite or overwrite Victim A's watch-progress/preferences
    assert client.delete(f"/api/v1/me/favorites/{sintel_id}?userId={victim_id}", headers=headers_b).status_code == 204
    assert (
        client.put(
            f"/api/v1/me/watch-progress/{sintel_id}?userId={victim_id}",
            json={"positionSeconds": 10, "completed": True},
            headers=headers_b,
        ).status_code
        == 200
    )
    assert (
        client.put(
            f"/api/v1/me/preferences/genres?userId={victim_id}",
            json={"genreIds": [scifi_id]},
            headers=headers_b,
        ).status_code
        == 200
    )
    assert client.put(f"/api/v1/me/favorites/{bunny_id}", headers=headers_b).status_code == 201

    # Victim A's personal state remains 100% untouched
    a_favs = client.get("/api/v1/me/favorites", headers=headers_a).get_json()["items"]
    assert [item["movie"]["id"] for item in a_favs] == [sintel_id]

    a_progress = client.get("/api/v1/me/watch-progress", headers=headers_a).get_json()["items"]
    assert len(a_progress) == 1
    assert a_progress[0]["positionSeconds"] == 320
    assert a_progress[0]["completed"] is False

    a_prefs = client.get("/api/v1/me/preferences/genres", headers=headers_a).get_json()
    assert a_prefs["genreIds"] == [anim_id]


# ---------------------------------------------------------------------------
# 5. Media Path Traversal (/media/..) & Missing Branches in media.py
# ---------------------------------------------------------------------------


def test_media_path_traversal_and_range_edge_branches(client, tmp_path, app):
    media_dir = tmp_path / "videos"
    media_dir.mkdir()
    secret_outside = tmp_path / "secret.txt"
    secret_outside.write_text("TOP_SECRET_ENV_VALUE", encoding="utf-8")

    nested_dir = media_dir / "subfolder"
    nested_dir.mkdir()

    valid_video = media_dir / "sample.mp4"
    valid_video.write_bytes(b"0123456789" * 20)

    empty_video = media_dir / "empty.mp4"
    empty_video.write_bytes(b"")

    app.config["MEDIA_DIR"] = str(media_dir)

    # Path traversal variants & directory targets must all return 404 (never leak outside MEDIA_DIR)
    for attack_path in (
        "/media/..",
        "/media/../secret.txt",
        "/media/../../.env.example",
        "/media/%2e%2e/secret.txt",
        "/media/subfolder",
    ):
        resp = client.get(attack_path)
        assert resp.status_code == 404
        assert b"TOP_SECRET_ENV_VALUE" not in resp.data

    # Cover all remaining defensive byte-range branches in media.py -> 416 Range Not Satisfiable
    for invalid_range, target_name, expected_size in (
        ("items=0-10", "sample.mp4", 200),   # non-bytes unit -> line 20
        ("bytes=0-10", "empty.mp4", 0),      # 0-byte file -> line 20
        ("bytes=-", "sample.mp4", 200),      # empty start & end -> line 24
        ("bytes=-0", "sample.mp4", 200),     # suffix_length <= 0 -> line 29
        ("bytes=80-20", "sample.mp4", 200),  # start > end -> line 44
    ):
        r416 = client.get(f"/media/{target_name}", headers={"Range": invalid_range})
        assert r416.status_code == 416
        assert r416.headers["Content-Range"] == f"bytes */{expected_size}"

    # Cover early EOF break inside _stream_file_slice when length exceeds remaining file bytes (line 55)
    chunks = list(_stream_file_slice(valid_video, start=180, length=100))
    assert b"".join(chunks) == b"0123456789" * 2


# ---------------------------------------------------------------------------
# 6. Missing Defensive Branches in health.py & logging_middleware.py
# ---------------------------------------------------------------------------


def test_health_database_outage_returns_rfc7807_500_without_secret_leak(client, monkeypatch, caplog):
    def _broken_execute(*_args, **_kwargs):
        raise OperationalError(
            "SELECT 1",
            {},
            Exception("FATAL: password authentication failed for postgresql://mnp_user:SuperSecretDbPass@db/mnp"),
        )

    monkeypatch.setattr(db.session, "execute", _broken_execute)

    with caplog.at_level(logging.INFO, logger=REQUEST_LOGGER_NAME):
        resp = client.get("/api/v1/health")

    body = assert_problem_details(resp, 500, "INTERNAL_SERVER_ERROR")
    assert body["detail"] == "Không thể kết nối tới cơ sở dữ liệu."
    assert "SuperSecretDbPass" not in resp.get_data(as_text=True)
    assert resp.headers["X-Trace-Id"] == body["traceId"]

    logs = [json.loads(r.getMessage()) for r in caplog.records if r.name == REQUEST_LOGGER_NAME]
    assert len(logs) == 1
    assert logs[0]["level"] == "ERROR"
    assert logs[0]["status"] == 500
    assert logs[0]["errorCode"] == "INTERNAL_SERVER_ERROR"
    assert logs[0]["traceId"] == body["traceId"]


def test_logging_middleware_list_redaction_and_lazy_trace_id_pinning(app):
    fake_jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0In0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"

    # Cover list comprehension branch in sanitize_log_payload (line 61)
    sanitized = sanitize_log_payload(
        [
            {"password": "PlainPassword123!", "safe": "ok"},
            f"Authorization: Bearer {fake_jwt}",
            ("nested_tuple_jwt", fake_jwt),
        ]
    )
    assert isinstance(sanitized, list)
    assert sanitized[0] == {"password": REDACTED, "safe": "ok"}
    assert fake_jwt not in sanitized[1]
    assert REDACTED in sanitized[1]
    assert sanitized[2] == ["nested_tuple_jwt", REDACTED]

    # Cover lazy traceId generation & pinning inside request context before before_request runs (lines 92-94)
    with app.test_request_context("/api/v1/health"):
        assert not hasattr(g, "trace_id")
        first_trace = get_trace_id()
        uuid.UUID(first_trace)
        assert g.trace_id == first_trace
        assert get_trace_id() == first_trace

    # Outside request context, get_trace_id() still mints a valid UUID
    outside_trace = get_trace_id()
    uuid.UUID(outside_trace)
