"""Integration tests for AI story analysis and alternate ending generation."""

from __future__ import annotations

from tests.pytest.conftest import assert_problem_details


def test_ai_story_returns_summary_plot_and_characters(client, seeded_catalog):
    sintel_id = seeded_catalog["movies"]["sintel"]
    res = client.get(f"/api/v1/movies/{sintel_id}/ai-story")
    assert res.status_code == 200
    body = res.get_json()
    assert body["movieId"] == sintel_id
    assert body["movieTitle"] == "Sintel"
    assert isinstance(body["summary"], str) and body["summary"]
    assert len(body["plot"]) == 3
    assert len(body["characters"]) >= 2

    bunny_id = seeded_catalog["movies"]["bunny"]
    res_bunny = client.get(f"/api/v1/movies/{bunny_id}/ai-story")
    assert res_bunny.status_code == 200
    assert len(res_bunny.get_json()["plot"]) == 3


def test_ai_ending_generates_with_tone_and_custom_prompt(client, seeded_catalog):
    sintel_id = seeded_catalog["movies"]["sintel"]
    res = client.post(
        f"/api/v1/movies/{sintel_id}/ai-ending",
        json={"tone": "happy", "customPrompt": "Scales nhận ra Sintel ngay từ cái nhìn đầu tiên"},
    )
    assert res.status_code == 200
    body = res.get_json()
    assert body["tone"] == "happy"
    assert "Scales nhận ra Sintel ngay từ cái nhìn đầu tiên" in body["endingText"]
    assert body["epilogueBeat"]


def test_ai_ending_rejects_invalid_tone_with_422(client, seeded_catalog):
    sintel_id = seeded_catalog["movies"]["sintel"]
    res = client.post(
        f"/api/v1/movies/{sintel_id}/ai-ending",
        json={"tone": "sci-fi-musical"},
    )
    assert res.status_code == 422
    assert_problem_details(res, 422, "VALIDATION_ERROR")


def test_ai_endpoints_mask_hidden_movies_for_guest_and_allow_admin(client, admin_user, seeded_catalog):
    hidden_id = seeded_catalog["movies"]["hidden"]
    res_story = client.get(f"/api/v1/movies/{hidden_id}/ai-story")
    assert res_story.status_code == 404
    assert_problem_details(res_story, 404, "NOT_FOUND")

    res_ending = client.post(
        f"/api/v1/movies/{hidden_id}/ai-ending",
        json={"tone": "twist"},
    )
    assert res_ending.status_code == 404

    _, admin_headers = admin_user
    res_admin = client.get(f"/api/v1/movies/{hidden_id}/ai-story", headers=admin_headers)
    assert res_admin.status_code == 200
