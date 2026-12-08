"""Shared input validators, UUID v4 parsing, and ISO-8601 formatters."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from urllib.parse import urlparse

from flask import request

from app.errors.exceptions import bad_request, unsupported_media_type, validation_error

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def parse_json_object() -> dict:
    """Parse JSON request body strictly, raising 415 on wrong Content-Type and 400 on syntax/type errors."""
    raw_bytes = request.get_data(cache=True)
    if not raw_bytes or not raw_bytes.strip():
        if request.mimetype and not request.is_json:
            raise unsupported_media_type("Header 'Content-Type' phải là 'application/json'.")
        raise bad_request("Request body JSON là bắt buộc.")
    if not request.is_json:
        raise unsupported_media_type("Header 'Content-Type' phải là 'application/json'.")
    try:
        payload = request.get_json(force=False, silent=False)
    except Exception as exc:
        raise bad_request("Request body JSON không đúng cú pháp.") from exc
    if not isinstance(payload, dict):
        raise bad_request("Request body phải là một JSON object.")
    return payload


def parse_uuid_v4(raw_value: str | uuid.UUID, param_name: str = "movieId") -> uuid.UUID:
    """Parse a strict UUID string, raising 400 BAD_REQUEST if invalid."""
    if isinstance(raw_value, uuid.UUID):
        return raw_value
    if not isinstance(raw_value, str) or not raw_value:
        raise bad_request(f"Tham số '{param_name}' không đúng định dạng UUID.")
    try:
        parsed = uuid.UUID(raw_value)
    except (ValueError, TypeError, AttributeError) as exc:
        raise bad_request(f"Tham số '{param_name}' không đúng định dạng UUID.") from exc
    return parsed


def is_valid_uri(value: str) -> bool:
    """Check whether string is a valid HTTP/HTTPS URI."""
    if not isinstance(value, str) or not value.strip() or any(ch.isspace() for ch in value):
        return False
    parsed = urlparse(value)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc) and bool(parsed.hostname)


def is_valid_slug(value: str) -> bool:
    return isinstance(value, str) and bool(SLUG_RE.match(value))


def is_valid_email(value: str) -> bool:
    return isinstance(value, str) and len(value) <= 255 and bool(EMAIL_RE.match(value))


def raise_if_errors(errors: list[dict[str, str]]) -> None:
    """Raise 422 VALIDATION_ERROR if any field errors were collected."""
    if errors:
        raise validation_error(errors)


def to_iso_utc(dt: datetime) -> str:
    """Format a datetime (naive or aware) as ISO-8601 UTC string with Z suffix."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat().replace("+00:00", "Z")
