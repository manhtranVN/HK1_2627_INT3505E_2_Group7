"""Tests for Auth endpoints (`POST /auth/register`, `POST /auth/login`, `GET /auth/me`)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import jwt

from conftest import assert_problem_details


def test_register_login_and_me_happy_path(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "Minh.Nguyen@Example.com",
            "password": "StrongPassword123!",
            "displayName": "Nguyễn Văn Minh",
        },
    )
    assert reg.status_code == 201
    assert reg.headers["Location"] == "/api/v1/auth/me"
    reg_body = reg.get_json()
    assert reg_body["tokenType"] == "Bearer"
    assert reg_body["expiresIn"] == 3600
    assert reg_body["user"]["email"] == "minh.nguyen@example.com"
    assert reg_body["user"]["role"] == "user"
    assert "passwordHash" not in reg_body["user"]
    assert "password_hash" not in reg_body["user"]

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "minh.nguyen@example.com", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    token = login.get_json()["accessToken"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    me_body = me.get_json()
    assert me_body["id"] == reg_body["user"]["id"]
    assert me_body["email"] == "minh.nguyen@example.com"


def test_register_ignores_client_supplied_role_and_blocks_duplicate_email(client):
    first = client.post(
        "/api/v1/auth/register",
        json={
            "email": "attacker@example.com",
            "password": "StrongPassword123!",
            "displayName": "Attacker",
            "role": "admin",
        },
    )
    assert first.status_code == 201
    assert first.get_json()["user"]["role"] == "user"

    dup = client.post(
        "/api/v1/auth/register",
        json={
            "email": "ATTACKER@example.com",
            "password": "StrongPassword123!",
            "displayName": "Duplicate",
        },
    )
    assert_problem_details(dup, 409, "EMAIL_ALREADY_EXISTS")


def test_auth_validation_and_error_cases(client, regular_user, app):
    bad_json = client.post("/api/v1/auth/login", data="{bad", content_type="application/json")
    assert_problem_details(bad_json, 400, "BAD_REQUEST")

    invalid_reg = client.post(
        "/api/v1/auth/register",
        json={"email": "not-an-email", "password": "short", "displayName": "A"},
    )
    body_422 = assert_problem_details(invalid_reg, 422, "VALIDATION_ERROR")
    fields = {err["field"] for err in body_422["errors"]}
    assert fields == {"email", "password", "displayName"}

    wrong_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "user@example.com", "password": "WrongPassword!"},
    )
    assert_problem_details(wrong_pw, 401, "UNAUTHORIZED")

    missing_jwt = client.get("/api/v1/auth/me")
    assert_problem_details(missing_jwt, 401, "UNAUTHORIZED")

    bad_jwt = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not.a.jwt"})
    assert_problem_details(bad_jwt, 401, "UNAUTHORIZED")

    user, _ = regular_user
    expired_token = jwt.encode(
        {
            "sub": str(user.id),
            "role": user.role,
            "iat": int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp()),
            "exp": int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp()),
            "jti": str(uuid.uuid4()),
        },
        app.config["JWT_SECRET_KEY"],
        algorithm="HS256",
    )
    exp_resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_token}"})
    assert_problem_details(exp_resp, 401, "TOKEN_EXPIRED")
