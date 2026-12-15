"""HTTP security headers & rate-limit header propagation middleware."""

from __future__ import annotations

from flask import Flask, Response, g, request


def register_security_headers(app: Flask) -> None:
    """Attach defensive HTTP response headers and propagate X-RateLimit-* metadata."""

    @app.after_request
    def _apply_security_headers(response: Response) -> Response:
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("X-Permitted-Cross-Domain-Policies", "none")

        if request.path.startswith("/api/v1/auth"):
            response.headers.setdefault("Cache-Control", "no-store")

        rate_headers = getattr(g, "rate_limit_headers", None)
        if isinstance(rate_headers, dict):
            for header_name, header_value in rate_headers.items():
                response.headers[header_name] = header_value

        return response
