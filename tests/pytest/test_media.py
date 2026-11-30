from __future__ import annotations

from urllib.parse import urlparse

from conftest import assert_problem_details


def test_stream_full_video_without_range_returns_200(client, tmp_path, app):
    video_bytes = b"\x00\x00\x00\x18ftypisom" + (b"ABCD" * 1024)
    sample = tmp_path / "demo.mp4"
    sample.write_bytes(video_bytes)
    app.config["MEDIA_DIR"] = str(tmp_path)

    resp = client.get("/media/demo.mp4")
    assert resp.status_code == 200
    assert resp.headers["Accept-Ranges"] == "bytes"
    assert resp.headers["Content-Type"].startswith("video/mp4")
    assert int(resp.headers["Content-Length"]) == len(video_bytes)
    assert resp.data == video_bytes


def test_stream_video_explicit_byte_range_returns_206(client, tmp_path, app):
    video_bytes = bytes(range(256)) * 16
    sample = tmp_path / "sintel-sample.mp4"
    sample.write_bytes(video_bytes)
    app.config["MEDIA_DIR"] = str(tmp_path)

    resp = client.get("/media/sintel-sample.mp4", headers={"Range": "bytes=0-1023"})
    assert resp.status_code == 206
    assert resp.headers["Accept-Ranges"] == "bytes"
    assert resp.headers["Content-Range"] == f"bytes 0-1023/{len(video_bytes)}"
    assert int(resp.headers["Content-Length"]) == 1024
    assert resp.data == video_bytes[:1024]


def test_stream_video_open_ended_and_suffix_ranges(client, tmp_path, app):
    video_bytes = b"0123456789" * 200
    sample = tmp_path / "bunny.mp4"
    sample.write_bytes(video_bytes)
    app.config["MEDIA_DIR"] = str(tmp_path)

    open_resp = client.get("/media/bunny.mp4", headers={"Range": "bytes=1500-"})
    assert open_resp.status_code == 206
    assert open_resp.headers["Content-Range"] == f"bytes 1500-{len(video_bytes) - 1}/{len(video_bytes)}"
    assert open_resp.data == video_bytes[1500:]

    suffix_resp = client.get("/media/bunny.mp4", headers={"Range": "bytes=-250"})
    assert suffix_resp.status_code == 206
    assert suffix_resp.headers["Content-Range"] == f"bytes {len(video_bytes) - 250}-{len(video_bytes) - 1}/{len(video_bytes)}"
    assert suffix_resp.data == video_bytes[-250:]


def test_stream_video_invalid_range_returns_416(client, tmp_path, app):
    sample = tmp_path / "short.mp4"
    sample.write_bytes(b"0123456789")
    app.config["MEDIA_DIR"] = str(tmp_path)

    resp = client.get("/media/short.mp4", headers={"Range": "bytes=500-"})
    assert resp.status_code == 416
    assert resp.headers["Content-Range"] == "bytes */10"


def test_stream_missing_or_traversal_returns_rfc7807_404(client, tmp_path, app):
    app.config["MEDIA_DIR"] = str(tmp_path)

    missing = client.get("/media/does-not-exist.mp4")
    assert_problem_details(missing, 404, "NOT_FOUND")

    traversal = client.get("/media/../../backend/app/config.py")
    assert traversal.status_code == 404


def test_seeded_movie_stream_url_serves_206_from_static_videos(client, seeded_catalog):
    sintel_id = seeded_catalog["movies"]["sintel"]
    detail = client.get(f"/api/v1/movies/{sintel_id}")
    assert detail.status_code == 200
    stream_url = detail.get_json()["streamUrl"]

    stream_path = urlparse(stream_url).path
    resp = client.get(stream_path, headers={"Range": "bytes=0-1023"})
    assert resp.status_code == 206
    assert resp.headers["Content-Range"].startswith("bytes 0-1023/")
    assert int(resp.headers["Content-Length"]) == 1024
