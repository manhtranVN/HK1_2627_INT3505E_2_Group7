"""Tests for GET /api/v1/health, /docs Swagger UI, and /openapi.yaml."""

from __future__ import annotations

import yaml

from conftest import assert_problem_details


def test_health_ok(client):
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "ok"
    assert data["service"] == "mnp-api"
    assert data["version"] == "1.0.0"
    assert data["database"] == "ok"
    assert data["timestamp"].endswith("Z")


def test_swagger_ui_and_openapi_spec(client):
    root = client.get("/", follow_redirects=False)
    assert root.status_code == 302
    assert root.headers["Location"].endswith("/docs")

    docs = client.get("/docs")
    assert docs.status_code == 200
    assert b"SwaggerUIBundle" in docs.data

    spec_resp = client.get("/openapi.yaml")
    assert spec_resp.status_code == 200
    parsed = yaml.safe_load(spec_resp.data.decode("utf-8"))
    assert parsed["info"]["version"] == "1.0.0"
    assert len(parsed["paths"]) == 15


def test_unknown_route_returns_rfc7807_404(client):
    resp = client.get("/api/v1/does-not-exist")
    assert_problem_details(resp, 404, "NOT_FOUND")
