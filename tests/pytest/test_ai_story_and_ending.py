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
    assert body["variation"] == 1
    assert "Scales nhận ra Sintel ngay từ cái nhìn đầu tiên" in body["endingText"]
    assert body["epilogueBeat"]
    assert len(body["scenes"]) == 3
    for idx, scene in enumerate(body["scenes"], 1):
        assert scene["sceneNumber"] == idx
        assert scene["heading"] and scene["camera"] and scene["action"] and scene["dialogue"]
    assert isinstance(body["flowPrompt"], str) and "Sintel" in body["flowPrompt"]
    assert body["storyboardUrl"] == "/storyboards/sintel-2010-happy.webp"
    assert body["videoUrl"].endswith("/media/endings/sintel-2010-happy.mp4")
    assert body["videoSource"] == "flow-demo-clip"
    assert [scene["imageUrl"] for scene in body["scenes"]] == [
        "/storyboards/sintel-2010-s1.webp",
        "/storyboards/sintel-2010-s2.webp",
        "/storyboards/sintel-2010-happy.webp",
    ]

    res_twist = client.post(
        f"/api/v1/movies/{sintel_id}/ai-ending",
        json={"tone": "twist"},
    )
    assert res_twist.status_code == 200
    body_twist = res_twist.get_json()
    assert body_twist["storyboardUrl"] == "/storyboards/sintel-2010-twist.webp"
    assert body_twist["videoUrl"].endswith("/media/endings/sintel-2010-twist.mp4")

    range_resp = client.get(
        "/media/endings/sintel-2010-happy.mp4",
        headers={"Range": "bytes=0-1023"},
    )
    assert range_resp.status_code == 206
    assert range_resp.mimetype.startswith("video/mp4")
    assert len(range_resp.data) == 1024

    res_var2 = client.post(
        f"/api/v1/movies/{sintel_id}/ai-ending",
        json={"tone": "happy", "variation": 2},
    )
    assert res_var2.status_code == 200
    body_var2 = res_var2.get_json()
    assert body_var2["variation"] == 2
    assert body_var2["alternateTitle"] != body["alternateTitle"]


def test_ai_ending_rejects_invalid_tone_and_variation_with_422(client, seeded_catalog):
    sintel_id = seeded_catalog["movies"]["sintel"]
    res = client.post(
        f"/api/v1/movies/{sintel_id}/ai-ending",
        json={"tone": "sci-fi-musical"},
    )
    assert res.status_code == 422
    assert_problem_details(res, 422, "VALIDATION_ERROR")

    res_var = client.post(
        f"/api/v1/movies/{sintel_id}/ai-ending",
        json={"tone": "twist", "variation": 99},
    )
    assert res_var.status_code == 422
    assert_problem_details(res_var, 422, "VALIDATION_ERROR")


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
