"""Content-based TF-IDF + cosine similarity recommendation engine with cold-start fallbacks."""

from __future__ import annotations

import uuid

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.errors.exceptions import not_found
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


def _shared_genre_names(movie_a: Movie, movie_b: Movie) -> list[str]:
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


class RecommendationService:
    """Implements GET /me/recommendations and GET /movies/{movieId}/similar."""

    @staticmethod
    def get_similar_movies(movie_id: uuid.UUID, *, limit: int = 10) -> dict:
        source_movie = RecommendationRepository.get_published_movie_by_id(movie_id)
        if source_movie is None:
            raise not_found("Không tìm thấy phim công khai với movieId đã cho.")

        published_entries = RecommendationRepository.list_published_movies_with_stats()
        candidates = [entry for entry in published_entries if entry.movie.id != movie_id]
        if not candidates:
            return serialize_recommendation_result(
                items=[],
                strategy="genre_fallback",
                model_version=None,
            )

        # Strategy 1: content_based (TF-IDF + cosine similarity)
        tfidf_matrix, index_by_id = _fit_tfidf_matrix(published_entries)
        if tfidf_matrix is not None and movie_id in index_by_id:
            source_idx = index_by_id[movie_id]
            source_vec = tfidf_matrix[source_idx]
            candidate_indices = [index_by_id[entry.movie.id] for entry in candidates]
            sims = cosine_similarity(source_vec, tfidf_matrix[candidate_indices]).ravel()

            content_scored: list[tuple[MovieWithStats, float, str]] = []
            for entry, sim_val in zip(candidates, sims):
                sim_score = float(sim_val)
                if sim_score <= 0.0:
                    continue
                shared = _shared_genre_names(source_movie, entry.movie)
                if shared:
                    reason = (
                        f"Nội dung và thể loại {', '.join(shared)} tương tự phim nguồn "
                        f"'{source_movie.title}'."
                    )
                else:
                    reason = f"Nội dung và đội ngũ thực hiện tương tự phim nguồn '{source_movie.title}'."
                content_scored.append((entry, sim_score, reason))

            if content_scored:
                return serialize_recommendation_result(
                    items=_sort_scored_candidates(content_scored, limit),
                    strategy="content_based",
                    model_version=MODEL_VERSION,
                )

        # Strategy 2: genre_fallback (Jaccard overlap on genres)
        source_genre_ids = {g.id for g in source_movie.genres}
        genre_scored: list[tuple[MovieWithStats, float, str]] = []
        if source_genre_ids:
            for entry in candidates:
                cand_genre_ids = {g.id for g in entry.movie.genres}
                overlap = source_genre_ids & cand_genre_ids
                if not overlap:
                    continue
                union_size = len(source_genre_ids | cand_genre_ids)
                jaccard = len(overlap) / union_size if union_size else 0.0
                shared_names = [g.name for g in entry.movie.genres if g.id in overlap]
                reason = f"Cùng thể loại {', '.join(shared_names)} với phim nguồn '{source_movie.title}'."
                genre_scored.append((entry, jaccard, reason))

        return serialize_recommendation_result(
            items=_sort_scored_candidates(genre_scored, limit),
            strategy="genre_fallback",
            model_version=None,
        )

    @staticmethod
    def get_personal_recommendations(user_id: uuid.UUID, *, limit: int = 10) -> dict:
        published_entries = RecommendationRepository.list_published_movies_with_stats()
        if not published_entries:
            return serialize_recommendation_result(
                items=[],
                strategy="popular_fallback",
                model_version=None,
            )

        profile = RecommendationRepository.get_user_interaction_profile(user_id)
        published_by_id = {entry.movie.id: entry for entry in published_entries}
        published_ids = set(published_by_id.keys())

        positive_weights = _compute_positive_interaction_weights(profile, published_ids)
        interacted_ids = (
            profile.favorite_movie_ids
            | set(profile.ratings.keys())
            | {mid for mid, (pos, comp) in profile.watch_progress.items() if comp or pos > 0}
        )
        unseen_entries = [entry for entry in published_entries if entry.movie.id not in interacted_ids]

        # Strategy 1: content_based (requires positive interaction history + unseen candidates)
        if positive_weights and unseen_entries:
            tfidf_matrix, index_by_id = _fit_tfidf_matrix(published_entries)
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

                    cand_indices = [index_by_id[entry.movie.id] for entry in unseen_entries]
                    cand_matrix = tfidf_matrix[cand_indices]
                    sims = cosine_similarity(user_profile_vec, cand_matrix).ravel()

                    # Anchor movie for human-readable explanation
                    top_anchor_id = max(valid_pos_ids, key=lambda mid: (positive_weights[mid], str(mid)))
                    top_anchor_movie = published_by_id[top_anchor_id].movie

                    content_scored: list[tuple[MovieWithStats, float, str]] = []
                    for entry, sim_val in zip(unseen_entries, sims):
                        sim_score = float(sim_val)
                        if sim_score <= 0.0:
                            continue
                        shared = _shared_genre_names(top_anchor_movie, entry.movie)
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
                        content_scored.append((entry, sim_score, reason))

                    if content_scored:
                        return serialize_recommendation_result(
                            items=_sort_scored_candidates(content_scored, limit),
                            strategy="content_based",
                            model_version=MODEL_VERSION,
                        )

        # Strategy 2: genre_fallback (cold-start with selected preferred genres)
        if profile.preferred_genre_ids:
            genre_pool = unseen_entries if unseen_entries else published_entries
            genre_scored: list[tuple[MovieWithStats, float, str]] = []
            pref_count = len(profile.preferred_genre_ids)

            for entry in genre_pool:
                matched_genres = [
                    g.name for g in entry.movie.genres if g.id in profile.preferred_genre_ids
                ]
                if not matched_genres:
                    continue
                overlap_ratio = len(matched_genres) / pref_count
                rating_factor = min(entry.avg_rating, 5.0) / 5.0
                score = min(1.0, overlap_ratio * 0.7 + rating_factor * 0.3)
                reason = f"Phù hợp với thể loại yêu thích của bạn: {', '.join(matched_genres)}."
                genre_scored.append((entry, score, reason))

            if genre_scored:
                return serialize_recommendation_result(
                    items=_sort_scored_candidates(genre_scored, limit),
                    strategy="genre_fallback",
                    model_version=None,
                )

        # Strategy 3: popular_fallback (cold-start without preferences or no genre match)
        pop_pool = unseen_entries if unseen_entries else published_entries
        raw_scores: list[tuple[MovieWithStats, float]] = []
        for entry in pop_pool:
            interaction_volume = entry.rating_count + entry.favorite_count
            raw_pop = (entry.avg_rating * 0.6) + (min(interaction_volume, 50) / 50.0) * 2.0
            raw_scores.append((entry, raw_pop))

        max_raw = max((val for _, val in raw_scores), default=0.0)
        popular_scored: list[tuple[MovieWithStats, float, str]] = []
        for entry, raw_pop in raw_scores:
            norm_score = (raw_pop / max_raw) if max_raw > 0.0 else 0.5
            if entry.rating_count > 0:
                reason = (
                    f"Phim phổ biến trong danh mục với điểm trung bình "
                    f"{entry.avg_rating:.1f}/5 ({entry.rating_count} lượt đánh giá)."
                )
            else:
                reason = "Phim nổi bật trong danh mục công khai dành cho người dùng mới."
            popular_scored.append((entry, norm_score, reason))

        return serialize_recommendation_result(
            items=_sort_scored_candidates(popular_scored, limit),
            strategy="popular_fallback",
            model_version=None,
        )
