"""Unit tests for AuthService, MovieService, MeService, GenreService, security, and validators."""

from __future__ import annotations

import time
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import jwt
import pytest
from sqlalchemy.exc import IntegrityError
from werkzeug.datastructures import MultiDict

from app.config import _resolve_jwt_secret
from app.errors.exceptions import ProblemDetailsError
from app.extensions import db
from app.models import Genre, Movie, User
from app.repositories.me_repository import MeRepository
from app.schemas.auth_schema import validate_login_payload, validate_register_payload
from app.schemas.genre_schema import validate_create_genre_payload
from app.schemas.me_schema import (
    parse_me_pagination_query,
    validate_genre_preferences_payload,
    validate_rating_payload,
    validate_watch_progress_payload,
)
from app.schemas.movie_schema import (
    parse_bool_query,
    parse_int_query,
    parse_movie_list_query,
    validate_create_movie_payload,
    validate_update_movie_payload,
)
from app.schemas.recommendation_schema import parse_recommendation_limit_query
from app.schemas.validators import (
    is_valid_email,
    is_valid_slug,
    is_valid_uri,
    parse_json_object,
    parse_uuid_v4,
    raise_if_errors,
    to_iso_utc,
)
from app.security.jwt_utils import decode_access_token, issue_access_token
from app.security.passwords import hash_password, verify_password
from app.services.auth_service import AuthService
from app.services.genre_service import GenreService
from app.services.me_service import MeService
from app.services.movie_service import MovieService


# ---------------------------------------------------------------------------
# 1. Core Validators (`app/schemas/validators.py`)
# ---------------------------------------------------------------------------


class TestCoreValidators:
    def test_parse_uuid_v4_valid_and_invalid(self):
        uid = uuid.uuid4()
        assert parse_uuid_v4(str(uid)) == uid
        assert parse_uuid_v4(uid) == uid

        for bad in ("", "not-a-uuid", None, 12345):
            with pytest.raises(ProblemDetailsError) as exc_info:
                parse_uuid_v4(bad, "movieId")  # type: ignore[arg-type]
            assert exc_info.value.status == 400
            assert exc_info.value.error_code == "BAD_REQUEST"

    def test_is_valid_uri(self):
        assert is_valid_uri("https://cdn.mnp.local/posters/sintel.jpg") is True
        assert is_valid_uri("http://localhost:5000/media/sintel-sample.mp4") is True

        for bad in (
            "",
            "   ",
            "ftp://files.example.com/a.mp4",
            "javascript:alert(1)",
            "https://exa mple.com/a.jpg",
            "http://:80/test",
            "http://",
            "/relative/path.mp4",
            None,
            123,
        ):
            assert is_valid_uri(bad) is False  # type: ignore[arg-type]

    def test_is_valid_slug(self):
        assert is_valid_slug("a") is True
        assert is_valid_slug("sci-fi") is True
        assert is_valid_slug("sintel-2010") is True

        for bad in ("", "Sci-Fi", "-leading", "trailing-", "double--dash", "has space", "a_b", 123):
            assert is_valid_slug(bad) is False  # type: ignore[arg-type]

    def test_is_valid_email(self):
        assert is_valid_email("user@example.com") is True
        assert is_valid_email("a.b+tag@sub.domain.vn") is True

        too_long = ("a" * 250) + "@b.com"
        for bad in ("", "no-at.com", "a@b", "a b@c.com", "@domain.com", too_long, 123):
            assert is_valid_email(bad) is False  # type: ignore[arg-type]

    def test_raise_if_errors_and_to_iso_utc(self):
        raise_if_errors([])  # no-op

        with pytest.raises(ProblemDetailsError) as exc_info:
            raise_if_errors([{"field": "score", "message": "invalid"}])
        assert exc_info.value.status == 422
        assert exc_info.value.error_code == "VALIDATION_ERROR"
        assert "422 VALIDATION_ERROR" in str(exc_info.value)

        naive_dt = datetime(2026, 12, 7, 10, 30, 0)
        assert to_iso_utc(naive_dt) == "2026-12-07T10:30:00Z"

        vn_tz = timezone(timedelta(hours=7))
        aware_dt = datetime(2026, 12, 7, 17, 30, 0, tzinfo=vn_tz)
        assert to_iso_utc(aware_dt) == "2026-12-07T10:30:00Z"

    def test_parse_json_object_in_request_context(self, app):
        with app.test_request_context("/api/v1/auth/login", method="POST", json={"email": "a@b.com"}):
            assert parse_json_object() == {"email": "a@b.com"}

        with app.test_request_context("/api/v1/auth/login", method="POST", data="", content_type="application/json"):
            with pytest.raises(ProblemDetailsError) as exc:
                parse_json_object()
            assert exc.value.status == 400

        with app.test_request_context("/api/v1/auth/login", method="POST", data='{"a":1}', content_type="text/plain"):
            with pytest.raises(ProblemDetailsError) as exc:
                parse_json_object()
            assert exc.value.status == 415

        with app.test_request_context("/api/v1/auth/login", method="POST", data="{bad", content_type="application/json"):
            with pytest.raises(ProblemDetailsError) as exc:
                parse_json_object()
            assert exc.value.status == 400

        with app.test_request_context("/api/v1/auth/login", method="POST", data="[1,2]", content_type="application/json"):
            with pytest.raises(ProblemDetailsError) as exc:
                parse_json_object()
            assert exc.value.status == 400


# ---------------------------------------------------------------------------
# 2. Schema Validators (Auth, Genre, Movie, Me, Recommendations)
# ---------------------------------------------------------------------------


class TestSchemaValidators:
    def test_auth_schema_validators_and_bcrypt_72_byte_limit(self):
        ok = validate_register_payload(
            {
                "email": "  Alice@Example.COM ",
                "password": "a" * 72,
                "displayName": "  Alice  ",
            }
        )
        assert ok == {"email": "alice@example.com", "password": "a" * 72, "display_name": "Alice"}

        # 37 Vietnamese 2-byte characters = 74 UTF-8 bytes (> 72-byte bcrypt limit)
        with pytest.raises(ProblemDetailsError) as exc_utf8:
            validate_register_payload(
                {"email": "alice@example.com", "password": "á" * 37, "displayName": "Alice"}
            )
        assert exc_utf8.value.status == 422
        assert exc_utf8.value.errors[0]["field"] == "password"

        with pytest.raises(ProblemDetailsError) as exc_login:
            validate_login_payload({"email": "bad-email", "password": ""})
        assert {e["field"] for e in exc_login.value.errors} == {"email", "password"}

    def test_genre_schema_validator(self):
        cleaned = validate_create_genre_payload({"name": "  Hành động  ", "slug": "action-2026"})
        assert cleaned == {"name": "Hành động", "slug": "action-2026"}

        with pytest.raises(ProblemDetailsError) as exc:
            validate_create_genre_payload({"name": "   ", "slug": "Invalid_Slug"})
        assert {e["field"] for e in exc.value.errors} == {"name", "slug"}

    def test_movie_query_and_payload_validators(self):
        assert parse_bool_query(None, "includeHidden", default=False) is False
        assert parse_bool_query("true", "includeHidden") is True
        assert parse_bool_query("1", "includeHidden") is True
        assert parse_bool_query("FALSE", "includeHidden") is False
        assert parse_bool_query("0", "includeHidden") is False
        with pytest.raises(ProblemDetailsError) as exc_bool:
            parse_bool_query("yes", "includeHidden")
        assert exc_bool.value.status == 400

        assert parse_int_query(None, "page") is None
        assert parse_int_query(" 42 ", "page") == 42
        for bad_int in ("", "   ", "1_000", "3.14", "NaN"):
            with pytest.raises(ProblemDetailsError) as exc_int:
                parse_int_query(bad_int, "limit")
            assert exc_int.value.status == 400

        parsed_q = parse_movie_list_query(
            MultiDict(
                {
                    "page": "2",
                    "limit": "50",
                    "q": "  Sintel  ",
                    "genre": " animation ",
                    "year": "2010",
                    "sortBy": "popularity",
                    "sortOrder": "asc",
                    "includeHidden": "true",
                }
            )
        )
        assert parsed_q == {
            "page": 2,
            "limit": 50,
            "q": "Sintel",
            "genre": "animation",
            "year": 2010,
            "sort_by": "popularity",
            "sort_order": "asc",
            "include_hidden": True,
        }

        with pytest.raises(ProblemDetailsError) as exc_q:
            parse_movie_list_query(
                MultiDict({"page": "0", "limit": "0", "q": "   ", "genre": "", "year": "2101", "sortOrder": "up"})
            )
        assert {e["field"] for e in exc_q.value.errors} == {"page", "limit", "q", "genre", "year", "sortOrder"}

        gid = str(uuid.uuid4())
        created = validate_create_movie_payload(
            {
                "title": "  Sintel ",
                "slug": "sintel-2010",
                "overview": "A dragon story.",
                "releaseYear": 2010,
                "durationMinutes": 15,
                "posterUrl": "https://cdn.mnp.local/posters/sintel.jpg",
                "streamUrl": "https://cdn.mnp.local/videos/sintel.mp4",
                "director": "Colin Levy",
                "cast": ["Halina Reijn"],
                "genreIds": [gid],
                "tmdbId": 45745,
            }
        )
        assert created["is_published"] is True
        assert created["duration_seconds"] == 900
        assert created["genre_ids"] == [uuid.UUID(gid)]

        # Duplicate genreIds and invalid streamUrl fail validation
        with pytest.raises(ProblemDetailsError) as exc_dup:
            validate_update_movie_payload({"genreIds": [gid, gid], "streamUrl": "ftp://bad.local/x.mp4"})
        assert {e["field"] for e in exc_dup.value.errors} == {"genreIds", "streamUrl"}

        # Empty PATCH payload fails
        with pytest.raises(ProblemDetailsError) as exc_empty:
            validate_update_movie_payload({"unknownField": 1})
        assert exc_empty.value.status == 422

    def test_me_and_recommendation_schema_validators(self):
        assert parse_me_pagination_query(MultiDict({"page": "1", "limit": "100"})) == (1, 100)
        with pytest.raises(ProblemDetailsError) as exc_me_pg:
            parse_me_pagination_query(MultiDict({"limit": "0"}))
        assert exc_me_pg.value.status == 400

        assert validate_rating_payload({"score": 1}) == Decimal("1.0")
        assert validate_rating_payload({"score": 4.5}) == Decimal("4.5")
        for bad_payload in (
            {"score": 0.5},
            {"score": 5.5},
            {"score": float("nan")},
            {"score": float("inf")},
            {"score": -float("inf")},
            {"score": 4.5, "userId": str(uuid.uuid4())},
            {"score": 4.5, "extra": "nope"},
        ):
            with pytest.raises(ProblemDetailsError) as exc_r:
                validate_rating_payload(bad_payload)
            assert exc_r.value.status == 422

        assert validate_watch_progress_payload({"positionSeconds": 0, "completed": False}) == {
            "position_seconds": 0,
            "completed": False,
        }
        with pytest.raises(ProblemDetailsError) as exc_wp:
            validate_watch_progress_payload({"positionSeconds": -5, "completed": True, "user_id": "x"})
        assert {e["field"] for e in exc_wp.value.errors} == {"positionSeconds", "user_id"}

        twenty_ids = [str(uuid.uuid4()) for _ in range(20)]
        assert len(validate_genre_preferences_payload({"genreIds": twenty_ids})) == 20
        with pytest.raises(ProblemDetailsError) as exc_pref:
            validate_genre_preferences_payload({"genreIds": ["not-uuid", 123]})
        assert exc_pref.value.status == 422

        assert parse_recommendation_limit_query(MultiDict()) == 10
        assert parse_recommendation_limit_query(MultiDict({"limit": "1"})) == 1
        assert parse_recommendation_limit_query(MultiDict({"limit": "50"})) == 50
        with pytest.raises(ProblemDetailsError) as exc_rec:
            parse_recommendation_limit_query(MultiDict({"limit": "51"}))
        assert exc_rec.value.status == 422


# ---------------------------------------------------------------------------
# 3. AuthService Business Logic Unit Tests
# ---------------------------------------------------------------------------


class TestAuthService:
    def test_register_login_disabled_user_and_profile(self, app):
        with app.app_context():
            reg = AuthService.register(
                {
                    "email": "service.user@example.com",
                    "password": "ServicePass123!",
                    "display_name": "Service User",
                }
            )
            assert reg["tokenType"] == "Bearer"
            assert reg["user"]["role"] == "user"
            decoded = decode_access_token(reg["accessToken"], app.config["JWT_SECRET_KEY"])
            assert decoded["sub"] == reg["user"]["id"]
            assert decoded["role"] == "user"

            # Duplicate email raises 409 EMAIL_ALREADY_EXISTS
            with pytest.raises(ProblemDetailsError) as exc_dup:
                AuthService.register(
                    {
                        "email": "service.user@example.com",
                        "password": "AnotherPassword123!",
                        "display_name": "Dup",
                    }
                )
            assert exc_dup.value.status == 409
            assert exc_dup.value.error_code == "EMAIL_ALREADY_EXISTS"

            # Login success
            logged = AuthService.login({"email": "service.user@example.com", "password": "ServicePass123!"})
            assert logged["user"]["email"] == "service.user@example.com"

            # Wrong password & unknown email -> 401
            with pytest.raises(ProblemDetailsError) as exc_bad_pw:
                AuthService.login({"email": "service.user@example.com", "password": "WrongPassword!"})
            assert exc_bad_pw.value.status == 401

            with pytest.raises(ProblemDetailsError) as exc_missing:
                AuthService.login({"email": "nobody@example.com", "password": "ServicePass123!"})
            assert exc_missing.value.status == 401

            # Disabled user cannot log in -> 401
            user = db.session.get(User, uuid.UUID(reg["user"]["id"]))
            assert user is not None
            profile = AuthService.get_profile(user)
            assert profile["id"] == reg["user"]["id"]
            assert "password_hash" not in profile

            user.status = "disabled"
            db.session.commit()
            with pytest.raises(ProblemDetailsError) as exc_disabled:
                AuthService.login({"email": "service.user@example.com", "password": "ServicePass123!"})
            assert exc_disabled.value.status == 401


# ---------------------------------------------------------------------------
# 4. MovieService & GenreService Business Logic Unit Tests
# ---------------------------------------------------------------------------


class TestMovieAndGenreServices:
    def test_movie_service_list_sort_filter_and_masking(self, app, seeded_catalog):
        with app.app_context():
            anim_id = seeded_catalog["genres"]["animation"]
            hidden_uuid = uuid.UUID(seeded_catalog["movies"]["hidden"])

            # Filter by genre UUID and sort across all 5 sort keys
            for sort_by in ("createdAt", "releaseYear", "averageRating", "title", "popularity"):
                res = MovieService.list_movies(
                    {
                        "page": 1,
                        "limit": 20,
                        "q": None,
                        "genre": anim_id,
                        "year": None,
                        "sort_by": sort_by,
                        "sort_order": "asc",
                        "include_hidden": True,
                    },
                    caller_role="user",
                )
                assert res["meta"]["totalItems"] == 2

            # Admin requesting detail of hidden movie without include_hidden=True still gets 404
            with pytest.raises(ProblemDetailsError) as exc_admin_no_flag:
                MovieService.get_movie_detail(hidden_uuid, caller_role="admin", include_hidden=False)
            assert exc_admin_no_flag.value.status == 404

            # Admin with include_hidden=True succeeds
            hidden_detail = MovieService.get_movie_detail(hidden_uuid, caller_role="admin", include_hidden=True)
            assert hidden_detail["status"] == "hidden"

    def test_movie_service_create_update_conflicts_and_soft_delete(self, app, seeded_catalog):
        with app.app_context():
            anim_uuid = uuid.UUID(seeded_catalog["genres"]["animation"])
            scifi_uuid = uuid.UUID(seeded_catalog["genres"]["sci-fi"])

            # Duplicate tmdb_id on create -> 409 CONFLICT
            with pytest.raises(ProblemDetailsError) as exc_tmdb:
                MovieService.create_movie(
                    {
                        "title": "TMDB Collision",
                        "slug": "tmdb-collision",
                        "overview": "Desc",
                        "release_date": date(2024, 1, 1),
                        "duration_seconds": 600,
                        "poster_url": "https://cdn.mnp.local/posters/x.jpg",
                        "director": "Dir",
                        "cast": ["Actor"],
                        "genre_ids": [anim_uuid],
                        "tmdb_id": 45745,  # already used by Sintel
                        "is_published": True,
                    }
                )
            assert exc_tmdb.value.status == 409
            assert exc_tmdb.value.error_code == "CONFLICT"

            # Unknown genre UUID on create -> 422 VALIDATION_ERROR
            with pytest.raises(ProblemDetailsError) as exc_genre:
                MovieService.create_movie(
                    {
                        "title": "Bad Genre",
                        "slug": "bad-genre-movie",
                        "overview": "Desc",
                        "release_date": date(2024, 1, 1),
                        "duration_seconds": 600,
                        "poster_url": "https://cdn.mnp.local/posters/x.jpg",
                        "director": "Dir",
                        "cast": ["Actor"],
                        "genre_ids": [uuid.uuid4()],
                        "is_published": True,
                    }
                )
            assert exc_genre.value.status == 422

            # Valid create
            created = MovieService.create_movie(
                {
                    "title": "Unit Film",
                    "slug": "unit-film-2026",
                    "overview": "Initial overview",
                    "release_date": date(2026, 1, 1),
                    "duration_seconds": 720,
                    "poster_url": "https://cdn.mnp.local/posters/unit.jpg",
                    "video_path": "https://cdn.mnp.local/videos/unit.mp4",
                    "director": "Unit Dir",
                    "cast": ["Actor 1"],
                    "genre_ids": [anim_uuid],
                    "tmdb_id": 999001,
                    "is_published": True,
                }
            )
            movie_uuid = uuid.UUID(created["id"])

            # Update colliding slug or colliding tmdb_id -> 409
            with pytest.raises(ProblemDetailsError) as exc_upd_slug:
                MovieService.update_movie(movie_uuid, {"slug": "sintel-2010"})
            assert exc_upd_slug.value.status == 409
            assert exc_upd_slug.value.error_code == "SLUG_ALREADY_EXISTS"

            with pytest.raises(ProblemDetailsError) as exc_upd_tmdb:
                MovieService.update_movie(movie_uuid, {"tmdb_id": 45745})
            assert exc_upd_tmdb.value.status == 409

            # Full field update + restore/hide toggle
            updated = MovieService.update_movie(
                movie_uuid,
                {
                    "title": "Unit Film Updated",
                    "slug": "unit-film-2026-v2",
                    "overview": "New overview",
                    "release_date": date(2025, 1, 1),
                    "duration_seconds": 900,
                    "poster_url": "https://cdn.mnp.local/posters/unit2.jpg",
                    "video_path": "sintel-sample.mp4",
                    "director": "New Dir",
                    "cast": ["Actor A", "Actor B"],
                    "genre_ids": [scifi_uuid],
                    "tmdb_id": 999002,
                    "is_published": False,
                },
            )
            assert updated["title"] == "Unit Film Updated"
            assert updated["slug"] == "unit-film-2026-v2"
            assert updated["status"] == "hidden"
            assert updated["releaseYear"] == 2025
            assert updated["durationMinutes"] == 15
            assert updated["tmdbId"] == 999002
            assert updated["genres"][0]["slug"] == "sci-fi"

            # Update/delete unknown movie -> 404
            with pytest.raises(ProblemDetailsError) as exc_nf_upd:
                MovieService.update_movie(uuid.uuid4(), {"title": "Missing"})
            assert exc_nf_upd.value.status == 404

            with pytest.raises(ProblemDetailsError) as exc_nf_del:
                MovieService.delete_movie(uuid.uuid4())
            assert exc_nf_del.value.status == 404

            # Soft delete existing movie
            MovieService.delete_movie(movie_uuid)
            assert MovieService.get_movie_detail(movie_uuid, caller_role="admin", include_hidden=True)["status"] == "hidden"

    def test_genre_service_duplicate_name_case_insensitive_and_slug(self, app, seeded_catalog):
        with app.app_context():
            with pytest.raises(ProblemDetailsError) as exc_slug:
                GenreService.create_genre({"name": "New Name", "slug": "animation"})
            assert exc_slug.value.status == 409
            assert exc_slug.value.error_code == "SLUG_ALREADY_EXISTS"

            with pytest.raises(ProblemDetailsError) as exc_name:
                GenreService.create_genre({"name": "HOẠT HÌNH", "slug": "new-slug"})
            assert exc_name.value.status == 409
            assert exc_name.value.error_code == "CONFLICT"


# ---------------------------------------------------------------------------
# 5. MeService Business Logic Unit Tests (including race-condition fallback)
# ---------------------------------------------------------------------------


class TestMeService:
    def test_put_favorite_handles_concurrent_integrity_error_cleanly(self, app, regular_user, seeded_catalog, monkeypatch):
        user, _ = regular_user
        sintel_uuid = uuid.UUID(seeded_catalog["movies"]["sintel"])

        with app.app_context():
            # Seed the favorite row first, then simulate a race where get_favorite initially returns None
            # and create_favorite raises IntegrityError due to concurrent insert.
            MeService.put_favorite(user.id, sintel_uuid)

            real_get_favorite = MeRepository.get_favorite
            calls = {"count": 0}

            def _racy_get(uid, mid):
                calls["count"] += 1
                if calls["count"] == 1:
                    return None
                return real_get_favorite(uid, mid)

            def _boom_create(uid, mid):
                raise IntegrityError("INSERT INTO favorites", {}, Exception("UNIQUE constraint failed"))

            monkeypatch.setattr(MeRepository, "get_favorite", _racy_get)
            monkeypatch.setattr(MeRepository, "create_favorite", _boom_create)

            fav_dto, created = MeService.put_favorite(user.id, sintel_uuid)
            assert created is False
            assert fav_dto["movieId"] == str(sintel_uuid)

    def test_me_service_direct_business_rules_and_idempotency(self, app, regular_user, seeded_catalog):
        user, _ = regular_user
        sintel_uuid = uuid.UUID(seeded_catalog["movies"]["sintel"])
        bunny_uuid = uuid.UUID(seeded_catalog["movies"]["bunny"])
        hidden_uuid = uuid.UUID(seeded_catalog["movies"]["hidden"])
        anim_uuid = uuid.UUID(seeded_catalog["genres"]["animation"])
        scifi_uuid = uuid.UUID(seeded_catalog["genres"]["sci-fi"])

        with app.app_context():
            # Favorites: create -> repeat -> list -> delete
            fav1, created1 = MeService.put_favorite(user.id, sintel_uuid)
            assert created1 is True
            fav2, created2 = MeService.put_favorite(user.id, sintel_uuid)
            assert created2 is False
            assert fav2["createdAt"] == fav1["createdAt"]

            listed = MeService.list_favorites(user.id, page=1, limit=10)
            assert listed["meta"]["totalItems"] == 1
            MeService.delete_favorite(user.id, sintel_uuid)
            assert MeService.list_favorites(user.id, page=1, limit=10)["meta"]["totalItems"] == 0

            # Hidden movie rejected on favorite, rating, and watch progress
            for fn in (
                lambda: MeService.put_favorite(user.id, hidden_uuid),
                lambda: MeService.put_rating(user.id, hidden_uuid, Decimal("4.0")),
                lambda: MeService.put_watch_progress(user.id, hidden_uuid, position_seconds=10, completed=False),
            ):
                with pytest.raises(ProblemDetailsError) as exc_h:
                    fn()
                assert exc_h.value.status == 404

            # Rating: create -> same-score no-op -> update
            r1 = MeService.put_rating(user.id, bunny_uuid, Decimal("3.5"))
            time.sleep(0.02)
            r2 = MeService.put_rating(user.id, bunny_uuid, Decimal("3.5"))
            assert r2["updatedAt"] == r1["updatedAt"]
            time.sleep(0.02)
            r3 = MeService.put_rating(user.id, bunny_uuid, Decimal("5.0"))
            assert r3["score"] == 5.0
            assert r3["updatedAt"] != r1["updatedAt"]

            # Watch progress: movie without video_path -> 404; > duration -> 422; exact duration ok
            with pytest.raises(ProblemDetailsError) as exc_no_vid:
                MeService.put_watch_progress(user.id, bunny_uuid, position_seconds=10, completed=False)
            assert exc_no_vid.value.status == 404

            with pytest.raises(ProblemDetailsError) as exc_over:
                MeService.put_watch_progress(user.id, sintel_uuid, position_seconds=889, completed=False)
            assert exc_over.value.status == 422

            wp1 = MeService.put_watch_progress(user.id, sintel_uuid, position_seconds=300, completed=False)
            time.sleep(0.02)
            wp2 = MeService.put_watch_progress(user.id, sintel_uuid, position_seconds=300, completed=False)
            assert wp2["updatedAt"] == wp1["updatedAt"]
            assert MeService.list_continue_watching(user.id, page=1, limit=10)["meta"]["totalItems"] == 1

            wp3 = MeService.put_watch_progress(user.id, sintel_uuid, position_seconds=888, completed=True)
            assert wp3["completed"] is True
            assert MeService.list_continue_watching(user.id, page=1, limit=10)["meta"]["totalItems"] == 0

            # Genre preferences: deterministic order, reorder no-op, unknown 404 atomic rollback, clear []
            prefs1 = MeService.put_genre_preferences(user.id, [scifi_uuid, anim_uuid])
            assert prefs1["genreIds"] == sorted([str(anim_uuid), str(scifi_uuid)])

            prefs_reorder = MeService.put_genre_preferences(user.id, [anim_uuid, scifi_uuid])
            assert prefs_reorder == prefs1

            with pytest.raises(ProblemDetailsError) as exc_unknown_g:
                MeService.put_genre_preferences(user.id, [anim_uuid, uuid.uuid4()])
            assert exc_unknown_g.value.status == 404
            assert MeService.get_genre_preferences(user.id) == prefs1

            cleared = MeService.put_genre_preferences(user.id, [])
            assert cleared == {"genreIds": [], "genres": []}


# ---------------------------------------------------------------------------
# 6. Security & Production Config Guards
# ---------------------------------------------------------------------------


class TestSecurityAndConfigUnit:
    def test_password_hash_verify_and_corrupted_hash(self):
        hashed = hash_password("MyStrongPass123!")
        assert verify_password("MyStrongPass123!", hashed) is True
        assert verify_password("WrongPass!", hashed) is False
        assert verify_password("Anything", "not-a-bcrypt-hash") is False

    def test_jwt_missing_sub_bad_sub_and_malformed_auth_header(self, app, client, regular_user):
        secret = app.config["JWT_SECRET_KEY"]

        no_sub = jwt.encode({"role": "user"}, secret, algorithm="HS256")
        with pytest.raises(ProblemDetailsError) as exc_no_sub:
            decode_access_token(no_sub, secret)
        assert exc_no_sub.value.status == 401

        bad_sub = jwt.encode({"sub": "not-a-uuid", "role": "user"}, secret, algorithm="HS256")
        with pytest.raises(ProblemDetailsError) as exc_bad_sub:
            decode_access_token(bad_sub, secret)
        assert exc_bad_sub.value.status == 401

        # Malformed Authorization header format -> 401
        resp_basic = client.get("/api/v1/auth/me", headers={"Authorization": "Basic abc123"})
        assert resp_basic.status_code == 401

        # Disabled user carrying a valid JWT -> 401
        user, headers = regular_user
        with app.app_context():
            db_user = db.session.get(User, user.id)
            assert db_user is not None
            db_user.status = "disabled"
            db.session.commit()
        resp_disabled = client.get("/api/v1/auth/me", headers=headers)
        assert resp_disabled.status_code == 401

    def test_production_jwt_secret_guard(self, monkeypatch):
        monkeypatch.setenv("JWT_SECRET_KEY", "short")
        with pytest.raises(RuntimeError):
            _resolve_jwt_secret("production")

        monkeypatch.setenv("JWT_SECRET_KEY", "replace-with-a-very-long-placeholder-secret-value")
        with pytest.raises(RuntimeError):
            _resolve_jwt_secret("production")

        strong = "a-real-production-jwt-secret-key-at-least-32-bytes"
        monkeypatch.setenv("JWT_SECRET_KEY", strong)
        assert _resolve_jwt_secret("production") == strong
