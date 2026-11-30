from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

BASE_URL = os.getenv("MNP_BASE_URL", "http://localhost:5000").rstrip("/")


def call_api(
    method: str,
    path: str,
    payload: dict | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    req_headers = dict(headers or {})
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req_headers["Content-Type"] = "application/json"

    req = urllib.request.Request(f"{BASE_URL}{path}", data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers), err.read()


def main() -> int:
    status, _, body = call_api("GET", "/api/v1/health")
    health = json.loads(body.decode("utf-8"))
    print(f"[1] GET /api/v1/health -> {status} database={health.get('database')}")
    assert status == 200 and health.get("database") == "ok"

    docs_status, _, _ = call_api("GET", "/docs")
    print(f"[2] GET /docs -> {docs_status}")
    assert docs_status == 200

    demo_email = "demo.w13@mnp.vn"
    demo_password = "StrongPassword123!"
    reg_status, _, reg_body = call_api(
        "POST",
        "/api/v1/auth/register",
        payload={"email": demo_email, "password": demo_password, "displayName": "Demo W13"},
    )
    if reg_status == 201:
        token = json.loads(reg_body.decode("utf-8"))["accessToken"]
        print(f"[3] POST /api/v1/auth/register -> {reg_status}")
    else:
        login_status, _, login_body = call_api(
            "POST",
            "/api/v1/auth/login",
            payload={"email": demo_email, "password": demo_password},
        )
        print(f"[3] POST /api/v1/auth/login -> {login_status}")
        assert login_status == 200
        token = json.loads(login_body.decode("utf-8"))["accessToken"]

    auth_headers = {"Authorization": f"Bearer {token}"}

    me_status, _, me_body = call_api("GET", "/api/v1/auth/me", headers=auth_headers)
    print(f"[4] GET /api/v1/auth/me -> {me_status} email={json.loads(me_body.decode('utf-8')).get('email')}")
    assert me_status == 200

    movies_status, _, movies_body = call_api("GET", "/api/v1/movies?genre=animation")
    movies_data = json.loads(movies_body.decode("utf-8"))
    print(f"[5] GET /api/v1/movies?genre=animation -> {movies_status} items={len(movies_data.get('items', []))}")
    assert movies_status == 200

    media_status, media_headers, media_body = call_api(
        "GET",
        "/media/sintel-sample.mp4",
        headers={"Range": "bytes=0-1023"},
    )
    content_range = media_headers.get("Content-Range") or media_headers.get("content-range")
    print(f"[6] GET /media/sintel-sample.mp4 Range:bytes=0-1023 -> {media_status} Content-Range={content_range} bytes={len(media_body)}")
    assert media_status == 206 and len(media_body) == 1024

    err_401, hdr_401, _ = call_api("GET", "/api/v1/auth/me")
    print(f"[7] GET /api/v1/auth/me without JWT -> {err_401} content_type={hdr_401.get('Content-Type')}")
    assert err_401 == 401

    err_403, hdr_403, _ = call_api(
        "POST",
        "/api/v1/movies",
        payload={
            "title": "Blocked Movie",
            "slug": "blocked-movie-2026",
            "overview": "Check RBAC 403",
            "releaseYear": 2026,
            "durationMinutes": 10,
            "posterUrl": "https://cdn.mnp.local/posters/test.jpg",
            "director": "Tester",
            "genreIds": [],
        },
        headers=auth_headers,
    )
    print(f"[8] POST /api/v1/movies as normal user -> {err_403} content_type={hdr_403.get('Content-Type')}")
    assert err_403 == 403

    err_422, hdr_422, _ = call_api(
        "POST",
        "/api/v1/auth/register",
        payload={"email": "bad", "password": "123", "displayName": "A"},
    )
    print(f"[9] POST /api/v1/auth/register invalid payload -> {err_422} content_type={hdr_422.get('Content-Type')}")
    assert err_422 == 422

    print("ALL CORE DOCKER DEMO CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
