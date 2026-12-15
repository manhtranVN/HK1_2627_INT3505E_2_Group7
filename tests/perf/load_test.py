#!/usr/bin/env python3
"""Reproducible HTTP load test runner for MNP - Movie Navigator Promax (Week 15).

Zero third-party dependencies (Python standard library only) so every team member
and reviewer can execute it directly against Docker Compose (`http://localhost:5000`)
or a local Flask backend.

Workload mix (matches Week 15 plan):
  - 45% Catalog reads: 25% GET /api/v1/movies + 20% GET /api/v1/movies/{id}
  - 20% Similar movies AI: GET /api/v1/movies/{id}/similar?limit=10
  - 15% Personal AI recommendations: GET /api/v1/me/recommendations?limit=10
  - 10% Watch progress write: PUT /api/v1/me/watch-progress/{id}
  - 10% Media HTTP 206 Range streaming: GET /media/{file} (Range: bytes=0-65535)

Examples:
  python3 tests/perf/load_test.py --users 25 --duration 30
  python3 tests/perf/load_test.py --users 1,10,25,50 --duration 30 --seed-movies 90 --output-json baseline.json
  python3 tests/perf/load_test.py --compare baseline.json optimized.json
"""

from __future__ import annotations

import argparse
import concurrent.futures
import http.client
import json
import math
import os
import platform
import random
import socket
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

DEFAULT_BASE_URL = "http://localhost:5000"
DEFAULT_USER_EMAIL = "minh.nguyen@example.com"
DEFAULT_USER_PASSWORD = "UserDemo123!"
DEFAULT_ADMIN_EMAIL = "admin@mnp.local"
DEFAULT_ADMIN_PASSWORD = "AdminDemo123!"

SAMPLE_MEDIA_FILES = (
    "sintel-sample.mp4",
    "big-buck-bunny-sample.mp4",
    "tears-of-steel-sample.mp4",
)

# Cumulative workload weights summing to 100
WORKLOAD_DISTRIBUTION: tuple[tuple[str, int], ...] = (
    ("catalog_list", 25),
    ("catalog_detail", 20),
    ("similar_movies", 20),
    ("personal_recommendations", 15),
    ("watch_progress", 10),
    ("media_range_206", 10),
)

SYNTHETIC_THEMES: tuple[tuple[str, str, str, list[str], list[str]], ...] = (
    (
        "animation",
        "Dragon Valley Chronicles",
        "Young warrior traverses frozen peaks and ancient temples to rescue a mythical companion dragon.",
        ["Halina Reijn", "Thom Hoffman", "Maya Lin"],
        ["animation", "adventure", "fantasy"],
    ),
    (
        "sci-fi",
        "Orbital Quantum Signal",
        "Deep space orbital researchers decode an anomalous quantum signal from an autonomous robot colony.",
        ["Derek de Lint", "Sergio Hasselbaink", "Elena Vance"],
        ["sci-fi", "action", "thriller"],
    ),
    (
        "comedy",
        "Forest Mischief Express",
        "A gentle woodland guardian outsmarts a chaotic trio of pranksters during a hectic autumn harvest festival.",
        ["Big Buck Bunny", "Frank", "Rinky"],
        ["animation", "comedy"],
    ),
    (
        "action",
        "Barbershop Syndicate",
        "An undercover secret agent uncovers a hidden cybernetic vault beneath a quiet Amsterdam neighborhood.",
        ["Hendrik IJzerbroot", "Boris Kloris", "Marcus Cole"],
        ["action", "thriller", "comedy"],
    ),
    (
        "drama",
        "Harbor Autumn Sonata",
        "A dedicated classical musician revisits bittersweet memories across coastal rainstorms and sunlit cafes.",
        ["Lan Anh", "Minh Quan", "Clara Moreau"],
        ["drama", "animation"],
    ),
)


@dataclass
class RequestSample:
    operation: str
    status_code: int
    latency_ms: float
    ok: bool
    error: str | None = None


@dataclass
class TargetContext:
    base_url: str
    scheme: str
    host: str
    port: int
    user_token: str
    published_movie_ids: list[str]
    watch_target_movie_ids: list[str]
    media_files: list[str]
    genre_slugs: list[str]
    catalog_size: int = 0
    seeded_added: int = 0


def _open_connection(scheme: str, host: str, port: int, timeout: float) -> http.client.HTTPConnection:
    if scheme == "https":
        return http.client.HTTPSConnection(host, port, timeout=timeout)
    return http.client.HTTPConnection(host, port, timeout=timeout)


def _request_once(
    conn: http.client.HTTPConnection,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
) -> tuple[int, dict[str, str], bytes]:
    req_headers = {"Connection": "keep-alive"}
    if headers:
        req_headers.update(headers)
    conn.request(method, path, body=body, headers=req_headers)
    resp = conn.getresponse()
    raw = resp.read()
    resp_headers = {k.lower(): v for k, v in resp.getheaders()}
    return resp.status, resp_headers, raw


def _request_json(
    scheme: str,
    host: str,
    port: int,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
    timeout: float = 15.0,
) -> tuple[int, Any]:
    conn = _open_connection(scheme, host, port, timeout)
    try:
        req_headers = dict(headers or {})
        body: bytes | None = None
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            req_headers["Content-Type"] = "application/json"
        status, _, raw = _request_once(conn, method, path, headers=req_headers, body=body)
        data = json.loads(raw.decode("utf-8")) if raw else None
        return status, data
    finally:
        conn.close()


def _percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return round(sorted_values[0], 2)
    rank = (pct / 100.0) * (len(sorted_values) - 1)
    lower = math.floor(rank)
    upper = math.ceil(rank)
    if lower == upper:
        return round(sorted_values[lower], 2)
    fraction = rank - lower
    val = sorted_values[lower] + (sorted_values[upper] - sorted_values[lower]) * fraction
    return round(val, 2)


def _summarize_samples(samples: list[RequestSample], duration_s: float) -> dict[str, Any]:
    total = len(samples)
    ok_count = sum(1 for s in samples if s.ok)
    err_count = total - ok_count
    latencies = sorted(s.latency_ms for s in samples)
    status_counts: dict[str, int] = {}
    error_reasons: dict[str, int] = {}

    for sample in samples:
        code_key = str(sample.status_code)
        status_counts[code_key] = status_counts.get(code_key, 0) + 1
        if not sample.ok and sample.error:
            error_reasons[sample.error] = error_reasons.get(sample.error, 0) + 1

    avg_ms = round(sum(latencies) / total, 2) if total else 0.0
    return {
        "total_requests": total,
        "success_count": ok_count,
        "error_count": err_count,
        "error_rate_pct": round((err_count / total) * 100.0, 3) if total else 0.0,
        "rps": round(total / duration_s, 2) if duration_s > 0 else 0.0,
        "latency_ms": {
            "min": round(latencies[0], 2) if latencies else 0.0,
            "avg": avg_ms,
            "p50": _percentile(latencies, 50.0),
            "p90": _percentile(latencies, 90.0),
            "p95": _percentile(latencies, 95.0),
            "p99": _percentile(latencies, 99.0),
            "max": round(latencies[-1], 2) if latencies else 0.0,
        },
        "status_codes": dict(sorted(status_counts.items())),
        "error_reasons": dict(sorted(error_reasons.items())),
    }


def _seed_synthetic_movies(
    scheme: str,
    host: str,
    port: int,
    *,
    admin_email: str,
    admin_password: str,
    target_extra_movies: int,
    timeout: float,
) -> int:
    """Idempotently seed synthetic published movies via Admin API for scaled TF-IDF load testing."""
    status, auth_data = _request_json(
        scheme,
        host,
        port,
        "POST",
        "/api/v1/auth/login",
        payload={"email": admin_email, "password": admin_password},
        timeout=timeout,
    )
    if status != 200 or not isinstance(auth_data, dict) or "accessToken" not in auth_data:
        raise RuntimeError(f"Admin login failed during seeding (HTTP {status}): {auth_data}")
    admin_headers = {"Authorization": f"Bearer {auth_data['accessToken']}"}

    status, genres_data = _request_json(scheme, host, port, "GET", "/api/v1/genres", timeout=timeout)
    if status != 200 or not isinstance(genres_data, dict):
        raise RuntimeError(f"Failed to list genres (HTTP {status})")
    genre_id_by_slug = {g["slug"]: g["id"] for g in genres_data.get("items", [])}
    fallback_genre_id = next(iter(genre_id_by_slug.values()))

    created = 0
    for idx in range(1, target_extra_movies + 1):
        _, title_stem, desc_stem, cast, g_slugs = SYNTHETIC_THEMES[(idx - 1) % len(SYNTHETIC_THEMES)]
        slug = f"perf-catalog-movie-{idx:03d}"
        genre_ids = [genre_id_by_slug[s] for s in g_slugs if s in genre_id_by_slug] or [fallback_genre_id]
        payload = {
            "title": f"{title_stem} Vol. {idx:03d}",
            "slug": slug,
            "overview": (
                f"{desc_stem} Episode {idx:03d} explores chapter {(idx % 12) + 1} with "
                f"cinematic cinematography, tactical discovery, and memorable character arcs."
            ),
            "releaseYear": 2005 + (idx % 21),
            "durationMinutes": 45 + (idx % 95),
            "posterUrl": f"https://cdn.mnp.local/posters/{slug}.jpg",
            "director": f"Director {(idx % 15) + 1:02d}",
            "cast": cast,
            "genreIds": genre_ids,
            "status": "published",
        }
        st, resp = _request_json(
            scheme,
            host,
            port,
            "POST",
            "/api/v1/movies",
            headers=admin_headers,
            payload=payload,
            timeout=timeout,
        )
        if st == 201:
            created += 1
        elif st == 409:
            # Already seeded in a prior run — safe & idempotent
            continue
        else:
            raise RuntimeError(f"Failed seeding movie {slug} (HTTP {st}): {resp}")
    return created


def prepare_target_context(args: argparse.Namespace) -> TargetContext:
    parsed = urlparse(args.base_url.rstrip("/"))
    scheme = parsed.scheme or "http"
    host = parsed.hostname or "localhost"
    port = parsed.port or (443 if scheme == "https" else 80)

    # 1. Health check
    st, health = _request_json(scheme, host, port, "GET", "/api/v1/health", timeout=args.timeout)
    if st != 200:
        raise RuntimeError(f"Backend health check failed at {args.base_url}/api/v1/health (HTTP {st}): {health}")

    # 2. Optional catalog scaling for realistic TF-IDF load benchmark
    seeded_added = 0
    if args.seed_movies > 0:
        seeded_added = _seed_synthetic_movies(
            scheme,
            host,
            port,
            admin_email=args.admin_email,
            admin_password=args.admin_password,
            target_extra_movies=args.seed_movies,
            timeout=args.timeout,
        )

    # 3. Single login for regular user (avoids hitting Week 15 /auth/login rate limits during VU traffic)
    st, login_data = _request_json(
        scheme,
        host,
        port,
        "POST",
        "/api/v1/auth/login",
        payload={"email": args.user_email, "password": args.user_password},
        timeout=args.timeout,
    )
    if st != 200 or not isinstance(login_data, dict) or "accessToken" not in login_data:
        raise RuntimeError(f"User login failed for {args.user_email} (HTTP {st}): {login_data}")
    user_token = login_data["accessToken"]

    # 4. Discover published movies & genres
    published_ids: list[str] = []
    page = 1
    while True:
        st, page_data = _request_json(
            scheme,
            host,
            port,
            "GET",
            f"/api/v1/movies?page={page}&limit=100",
            timeout=args.timeout,
        )
        if st != 200 or not isinstance(page_data, dict):
            raise RuntimeError(f"Failed to fetch published movies (HTTP {st})")
        items = page_data.get("items", [])
        published_ids.extend(item["id"] for item in items)
        if not page_data.get("meta", {}).get("hasNext"):
            break
        page += 1

    if not published_ids:
        raise RuntimeError("No published movies found in catalog; run backend/scripts/seed.py first.")

    st, genres_data = _request_json(scheme, host, port, "GET", "/api/v1/genres", timeout=args.timeout)
    genre_slugs = [g["slug"] for g in (genres_data or {}).get("items", [])] or ["animation"]

    # Prefer already-interacted movies for PUT /me/watch-progress so unseen candidates remain
    # available for /me/recommendations (keeping AI in content_based strategy throughout the run).
    st, fav_data = _request_json(
        scheme,
        host,
        port,
        "GET",
        "/api/v1/me/favorites?page=1&limit=20",
        headers={"Authorization": f"Bearer {user_token}"},
        timeout=args.timeout,
    )
    fav_ids = [item["movieId"] for item in (fav_data or {}).get("items", [])] if st == 200 else []
    watch_target_ids = fav_ids or published_ids[:3]

    # 5. Probe available sample media files for HTTP 206 Range streaming
    available_media: list[str] = []
    conn = _open_connection(scheme, host, port, args.timeout)
    try:
        for fname in SAMPLE_MEDIA_FILES:
            st_media, _, _ = _request_once(
                conn,
                "GET",
                f"/media/{fname}",
                headers={"Range": "bytes=0-1023"},
            )
            if st_media == 206:
                available_media.append(fname)
    finally:
        conn.close()

    if not available_media:
        available_media = [SAMPLE_MEDIA_FILES[0]]

    return TargetContext(
        base_url=args.base_url.rstrip("/"),
        scheme=scheme,
        host=host,
        port=port,
        user_token=user_token,
        published_movie_ids=published_ids,
        watch_target_movie_ids=watch_target_ids,
        media_files=available_media,
        genre_slugs=genre_slugs,
        catalog_size=len(published_ids),
        seeded_added=seeded_added,
    )


def _pick_operation(rng: random.Random) -> str:
    roll = rng.randrange(100)
    cursor = 0
    for op_name, weight in WORKLOAD_DISTRIBUTION:
        cursor += weight
        if roll < cursor:
            return op_name
    return WORKLOAD_DISTRIBUTION[0][0]


def _build_request(
    op_name: str,
    ctx: TargetContext,
    rng: random.Random,
) -> tuple[str, str, dict[str, str], bytes | None, set[int]]:
    if op_name == "catalog_list":
        variant = rng.randrange(3)
        if variant == 0:
            path = "/api/v1/movies?page=1&limit=20"
        elif variant == 1:
            slug = rng.choice(ctx.genre_slugs)
            path = f"/api/v1/movies?genre={slug}&page=1&limit=20"
        else:
            path = "/api/v1/movies?sortBy=releaseYear&sortOrder=desc&page=1&limit=20"
        return "GET", path, {}, None, {200}

    if op_name == "catalog_detail":
        movie_id = rng.choice(ctx.published_movie_ids)
        return "GET", f"/api/v1/movies/{movie_id}", {}, None, {200}

    if op_name == "similar_movies":
        movie_id = rng.choice(ctx.published_movie_ids)
        return "GET", f"/api/v1/movies/{movie_id}/similar?limit=10", {}, None, {200}

    if op_name == "personal_recommendations":
        return (
            "GET",
            "/api/v1/me/recommendations?limit=10",
            {"Authorization": f"Bearer {ctx.user_token}"},
            None,
            {200},
        )

    if op_name == "watch_progress":
        movie_id = rng.choice(ctx.watch_target_movie_ids)
        pos = rng.randint(15, 540)
        body = json.dumps({"positionSeconds": pos, "completed": False}).encode("utf-8")
        return (
            "PUT",
            f"/api/v1/me/watch-progress/{movie_id}",
            {
                "Authorization": f"Bearer {ctx.user_token}",
                "Content-Type": "application/json",
            },
            body,
            {200},
        )

    if op_name == "media_range_206":
        fname = rng.choice(ctx.media_files)
        return "GET", f"/media/{fname}", {"Range": "bytes=0-65535"}, None, {206}

    raise ValueError(f"Unknown operation: {op_name}")


def _execute_worker(
    worker_id: int,
    ctx: TargetContext,
    *,
    warmup_until: float,
    end_time: float,
    timeout: float,
    base_seed: int,
    stop_event: threading.Event,
) -> list[RequestSample]:
    rng = random.Random(base_seed + worker_id * 7919)
    samples: list[RequestSample] = []
    conn = _open_connection(ctx.scheme, ctx.host, ctx.port, timeout)

    try:
        while not stop_event.is_set():
            now = time.perf_counter()
            if now >= end_time:
                break

            op_name = _pick_operation(rng)
            method, path, headers, body, expected_statuses = _build_request(op_name, ctx, rng)
            t0 = time.perf_counter()
            status_code = 0
            ok = False
            err_msg: str | None = None

            for attempt in range(2):
                try:
                    status_code, _, _ = _request_once(conn, method, path, headers=headers, body=body)
                    ok = status_code in expected_statuses
                    if not ok:
                        err_msg = f"HTTP_{status_code}"
                    break
                except (
                    http.client.RemoteDisconnected,
                    http.client.BadStatusLine,
                    http.client.CannotSendRequest,
                    ConnectionResetError,
                    BrokenPipeError,
                ) as exc:
                    conn.close()
                    conn = _open_connection(ctx.scheme, ctx.host, ctx.port, timeout)
                    if attempt == 1:
                        err_msg = type(exc).__name__
                except (socket.timeout, TimeoutError, OSError, http.client.HTTPException) as exc:
                    conn.close()
                    conn = _open_connection(ctx.scheme, ctx.host, ctx.port, timeout)
                    err_msg = type(exc).__name__
                    break

            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if t0 >= warmup_until:
                samples.append(
                    RequestSample(
                        operation=op_name,
                        status_code=status_code,
                        latency_ms=elapsed_ms,
                        ok=ok,
                        error=err_msg,
                    )
                )
    finally:
        conn.close()

    return samples


def run_stage(
    ctx: TargetContext,
    *,
    vus: int,
    duration_s: float,
    warmup_s: float,
    timeout: float,
    base_seed: int,
) -> dict[str, Any]:
    stop_event = threading.Event()
    start_ts = time.perf_counter()
    warmup_until = start_ts + max(0.0, warmup_s)
    end_time = warmup_until + duration_s

    all_samples: list[RequestSample] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=vus) as pool:
        futures = [
            pool.submit(
                _execute_worker,
                worker_id,
                ctx,
                warmup_until=warmup_until,
                end_time=end_time,
                timeout=timeout,
                base_seed=base_seed + vus * 101,
                stop_event=stop_event,
            )
            for worker_id in range(vus)
        ]
        try:
            for fut in concurrent.futures.as_completed(futures):
                all_samples.extend(fut.result())
        except KeyboardInterrupt:
            stop_event.set()
            raise

    actual_measure_s = max(0.001, time.perf_counter() - warmup_until)
    overall = _summarize_samples(all_samples, actual_measure_s)

    by_op: dict[str, Any] = {}
    for op_name, _ in WORKLOAD_DISTRIBUTION:
        op_samples = [s for s in all_samples if s.operation == op_name]
        by_op[op_name] = _summarize_samples(op_samples, actual_measure_s)

    ai_samples = [
        s for s in all_samples if s.operation in ("similar_movies", "personal_recommendations")
    ]
    ai_summary = _summarize_samples(ai_samples, actual_measure_s)

    return {
        "vus": vus,
        "target_duration_s": duration_s,
        "measured_duration_s": round(actual_measure_s, 2),
        "warmup_s": warmup_s,
        "overall": overall,
        "ai_endpoints": ai_summary,
        "by_operation": by_op,
    }


def _print_stage_table(report: dict[str, Any]) -> None:
    print(f"\n=== MNP Load Test Summary [{report['label']}] ===")
    print(
        f"Target: {report['base_url']} | Published catalog: {report['catalog_size']} movies | "
        f"Duration/level: {report['duration_s']}s (warmup {report['warmup_s']}s)"
    )
    header = (
        f"{'VUs':>4} | {'Reqs':>7} | {'RPS':>8} | {'Err%':>6} | "
        f"{'p50(ms)':>8} | {'p95(ms)':>8} | {'max(ms)':>8} | "
        f"{'AI p50':>8} | {'AI p95':>8}"
    )
    print("-" * len(header))
    print(header)
    print("-" * len(header))
    for st in report["stages"]:
        ov = st["overall"]
        ai = st["ai_endpoints"]
        print(
            f"{st['vus']:>4} | {ov['total_requests']:>7} | {ov['rps']:>8.2f} | "
            f"{ov['error_rate_pct']:>5.2f}% | {ov['latency_ms']['p50']:>8.2f} | "
            f"{ov['latency_ms']['p95']:>8.2f} | {ov['latency_ms']['max']:>8.2f} | "
            f"{ai['latency_ms']['p50']:>8.2f} | {ai['latency_ms']['p95']:>8.2f}"
        )
    print("-" * len(header))

    last = report["stages"][-1]
    print(f"\nPer-operation breakdown at {last['vus']} VUs:")
    op_hdr = (
        f"{'Operation':<26} | {'Reqs':>6} | {'Err%':>6} | "
        f"{'avg(ms)':>8} | {'p50(ms)':>8} | {'p95(ms)':>8} | {'max(ms)':>8}"
    )
    print(op_hdr)
    print("-" * len(op_hdr))
    for op_name, stats in last["by_operation"].items():
        lat = stats["latency_ms"]
        print(
            f"{op_name:<26} | {stats['total_requests']:>6} | {stats['error_rate_pct']:>5.2f}% | "
            f"{lat['avg']:>8.2f} | {lat['p50']:>8.2f} | {lat['p95']:>8.2f} | {lat['max']:>8.2f}"
        )


def _compare_reports(baseline_path: str, optimized_path: str) -> int:
    base = json.loads(Path(baseline_path).read_text(encoding="utf-8"))
    opt = json.loads(Path(optimized_path).read_text(encoding="utf-8"))

    base_by_vu = {st["vus"]: st for st in base["stages"]}
    opt_by_vu = {st["vus"]: st for st in opt["stages"]}
    common_vus = sorted(set(base_by_vu) & set(opt_by_vu))

    print("\n=== MNP Before vs After Optimization Comparison ===")
    print(f"Baseline : {baseline_path} (catalog={base.get('catalog_size')}, label={base.get('label')})")
    print(f"Optimized: {optimized_path} (catalog={opt.get('catalog_size')}, label={opt.get('label')})")
    hdr = (
        f"{'VUs':>4} | {'RPS Base':>9} | {'RPS Opt':>9} | {'RPS Gain':>9} | "
        f"{'p95 Base':>9} | {'p95 Opt':>9} | {'p95 Delta':>10} | "
        f"{'AI p95 B->O':>17}"
    )
    print("-" * len(hdr))
    print(hdr)
    print("-" * len(hdr))
    for vu in common_vus:
        b = base_by_vu[vu]
        o = opt_by_vu[vu]
        b_rps, o_rps = b["overall"]["rps"], o["overall"]["rps"]
        rps_gain = ((o_rps - b_rps) / b_rps * 100.0) if b_rps > 0 else 0.0
        b_p95, o_p95 = b["overall"]["latency_ms"]["p95"], o["overall"]["latency_ms"]["p95"]
        p95_delta = ((o_p95 - b_p95) / b_p95 * 100.0) if b_p95 > 0 else 0.0
        b_ai, o_ai = b["ai_endpoints"]["latency_ms"]["p95"], o["ai_endpoints"]["latency_ms"]["p95"]
        print(
            f"{vu:>4} | {b_rps:>9.2f} | {o_rps:>9.2f} | {rps_gain:>+8.1f}% | "
            f"{b_p95:>8.2f}ms | {o_p95:>8.2f}ms | {p95_delta:>+9.1f}% | "
            f"{b_ai:>7.1f} -> {o_ai:>7.1f}ms"
        )
    print("-" * len(hdr))
    return 0


def _parse_vu_levels(raw: str) -> list[int]:
    levels: list[int] = []
    for part in raw.split(","):
        cleaned = part.strip()
        if not cleaned:
            continue
        val = int(cleaned)
        if val < 1:
            raise argparse.ArgumentTypeError("Concurrency (--users) must be >= 1.")
        levels.append(val)
    if not levels:
        raise argparse.ArgumentTypeError("At least one concurrency level must be provided.")
    return levels


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Reproducible HTTP load test runner for MNP API (Week 15)."
    )
    parser.add_argument(
        "--base-url",
        default=os.getenv("MNP_BASE_URL", DEFAULT_BASE_URL),
        help="Target backend base URL (default: http://localhost:5000).",
    )
    parser.add_argument(
        "--users",
        default="1,10,25,50",
        help="Single VU count (e.g. 25) or comma-separated sweep (default: 1,10,25,50).",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=30.0,
        help="Measured duration in seconds per VU level (default: 30).",
    )
    parser.add_argument(
        "--warmup",
        type=float,
        default=2.0,
        help="Warmup seconds before recording metrics at each VU level (default: 2).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=15.0,
        help="Per-request socket timeout in seconds (default: 15).",
    )
    parser.add_argument(
        "--seed-movies",
        type=int,
        default=0,
        help="Idempotently seed N extra published movies via Admin API before testing (default: 0).",
    )
    parser.add_argument("--user-email", default=DEFAULT_USER_EMAIL)
    parser.add_argument("--user-password", default=DEFAULT_USER_PASSWORD)
    parser.add_argument("--admin-email", default=DEFAULT_ADMIN_EMAIL)
    parser.add_argument("--admin-password", default=DEFAULT_ADMIN_PASSWORD)
    parser.add_argument("--label", default="run", help="Scenario label (e.g. baseline, optimized).")
    parser.add_argument("--seed", type=int, default=42, help="PRNG seed for reproducible workload mix.")
    parser.add_argument("--output-json", default=None, help="Optional path to save full JSON report.")
    parser.add_argument(
        "--compare",
        nargs=2,
        metavar=("BASELINE_JSON", "OPTIMIZED_JSON"),
        default=None,
        help="Compare two saved JSON benchmark reports and exit.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.compare:
        return _compare_reports(args.compare[0], args.compare[1])

    vu_levels = _parse_vu_levels(args.users)
    if args.duration <= 0:
        parser.error("--duration must be > 0.")

    print(f"[perf] Preparing target context at {args.base_url} ...")
    ctx = prepare_target_context(args)
    print(
        f"[perf] Ready: catalog={ctx.catalog_size} published movies "
        f"(newly seeded={ctx.seeded_added}), media files={ctx.media_files}"
    )

    stages: list[dict[str, Any]] = []
    for vus in vu_levels:
        print(
            f"[perf] Running stage: {vus} VUs for {args.duration:.0f}s "
            f"(warmup {args.warmup:.0f}s) ..."
        )
        stage_result = run_stage(
            ctx,
            vus=vus,
            duration_s=args.duration,
            warmup_s=args.warmup,
            timeout=args.timeout,
            base_seed=args.seed,
        )
        stages.append(stage_result)
        ov = stage_result["overall"]
        ai = stage_result["ai_endpoints"]
        print(
            f"[perf]   -> {ov['total_requests']} reqs | {ov['rps']:.2f} RPS | "
            f"p50={ov['latency_ms']['p50']:.2f}ms | p95={ov['latency_ms']['p95']:.2f}ms | "
            f"AI p95={ai['latency_ms']['p95']:.2f}ms | err={ov['error_rate_pct']:.2f}%"
        )

    report = {
        "label": args.label,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "base_url": ctx.base_url,
        "catalog_size": ctx.catalog_size,
        "seeded_added": ctx.seeded_added,
        "duration_s": args.duration,
        "warmup_s": args.warmup,
        "seed": args.seed,
        "workload_mix_pct": dict(WORKLOAD_DISTRIBUTION),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "cpu_count": os.cpu_count(),
        },
        "stages": stages,
    }

    _print_stage_table(report)

    if args.output_json:
        out_path = Path(args.output_json)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\n[perf] Saved JSON report to {out_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
