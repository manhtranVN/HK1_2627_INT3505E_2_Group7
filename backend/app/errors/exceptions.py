"""Domain exceptions following RFC 7807 Problem Details."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ProblemDetailsError(Exception):
    """Structured HTTP API exception rendered as application/problem+json."""

    status: int
    error_code: str
    title: str
    detail: str
    error_slug: str
    errors: list[dict[str, str]] = field(default_factory=list)
    headers: dict[str, str] = field(default_factory=dict)

    def __str__(self) -> str:
        return f"[{self.status} {self.error_code}] {self.detail}"


def bad_request(detail: str) -> ProblemDetailsError:
    return ProblemDetailsError(
        status=400,
        error_code="BAD_REQUEST",
        title="Bad Request",
        detail=detail,
        error_slug="bad-request",
    )


def unsupported_media_type(
    detail: str = "Header 'Content-Type' phải là 'application/json'.",
) -> ProblemDetailsError:
    return ProblemDetailsError(
        status=415,
        error_code="BAD_REQUEST",
        title="Unsupported Media Type",
        detail=detail,
        error_slug="bad-request",
    )


def validation_error(errors: list[dict[str, str]], detail: str | None = None) -> ProblemDetailsError:
    return ProblemDetailsError(
        status=422,
        error_code="VALIDATION_ERROR",
        title="Unprocessable Entity",
        detail=detail or "Dữ liệu gửi lên không thỏa mãn ràng buộc kiểm tra hợp lệ.",
        error_slug="validation-error",
        errors=errors,
    )


def unauthorized(detail: str = "Yêu cầu cung cấp JWT Bearer token hợp lệ để thực hiện thao tác này.") -> ProblemDetailsError:
    return ProblemDetailsError(
        status=401,
        error_code="UNAUTHORIZED",
        title="Unauthorized",
        detail=detail,
        error_slug="unauthorized",
    )


def token_expired(detail: str = "JWT access token đã hết hạn. Vui lòng đăng nhập lại.") -> ProblemDetailsError:
    return ProblemDetailsError(
        status=401,
        error_code="TOKEN_EXPIRED",
        title="Unauthorized",
        detail=detail,
        error_slug="token-expired",
    )


def forbidden(detail: str = "Thao tác này yêu cầu vai trò quản trị viên (admin).") -> ProblemDetailsError:
    return ProblemDetailsError(
        status=403,
        error_code="FORBIDDEN",
        title="Forbidden",
        detail=detail,
        error_slug="forbidden",
    )


def not_found(detail: str) -> ProblemDetailsError:
    return ProblemDetailsError(
        status=404,
        error_code="NOT_FOUND",
        title="Resource Not Found",
        detail=detail,
        error_slug="not-found",
    )


def conflict(detail: str, error_code: str = "CONFLICT") -> ProblemDetailsError:
    return ProblemDetailsError(
        status=409,
        error_code=error_code,
        title="Conflict",
        detail=detail,
        error_slug="conflict",
    )


def rate_limit_exceeded(
    detail: str | None = None,
    *,
    retry_after: int = 60,
    headers: dict[str, str] | None = None,
) -> ProblemDetailsError:
    merged_headers = dict(headers or {})
    merged_headers.setdefault("Retry-After", str(max(1, int(retry_after))))
    return ProblemDetailsError(
        status=429,
        error_code="RATE_LIMIT_EXCEEDED",
        title="Too Many Requests",
        detail=detail
        or f"Quá nhiều yêu cầu xác thực từ địa chỉ IP này. Vui lòng thử lại sau {max(1, int(retry_after))} giây.",
        error_slug="rate-limit-exceeded",
        headers=merged_headers,
    )


def internal_server_error(
    detail: str = "Đã xảy ra lỗi hệ thống ngoài ý muốn. Vui lòng thử lại sau hoặc gửi traceId cho đội kỹ thuật.",
) -> ProblemDetailsError:
    return ProblemDetailsError(
        status=500,
        error_code="INTERNAL_SERVER_ERROR",
        title="Internal Server Error",
        detail=detail,
        error_slug="internal-server-error",
    )
