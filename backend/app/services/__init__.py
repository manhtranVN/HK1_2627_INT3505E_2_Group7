"""Services package exports."""

from app.services.auth_service import AuthService
from app.services.genre_service import GenreService
from app.services.me_service import MeService
from app.services.movie_service import MovieService
from app.services.recommendation_service import RecommendationService

__all__ = [
    "AuthService",
    "GenreService",
    "MeService",
    "MovieService",
    "RecommendationService",
]
