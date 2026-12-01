"""Repositories package exports."""

from app.repositories.genre_repository import GenreRepository
from app.repositories.me_repository import MeRepository
from app.repositories.movie_repository import MovieRepository
from app.repositories.recommendation_repository import RecommendationRepository
from app.repositories.user_repository import UserRepository

__all__ = [
    "GenreRepository",
    "MeRepository",
    "MovieRepository",
    "RecommendationRepository",
    "UserRepository",
]
