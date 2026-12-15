"""Thread-safe in-memory IP rate limiting for authentication endpoints."""

from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass
from functools import wraps
from typing import Callable

from flask import Flask, current_app, g, request

from app.errors.exceptions import rate_limit_exceeded

RATE_LIMITER_EXT_KEY = "auth_rate_limiter"
_PRUNE_THRESHOLD = 512


@dataclass(frozen=True)
class RateLimitDecision:
    """Outcome of a single fixed-window rate-limit check."""

    allowed: bool
    limit: int
    remaining: int
    reset_epoch: int
    retry_after: int

    def to_headers(self) -> dict[str, str]:
        headers = {
            "X-RateLimit-Limit": str(self.limit),
            "X-RateLimit-Remaining": str(self.remaining),
            "X-RateLimit-Reset": str(self.reset_epoch),
        }
        if not self.allowed:
            headers["Retry-After"] = str(self.retry_after)
        return headers


class InMemoryRateLimiter:
    """Per-process thread-safe fixed-window rate limiter keyed by (client_ip, bucket)."""

    def __init__(
        self,
        *,
        mono_clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], float] = time.time,
    ) -> None:
        self._mono_clock = mono_clock
        self._wall_clock = wall_clock
        self._lock = threading.Lock()
        self._buckets: dict[tuple[str, str], tuple[int, float, int]] = {}

    def set_clocks(
        self,
        *,
        mono_clock: Callable[[], float],
        wall_clock: Callable[[], float],
    ) -> None:
        """Replace monotonic and wall-clock providers (used for deterministic window-reset tests)."""
        with self._lock:
            self._mono_clock = mono_clock
            self._wall_clock = wall_clock

    def reset(self) -> None:
        """Clear all tracked rate-limit windows."""
        with self._lock:
            self._buckets.clear()

    def _prune_expired_unlocked(self, now_mono: float) -> None:
        expired_keys = [key for key, (_, end_mono, _) in self._buckets.items() if now_mono >= end_mono]
        for key in expired_keys:
            del self._buckets[key]

    def check(
        self,
        client_ip: str,
        bucket: str,
        *,
        limit: int,
        window_seconds: int,
    ) -> RateLimitDecision:
        """Evaluate and record one request against the `(client_ip, bucket)` fixed window."""
        with self._lock:
            now_mono = self._mono_clock()
            now_wall = self._wall_clock()

            if len(self._buckets) >= _PRUNE_THRESHOLD:
                self._prune_expired_unlocked(now_mono)

            key = (client_ip, bucket)
            entry = self._buckets.get(key)
            if entry is None or now_mono >= entry[1]:
                window_end_mono = now_mono + float(window_seconds)
                reset_epoch = int(math.ceil(now_wall + float(window_seconds)))
                count = 0
            else:
                count, window_end_mono, reset_epoch = entry

            retry_after = max(1, int(math.ceil(window_end_mono - now_mono)))
            if count >= limit:
                return RateLimitDecision(
                    allowed=False,
                    limit=limit,
                    remaining=0,
                    reset_epoch=reset_epoch,
                    retry_after=retry_after,
                )

            new_count = count + 1
            self._buckets[key] = (new_count, window_end_mono, reset_epoch)
            return RateLimitDecision(
                allowed=True,
                limit=limit,
                remaining=max(0, limit - new_count),
                reset_epoch=reset_epoch,
                retry_after=retry_after,
            )


def init_rate_limiter(app: Flask) -> InMemoryRateLimiter:
    """Attach an isolated InMemoryRateLimiter instance to the Flask application."""
    limiter = InMemoryRateLimiter()
    app.extensions[RATE_LIMITER_EXT_KEY] = limiter
    return limiter


def get_rate_limiter(app: Flask | None = None) -> InMemoryRateLimiter:
    """Return the active Flask app's rate limiter, initializing one if absent."""
    target_app = app or current_app._get_current_object()
    limiter = target_app.extensions.get(RATE_LIMITER_EXT_KEY)
    if not isinstance(limiter, InMemoryRateLimiter):
        limiter = init_rate_limiter(target_app)
    return limiter


def resolve_client_ip() -> str:
    """Determine caller IP safely, trusting X-Forwarded-For/X-Real-IP only when configured."""
    if bool(current_app.config.get("TRUST_PROXY_HEADERS", False)):
        forwarded_for = request.headers.get("X-Forwarded-For", "")
        if forwarded_for:
            first_hop = forwarded_for.split(",")[0].strip()
            if first_hop:
                return first_hop
        real_ip = request.headers.get("X-Real-IP", "").strip()
        if real_ip:
            return real_ip

    remote_addr = (request.remote_addr or "").strip()
    return remote_addr or "unknown"


def rate_limit_auth(bucket: str):
    """Enforce per-IP fixed-window rate limit on auth routes, returning RFC 7807 HTTP 429 on excess."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not bool(current_app.config.get("RATE_LIMIT_ENABLED", True)):
                return fn(*args, **kwargs)

            limit = int(current_app.config.get("RATE_LIMIT_AUTH_MAX_REQUESTS", 10))
            window_seconds = int(current_app.config.get("RATE_LIMIT_AUTH_WINDOW_SECONDS", 60))
            limiter = get_rate_limiter()
            client_ip = resolve_client_ip()

            decision = limiter.check(
                client_ip,
                bucket,
                limit=limit,
                window_seconds=window_seconds,
            )
            headers = decision.to_headers()
            g.rate_limit_headers = headers

            if not decision.allowed:
                raise rate_limit_exceeded(
                    retry_after=decision.retry_after,
                    headers=headers,
                )

            return fn(*args, **kwargs)

        return wrapper

    return decorator
