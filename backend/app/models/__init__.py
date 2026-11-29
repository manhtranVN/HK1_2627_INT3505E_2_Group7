"""All 8 PostgreSQL ERD models exported for Alembic & Flask-SQLAlchemy metadata."""

from app.models.genre import Genre
from app.models.interactions import Favorite, Rating, UserGenrePreference, WatchProgress
from app.models.movie import Movie, MovieGenre
from app.models.user import User

__all__ = [
    "Favorite",
    "Genre",
    "Movie",
    "MovieGenre",
    "Rating",
    "User",
    "UserGenrePreference",
    "WatchProgress",
]
