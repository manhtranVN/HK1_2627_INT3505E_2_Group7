"""Runnable Week 15 demo: illustrates v1 deprecation headers & v2 breaking change on consumers."""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path


def _http_get_live(url: str) -> tuple[int, dict[str, str], dict]:
    with urllib.request.urlopen(url, timeout=5) as resp:
        return resp.status, {k.lower(): v for k, v in resp.headers.items()}, json.loads(resp.read().decode("utf-8"))


def run_demo(base_url: str | None = None) -> None:
    if base_url:
        get_json = lambda path: _http_get_live(f"{base_url.rstrip('/')}{path}")
        mode = f"LIVE HTTP ({base_url})"
    else:
        repo_root = Path(__file__).resolve().parents[2]
        backend_dir = repo_root / "backend"
        if str(backend_dir) not in sys.path:
            sys.path.insert(0, str(backend_dir))
        from app import create_app
        from app.config import TestingConfig
        from app.extensions import db
        from app.models import Genre, Movie

        app = create_app(TestingConfig)
        with app.app_context():
            db.create_all()
            g = Genre(name="Hoạt hình", slug="animation")
            m1 = Movie(
                title="Sintel",
                slug="sintel-2010",
                description="Demo breaking change v1 vs v2",
                duration_seconds=888,
                poster_url="https://cdn.mnp.local/sintel.jpg",
                video_path="sintel-sample.mp4",
                is_published=True,
                director="Colin Levy",
                cast=["Halina Reijn"],
                genres=[g],
            )
            m2 = Movie(
                title="Big Buck Bunny",
                slug="big-buck-bunny-2008",
                description="Second item to exercise cursor pagination",
                duration_seconds=596,
                poster_url="https://cdn.mnp.local/bunny.jpg",
                is_published=True,
                director="Sacha Goedegebure",
                cast=["Bunny"],
                genres=[g],
            )
            db.session.add_all([g, m1, m2])
            db.session.commit()
        client = app.test_client()

        def get_json(path: str):
            r = client.get(path)
            return r.status_code, {k.lower(): v for k, v in r.headers.items()}, r.get_json()

        mode = "IN-MEMORY FLASK TEST CLIENT"

    print(f"=== MNP API Lifecycle Demo (v1 -> v2) [{mode}] ===")

    # 1. Consumer v1 calls /api/v1/movies (works + receives RFC 8594 notices)
    st, hdrs, v1_list = get_json("/api/v1/movies?q=Sintel&limit=1")
    assert st == 200 and hdrs.get("deprecation") == "true"
    movie_id = v1_list["items"][0]["id"]
    print(f"[1] GET /api/v1/movies?q=Sintel -> {st} | title={v1_list['items'][0]['title']}")
    print(f"    Lifecycle Headers -> Deprecation={hdrs.get('deprecation')} | Sunset={hdrs.get('sunset')} | Link={hdrs.get('link')}")

    # 2. Old v1 consumer reads flat fields from /api/v1/movies/{id}
    _, _, v1_detail = get_json(f"/api/v1/movies/{movie_id}")
    v1_stream = v1_detail["streamUrl"]
    print(f"[2] Old Consumer v1 on /api/v1 -> OK: streamUrl={v1_stream}, averageRating={v1_detail['averageRating']}")

    # 3. Same un-migrated v1 consumer switches blindly to /api/v2/movies/{id} -> breaking change!
    _, _, v2_detail = get_json(f"/api/v2/movies/{movie_id}")
    try:
        _ = v2_detail["streamUrl"]
        raise AssertionError("Expected KeyError for un-migrated v1 consumer on /api/v2")
    except KeyError as err:
        print(f"[3] Old Consumer v1 calling /api/v2 blindly -> BREAKING FAILURE: KeyError({err}) ('streamUrl' moved to 'playback.streamUrl')")

    # 4. Migrated v2 consumer reads cursor pagination + nested playback & rating
    _, _, v2_list = get_json("/api/v2/movies?limit=1")
    p = v2_list["pagination"]
    print(f"[4] Migrated Consumer v2 on /api/v2 -> OK: apiVersion={v2_list['apiVersion']} | nextCursor={p['nextCursor']} | playback={v2_detail['playback']}")


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1].startswith("http") else None
    run_demo(arg)
