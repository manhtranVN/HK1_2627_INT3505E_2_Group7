"""Services package exports."""

from app.services.auth_service import AuthService
from app.services.genre_service import GenreService
from app.services.movie_service import MovieService

__all__ = ["AuthService", "GenreService", "MovieService"]
