"""Global Flask error handlers returning RFC 7807 application/problem+json."""

from __future__ import annotations

from flask import Flask, Response, g, has_request_context, jsonify, request
from werkzeug.exceptions import HTTPException

from app.errors.exceptions import ProblemDetailsError, internal_server_error
from app.logging_middleware import get_trace_id, log_unhandled_exception

_HTTP_MAP = {
    400: ("BAD_REQUEST", "Bad Request", "bad-request"),
    401: ("UNAUTHORIZED", "Unauthorized", "unauthorized"),
    403: ("FORBIDDEN", "Forbidden", "forbidden"),
    404: ("NOT_FOUND", "Resource Not Found", "not-found"),
    405: ("BAD_REQUEST", "Method Not Allowed", "method-not-allowed"),
    409: ("CONFLICT", "Conflict", "conflict"),
    415: ("BAD_REQUEST", "Unsupported Media Type", "bad-request"),
    422: ("VALIDATION_ERROR", "Unprocessable Entity", "validation-error"),
    429: ("RATE_LIMIT_EXCEEDED", "Too Many Requests", "rate-limit-exceeded"),
}


def build_problem_response(err: ProblemDetailsError) -> Response:
    """Serialize a ProblemDetailsError into an application/problem+json Response."""
    trace_id = get_trace_id()
    if has_request_context():
        g.error_code = err.error_code

    payload: dict = {
        "type": f"https://api.mnp.local/errors/{err.error_slug}",
        "title": err.title,
        "status": err.status,
        "detail": err.detail,
        "instance": request.path if has_request_context() else "/",
        "traceId": trace_id,
        "errorCode": err.error_code,
    }
    if err.errors:
        payload["errors"] = err.errors
    response = jsonify(payload)
    response.status_code = err.status
    response.mimetype = "application/problem+json"
    response.headers["X-Trace-Id"] = trace_id
    for header_name, header_value in err.headers.items():
        response.headers[header_name] = header_value
    return response


def register_error_handlers(app: Flask) -> None:
    """Attach unified RFC 7807 handlers for domain, HTTP, and unexpected errors."""

    @app.errorhandler(ProblemDetailsError)
    def handle_problem_error(err: ProblemDetailsError) -> Response:
        return build_problem_response(err)

    @app.errorhandler(HTTPException)
    def handle_http_exception(err: HTTPException) -> Response:
        status = err.code or 500
        code, title, slug = _HTTP_MAP.get(
            status,
            ("INTERNAL_SERVER_ERROR", "Internal Server Error", "internal-server-error"),
        )
        detail = err.description or title
        return build_problem_response(
            ProblemDetailsError(
                status=status,
                error_code=code,
                title=title,
                detail=detail,
                error_slug=slug,
            )
        )

    @app.errorhandler(Exception)
    def handle_unexpected_exception(err: Exception) -> Response:
        trace_id = get_trace_id()
        log_unhandled_exception(err, trace_id=trace_id)
        return build_problem_response(internal_server_error())
