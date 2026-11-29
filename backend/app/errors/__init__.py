"""Error package exports."""

from app.errors.exceptions import ProblemDetailsError
from app.errors.handlers import register_error_handlers

__all__ = ["ProblemDetailsError", "register_error_handlers"]
