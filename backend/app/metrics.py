"""Lightweight multi-worker Prometheus `/metrics` exporter using Python stdlib only."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from collections import defaultdict
from pathlib import Path

from flask import Flask, Response, g, request

_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5)
_METRICS_DIR = Path(tempfile.gettempdir()) / "mnp_metrics"

_LOCK = threading.Lock()
_REQ_TOTAL: dict[tuple[str, str, str], int] = defaultdict(int)
_HIST_COUNTS: dict[str, list[int]] = defaultdict(lambda: [0] * (len(_BUCKETS) + 1))
_HIST_SUM: dict[str, float] = defaultdict(float)
_HIST_TOTAL: dict[str, int] = defaultdict(int)
_RATE_LIMITED_TOTAL: dict[str, int] = defaultdict(int)
_ERRORS_TOTAL: dict[str, int] = defaultdict(int)
_LAST_FLUSH = 0.0


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _snapshot_state() -> dict:
    return {
        "req": {f"{m}|{r}|{s}": c for (m, r, s), c in _REQ_TOTAL.items()},
        "hist_counts": dict(_HIST_COUNTS),
        "hist_sum": dict(_HIST_SUM),
        "hist_total": dict(_HIST_TOTAL),
        "rate_limited": dict(_RATE_LIMITED_TOTAL),
        "errors": dict(_ERRORS_TOTAL),
    }


def _flush_worker_file(force: bool = False) -> None:
    global _LAST_FLUSH
    now = time.monotonic()
    if not force and (now - _LAST_FLUSH) < 0.5:
        return
    _LAST_FLUSH = now
    _METRICS_DIR.mkdir(parents=True, exist_ok=True)
    target = _METRICS_DIR / f"worker_{os.getpid()}.json"
    tmp = _METRICS_DIR / f"worker_{os.getpid()}.tmp"
    payload = json.dumps(_snapshot_state())
    tmp.write_text(payload, encoding="utf-8")
    tmp.replace(target)


def _is_pid_alive(pid_str: str) -> bool:
    if os.name != "posix":
        return pid_str == str(os.getpid())
    return Path(f"/proc/{pid_str}").exists()


def _collect_cluster_state(persist_self: bool) -> dict:
    with _LOCK:
        if persist_self:
            _flush_worker_file(force=True)
        local = _snapshot_state()

    if not persist_self or not _METRICS_DIR.exists():
        return local

    merged_req: dict[str, int] = defaultdict(int)
    merged_hist_counts: dict[str, list[int]] = defaultdict(lambda: [0] * (len(_BUCKETS) + 1))
    merged_hist_sum: dict[str, float] = defaultdict(float)
    merged_hist_total: dict[str, int] = defaultdict(int)
    merged_rl: dict[str, int] = defaultdict(int)
    merged_err: dict[str, int] = defaultdict(int)

    for path in _METRICS_DIR.glob("worker_*.json"):
        pid_part = path.stem.removeprefix("worker_")
        if not _is_pid_alive(pid_part):
            try:
                path.unlink()
            except OSError:
                pass
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for k, v in data.get("req", {}).items():
            merged_req[k] += int(v)
        for route, counts in data.get("hist_counts", {}).items():
            target_counts = merged_hist_counts[route]
            for i, c in enumerate(counts):
                if i < len(target_counts):
                    target_counts[i] += int(c)
        for route, s in data.get("hist_sum", {}).items():
            merged_hist_sum[route] += float(s)
        for route, cnt in data.get("hist_total", {}).items():
            merged_hist_total[route] += int(cnt)
        for route, cnt in data.get("rate_limited", {}).items():
            merged_rl[route] += int(cnt)
        for sc, cnt in data.get("errors", {}).items():
            merged_err[sc] += int(cnt)

    return {
        "req": merged_req,
        "hist_counts": merged_hist_counts,
        "hist_sum": merged_hist_sum,
        "hist_total": merged_hist_total,
        "rate_limited": merged_rl,
        "errors": merged_err,
    }


def _render_prometheus(state: dict) -> str:
    lines: list[str] = [
        "# HELP mnp_http_requests_total Total HTTP requests handled by MNP API.",
        "# TYPE mnp_http_requests_total counter",
    ]
    for key in sorted(state["req"]):
        method, route, status = key.split("|", 2)
        val = state["req"][key]
        lines.append(
            f'mnp_http_requests_total{{method="{_escape_label(method)}",'
            f'route="{_escape_label(route)}",status="{_escape_label(status)}"}} {val}'
        )

    lines.extend(
        [
            "# HELP mnp_http_request_duration_seconds HTTP request latency histogram.",
            "# TYPE mnp_http_request_duration_seconds histogram",
        ]
    )
    for route in sorted(state["hist_counts"]):
        counts = state["hist_counts"][route]
        eroute = _escape_label(route)
        for idx, bound in enumerate(_BUCKETS):
            lines.append(
                f'mnp_http_request_duration_seconds_bucket{{route="{eroute}",le="{bound}"}} {counts[idx]}'
            )
        lines.append(
            f'mnp_http_request_duration_seconds_bucket{{route="{eroute}",le="+Inf"}} {counts[-1]}'
        )
        lines.append(
            f'mnp_http_request_duration_seconds_sum{{route="{eroute}"}} {state["hist_sum"][route]:.6f}'
        )
        lines.append(
            f'mnp_http_request_duration_seconds_count{{route="{eroute}"}} {state["hist_total"][route]}'
        )

    lines.extend(
        [
            "# HELP mnp_http_rate_limited_total Total HTTP 429 rate-limited requests.",
            "# TYPE mnp_http_rate_limited_total counter",
        ]
    )
    if state["rate_limited"]:
        for route in sorted(state["rate_limited"]):
            lines.append(
                f'mnp_http_rate_limited_total{{route="{_escape_label(route)}"}} {state["rate_limited"][route]}'
            )
    else:
        lines.append('mnp_http_rate_limited_total{route="/api/v1/auth/login"} 0')

    lines.extend(
        [
            "# HELP mnp_http_errors_total Total HTTP error responses grouped by status class.",
            "# TYPE mnp_http_errors_total counter",
        ]
    )
    if state["errors"]:
        for sc in sorted(state["errors"]):
            lines.append(f'mnp_http_errors_total{{status_class="{_escape_label(sc)}"}} {state["errors"][sc]}')
    else:
        lines.append('mnp_http_errors_total{status_class="5xx"} 0')

    return "\n".join(lines) + "\n"


def register_metrics(app: Flask) -> None:
    """Register request latency/status instrumentation and `/metrics` endpoint."""
    persist_multiworker = not bool(app.config.get("TESTING")) and os.name == "posix"

    @app.before_request
    def _metrics_before_request() -> None:
        g._metrics_start = time.perf_counter()

    @app.after_request
    def _metrics_after_request(response):
        if request.path == "/metrics":
            return response

        start = getattr(g, "_metrics_start", None)
        elapsed = max(0.0, time.perf_counter() - start) if start is not None else 0.0
        route = request.url_rule.rule if request.url_rule else "unmatched"
        method = request.method
        status_code = int(response.status_code)
        status = str(status_code)

        with _LOCK:
            _REQ_TOTAL[(method, route, status)] += 1
            buckets = _HIST_COUNTS[route]
            for idx, bound in enumerate(_BUCKETS):
                if elapsed <= bound:
                    buckets[idx] += 1
            buckets[-1] += 1
            _HIST_SUM[route] += elapsed
            _HIST_TOTAL[route] += 1
            if status_code == 429:
                _RATE_LIMITED_TOTAL[route] += 1
            if status_code >= 400:
                _ERRORS_TOTAL[f"{status_code // 100}xx"] += 1
            if persist_multiworker:
                _flush_worker_file(force=False)

        return response

    @app.get("/metrics")
    def prometheus_metrics():
        state = _collect_cluster_state(persist_self=persist_multiworker)
        body = _render_prometheus(state)
        return Response(body, mimetype="text/plain; version=0.0.4; charset=utf-8")
