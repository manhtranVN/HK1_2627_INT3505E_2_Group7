"""Content-based TF-IDF + cosine similarity recommendation engine with versioned caching."""

from __future__ import annotations

import os
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
from flask import current_app, has_app_context
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.errors.exceptions import not_found
from app.extensions import db
from app.models.movie import Movie
from app.repositories.recommendation_repository import (
    MovieWithStats,
    RecommendationRepository,
    UserInteractionProfile,
)
from app.schemas.recommendation_schema import (
    serialize_recommendation_item,
    serialize_recommendation_result,
)

MODEL_VERSION = "1.0.0"
DEFAULT_TFIDF_CACHE_TTL_SECONDS = 300.0


@dataclass(frozen=True)
class _CachedGenre:
    """Session-independent immutable genre view compatible with serialize_genre()."""

    id: uuid.UUID
    name: str
    slug: str


@dataclass(frozen=True)
class _CachedMovie:
    """Session-independent immutable movie view compatible with serialize_movie_summary()."""

    id: uuid.UUID
    title: str
    slug: str
    release_date: date | None
    duration_seconds: int
    poster_url: str | None
    video_path: str | None
    is_published: bool
    genres: tuple[_CachedGenre, ...]


@dataclass(frozen=True)
class _TfidfCatalogSnapshot:
    """Immutable cached TF-IDF matrix and published catalog index."""

    version: int
    engine_id: int
    db_signature: tuple[int, str | None, int]
    built_at: float
    tfidf_matrix: Any
    index_by_id: dict[uuid.UUID, int]
    movies: tuple[_CachedMovie, ...]
    movies_by_id: dict[uuid.UUID, _CachedMovie]


def _parse_bool_flag(raw: Any, default: bool = True) -> bool:
    if raw is None:
        return default
    if isinstance(raw, bool):
        return raw
    text = str(raw).strip().lower()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off"}:
        return False
    return default


def _is_tfidf_cache_enabled() -> bool:
    if has_app_context() and "TFIDF_CACHE_ENABLED" in current_app.config:
        return _parse_bool_flag(current_app.config.get("TFIDF_CACHE_ENABLED"), default=True)
    return _parse_bool_flag(os.getenv("TFIDF_CACHE_ENABLED"), default=True)


def _get_tfidf_cache_ttl_seconds() -> float:
    raw: Any = None
    if has_app_context() and "TFIDF_CACHE_TTL_SECONDS" in current_app.config:
        raw = current_app.config.get("TFIDF_CACHE_TTL_SECONDS")
    else:
        raw = os.getenv("TFIDF_CACHE_TTL_SECONDS")
    if raw is None or str(raw).strip() == "":
        return DEFAULT_TFIDF_CACHE_TTL_SECONDS
    try:
        return max(0.0, float(raw))
    except (TypeError, ValueError):
        return DEFAULT_TFIDF_CACHE_TTL_SECONDS


def _to_cached_movie(movie: Movie) -> _CachedMovie:
    return _CachedMovie(
        id=movie.id,
        title=movie.title,
        slug=movie.slug,
        release_date=movie.release_date,
        duration_seconds=movie.duration_seconds,
        poster_url=movie.poster_url,
        video_path=movie.video_path,
        is_published=movie.is_published,
        genres=tuple(_CachedGenre(id=g.id, name=g.name, slug=g.slug) for g in movie.genres),
    )


def _build_movie_document(movie: Movie) -> str:
    """Build text representation from title, description, genres, director, and cast."""
    genre_tokens: list[str] = []
    for genre in movie.genres:
        if genre.name:
            genre_tokens.append(genre.name)
        if genre.slug:
            genre_tokens.append(genre.slug.replace("-", " "))

    cast_tokens = [actor.strip() for actor in (movie.cast or []) if isinstance(actor, str) and actor.strip()]
    parts = [
        movie.title or "",
        movie.description or "",
        " ".join(genre_tokens),
        movie.director or "",
        " ".join(cast_tokens),
    ]
    return " ".join(part.strip() for part in parts if part and part.strip()).lower()


def _fit_tfidf_matrix(entries: list[MovieWithStats]):
    """Vectorize published movie documents using TF-IDF (unigrams + bigrams)."""
    if not entries:
        return None, {}

    documents = [_build_movie_document(entry.movie) for entry in entries]
    if not any(documents):
        return None, {}

    try:
        vectorizer = TfidfVectorizer(
            lowercase=True,
            token_pattern=r"(?u)\b\w+\b",
            ngram_range=(1, 2),
        )
        matrix = vectorizer.fit_transform(documents)
    except ValueError:
        return None, {}

    index_by_id = {entry.movie.id: idx for idx, entry in enumerate(entries)}
    return matrix, index_by_id


class _VersionedTfidfCache:
    """Thread-safe in-memory versioned cache for the published catalog TF-IDF matrix.

    Combines explicit version invalidation on Admin catalog writes, a lightweight
    DB aggregate signature check (so multi-worker Gunicorn processes detect writes
    immediately), and a configurable TTL fallback.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._version: int = 1
        self._snapshot: _TfidfCatalogSnapshot | None = None
        self._hits: int = 0
        self._misses: int = 0
        self._invalidations: int = 0
        self._last_invalidation_reason: str | None = None

    def get_or_build(self) -> _TfidfCatalogSnapshot:
        engine_id = id(db.engine)
        db_signature = RecommendationRepository.get_catalog_signature()
        enabled = _is_tfidf_cache_enabled()
        ttl_seconds = _get_tfidf_cache_ttl_seconds()

        if not enabled:
            with self._lock:
                self._misses += 1
                version = self._version
            return self._build_snapshot(version=version, engine_id=engine_id, db_signature=db_signature)

        now = time.monotonic()
        with self._lock:
            snap = self._snapshot
            if (
                snap is not None
                and snap.version == self._version
                and snap.engine_id == engine_id
                and snap.db_signature == db_signature
                and ttl_seconds > 0.0
                and (now - snap.built_at) < ttl_seconds
            ):
                self._hits += 1
                return snap

            # Single-flight rebuild under lock avoids thundering-herd TfidfVectorizer refits
            self._misses += 1
            rebuilt = self._build_snapshot(
                version=self._version,
                engine_id=engine_id,
                db_signature=db_signature,
            )
            if rebuilt.tfidf_matrix is not None or not rebuilt.movies:
                self._snapshot = rebuilt
            else:
                self._snapshot = None
            return rebuilt

    @staticmethod
    def _build_snapshot(
        *,
        version: int,
        engine_id: int,
        db_signature: tuple[int, str | None, int],
    ) -> _TfidfCatalogSnapshot:
        published_entries = RecommendationRepository.list_published_movies_with_stats()
        tfidf_matrix, index_by_id = _fit_tfidf_matrix(published_entries)
        cached_movies = tuple(_to_cached_movie(entry.movie) for entry in published_entries)
        movies_by_id = {m.id: m for m in cached_movies}
        return _TfidfCatalogSnapshot(
            version=version,
            engine_id=engine_id,
            db_signature=db_signature,
            built_at=time.monotonic(),
            tfidf_matrix=tfidf_matrix,
            index_by_id=index_by_id,
            movies=cached_movies,
            movies_by_id=movies_by_id,
        )

    def invalidate(self, reason: str = "manual") -> int:
        with self._lock:
            self._version += 1
            self._snapshot = None
            self._invalidations += 1
            self._last_invalidation_reason = reason
            return self._version

    def reset(self) -> None:
        with self._lock:
            self._version = 1
            self._snapshot = None
            self._hits = 0
            self._misses = 0
            self._invalidations = 0
            self._last_invalidation_reason = None

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total = self._hits + self._misses
            hit_rate = round(self._hits / total, 4) if total > 0 else 0.0
            cached_movies = len(self._snapshot.movies) if self._snapshot is not None else 0
            return {
                "enabled": _is_tfidf_cache_enabled(),
                "version": self._version,
                "hits": self._hits,
                "misses": self._misses,
                "invalidations": self._invalidations,
                "cachedMovies": cached_movies,
                "ttlSeconds": _get_tfidf_cache_ttl_seconds(),
                "hitRate": hit_rate,
                "lastInvalidationReason": self._last_invalidation_reason,
            }


_TFIDF_CACHE = _VersionedTfidfCache()


def _compute_positive_interaction_weights(
    profile: UserInteractionProfile,
    published_ids: set[uuid.UUID],
) -> dict[uuid.UUID, float]:
    """Derive positive preference weights per interacted published movie."""
    weights: dict[uuid.UUID, float] = {}

    for movie_id in profile.favorite_movie_ids:
        if movie_id in published_ids:
            weights[movie_id] = weights.get(movie_id, 0.0) + 1.5

    for movie_id, score in profile.ratings.items():
        if movie_id in published_ids and score >= 3.5:
            # 3.5 -> +1.25, 4.0 -> +1.5, 4.5 -> +1.75, 5.0 -> +2.0
            weights[movie_id] = weights.get(movie_id, 0.0) + (1.0 + (score - 3.0) * 0.5)

    for movie_id, (position_seconds, completed) in profile.watch_progress.items():
        if movie_id in published_ids and (completed or position_seconds > 0):
            weights[movie_id] = weights.get(movie_id, 0.0) + (0.8 if completed else 0.4)

    return weights


def _shared_genre_names(movie_a: Movie | _CachedMovie, movie_b: Movie | _CachedMovie) -> list[str]:
    ids_a = {g.id for g in movie_a.genres}
    return [g.name for g in movie_b.genres if g.id in ids_a]


def _sort_scored_candidates(
    scored: list[tuple[MovieWithStats, float, str]],
    limit: int,
) -> list[dict]:
    """Deterministic ordering: clamped serialized score descending, then movie.id ascending."""
    scored.sort(
        key=lambda row: (
            -round(max(0.0, min(1.0, float(row[1]))), 4),
            str(row[0].movie.id),
        )
    )
    return [
        serialize_recommendation_item(
            entry.movie,
            avg_rating=entry.avg_rating,
            rating_count=entry.rating_count,
            score=score,
            reason=reason,
        )
        for entry, score, reason in scored[:limit]
    ]


def _rank_and_serialize_cached(
    scored: list[tuple[_CachedMovie, float, str]],
    limit: int,
    *,
    stats_by_id: dict[uuid.UUID, tuple[float, int]] | None = None,
) -> list[dict]:
    """Deterministically rank cached movie candidates and attach fresh rating aggregates."""
    scored.sort(
        key=lambda row: (
            -round(max(0.0, min(1.0, float(row[1]))), 4),
            str(row[0].id),
        )
    )
    top_rows = scored[:limit]
    if not top_rows:
        return []

    resolved_stats = (
        stats_by_id
        if stats_by_id is not None
        else RecommendationRepository.get_rating_stats_for_movies([movie.id for movie, _, _ in top_rows])
    )
    return [
        serialize_recommendation_item(
            movie,  # type: ignore[arg-type]
            avg_rating=resolved_stats.get(movie.id, (0.0, 0))[0],
            rating_count=resolved_stats.get(movie.id, (0.0, 0))[1],
            score=score,
            reason=reason,
        )
        for movie, score, reason in top_rows
    ]


class RecommendationService:
    """Implements GET /me/recommendations and GET /movies/{movieId}/similar."""

    @staticmethod
    def invalidate_cache(reason: str = "manual") -> int:
        """Invalidate the in-memory TF-IDF cache and bump its catalog version."""
        return _TFIDF_CACHE.invalidate(reason=reason)

    @staticmethod
    def get_cache_stats() -> dict[str, Any]:
        """Return diagnostic metrics for the in-memory versioned TF-IDF cache."""
        return _TFIDF_CACHE.stats()

    @staticmethod
    def reset_cache() -> None:
        """Reset cache contents and counters (primarily for isolated test runs)."""
        _TFIDF_CACHE.reset()

    @staticmethod
    def get_similar_movies(movie_id: uuid.UUID, *, limit: int = 10) -> dict:
        snapshot = _TFIDF_CACHE.get_or_build()
        source_movie = snapshot.movies_by_id.get(movie_id)
        if source_movie is None:
            raise not_found("Không tìm thấy phim công khai với movieId đã cho.")

        candidates = [movie for movie in snapshot.movies if movie.id != movie_id]
        if not candidates:
            return serialize_recommendation_result(
                items=[],
                strategy="genre_fallback",
                model_version=None,
            )

        # Strategy 1: content_based (cached TF-IDF matrix + cosine similarity)
        tfidf_matrix = snapshot.tfidf_matrix
        index_by_id = snapshot.index_by_id
        if tfidf_matrix is not None and movie_id in index_by_id:
            source_idx = index_by_id[movie_id]
            source_vec = tfidf_matrix[source_idx]
            candidate_indices = [index_by_id[movie.id] for movie in candidates]
            sims = cosine_similarity(source_vec, tfidf_matrix[candidate_indices]).ravel()

            content_scored: list[tuple[_CachedMovie, float, str]] = []
            for movie, sim_val in zip(candidates, sims):
                sim_score = float(sim_val)
                if sim_score <= 0.0:
                    continue
                shared = _shared_genre_names(source_movie, movie)
                if shared:
                    reason = (
                        f"Nội dung và thể loại {', '.join(shared)} tương tự phim nguồn "
                        f"'{source_movie.title}'."
                    )
                else:
                    reason = f"Nội dung và đội ngũ thực hiện tương tự phim nguồn '{source_movie.title}'."
                content_scored.append((movie, sim_score, reason))

            if content_scored:
                return serialize_recommendation_result(
                    items=_rank_and_serialize_cached(content_scored, limit),
                    strategy="content_based",
                    model_version=MODEL_VERSION,
                )

        # Strategy 2: genre_fallback (Jaccard overlap on genres)
        source_genre_ids = {g.id for g in source_movie.genres}
        genre_scored: list[tuple[_CachedMovie, float, str]] = []
        if source_genre_ids:
            for movie in candidates:
                cand_genre_ids = {g.id for g in movie.genres}
                overlap = source_genre_ids & cand_genre_ids
                if not overlap:
                    continue
                union_size = len(source_genre_ids | cand_genre_ids)
                jaccard = len(overlap) / union_size if union_size else 0.0
                shared_names = [g.name for g in movie.genres if g.id in overlap]
                reason = f"Cùng thể loại {', '.join(shared_names)} với phim nguồn '{source_movie.title}'."
                genre_scored.append((movie, jaccard, reason))

        return serialize_recommendation_result(
            items=_rank_and_serialize_cached(genre_scored, limit),
            strategy="genre_fallback",
            model_version=None,
        )

    @staticmethod
    def get_personal_recommendations(user_id: uuid.UUID, *, limit: int = 10) -> dict:
        snapshot = _TFIDF_CACHE.get_or_build()
        if not snapshot.movies:
            return serialize_recommendation_result(
                items=[],
                strategy="popular_fallback",
                model_version=None,
            )

        profile = RecommendationRepository.get_user_interaction_profile(user_id)
        published_by_id = snapshot.movies_by_id
        published_ids = set(published_by_id.keys())

        positive_weights = _compute_positive_interaction_weights(profile, published_ids)
        interacted_ids = (
            profile.favorite_movie_ids
            | set(profile.ratings.keys())
            | {mid for mid, (pos, comp) in profile.watch_progress.items() if comp or pos > 0}
        )
        unseen_movies = [movie for movie in snapshot.movies if movie.id not in interacted_ids]

        # Strategy 1: content_based (requires positive interaction history + unseen candidates)
        if positive_weights and unseen_movies:
            tfidf_matrix = snapshot.tfidf_matrix
            index_by_id = snapshot.index_by_id
            if tfidf_matrix is not None:
                valid_pos_ids = [mid for mid in positive_weights if mid in index_by_id]
                if valid_pos_ids:
                    pos_indices = [index_by_id[mid] for mid in valid_pos_ids]
                    weights_vec = np.array(
                        [positive_weights[mid] for mid in valid_pos_ids],
                        dtype=float,
                    )
                    pos_dense = tfidf_matrix[pos_indices].toarray()
                    user_profile_vec = np.average(pos_dense, axis=0, weights=weights_vec).reshape(1, -1)

                    cand_indices = [index_by_id[movie.id] for movie in unseen_movies]
                    cand_matrix = tfidf_matrix[cand_indices]
                    sims = cosine_similarity(user_profile_vec, cand_matrix).ravel()

                    # Anchor movie for human-readable explanation
                    top_anchor_id = max(valid_pos_ids, key=lambda mid: (positive_weights[mid], str(mid)))
                    top_anchor_movie = published_by_id[top_anchor_id]

                    content_scored: list[tuple[_CachedMovie, float, str]] = []
                    for movie, sim_val in zip(unseen_movies, sims):
                        sim_score = float(sim_val)
                        if sim_score <= 0.0:
                            continue
                        shared = _shared_genre_names(top_anchor_movie, movie)
                        if shared:
                            reason = (
                                f"Nội dung và thể loại {', '.join(shared)} tương tự "
                                f"'{top_anchor_movie.title}' mà bạn đã tương tác tích cực."
                            )
                        else:
                            reason = (
                                f"Nội dung tương tự các phim bạn yêu thích và đánh giá cao "
                                f"(như '{top_anchor_movie.title}')."
                            )
                        content_scored.append((movie, sim_score, reason))

                    if content_scored:
                        return serialize_recommendation_result(
                            items=_rank_and_serialize_cached(content_scored, limit),
                            strategy="content_based",
                            model_version=MODEL_VERSION,
                        )

        # Fallback strategies rely on fresh interaction aggregates (ratings + favorites)
        interaction_stats = RecommendationRepository.list_movie_interaction_stats()
        rating_stats_by_id = {mid: (vals[0], vals[1]) for mid, vals in interaction_stats.items()}

        # Strategy 2: genre_fallback (cold-start with selected preferred genres)
        if profile.preferred_genre_ids:
            genre_pool = unseen_movies if unseen_movies else list(snapshot.movies)
            genre_scored: list[tuple[_CachedMovie, float, str]] = []
            pref_count = len(profile.preferred_genre_ids)

            for movie in genre_pool:
                matched_genres = [
                    g.name for g in movie.genres if g.id in profile.preferred_genre_ids
                ]
                if not matched_genres:
                    continue
                avg_rating = interaction_stats.get(movie.id, (0.0, 0, 0))[0]
                overlap_ratio = len(matched_genres) / pref_count
                rating_factor = min(avg_rating, 5.0) / 5.0
                score = min(1.0, overlap_ratio * 0.7 + rating_factor * 0.3)
                reason = f"Phù hợp với thể loại yêu thích của bạn: {', '.join(matched_genres)}."
                genre_scored.append((movie, score, reason))

            if genre_scored:
                return serialize_recommendation_result(
                    items=_rank_and_serialize_cached(
                        genre_scored,
                        limit,
                        stats_by_id=rating_stats_by_id,
                    ),
                    strategy="genre_fallback",
                    model_version=None,
                )

        # Strategy 3: popular_fallback (cold-start without preferences or no genre match)
        pop_pool = unseen_movies if unseen_movies else list(snapshot.movies)
        raw_scores: list[tuple[_CachedMovie, float, float, int]] = []
        for movie in pop_pool:
            avg_rating, rating_count, favorite_count = interaction_stats.get(movie.id, (0.0, 0, 0))
            interaction_volume = rating_count + favorite_count
            raw_pop = (avg_rating * 0.6) + (min(interaction_volume, 50) / 50.0) * 2.0
            raw_scores.append((movie, raw_pop, avg_rating, rating_count))

        max_raw = max((val for _, val, _, _ in raw_scores), default=0.0)
        popular_scored: list[tuple[_CachedMovie, float, str]] = []
        for movie, raw_pop, avg_rating, rating_count in raw_scores:
            norm_score = (raw_pop / max_raw) if max_raw > 0.0 else 0.5
            if rating_count > 0:
                reason = (
                    f"Phim phổ biến trong danh mục với điểm trung bình "
                    f"{avg_rating:.1f}/5 ({rating_count} lượt đánh giá)."
                )
            else:
                reason = "Phim nổi bật trong danh mục công khai dành cho người dùng mới."
            popular_scored.append((movie, norm_score, reason))

        return serialize_recommendation_result(
            items=_rank_and_serialize_cached(
                popular_scored,
                limit,
                stats_by_id=rating_stats_by_id,
            ),
            strategy="popular_fallback",
            model_version=None,
        )
