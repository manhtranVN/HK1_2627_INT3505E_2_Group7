"""Unit tests and evaluation suite for RecommendationService (TF-IDF, fallbacks, tie-breaking, latency)."""

from __future__ import annotations

import time
import uuid
from datetime import date
from decimal import Decimal

import pytest

from app.errors.exceptions import ProblemDetailsError
from app.extensions import db
from app.models import Favorite, Genre, Movie, Rating, User, UserGenrePreference, WatchProgress
from app.repositories.recommendation_repository import MovieWithStats, UserInteractionProfile
from app.security import hash_password
from app.services import recommendation_service as rec_mod
from app.services.recommendation_service import (
    MODEL_VERSION,
    RecommendationService,
    _build_movie_document,
    _compute_positive_interaction_weights,
    _fit_tfidf_matrix,
    _sort_scored_candidates,
)


def _create_user(email: str = "ai.eval@example.com") -> User:
    user = User(
        email=email,
        password_hash=hash_password("UserPass123!"),
        display_name="AI Eval User",
        role="user",
        status="active",
    )
    db.session.add(user)
    db.session.flush()
    return user


def _make_movie(
    *,
    movie_id: uuid.UUID | None = None,
    title: str,
    slug: str,
    description: str = "",
    director: str | None = None,
    cast: list[str] | None = None,
    genres: list[Genre] | None = None,
    is_published: bool = True,
    release_year: int = 2022,
) -> Movie:
    return Movie(
        id=movie_id or uuid.uuid4(),
        title=title,
        slug=slug,
        description=description,
        release_date=date(release_year, 1, 15),
        duration_seconds=3600,
        poster_url=f"https://cdn.mnp.local/posters/{slug}.jpg",
        video_path=None,
        is_published=is_published,
        director=director,
        cast=cast or [],
        genres=genres or [],
    )


# ---------------------------------------------------------------------------
# 1. Pure Helper Units (TF-IDF fitting, weights, tie-breaker sorting)
# ---------------------------------------------------------------------------


class TestRecommendationHelpers:
    def test_build_movie_document_and_fit_tfidf_edge_cases(self, app):
        with app.app_context():
            assert _fit_tfidf_matrix([]) == (None, {})

            g_scifi = Genre(name="Khoa học viễn tưởng", slug="sci-fi")
            blank_movie = _make_movie(
                title="   ",
                slug="blank-doc",
                description="  ",
                director="  ",
                cast=["  "],
                genres=[],
            )
            assert _build_movie_document(blank_movie) == ""
            blank_entry = MovieWithStats(blank_movie, avg_rating=0.0, rating_count=0, favorite_count=0)
            assert _fit_tfidf_matrix([blank_entry]) == (None, {})

            punct_movie = _make_movie(
                title="--- !!!",
                slug="punct-only",
                description="... ???",
                genres=[],
            )
            punct_entry = MovieWithStats(punct_movie, avg_rating=0.0, rating_count=0, favorite_count=0)
            assert _fit_tfidf_matrix([punct_entry]) == (None, {})

            rich_movie = _make_movie(
                title="Nebula Drift",
                slug="nebula-drift",
                description="Orbital pilot survives deep space anomaly.",
                director="Elena Vance",
                cast=["  Marcus Chen ", ""],
                genres=[g_scifi],
            )
            doc = _build_movie_document(rich_movie)
            assert "nebula drift" in doc
            assert "sci fi" in doc
            assert "elena vance" in doc
            assert "marcus chen" in doc

    def test_compute_positive_interaction_weights_all_signals(self):
        m_all = uuid.uuid4()
        m_watch_partial = uuid.uuid4()
        m_watch_zero = uuid.uuid4()
        m_low_rating = uuid.uuid4()
        m_hidden = uuid.uuid4()

        published_ids = {m_all, m_watch_partial, m_watch_zero, m_low_rating}
        profile = UserInteractionProfile(
            favorite_movie_ids={m_all, m_hidden},
            ratings={
                m_all: 5.0,  # +2.0
                m_low_rating: 3.0,  # < 3.5 -> ignored
                m_hidden: 5.0,  # unpublished -> ignored
            },
            watch_progress={
                m_all: (3600, True),  # completed -> +0.8
                m_watch_partial: (120, False),  # partial > 0 -> +0.4
                m_watch_zero: (0, False),  # zero & not completed -> ignored
                m_hidden: (500, True),  # unpublished -> ignored
            },
            preferred_genre_ids=set(),
        )

        weights = _compute_positive_interaction_weights(profile, published_ids)
        assert weights[m_all] == pytest.approx(1.5 + 2.0 + 0.8)
        assert weights[m_watch_partial] == pytest.approx(0.4)
        assert m_watch_zero not in weights
        assert m_low_rating not in weights
        assert m_hidden not in weights

    def test_sort_scored_candidates_deterministic_tie_breaker_and_clamping(self, app):
        with app.app_context():
            id_a = uuid.UUID("10000000-0000-4000-8000-000000000001")
            id_b = uuid.UUID("10000000-0000-4000-8000-000000000002")
            id_c = uuid.UUID("10000000-0000-4000-8000-000000000003")

            e_a = MovieWithStats(_make_movie(movie_id=id_a, title="Alpha", slug="alpha"), 4.0, 2, 1)
            e_b = MovieWithStats(_make_movie(movie_id=id_b, title="Beta", slug="beta"), 4.0, 2, 1)
            e_c = MovieWithStats(_make_movie(movie_id=id_c, title="Gamma", slug="gamma"), 4.0, 2, 1)

            # 0.50004 and 0.50001 both serialize to 0.5000 -> tie must break by movie.id asc (id_a < id_b)
            # 1.00000002 (float drift) clamps to 1.0000 and ranks first
            items = _sort_scored_candidates(
                [
                    (e_b, 0.50004, "tie high raw"),
                    (e_a, 0.50001, "tie low raw"),
                    (e_c, 1.00000002, "clamped top"),
                ],
                limit=3,
            )
            assert [item["movie"]["id"] for item in items] == [str(id_c), str(id_a), str(id_b)]
            assert [item["score"] for item in items] == [1.0, 0.5, 0.5]


# ---------------------------------------------------------------------------
# 2. Similar Movies (`RecommendationService.get_similar_movies`)
# ---------------------------------------------------------------------------


class TestSimilarMoviesUnit:
    def test_similar_movies_tfidf_ranking_reasons_and_exclusions(self, app):
        with app.app_context():
            g_anim = Genre(name="Hoạt hình", slug="animation")
            g_drama = Genre(name="Chính kịch", slug="drama")
            g_doc = Genre(name="Tài liệu", slug="documentary")
            db.session.add_all([g_anim, g_drama, g_doc])
            db.session.flush()

            m_source = _make_movie(
                title="Sintel Dragon Quest",
                slug="sintel-dragon-quest",
                description="Young warrior journeys across frozen peaks searching for baby dragon Scales.",
                director="Colin Levy",
                cast=["Halina Reijn"],
                genres=[g_anim],
            )
            m_strong = _make_movie(
                title="Dragon Peak Chronicles",
                slug="dragon-peak-chronicles",
                description="Brave warrior rescues baby dragon across frozen mountain peaks.",
                director="Colin Levy",
                cast=["Halina Reijn"],
                genres=[g_anim],
            )
            m_crew_only = _make_movie(
                title="Amsterdam Nocturne",
                slug="amsterdam-nocturne",
                description="Quiet stage rehearsal in rainy autumn theatre.",
                director="Colin Levy",
                cast=["Halina Reijn"],
                genres=[g_drama],
            )
            m_disjoint = _make_movie(
                title="Coral Reef Biology",
                slug="coral-reef-biology",
                description="Marine plankton ecosystem under tropical ocean currents.",
                director="Kenji Sato",
                cast=["Aoi Tanaka"],
                genres=[g_doc],
            )
            m_hidden = _make_movie(
                title="Sintel Dragon Quest Director Cut",
                slug="sintel-dragon-quest-hidden",
                description="Young warrior journeys across frozen peaks searching for baby dragon Scales.",
                director="Colin Levy",
                cast=["Halina Reijn"],
                genres=[g_anim],
                is_published=False,
            )
            db.session.add_all([m_source, m_strong, m_crew_only, m_disjoint, m_hidden])
            db.session.commit()

            result = RecommendationService.get_similar_movies(m_source.id, limit=10)
            assert result["strategy"] == "content_based"
            assert result["modelVersion"] == MODEL_VERSION

            returned_ids = [item["movie"]["id"] for item in result["items"]]
            assert str(m_source.id) not in returned_ids
            assert str(m_hidden.id) not in returned_ids
            assert str(m_disjoint.id) not in returned_ids
            assert returned_ids == [str(m_strong.id), str(m_crew_only.id)]
            assert result["items"][0]["score"] > result["items"][1]["score"] > 0.0
            assert "Hoạt hình" in result["items"][0]["reason"]
            assert "đội ngũ thực hiện" in result["items"][1]["reason"]

            with pytest.raises(ProblemDetailsError) as exc_info:
                RecommendationService.get_similar_movies(m_hidden.id, limit=5)
            assert exc_info.value.status == 404
            assert exc_info.value.error_code == "NOT_FOUND"

    def test_similar_movies_deterministic_tie_breaker_by_movie_id(self, app):
        with app.app_context():
            g_scifi = Genre(name="Khoa học viễn tưởng", slug="sci-fi")
            db.session.add(g_scifi)
            db.session.flush()

            id_low = uuid.UUID("30000000-0000-4000-8000-000000000101")
            id_high = uuid.UUID("30000000-0000-4000-8000-000000000202")

            m_source = _make_movie(
                title="Orbital Signal",
                slug="orbital-signal",
                description="Deep space orbital station receives mysterious quantum signal.",
                director="Ian Hubert",
                cast=["Derek Lint"],
                genres=[g_scifi],
            )
            # Insert higher UUID first to confirm ordering does not rely on insertion order
            m_tie_high = _make_movie(
                movie_id=id_high,
                title="Quantum Station",
                slug="quantum-station-b",
                description="Deep space orbital station decodes mysterious quantum signal.",
                director="Ian Hubert",
                cast=["Derek Lint"],
                genres=[g_scifi],
            )
            m_tie_low = _make_movie(
                movie_id=id_low,
                title="Quantum Station",
                slug="quantum-station-a",
                description="Deep space orbital station decodes mysterious quantum signal.",
                director="Ian Hubert",
                cast=["Derek Lint"],
                genres=[g_scifi],
            )
            db.session.add_all([m_source, m_tie_high, m_tie_low])
            db.session.commit()

            result = RecommendationService.get_similar_movies(m_source.id, limit=5)
            assert result["strategy"] == "content_based"
            assert [item["movie"]["id"] for item in result["items"]] == [str(id_low), str(id_high)]
            assert result["items"][0]["score"] == result["items"][1]["score"]

            limited = RecommendationService.get_similar_movies(m_source.id, limit=1)
            assert [item["movie"]["id"] for item in limited["items"]] == [str(id_low)]

    def test_similar_movies_genre_fallback_jaccard_ranking(self, app, monkeypatch):
        with app.app_context():
            g_anim = Genre(name="Hoạt hình", slug="animation")
            g_scifi = Genre(name="Khoa học viễn tưởng", slug="sci-fi")
            g_drama = Genre(name="Chính kịch", slug="drama")
            db.session.add_all([g_anim, g_scifi, g_drama])
            db.session.flush()

            m_source = _make_movie(title="Source Film", slug="source-film", genres=[g_anim, g_scifi])
            m_exact = _make_movie(title="Exact Genre Match", slug="exact-genre", genres=[g_anim, g_scifi])
            m_partial = _make_movie(title="Partial Genre Match", slug="partial-genre", genres=[g_anim, g_drama])
            m_unrelated = _make_movie(title="Unrelated Genre", slug="unrelated-genre", genres=[g_drama])
            m_hidden = _make_movie(
                title="Hidden Exact Match",
                slug="hidden-exact",
                genres=[g_anim, g_scifi],
                is_published=False,
            )
            db.session.add_all([m_source, m_exact, m_partial, m_unrelated, m_hidden])
            db.session.commit()

            # Force TF-IDF path to return empty matrix so Jaccard genre_fallback executes
            monkeypatch.setattr(rec_mod, "_fit_tfidf_matrix", lambda entries: (None, {}))

            result = RecommendationService.get_similar_movies(m_source.id, limit=5)
            assert result["strategy"] == "genre_fallback"
            assert result["modelVersion"] is None
            assert [item["movie"]["id"] for item in result["items"]] == [str(m_exact.id), str(m_partial.id)]
            assert result["items"][0]["score"] == 1.0  # 2 / 2
            assert result["items"][1]["score"] == pytest.approx(1 / 3, abs=1e-4)  # 1 / 3
            assert "Cùng thể loại" in result["items"][0]["reason"]


# ---------------------------------------------------------------------------
# 3. Personal Recommendations (`RecommendationService.get_personal_recommendations`)
# ---------------------------------------------------------------------------


class TestPersonalRecommendationsUnit:
    def test_personal_recommendations_empty_catalog_returns_popular_fallback(self, app):
        with app.app_context():
            user = _create_user("empty.catalog@example.com")
            db.session.commit()

            result = RecommendationService.get_personal_recommendations(user.id, limit=5)
            assert result["items"] == []
            assert result["strategy"] == "popular_fallback"
            assert result["modelVersion"] is None

    def test_personal_recommendations_weighted_tfidf_ranking_and_interaction_exclusions(self, app):
        with app.app_context():
            user = _create_user("weighted.user@example.com")
            g_scifi = Genre(name="Khoa học viễn tưởng", slug="sci-fi")
            g_drama = Genre(name="Chính kịch", slug="drama")
            g_comedy = Genre(name="Hài", slug="comedy")
            db.session.add_all([g_scifi, g_drama, g_comedy])
            db.session.flush()

            m_scifi_anchor = _make_movie(
                title="Cybernetic Horizon",
                slug="cybernetic-horizon",
                description="Cybernetic robots defend futuristic quantum laboratory on Mars.",
                director="Ian Hubert",
                cast=["Derek Lint"],
                genres=[g_scifi],
            )
            m_scifi_candidate = _make_movie(
                title="Quantum Mars Protocol",
                slug="quantum-mars-protocol",
                description="Futuristic cybernetic robots awaken inside abandoned Mars laboratory.",
                director="Ian Hubert",
                cast=["Derek Lint"],
                genres=[g_scifi],
            )
            m_crew_cross_genre = _make_movie(
                title="Studio Diary",
                slug="studio-diary",
                description="Behind the scenes portrait of creative team.",
                director="Ian Hubert",
                cast=["Derek Lint"],
                genres=[g_comedy],
            )
            m_drama_watched = _make_movie(
                title="Autumn Violin",
                slug="autumn-violin",
                description="Violinist plays quiet coastal concert during autumn rain.",
                director="Lan Anh",
                cast=["Minh Quan"],
                genres=[g_drama],
            )
            m_drama_candidate = _make_movie(
                title="Coastal Concert",
                slug="coastal-concert",
                description="Musicians perform quiet autumn violin recital by the harbor.",
                director="Lan Anh",
                cast=["Minh Quan"],
                genres=[g_drama],
            )
            m_low_rated = _make_movie(
                title="Slapstick Robots",
                slug="slapstick-robots",
                description="Clumsy cybernetic robots fail kitchen comedy challenge.",
                director="Other Dir",
                cast=["Comic Actor"],
                genres=[g_comedy],
            )
            m_hidden = _make_movie(
                title="Hidden Quantum Mars",
                slug="hidden-quantum-mars",
                description="Futuristic cybernetic robots defend quantum Mars laboratory.",
                director="Ian Hubert",
                cast=["Derek Lint"],
                genres=[g_scifi],
                is_published=False,
            )
            db.session.add_all(
                [
                    m_scifi_anchor,
                    m_scifi_candidate,
                    m_crew_cross_genre,
                    m_drama_watched,
                    m_drama_candidate,
                    m_low_rated,
                    m_hidden,
                ]
            )
            db.session.flush()

            # Strong positive weight on Sci-Fi anchor (favorite 1.5 + rating 5.0 -> 2.0 = 3.5)
            db.session.add(Favorite(user_id=user.id, movie_id=m_scifi_anchor.id))
            db.session.add(Rating(user_id=user.id, movie_id=m_scifi_anchor.id, score=Decimal("5.0")))
            # Weak positive weight on Drama (partial watch = 0.4)
            db.session.add(
                WatchProgress(user_id=user.id, movie_id=m_drama_watched.id, position_seconds=120, completed=False)
            )
            # Negative rating on Comedy (not positive, but still interacted -> must be excluded)
            db.session.add(Rating(user_id=user.id, movie_id=m_low_rated.id, score=Decimal("1.5")))
            db.session.commit()

            result = RecommendationService.get_personal_recommendations(user.id, limit=10)
            assert result["strategy"] == "content_based"
            assert result["modelVersion"] == MODEL_VERSION

            returned_ids = [item["movie"]["id"] for item in result["items"]]
            assert str(m_scifi_anchor.id) not in returned_ids
            assert str(m_drama_watched.id) not in returned_ids
            assert str(m_low_rated.id) not in returned_ids
            assert str(m_hidden.id) not in returned_ids

            # Strongly weighted Sci-Fi candidate must beat weakly weighted Drama candidate
            assert returned_ids[0] == str(m_scifi_candidate.id)
            assert returned_ids.index(str(m_scifi_candidate.id)) < returned_ids.index(str(m_drama_candidate.id))
            assert "Cybernetic Horizon" in result["items"][0]["reason"]

            cross_item = next(i for i in result["items"] if i["movie"]["id"] == str(m_crew_cross_genre.id))
            assert "yêu thích và đánh giá cao" in cross_item["reason"]

    def test_personal_recommendations_fallback_chain_transitions(self, app):
        with app.app_context():
            user = _create_user("fallback.user@example.com")
            other_user = _create_user("other.rater@example.com")
            g_anim = Genre(name="Hoạt hình", slug="animation")
            g_scifi = Genre(name="Khoa học viễn tưởng", slug="sci-fi")
            g_drama = Genre(name="Chính kịch", slug="drama")
            db.session.add_all([g_anim, g_scifi, g_drama])
            db.session.flush()

            m_both = _make_movie(
                title="Starlight Dragon",
                slug="starlight-dragon",
                description="Animated dragon explores distant galaxy starships.",
                director="Colin Levy",
                genres=[g_anim, g_scifi],
            )
            m_one = _make_movie(
                title="Galaxy Frontier",
                slug="galaxy-frontier",
                description="Starships navigate distant galaxy starlight storms.",
                director="Colin Levy",
                genres=[g_scifi],
            )
            m_drama = _make_movie(
                title="Silent Piano",
                slug="silent-piano",
                description="Quiet conservatory pianist practices classical sonata.",
                director="Lan Anh",
                genres=[g_drama],
            )
            db.session.add_all([m_both, m_one, m_drama])
            db.session.commit()

            # Stage 1: Cold-start with zero ratings anywhere -> popular_fallback with default 0.5 score
            r_zero = RecommendationService.get_personal_recommendations(user.id, limit=5)
            assert r_zero["strategy"] == "popular_fallback"
            assert r_zero["modelVersion"] is None
            assert all(item["score"] == 0.5 for item in r_zero["items"])
            assert "dành cho người dùng mới" in r_zero["items"][0]["reason"]

            # Stage 2: Another user rates m_drama 5.0 -> popular_fallback ranks m_drama #1 with normalized 1.0
            db.session.add(Rating(user_id=other_user.id, movie_id=m_drama.id, score=Decimal("5.0")))
            db.session.commit()
            r_pop = RecommendationService.get_personal_recommendations(user.id, limit=5)
            assert r_pop["strategy"] == "popular_fallback"
            assert r_pop["items"][0]["movie"]["id"] == str(m_drama.id)
            assert r_pop["items"][0]["score"] == 1.0
            assert "lượt đánh giá" in r_pop["items"][0]["reason"]

            # Stage 3: User sets preferred genres [animation, sci-fi] -> genre_fallback ranks 2-match above 1-match
            db.session.add_all(
                [
                    UserGenrePreference(user_id=user.id, genre_id=g_anim.id),
                    UserGenrePreference(user_id=user.id, genre_id=g_scifi.id),
                ]
            )
            db.session.commit()
            r_genre = RecommendationService.get_personal_recommendations(user.id, limit=5)
            assert r_genre["strategy"] == "genre_fallback"
            assert r_genre["modelVersion"] is None
            assert [item["movie"]["id"] for item in r_genre["items"]] == [str(m_both.id), str(m_one.id)]
            assert r_genre["items"][0]["score"] > r_genre["items"][1]["score"]

            # Stage 4: Low rating (2.0) on m_both -> still no positive weights -> stays genre_fallback & excludes m_both
            db.session.add(Rating(user_id=user.id, movie_id=m_both.id, score=Decimal("2.0")))
            db.session.commit()
            r_low = RecommendationService.get_personal_recommendations(user.id, limit=5)
            assert r_low["strategy"] == "genre_fallback"
            assert [item["movie"]["id"] for item in r_low["items"]] == [str(m_one.id)]

            # Stage 5: Completed watch on m_one (after removing low rating on m_both) -> content_based
            db.session.query(Rating).filter_by(user_id=user.id, movie_id=m_both.id).delete()
            db.session.add(
                WatchProgress(user_id=user.id, movie_id=m_one.id, position_seconds=3600, completed=True)
            )
            db.session.commit()
            r_cb = RecommendationService.get_personal_recommendations(user.id, limit=5)
            assert r_cb["strategy"] == "content_based"
            assert r_cb["modelVersion"] == MODEL_VERSION
            assert r_cb["items"][0]["movie"]["id"] == str(m_both.id)

            # Stage 6: All published movies interacted -> unseen_entries empty -> graceful fallback to genre_fallback
            db.session.add(Favorite(user_id=user.id, movie_id=m_both.id))
            db.session.add(Favorite(user_id=user.id, movie_id=m_drama.id))
            db.session.commit()
            r_exhausted_genre = RecommendationService.get_personal_recommendations(user.id, limit=5)
            assert r_exhausted_genre["strategy"] == "genre_fallback"
            assert len(r_exhausted_genre["items"]) == 2

            # Clear preferred genres too -> graceful fallback to popular_fallback
            db.session.query(UserGenrePreference).filter_by(user_id=user.id).delete()
            db.session.commit()
            r_exhausted_pop = RecommendationService.get_personal_recommendations(user.id, limit=5)
            assert r_exhausted_pop["strategy"] == "popular_fallback"
            assert len(r_exhausted_pop["items"]) == 3


# ---------------------------------------------------------------------------
# 4. Latency Evaluation on Scaled Catalog
# ---------------------------------------------------------------------------


class TestRecommendationLatencyEvaluation:
    def test_recommendation_latency_within_sla_on_scaled_catalog(self, app):
        with app.app_context():
            user = _create_user("latency.eval@example.com")
            genres = [
                Genre(name="Hoạt hình", slug="animation"),
                Genre(name="Khoa học viễn tưởng", slug="sci-fi"),
                Genre(name="Hành động", slug="action"),
                Genre(name="Chính kịch", slug="drama"),
                Genre(name="Hài", slug="comedy"),
            ]
            db.session.add_all(genres)
            db.session.flush()

            themes = [
                ("dragon quest valley warrior", "Colin Levy", ["Halina Reijn"]),
                ("cybernetic orbital station quantum", "Ian Hubert", ["Derek Lint"]),
                ("tactical heist chase city", "Marcus Cole", ["Elena Vance"]),
                ("autumn harbor violin musician", "Lan Anh", ["Minh Quan"]),
                ("slapstick kitchen festival circus", "Kenji Sato", ["Aoi Tanaka"]),
            ]

            published_movies: list[Movie] = []
            hidden_ids: set[str] = set()
            for idx in range(50):
                bucket = idx % len(themes)
                keywords, director, cast = themes[bucket]
                movie = _make_movie(
                    title=f"Eval Movie {idx:02d}",
                    slug=f"eval-movie-{idx:02d}",
                    description=f"Story {idx} about {keywords} episode {idx % 7}.",
                    director=director,
                    cast=cast,
                    genres=[genres[bucket]],
                    is_published=True,
                )
                published_movies.append(movie)

            hidden_movies = [
                _make_movie(
                    title=f"Hidden Eval {idx}",
                    slug=f"hidden-eval-{idx}",
                    description="dragon quest valley warrior cybernetic orbital",
                    director="Colin Levy",
                    cast=["Halina Reijn"],
                    genres=[genres[0]],
                    is_published=False,
                )
                for idx in range(5)
            ]
            for hm in hidden_movies:
                hidden_ids.add(str(hm.id))

            db.session.add_all(published_movies + hidden_movies)
            db.session.flush()

            db.session.add(Favorite(user_id=user.id, movie_id=published_movies[0].id))
            db.session.add(Rating(user_id=user.id, movie_id=published_movies[0].id, score=Decimal("5.0")))
            db.session.add(
                WatchProgress(user_id=user.id, movie_id=published_movies[5].id, position_seconds=600, completed=True)
            )
            db.session.commit()

            personal_times_ms: list[float] = []
            similar_times_ms: list[float] = []
            for _ in range(10):
                t0 = time.perf_counter()
                res_personal = RecommendationService.get_personal_recommendations(user.id, limit=10)
                personal_times_ms.append((time.perf_counter() - t0) * 1000.0)
                assert res_personal["strategy"] == "content_based"
                assert len(res_personal["items"]) == 10
                assert hidden_ids.isdisjoint({i["movie"]["id"] for i in res_personal["items"]})

                t1 = time.perf_counter()
                res_similar = RecommendationService.get_similar_movies(published_movies[0].id, limit=10)
                similar_times_ms.append((time.perf_counter() - t1) * 1000.0)
                assert res_similar["strategy"] == "content_based"
                assert len(res_similar["items"]) == 10
                assert str(published_movies[0].id) not in {i["movie"]["id"] for i in res_similar["items"]}
                assert hidden_ids.isdisjoint({i["movie"]["id"] for i in res_similar["items"]})

            avg_personal_ms = sum(personal_times_ms) / len(personal_times_ms)
            avg_similar_ms = sum(similar_times_ms) / len(similar_times_ms)
            assert avg_personal_ms < 500.0, f"Personal recommendation avg latency too high: {avg_personal_ms:.2f}ms"
            assert avg_similar_ms < 500.0, f"Similar movies avg latency too high: {avg_similar_ms:.2f}ms"
