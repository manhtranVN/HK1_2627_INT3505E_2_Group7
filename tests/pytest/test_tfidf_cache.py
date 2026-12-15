"""Unit and HTTP integration tests for Week 15 In-Memory Versioned TF-IDF Cache."""

from __future__ import annotations

import concurrent.futures
import time
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest

from app import create_app
from app.config import TestingConfig
from app.extensions import db
from app.models import Genre, Movie
from app.repositories.recommendation_repository import RecommendationRepository
from app.services import recommendation_service as rec_mod
from app.services.recommendation_service import (
    RecommendationService,
    _get_tfidf_cache_ttl_seconds,
    _is_tfidf_cache_enabled,
    _parse_bool_flag,
    _rank_and_serialize_cached,
)


def _seed_pair_movies(app):
    with app.app_context():
        g_anim = Genre(name="Hoạt hình", slug="animation")
        g_scifi = Genre(name="Khoa học viễn tưởng", slug="sci-fi")
        db.session.add_all([g_anim, g_scifi])
        db.session.flush()

        m1 = Movie(
            title="Sintel Dragon Quest",
            slug="sintel-dragon-quest",
            description="Young warrior searches frozen mountains for baby dragon Scales.",
            release_date=date(2010, 9, 27),
            duration_seconds=888,
            poster_url="https://cdn.mnp.local/posters/sintel.jpg",
            video_path="sintel-sample.mp4",
            is_published=True,
            director="Colin Levy",
            cast=["Halina Reijn"],
            genres=[g_anim],
        )
        m2 = Movie(
            title="Dragon Peak Adventure",
            slug="dragon-peak-adventure",
            description="Brave warrior rescues baby dragon across frozen peaks.",
            release_date=date(2015, 5, 10),
            duration_seconds=600,
            poster_url="https://cdn.mnp.local/posters/dragon-peak.jpg",
            video_path=None,
            is_published=True,
            director="Colin Levy",
            cast=["Halina Reijn"],
            genres=[g_anim],
        )
        db.session.add_all([m1, m2])
        db.session.commit()
        return str(m1.id), str(m2.id), str(g_anim.id), str(g_scifi.id)


class TestTfidfCacheUnit:
    def test_cache_reuses_fitted_matrix_and_preserves_exact_parity_with_uncached(self, app, monkeypatch):
        m1_id, _, _, _ = _seed_pair_movies(app)
        fit_calls = 0
        original_fit = rec_mod._fit_tfidf_matrix

        def counting_fit(entries):
            nonlocal fit_calls
            fit_calls += 1
            return original_fit(entries)

        monkeypatch.setattr(rec_mod, "_fit_tfidf_matrix", counting_fit)

        with app.app_context():
            RecommendationService.reset_cache()

            # Warm build (miss #1)
            res_first = RecommendationService.get_similar_movies(uuid.UUID(m1_id), limit=5)
            # Subsequent hits reuse cached TF-IDF matrix without refitting
            res_second = RecommendationService.get_similar_movies(uuid.UUID(m1_id), limit=5)
            res_third = RecommendationService.get_similar_movies(uuid.UUID(m1_id), limit=5)

            assert fit_calls == 1
            stats = RecommendationService.get_cache_stats()
            assert stats["enabled"] is True
            assert stats["misses"] == 1
            assert stats["hits"] == 2
            assert stats["cachedMovies"] == 2
            assert stats["hitRate"] == pytest.approx(2 / 3, abs=1e-4)

            # Disable cache and verify uncached output matches cached output identically
            app.config["TFIDF_CACHE_ENABLED"] = False
            res_uncached = RecommendationService.get_similar_movies(uuid.UUID(m1_id), limit=5)
            assert fit_calls == 2
            assert res_first["items"] == res_second["items"] == res_third["items"] == res_uncached["items"]
            assert res_first["strategy"] == res_uncached["strategy"] == "content_based"
            assert res_first["modelVersion"] == res_uncached["modelVersion"] == "1.0.0"

    def test_cache_ttl_expiration_triggers_rebuild(self, app, monkeypatch):
        m1_id, _, _, _ = _seed_pair_movies(app)
        fit_calls = 0
        original_fit = rec_mod._fit_tfidf_matrix

        def counting_fit(entries):
            nonlocal fit_calls
            fit_calls += 1
            return original_fit(entries)

        monkeypatch.setattr(rec_mod, "_fit_tfidf_matrix", counting_fit)

        fake_clock = [1000.0]
        monkeypatch.setattr(rec_mod.time, "monotonic", lambda: fake_clock[0])

        with app.app_context():
            RecommendationService.reset_cache()
            app.config["TFIDF_CACHE_TTL_SECONDS"] = 60.0

            RecommendationService.get_similar_movies(uuid.UUID(m1_id), limit=5)
            assert fit_calls == 1

            fake_clock[0] = 1030.0  # within TTL -> cache hit
            RecommendationService.get_similar_movies(uuid.UUID(m1_id), limit=5)
            assert fit_calls == 1

            fake_clock[0] = 1061.0  # past TTL -> cache miss & rebuild
            RecommendationService.get_similar_movies(uuid.UUID(m1_id), limit=5)
            assert fit_calls == 2

    def test_cache_detects_cross_worker_db_mutation_via_signature(self, app, monkeypatch):
        m1_id, m2_id, _, _ = _seed_pair_movies(app)
        fit_calls = 0
        original_fit = rec_mod._fit_tfidf_matrix

        def counting_fit(entries):
            nonlocal fit_calls
            fit_calls += 1
            return original_fit(entries)

        monkeypatch.setattr(rec_mod, "_fit_tfidf_matrix", counting_fit)

        with app.app_context():
            RecommendationService.reset_cache()
            RecommendationService.get_similar_movies(uuid.UUID(m1_id), limit=5)
            assert fit_calls == 1

            # Simulate another Gunicorn worker updating a movie row directly in DB without calling invalidate_cache
            m2 = db.session.get(Movie, uuid.UUID(m2_id))
            assert m2 is not None
            m2.title = "Dragon Peak Director Cut"
            m2.updated_at = datetime.now(timezone.utc) + timedelta(seconds=5)
            db.session.commit()

            updated = RecommendationService.get_similar_movies(uuid.UUID(m1_id), limit=5)
            assert fit_calls == 2
            assert updated["items"][0]["movie"]["title"] == "Dragon Peak Director Cut"

    def test_config_flag_and_ttl_parsing_helpers(self, app, monkeypatch):
        assert _parse_bool_flag(None, default=True) is True
        assert _parse_bool_flag(True) is True
        assert _parse_bool_flag(False) is False
        assert _parse_bool_flag("yes") is True
        assert _parse_bool_flag("0") is False
        assert _parse_bool_flag("unexpected", default=False) is False

        monkeypatch.setenv("TFIDF_CACHE_ENABLED", "false")
        monkeypatch.setenv("TFIDF_CACHE_TTL_SECONDS", "invalid")
        assert _is_tfidf_cache_enabled() is False
        assert _get_tfidf_cache_ttl_seconds() == rec_mod.DEFAULT_TFIDF_CACHE_TTL_SECONDS

        monkeypatch.setenv("TFIDF_CACHE_TTL_SECONDS", "45.5")
        assert _get_tfidf_cache_ttl_seconds() == 45.5

        with app.app_context():
            app.config["TFIDF_CACHE_ENABLED"] = True
            app.config["TFIDF_CACHE_TTL_SECONDS"] = ""
            assert _is_tfidf_cache_enabled() is True
            assert _get_tfidf_cache_ttl_seconds() == rec_mod.DEFAULT_TFIDF_CACHE_TTL_SECONDS
            assert RecommendationRepository.get_rating_stats_for_movies([]) == {}
            assert RecommendationRepository.get_published_movie_by_id(uuid.uuid4()) is None
            assert _rank_and_serialize_cached([], limit=5) == []

    def test_thread_safe_concurrent_cache_access(self, tmp_path, monkeypatch):
        db_file = tmp_path / "concurrent_tfidf.db"

        class FileBackedTestConfig(TestingConfig):
            SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_file.as_posix()}?timeout=15"

        concurrent_app = create_app(FileBackedTestConfig)
        with concurrent_app.app_context():
            db.create_all()
        try:
            m1_id, _, _, _ = _seed_pair_movies(concurrent_app)
            fit_calls = 0
            original_fit = rec_mod._fit_tfidf_matrix

            def slow_fit(entries):
                nonlocal fit_calls
                fit_calls += 1
                time.sleep(0.02)
                return original_fit(entries)

            monkeypatch.setattr(rec_mod, "_fit_tfidf_matrix", slow_fit)

            with concurrent_app.app_context():
                RecommendationService.reset_cache()

            def worker():
                with concurrent_app.app_context():
                    try:
                        res = RecommendationService.get_similar_movies(uuid.UUID(m1_id), limit=5)
                        return res["strategy"], len(res["items"])
                    finally:
                        db.session.remove()

            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(lambda _: worker(), range(16)))

            assert all(strategy == "content_based" and count == 1 for strategy, count in results)
            # Single-flight lock ensures cold-cache concurrent burst fits TF-IDF exactly once
            assert fit_calls == 1
        finally:
            with concurrent_app.app_context():
                db.session.remove()
                db.drop_all()
                db.engine.dispose()


class TestTfidfCacheAdminInvalidationIntegration:
    def test_admin_movie_crud_and_genre_create_invalidate_cache_immediately(
        self,
        app,
        client,
        admin_user,
        seeded_catalog,
    ):
        _, admin_headers = admin_user
        sintel_id = seeded_catalog["movies"]["sintel"]
        anim_genre_id = seeded_catalog["genres"]["animation"]

        with app.app_context():
            RecommendationService.reset_cache()

        # 1. Populate cache via /similar
        r1 = client.get(f"/api/v1/movies/{sintel_id}/similar?limit=10")
        assert r1.status_code == 200
        before_stats = RecommendationService.get_cache_stats()
        assert before_stats["misses"] == 1
        assert before_stats["version"] == 1

        # Second call hits cache
        r2 = client.get(f"/api/v1/movies/{sintel_id}/similar?limit=10")
        assert r2.status_code == 200
        assert RecommendationService.get_cache_stats()["hits"] == 1

        # 2. Admin POST /movies -> invalidates cache immediately and new movie appears in /similar
        create_resp = client.post(
            "/api/v1/movies",
            headers=admin_headers,
            json={
                "title": "Sintel Scales Returns",
                "slug": "sintel-scales-returns",
                "overview": "Cô gái trẻ Sintel tiếp tục hành trình cùng chú rồng nhỏ Scales.",
                "releaseYear": 2026,
                "durationMinutes": 90,
                "posterUrl": "https://cdn.mnp.local/posters/sintel-returns.jpg",
                "director": "Colin Levy",
                "cast": ["Halina Reijn"],
                "genreIds": [anim_genre_id],
                "status": "published",
            },
        )
        assert create_resp.status_code == 201
        new_movie_id = create_resp.get_json()["id"]
        stats_after_create = RecommendationService.get_cache_stats()
        assert stats_after_create["version"] == 2
        assert stats_after_create["lastInvalidationReason"] == "movie_created"

        r3 = client.get(f"/api/v1/movies/{sintel_id}/similar?limit=10")
        assert r3.status_code == 200
        returned_ids = [item["movie"]["id"] for item in r3.get_json()["items"]]
        assert new_movie_id in returned_ids
        assert returned_ids[0] == new_movie_id

        # 3. Admin PATCH /movies/{id} -> invalidates cache & updated title reflects immediately
        patch_resp = client.patch(
            f"/api/v1/movies/{new_movie_id}",
            headers=admin_headers,
            json={"title": "Sintel Scales Awakens"},
        )
        assert patch_resp.status_code == 200
        stats_after_patch = RecommendationService.get_cache_stats()
        assert stats_after_patch["version"] == 3
        assert stats_after_patch["lastInvalidationReason"] == "movie_updated"

        r4 = client.get(f"/api/v1/movies/{sintel_id}/similar?limit=10")
        assert r4.status_code == 200
        assert r4.get_json()["items"][0]["movie"]["title"] == "Sintel Scales Awakens"

        # 4. Admin DELETE /movies/{id} (soft-delete hidden) -> invalidates cache & movie disappears
        del_resp = client.delete(f"/api/v1/movies/{new_movie_id}", headers=admin_headers)
        assert del_resp.status_code == 204
        stats_after_delete = RecommendationService.get_cache_stats()
        assert stats_after_delete["version"] == 4
        assert stats_after_delete["lastInvalidationReason"] == "movie_deleted"

        r5 = client.get(f"/api/v1/movies/{sintel_id}/similar?limit=10")
        assert r5.status_code == 200
        assert new_movie_id not in [item["movie"]["id"] for item in r5.get_json()["items"]]

        # 5. Admin POST /genres -> invalidates cache
        genre_resp = client.post(
            "/api/v1/genres",
            headers=admin_headers,
            json={"name": "Tài liệu khoa học", "slug": "science-doc"},
        )
        assert genre_resp.status_code == 201
        stats_after_genre = RecommendationService.get_cache_stats()
        assert stats_after_genre["version"] == 5
        assert stats_after_genre["lastInvalidationReason"] == "genre_created"
        assert stats_after_genre["invalidations"] == 4
