"""Idempotent database seed script for MNP - Movie Navigator Promax.

Run from repo root or backend directory:
    python backend/scripts/seed.py

Safe to execute repeatedly (no duplicate-key errors, preserves existing records).
"""

from __future__ import annotations

import os
import sys
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import (  # noqa: E402
    Favorite,
    Genre,
    Movie,
    Rating,
    User,
    UserGenrePreference,
    WatchProgress,
)
from app.security.passwords import hash_password  # noqa: E402

DEFAULT_DEV_ADMIN_PASSWORD = "AdminDemo123!"
DEFAULT_DEV_USER_PASSWORD = "UserDemo123!"

SEED_USERS = [
    {
        "id": uuid.UUID("10000000-0000-4000-8000-000000000001"),
        "email": "admin@mnp.local",
        "display_name": "MNP Admin",
        "role": "admin",
        "status": "active",
    },
    {
        "id": uuid.UUID("10000000-0000-4000-8000-000000000002"),
        "email": "minh.nguyen@example.com",
        "display_name": "Nguyễn Văn Minh",
        "role": "user",
        "status": "active",
    },
    {
        "id": uuid.UUID("10000000-0000-4000-8000-000000000003"),
        "email": "lan.tran@example.com",
        "display_name": "Trần Thị Lan",
        "role": "user",
        "status": "active",
    },
]

SEED_GENRES = [
    {"id": uuid.UUID("20000000-0000-4000-8000-000000000001"), "name": "Hoạt hình", "slug": "animation"},
    {"id": uuid.UUID("20000000-0000-4000-8000-000000000002"), "name": "Khoa học viễn tưởng", "slug": "sci-fi"},
    {"id": uuid.UUID("20000000-0000-4000-8000-000000000003"), "name": "Hành động", "slug": "action"},
    {"id": uuid.UUID("20000000-0000-4000-8000-000000000004"), "name": "Phiêu lưu", "slug": "adventure"},
    {"id": uuid.UUID("20000000-0000-4000-8000-000000000005"), "name": "Hài hước", "slug": "comedy"},
    {"id": uuid.UUID("20000000-0000-4000-8000-000000000006"), "name": "Chính kịch", "slug": "drama"},
    {"id": uuid.UUID("20000000-0000-4000-8000-000000000007"), "name": "Giả tưởng", "slug": "fantasy"},
    {"id": uuid.UUID("20000000-0000-4000-8000-000000000008"), "name": "Kinh dị", "slug": "thriller"},
]

SEED_MOVIES = [
    # 3 published movies with sample MP4 video_path
    {
        "id": uuid.UUID("30000000-0000-4000-8000-000000000001"),
        "tmdb_id": 45745,
        "slug": "sintel-2010",
        "title": "Sintel",
        "description": "Một cô gái trẻ tên Sintel lên đường tìm kiếm chú rồng nhỏ Scales mà cô từng cứu và kết bạn.",
        "release_date": date(2010, 9, 27),
        "duration_seconds": 888,
        "poster_url": "https://cdn.mnp.local/posters/sintel.jpg",
        "video_path": "sintel-sample.mp4",
        "is_published": True,
        "director": "Colin Levy",
        "cast": ["Halina Reijn", "Thom Hoffman"],
        "genre_slugs": ["animation", "adventure", "fantasy"],
    },
    {
        "id": uuid.UUID("30000000-0000-4000-8000-000000000002"),
        "tmdb_id": 10378,
        "slug": "big-buck-bunny-2008",
        "title": "Big Buck Bunny",
        "description": "Chú thỏ khổng lồ hiền lành quyết định dạy cho ba kẻ bắt nạt trong rừng một bài học nhớ đời.",
        "release_date": date(2008, 4, 10),
        "duration_seconds": 596,
        "poster_url": "https://cdn.mnp.local/posters/big-buck-bunny.jpg",
        "video_path": "big-buck-bunny-sample.mp4",
        "is_published": True,
        "director": "Sacha Goedegebure",
        "cast": ["Big Buck Bunny", "Frank", "Rinky", "Gamera"],
        "genre_slugs": ["animation", "comedy"],
    },
    {
        "id": uuid.UUID("30000000-0000-4000-8000-000000000003"),
        "tmdb_id": 135825,
        "slug": "tears-of-steel-2012",
        "title": "Tears of Steel",
        "description": "Nhóm chiến binh và nhà khoa học tại Amsterdam tái hiện ký ức quá khứ để ngăn chặn đội quân robot hủy diệt.",
        "release_date": date(2012, 9, 26),
        "duration_seconds": 734,
        "poster_url": "https://cdn.mnp.local/posters/tears-of-steel.jpg",
        "video_path": "tears-of-steel-sample.mp4",
        "is_published": True,
        "director": "Ian Hubert",
        "cast": ["Derek de Lint", "Sergio Hasselbaink", "Vanja Rukavina"],
        "genre_slugs": ["sci-fi", "action"],
    },
    # 7 published metadata-only movies (video_path = None)
    {
        "id": uuid.UUID("30000000-0000-4000-8000-000000000004"),
        "tmdb_id": 13507,
        "slug": "elephants-dream-2006",
        "title": "Elephants Dream",
        "description": "Hai người bạn Proog và Emo khám phá thế giới máy móc siêu thực luôn biến đổi xung quanh họ.",
        "release_date": date(2006, 3, 24),
        "duration_seconds": 653,
        "poster_url": "https://cdn.mnp.local/posters/elephants-dream.jpg",
        "video_path": None,
        "is_published": True,
        "director": "Bassam Kurdali",
        "cast": ["Tygo Gernandt", "Cas Jansen"],
        "genre_slugs": ["animation", "sci-fi"],
    },
    {
        "id": uuid.UUID("30000000-0000-4000-8000-000000000005"),
        "tmdb_id": 592695,
        "slug": "spring-2019",
        "title": "Spring",
        "description": "Cô gái chăn cừu dũng cảm cùng chú chó nhỏ đối mặt với những linh hồn cổ đại để đưa mùa xuân trở lại.",
        "release_date": date(2019, 4, 4),
        "duration_seconds": 464,
        "poster_url": "https://cdn.mnp.local/posters/spring.jpg",
        "video_path": None,
        "is_published": True,
        "director": "Andy Goralczyk",
        "cast": ["Spring", "Autumn"],
        "genre_slugs": ["animation", "fantasy", "adventure"],
    },
    {
        "id": uuid.UUID("30000000-0000-4000-8000-000000000006"),
        "tmdb_id": 355020,
        "slug": "cosmos-laundromat-2015",
        "title": "Cosmos Laundromat",
        "description": "Chú cừu cô đơn Franck nhận được lời đề nghị sống vô số kiếp sống mới từ người bán hàng kỳ lạ Victor.",
        "release_date": date(2015, 8, 10),
        "duration_seconds": 730,
        "poster_url": "https://cdn.mnp.local/posters/cosmos-laundromat.jpg",
        "video_path": None,
        "is_published": True,
        "director": "Mathieu Auvray",
        "cast": ["Pierre Bokma", "Reinout Scholten van Aschat"],
        "genre_slugs": ["animation", "sci-fi", "comedy"],
    },
    {
        "id": uuid.UUID("30000000-0000-4000-8000-000000000007"),
        "tmdb_id": 456529,
        "slug": "agent-327-2017",
        "title": "Agent 327: Operation Barbershop",
        "description": "Điệp viên Hendrik IJzerbroot bước vào tiệm cắt tóc bình thường nhưng sớm rơi vào ổ phục kích của tổ chức tội phạm.",
        "release_date": date(2017, 5, 15),
        "duration_seconds": 231,
        "poster_url": "https://cdn.mnp.local/posters/agent-327.jpg",
        "video_path": None,
        "is_published": True,
        "director": "Hjalti Hjalmarsson",
        "cast": ["Hendrik IJzerbroot", "Boris Kloris"],
        "genre_slugs": ["animation", "action", "comedy"],
    },
    {
        "id": uuid.UUID("30000000-0000-4000-8000-000000000008"),
        "tmdb_id": 1061634,
        "slug": "charge-2022",
        "title": "Charge",
        "description": "Trong thành phố thiếu năng lượng tương lai, một người đàn ông đột nhập nhà máy bị robot canh giữ để lấy lõi pin.",
        "release_date": date(2022, 12, 14),
        "duration_seconds": 260,
        "poster_url": "https://cdn.mnp.local/posters/charge.jpg",
        "video_path": None,
        "is_published": True,
        "director": "Hjalti Hjalmarsson",
        "cast": ["Scavenger", "Sentinel Bot"],
        "genre_slugs": ["sci-fi", "action", "thriller"],
    },
    {
        "id": uuid.UUID("30000000-0000-4000-8000-000000000009"),
        "tmdb_id": 709561,
        "slug": "coffee-run-2020",
        "title": "Coffee Run",
        "description": "Chuyến chạy bộ đầy cảm xúc xuyên qua những lát cắt ký ức và nỗi buồn sau một tách cà phê đắng.",
        "release_date": date(2020, 5, 29),
        "duration_seconds": 185,
        "poster_url": "https://cdn.mnp.local/posters/coffee-run.jpg",
        "video_path": None,
        "is_published": True,
        "director": "Hjalti Hjalmarsson",
        "cast": ["Runner"],
        "genre_slugs": ["animation", "drama"],
    },
    {
        "id": uuid.UUID("30000000-0000-4000-8000-000000000010"),
        "tmdb_id": 889962,
        "slug": "sprite-fright-2021",
        "title": "Sprite Fright",
        "description": "Nhóm thanh niên ồn ào cắm trại giữa khu rừng cổ và vô tình đánh thức bầy sinh vật rừng tinh quái.",
        "release_date": date(2021, 10, 29),
        "duration_seconds": 630,
        "poster_url": "https://cdn.mnp.local/posters/sprite-fright.jpg",
        "video_path": None,
        "is_published": True,
        "director": "Matthew Luhn",
        "cast": ["Ellie", "Jay", "Phil", "Victoria"],
        "genre_slugs": ["animation", "comedy", "thriller"],
    },
    # 2 hidden movies (is_published = False) for 404 masking & RBAC tests
    {
        "id": uuid.UUID("30000000-0000-4000-8000-000000000011"),
        "tmdb_id": None,
        "slug": "wing-it-draft-2023",
        "title": "Wing It! (Draft)",
        "description": "Bản nháp nội bộ chưa công khai về chú mèo kỹ sư chế tạo tên lửa tự chế.",
        "release_date": date(2023, 10, 20),
        "duration_seconds": 280,
        "poster_url": "https://cdn.mnp.local/posters/wing-it.jpg",
        "video_path": None,
        "is_published": False,
        "director": "Rik Schutte",
        "cast": ["Cat", "Dog"],
        "genre_slugs": ["animation", "comedy"],
    },
    {
        "id": uuid.UUID("30000000-0000-4000-8000-000000000012"),
        "tmdb_id": None,
        "slug": "project-heist-internal-2025",
        "title": "Project Heist (Internal)",
        "description": "Phim thử nghiệm nội bộ đang ẩn để kiểm chứng cơ chế che phim hidden trả 404.",
        "release_date": date(2025, 2, 1),
        "duration_seconds": 420,
        "poster_url": "https://cdn.mnp.local/posters/project-heist.jpg",
        "video_path": "heist-internal.mp4",
        "is_published": False,
        "director": "Internal Studio",
        "cast": ["Agent Zero"],
        "genre_slugs": ["action", "thriller"],
    },
]

SEED_PREFERENCES = {
    "minh.nguyen@example.com": ["animation", "sci-fi"],
    "lan.tran@example.com": ["drama"],
}

SEED_FAVORITES = [
    ("minh.nguyen@example.com", "sintel-2010", datetime(2026, 11, 24, 3, 0, 0, tzinfo=timezone.utc)),
    ("minh.nguyen@example.com", "tears-of-steel-2012", datetime(2026, 11, 25, 8, 30, 0, tzinfo=timezone.utc)),
    ("lan.tran@example.com", "big-buck-bunny-2008", datetime(2026, 11, 26, 10, 15, 0, tzinfo=timezone.utc)),
]

SEED_RATINGS = [
    ("minh.nguyen@example.com", "sintel-2010", Decimal("4.5")),
    ("minh.nguyen@example.com", "big-buck-bunny-2008", Decimal("4.0")),
    ("minh.nguyen@example.com", "tears-of-steel-2012", Decimal("4.5")),
    ("lan.tran@example.com", "sintel-2010", Decimal("5.0")),
]

SEED_WATCH_PROGRESS = [
    ("minh.nguyen@example.com", "sintel-2010", 420, False, datetime(2026, 11, 27, 14, 0, 0, tzinfo=timezone.utc)),
    ("lan.tran@example.com", "big-buck-bunny-2008", 596, True, datetime(2026, 11, 27, 15, 0, 0, tzinfo=timezone.utc)),
]


def _resolve_seed_passwords(app_env: str) -> tuple[str, str]:
    admin_pw = os.getenv("SEED_ADMIN_PASSWORD", "").strip()
    user_pw = os.getenv("SEED_USER_PASSWORD", "").strip()
    if app_env == "production":
        if not admin_pw or not user_pw:
            raise RuntimeError(
                "SEED_ADMIN_PASSWORD and SEED_USER_PASSWORD must be provided in production."
            )
        return admin_pw, user_pw
    return admin_pw or DEFAULT_DEV_ADMIN_PASSWORD, user_pw or DEFAULT_DEV_USER_PASSWORD


def seed_database(*, app_env: str | None = None) -> dict[str, int]:
    """Insert baseline users, genres, movies, and sample interactions idempotently.

    Must be called inside an active Flask application context.
    Returns counters of newly created records per entity group.
    """
    resolved_env = (app_env or os.getenv("APP_ENV", "development")).strip().lower()
    admin_pw, user_pw = _resolve_seed_passwords(resolved_env)

    created = {
        "users": 0,
        "genres": 0,
        "movies": 0,
        "preferences": 0,
        "favorites": 0,
        "ratings": 0,
        "watch_progress": 0,
    }

    # 1. Users
    users_by_email: dict[str, User] = {}
    for spec in SEED_USERS:
        existing = db.session.scalar(select(User).where(User.email == spec["email"]))
        if existing is None:
            raw_pw = admin_pw if spec["role"] == "admin" else user_pw
            user = User(
                id=spec["id"],
                email=spec["email"],
                password_hash=hash_password(raw_pw),
                display_name=spec["display_name"],
                role=spec["role"],
                status=spec["status"],
            )
            db.session.add(user)
            users_by_email[spec["email"]] = user
            created["users"] += 1
        else:
            users_by_email[spec["email"]] = existing
    db.session.flush()

    # 2. Genres
    genres_by_slug: dict[str, Genre] = {}
    for spec in SEED_GENRES:
        existing = db.session.scalar(select(Genre).where(Genre.slug == spec["slug"]))
        if existing is None:
            genre = Genre(id=spec["id"], name=spec["name"], slug=spec["slug"])
            db.session.add(genre)
            genres_by_slug[spec["slug"]] = genre
            created["genres"] += 1
        else:
            genres_by_slug[spec["slug"]] = existing
    db.session.flush()

    # 3. Movies + movie_genres
    movies_by_slug: dict[str, Movie] = {}
    for spec in SEED_MOVIES:
        existing = db.session.scalar(select(Movie).where(Movie.slug == spec["slug"]))
        if existing is None:
            movie = Movie(
                id=spec["id"],
                tmdb_id=spec["tmdb_id"],
                slug=spec["slug"],
                title=spec["title"],
                description=spec["description"],
                release_date=spec["release_date"],
                duration_seconds=spec["duration_seconds"],
                poster_url=spec["poster_url"],
                video_path=spec["video_path"],
                is_published=spec["is_published"],
                director=spec["director"],
                cast=list(spec["cast"]),
                genres=[genres_by_slug[slug] for slug in spec["genre_slugs"]],
            )
            db.session.add(movie)
            movies_by_slug[spec["slug"]] = movie
            created["movies"] += 1
        else:
            movies_by_slug[spec["slug"]] = existing
    db.session.flush()

    # 4. User genre preferences
    for email, genre_slugs in SEED_PREFERENCES.items():
        user = users_by_email[email]
        for slug in genre_slugs:
            genre = genres_by_slug[slug]
            existing = db.session.get(UserGenrePreference, (user.id, genre.id))
            if existing is None:
                db.session.add(UserGenrePreference(user_id=user.id, genre_id=genre.id))
                created["preferences"] += 1

    # 5. Favorites
    for email, movie_slug, created_at in SEED_FAVORITES:
        user = users_by_email[email]
        movie = movies_by_slug[movie_slug]
        existing = db.session.get(Favorite, (user.id, movie.id))
        if existing is None:
            db.session.add(Favorite(user_id=user.id, movie_id=movie.id, created_at=created_at))
            created["favorites"] += 1

    # 6. Ratings
    for email, movie_slug, score in SEED_RATINGS:
        user = users_by_email[email]
        movie = movies_by_slug[movie_slug]
        existing = db.session.get(Rating, (user.id, movie.id))
        if existing is None:
            db.session.add(Rating(user_id=user.id, movie_id=movie.id, score=score))
            created["ratings"] += 1

    # 7. Watch progress
    for email, movie_slug, position_seconds, completed, updated_at in SEED_WATCH_PROGRESS:
        user = users_by_email[email]
        movie = movies_by_slug[movie_slug]
        existing = db.session.get(WatchProgress, (user.id, movie.id))
        if existing is None:
            db.session.add(
                WatchProgress(
                    user_id=user.id,
                    movie_id=movie.id,
                    position_seconds=position_seconds,
                    completed=completed,
                    updated_at=updated_at,
                )
            )
            created["watch_progress"] += 1

    db.session.commit()
    return created


def main() -> None:
    app = create_app()
    with app.app_context():
        summary = seed_database(app_env=app.config.get("APP_ENV"))
    total_new = sum(summary.values())
    print(f"[seed] Idempotent seed completed ({total_new} new rows): {summary}")


if __name__ == "__main__":
    main()
