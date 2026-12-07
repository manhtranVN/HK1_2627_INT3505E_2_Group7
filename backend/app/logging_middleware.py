"""Structured JSON request/error logging middleware with RFC 7807 traceId correlation."""

from __future__ import annotations

import json
import logging
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from flask import Flask, Response, current_app, g, has_request_context, request

REQUEST_LOGGER_NAME = "mnp.http"
REDACTED = "[REDACTED]"

_SENSITIVE_KEY_TOKENS = (
    "password",
    "passwd",
    "secret",
    "token",
    "authorization",
    "cookie",
    "api_key",
    "apikey",
    "jwt",
)
_JWT_PATTERN = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")
_BEARER_PATTERN = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _is_sensitive_key(key: str) -> bool:
    normalized = key.strip().lower().replace("-", "_")
    return any(token in normalized for token in _SENSITIVE_KEY_TOKENS)


def redact_sensitive_text(value: str) -> str:
    """Mask Bearer credentials and raw JWTs inside free-form log strings."""
    masked = _BEARER_PATTERN.sub(f"Bearer {REDACTED}", value)
    return _JWT_PATTERN.sub(REDACTED, masked)


def sanitize_log_payload(value: Any) -> Any:
    """Recursively redact sensitive keys and credential patterns before emitting logs."""
    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        for key, item in value.items():
            key_str = str(key)
            if _is_sensitive_key(key_str):
                sanitized[key_str] = REDACTED
            else:
                sanitized[key_str] = sanitize_log_payload(item)
        return sanitized
    if isinstance(value, list):
        return [sanitize_log_payload(item) for item in value]
    if isinstance(value, tuple):
        return [sanitize_log_payload(item) for item in value]
    if isinstance(value, str):
        return redact_sensitive_text(value)
    return value


def format_log_record(payload: dict[str, Any]) -> str:
    """Serialize a sanitized log dictionary into a single-line JSON string."""
    return json.dumps(sanitize_log_payload(payload), ensure_ascii=False, separators=(",", ":"))


def _resolve_request_trace_id() -> str:
    """Reuse caller X-Trace-Id/X-Request-Id only if valid UUID; otherwise mint UUID v4."""
    for header_name in ("X-Trace-Id", "X-Request-Id"):
        raw = request.headers.get(header_name)
        if raw:
            try:
                return str(uuid.UUID(raw.strip()))
            except ValueError:
                continue
    return str(uuid.uuid4())


def get_trace_id() -> str:
    """Return the active request's traceId, generating and pinning one if absent."""
    if has_request_context():
        existing = getattr(g, "trace_id", None)
        if isinstance(existing, str) and existing:
            return existing
        generated = str(uuid.uuid4())
        g.trace_id = generated
        return generated
    return str(uuid.uuid4())


def configure_http_logger(app: Flask) -> logging.Logger:
    """Configure dedicated structured HTTP logger cleanly for both runtime and pytest."""
    logger = logging.getLogger(REQUEST_LOGGER_NAME)
    logger.disabled = False
    logger.setLevel(logging.INFO)

    if app.testing:
        for handler in list(logger.handlers):
            if getattr(handler, "_mnp_structured_handler", False):
                logger.removeHandler(handler)
        logger.propagate = True
        return logger

    has_structured_handler = any(
        getattr(handler, "_mnp_structured_handler", False) for handler in logger.handlers
    )
    if not has_structured_handler:
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(logging.INFO)
        handler.setFormatter(logging.Formatter("%(message)s"))
        handler._mnp_structured_handler = True  # type: ignore[attr-defined]
        logger.addHandler(handler)
    logger.propagate = False
    return logger


def log_unhandled_exception(err: Exception, *, trace_id: str | None = None) -> None:
    """Emit a structured ERROR log for unexpected 500 exceptions correlated by traceId."""
    logger = logging.getLogger(REQUEST_LOGGER_NAME)
    resolved_trace_id = trace_id or get_trace_id()
    service = current_app.config.get("SERVICE_NAME", "mnp-api") if has_request_context() else "mnp-api"
    record: dict[str, Any] = {
        "timestamp": _utc_now_iso(),
        "level": "ERROR",
        "event": "unhandled_exception",
        "service": service,
        "traceId": resolved_trace_id,
        "method": request.method if has_request_context() else None,
        "path": request.path if has_request_context() else None,
        "status": 500,
        "errorCode": "INTERNAL_SERVER_ERROR",
        "exceptionType": type(err).__name__,
        "message": redact_sensitive_text(str(err)),
    }
    logger.error(format_log_record(record), exc_info=err)


def register_request_logging(app: Flask) -> None:
    """Attach before_request/after_request structured logging middleware to Flask app."""
    logger = configure_http_logger(app)

    @app.before_request
    def _start_request_timer_and_trace() -> None:
        g.request_start_time = time.perf_counter()
        g.trace_id = _resolve_request_trace_id()
        g.error_code = None

    @app.after_request
    def _log_completed_request(response: Response) -> Response:
        trace_id = get_trace_id()
        start_time = getattr(g, "request_start_time", None)
        duration_ms = round((time.perf_counter() - start_time) * 1000.0, 2) if start_time is not None else 0.0
        status_code = int(response.status_code)

        response.headers["X-Trace-Id"] = trace_id

        if status_code >= 500:
            level_no = logging.ERROR
            level_name = "ERROR"
        elif status_code >= 400:
            level_no = logging.WARNING
            level_name = "WARNING"
        else:
            level_no = logging.INFO
            level_name = "INFO"

        record: dict[str, Any] = {
            "timestamp": _utc_now_iso(),
            "level": level_name,
            "event": "http_request",
            "service": app.config.get("SERVICE_NAME", "mnp-api"),
            "traceId": trace_id,
            "method": request.method,
            "path": request.path,
            "status": status_code,
            "duration_ms": duration_ms,
        }
        error_code = getattr(g, "error_code", None)
        if error_code:
            record["errorCode"] = error_code

        logger.log(level_no, format_log_record(record))
        return response
